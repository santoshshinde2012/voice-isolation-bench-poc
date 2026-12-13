"""Enterprise readiness: scorecards, latency, capacity, and compliance."""

from __future__ import annotations

from collections.abc import Mapping

from vibench.app.web.models import (
    CapacityRow,
    ComplianceCell,
    ComplianceRow,
    DimCell,
    LatencyBar,
    LatencyDetail,
    Scorecard,
)
from vibench.picker import enterprise_report as er


def _scorecards(enterprise: Mapping[str, object]) -> list[Scorecard]:
    recommended = enterprise.get("recommended")
    cards: list[Scorecard] = []
    raw_cards = enterprise.get("scorecards")
    if not isinstance(raw_cards, list):
        return cards
    for card in raw_cards:
        if not isinstance(card, dict):
            continue
        dims_raw = card.get("dims") if isinstance(card.get("dims"), dict) else {}
        dims: list[DimCell] = []
        for name in er.SCORE_DIMS:
            cell = dims_raw.get(name) if isinstance(dims_raw, dict) else None
            status = "not measured"
            note = ""
            if isinstance(cell, dict):
                status = str(cell.get("status") or status)
                note = str(cell.get("note") or "")
            dims.append(DimCell(name=name, status=status, note=note))
        cards.append(
            Scorecard(
                deployment=str(card.get("deployment") or ""),
                label=str(card.get("label") or ""),
                recommended=card.get("deployment") == recommended,
                overall=str(card.get("overall") or "not measured"),
                dims=dims,
            )
        )
    return cards


def _latency_bars(enterprise: Mapping[str, object]) -> list[LatencyBar]:
    rows = enterprise.get("latency")
    if not isinstance(rows, list):
        return []
    bars: list[LatencyBar] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        verdict = row.get("verdict")
        status = verdict.get("status") if isinstance(verdict, dict) else "not measured"
        bars.append(
            LatencyBar(
                label=str(row.get("label") or ""),
                algorithmic_ms=float(row.get("algorithmic_ms") or 0),
                compute_p95_ms=float(row.get("compute_p95_ms") or 0),
                network_p95_ms=float(row.get("network_p95_ms") or 0),
                total_p95_ms=float(row.get("total_p95_ms") or 0),
                verdict=str(status or "not measured"),
            )
        )
    return bars


def _latency_ready(enterprise: Mapping[str, object]) -> bool:
    rows = enterprise.get("latency")
    return isinstance(rows, list) and all(
        isinstance(row, dict) and isinstance(row.get("budget_share_pct"), dict) for row in rows
    )


def _latency_detail(enterprise: Mapping[str, object]) -> list[LatencyDetail]:
    if not _latency_ready(enterprise):
        return []
    return [
        LatencyDetail(
            label=row["label"],
            algorithmic_ms=row["algorithmic_ms"],
            compute_p95_ms=row["compute_p95_ms"],
            network_p95_ms=row["network_p95_ms"],
            total_p50_ms=row["total_p50_ms"],
            total_p95_ms=row["total_p95_ms"],
            share=row["share"],
            verdict=row["verdict"],
        )
        for row in er.latency_rows(dict(enterprise))
    ]


def _capacity(enterprise: Mapping[str, object]) -> list[CapacityRow]:
    rows = enterprise.get("capacity")
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and isinstance(row.get("volumes"), list) for row in rows
    ):
        return []
    return [
        CapacityRow(
            label=row["label"],
            rtf_p50=row["rtf_p50"],
            streams_per_core=row["streams_per_core"],
            minutes=row["minutes"],
            peak_streams=row["peak_streams"],
            cores=row["cores"],
            usd_per_month=row["usd_per_month"],
            basis=row["basis"],
        )
        for row in er.capacity_rows(dict(enterprise))
    ]


def _compliance_rows(enterprise: Mapping[str, object]) -> list[ComplianceRow]:
    raw_rows = enterprise.get("compliance")
    if not isinstance(raw_rows, list):
        return []
    columns = er.compliance_columns(dict(enterprise))
    out: list[ComplianceRow] = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        cells: list[ComplianceCell] = []
        values = row.get("cells") if isinstance(row.get("cells"), dict) else {}
        for name, title in columns[1:]:
            verdict = values.get(name) if isinstance(values, dict) else None
            if not isinstance(verdict, dict):
                continue
            cells.append(
                ComplianceCell(
                    name=name,
                    label=title,
                    status=str(verdict.get("status") or "not measured"),
                    note=str(verdict.get("note") or ""),
                )
            )
        out.append(ComplianceRow(label=str(row.get("label") or ""), cells=cells))
    return out
