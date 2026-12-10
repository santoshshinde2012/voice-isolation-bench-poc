from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from vibench.audio import Segment
from vibench.metrics.base import METRICS, MetricInput
from vibench.transcribe.base import Word


def non_target_spans(segments: Sequence[Segment], tolerance: float) -> list[tuple[float, float]]:
    """Spans labeled secondary or noise, shrunk by ``tolerance`` at each edge."""
    spans: list[tuple[float, float]] = []
    for seg in segments:
        if seg.has_target:
            continue
        start, end = seg.start + tolerance, seg.end - tolerance
        if end > start:
            spans.append((start, end))
    return spans


def count_words_in_spans(words: Sequence[Word], spans: Sequence[tuple[float, float]]) -> int:
    """Number of words whose midpoint falls inside any span."""
    return sum(1 for w in words if any(s <= w.mid <= e for s, e in spans))


class BystanderWordsMetric:
    """Words the engine wrote while only the bystander (or only noise) was audible.

    The correct transcript for those stretches is empty, so every word is an error.
    """

    name = "bystander_words"
    needs_transcript = True

    def __init__(self, tolerance_s: float = 0.3) -> None:
        self._tol = tolerance_s

    def compute(self, inp: MetricInput) -> dict[str, float]:
        spans = non_target_spans(inp.utterance.segments, self._tol)
        if inp.transcript is None or not spans:
            return {}
        seconds = sum(e - s for s, e in spans)
        return {
            "bystander_words": float(count_words_in_spans(inp.transcript.words, spans)),
            "bystander_seconds": seconds,
        }


@METRICS.register("bystander_words")
def _factory(**kwargs: Any) -> BystanderWordsMetric:
    return BystanderWordsMetric(**kwargs)
