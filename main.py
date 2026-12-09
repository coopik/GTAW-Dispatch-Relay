#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import os
import queue
import re
import threading
import time
from collections import deque
from datetime import datetime

import numpy as np
import yaml

from modules import agency, app_paths, divisions, geo, radio_events
from modules.dispatch_state import DispatchState
from modules.speech_norm import normalize_for_speech, urgency_rank
from modules.hotkeys import HotkeyManager
from modules.file_watcher import (
    FileWatcher,
    StorageReadError,
    autodetect_chat_path,
    expected_fivem_path,
    parse_block,
    strip_timestamps,
)
from modules.nui_capture import CaptureEngine
from modules.flagger import Flagger
from modules.brain import Brain
from modules.llm import LLMProcessor, spell_plates, strip_ten_codes
from modules.player import AudioPlayer
from modules.radiofx import RadioFX
from modules.reporter import Reporter
from modules.mdc_lookup import MDCManager
from modules.tts import TTSEngine

APP_VERSION = app_paths.APP_VERSION

BUNDLE_DIR = app_paths.bundle_dir()
DEFAULT_CONFIG_PATH = os.path.join(BUNDLE_DIR, "config.yaml")
CONFIG_PATH = app_paths.ensure_user_config(DEFAULT_CONFIG_PATH)
SCRIPT_DIR = BUNDLE_DIR


def _deep_merge(base: dict, over: dict) -> dict:
    out = dict(base or {})
    for key, val in (over or {}).items():
        if isinstance(val, dict) and isinstance(out.get(key), dict):
            out[key] = _deep_merge(out[key], val)
        else:
            out[key] = val
    return out


def _read_yaml(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def _migrate_config(cfg: dict, defaults: dict | None = None) -> dict:
    if not isinstance(cfg, dict):
        return cfg
    upd = cfg.get("updates")
    if isinstance(upd, dict):
        mu = str(upd.get("manifest_url") or "")
        if re.search(r"coopik/GTA-W-Dispatch-Relay", mu, re.I):
            upd["manifest_url"] = re.sub(
                r"coopik/GTA-W-Dispatch-Relay",
                "coopik/GTAW-Dispatch-Relay",
                mu,
                flags=re.I,
            )
    rep = cfg.get("reporting")
    if isinstance(rep, dict):
        gh = str(rep.get("github_repo") or "")
        if re.search(r"coopik/GTA-W-Dispatch-Relay", gh, re.I):
            rep["github_repo"] = re.sub(
                r"coopik/GTA-W-Dispatch-Relay",
                "coopik/GTAW-Dispatch-Relay",
                gh,
                flags=re.I,
            )
        if not str(rep.get("endpoint_url") or "").strip() and isinstance(defaults, dict):
            def_ep = str(((defaults.get("reporting") or {}).get("endpoint_url")) or "").strip()
            if def_ep:
                rep["endpoint_url"] = def_ep
    tts = cfg.get("tts")
    if isinstance(tts, dict):
        el = tts.get("elevenlabs")
        if isinstance(el, dict):
            mid = str(el.get("model_id") or "").strip()
            if mid in ("eleven_turbo_v2", "eleven_turbo_v2_5", "eleven_monolingual_v1"):
                el["model_id"] = "eleven_v4"
    return cfg


def _load_config_raw(path: str = CONFIG_PATH) -> dict:
    defaults = {}
    if os.path.abspath(DEFAULT_CONFIG_PATH) != os.path.abspath(path):
        defaults = _read_yaml(DEFAULT_CONFIG_PATH)
    if not os.path.exists(path):
        if not defaults:
            with open(path, "r", encoding="utf-8") as f:
                return _migrate_config(yaml.safe_load(f) or {}, defaults)
        save_config(defaults, path)
        return defaults
    user = _read_yaml(path)
    if not defaults:
        return _migrate_config(user, defaults)
    merged = _migrate_config(_deep_merge(defaults, user), defaults)
    if merged != user:
        try:
            save_config(merged, path)
        except Exception:
            pass
    return merged


def apply_config_defaults(cfg: dict) -> dict:
    cfg = cfg or {}
    agency.ensure_agency_profiles(cfg)
    try:
        from modules.flagger import (
            DEFAULT_MDC_NAME_PATTERNS,
            DEFAULT_MDC_PLATE_PATTERNS,
        )
    except Exception:
        return cfg
    mdc = cfg.get("mdc_lookup")
    if not isinstance(mdc, dict):
        mdc = {}
        cfg["mdc_lookup"] = mdc
    aid = agency.normalize_agency_id((cfg.get("agency") or {}).get("active", "lspd"))
    def_names, def_plates = agency.default_mdc_patterns_for(aid)
    if not mdc.get("name_patterns"):
        mdc["name_patterns"] = list(def_names or DEFAULT_MDC_NAME_PATTERNS)
    if not mdc.get("plate_patterns"):
        mdc["plate_patterns"] = list(def_plates or DEFAULT_MDC_PLATE_PATTERNS)
    return cfg


def load_config(path: str = CONFIG_PATH) -> dict:
    return apply_config_defaults(_load_config_raw(path))


def save_config(cfg: dict, path: str = CONFIG_PATH) -> None:
    try:
        agency.save_active_profile(cfg)
    except Exception:
        pass
    with open(path, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, sort_keys=False, allow_unicode=True)


class AlertSound:
    def __init__(self, cfg: dict, base_dir: str):
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True))
        self.volume = float(cfg.get("volume", 0.9))
        self.gap_ms = int(cfg.get("gap_ms", 150))
        self._samples: np.ndarray | None = None
        self._sr: int | None = None

        candidates = []
        p = cfg.get("path")
        if p:
            candidates.append(p if os.path.isabs(p) else os.path.join(base_dir, p))
        candidates.append(os.path.join(base_dir, "assets", "dispatch_alert.wav"))
        candidates.append(os.path.join(base_dir, "dispatch_alert.wav"))
        self.path = next((c for c in candidates if os.path.exists(c)), None)
        if self.enabled and self.path:
            self._load()

    def _load(self) -> None:
        try:
            import soundfile as sf

            data, sr = sf.read(self.path, dtype="float32", always_2d=False)
            if getattr(data, "ndim", 1) > 1:
                data = data.mean(axis=1)
            self._samples = data.astype(np.float32) * self.volume
            self._sr = int(sr)
        except Exception:
            self._samples = None
            self._sr = None

    def available(self) -> bool:
        return self._samples is not None and len(self._samples) > 0

    def _resample(self, target_sr: int) -> np.ndarray:
        if self._sr == target_sr:
            return self._samples
        n = int(round(len(self._samples) * target_sr / float(self._sr)))
        if n <= 0:
            return np.zeros(0, dtype=np.float32)
        x_old = np.linspace(0.0, 1.0, num=len(self._samples), endpoint=False)
        x_new = np.linspace(0.0, 1.0, num=n, endpoint=False)
        return np.interp(x_new, x_old, self._samples).astype(np.float32)

    def prepend(self, samples: np.ndarray, sr: int) -> np.ndarray:
        if not self.available():
            return samples
        alert = self._resample(sr)
        gap = np.zeros(int(sr * self.gap_ms / 1000.0), dtype=np.float32)
        return np.concatenate([alert, gap, np.asarray(samples, dtype=np.float32)])


class DispatchRelay:
    def __init__(self, cfg: dict, config_path: str = CONFIG_PATH):
        self.cfg = cfg
        self.config_path = config_path
        self.recent: deque = deque(maxlen=int((cfg.get("ui") or {}).get("recent_limit", 20)))
        self._running = threading.Event()
        self._loop_thread: threading.Thread | None = None
        self._proactive_thread: threading.Thread | None = None
        self._log_cb = None
        self.input_preview: deque = deque(maxlen=40)

        agency.ensure_agency_profiles(cfg)
        ag_cfg = cfg.get("agency", {}) or {}
        aid = agency.set_active_agency(ag_cfg.get("active", "lspd"))

        _flag_cfg = dict(cfg.get("flagging", {}) or {})
        _own_cs = (cfg.get("location", {}) or {}).get("callsigns", [])
        _flag_cfg["own_callsigns"] = _own_cs
        _flag_cfg["mdc_lookup"] = cfg.get("mdc_lookup", {}) or {}
        divisions.configure(cfg.get("divisions", {}) or {}, own_callsigns=_own_cs, agency_id=aid)
        geo.configure(cfg.get("geo", {}) or {})
        self.flagger = Flagger(_flag_cfg, agency_id=aid)
        self.brain = Brain(cfg.get("brain", {}) or {})
        self.dispatch_state = DispatchState(cfg.get("dispatch_ai", {}) or {}, agency_id=aid)
        self.dispatch_state.seed_own_units(_own_cs)
        self.radiofx = RadioFX(cfg.get("radiofx", {}))
        self.player = AudioPlayer(cfg.get("playback", {}))
        self.llm = LLMProcessor(cfg.get("llm", {}))
        self.alert = AlertSound(cfg.get("alert", {}), base_dir=SCRIPT_DIR)
        self.reporter = Reporter(
            cfg.get("reporting", {}),
            app_version=APP_VERSION,
            log=lambda m: self._log(m, report=False),
        )

        self.mdc = MDCManager(
            cfg.get("mdc_lookup", {}) or {},
            llm=self.llm,
            log=self._log,
            speak=self._speak_text,
        )

        self.tts: TTSEngine | None = None
        self.watcher: FileWatcher | None = None
        self.capture: CaptureEngine | None = None
        self._preview_cache: dict[tuple, tuple[np.ndarray, int]] = {}

        self._synth_seq = 0
        self._synth_lock = threading.Lock()
        self._synth_q: "queue.PriorityQueue" = queue.PriorityQueue(maxsize=32)
        self._synth_thread = threading.Thread(target=self._synth_worker, daemon=True)
        self._synth_thread.start()

        self.hotkeys = HotkeyManager(self.start, self.stop, log=self._log)
        self.apply_hotkeys()

    def set_log_callback(self, cb) -> None:
        self._log_cb = cb

    _ERROR_RE = re.compile(
        r"\b(?:error|errors|failed|failure|exception|traceback|crashed|"
        r"could not|cannot|unable to)\b",
        re.I,
    )
    _NO_REPORT_PREFIXES = ("DISPATCH:", "FLAGGED:", "MDC: ", "CHAT:", "RADIO:")

    def _log(self, msg: str, report: bool = True) -> None:
        line = f"[{datetime.now():%H:%M:%S}] {msg}"
        print(line, flush=True)
        if self._log_cb:
            try:
                self._log_cb(line)
            except Exception:
                pass
        if report and not str(msg).startswith(self._NO_REPORT_PREFIXES):
            if self._ERROR_RE.search(str(msg)):
                try:
                    self.reporter.report_error(line)
                except Exception:
                    pass

    def report_bug(
        self,
        message: str,
        contact: str = "",
        category: str = "Bug Report",
        severity: str = "Normal",
        diagnostics: str = "",
    ) -> tuple[bool, str]:
        try:
            return self.reporter.report_bug(
                message,
                contact=contact,
                category=category,
                severity=severity,
                diagnostics=diagnostics,
            )
        except Exception as e:
            return False, f"Could not send report: {e}"

    def _enqueue_synth(
        self,
        text: str,
        alert_ok: bool = True,
        priority: bool | None = None,
        urgency: str = "routine",
        force_play: bool = False,
    ) -> bool:
        rank = urgency_rank(urgency)
        if rank == 0:
            try:
                self.player.preempt_for_emergency()
            except Exception:
                pass
        with self._synth_lock:
            self._synth_seq += 1
            seq = self._synth_seq
        try:
            self._synth_q.put_nowait((rank, seq, text, alert_ok, priority, urgency, force_play))
            return True
        except queue.Full:
            return False

    def _speak_text(self, text: str, summary: str = "", alert: bool = True, force_play: bool = False) -> None:
        if not text or not text.strip():
            return
        aid = agency.active_agency_id()
        cleaned = strip_ten_codes(text) if aid == "lspd" else text
        text = spell_plates(cleaned)
        self._log(f"DISPATCH: {text}")
        self.recent.appendleft(
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "raw": summary or "[MDC]",
                "dispatch": text,
                "type": "mdc",
                "priority": False,
                "skipped": False,
            }
        )
        if not self._enqueue_synth(text, alert_ok=alert, priority=False, urgency="routine", force_play=force_play):
            self._log("Synth queue full -- dropped an MDC response.")

    def mdc_login(self) -> tuple[bool, str]:
        try:
            from modules.mdc_auth import login_interactive
            return login_interactive(self.cfg.get("mdc_lookup", {}), log=self._log)
        except Exception as e:
            return False, f"MDC login failed: {e}"

    def mdc_logout(self) -> tuple[bool, str]:
        try:
            from modules.mdc_auth import MDCSession
            ok, msg = MDCSession(self.cfg.get("mdc_lookup", {}), log=self._log).clear()
            self._log(f"MDC: {msg}")
            return ok, msg
        except Exception as e:
            return False, f"MDC logout failed: {e}"

    def mdc_status(self) -> dict:
        try:
            return self.mdc.status()
        except Exception:
            return {"enabled": False, "logged_in": False, "encryption": False, "session_ok": True}

    def mdc_status_text(self) -> str:
        try:
            return self.mdc.status_text()
        except Exception:
            return "Unavailable"

    def is_running(self) -> bool:
        return self._running.is_set()

    def _ensure_pipeline(self) -> None:
        if self.tts is None:
            self.tts = TTSEngine(self.cfg.get("tts", {}), log=self._log)

    def _input_cfg(self) -> dict:
        return dict(self.cfg.get("input_source", {}) or {})

    def _fingerprint(self) -> str:
        return str(self._input_cfg().get("server_fingerprint") or "GTA World")

    def _source(self) -> str:
        return str(self._input_cfg().get("source") or "auto")

    def _capture_mode(self) -> str:
        return str(self._input_cfg().get("capture") or "auto").strip().lower()

    def _capture_enabled(self) -> bool:
        return self._capture_mode() not in ("off", "no", "false", "0")

    def _start_capture(self) -> None:
        if not self._capture_enabled():
            return
        if self.capture is None:
            try:
                self.capture = CaptureEngine(
                    self._input_cfg(),
                    log=lambda m: self._log(m, report=False),
                )
            except Exception as e:
                self._log(f"Live capture unavailable: {e}", report=False)
                self.capture = None
                return
        try:
            self.capture.start()
        except Exception as e:
            self._log(f"Live capture could not start: {e}", report=False)

    def _stop_capture(self) -> None:
        if self.capture is not None:
            try:
                self.capture.stop()
            except Exception:
                pass

    def clear_chat_log(self) -> str:
        try:
            self.input_preview.clear()
        except Exception:
            pass
        cap = self.capture
        path = self.effective_chat_path()
        ours = bool(cap and path
                    and os.path.abspath(path) == os.path.abspath(cap.output_path))
        if ours:
            try:
                with open(cap.output_path, "w", encoding="utf-8", newline="\n"):
                    pass
                cap.reset_baseline()
            except OSError as e:
                self._log(f"Could not clear the chat log: {e}")
                return "error"
            self._log("Chat log cleared - starting fresh.")
            return "cleared"
        self._log("Chat view cleared. The log file belongs to another app, so it "
                  "was left alone.")
        return "view"

    def effective_chat_path(self) -> str:
        cap = self.capture
        if cap is not None and self._capture_enabled():
            if cap.attached:
                return cap.output_path
            fallback = self.chat_log_path()
            if fallback and os.path.isfile(fallback):
                return fallback
            return cap.output_path if os.path.isfile(cap.output_path) else ""
        return self.chat_log_path()

    def chat_log_path(self) -> str:
        cfg = self._input_cfg()
        path = str(cfg.get("path") or "").strip()
        if path and os.path.isfile(path):
            return path
        if cfg.get("auto_detect", True):
            found = autodetect_chat_path(self._fingerprint(), self._source())
            if found:
                return found
        return path

    def detect_chat_log(self) -> str:
        found = autodetect_chat_path(self._fingerprint(), self._source())
        if not found:
            self._log(
                "No chat log found. FiveM keeps no chat file of its own, so the "
                "app reads the GTA World Chat Log Assistant's session file. Run "
                "the assistant while FiveM is open - it writes "
                + expected_fivem_path()
                + " - then press Detect file again, or use Browse to pick it."
            )
            return ""
        self.set_chat_log_path(found)
        return found

    def set_chat_log_path(self, path: str) -> None:
        self.cfg.setdefault("input_source", {})["path"] = str(path or "")
        save_config(self.cfg, self.config_path)
        self._log(f"Chat log file set: {path}")

    def input_status_text(self) -> str:
        cap = self.capture
        if cap is not None and cap.attached:
            return f"Live capture: reading FiveM directly - {cap.output_path}"
        path = self.chat_log_path()
        if not path:
            if self._capture_enabled():
                return "Chat: waiting for FiveM - live capture is on, no log file set"
            return "Chat log: not set - press Detect"
        if not os.path.isfile(path):
            return f"Chat log: MISSING - {path}"
        return f"Chat log: {path}"

    def _has_target(self) -> bool:
        return bool(self.effective_chat_path())

    def start(self) -> None:
        if self._running.is_set():
            return
        self._start_capture()
        if not self._has_target():
            self._log(
                "No chat source yet. Start FiveM and the app will read its chat "
                "directly, or run the GTA World Chat Log Assistant and press "
                "Detect file on the Dashboard."
            )
            return
        try:
            self._ensure_pipeline()
        except Exception as e:
            self._log(f"Init error: {e}")
            return
        self._running.set()
        self._loop_thread = threading.Thread(target=self._loop, daemon=True)
        self._loop_thread.start()
        self._proactive_thread = threading.Thread(target=self._proactive_loop, daemon=True)
        self._proactive_thread.start()
        if getattr(self.flagger, "callsigns_unset", False):
            if getattr(self.flagger, "require_callsigns", False):
                self._log("No call signs set (strict mode ON), so 'own'-scoped traffic "
                          "will be ignored. Set Settings > Your call signs.")
            else:
                self._log("No call signs set, so every unit gets answered. Set "
                          "Settings > Your call signs to answer only yours.")
        self._log("Started.")

    def flush_audio(self) -> None:
        self._drain_synth_queue()
        self.player.flush()
        self._log("Audio queue cleared.")

    def stats(self) -> dict:
        bs = dict(getattr(self.brain, "stats", {}) or {})
        units = dict(getattr(self.brain, "units", {}) or {})
        cap = self.capture
        return {
            "running": self.is_running(),
            "playing": self.player.is_playing(),
            "queue": self.player.pending() + self._synth_q.qsize(),
            "evaluated": int(bs.get("evaluated", 0)),
            "broadcast": int(bs.get("broadcast", 0)),
            "suppressed": int(bs.get("suppressed", 0)),
            "priority": int(bs.get("priority", 0)),
            "updates": int(bs.get("updates", 0)),
            "units": units,
            "capture_attached": bool(cap is not None and cap.attached),
            "capture_lines": int(getattr(cap, "lines_written", 0)) if cap else 0,
        }

    def stop(self) -> None:
        if self._running.is_set():
            self._running.clear()
            self._drain_synth_queue()
            self.player.flush()
            self._stop_capture()
            self._log("Stopping...")

    def _drain_synth_queue(self) -> None:
        try:
            while True:
                self._synth_q.get_nowait()
                self._synth_q.task_done()
        except queue.Empty:
            pass

    def shutdown(self) -> None:
        self.stop()
        try:
            self.hotkeys.clear()
        except Exception:
            pass
        try:
            self.mdc.shutdown()
        except Exception:
            pass
        with self._synth_lock:
            self._synth_seq += 1
            seq = self._synth_seq
        try:
            self._synth_q.put_nowait((99, seq, None, False, False, "routine", False))
        except queue.Full:
            pass
        self.player.stop()

    def _proactive_loop(self) -> None:
        while self._running.is_set():
            try:
                actions = self.dispatch_state.poll_proactive_actions()
                for act in actions:
                    if not self._running.is_set():
                        break
                    txt = str(act.get("text") or "").strip()
                    if not txt:
                        continue
                    cur_aid = agency.active_agency_id()
                    if cur_aid == "lssd":
                        txt = radio_events.enforce_agency_vocabulary(txt, "lssd")
                    elif cur_aid == "lspd":
                        txt = strip_ten_codes(txt)
                    urg = str(act.get("urgency") or "routine")
                    prio = urg in ("priority", "emergency")
                    cs = act.get("callsign") or "Unit"
                    kind = act.get("kind") or "status_check"
                    self._log(f"PROACTIVE ({kind}) {cs}: {txt}", report=False)
                    self.recent.appendleft(
                        {
                            "time": datetime.now().strftime("%H:%M:%S"),
                            "raw": f"[{kind.upper()}] {cs}",
                            "dispatch": txt,
                            "type": "status_check",
                            "priority": prio,
                            "skipped": False,
                            "division": agency.active_agency().get("short"),
                        }
                    )
                    self._enqueue_synth(txt, alert_ok=prio, priority=prio, urgency=urg, force_play=False)
            except Exception as e:
                self._log(f"Proactive loop error: {e}", report=False)
            time.sleep(5.0)

    def _loop(self) -> None:
        watcher = None
        watched_path = ""
        next_check = 0.0
        while self._running.is_set():
            if time.time() >= next_check:
                next_check = time.time() + 2.0
                desired = self.effective_chat_path()
                if desired and desired != watched_path:
                    if watcher is not None:
                        try:
                            watcher.stop()
                        except Exception:
                            pass
                        watcher = None
                    cfg = self._input_cfg()
                    cfg["path"] = desired
                    cfg["auto_detect"] = False
                    try:
                        watcher = FileWatcher(cfg, log=self._log)
                        watcher.start()
                    except Exception as e:
                        self._log(f"Chat log error: {e}")
                        watcher = None
                        watched_path = ""
                        time.sleep(1.0)
                        continue
                    watched_path = desired
                    self.watcher = watcher
                    self._log(f"Watching chat log: {watcher.resolved_path}")
            if watcher is None:
                time.sleep(0.3)
                continue
            try:
                for frame in watcher.next_frames(timeout=0.4):
                    if not frame:
                        continue
                    self._note_input(frame)
                    for flag in self.flagger.process(strip_timestamps(frame)):
                        self._handle_flag(flag)
            except Exception as e:
                self._log(f"Loop error: {e}")
                time.sleep(0.5)
        if watcher is not None:
            try:
                watcher.stop()
            except Exception:
                pass
        self.watcher = None
        self._log("Stopped.")

    def _note_input(self, frame) -> None:
        try:
            msg = parse_block(frame)
        except Exception:
            return
        self.input_preview.append(str(msg))
    @staticmethod
    def _summary(flag: dict) -> str:
        if flag.get("type") == "call":
            inc = flag.get("incident") or "----"
            loc = flag.get("location") or "unknown"
            return f"Incident {inc}: {flag.get('situation', '')} @ {loc}"
        if flag.get("type") == "panic":
            who = flag.get("name") or flag.get("callsign") or "officer"
            loc = flag.get("location")
            return f"[PANIC] {who}" + (f" @ {loc}" if loc else "")
        if flag.get("type") == "cad":
            cs = flag.get("callsign") or "unit"
            return f"[CAD] {cs}: update {flag.get('what', 'CAD')}"
        if flag.get("type") == "code6":
            cs = flag.get("callsign") or "unit"
            loc = flag.get("location")
            return f"[CODE 6] {cs}" + (f" @ {loc}" if loc else "")
        if flag.get("type") == "code7":
            cs = flag.get("callsign") or "unit"
            loc = flag.get("location")
            return f"[CODE 7] {cs}" + (f" @ {loc}" if loc else "")
        if flag.get("type") == "clear":
            cs = flag.get("callsign") or "unit"
            if flag.get("start_of_watch") and (flag.get("station") or flag.get("location")):
                return f"[START WATCH] {cs} from {flag.get('station') or flag.get('location')}"
            return f"[CLEAR] {cs}"
        if flag.get("type") == "channel_request":
            tgt = flag.get("target_callsign") or flag.get("callsign") or "unit"
            req = flag.get("requester_callsign")
            ch = flag.get("channel") or "tactical"
            return f"[CHAN REQ] {req} -> {tgt} on {ch}" if req else f"[CHAN REQ] {tgt} -> {ch}"
        if flag.get("type") == "opg":
            cs = flag.get("callsign") or "unit"
            eq = flag.get("equipment") or "unit"
            loc = flag.get("location")
            return f"[OPG] {cs}: {eq}" + (f" @ {loc}" if loc else "")
        if flag.get("type") == "eow":
            cs = flag.get("callsign") or "unit"
            return f"[EOW] {cs}"
        if flag.get("type") == "out_status":
            cs = flag.get("callsign") or "unit"
            mode = str(flag.get("mode") or "to").upper()
            loc = flag.get("location") or "unknown"
            dest = flag.get("destination")
            if dest:
                return f"[OUT {mode}] {cs} @ {loc} -> {dest}"
            return f"[OUT {mode}] {cs} @ {loc}"
        if flag.get("type") == "responding":
            cs = flag.get("callsign") or "unit"
            rm = str(flag.get("response_mode") or "routine").upper()
            where = flag.get("location") or ("last call" if flag.get("refers_to") == "last_call" else "scene")
            return f"[RESPONDING {rm}] {cs} -> {where}"
        if flag.get("type") == "alarm":
            kind = flag.get("alarm") or "property"
            model = flag.get("model")
            loc = flag.get("location") or "unknown"
            what = f"{kind} ({model})" if model else kind
            return f"[ALARM] {what} @ {loc}"
        if flag.get("type") == "mdc":
            cs = flag.get("callsign") or "unit"
            return f"[MDC {flag.get('lookup', '?')}] {cs}: {flag.get('target', '')}"
        if flag.get("type") == "radio":
            cs = flag.get("callsign")
            prefix = f"[RADIO {cs}] " if cs else "[RADIO] "
            return prefix + flag.get("body", "")
        return flag.get("body", "")

    def _handle_flag(self, flag: dict, force_play: bool = False) -> None:
        summary = self._summary(flag)
        ftype = flag.get("type", "chat") if isinstance(flag, dict) else "chat"
        aid = agency.active_agency_id()

        if ftype == "unit_ack":
            self.dispatch_state.record_unit_event(
                flag.get("callsign"),
                "unit_ack",
                raw_text=flag.get("raw"),
            )
            self._log(f"UNIT ACK: {flag.get('callsign')} acknowledged.", report=False)
            return

        self._log(f"FLAGGED: {summary}")

        if ftype in ("code6", "clear", "code7", "eow", "panic", "cad", "out_status", "responding", "channel_request", "radio"):
            cs_ev = (
                flag.get("requester_callsign") or flag.get("callsign")
                if ftype == "channel_request"
                else flag.get("callsign")
            )
            inc_id_arg = None
            if ftype == "responding" and flag.get("refers_to") == "last_call":
                res_ctx = self.dispatch_state.resolve_last_incident(cs_ev)
                flag = dict(flag, incident_context=res_ctx)
                if res_ctx.get("status") == "matched" and res_ctx.get("incident") is not None:
                    inc_id_arg = res_ctx["incident"].incident_id
            self.dispatch_state.record_unit_event(
                cs_ev,
                ftype,
                location=flag.get("location"),
                code6_variant=flag.get("code6_variant") or "6",
                subcode=flag.get("subcode") or flag.get("mode"),
                details=flag.get("details"),
                raw_text=flag.get("raw") or flag.get("body"),
                incident_id=inc_id_arg,
            )

        verdict = None
        if getattr(self, "brain", None) is not None:
            try:
                verdict = self.brain.evaluate(flag)
            except Exception as e:
                self._log(f"Brain error: {e}")
                verdict = None
        if verdict is not None and not verdict.broadcast:
            self._log(f"SKIPPED by brain ({verdict.reason}): no TTS.")
            self.recent.appendleft(
                {
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "raw": summary,
                    "dispatch": f"(skipped: {verdict.reason})",
                    "type": ftype,
                    "priority": False,
                    "skipped": True,
                    "reason": verdict.reason,
                }
            )
            return

        if isinstance(flag, dict) and flag.get("type") == "mdc":
            try:
                self.mdc.handle(flag)
            except Exception as e:
                self._log(f"MDC error: {e}")
            return

        if isinstance(flag, dict) and verdict is not None:
            if verdict.is_update:
                flag = dict(flag, is_update=True)
            if verdict.division:
                flag = dict(flag, division=verdict.division, station_id=verdict.station_id)
            if verdict.nearby_units:
                own = set(getattr(self.flagger, "own_callsigns", []) or [])
                if own:
                    near = [
                        u for u in verdict.nearby_units
                        if self.flagger._norm_callsign(u) in own
                    ]
                else:
                    near = verdict.nearby_units
                if near:
                    flag = dict(flag, nearby_units=near)

        inc = None
        assignment = None
        if isinstance(flag, dict):
            inc, assignment = self.dispatch_state.register_incident(flag, verdict)
            flag = dict(
                flag,
                assignment=assignment,
                ai_context=self.dispatch_state.build_ai_context(flag, inc, assignment),
                urgency=inc.urgency,
            )

        try:
            dispatch = self.llm.process(flag)
        except Exception as e:
            self._log(f"LLM error: {e}")
            dispatch = summary
        if not dispatch or not dispatch.strip():
            self._log("SKIPPED (non-emergency / landline): no TTS.")
            self.recent.appendleft(
                {
                    "time": datetime.now().strftime("%H:%M:%S"),
                    "raw": summary,
                    "dispatch": "(skipped: non-emergency)",
                    "type": ftype,
                    "priority": False,
                    "skipped": True,
                    "reason": "non-emergency",
                }
            )
            return
        try:
            from modules.llm import dispatch_priority
            priority = dispatch_priority(dispatch)
        except Exception:
            priority = None
        if priority is None and verdict is not None:
            priority = bool(verdict.priority)
        urgency = (flag.get("urgency") if isinstance(flag, dict) else None) or ("priority" if priority else "routine")
        if priority and urgency == "routine":
            urgency = "priority"
        cleaned_disp = strip_ten_codes(dispatch) if aid == "lspd" else radio_events.enforce_agency_vocabulary(dispatch, aid)
        dispatch = spell_plates(cleaned_disp)
        self._log(
            f"DISPATCH: {dispatch}  [urgency={urgency}, priority={priority}]"
            if self.cfg.get("ui", {}).get("debug")
            else f"DISPATCH: {dispatch}"
        )
        loc_for_rd = (flag.get("location") if isinstance(flag, dict) else None) or ""
        rd_code = geo.rd_for(loc_for_rd) if loc_for_rd else ""
        self.recent.appendleft(
            {
                "time": datetime.now().strftime("%H:%M:%S"),
                "raw": summary,
                "dispatch": dispatch,
                "type": ftype,
                "priority": bool(priority),
                "urgency": urgency,
                "skipped": False,
                "is_update": bool(verdict.is_update) if verdict else False,
                "division": (inc.division_name if inc else None) or (verdict.division if verdict else None),
                "station_id": verdict.station_id if verdict else None,
                "rd": rd_code,
                "assigned_unit": (assignment or {}).get("unit") if isinstance(assignment, dict) else None,
            }
        )
        if not self._enqueue_synth(dispatch, alert_ok=True, priority=priority, urgency=urgency, force_play=force_play):
            self._log("Synth queue full -- dropped a call.")

    def _is_priority(self, text: str, priority=None) -> bool:
        if priority is not None:
            return bool(priority)
        try:
            from modules.llm import dispatch_priority
            decided = dispatch_priority(text)
        except Exception:
            decided = None
        return bool(decided)

    def _should_alert(self, text: str, priority=None) -> bool:
        alert_cfg = self.cfg.get("alert", {}) or {}
        if not alert_cfg.get("enabled", True):
            return False
        scope = str(alert_cfg.get("scope", "all")).lower()
        if scope.startswith("prio") or scope in ("code3", "urgent", "high"):
            return self._is_priority(text, priority)
        return True

    def speak_test(self) -> None:
        sample = {
            "type": "call",
            "incident": "7023",
            "situation": "459 in progress. Audible residential alarm triggered. Suspects reported on scene.",
            "location": "Hawick and Spanish",
            "raw": "Incident 7023: 459 in progress. Audible residential alarm triggered. Suspects reported on scene. @ Hawick and Spanish",
        }
        try:
            self._ensure_pipeline()
        except Exception as e:
            self._log(f"Init error: {e}")
            return
        self._handle_flag(sample, force_play=True)

    def preview_radio_profile(
        self,
        radiofx_cfg: dict | None = None,
        playback_cfg: dict | None = None,
        include_alert: bool = True,
        tts_cfg: dict | None = None,
        urgency: str = "elevated",
    ) -> None:
        aid = agency.active_agency_id()
        active_tts_cfg = tts_cfg if tts_cfg is not None else (self.cfg.get("tts", {}) or {})
        if aid == "lssd":
            sample_text = (
                "113A, 10-23 for a West County 459 at Paleto Boulevard, Paleto Boulevard. "
                "R D 1312, Code 3, 10-4 to acknowledge."
            )
        else:
            sample_text = (
                "2SL42, respond to a 211 armed robbery at Del Perro Freeway, Del Perro Freeway. "
                "R D 2412, Code 3, confirm copy and respond."
            )
        norm_text = normalize_for_speech(sample_text, agency_id=aid, urgency=urgency)
        norm_sig = hashlib.sha1(norm_text.encode("utf-8", errors="ignore")).hexdigest()[:12]
        prov = str(active_tts_cfg.get("provider", "edge"))
        if prov == "elevenlabs":
            el = active_tts_cfg.get("elevenlabs", {}) or {}
            key_tail = str(el.get("api_key") or "")[-6:]
            cache_key = (aid, urgency, norm_sig, prov, el.get("voice_id", ""), el.get("model_id", "eleven_v4"), key_tail)
        elif prov == "google":
            gc = active_tts_cfg.get("google", {}) or {}
            cache_key = (aid, urgency, norm_sig, prov, gc.get("voice_name", ""), gc.get("language_code", "en-US"))
        elif prov == "edge":
            ec = active_tts_cfg.get("edge", {}) or {}
            cache_key = (aid, urgency, norm_sig, prov, ec.get("voice", ""), ec.get("rate", "+0%"))
        else:
            cache_key = (aid, urgency, norm_sig, prov)

        cached = self._preview_cache.get(cache_key)
        if cached is None:
            try:
                if tts_cfg is not None:
                    engine = TTSEngine(active_tts_cfg, log=self._log)
                else:
                    self._ensure_pipeline()
                    engine = self.tts
            except Exception as e:
                self._log(f"Preview init error: {e}")
                return
            try:
                samples, sr = engine.synthesize(sample_text, urgency=urgency, agency_id=aid)
            except Exception as e:
                self._log(f"Preview TTS error: {e}")
                return
            if engine.last_used_provider == prov:
                self._preview_cache[cache_key] = (samples, sr)
        else:
            samples, sr = cached

        fx = RadioFX(radiofx_cfg if radiofx_cfg is not None else (self.cfg.get("radiofx") or {}))
        out, out_sr = fx.apply(samples.copy(), sr)
        if include_alert and self.alert.available():
            out = self.alert.prepend(out, out_sr)
        if playback_cfg:
            self.player.update_config(playback_cfg)
        self.player.flush()
        self.player.enqueue(out, out_sr, rank=0)

    def simulate_line(self, raw_text: str, speak: bool = True) -> list[dict]:
        lines = [ln for ln in str(raw_text or "").splitlines() if ln.strip()]
        if not lines:
            return []
        try:
            if speak:
                self._ensure_pipeline()
        except Exception as e:
            self._log(f"Init error: {e}")
            return []
        self._note_input(lines)
        stripped = strip_timestamps(lines)
        flags = self.flagger.process(stripped, simulate=False)
        if not flags:
            reason = getattr(self.flagger, "_last_skip_reason", None)
            bypassable = bool(getattr(self.flagger, "_last_skip_bypassable", False))
            if bypassable:
                flags = self.flagger.process(stripped, simulate=True)
                if flags:
                    self._log(f"TEST: Simulating despite live filter ({reason}).")
            if not flags:
                suffix = f" ({reason})" if reason else ""
                self._log(f"TEST: Nothing flagged for: {lines[0][:90]}{suffix}")
                return []
        for flag in flags:
            if speak:
                self._handle_flag(flag, force_play=True)
            else:
                summary = self._summary(flag)
                self._log(f"TEST FLAGGED: {summary}")
        return flags

    def replay_dispatch(self, text: str, priority: bool = False) -> None:
        if not text or not text.strip():
            return
        try:
            self._ensure_pipeline()
        except Exception as e:
            self._log(f"Init error: {e}")
            return
        urg = "priority" if priority else "routine"
        if not self._enqueue_synth(text, alert_ok=True, priority=priority, urgency=urg, force_play=True):
            self._log("Synth queue full -- could not replay.")

    def _synth_worker(self) -> None:
        while True:
            item = self._synth_q.get()
            try:
                if not isinstance(item, tuple) or len(item) < 7:
                    if item is None:
                        break
                    continue
                rank, _seq, text, alert_ok, priority, urgency, force_play = item
                if text is None:
                    break
                if self.tts is None:
                    self._ensure_pipeline()
                is_prio = self._is_priority(text, priority)
                eff_urg = urgency or ("priority" if is_prio else "routine")
                samples, sr = self.tts.synthesize(
                    text,
                    priority=is_prio,
                    urgency=eff_urg,
                    agency_id=agency.active_agency_id(),
                )
                samples, sr = self.radiofx.apply(samples, sr)
                if alert_ok and self._should_alert(text, priority):
                    samples = self.alert.prepend(samples, sr)
                if not force_play and not self._running.is_set():
                    continue
                if not self.player.enqueue(samples, sr, rank=rank):
                    self._log("Playback queue full -- dropped a call.")
            except Exception as e:
                self._log(f"TTS/FX error: {e}")
            finally:
                self._synth_q.task_done()

    def switch_agency(self, agency_id: str) -> str:
        new_aid = agency.load_agency_profile(self.cfg, agency_id)
        try:
            save_config(self.cfg, self.config_path)
        except Exception:
            pass
        self.apply_config()
        self._log(f"Switched active agency template to {agency.get_agency(new_aid)['name']} ({new_aid.upper()}).")
        return new_aid

    def apply_config(self) -> None:
        ag_cfg = self.cfg.get("agency", {}) or {}
        aid = agency.set_active_agency(ag_cfg.get("active", "lspd"))
        agency.save_active_profile(self.cfg)
        _flag_cfg = dict(self.cfg.get("flagging", {}) or {})
        _own_cs = (self.cfg.get("location", {}) or {}).get("callsigns", [])
        _flag_cfg["own_callsigns"] = _own_cs
        _flag_cfg["mdc_lookup"] = self.cfg.get("mdc_lookup", {}) or {}
        divisions.configure(self.cfg.get("divisions", {}) or {}, own_callsigns=_own_cs, agency_id=aid)
        geo.configure(self.cfg.get("geo", {}) or {})
        self.flagger = Flagger(_flag_cfg, agency_id=aid)
        prev_units = dict(getattr(self.brain, "units", {}) or {})
        self.brain = Brain(self.cfg.get("brain", {}) or {})
        self.brain.units.update(prev_units)
        self.dispatch_state.configure(self.cfg.get("dispatch_ai", {}) or {}, agency_id=aid)
        self.dispatch_state.seed_own_units(_own_cs)
        self.radiofx = RadioFX(self.cfg.get("radiofx", {}))
        self.player.update_config(self.cfg.get("playback", {}))
        self.llm = LLMProcessor(self.cfg.get("llm", {}))
        self.alert = AlertSound(self.cfg.get("alert", {}), base_dir=SCRIPT_DIR)
        self.reporter = Reporter(
            self.cfg.get("reporting", {}),
            app_version=APP_VERSION,
            log=lambda m: self._log(m, report=False),
        )
        try:
            if getattr(self, "mdc", None):
                self.mdc.shutdown()
        except Exception:
            pass
        self.mdc = MDCManager(
            self.cfg.get("mdc_lookup", {}),
            llm=self.llm,
            log=self._log,
            speak=self._speak_text,
        )
        self.tts = None
        self._preview_cache.clear()
        if self._running.is_set():
            try:
                self._ensure_pipeline()
            except Exception as e:
                self._log(f"Pipeline reinit error: {e}")
        try:
            limit = int((self.cfg.get("ui") or {}).get("recent_limit", 20))
            self.recent = deque(self.recent, maxlen=limit)
        except Exception:
            pass
        self.apply_hotkeys()
        self._log("Settings applied live.")

    def apply_hotkeys(self) -> None:
        hk = self.cfg.get("hotkeys", {}) or {}
        mgr = getattr(self, "hotkeys", None)
        if mgr is None:
            return
        mgr.apply(
            start_key=str(hk.get("start") or "").strip(),
            stop_key=str(hk.get("stop") or "").strip(),
            enabled=bool(hk.get("enabled", True)),
        )


def run_cli(relay: DispatchRelay) -> None:
    if not relay._has_target():
        print("No chat log file set; trying to detect it...")
        if not relay.detect_chat_log():
            print("Could not find a chat log. Run the GTA World Chat Log "
                  "Assistant while FiveM is open, or set input_source.path "
                  "in config.yaml.")
            return
    relay.start()
    if not relay.is_running():
        return
    print("Running. Press Ctrl+C to stop.")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print()
    finally:
        relay.shutdown()


def run_gui(relay: DispatchRelay) -> None:
    try:
        from modules.gui_app import run_app
        run_app(relay, save_config)
        return
    except Exception as e:
        print(f"Modern UI unavailable ({e}); using the classic UI.")
    run_gui_legacy(relay)


def run_gui_legacy(relay: DispatchRelay) -> None:
    import tkinter as tk
    from tkinter import scrolledtext

    accent, fg, bg, panel, sub = "#ff7a00", "#eaeaea", "#161616", "#0e0e0e", "#9a9a9a"

    root = tk.Tk()
    root.title("911 Dispatch Relay")
    root.geometry("640x620")
    root.configure(bg=bg)
    root.minsize(560, 540)

    header = tk.Frame(root, bg=bg)
    header.pack(fill="x", pady=(12, 2))
    tk.Label(header, text="\U0001F6A8  911 DISPATCH RELAY", fg=accent, bg=bg,
             font=("Consolas", 17, "bold")).pack()
    tk.Label(header, text="local chat-log dispatch  \u2022  audio to your speakers only",
             fg=sub, bg=bg, font=("Segoe UI", 9)).pack()

    status_var = tk.StringVar(value="\u25cb Idle")
    status_lbl = tk.Label(root, textvariable=status_var, fg=fg, bg=bg, font=("Consolas", 11, "bold"))
    status_lbl.pack(pady=(8, 4))

    target_var = tk.StringVar(value="")
    tk.Label(root, textvariable=target_var, fg=sub, bg=bg, font=("Consolas", 9)).pack(pady=(0, 4))

    def refresh_target():
        target_var.set(relay.input_status_text())

    btns = tk.Frame(root, bg=bg)
    btns.pack(pady=8)

    def styled(parent, text, cmd, primary=False, width=13):
        return tk.Button(parent, text=text, width=width, relief="flat", cursor="hand2",
                         bg=accent if primary else "#2a2a2a", fg="#111" if primary else fg,
                         activebackground="#ffa04d" if primary else "#3a3a3a",
                         font=("Segoe UI", 10, "bold"), command=cmd)

    def do_detect():
        threading.Thread(target=lambda: (relay.detect_chat_log(),
                                         root.after(0, refresh_target)),
                         daemon=True).start()

    def do_start():
        relay.start()

    def do_test():
        threading.Thread(target=relay.speak_test, daemon=True).start()

    styled(btns, "\u25b6 Start", do_start, primary=True, width=11).grid(row=0, column=0, padx=4)
    styled(btns, "\u25a0 Stop", relay.stop, width=9).grid(row=0, column=1, padx=4)
    styled(btns, "\u2316 Detect log", do_detect, width=13).grid(row=0, column=2, padx=4)
    styled(btns, "\U0001F50A Test", do_test, width=9).grid(row=0, column=3, padx=4)

    tk.Label(root, text="Recent calls", fg=accent, bg=bg,
             font=("Consolas", 11, "bold")).pack(anchor="w", padx=14, pady=(6, 0))
    recent_box = scrolledtext.ScrolledText(root, height=9, bg=panel, fg=fg, insertbackground=fg,
                                           font=("Consolas", 9), relief="flat", borderwidth=6)
    recent_box.pack(fill="both", expand=False, padx=14, pady=4)

    log_head = tk.Frame(root, bg=bg)
    log_head.pack(fill="x", padx=14)
    tk.Label(log_head, text="Log", fg=accent, bg=bg, font=("Consolas", 11, "bold")).pack(side="left")
    log_lines: deque = deque(maxlen=300)
    tk.Button(log_head, text="clear", relief="flat", bg=bg, fg=sub, cursor="hand2",
              font=("Segoe UI", 8), command=lambda: log_lines.clear()).pack(side="right")

    log_box = scrolledtext.ScrolledText(root, height=8, bg=panel, fg="#9fe89f", insertbackground=fg,
                                        font=("Consolas", 9), relief="flat", borderwidth=6)
    log_box.pack(fill="both", expand=True, padx=14, pady=(4, 12))
    relay.set_log_callback(log_lines.append)

    def refresh():
        running = relay.is_running()
        status_var.set(("\u25cf RUNNING" if running else "\u25cb Idle") + f"    |    play queue: {relay.player.pending()}")
        status_lbl.config(fg="#7dff7d" if running else fg)
        recent_box.delete("1.0", "end")
        for item in list(relay.recent):
            recent_box.insert("end", f"[{item['time']}] {item['raw']}\n")
            if item["dispatch"]:
                recent_box.insert("end", f"    \u2192 {item['dispatch']}\n")
        log_box.delete("1.0", "end")
        log_box.insert("end", "\n".join(log_lines))
        log_box.see("end")
        root.after(700, refresh)

    def on_close():
        relay.shutdown()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    refresh_target()
    refresh()
    root.mainloop()


def main() -> None:
    parser = argparse.ArgumentParser(description="911 Dispatch Relay")
    parser.add_argument("--detect", action="store_true",
                        help="Locate the FiveM (or RAGE MP) chat log, save it to the config, and exit")
    parser.add_argument("--cli", action="store_true", help="Run headless (no GUI)")
    parser.add_argument("--config", default=CONFIG_PATH, help="Path to config.yaml")
    args = parser.parse_args()

    cfg = load_config(args.config)
    relay = DispatchRelay(cfg, config_path=args.config)

    if args.detect:
        found = relay.detect_chat_log()
        print(f"Chat log: {found}" if found else "No chat log found.")
        return

    mode = "cli" if args.cli else (cfg.get("ui") or {}).get("mode", "gui")
    if mode == "cli":
        run_cli(relay)
    else:
        try:
            run_gui(relay)
        except Exception as e:
            print(f"GUI unavailable ({e}); falling back to CLI.")
            run_cli(relay)


if __name__ == "__main__":
    main()
