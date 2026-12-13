"""Cost, telephony, VAD sweep, and Krisp result panels."""

from __future__ import annotations

from collections.abc import Mapping

from vibench.app.web.models import (
    CostCard,
    CostLine,
    CostView,
    Finding,
    KrispRun,
    TelephonyRow,
    TelephonyView,
    VadRow,
    VadView,
)
from vibench.app.web.present_fields import _CLOUD_OPTIONS, _float, _money, _placement, _text
from vibench.picker.service import SavedRun


def _costs(meta: Mapping[str, object], best: Mapping[str, object] | None) -> CostView:
    hours = _float(meta.get("monthly_hours")) or 0.0
    raw_rows = meta.get("costs")
    costs = [row for row in raw_rows if isinstance(row, dict)] if isinstance(raw_rows, list) else []
    if hours <= 0 or not costs:
        return CostView(
            cards=[],
            rows=[],
            footnote=("Set monthly audio hours and run again to estimate CPU cores and API cost."),
        )
    label = _text(best, "label") if best else ""
    pick = next((row for row in costs if _text(row, "name") == label), None)
    if pick and _text(pick, "usd_per_month"):
        pick_value, pick_unit = _money(pick.get("usd_per_month")), "/ month"
    elif pick and _text(pick, "cores"):
        pick_value, pick_unit = _text(pick, "cores"), "vCPU at peak"
    else:
        pick_value, pick_unit = "n/a", ""
    local = [
        number
        for row in costs
        if _text(row, "kind") == "local"
        for number in (_float(row.get("cores")),)
        if number is not None and number > 0
    ]
    local_value = f"{min(local):.2f}-{max(local):.2f}" if local else "n/a"
    cards = [
        CostCard(
            label="Monthly audio",
            value=f"{hours:,.0f}",
            unit="hours",
            note="Peak factor x measured RTF",
        ),
        CostCard(label="Recommended option", value=pick_value, unit=pick_unit, note=label),
        CostCard(
            label="Local filters at peak",
            value=local_value,
            unit="vCPU",
            note="No per-hour fees",
        ),
    ]
    lines = [
        CostLine(
            name=_text(row, "name"),
            kind=_text(row, "kind"),
            rtf=_text(row, "rtf"),
            cores=_text(row, "cores"),
            usd_per_month=_money(row.get("usd_per_month")),
            note=_text(row, "note"),
        )
        for row in costs
    ]
    return CostView(
        cards=cards,
        rows=lines,
        footnote=(
            f"Estimates for {hours:,.0f} audio hours per month. Local options: CPU cores at peak "
            "= hours / 730 x peak factor x measured RTF on this machine. APIs: public list price "
            "x hours. Check current prices before deciding."
        ),
    )


def _telephony(meta: Mapping[str, object], findings: list[Finding]) -> TelephonyView:
    tel = meta.get("telephony")
    advice = next((item for item in findings if item.code == "telephony"), None)
    if not isinstance(tel, dict):
        return TelephonyView(
            enabled=False,
            title="8 kHz telephony check is off",
            text=(
                "Turn on the 8 kHz check to see how each option behaves on a G.711 phone channel "
                "(300 to 3400 Hz, 8 kHz mu-law, then back to 16 kHz)."
            ),
            rows=[],
        )
    if advice is not None:
        title, text = advice.title, advice.text
    elif tel.get("bypass"):
        title, text = "Bypass on 8 kHz telephony", ""
    else:
        title, text = "8 kHz check", ""
    summary = tel.get("summary")
    rows: list[TelephonyRow] = []
    if isinstance(summary, list):
        for row in summary:
            if not isinstance(row, dict):
                continue
            rows.append(
                TelephonyRow(
                    rank=_text(row, "rank"),
                    label=_text(row, "label"),
                    placement_label=_placement(row.get("placement")),
                    score=_text(row, "score"),
                    wer_pct=_text(row, "wer_pct"),
                    false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
                    bystander_per_min=_text(row, "bystander_per_min"),
                    miss_pct=_text(row, "miss_pct"),
                    turn_delay_ms=_text(row, "turn_delay_ms"),
                )
            )
    return TelephonyView(enabled=True, title=title, text=text, rows=rows)


def _vad(meta: Mapping[str, object]) -> VadView:
    sweeps = meta.get("sweeps")
    rows: list[VadRow] = []
    if isinstance(sweeps, list):
        for row in sweeps:
            if not isinstance(row, dict):
                continue
            rows.append(
                VadRow(
                    label=_text(row, "label"),
                    threshold=_text(row, "threshold"),
                    miss_pct=_text(row, "miss_pct"),
                    false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
                    cost=_text(row, "cost"),
                    configured=_text(row, "configured"),
                    best=_text(row, "best"),
                )
            )
    return VadView(
        intro=(
            "Isolation changes speech probabilities, so a threshold tuned on raw audio can be "
            "wrong on the isolated stream. Cost = missed speech % + 5 x false barge-ins per minute."
        ),
        rows=rows,
    )


def _krisp_results(run: SavedRun) -> KrispRun | None:
    options = run.meta.get("options")
    rows = [row for row in run.summary if row.get("option") in _CLOUD_OPTIONS]
    if not isinstance(options, dict) and not rows:
        return None
    label = (
        str((options or {}).get("krisp") or (options or {}).get("krisp_api") or "")
        if isinstance(options, dict)
        else ""
    )
    if not label and rows:
        label = _text(rows[0], "label")
    measured = any((_float(row.get("files_ok")) or 0) > 0 for row in rows)
    if label.startswith("Krisp API cache"):
        return KrispRun(mode="cache_only", measured=measured)
    if label.startswith("Krisp API"):
        return KrispRun(mode="api", measured=measured)
    if "published output" in label:
        return KrispRun(mode="published", measured=measured)
    if label or rows:
        return None
    return KrispRun(mode="not_included", measured=False)
