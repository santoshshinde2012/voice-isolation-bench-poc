"""Audio types and helpers."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import numpy.typing as npt
import soundfile as sf
from scipy.signal import resample_poly

FloatArray = npt.NDArray[np.float32]


@dataclass(frozen=True)
class Segment:
    """A labeled time span. Labels follow the Krisp convention: primary, mix, secondary, noise."""

    start: float
    end: float
    label: str

    @property
    def has_target(self) -> bool:
        return self.label in {"primary", "mix"}

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


@dataclass(frozen=True)
class AudioClip:
    """Mono float32 audio plus the identity needed by reference-only enhancers."""

    key: str
    samples: FloatArray
    sample_rate: int
    meta: dict[str, str] = field(default_factory=dict)

    @property
    def duration(self) -> float:
        return float(len(self.samples)) / float(self.sample_rate)

    def with_samples(self, samples: FloatArray, sample_rate: int | None = None) -> AudioClip:
        return AudioClip(self.key, samples, sample_rate or self.sample_rate, dict(self.meta))


def to_mono_float(samples: npt.NDArray[np.generic]) -> FloatArray:
    data = np.asarray(samples, dtype=np.float32)
    if data.ndim == 2:
        data = data.mean(axis=1)
    return data.astype(np.float32, copy=False)


def resample(samples: FloatArray, src_sr: int, dst_sr: int) -> FloatArray:
    if src_sr == dst_sr:
        return samples.astype(np.float32, copy=False)
    gcd = int(np.gcd(src_sr, dst_sr))
    out = resample_poly(samples, dst_sr // gcd, src_sr // gcd)
    return np.asarray(out, dtype=np.float32)


def load_audio(path: Path, target_sr: int) -> FloatArray:
    data, sr = sf.read(str(path), dtype="float32", always_2d=False)
    return resample(to_mono_float(data), int(sr), target_sr)


def save_audio(path: Path, samples: FloatArray, sample_rate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(path), np.clip(samples, -1.0, 1.0), sample_rate, subtype="PCM_16")


def match_length(samples: FloatArray, length: int) -> FloatArray:
    if len(samples) >= length:
        return samples[:length]
    return np.pad(samples, (0, length - len(samples))).astype(np.float32)
