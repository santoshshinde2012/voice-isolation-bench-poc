"""Write a pick run to disk: markdown report, CSVs, chart, pipeline config, run.json, audio."""

from __future__ import annotations

import csv
import json
import math
from dataclasses import asdict
from pathlib import Path
from typing import Any

from vibench.audio import save_audio
from vibench.picker import architecture, snippets
from vibench.picker import enterprise_report as er
from vibench.picker.charts import tradeoff_chart
from vibench.picker.diff import LEGEND, to_markdown
from vibench.picker.engine import PickRun
from vibench.picker.enterprise_charts import latency_budget_chart
from vibench.picker.exporters import EXPORTERS, render_all
from vibench.picker.models import PLACEMENT_LABELS, CostRow, RankedConfig, Ranking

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
    "short_turn_drop_pct",
    "onset_loss_db",
    "halluc_per_min",
    "digital_silence_pct",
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
    "short_turns",
    "short_turns_dropped",
    "onset_loss_db",
    "digital_silence_pct",
    "halluc_words",
    "no_speech_s",
)

RANKING_COLUMNS = [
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
    ("short_turn_drop_pct", "Short turns dropped %"),
    ("onset_loss_db", "Onset loss dB"),
    ("halluc_per_min", "Silence words/min"),
    ("digital_silence_pct", "Digital silence %"),
    ("rtf", "RTF"),
    ("latency_ms", "Est. latency ms"),
    ("excluded_reason", "Not ranked because"),
]

COST_COLUMNS = [
    ("name", "Option"),
    ("kind", "Kind"),
    ("rtf", "RTF"),
    ("cores", "CPU cores at peak (est.)"),
    ("usd_per_month", "USD per month (est.)"),
    ("note", "Basis"),
]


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
        "short_turn_drop_pct": _num(s.short_turn_drop_pct, 0),
        "onset_loss_db": _num(s.onset_loss_db, 1),
        "halluc_per_min": _num(s.halluc_per_min, 1),
        "digital_silence_pct": _num(s.digital_silence_pct, 1),
        "rtf": _num(s.rtf, 4),
        "latency_ms": _num(s.latency_ms, 0),
        "files_ok": s.files_ok,
        "files_total": s.files_total,
        "excluded_reason": r.excluded_reason or "",
    }


def summary_rows_for(ranking: Ranking) -> list[dict[str, Any]]:
    return [_summary_row(r) for r in ranking.ranked]


def summary_rows(run: PickRun) -> list[dict[str, Any]]:
    return summary_rows_for(run.ranking)


def cost_rows(rows: list[CostRow]) -> list[dict[str, Any]]:
    return [
        {
            "name": c.name,
            "kind": c.kind,
            "rtf": _num(c.rtf, 4),
            "cores": _num(c.cores, 2),
            "usd_per_month": _num(c.usd_per_month, 2),
            "note": c.note,
        }
        for c in rows
    ]


def sweep_rows(run: PickRun) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for sweep in run.sweeps.values():
        for p in sweep.points:
            out.append(
                {
                    "stream": sweep.option,
                    "label": sweep.label,
                    "threshold": f"{p.threshold:g}",
                    "false_barge_ins_per_min": _num(p.false_barge_ins_per_min),
                    "miss_pct": _num(p.miss_pct),
                    "cost": _num(p.cost),
                    "configured": "yes" if math.isclose(p.threshold, sweep.configured) else "",
                    "best": "yes"
                    if sweep.best_threshold is not None
                    and math.isclose(p.threshold, sweep.best_threshold)
                    else "",
                }
            )
    return out


def _md_table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> list[str]:
    lines = [
        "| " + " | ".join(title for _, title in columns) + " |",
        "|" + "---|" * len(columns),
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(key, "")) for key, _ in columns) + " |")
    return lines


def _write_csv(
    path: Path, columns: tuple[str, ...] | list[str], rows: list[dict[str, Any]]
) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns))
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in columns})


def render_markdown(
    run: PickRun, chart: str | None = None, enterprise_chart: str | None = None
) -> str:
    rec = run.recommendation
    req = run.request
    budget = f"{req.budget_ms:.0f} ms" if req.budget_ms is not None else "none"
    lines = [
        f"# Voice isolation picker: run {run.run_id}",
        "",
        f"Created {run.created} (UTC). Scenario hint: {req.scenario}. Latency budget: {budget}. "
        f"8 kHz telephony check: {'on' if req.telephony_check else 'off'}.",
        "",
        "## Recommendation",
        "",
        f"**{rec.headline}**",
        "",
        *[f"- {r}" for r in rec.reasons],
        "",
        "## Findings",
        "",
        *[f"- **{a.title}** ({a.level}): {a.text}" for a in rec.advice],
        "",
    ]
    if chart:
        lines += ["## Trade-offs", "", f"![Trade-off chart]({chart})", ""]
    lines += [
        "## Ranking",
        "",
        "All metrics are lower-is-better. Rates are per minute of the relevant audio: bystander "
        "words and false events per minute of bystander-only or noise-only time; silence words "
        "per minute of no-speech time when the STT hears the whole, ungated stream.",
        "",
    ]
    lines += _md_table(summary_rows(run), RANKING_COLUMNS)
    weights = ", ".join(f"{k} {v:g}" for k, v in run.ranking.used_metrics.items()) or "none"
    lines += [
        "",
        f"Scored metrics and weights: {weights}.",
        "",
        "Placements: " + "; ".join(f"{k} = {v}" for k, v in PLACEMENT_LABELS.items()) + ".",
        "",
    ]
    if run.telephony is not None:
        tel_advice = next((a for a in run.recommendation.advice if a.code == "telephony"), None)
        verdict = tel_advice.title if tel_advice else "see the table"
        lines += [
            "## 8 kHz telephony check",
            "",
            "Every option ran again on a simulated phone channel: 300 to 3400 Hz band, 8 kHz, "
            "8-bit mu-law (G.711), back to 16 kHz.",
            "",
            f"Verdict: **{verdict}**.",
            "",
        ]
        lines += _md_table(summary_rows_for(run.telephony.ranking), RANKING_COLUMNS[:11])
        lines.append("")
    if run.sweeps:
        lines += [
            "## VAD threshold sweep",
            "",
            "cost = missed speech % + weight x false barge-ins per minute (lower is better).",
            "",
        ]
        lines += _md_table(
            sweep_rows(run),
            [
                ("label", "Stream"),
                ("threshold", "Threshold"),
                ("false_barge_ins_per_min", "False barge-ins/min"),
                ("miss_pct", "Missed %"),
                ("cost", "Cost"),
                ("configured", "Configured"),
                ("best", "Best"),
            ],
        )
        lines.append("")
    if run.costs:
        lines += [
            f"## Cost at {req.monthly_hours:g} audio hours per month (estimate)",
            "",
            "Local: CPU cores at peak = monthly hours / hours per month x peak factor x RTF. "
            "APIs: public list price x hours. Estimates only; RTF is offline, on this machine.",
            "",
        ]
        lines += _md_table(cost_rows(run.costs), COST_COLUMNS)
        lines.append("")
    if run.plan is not None:
        lines += architecture.markdown(
            snippets.plan_dict(run.plan), [e.filename for e in EXPORTERS.values()]
        )
    if run.enterprise is not None:
        lines += er.markdown(er.to_dict(run.enterprise), "##", enterprise_chart)
    if run.diffs:
        legend = ", ".join(f"{k}: {v}" for k, v in LEGEND.items())
        lines += [
            "## Transcript diffs",
            "",
            f"Marks: ~~dropped~~, *wrong or extra*, **bystander or silence**. ({legend})",
            "",
        ]
        for stem, views in run.diffs.items():
            lines += [f"### {stem}", ""]
            for v in views:
                lines += [f"- {v.label} ({v.config_id}): {to_markdown(v.tokens)}"]
            lines.append("")
    lines += ["## Inputs", ""]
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


def _per_file(rows: list[Any]) -> list[dict[str, Any]]:
    out = []
    for m in rows:
        row = asdict(m)
        delays = row.pop("turn_start_delays")
        row["mean_turn_start_delay_s"] = _num(sum(delays) / len(delays), 3) if delays else ""
        out.append(row)
    return out


def write_run(run: PickRun, out_dir: Path) -> Path:
    """Write everything for ``run`` into ``out_dir/run_id`` and return that folder."""
    folder = out_dir / run.run_id
    folder.mkdir(parents=True, exist_ok=True)
    _write_csv(folder / "summary.csv", SUMMARY_COLUMNS, summary_rows(run))
    _write_csv(folder / "per_file.csv", PER_FILE_COLUMNS, _per_file(run.measurements))
    if run.telephony is not None:
        _write_csv(
            folder / "telephony_summary.csv",
            SUMMARY_COLUMNS,
            summary_rows_for(run.telephony.ranking),
        )
    if run.sweeps:
        _write_csv(
            folder / "vad_sweep.csv",
            [
                "stream",
                "label",
                "threshold",
                "false_barge_ins_per_min",
                "miss_pct",
                "cost",
                "configured",
                "best",
            ],
            sweep_rows(run),
        )
    if run.costs:
        _write_csv(folder / "costs.csv", [k for k, _ in COST_COLUMNS], cost_rows(run.costs))
    chart = tradeoff_chart(run.ranking.ranked, run.request.budget_ms, folder / "tradeoff.png")
    exports = render_all(run.plan) if run.plan is not None else {}
    for name, text in exports.items():
        (folder / EXPORTERS[name].filename).write_text(text, encoding="utf-8")
    enterprise = er.to_dict(run.enterprise) if run.enterprise is not None else None
    ent_chart = None
    if enterprise is not None:
        ent_chart = latency_budget_chart(enterprise, folder / "enterprise.png")
        _write_csv(
            folder / "enterprise_latency.csv",
            [k for k, _ in er.LATENCY_COLUMNS],
            er.latency_rows(enterprise),
        )
        _write_csv(
            folder / "enterprise_capacity.csv",
            [k for k, _ in er.CAPACITY_COLUMNS],
            er.capacity_rows(enterprise),
        )
        _write_csv(
            folder / "enterprise_compliance.csv",
            [k for k, _ in er.compliance_columns(enterprise)],
            er.compliance_rows(enterprise),
        )
    (folder / "report.md").write_text(
        render_markdown(run, chart.name if chart else None, ent_chart.name if ent_chart else None),
        encoding="utf-8",
    )
    audio_index: dict[str, dict[str, str]] = {}
    for stem, by_option in run.audio.items():
        audio_index[stem] = {}
        for option, samples in by_option.items():
            rel = Path("audio") / stem / f"{option}.wav"
            save_audio(folder / rel, samples, run.sample_rate)
            audio_index[stem][option] = str(rel)
    rec = run.recommendation
    best = run.ranking.best
    meta = {
        "run_id": run.run_id,
        "created": run.created,
        "scenario": run.request.scenario,
        "budget_ms": run.request.budget_ms,
        "telephony_check": run.request.telephony_check,
        "monthly_hours": run.request.monthly_hours,
        "headline": rec.headline,
        "reasons": list(rec.reasons),
        "caveats": list(rec.caveats),
        "advice": [asdict(a) for a in rec.advice],
        "best": _summary_row(best) if best else None,
        "options": {o.name: o.label for o in run.options},
        "inputs": [asdict(i) for i in run.inputs],
        "audio": audio_index,
        "chart": chart.name if chart else None,
        "telephony": (
            {
                "bypass": run.telephony.bypass,
                "summary": summary_rows_for(run.telephony.ranking),
            }
            if run.telephony
            else None
        ),
        "sweeps": sweep_rows(run),
        "costs": cost_rows(run.costs),
        "plan": snippets.plan_dict(run.plan) if run.plan else None,
        "exports": exports,
        "enterprise": enterprise,
        "enterprise_chart": ent_chart.name if ent_chart else None,
        "diffs": {
            stem: [
                {
                    "config_id": v.config_id,
                    "label": v.label,
                    "tokens": [[t.tag, t.text] for t in v.tokens],
                    "counts": v.counts,
                }
                for v in views
            ]
            for stem, views in run.diffs.items()
        },
    }
    # Readers use run.json as the completion marker. Publish only complete JSON.
    pending = folder / "run.json.partial"
    pending.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    pending.replace(folder / "run.json")
    return folder
