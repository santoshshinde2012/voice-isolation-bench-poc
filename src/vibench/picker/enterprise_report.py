"""Tables and Markdown for an enterprise assessment, built from its JSON form so saved runs,
the web app and ``outputs/report.md`` render the same thing. No code blocks, only tables."""

from __future__ import annotations

import math
from dataclasses import asdict
from typing import Any

from vibench.picker.enterprise import REQUIREMENTS, EnterpriseAssessment

STATUS_TEXT = {
    "pass": "Pass",
    "conditional": "Conditional",
    "fail": "Fail",
    "not measured": "Not measured",
}

LATENCY_COLUMNS = [
    ("label", "Deployment"),
    ("algorithmic_ms", "Frame + model ms"),
    ("compute_p95_ms", "Compute p95 ms"),
    ("network_p95_ms", "Network p95 ms"),
    ("total_p50_ms", "Total p50 ms"),
    ("total_p95_ms", "Total p95 ms"),
    ("share", "Share of budgets (p95)"),
    ("verdict", "Verdict"),
]
CAPACITY_COLUMNS = [
    ("label", "Deployment"),
    ("rtf_p50", "RTF p50"),
    ("streams_per_core", "Streams per core"),
    ("minutes", "Minutes/month"),
    ("peak_streams", "Peak streams"),
    ("cores", "vCPU at peak"),
    ("usd_per_month", "USD/month (est.)"),
    ("basis", "Basis"),
]
SCORE_DIMS = ("Quality", "Latency", "Scale and cost", "Compliance", "Reliability", "Integration")


def to_dict(a: EnterpriseAssessment) -> dict[str, Any]:
    return asdict(a)


def _num(v: Any, digits: int = 1) -> str:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    if not math.isfinite(f):
        return "n/a"
    return f"{f:,.{digits}f}"


def status_text(status: str) -> str:
    return STATUS_TEXT.get(status, status)


def latency_rows(d: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for r in d.get("latency", []):
        share = ", ".join(f"{v:.0f}% of {k} ms" for k, v in r["budget_share_pct"].items())
        rows.append(
            {
                "label": r["label"],
                "algorithmic_ms": _num(r["algorithmic_ms"], 0),
                "compute_p95_ms": _num(r["compute_p95_ms"], 1),
                "network_p95_ms": _num(r["network_p95_ms"], 0),
                "total_p50_ms": _num(r["total_p50_ms"], 0),
                "total_p95_ms": _num(r["total_p95_ms"], 0),
                "share": share,
                "verdict": status_text(r["verdict"]["status"]),
            }
        )
    return rows


def capacity_rows(d: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for r in d.get("capacity", []):
        for v in r["volumes"]:
            rows.append(
                {
                    "label": r["label"],
                    "rtf_p50": _num(r["rtf_p50"], 4),
                    "streams_per_core": _num(r["streams_per_core"], 0),
                    "minutes": _num(v["minutes"], 0),
                    "peak_streams": _num(v["peak_streams"], 0),
                    "cores": _num(v["cores"], 1),
                    "usd_per_month": _num(v["usd_per_month"], 0),
                    "basis": v["basis"],
                }
            )
    return rows


def compliance_rows(d: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for r in d.get("compliance", []):
        row = {"label": r["label"]}
        for name, verdict in r["cells"].items():
            row[name] = f"{status_text(verdict['status'])}: {verdict['note']}"
        rows.append(row)
    return rows


def compliance_columns(d: dict[str, Any]) -> list[tuple[str, str]]:
    names: list[str] = []
    for r in d.get("compliance", []):
        names += [n for n in r["cells"] if n not in names]
    return [("label", "Deployment"), *((n, REQUIREMENTS[n].label) for n in names)]


def scorecard_rows(d: dict[str, Any]) -> list[dict[str, str]]:
    rows = []
    for c in d.get("scorecards", []):
        row = {"label": c["label"], "overall": status_text(c["overall"])}
        for dim in SCORE_DIMS:
            row[dim] = status_text(c["dims"][dim]["status"]) if dim in c["dims"] else ""
        rows.append(row)
    return rows


def md_table(rows: list[dict[str, str]], columns: list[tuple[str, str]]) -> list[str]:
    out = ["| " + " | ".join(t for _, t in columns) + " |", "|" + "---|" * len(columns)]
    out += ["| " + " | ".join(str(r.get(k, "")) for k, _ in columns) + " |" for r in rows]
    return out


def markdown(d: dict[str, Any], level: str = "##", chart: str | None = None) -> list[str]:
    reqs = ", ".join(REQUIREMENTS[r].label for r in d.get("requirements", [])) or "none selected"
    lines = [
        f"{level} Enterprise readiness",
        "",
        f"Compliance requirements: {reqs}. Network profile: {d.get('network_label', '')}.",
        "",
        f"**Recommended deployment:** {d.get('recommendation', '')}",
        "",
    ]
    if chart:
        lines += [f"![Latency budget]({chart})", ""]
    lines += [f"{level}# Scorecard", ""]
    lines += md_table(
        scorecard_rows(d),
        [("label", "Deployment"), *((x, x) for x in SCORE_DIMS), ("overall", "Overall")],
    )
    lines += ["", f"{level}# Latency budget", ""]
    lines += md_table(latency_rows(d), LATENCY_COLUMNS)
    lines += ["", f"{level}# Capacity and unit economics (estimate)", ""]
    lines += md_table(capacity_rows(d), CAPACITY_COLUMNS)
    lines += ["", f"{level}# Compliance and data residency gate", ""]
    lines += md_table(compliance_rows(d), compliance_columns(d))
    lines += ["", f"{level}# Assumptions and sources", ""]
    lines += [f"- {a}" for a in d.get("assumptions", [])]
    lines += [f"- Source: {s}" for s in d.get("sources", [])]
    lines.append("")
    return lines
