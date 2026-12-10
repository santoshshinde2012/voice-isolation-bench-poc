"""Pure, deterministic signal mixing used to build the controlled set."""

from __future__ import annotations

import numpy as np

from vibench.audio import FloatArray

_EPS = 1e-12


def rms(signal: FloatArray) -> float:
    return float(np.sqrt(np.mean(np.square(signal, dtype=np.float64)) + _EPS))


def loop_to_length(signal: FloatArray, length: int, offset: int = 0) -> FloatArray:
    """Repeat ``signal`` (starting at ``offset``) until it is exactly ``length`` samples."""
    if len(signal) == 0:
        raise ValueError("cannot loop an empty signal")
    reps = int(np.ceil((offset + length) / len(signal))) + 1
    tiled = np.tile(signal, reps)
    return np.asarray(tiled[offset : offset + length], dtype=np.float32)


def scale_to_ratio(target: FloatArray, other: FloatArray, ratio_db: float) -> FloatArray:
    """Return ``other`` scaled so that 20*log10(rms(target)/rms(other)) == ratio_db."""
    gain = rms(target) / (rms(other) * (10.0 ** (ratio_db / 20.0)))
    return np.asarray(other * gain, dtype=np.float32)


def mix_at_ratio(target: FloatArray, other: FloatArray, ratio_db: float) -> FloatArray:
    """Mix ``other`` into ``target`` at the given SNR or SIR (dB). Lengths must match."""
    if len(target) != len(other):
        raise ValueError("target and other must have the same length")
    return (target + scale_to_ratio(target, other, ratio_db)).astype(np.float32)


def peak_normalize(signal: FloatArray, peak: float = 0.9) -> tuple[FloatArray, float]:
    """Scale so the absolute peak equals ``peak``. Returns the signal and the gain used."""
    current = float(np.max(np.abs(signal))) if len(signal) else 0.0
    gain = peak / current if current > _EPS else 1.0
    return (signal * gain).astype(np.float32), gain


def measured_ratio_db(target: FloatArray, other: FloatArray) -> float:
    return float(20.0 * np.log10(rms(target) / rms(other)))


def noise_at_dbfs(length: int, dbfs: float, rng: np.random.Generator) -> FloatArray:
    """White noise with RMS at ``dbfs`` relative to full scale."""
    noise = rng.standard_normal(length).astype(np.float32)
    return np.asarray(noise / rms(noise) * (10.0 ** (dbfs / 20.0)), dtype=np.float32)
