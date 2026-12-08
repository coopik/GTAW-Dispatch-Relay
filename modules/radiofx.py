from __future__ import annotations

import math
import os

import numpy as np
import soundfile as sf
from scipy.signal import butter, lfilter, resample_poly, sosfilt

from modules.app_paths import resource_path

_KEYUP_CACHE: dict[int, np.ndarray] = {}


def _sos_bandpass(x: np.ndarray, sr: int, low: float, high: float, order: int = 4) -> np.ndarray:
    nyq = 0.5 * float(sr)
    if nyq <= 10.0 or x.size == 0:
        return x
    lo = max(25.0, float(low)) / nyq
    hi = min(nyq * 0.96, float(high)) / nyq
    if lo >= hi or lo >= 0.99:
        return x
    lo = max(1e-4, lo)
    hi = min(0.995, hi)
    sos = butter(order, [lo, hi], btype="bandpass", output="sos")
    return sosfilt(sos, x).astype(np.float32)


def _peaking_eq(x: np.ndarray, sr: int, f0_hz: float, q: float, gain_db: float) -> np.ndarray:
    if abs(gain_db) < 0.05 or f0_hz >= 0.48 * sr or x.size == 0:
        return x
    a_amp = 10.0 ** (gain_db / 40.0)
    w0 = 2.0 * np.pi * float(f0_hz) / float(sr)
    alpha = np.sin(w0) / (2.0 * max(0.2, float(q)))
    cos_w0 = np.cos(w0)
    b0 = 1.0 + alpha * a_amp
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * a_amp
    a0 = 1.0 + alpha / a_amp
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / a_amp
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]], dtype=np.float64)
    return sosfilt(sos, x).astype(np.float32)


def _agc_compress(
    x: np.ndarray,
    sr: int,
    amount: float,
    thresh_db: float = -22.0,
    ratio: float = 4.2,
    makeup_db: float = 3.5,
) -> np.ndarray:
    if amount <= 0.01 or x.size == 0:
        return x
    hop = max(32, int(round(0.005 * sr)))
    n_frames = max(1, int(np.ceil(len(x) / hop)))
    padded = np.zeros(n_frames * hop, dtype=np.float32)
    padded[: len(x)] = x
    frames = padded.reshape(n_frames, hop)
    rms = np.sqrt(np.mean(frames * frames, axis=1) + 1e-10)
    atk = np.exp(-float(hop) / (0.004 * sr))
    rel = np.exp(-float(hop) / (0.065 * sr))
    env = np.empty_like(rms)
    cur = float(rms[0])
    for i, val in enumerate(rms):
        coef = atk if val > cur else rel
        cur = coef * cur + (1.0 - coef) * float(val)
        env[i] = cur
    env_db = 20.0 * np.log10(np.maximum(env, 1e-6))
    eff_ratio = 1.0 + (ratio - 1.0) * amount
    over = np.maximum(0.0, env_db - thresh_db)
    gain_db = -over * (1.0 - 1.0 / eff_ratio) + makeup_db * amount
    gain_lin = np.power(10.0, np.clip(gain_db, -18.0, 14.0) / 20.0).astype(np.float32)
    centers = (np.arange(n_frames) * hop + hop * 0.5).astype(np.float64)
    sample_gains = np.interp(np.arange(len(x), dtype=np.float64), centers, gain_lin).astype(np.float32)
    return (x * sample_gains).astype(np.float32)


def _pink_noise(n: int, rng: np.random.Generator) -> np.ndarray:
    if n <= 0:
        return np.zeros(0, dtype=np.float32)
    white = rng.standard_normal(n).astype(np.float32)
    b = np.array([0.049922035, -0.095993537, 0.050612699, -0.004408786], dtype=np.float64)
    a = np.array([1.0, -2.494956002, 2.017265875, -0.522189400], dtype=np.float64)
    pink = lfilter(b, a, white.astype(np.float64)).astype(np.float32)
    rms = float(np.sqrt(np.mean(pink * pink)) + 1e-8)
    return (pink / rms).astype(np.float32)


def _soft_limit(x: np.ndarray, ceiling: float = 0.90) -> np.ndarray:
    if x.size == 0:
        return x.astype(np.float32)
    x = np.nan_to_num(x.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
    thresh = ceiling * 0.80
    abs_x = np.abs(x)
    over = abs_x > thresh
    if np.any(over):
        headroom = ceiling - thresh
        excess = abs_x[over] - thresh
        compressed = thresh + headroom * np.tanh(excess / max(1e-5, headroom * 1.25))
        x = x.copy()
        x[over] = np.sign(x[over]) * compressed
    peak = float(np.max(np.abs(x))) if x.size else 0.0
    if peak > ceiling:
        x = x * (ceiling / peak)
    return x.astype(np.float32)


def _load_keyup_clip(sr: int) -> np.ndarray | None:
    if sr <= 0:
        return None
    cached = _KEYUP_CACHE.get(sr)
    if cached is not None:
        return cached
    candidates = [
        resource_path("assets", "ptt_keyup.wav"),
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            "ptt_keyup.wav",
        ),
    ]
    path = next((p for p in candidates if p and os.path.isfile(p)), None)
    if not path:
        return None
    try:
        data, file_sr = sf.read(path, dtype="float32")
    except Exception:
        return None
    if data is None or data.size == 0 or not file_sr:
        return None
    mono = data.mean(axis=1).astype(np.float32) if data.ndim > 1 else data.astype(np.float32)
    if int(file_sr) != int(sr):
        g = math.gcd(int(sr), int(file_sr))
        mono = resample_poly(mono, int(sr) // g, int(file_sr) // g).astype(np.float32)
    _KEYUP_CACHE[sr] = mono
    return mono


def _build_ptt_keyup(sr: int, ptt_intensity: float) -> np.ndarray:
    scale = float(np.clip(ptt_intensity, 0.0, 1.0))
    if scale <= 0.02:
        return np.zeros(0, dtype=np.float32)
    gap = np.zeros(int(0.035 * sr), dtype=np.float32)
    clip = _load_keyup_clip(sr)
    if clip is not None and clip.size > 0:
        return np.concatenate([(clip * (0.42 * scale)).astype(np.float32), gap]).astype(np.float32)
    n_key = max(1, int(0.014 * sr))
    tk = np.arange(n_key, dtype=np.float32) / sr
    pop = (
        np.sin(2.0 * np.pi * 1380.0 * tk) * 0.65
        + np.sin(2.0 * np.pi * 2240.0 * tk) * 0.35
    ) * np.exp(-tk * 260.0)
    fallback = _sos_bandpass((0.15 * scale * pop).astype(np.float32), sr, 300.0, 3200.0, order=2)
    return np.concatenate([fallback, gap]).astype(np.float32)


class RadioFX:
    def __init__(self, cfg: dict | None = None):
        cfg = cfg or {}
        self.enabled = bool(cfg.get("enabled", True))
        self.filter_strength = float(cfg.get("filter_strength", cfg.get("intensity", 0.75)))
        self.compression = float(cfg.get("compression", 0.65))
        self.ptt_intensity = float(cfg.get("ptt_intensity", 0.50))
        self.interference = float(cfg.get("interference", 0.15))
        self.volume = float(cfg.get("volume", 1.0))
        self.key_click = bool(cfg.get("key_click", True))

    def apply(self, samples: np.ndarray, sr: int) -> tuple[np.ndarray, int]:
        if samples is None or samples.size == 0:
            return np.zeros(0, dtype=np.float32), sr
        if not self.enabled:
            x = samples.astype(np.float32) * float(np.clip(self.volume, 0.0, 1.5))
            return _soft_limit(x, ceiling=0.90), sr

        f_strength = float(np.clip(self.filter_strength, 0.0, 1.0))
        comp_amt = float(np.clip(self.compression, 0.0, 1.0))
        ptt_amt = float(np.clip(self.ptt_intensity, 0.0, 1.0)) if self.key_click else 0.0
        interf = float(np.clip(self.interference, 0.0, 1.0))
        vol = float(np.clip(self.volume, 0.0, 1.5))

        x_dry = np.nan_to_num(samples.astype(np.float32), nan=0.0, posinf=0.0, neginf=0.0)
        rng = np.random.default_rng(20260911)

        low_hz = 300.0 * (0.45 + 0.55 * f_strength)
        high_hz = 3200.0 + (8000.0 - 3200.0) * (1.0 - f_strength) ** 1.4
        x = _sos_bandpass(x_dry, sr, low_hz, high_hz, order=4)

        x = _agc_compress(x, sr, amount=comp_amt, thresh_db=-22.0, ratio=4.2, makeup_db=3.5)

        for f0, q, gain_db in ((420.0, 1.1, -2.8), (2100.0, 1.55, 4.4), (3050.0, 1.4, -2.5)):
            x = _peaking_eq(x, sr, f0, q, gain_db * (0.30 + 0.70 * f_strength))

        x = _sos_bandpass(x, sr, low_hz, high_hz, order=2)

        if f_strength < 0.99:
            in_rms = float(np.sqrt(np.mean(x_dry * x_dry)) + 1e-8)
            fx_rms = float(np.sqrt(np.mean(x * x)) + 1e-8)
            x_dry_matched = x_dry * (fx_rms / in_rms)
            blend = 0.25 + 0.75 * f_strength
            x = (blend * x + (1.0 - blend) * x_dry_matched).astype(np.float32)

        floor_amp = 0.0007 * (0.35 + 2.1 * interf)
        if floor_amp > 1e-5:
            bed = _pink_noise(len(x), rng)
            bed = _sos_bandpass(bed, sr, max(350.0, low_hz), min(2850.0, high_hz), order=3)
            speech_env = np.minimum(1.0, np.abs(x) * 6.0)
            quieting = 1.0 - 0.35 * speech_env
            x = (x + bed * floor_amp * quieting).astype(np.float32)

        dry_active = x_dry[np.abs(x_dry) > 0.004]
        dry_rms = float(np.sqrt(np.mean(dry_active * dry_active))) if dry_active.size else 0.08
        target_rms = min(0.14, max(0.075, dry_rms * 0.90))
        active = x[np.abs(x) > 0.004]
        cur_rms = float(np.sqrt(np.mean(active * active))) if active.size else 0.0
        if cur_rms > 1e-6:
            level_gain = float(np.clip(target_rms / cur_rms, 0.35, 3.5))
            x = (x * level_gain).astype(np.float32)

        if ptt_amt > 0.02:
            key_up = _build_ptt_keyup(sr, ptt_amt)
            if key_up.size > 0:
                x = np.concatenate([key_up, x]).astype(np.float32)

        x = (x * vol).astype(np.float32)
        x = _soft_limit(x, ceiling=0.90)
        return x, sr
