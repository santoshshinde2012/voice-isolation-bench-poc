"""VAD interface, a Silero implementation, and pure post-processing."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

import numpy as np
import numpy.typing as npt

from vibench.audio import FloatArray
from vibench.config import VADConfig
from vibench.registry import Registry


@dataclass(frozen=True)
class SpeechRegion:
    start: float
    end: float


@runtime_checkable
class FrameVAD(Protocol):
    """Returns one speech probability per fixed-size frame."""

    name: str
    frame_s: float

    def probabilities(self, samples: FloatArray, sample_rate: int) -> npt.NDArray[np.float64]: ...


def probs_to_regions(
    probs: Sequence[float] | npt.NDArray[np.float64], frame_s: float, cfg: VADConfig
) -> list[SpeechRegion]:
    """Hysteresis segmentation in the spirit of Silero's get_speech_timestamps.

    A region opens when prob >= threshold and closes after ``min_silence_s`` below
    ``threshold - 0.15``. Regions shorter than ``min_speech_s`` are dropped, and each
    region is padded by ``speech_pad_s``.
    """
    off = max(0.01, cfg.threshold - 0.15)
    regions: list[SpeechRegion] = []
    start: float | None = None
    silence_since: float | None = None
    for i, p in enumerate(probs):
        t = i * frame_s
        if start is None:
            if p >= cfg.threshold:
                start, silence_since = t, None
            continue
        if p >= off:
            silence_since = None
            continue
        if silence_since is None:
            silence_since = t
        if t + frame_s - silence_since >= cfg.min_silence_s:
            regions.append(SpeechRegion(start, silence_since))
            start, silence_since = None, None
    if start is not None:
        regions.append(SpeechRegion(start, len(probs) * frame_s))
    total = len(probs) * frame_s
    out = [
        SpeechRegion(max(0.0, r.start - cfg.speech_pad_s), min(total, r.end + cfg.speech_pad_s))
        for r in regions
        if r.end - r.start >= cfg.min_speech_s
    ]
    return merge_regions(out)


def merge_regions(regions: Sequence[SpeechRegion]) -> list[SpeechRegion]:
    merged: list[SpeechRegion] = []
    for r in sorted(regions, key=lambda x: x.start):
        if merged and r.start <= merged[-1].end:
            merged[-1] = SpeechRegion(merged[-1].start, max(merged[-1].end, r.end))
        else:
            merged.append(r)
    return merged


def gate_audio(
    samples: FloatArray, sample_rate: int, regions: Sequence[SpeechRegion]
) -> FloatArray:
    """Zero everything outside ``regions`` (what a VAD-gated STT stream would receive)."""
    mask = np.zeros(len(samples), dtype=bool)
    for r in regions:
        mask[int(r.start * sample_rate) : int(r.end * sample_rate)] = True
    return np.where(mask, samples, 0.0).astype(np.float32)


class SileroVAD:
    """Silero VAD (MIT) on 512-sample (32 ms) frames at 16 kHz."""

    name = "silero"
    frame_s = 512 / 16000

    def __init__(self) -> None:
        from silero_vad import load_silero_vad

        self._model: Any = load_silero_vad()

    def probabilities(self, samples: FloatArray, sample_rate: int) -> npt.NDArray[np.float64]:
        import torch

        if sample_rate != 16000:
            raise ValueError("Silero VAD is used at 16 kHz here")
        self._model.reset_states()
        n = len(samples) // 512
        probs = np.zeros(n, dtype=np.float64)
        tensor = torch.from_numpy(np.ascontiguousarray(samples[: n * 512], dtype=np.float32))
        with torch.no_grad():
            for i in range(n):
                probs[i] = float(self._model(tensor[i * 512 : (i + 1) * 512], 16000).item())
        return probs


VADS: Registry[FrameVAD] = Registry("vad")


@VADS.register("silero")
def _silero(**_: Any) -> SileroVAD:
    return SileroVAD()
