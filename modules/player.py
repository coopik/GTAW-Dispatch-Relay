from __future__ import annotations

import queue
import threading

import numpy as np
import sounddevice as sd


def list_output_devices() -> list[tuple[int | None, str]]:
    out: list[tuple[int | None, str]] = [(None, "System default")]
    try:
        devices = sd.query_devices()
        seen: set[str] = set()
        for idx, dev in enumerate(devices):
            if int(dev.get("max_output_channels", 0) or 0) <= 0:
                continue
            name = str(dev.get("name") or f"Device {idx}").strip()
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            out.append((idx, name))
    except Exception:
        pass
    return out


class AudioPlayer:
    def __init__(self, cfg: dict):
        cfg = cfg or {}
        self.device = cfg.get("device")
        self.volume = float(cfg.get("volume", 1.0))
        self.max_queue = int(cfg.get("max_queue", 12))
        self._q: "queue.Queue" = queue.Queue(maxsize=self.max_queue)
        self._stop = threading.Event()
        self._playing = threading.Event()
        self._thread = threading.Thread(target=self._worker, daemon=True)
        self._thread.start()

    def update_config(self, cfg: dict | None) -> None:
        cfg = cfg or {}
        if "device" in cfg:
            dev = cfg.get("device")
            self.device = None if dev in (None, "", "default") else dev
        if "volume" in cfg and cfg.get("volume") is not None:
            try:
                self.volume = max(0.0, min(1.5, float(cfg["volume"])))
            except Exception:
                pass

    def is_playing(self) -> bool:
        return self._playing.is_set()

    def enqueue(self, samples: np.ndarray, sr: int) -> bool:
        try:
            self._q.put_nowait((samples, sr))
            return True
        except queue.Full:
            return False

    def pending(self) -> int:
        return self._q.qsize()

    def flush(self) -> None:
        try:
            while True:
                self._q.get_nowait()
                self._q.task_done()
        except queue.Empty:
            pass
        try:
            sd.stop()
        except Exception:
            pass
        self._playing.clear()

    def _worker(self) -> None:
        while not self._stop.is_set():
            try:
                samples, sr = self._q.get(timeout=0.25)
            except queue.Empty:
                continue
            try:
                self._playing.set()
                data = np.clip(samples * self.volume, -1.0, 1.0)
                if sr > 0:
                    data = np.concatenate(
                        [data, np.zeros(int(sr * 0.35), dtype=data.dtype)]
                    )
                sd.play(data, sr, device=self.device)
                sd.wait()
            except Exception as e:
                print(f"[player] playback error: {e}")
            finally:
                self._playing.clear()
                self._q.task_done()

    def stop(self) -> None:
        self._stop.set()
        self._playing.clear()
        try:
            sd.stop()
        except Exception:
            pass
