"""Placement and streaming sections, plus the helpers that keep partial runs comparable."""

from __future__ import annotations

from typing import Any

import pandas as pd

from vibench.config import BenchConfig
from vibench.report import aggregate as agg
from vibench.report import charts
from vibench.report.context import SCENARIO_LABELS, ReportContext, _fmt, _label, _records

ORDER_NAMES = {
    "none": "no isolation",
    "isolate_then_vad": "isolate then VAD",
    "vad_then_isolate": "VAD then isolate",
    "split": "split path",
}


ORDER_BAR_LABELS = {
    "none": "No isolation",
    "isolate_then_vad": "Isolate, then VAD",
    "vad_then_isolate": "VAD, then isolate",
    "split": "Split path",
}


def _order_line(r: dict[str, Any]) -> str:
    return (
        f"{_label(r['enhancer'])}, {ORDER_NAMES.get(str(r['order']), r['order'])}: WER "
        f"{_fmt(float(r['wer_pct']))}%, false barge-ins/min "
        f"{_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander words/min "
        f"{_fmt(float(r['bystander_per_min']))}, missed target speech "
        f"{_fmt(float(r['miss_pct']))}%, turn-start delay "
        f"{_fmt(float(r['turn_start_delay_ms']), 0)} ms"
    )


def complete_files(df: pd.DataFrame, arm_cols: list[str]) -> pd.DataFrame:
    """Keep only files that have a row for every arm, so pooled numbers compare like with
    like even while a resumable run is still filling in."""
    arms = df[arm_cols].drop_duplicates().shape[0]
    per_file = df.groupby("key")[arm_cols].apply(lambda g: g.drop_duplicates().shape[0])
    return df[df["key"].isin(per_file[per_file == arms].index)]


def _sorted_arms(df: pd.DataFrame, cfg: BenchConfig, second: str, order: list[str]) -> pd.DataFrame:
    enh_rank = {e: i for i, e in enumerate(["raw", *cfg.enhancers])}
    sub_rank = {o: i for i, o in enumerate(order)}
    key = df["enhancer"].map(lambda e: enh_rank.get(str(e), 99)) * 100 + df[second].map(
        lambda o: sub_rank.get(str(o), 99)
    )
    return df.assign(_k=key).sort_values("_k").drop(columns="_k")


def section_order(ctx: ReportContext) -> list[str]:
    """Placement test: where the isolator sits (including the split path) on real audio."""
    path = ctx.res / "order_test.csv"
    if not path.exists():
        return []
    od = complete_files(pd.read_csv(path), ["enhancer", "order"])
    if od.empty:
        return []
    pooled = _sorted_arms(
        agg.turn_and_text_summary(od, ["enhancer", "order"]), ctx.cfg, "order", list(ORDER_NAMES)
    )
    pooled.to_csv(ctx.summary_dir / "order_test.csv", index=False)
    by_scen = _sorted_arms(
        agg.turn_and_text_summary(od, ["scenario", "enhancer", "order"]),
        ctx.cfg,
        "order",
        list(ORDER_NAMES),
    )
    by_scen.to_csv(ctx.summary_dir / "order_test_by_scenario.csv", index=False)
    charts.grouped_bars(
        pooled.assign(series=pooled["enhancer"]).rename(columns={"order": "grp"}),
        "grp",
        "series",
        "false_triggers_per_min",
        "VAD false triggers per minute",
        ctx.chart_dir / "order_test_false_triggers.png",
        ORDER_BAR_LABELS,
    )
    panels = [("All scenarios", pooled)]
    phone = by_scen[by_scen["scenario"] == "phone_calls"]
    if not phone.empty:
        panels.append(("Phone calls", phone))
    charts.placement_tradeoff(
        panels, "false_barge_ins_per_min", "wer_pct", ctx.chart_dir / "placement_tradeoff.png"
    )
    per_scenario = ", ".join(
        f"{SCENARIO_LABELS.get(str(k), k)} {v}"
        for k, v in od.groupby("scenario")["key"].nunique().items()
    )
    lines = [
        "## Placement test: where should the isolator sit?",
        "",
        f"{od['key'].nunique()} real recordings ({per_scenario}). Speech-to-text hears the "
        "audio gated by the VAD. Four placements:",
        "",
        "- no isolation: VAD and STT hear raw audio (the baseline)",
        "- isolate then VAD: VAD and STT hear isolated audio",
        "- VAD then isolate: VAD hears raw audio, STT hears isolated audio",
        "- split path: VAD hears isolated audio, STT hears raw audio",
        "",
        "Every isolated stream comes from the cache, so the split path cost no extra API time.",
        "",
        "All scenarios:",
        "",
    ]
    lines += [f"- {_order_line(r)}" for r in _records(pooled)]
    for scen in [s for s in ctx.cfg.krisp.scenarios if s in set(by_scen["scenario"])]:
        sub = by_scen[by_scen["scenario"] == scen]
        lines += ["", f"{SCENARIO_LABELS.get(scen, scen)}:", ""]
        lines += [f"- {_order_line(r)}" for r in _records(sub)]
    lines.append("")
    return lines


STREAM_MODE_NAMES = {
    "whole_file": "whole file",
    "chunked": "chunked, state restarts",
    "chunked_context": "chunked with warm-up context",
    "native_stream": "native stream",
}


def section_streaming(ctx: ReportContext) -> list[str]:
    """Whole file versus chunk-by-chunk processing."""
    path = ctx.res / "streaming.csv"
    if not path.exists():
        return []
    sd = complete_files(pd.read_csv(path), ["enhancer", "mode"])
    if sd.empty:
        return []
    summary = agg.turn_and_text_summary(sd, ["enhancer", "mode"])
    ratio = sd.groupby(["enhancer", "mode"], sort=False)["boundary_ratio"].mean().reset_index()
    summary = _sorted_arms(
        summary.merge(ratio, on=["enhancer", "mode"]), ctx.cfg, "mode", list(STREAM_MODE_NAMES)
    )
    summary.to_csv(ctx.summary_dir / "streaming.csv", index=False)
    sc = ctx.cfg.streaming_check
    names = {
        **charts.MODE_NAMES,
        "chunked": f"{sc.chunk_ms:g} ms chunks, state restarts",
        "chunked_context": f"{sc.chunk_ms:g} ms chunks + {sc.context_ms / 1000:g} s context",
        "native_stream": f"native stream ({sc.native_frame_ms:g} ms frames)",
    }
    charts.mode_bars(
        summary,
        [("wer_pct", "WER (%)"), ("boundary_ratio", "Edge jump vs neighbors (1 = invisible)")],
        ctx.chart_dir / "streaming_check.png",
        names,
    )
    lines = [
        "## Streaming check: whole file versus chunk by chunk",
        "",
        f"{sd['key'].nunique()} real recordings. Offline numbers can hide what happens when a "
        f"framework feeds a denoiser {sc.chunk_ms:g} ms at a time and the model's state restarts "
        f"at every chunk. The fix, feeding {sc.context_ms / 1000:g} s of past audio before each "
        "chunk and keeping only the new part, is measured too. Edge jump compares the "
        "sample-to-sample jump at chunk edges with the jumps within 1 ms of them (about 1 means "
        "no clicks). The live Krisp API already streams in 30 ms frames with server-side state, "
        "so its cached output is its streaming result (no extra API time).",
        "",
    ]
    for r in _records(summary):
        lines.append(
            f"- {_label(r['enhancer'])}, {STREAM_MODE_NAMES.get(str(r['mode']), r['mode'])}: "
            f"WER {_fmt(float(r['wer_pct']))}%, edge jump {_fmt(float(r['boundary_ratio']), 2)}, "
            f"false barge-ins/min {_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander "
            f"words/min {_fmt(float(r['bystander_per_min']))}"
        )
    lines.append("")
    return lines
