"""Transcriber interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from vibench.audio import FloatArray
from vibench.registry import Registry


@dataclass(frozen=True)
class Word:
    text: str
    start: float
    end: float

    @property
    def mid(self) -> float:
        return 0.5 * (self.start + self.end)


@dataclass(frozen=True)
class Transcript:
    text: str
    words: tuple[Word, ...]


@runtime_checkable
class Transcriber(Protocol):
    name: str

    def transcribe(
        self, samples: FloatArray, sample_rate: int, *, vad_filter: bool = False
    ) -> Transcript: ...


TRANSCRIBERS: Registry[Transcriber] = Registry("transcriber")
