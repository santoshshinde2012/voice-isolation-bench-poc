from __future__ import annotations

from typing import Any

import jiwer

from vibench.metrics.base import METRICS, MetricInput
from vibench.metrics.text import TextNormalizer, WhisperEnglishNormalizer


def word_error_counts(
    reference: str, hypothesis: str, normalize: TextNormalizer
) -> dict[str, float]:
    """Counts for corpus-level WER pooling: sum(errors) / sum(ref_words) across files."""
    ref = normalize(reference)
    hyp = normalize(hypothesis)
    n_ref = len(ref.split())
    if n_ref == 0:
        return {
            "ref_words": 0.0,
            "substitutions": 0.0,
            "deletions": 0.0,
            "insertions": float(len(hyp.split())),
            "wer": float("nan"),
        }
    if not hyp:
        return {
            "ref_words": float(n_ref),
            "substitutions": 0.0,
            "deletions": float(n_ref),
            "insertions": 0.0,
            "wer": 1.0,
        }
    out = jiwer.process_words(ref, hyp)
    errors = out.substitutions + out.deletions + out.insertions
    return {
        "ref_words": float(n_ref),
        "substitutions": float(out.substitutions),
        "deletions": float(out.deletions),
        "insertions": float(out.insertions),
        "wer": errors / n_ref,
    }


class WerMetric:
    name = "wer"
    needs_transcript = True

    def __init__(self, normalizer: TextNormalizer | None = None) -> None:
        self._normalize = normalizer or WhisperEnglishNormalizer()

    def compute(self, inp: MetricInput) -> dict[str, float]:
        if inp.transcript is None:
            return {}
        return word_error_counts(inp.utterance.reference_text, inp.transcript.text, self._normalize)


@METRICS.register("wer")
def _factory(**kwargs: Any) -> WerMetric:
    return WerMetric(**kwargs)
