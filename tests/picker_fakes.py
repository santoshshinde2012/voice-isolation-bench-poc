"""Deterministic stand-ins for the transcriber and VAD used by picker tests."""

from __future__ import annotations

import numpy as np
import numpy.typing as npt

from vibench.audio import FloatArray
from vibench.transcribe.base import Transcript, Word

WINDOW_S = 0.5


class EnergyTranscriber:
    """Writes one word per active half-second window; louder audio gives 'speech'."""

    name = "fake"

    def __init__(self, threshold: float = 0.02) -> None:
        self.threshold = threshold
        self.calls = 0

    def transcribe(
        self, samples: FloatArray, sample_rate: int, *, vad_filter: bool = False
    ) -> Transcript:
        self.calls += 1
        hop = int(WINDOW_S * sample_rate)
        words: list[Word] = []
        for i in range(0, len(samples) - hop + 1, hop):
            rms = float(np.sqrt(np.mean(np.square(samples[i : i + hop]))))
            if rms > self.threshold:
                t = i / sample_rate
                words.append(Word("speech", t, t + WINDOW_S))
        return Transcript(" ".join(w.text for w in words), tuple(words))


class EnergyVAD:
    name = "energy"
    frame_s = 512 / 16000

    def __init__(self, threshold: float = 0.02) -> None:
        self.threshold = threshold

    def probabilities(self, samples: FloatArray, sample_rate: int) -> npt.NDArray[np.float64]:
        n = len(samples) // 512
        frames = samples[: n * 512].reshape(n, 512)
        rms = np.sqrt(np.mean(np.square(frames), axis=1))
        return (rms > self.threshold).astype(np.float64)


def speech_like(seconds: float, sr: int = 16000, seed: int = 0) -> FloatArray:
    """Amplitude-modulated harmonics: loud enough for the fakes to treat as speech."""
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * sr)) / sr
    voice = sum(np.sin(2 * np.pi * f * t) / k for k, f in enumerate((140, 280, 420), start=1))
    envelope = 0.5 * (1 + np.sin(2 * np.pi * 2.5 * t))
    noise = 0.01 * rng.standard_normal(len(t))
    return (0.2 * voice * envelope + noise).astype(np.float32)
