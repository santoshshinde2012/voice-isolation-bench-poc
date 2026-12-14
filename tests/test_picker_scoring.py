from __future__ import annotations

import math

import pytest

from vibench.picker.models import (
    NO_ISOLATION,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    ConfigSummary,
    FileMeasurement,
    OptionSpec,
)
from vibench.picker.scoring import common_files, rank, summarize
from vibench.picker_config import ScoreWeights


def cfg(option: str, placement: str = "isolate_then_vad", **kw: float) -> ConfigSummary:
    base = {
        "wer_pct": 10.0,
        "bystander_per_min": 5.0,
        "false_triggers_per_min": 2.0,
        "false_barge_ins_per_min": 1.0,
        "miss_pct": 5.0,
        "turn_delay_ms": 100.0,
        "rtf": 0.05,
        "latency_ms": 30.0,
    }
    base.update(kw)
    return ConfigSummary(option, option.title(), placement, 2, 2, **base)  # type: ignore[arg-type]


ONLY_WER = ScoreWeights(
    wer=1,
    bystander_words=0,
    false_barge_ins=0,
    false_triggers=0,
    missed_speech=0,
    turn_start_delay=0,
    rtf=0,
)


def test_lower_wer_ranks_first_and_scores_are_min_max() -> None:
    r = rank(
        [cfg("a", wer_pct=20.0), cfg("b", wer_pct=10.0), cfg("c", wer_pct=15.0)], ONLY_WER, None
    )
    assert [x.summary.option for x in r.ranked] == ["b", "c", "a"]
    assert [x.score for x in r.ranked] == pytest.approx([1.0, 0.5, 0.0])
    assert r.ranked[2].penalties["wer"] == pytest.approx(1.0)


def test_weights_trade_off_metrics() -> None:
    a = cfg("a", wer_pct=10.0, bystander_per_min=30.0)
    b = cfg("b", wer_pct=12.0, bystander_per_min=0.0)
    wer_heavy = ScoreWeights(
        wer=0.9,
        bystander_words=0.1,
        false_barge_ins=0,
        false_triggers=0,
        missed_speech=0,
        turn_start_delay=0,
        rtf=0,
    )
    bys_heavy = ScoreWeights(
        wer=0.1,
        bystander_words=0.9,
        false_barge_ins=0,
        false_triggers=0,
        missed_speech=0,
        turn_start_delay=0,
        rtf=0,
    )
    assert rank([a, b], wer_heavy, None).best.summary.option == "a"  # type: ignore[union-attr]
    assert rank([a, b], bys_heavy, None).best.summary.option == "b"  # type: ignore[union-attr]


def test_budget_filters_slow_options_and_says_why() -> None:
    r = rank(
        [cfg("fast", latency_ms=20.0), cfg("slow", wer_pct=1.0, latency_ms=2000.0)],
        ONLY_WER,
        budget_ms=50.0,
    )
    assert r.best is not None and r.best.summary.option == "fast"
    slow = next(x for x in r.ranked if x.summary.option == "slow")
    assert slow.rank is None and slow.score is None
    assert "over the latency budget" in (slow.excluded_reason or "")


def test_no_budget_keeps_everything() -> None:
    r = rank([cfg("fast"), cfg("slow", latency_ms=5000.0)], ONLY_WER, None)
    assert len(r.eligible) == 2


def test_metric_missing_for_one_option_is_dropped_not_imputed() -> None:
    w = ScoreWeights()
    r = rank([cfg("a"), cfg("b", rtf=math.nan)], w, None)
    assert "rtf" in r.dropped_metrics and "rtf" not in r.used_metrics


def test_pseudo_wer_is_not_scored() -> None:
    r = rank([cfg("a"), cfg("b", wer_pct=1.0)], ONLY_WER, None, score_wer=False)
    assert "wer" in r.dropped_metrics
    assert r.best is None
    assert all(x.score is None and x.rank is None for x in r.ranked)
    assert all("No weighted metric" in (x.excluded_reason or "") for x in r.ranked)


def test_partial_options_are_excluded() -> None:
    partial = ConfigSummary("k", "K", "split", 1, 2, 1, 1, 1, 1, 1, 1, 0.1, 10, "needs API key")
    r = rank([cfg("a"), partial], ONLY_WER, None)
    k = next(x for x in r.ranked if x.summary.option == "k")
    assert k.excluded_reason == "missing on 1 of 2 files: needs API key"


def _m(file: str, option: str, status: str = STATUS_OK, **kw: float) -> FileMeasurement:
    return FileMeasurement(file, option, NO_ISOLATION, status, **kw)  # type: ignore[arg-type]


def test_summarize_pools_ratios_over_files() -> None:
    rows = [
        _m(
            "f1",
            "raw",
            errors=1,
            ref_words=10,
            bystander_words=2,
            bystander_seconds=30,
            false_barge_ins=1,
            false_triggers=2,
            non_target_s=30,
            target_s=10,
            missed_target_s=1,
            rtf=0.0,
        ),
        _m(
            "f2",
            "raw",
            errors=3,
            ref_words=30,
            bystander_words=0,
            bystander_seconds=30,
            false_barge_ins=0,
            false_triggers=0,
            non_target_s=30,
            target_s=30,
            missed_target_s=3,
            rtf=0.0,
        ),
    ]
    spec = OptionSpec("raw", "Raw", None, "raw")
    (s,) = summarize(rows, [spec], {"raw": 0.0}, 20.0, ["f1", "f2"])
    assert s.wer_pct == pytest.approx(10.0)
    assert s.bystander_per_min == pytest.approx(2.0)
    assert s.false_barge_ins_per_min == pytest.approx(1.0)
    assert s.miss_pct == pytest.approx(10.0)
    assert s.latency_ms == pytest.approx(0.0)


def test_latency_adds_compute_cost() -> None:
    rows = [_m("f1", "x", errors=0, ref_words=1, rtf=0.5)]
    (s,) = summarize(rows, [OptionSpec("x", "X", None, "x")], {"x": 40.0}, 20.0, ["f1"])
    assert s.latency_ms == pytest.approx(50.0)


def test_common_files_drops_files_where_a_working_option_failed() -> None:
    rows = [_m("f1", "a"), _m("f2", "a"), _m("f1", "k"), _m("f2", "k", STATUS_UNAVAILABLE)]
    assert common_files(rows) == {"f1"}
