from __future__ import annotations

import io
import os
import re
import tempfile
import threading

import numpy as np

from modules import agency as _agency
from modules.speech_norm import (
    build_google_ssml,
    get_delivery_profile,
    normalize_for_speech,
)

ELEVENLABS_TTS_URL = "https://api.elevenlabs.io/v1/text-to-speech/"
ELEVENLABS_MODELS_URL = "https://api.elevenlabs.io/v1/models"

ELEVENLABS_MODELS = [
    "eleven_v4",
    "eleven_v4_turbo",
    "eleven_v3",
    "eleven_flash_v2_5",
    "eleven_flash_v2",
    "eleven_multilingual_v2",
]

_DEPRECATED_ELEVENLABS_MODELS = {
    "eleven_turbo_v2",
    "eleven_turbo_v2_5",
    "eleven_monolingual_v1",
}

_ELEVENLABS_FALLBACK_MODELS = (
    "eleven_flash_v2_5",
    "eleven_multilingual_v2",
)


def _extract_el_error(resp) -> str:
    try:
        body = resp.json()
        det = body.get("detail") if isinstance(body, dict) else None
        if isinstance(det, dict):
            msg = det.get("message") or det.get("status") or ""
            if msg:
                return str(msg).strip()
        elif isinstance(det, str) and det.strip():
            return det.strip()
    except Exception:
        pass
    txt = (getattr(resp, "text", "") or "").strip()
    return txt[:220] if txt else f"HTTP {getattr(resp, 'status_code', '?')}"

EDGE_VOICES = [
    "en-US-AriaNeural",
    "en-US-JennyNeural",
    "en-US-MichelleNeural",
    "en-US-AvaNeural",
    "en-US-GuyNeural",
    "en-US-AndrewNeural",
    "en-US-ChristopherNeural",
    "en-US-EricNeural",
    "en-GB-SoniaNeural",
    "en-GB-RyanNeural",
]

GOOGLE_VOICES = [
    "en-US-Neural2-F",
    "en-US-Neural2-C",
    "en-US-Neural2-E",
    "en-US-Neural2-G",
    "en-US-Neural2-H",
    "en-US-Neural2-D",
    "en-US-Neural2-A",
    "en-US-Wavenet-F",
    "en-US-Wavenet-D",
    "en-US-Studio-O",
    "en-US-Studio-Q",
]


def fetch_elevenlabs_models(api_key: str, timeout: int = 10) -> tuple[bool, list[str], str]:
    import requests

    key = str(api_key or "").strip() or os.getenv("ELEVENLABS_API_KEY", "").strip()
    if not key:
        return False, list(ELEVENLABS_MODELS), "Enter your ElevenLabs API key first to fetch live models."
    try:
        resp = requests.get(
            ELEVENLABS_MODELS_URL,
            headers={"xi-api-key": key, "accept": "application/json"},
            timeout=timeout,
        )
        if resp.status_code == 401:
            return False, list(ELEVENLABS_MODELS), "ElevenLabs rejected the API key (401)."
        if resp.status_code >= 400:
            return False, list(ELEVENLABS_MODELS), f"Could not fetch models ({resp.status_code}: {_extract_el_error(resp)}); using built-in list."
        data = resp.json()
        ids: list[str] = []
        if isinstance(data, list):
            for item in data:
                if not isinstance(item, dict):
                    continue
                if item.get("can_do_text_to_speech", True):
                    mid = str(item.get("model_id") or "").strip()
                    if mid and mid not in ids:
                        ids.append(mid)
        if not ids:
            return False, list(ELEVENLABS_MODELS), "No TTS models returned; using built-in list."
        if "eleven_v4" in ids:
            ids.remove("eleven_v4")
            ids.insert(0, "eleven_v4")
        return True, ids, f"Loaded {len(ids)} TTS models from ElevenLabs."
    except Exception as exc:
        return False, list(ELEVENLABS_MODELS), f"Could not fetch models ({exc}); using built-in list."

_FFMPEG_READY = False

_DIGIT_WORDS = {
    "0": "oh",
    "1": "one",
    "2": "two",
    "3": "three",
    "4": "four",
    "5": "five",
    "6": "six",
    "7": "seven",
    "8": "eight",
    "9": "nine",
}


_CS_TOKEN_RE = re.compile(r"\b(\d{1,2})([A-Za-z]{2,4})(\d{1,3})\b")


def verbalize_numbers(text: str, agency_id: str | None = None) -> str:
    if not text:
        return text
    return normalize_for_speech(text, urgency="routine", agency_id=agency_id)


_SPEAK_STRIP = re.compile(r"[|\\/\[\]{}<>~^_=+*#@]+")

_EXCLAIM_RE = re.compile(r"!+")
_QUESTION_RUN_RE = re.compile(r"\?{2,}")
_ELLIPSIS_RE = re.compile(r"\.{2,}")
_DASH_RUN_RE = re.compile(r"\s*--+\s*")
_CAPS_WORD_RE = re.compile(r"\b(?![AI]\b)[A-Z]{3,}\b")
_KEEP_CAPS = {
    "RD", "TAC", "EMS", "LSPD", "LSSD", "PD", "FD", "ADW", "GTA", "DUI",
    "BOLO", "APB", "RP", "AKA", "ETA", "CHP", "SWAT", "K9", "MDC", "MDT",
}


def _flatten_caps(match: "re.Match") -> str:
    word = match.group(0)
    if word in _KEEP_CAPS:
        return word
    return word.capitalize()


def clean_for_speech(text: str) -> str:
    if not text:
        return text
    t = _SPEAK_STRIP.sub(" ", text)
    t = re.sub(r"\s*&\s*", " and ", t)
    t = _EXCLAIM_RE.sub("!", t)
    t = _QUESTION_RUN_RE.sub("?", t)
    t = _ELLIPSIS_RE.sub(".", t)
    t = _DASH_RUN_RE.sub(", ", t)
    t = _CAPS_WORD_RE.sub(_flatten_caps, t)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


OUTPUT_SR = 24000
_TARGET_RMS = 0.08
_PEAK_CEILING = 0.97


def resample_to(samples: np.ndarray, sr: int, target_sr: int = OUTPUT_SR):
    if samples is None or len(samples) == 0:
        return np.zeros(0, dtype=np.float32), target_sr
    if not sr or sr <= 0 or sr == target_sr:
        return samples.astype(np.float32), target_sr or sr
    duration = len(samples) / float(sr)
    n_out = max(1, int(round(duration * target_sr)))
    src_idx = np.linspace(0.0, len(samples) - 1, num=n_out, dtype=np.float64)
    out = np.interp(src_idx, np.arange(len(samples), dtype=np.float64), samples)
    return out.astype(np.float32), target_sr


def _tighten_pauses(
    samples: np.ndarray,
    sr: int,
    max_pause_ms: float = 220.0,
    edge_ms: float = 25.0,
    min_trim_ms: float | None = None,
) -> np.ndarray:
    if samples is None or len(samples) == 0 or sr <= 0:
        return samples
    x = np.nan_to_num(samples.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    peak = float(np.max(np.abs(x)))
    if peak < 1e-4:
        return x
    blk = max(16, int(round(0.010 * sr)))
    n_blk = len(x) // blk
    if n_blk < 4:
        return x
    frames = x[: n_blk * blk].reshape(n_blk, blk)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-12)
    thresh = max(0.0012, peak * 0.006)
    active = rms >= thresh
    if not np.any(active):
        return x

    first_blk = int(np.argmax(active))
    last_blk = int(n_blk - 1 - np.argmax(active[::-1]))
    edge_samp = max(0, int(round(edge_ms * 0.001 * sr)))
    start_s = max(0, first_blk * blk - edge_samp)
    end_s = min(len(x), (last_blk + 1) * blk + edge_samp)
    x = x[start_s:end_s].copy()

    clip_fade = min(len(x) // 8, max(8, int(round(0.006 * sr))))
    if clip_fade > 4:
        in_r = np.linspace(0.0, 1.0, clip_fade, dtype=np.float32)
        x[:clip_fade] *= in_r
        x[-clip_fade:] *= in_r[::-1]

    n_blk2 = len(x) // blk
    if n_blk2 < 4:
        return x
    rms2 = np.sqrt(np.mean(x[: n_blk2 * blk].reshape(n_blk2, blk) ** 2, axis=1) + 1e-12)
    silent = rms2 < thresh
    keep_blk = max(2, int(round(max_pause_ms / 10.0)))
    trigger_ms = float(min_trim_ms) if min_trim_ms is not None else max(max_pause_ms + 90.0, 260.0)
    trigger_blk = max(keep_blk + 2, int(round(trigger_ms / 10.0)))
    xfade = max(16, int(round(0.024 * sr)))
    xf_blk = max(1, (xfade + blk - 1) // blk)

    out_parts: list[np.ndarray] = []
    i = 0
    while i < n_blk2:
        if not silent[i]:
            j = i
            while j < n_blk2 and not silent[j]:
                j += 1
            out_parts.append(x[i * blk : j * blk])
            i = j
        else:
            j = i
            while j < n_blk2 and silent[j]:
                j += 1
            run = j - i
            if run <= trigger_blk:
                out_parts.append(x[i * blk : j * blk])
            else:
                eff_keep = min(run - 1, keep_blk + xf_blk)
                keep_a = max(1, eff_keep // 2)
                keep_b = max(1, eff_keep - keep_a)
                seg_a = x[i * blk : (i + keep_a) * blk]
                seg_b = x[(j - keep_b) * blk : j * blk]
                ov = min(xfade, len(seg_a), len(seg_b))
                if ov >= 8:
                    ramp = 0.5 * (1.0 - np.cos(np.pi * np.arange(ov, dtype=np.float32) / ov))
                    blended = seg_a[-ov:] * (1.0 - ramp) + seg_b[:ov] * ramp
                    if len(seg_a) > ov:
                        out_parts.append(seg_a[:-ov])
                    out_parts.append(blended)
                    if len(seg_b) > ov:
                        out_parts.append(seg_b[ov:])
                else:
                    out_parts.append(seg_a)
                    out_parts.append(seg_b)
            i = j
    rem = len(x) - n_blk2 * blk
    if rem > 0:
        out_parts.append(x[n_blk2 * blk :])
    return np.concatenate(out_parts).astype(np.float32) if out_parts else x


def _wsola_time_stretch(samples: np.ndarray, sr: int, rate: float) -> np.ndarray:
    if samples is None or len(samples) == 0 or sr <= 0 or abs(rate - 1.0) < 0.025:
        return samples.astype(np.float32) if samples is not None else np.zeros(0, dtype=np.float32)
    rate = float(np.clip(rate, 0.80, 1.35))
    x = np.nan_to_num(samples.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    win_len = max(256, int(round(0.032 * sr)))
    if win_len % 2 != 0:
        win_len += 1
    syn_hop = win_len // 2
    if len(x) < win_len * 2:
        return x
    win = (0.5 - 0.5 * np.cos(2.0 * np.pi * np.arange(win_len, dtype=np.float32) / win_len)).astype(np.float32)
    ana_hop = max(1, int(round(syn_hop * rate)))
    tol = max(32, int(round(0.010 * sr)))

    out_len = max(win_len, int(round(len(x) / rate)) + win_len)
    out = np.zeros(out_len, dtype=np.float32)
    norm = np.zeros(out_len, dtype=np.float32)

    out[:syn_hop] = x[:syn_hop]
    norm[:syn_hop] = 1.0
    out[syn_hop:win_len] += x[syn_hop:win_len] * win[syn_hop:]
    norm[syn_hop:win_len] += win[syn_hop:]

    out_pos = syn_hop
    ana_pos = ana_hop
    prev_ana = 0

    while ana_pos + win_len <= len(x) and out_pos + win_len <= out_len:
        nat_start = prev_ana + syn_hop
        best_pos = ana_pos
        if nat_start + syn_hop <= len(x):
            ref = x[nat_start : nat_start + syn_hop]
            ref_e = float(np.dot(ref, ref))
            if ref_e > 1e-6:
                lo = max(0, ana_pos - tol)
                hi = min(len(x) - win_len, ana_pos + tol)
                if hi > lo:
                    seg = x[lo : hi + syn_hop]
                    if len(seg) >= syn_hop:
                        corr = np.correlate(seg, ref, mode="valid")
                        seg_sq = seg * seg
                        csum = np.concatenate(([0.0], np.cumsum(seg_sq, dtype=np.float64)))
                        cand_e = csum[syn_hop:] - csum[:-syn_hop]
                        cand_e = np.maximum(cand_e[: len(corr)], 1e-12)
                        sim = corr / np.sqrt(cand_e * ref_e)
                        if sim.size > 0:
                            best_pos = lo + int(np.argmax(sim))

        frame = x[best_pos : best_pos + win_len]
        out[out_pos : out_pos + win_len] += frame * win
        norm[out_pos : out_pos + win_len] += win
        prev_ana = best_pos
        out_pos += syn_hop
        ana_pos += ana_hop

    used = min(out_len, out_pos + syn_hop)
    out = out[:used]
    norm = norm[:used]
    interior = min(out_pos, used)
    if interior > 0:
        m = norm[:interior] > 1e-4
        out[:interior][m] /= norm[:interior][m]
    return out.astype(np.float32)


def _adjust_edge_rate(base_rate: str, delta_pct: int) -> str:
    m = re.search(r"([+-]?\d+)", str(base_rate or "+0%"))
    val = int(m.group(1)) if m else 0
    val = max(-40, min(45, val + delta_pct))
    return f"{val:+d}%"


def _adjust_edge_pitch(base_pitch: str, delta_hz: int) -> str:
    m = re.search(r"([+-]?\d+)", str(base_pitch or "+0Hz"))
    val = int(m.group(1)) if m else 0
    val = max(-20, min(20, val + delta_hz))
    return f"{val:+d}Hz"


def normalize_loudness(samples: np.ndarray) -> np.ndarray:
    if samples is None or len(samples) == 0:
        return np.zeros(0, dtype=np.float32)
    x = np.nan_to_num(samples.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    active = x[np.abs(x) > 0.005]
    rms = float(np.sqrt(np.mean(np.square(active)))) if active.size else 0.0
    if rms > 1e-6:
        gain = _TARGET_RMS / rms
        gain = float(np.clip(gain, 0.05, 8.0))
        x = x * gain
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak > _PEAK_CEILING:
        x = x * (_PEAK_CEILING / peak)
    return x.astype(np.float32)


def _ensure_ffmpeg() -> None:
    global _FFMPEG_READY
    if _FFMPEG_READY:
        return
    try:
        import shutil

        from pydub import AudioSegment

        if shutil.which("ffmpeg") is None:
            try:
                import imageio_ffmpeg

                AudioSegment.converter = imageio_ffmpeg.get_ffmpeg_exe()
            except Exception:
                pass
    except Exception:
        pass
    _FFMPEG_READY = True


def _segment_to_float(seg) -> tuple[np.ndarray, int]:
    seg = seg.set_channels(1)
    sr = seg.frame_rate
    samples = np.array(seg.get_array_of_samples()).astype(np.float32)
    max_val = float(1 << (8 * seg.sample_width - 1))
    if max_val > 0:
        samples /= max_val
    return samples, sr


def _decode_mp3_bytes(data: bytes) -> tuple[np.ndarray, int]:
    try:
        import soundfile as sf

        d, sr = sf.read(io.BytesIO(data), dtype="float32", always_2d=False)
        if getattr(d, "ndim", 1) > 1:
            d = d.mean(axis=1)
        return d.astype(np.float32), sr
    except Exception:
        pass
    _ensure_ffmpeg()
    from pydub import AudioSegment

    seg = AudioSegment.from_file(io.BytesIO(data), format="mp3")
    return _segment_to_float(seg)


def _read_wav(path: str) -> tuple[np.ndarray, int]:
    import soundfile as sf

    d, sr = sf.read(path, dtype="float32", always_2d=False)
    if getattr(d, "ndim", 1) > 1:
        d = d.mean(axis=1)
    return d.astype(np.float32), sr


class TTSEngine:
    def __init__(self, cfg: dict, log=None):
        cfg = cfg or {}
        self.provider = cfg.get("provider", "edge")
        self.speak_digits = bool(cfg.get("speak_digits", True))
        self.allow_fallback = bool(cfg.get("allow_fallback", True))
        self.normalize = bool(cfg.get("normalize_audio", True))
        self.output_sr = int(cfg.get("output_sample_rate", OUTPUT_SR) or OUTPUT_SR)
        self.cfg = cfg
        self._log_fn = log
        self.last_used_provider: str | None = None
        self._gclient = None
        self._gtts = None
        if self.provider not in ("edge", "pyttsx3", "elevenlabs", "google"):
            self.provider = "edge"
        if self.provider == "google":
            try:
                self._init_google()
            except Exception:
                self.provider = "edge"

    def _emit(self, msg: str) -> None:
        if callable(self._log_fn):
            try:
                self._log_fn(msg, report=False)
                return
            except TypeError:
                try:
                    self._log_fn(msg)
                    return
                except Exception:
                    pass
            except Exception:
                pass
        print(msg, flush=True)

    _FALLBACK_ORDER = ("edge", "pyttsx3")

    def synthesize(
        self,
        text: str,
        priority: bool = False,
        urgency: str | None = None,
        agency_id: str | None = None,
    ) -> tuple[np.ndarray, int]:
        eff_urgency = str(urgency or ("priority" if priority else "routine")).strip().lower()
        if eff_urgency not in ("routine", "elevated", "priority", "emergency"):
            eff_urgency = "priority" if priority else "routine"
        aid = _agency.normalize_agency_id(agency_id) if agency_id is not None else _agency.active_agency_id()
        prof = get_delivery_profile(eff_urgency)

        if self.speak_digits:
            speech_text = normalize_for_speech(text, urgency=eff_urgency, agency_id=aid)
        else:
            speech_text = clean_for_speech(text)

        if self.allow_fallback:
            order = [self.provider] + [
                p for p in self._FALLBACK_ORDER if p != self.provider
            ]
        else:
            order = [self.provider]

        last_err: Exception | None = None
        for prov in order:
            try:
                samples, sr = self._synthesize_with(prov, speech_text, urgency=eff_urgency)
                samples, sr = resample_to(samples, sr, self.output_sr)
                samples = _tighten_pauses(
                    samples,
                    sr,
                    max_pause_ms=float(prof.get("max_pause_ms", 140.0)),
                    edge_ms=float(prof.get("edge_ms", 15.0)),
                )
                if self.normalize:
                    samples = normalize_loudness(samples)
                self.last_used_provider = prov
                if getattr(self, "_active_provider", None) != prov:
                    self._active_provider = prov
                    if prov != self.provider:
                        self._emit(
                            f"[tts] '{self.provider}' unavailable - now speaking with "
                            f"fallback voice '{prov}'. Check your API key / model / voice ID "
                            f"if you expected '{self.provider}'."
                        )
                    else:
                        self._emit(f"[tts] voice provider: '{prov}'")
                return samples, sr
            except Exception as e:
                last_err = e
                if self.allow_fallback:
                    self._emit(
                        f"[tts] provider '{prov}' unavailable ({e}); trying fallback..."
                    )
                else:
                    self._emit(
                        f"[tts] provider '{prov}' failed ({e}). Fallback is disabled "
                        f"(tts.allow_fallback: false), so nothing will be spoken. "
                        f"This keeps the voice consistent - fix the provider instead."
                    )
        raise RuntimeError(f"All TTS providers failed. Last error: {last_err}")

    def _synthesize_with(
        self, provider: str, text: str, urgency: str = "routine"
    ) -> tuple[np.ndarray, int]:
        if provider == "edge":
            return self._edge(text, urgency=urgency)
        if provider == "pyttsx3":
            return self._pyttsx3(text, urgency=urgency)
        if provider == "elevenlabs":
            return self._elevenlabs(text, urgency=urgency)
        if provider == "google":
            return self._google(text, urgency=urgency)
        return self._edge(text, urgency=urgency)

    def _edge(self, text: str, urgency: str = "routine") -> tuple[np.ndarray, int]:
        import asyncio

        import edge_tts

        c = self.cfg.get("edge", {}) or {}
        voice = c.get("voice", "en-US-AriaNeural")
        base_rate = str(c.get("rate", "+0%"))
        base_pitch = str(c.get("pitch", "+0Hz"))
        prof = get_delivery_profile(urgency)
        rate = _adjust_edge_rate(base_rate, int(prof.get("edge_rate_delta", 4)))
        pitch = _adjust_edge_pitch(base_pitch, int(prof.get("edge_pitch_delta", 0)))

        tmp = tempfile.NamedTemporaryFile(suffix=".mp3", delete=False)
        tmp.close()
        try:
            err: dict = {}

            def _worker() -> None:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    async def _run():
                        comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch)
                        await comm.save(tmp.name)

                    loop.run_until_complete(_run())
                except Exception as e:
                    err["e"] = e
                finally:
                    try:
                        loop.close()
                    except Exception:
                        pass

            th = threading.Thread(target=_worker)
            th.start()
            th.join()
            if err.get("e") is not None:
                raise err["e"]
            with open(tmp.name, "rb") as f:
                data = f.read()
            if not data:
                raise RuntimeError("edge-tts returned no audio")
            return _decode_mp3_bytes(data)
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    def _pyttsx3(self, text: str, urgency: str = "routine") -> tuple[np.ndarray, int]:
        import pyttsx3

        c = self.cfg.get("pyttsx3", {}) or {}
        engine = pyttsx3.init()
        base_rate = int(c.get("rate") or 175)
        prof = get_delivery_profile(urgency)
        try:
            engine.setProperty("rate", base_rate + int(prof.get("pyttsx3_delta", 8)))
        except Exception:
            pass
        want = str(c.get("voice_contains", "zira")).lower()
        try:
            for v in engine.getProperty("voices"):
                if want in (v.name or "").lower() or want in (v.id or "").lower():
                    engine.setProperty("voice", v.id)
                    break
        except Exception:
            pass

        tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
        tmp.close()
        try:
            engine.save_to_file(text, tmp.name)
            engine.runAndWait()
            return _read_wav(tmp.name)
        finally:
            try:
                os.unlink(tmp.name)
            except OSError:
                pass

    @staticmethod
    def _el_voice_settings(model_id: str, c: dict, priority: bool = False, urgency: str | None = None) -> dict:
        eff_u = str(urgency or ("priority" if priority else "routine")).strip().lower()
        prof = get_delivery_profile(eff_u)
        mid = str(model_id or "").lower()
        stab = float(np.clip(float(c.get("stability", 0.55)), 0.0, 1.0))
        sim = float(np.clip(float(c.get("similarity_boost", 0.75)), 0.0, 1.0))
        if mid.startswith("eleven_v4"):
            eff_stab = min(stab, float(prof.get("el_v4_stab", 0.58)))
            return {
                "stability": round(eff_stab, 2),
                "similarity_boost": sim,
            }
        if mid.startswith("eleven_v3"):
            if eff_u in ("priority", "emergency"):
                snapped = 0.0 if stab < 0.75 else 0.5
            else:
                snapped = 0.0 if stab < 0.25 else (0.5 if stab < 0.75 else 1.0)
            return {
                "stability": snapped,
                "similarity_boost": sim,
            }
        eff_stab = min(stab, float(prof.get("el_v2_stab", 0.65)))
        base_style = float(np.clip(float(c.get("style", 0.0)), 0.0, 1.0))
        eff_style = max(base_style, float(prof.get("el_v2_style", 0.0)))
        settings = {
            "stability": round(eff_stab, 2),
            "similarity_boost": sim,
            "style": round(eff_style, 2),
            "use_speaker_boost": bool(c.get("use_speaker_boost", True)),
        }
        base_speed = float(c.get("speed") if c.get("speed") is not None else 1.0)
        eff_speed = base_speed * float(prof.get("el_v2_speed", 1.04))
        settings["speed"] = round(float(np.clip(eff_speed, 0.7, 1.2)), 2)
        return settings

    def _elevenlabs(self, text: str, urgency: str = "routine") -> tuple[np.ndarray, int]:
        import requests

        prof = get_delivery_profile(urgency)
        c = self.cfg.get("elevenlabs", {}) or {}
        api_key = str(c.get("api_key") or os.getenv("ELEVENLABS_API_KEY", "")).strip()
        if not api_key:
            raise RuntimeError(
                "ElevenLabs API key missing (config tts.elevenlabs.api_key or env ELEVENLABS_API_KEY)"
            )
        voice_id = str(c.get("voice_id") or "").strip() or "21m00Tcm4TlvDq8ikWAM"
        req_model = str(c.get("model_id") or "").strip() or "eleven_v4"
        if req_model in _DEPRECATED_ELEVENLABS_MODELS:
            self._emit(
                f"[tts] ElevenLabs model '{req_model}' is deprecated; upgrading request to 'eleven_v4'."
            )
            req_model = "eleven_v4"

        seed = c.get("seed")
        seed_int = None
        if seed is not None:
            try:
                seed_int = int(seed)
            except (TypeError, ValueError):
                seed_int = None

        timeout = int(c.get("timeout", 30))
        headers = {
            "xi-api-key": api_key,
            "accept": "audio/mpeg",
            "content-type": "application/json",
        }
        url = ELEVENLABS_TTS_URL + voice_id

        models_to_try = [req_model] + [
            m for m in _ELEVENLABS_FALLBACK_MODELS if m != req_model
        ]

        def _finish_el(raw_bytes: bytes, used_mid: str) -> tuple[np.ndarray, int]:
            samples, sr = _decode_mp3_bytes(raw_bytes)
            if used_mid.lower().startswith(("eleven_v3", "eleven_v4")):
                pace = float(prof.get("wsola_pace", 1.05))
                samples = _wsola_time_stretch(samples, sr, pace)
            return samples, sr

        last_err_msg = ""
        for idx, model_id in enumerate(models_to_try):
            payload: dict = {
                "text": text,
                "model_id": model_id,
                "voice_settings": self._el_voice_settings(model_id, c, urgency=urgency),
            }
            if seed_int is not None and not model_id.startswith(("eleven_v3", "eleven_v4")):
                payload["seed"] = seed_int

            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code == 200:
                if idx > 0:
                    self._emit(
                        f"[tts] ElevenLabs model '{req_model}' unavailable; spoke using '{model_id}'."
                    )
                return _finish_el(resp.content, model_id)

            if resp.status_code == 401:
                raise RuntimeError(
                    "ElevenLabs rejected the API key (401). Ensure 'Text to Speech: Access' is enabled."
                )
            if resp.status_code == 429:
                raise RuntimeError(
                    "ElevenLabs quota/rate limit reached (429). Character quota is likely exhausted."
                )

            detail = _extract_el_error(resp)
            last_err_msg = f"HTTP {resp.status_code}: {detail}"

            if resp.status_code in (400, 422):
                low_det = detail.lower()
                if "voice" in low_det and "not found" in low_det:
                    raise RuntimeError(
                        f"ElevenLabs voice ID '{voice_id}' not found ({detail})."
                    )
                if "model" not in low_det:
                    minimal_resp = requests.post(
                        url,
                        headers=headers,
                        json={"text": text, "model_id": model_id},
                        timeout=timeout,
                    )
                    if minimal_resp.status_code == 200:
                        return _finish_el(minimal_resp.content, model_id)
                    detail = _extract_el_error(minimal_resp)
                    last_err_msg = f"HTTP {minimal_resp.status_code}: {detail}"
                continue

            raise RuntimeError(f"ElevenLabs error ({last_err_msg})")

        raise RuntimeError(
            f"ElevenLabs failed for model '{req_model}' ({last_err_msg})."
        )

    def _init_google(self) -> None:
        from google.cloud import texttospeech

        gcfg = self.cfg.get("google", {}) or {}
        creds = gcfg.get("credentials_json")
        if creds:
            os.environ.setdefault("GOOGLE_APPLICATION_CREDENTIALS", creds)
        self._gclient = texttospeech.TextToSpeechClient()
        self._gtts = texttospeech

    def _google(self, text: str, urgency: str = "routine") -> tuple[np.ndarray, int]:
        c = self.cfg.get("google", {}) or {}
        ssml = build_google_ssml(text, urgency=urgency)
        synth_input = self._gtts.SynthesisInput(ssml=ssml)
        voice = self._gtts.VoiceSelectionParams(
            language_code=c.get("language_code", "en-US"),
            name=c.get("voice_name", "en-US-Neural2-F"),
        )
        audio_config = self._gtts.AudioConfig(
            audio_encoding=self._gtts.AudioEncoding.MP3,
        )
        resp = self._gclient.synthesize_speech(
            input=synth_input, voice=voice, audio_config=audio_config
        )
        return _decode_mp3_bytes(resp.audio_content)
