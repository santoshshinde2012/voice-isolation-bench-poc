"""Metric interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

from vibench.audio import FloatArray
from vibench.datasets.base import Utterance
from vibench.registry import Registry
from vibench.transcribe.base import Transcript


@dataclass(frozen=True)
class MetricInput:
    utterance: Utterance
    enhanced: FloatArray
    sample_rate: int
    clean: FloatArray | None = None
    transcript: Transcript | None = None


@runtime_checkable
class Metric(Protocol):
    name: str
    needs_transcript: bool

    def compute(self, inp: MetricInput) -> dict[str, float]:
        """Return named values, or an empty dict when the metric does not apply."""


METRICS: Registry[Metric] = Registry("metric")
