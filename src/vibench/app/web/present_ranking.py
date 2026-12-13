"""Hero, KPIs, scatter points, and the full ranking table."""

from __future__ import annotations

from collections.abc import Mapping

from vibench.app.web.labels import LATENCY_CHART_MAX_MS
from vibench.app.web.models import Hero, Kpi, ScatterPoint, TableRow, Tone
from vibench.app.web.present_fields import _float, _group, _placement, _rank, _text


def _delta_parts(
    best: Mapping[str, object], raw: Mapping[str, object], key: str, suffix: str
) -> tuple[str, Tone]:
    if _text(best, "option") == "raw" or not _text(raw, key):
        return "baseline", "flat"
    left, right = _float(best.get(key)), _float(raw.get(key))
    shown = f"vs {_text(raw, key)}{suffix} raw"
    if left is None or right is None or left == right:
        return shown, "flat"
    if left < right:
        return f"↓ {shown}", "good"
    return f"↑ {shown}", "bad"


def _kpis(
    meta: Mapping[str, object], best: Mapping[str, object], raw: Mapping[str, object]
) -> list[Kpi]:
    wer_delta, wer_tone = _delta_parts(best, raw, "wer_pct", "%")
    fbi_delta, fbi_tone = _delta_parts(best, raw, "false_barge_ins_per_min", "")
    by_delta, by_tone = _delta_parts(best, raw, "bystander_per_min", "")
    budget = _float(meta.get("budget_ms"))
    latency = _float(best.get("latency_ms"))
    if budget and latency is not None:
        inside = latency <= budget
        latency_delta = f"{'Within' if inside else 'Over'} {budget:.0f} ms budget"
        latency_tone = "good" if inside else "bad"
    else:
        latency_delta, latency_tone = "No budget set", "flat"
    wer = _text(best, "wer_pct") or "n/a"
    fbi = _text(best, "false_barge_ins_per_min") or "n/a"
    bystander = _text(best, "bystander_per_min") or "n/a"
    added = _text(best, "latency_ms") or "n/a"
    return [
        Kpi(
            label="WER",
            value=wer,
            unit="%" if wer != "n/a" else "",
            delta=wer_delta,
            tone=wer_tone,
        ),
        Kpi(
            label="False barge-ins",
            value=fbi,
            unit="/ min" if fbi != "n/a" else "",
            delta=fbi_delta,
            tone=fbi_tone,
        ),
        Kpi(
            label="Bystander words",
            value=bystander,
            unit="/ min" if bystander != "n/a" else "",
            delta=by_delta,
            tone=by_tone,
        ),
        Kpi(
            label="Added latency",
            value=added,
            unit="ms" if added != "n/a" else "",
            delta=latency_delta,
            tone=latency_tone,
        ),
    ]


def _hero(meta: Mapping[str, object], best: Mapping[str, object] | None) -> Hero | None:
    if not best:
        return None
    plan = meta.get("plan") if isinstance(meta.get("plan"), dict) else {}
    isolation = plan.get("isolation") if isinstance(plan, dict) else {}
    meaning = ""
    if isinstance(isolation, dict):
        meaning = str(isolation.get("placement_meaning") or "")
    if not meaning:
        meaning = _placement(best.get("placement"))
    budget = _float(meta.get("budget_ms"))
    budget_text = f"{budget:.0f} ms" if budget else "none"
    tele = "on" if meta.get("telephony_check") else "off"
    files = meta.get("inputs")
    count = len(files) if isinstance(files, list) else 0
    return Hero(
        label=_text(best, "label"),
        placement_label=_placement(best.get("placement")),
        meaning=meaning,
        score=_float(best.get("score")),
        meta=(
            f"{count} files · {_text(meta, 'scenario') or 'any'} · "
            f"budget {budget_text} · 8 kHz check {tele}"
        ),
    )


def _point(row: Mapping[str, object]) -> ScatterPoint:
    latency = _float(row.get("latency_ms"))
    wer = _float(row.get("wer_pct"))
    bystander = _float(row.get("bystander_per_min"))
    barge = _float(row.get("false_barge_ins_per_min"))
    return ScatterPoint(
        id=f"{_text(row, 'option')}/{_text(row, 'placement')}",
        option=_text(row, "option"),
        label=_text(row, "label"),
        placement=_text(row, "placement"),
        placement_label=_placement(row.get("placement")),
        group=_group(row),
        wer_pct=wer,
        latency_ms=latency,
        bystander_per_min=bystander,
        false_barge_ins_per_min=barge,
        score=_float(row.get("score")),
        rank=_rank(row.get("rank")),
        excluded_reason=_text(row, "excluded_reason") or None,
        latency_chart=latency is not None and wer is not None and latency <= LATENCY_CHART_MAX_MS,
        quality_chart=bystander is not None and barge is not None,
    )


def _table_row(row: Mapping[str, object]) -> TableRow:
    return TableRow(
        rank=_text(row, "rank"),
        option=_text(row, "option"),
        label=_text(row, "label"),
        placement=_text(row, "placement"),
        placement_label=_placement(row.get("placement")),
        group=_group(row),
        score=_text(row, "score"),
        wer_pct=_text(row, "wer_pct"),
        bystander_per_min=_text(row, "bystander_per_min"),
        false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
        false_triggers_per_min=_text(row, "false_triggers_per_min"),
        miss_pct=_text(row, "miss_pct"),
        turn_delay_ms=_text(row, "turn_delay_ms"),
        short_turn_drop_pct=_text(row, "short_turn_drop_pct"),
        onset_loss_db=_text(row, "onset_loss_db"),
        halluc_per_min=_text(row, "halluc_per_min"),
        digital_silence_pct=_text(row, "digital_silence_pct"),
        rtf=_text(row, "rtf"),
        latency_ms=_text(row, "latency_ms"),
        excluded_reason=_text(row, "excluded_reason"),
    )
