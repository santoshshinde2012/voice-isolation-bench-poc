from __future__ import annotations

import math
from pathlib import Path

import pandas as pd
import pytest

from vibench.audio import Segment
from vibench.datasets.base import Utterance
from vibench.metrics.base import MetricInput
from vibench.metrics.bystander import (
    BystanderWordsMetric,
    count_words_in_spans,
    non_target_spans,
)
from vibench.metrics.text import SimpleNormalizer
from vibench.metrics.wer import WerMetric, word_error_counts
from vibench.report.aggregate import bystander_rate, corpus_wer
from vibench.transcribe.base import Transcript, Word

norm = SimpleNormalizer()


def test_normalizer_strips_case_punctuation_and_fillers():
    assert norm("Um, Hello THERE! It's me.") == "hello there it's me"


def test_wer_counts():
    out = word_error_counts("the cat sat on the mat", "the cat sat on a mat today", norm)
    assert out["ref_words"] == 6
    assert out["substitutions"] == 1 and out["insertions"] == 1 and out["deletions"] == 0
    assert out["wer"] == pytest.approx(2 / 6)


def test_wer_empty_hypothesis_is_all_deletions():
    out = word_error_counts("one two three", "", norm)
    assert out["deletions"] == 3 and out["wer"] == 1.0


def test_wer_empty_reference():
    out = word_error_counts("", "ghost words", norm)
    assert out["insertions"] == 2 and math.isnan(out["wer"])


def test_wer_metric_needs_transcript():
    utt = Utterance("k", "d", "c", Path("x"), "a b")
    assert WerMetric(norm).compute(MetricInput(utt, None, 16000)) == {}  # type: ignore[arg-type]


SEGS = (
    Segment(0.0, 4.0, "mix"),
    Segment(4.0, 8.0, "secondary"),
    Segment(8.0, 10.0, "noise"),
    Segment(10.0, 12.0, "primary"),
)


def test_non_target_spans_shrink_by_tolerance():
    assert non_target_spans(SEGS, 0.5) == [(4.5, 7.5), (8.5, 9.5)]


def test_count_words_in_spans_uses_midpoint():
    words = [
        Word("a", 1.0, 1.2),
        Word("b", 4.4, 4.8),
        Word("c", 6.0, 6.2),
        Word("d", 9.0, 9.1),
        Word("e", 11.0, 11.2),
    ]
    spans = non_target_spans(SEGS, 0.5)
    assert count_words_in_spans(words, spans) == 3  # b (mid 4.6), c, d


def test_bystander_metric():
    utt = Utterance("k", "d", "c", Path("x"), "ref", SEGS)
    tr = Transcript("x", (Word("c", 6.0, 6.2),))
    out = BystanderWordsMetric(0.5).compute(MetricInput(utt, None, 16000, transcript=tr))  # type: ignore[arg-type]
    assert out == {"bystander_words": 1.0, "bystander_seconds": pytest.approx(4.0)}


def test_bystander_metric_skips_without_non_target_segments():
    utt = Utterance("k", "d", "c", Path("x"), "ref", (Segment(0, 3, "primary"),))
    tr = Transcript("x", ())
    assert BystanderWordsMetric().compute(MetricInput(utt, None, 16000, transcript=tr)) == {}  # type: ignore[arg-type]


def test_corpus_wer_pools_errors_not_averages():
    df = pd.DataFrame(
        {
            "enhancer": ["raw", "raw"],
            "substitutions": [1, 0],
            "deletions": [0, 0],
            "insertions": [0, 0],
            "ref_words": [2, 98],
        }
    )
    out = corpus_wer(df, ["enhancer"])
    assert float(out.wer_pct.iloc[0]) == pytest.approx(1.0)  # 1/100, not mean(50%, 0%)


def test_bystander_rate_per_minute():
    df = pd.DataFrame(
        {"enhancer": ["raw", "raw"], "bystander_words": [3, 3], "bystander_seconds": [30.0, 30.0]}
    )
    assert float(bystander_rate(df, ["enhancer"]).words_per_min.iloc[0]) == pytest.approx(6.0)
