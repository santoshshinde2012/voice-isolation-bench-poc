"""Write a pick run to disk: markdown report, CSVs, run.json and playback audio."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any

from vibench.audio import save_audio
from vibench.picker.engine import PickRun
from vibench.picker.models import PLACEMENT_LABELS, RankedConfig

SUMMARY_COLUMNS = (
    "rank",
    "option",
    "label",
    "placement",
    "score",
    "wer_pct",
    "bystander_per_min",
    "false_barge_ins_per_min",
    "false_triggers_per_min",
    "miss_pct",
    "turn_delay_ms",
    "rtf",
    "latency_ms",
    "files_ok",
    "files_total",
    "excluded_reason",
)

PER_FILE_COLUMNS = (
    "file",
    "option",
    "placement",
    "status",
    "reason",
    "rtf",
    "errors",
    "ref_words",
    "bystander_words",
    "bystander_seconds",
    "false_triggers",
    "false_barge_ins",
    "non_target_s",
    "target_s",
    "missed_target_s",
    "mean_turn_start_delay_s",
)


def _num(value: float | None, digits: int = 2) -> str:
    if value is None or not math.isfinite(value):
        return ""
    return f"{value:.{digits}f}"


def _summary_row(r: RankedConfig) -> dict[str, Any]:
    s = r.summary
    return {
        "rank": r.rank or "",
        "option": s.option,
        "label": s.label,
        "placement": s.placement,
        "score": _num(r.score, 3),
        "wer_pct": _num(s.wer_pct),
        "bystander_per_min": _num(s.bystander_per_min),
        "false_barge_ins_per_min": _num(s.false_barge_ins_per_min),
        "false_triggers_per_min": _num(s.false_triggers_per_min),
        "miss_pct": _num(s.miss_pct),
        "turn_delay_ms": _num(s.turn_delay_ms, 0),
        "rtf": _num(s.rtf, 4),
        "latency_ms": _num(s.latency_ms, 0),
        "files_ok": s.files_ok,
        "files_total": s.files_total,
        "excluded_reason": r.excluded_reason or "",
    }


def summary_rows(run: PickRun) -> list[dict[str, Any]]:
    return [_summary_row(r) for r in run.ranking.ranked]


def _md_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> list[str]:
    lines = [
        "| " + " | ".join(title for _, title in columns) + " |",
        "|" + "---|" * len(columns),
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(key, "")) for key, _ in columns) + " |")
    return lines


def render_markdown(run: PickRun) -> str:
    rec = run.recommendation
    budget = f"{run.budget_ms:.0f} ms" if run.budget_ms is not None else "none"
    lines = [
        f"# Voice isolation picker: run {run.run_id}",
        "",
        f"Created {run.created} (UTC). Scenario hint: {run.scenario}. Latency budget: {budget}.",
        "",
        "## Recommendation",
        "",
        f"**{rec.headline}**",
        "",
        *[f"- {r}" for r in rec.reasons],
        "",
        "## Ranking",
        "",
        "All metrics are lower-is-better. Rates are per minute of the relevant audio: bystander "
        "words and false events per minute of bystander-only or noise-only time.",
        "",
    ]
    columns = [
        ("rank", "Rank"),
        ("label", "Option"),
        ("placement", "Placement"),
        ("score", "Score"),
        ("wer_pct", "WER %"),
        ("bystander_per_min", "Bystander words/min"),
        ("false_barge_ins_per_min", "False barge-ins/min"),
        ("false_triggers_per_min", "False triggers/min"),
        ("miss_pct", "Missed speech %"),
        ("turn_delay_ms", "Turn-start delay ms"),
        ("rtf", "RTF"),
        ("latency_ms", "Est. latency ms"),
        ("excluded_reason", "Not ranked because"),
    ]
    lines += _md_table(summary_rows(run), columns)
    weights = ", ".join(f"{k} {v:g}" for k, v in run.ranking.used_metrics.items()) or "none"
    lines += [
        "",
        f"Scored metrics and weights: {weights}.",
        "",
        "Placements: " + "; ".join(f"`{k}` = {v}" for k, v in PLACEMENT_LABELS.items()) + ".",
        "",
        "## Inputs",
        "",
    ]
    lines += _md_table(
        [asdict(i) | {"krisp_match": i.krisp_match or ""} for i in run.inputs],
        [
            ("file", "File"),
            ("duration_s", "Seconds"),
            ("reference_source", "Reference transcript"),
            ("segments_source", "Speaker labels"),
            ("krisp_match", "Krisp benchmark file"),
        ],
    )
    lines += ["", "## Caveats", "", *[f"- {c}" for c in rec.caveats], ""]
    return "\n".join(lines)


def write_run(run: PickRun, out_dir: Path) -> Path:
    """Write everything for ``run`` into ``out_dir/run_id`` and return that folder."""
    folder = out_dir / run.run_id
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / "summary.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUMMARY_COLUMNS)
        writer.writeheader()
        writer.writerows(summary_rows(run))
    with (folder / "per_file.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PER_FILE_COLUMNS)
        writer.writeheader()
        for m in run.measurements:
            row = asdict(m)
            delays = row.pop("turn_start_delays")
            row["mean_turn_start_delay_s"] = _num(sum(delays) / len(delays), 3) if delays else ""
            writer.writerow({k: row.get(k, "") for k in PER_FILE_COLUMNS})
    (folder / "report.md").write_text(render_markdown(run), encoding="utf-8")
    audio_index: dict[str, dict[str, str]] = {}
    for stem, by_option in run.audio.items():
        audio_index[stem] = {}
        for option, samples in by_option.items():
            rel = Path("audio") / stem / f"{option}.wav"
            save_audio(folder / rel, samples, run.sample_rate)
            audio_index[stem][option] = str(rel)
    meta = {
        "run_id": run.run_id,
        "created": run.created,
        "scenario": run.scenario,
        "budget_ms": run.budget_ms,
        "headline": run.recommendation.headline,
        "reasons": list(run.recommendation.reasons),
        "caveats": list(run.recommendation.caveats),
        "options": {o.name: o.label for o in run.options},
        "inputs": [asdict(i) for i in run.inputs],
        "audio": audio_index,
    }
    (folder / "run.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return folder
