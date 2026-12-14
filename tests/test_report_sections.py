"""Report sections for the placement test (with the split path) and the streaming check."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from vibench.config import BenchConfig
from vibench.report import sections as s

TURN = {
    "false_triggers": 2,
    "false_barge_ins": 1,
    "non_target_s": 30.0,
    "target_s": 60.0,
    "missed_target_s": 3.0,
    "turn_start_delay_s": 0.1,
    "bystander_words": 3,
    "ref_words": 100.0,
    "substitutions": 5.0,
    "deletions": 2.0,
    "insertions": 1.0,
    "wer": 0.08,
}
ORDER_ARMS = [
    ("raw", "none"),
    ("krisp_api", "isolate_then_vad"),
    ("krisp_api", "vad_then_isolate"),
    ("krisp_api", "split"),
]


def _ctx(tmp: Path) -> s.ReportContext:
    res, charts_dir, summary = tmp / "results", tmp / "charts", tmp / "summary"
    for d in (res, charts_dir, summary):
        d.mkdir(parents=True)
    empty = pd.DataFrame()
    return s.ReportContext(BenchConfig(), res, charts_dir, summary, empty, empty, empty)


def _order_rows(keys: list[str], arms: list[tuple[str, str]]) -> pd.DataFrame:
    rows = []
    for key in keys:
        for enh, order in arms:
            fb = 0 if order in ("isolate_then_vad", "split") else 4
            rows.append(
                {
                    "key": key,
                    "enhancer": enh,
                    "order": order,
                    "scenario": key.split("/")[0],
                    **TURN,
                    "false_barge_ins": fb,
                }
            )
    return pd.DataFrame(rows)


def test_complete_files_drops_partially_run_files() -> None:
    df = pd.concat(
        [
            _order_rows(["work/1"], ORDER_ARMS),
            _order_rows(["work/2"], ORDER_ARMS[:2]),
        ]
    )
    kept = s.complete_files(df, ["enhancer", "order"])
    assert set(kept["key"]) == {"work/1"}


def test_report_keeps_turns_without_eligible_bystander_intervals(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    turns = (
        "false_triggers",
        "false_barge_ins",
        "non_target_s",
        "target_s",
        "missed_target_s",
        "turn_start_delay_s",
    )
    row = {
        "key": "work/1",
        "condition": "work",
        "enhancer": "raw",
        **{f"vad_{key}": TURN[key] for key in turns},
        **{key: TURN[key] for key in ("ref_words", "substitutions", "deletions", "insertions")},
    }
    krisp = pd.DataFrame([row])
    lines = s.section_krisp(replace(ctx, krisp=krisp, main=krisp))
    report = "\n".join(lines)
    assert "Bystander word rate is unavailable" in report
    assert "false barge-ins/min 2.00" in report
    assert "8.0%" in report
    assert pd.read_csv(ctx.summary_dir / "krisp_bystander_words.csv").empty
    assert not (ctx.chart_dir / "krisp_bystander_words.png").exists()


def test_order_section_lists_split_and_baseline_and_draws_charts(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    keys = ["work/1", "phone_calls/2"]
    _order_rows(keys, ORDER_ARMS).to_csv(ctx.res / "order_test.csv", index=False)
    lines = s.section_order(ctx)
    text = "\n".join(lines)
    assert "split path" in text and "Raw, no isolation" in text
    assert "Phone calls:" in text
    # Raw baseline comes first, then the isolator's placements in a fixed order.
    pooled = pd.read_csv(ctx.summary_dir / "order_test.csv")
    assert list(pooled["order"]) == ["none", "isolate_then_vad", "vad_then_isolate", "split"]
    split = pooled[pooled["order"] == "split"].iloc[0]
    assert split["false_barge_ins_per_min"] == 0.0
    assert abs(split["wer_pct"] - 8.0) < 1e-9
    assert (ctx.chart_dir / "placement_tradeoff.png").stat().st_size > 0
    assert (ctx.chart_dir / "order_test_false_triggers.png").stat().st_size > 0


def test_streaming_section_summarizes_modes(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    rows = []
    for key in ("work/1", "work/2"):
        for mode, ratio, wer in (
            ("whole_file", 1.0, 0.05),
            ("chunked", 3.0, 0.07),
            ("chunked_context", 1.1, 0.05),
        ):
            rows.append(
                {
                    "key": key,
                    "enhancer": "rnnoise",
                    "mode": mode,
                    "scenario": "work",
                    "chunk_ms": 200.0,
                    "context_ms": 1000.0,
                    "rtf": 0.01,
                    "boundary_ratio": ratio,
                    **TURN,
                    "substitutions": wer * 100,
                    "deletions": 0.0,
                    "insertions": 0.0,
                }
            )
    pd.DataFrame(rows).to_csv(ctx.res / "streaming.csv", index=False)
    text = "\n".join(s.section_streaming(ctx))
    assert "chunked, state restarts: WER 7.0%, edge jump 3.00" in text
    assert "chunked with warm-up context: WER 5.0%" in text
    summary = pd.read_csv(ctx.summary_dir / "streaming.csv")
    assert list(summary["mode"]) == ["whole_file", "chunked", "chunked_context"]
    assert (ctx.chart_dir / "streaming_check.png").stat().st_size > 0


def test_sections_skip_missing_results(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    assert s.section_order(ctx) == []
    assert s.section_streaming(ctx) == []
