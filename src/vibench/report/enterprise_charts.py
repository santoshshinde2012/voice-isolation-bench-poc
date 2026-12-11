"""Publication charts for the enterprise analysis: white background, no titles, short labels.

Each function takes the JSON form of an assessment (or a plain table) so saved picker runs and
``outputs/report.md`` draw the same figures."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import ListedColormap
from matplotlib.patches import Patch

from vibench.picker.enterprise import REQUIREMENTS
from vibench.report.charts import _save, wrap_label

SEGMENTS = (
    ("algorithmic_ms", "Frame + model look-ahead", "#3538CD"),
    ("compute_p95_ms", "Compute (p95)", "#12B76A"),
    ("network_p95_ms", "Network round trip (p95)", "#F79009"),
)
STATUS_COLORS = {
    "pass": "#D1FADF",
    "conditional": "#FEF0C7",
    "fail": "#FEE4E2",
    "not measured": "#F2F4F7",
}
STATUS_SHORT = {"pass": "Pass", "conditional": "Conditional", "fail": "Fail", "not measured": "n/a"}
TIER_COLORS = {"primary": "#D81B60", "fallback": "#43A047", "raw": "#9E9E9E"}


def latency_budget_chart(d: dict[str, Any], path: Path) -> Path | None:
    rows = d.get("latency", [])
    if not rows:
        return None
    budgets = [float(k) for k in rows[0]["budget_share_pct"]]
    fig, ax = plt.subplots(figsize=(9.5, 0.75 * len(rows) + 1.8))
    ys = np.arange(len(rows))[::-1]
    for y, r in zip(ys, rows, strict=True):
        left = 0.0
        for key, _label, color in SEGMENTS:
            v = float(r[key]) if math.isfinite(float(r[key])) else 0.0
            if v > 0:
                ax.barh(y, v, left=left, color=color, height=0.55)
            left += v
        ax.text(left + 6, y, f"{float(r['total_p95_ms']):.0f} ms", va="center", fontsize=10)
    top = max(max(budgets), max(float(r["total_p95_ms"]) for r in rows)) * 1.12
    for b in budgets:
        ax.axvline(b, color="#667085", linestyle="--", linewidth=1)
        ax.text(b + 4, len(rows) - 0.35, f"{b:g} ms budget", ha="left", fontsize=9, color="#475467")
    ax.set_yticks(ys)
    ax.set_yticklabels([wrap_label(r.get("chart_label") or r["label"], 26) for r in rows])
    ax.set_xlim(0, top)
    ax.set_ylim(-0.6, len(rows) - 0.1)
    ax.set_xlabel("Added latency of the isolation stage, ms (p95)")
    ax.grid(axis="y", visible=False)
    ax.legend(
        handles=[Patch(color=c, label=lbl) for _, lbl, c in SEGMENTS],
        frameon=False,
        fontsize=9,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.2),
        ncol=3,
    )
    return _save(fig, path)


def capacity_cost_chart(d: dict[str, Any], path: Path) -> Path | None:
    rows = d.get("capacity", [])
    if not rows:
        return None
    labels = [wrap_label(r["label"], 16) for r in rows]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.8))
    spc = [float(r["streams_per_core"]) for r in rows]
    xs = np.arange(len(rows))
    a1.bar(xs, [v if math.isfinite(v) else 0 for v in spc], color="#3538CD", width=0.6)
    for x, v in zip(xs, spc, strict=True):
        a1.text(
            x,
            (v if math.isfinite(v) else 0) * 1.02 + 0.5,
            f"{v:.0f}" if math.isfinite(v) else "n/a",
            ha="center",
            fontsize=9,
        )
    a1.set_xticks(xs)
    a1.set_xticklabels(labels, fontsize=9)
    a1.set_ylabel("Concurrent streams per CPU core")
    volumes = [v["minutes"] for v in rows[0]["volumes"]]
    width = 0.8 / max(1, len(volumes))
    shades = ["#98A2B3", "#344054", "#101828"]
    for i, minutes in enumerate(volumes):
        vals = []
        for r in rows:
            usd = float(r["volumes"][i]["usd_per_month"])
            vals.append(usd if math.isfinite(usd) else np.nan)
        pos = xs + (i - (len(volumes) - 1) / 2) * width
        a2.bar(
            pos,
            vals,
            width=width * 0.95,
            color=shades[i % len(shades)],
            label=f"{minutes:,.0f} min/month",
        )
        for x, v in zip(pos, vals, strict=True):
            if math.isfinite(v):
                a2.text(x, v * 1.12, f"${v:,.0f}", ha="center", va="bottom", fontsize=8)
    finite = [
        float(v["usd_per_month"])
        for r in rows
        for v in r["volumes"]
        if math.isfinite(float(v["usd_per_month"]))
    ]
    low, high = (min(finite), max(finite)) if finite else (1.0, 10.0)
    a2.set_yscale("log")
    a2.set_ylim(low / 4, high * 6)
    for x, r in zip(xs, rows, strict=True):
        if not any(math.isfinite(float(v["usd_per_month"])) for v in r["volumes"]):
            a2.text(x, low / 2, "Enterprise\nquote", ha="center", va="center", fontsize=9)
    a2.set_xticks(xs)
    a2.set_xticklabels(labels, fontsize=9)
    a2.set_ylabel("Estimated USD per month (log scale)")
    fig.legend(
        *a2.get_legend_handles_labels(),
        frameon=False,
        fontsize=9,
        loc="lower center",
        ncol=len(volumes),
    )
    fig.tight_layout(rect=(0, 0.08, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


def compliance_matrix_chart(d: dict[str, Any], path: Path) -> Path | None:
    rows = d.get("compliance", [])
    if not rows:
        return None
    reqs = [n for n in REQUIREMENTS if n in rows[0]["cells"]]
    order = list(STATUS_COLORS)
    grid = np.array([[order.index(r["cells"][n]["status"]) for n in reqs] for r in rows])
    fig, ax = plt.subplots(figsize=(1.9 * len(reqs) + 3.2, 0.7 * len(rows) + 1.4))
    ax.imshow(
        grid,
        cmap=ListedColormap([STATUS_COLORS[s] for s in order]),
        vmin=0,
        vmax=len(order) - 1,
        aspect="auto",
    )
    for i, r in enumerate(rows):
        for j, n in enumerate(reqs):
            ax.text(
                j,
                i,
                STATUS_SHORT[r["cells"][n]["status"]],
                ha="center",
                va="center",
                fontsize=10,
                color="#101828",
            )
    ax.set_xticks(range(len(reqs)))
    ax.set_xticklabels([wrap_label(REQUIREMENTS[n].label, 14) for n in reqs], fontsize=9)
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r["label"] for r in rows], fontsize=9)
    ax.tick_params(length=0)
    ax.grid(False)
    for side in ("left", "bottom", "top", "right"):
        ax.spines[side].set_visible(False)
    ax.set_xticks(np.arange(-0.5, len(reqs)), minor=True)
    ax.set_yticks(np.arange(-0.5, len(rows)), minor=True)
    ax.grid(which="minor", color="#FFFFFF", linewidth=3)
    ax.tick_params(which="minor", length=0)
    return _save(fig, path)


def failover_timeline_chart(
    timeline: pd.DataFrame, outages: Sequence[tuple[float, float]], path: Path
) -> Path | None:
    """One row per tier; a mark for every frame that tier served. Shaded spans are the
    injected outage windows; the bottom band is the primary's circuit state."""
    if timeline.empty:
        return None
    tiers = list(dict.fromkeys(timeline["tier_role"]))
    order = [t for t in ("primary", "fallback", "raw") if t in tiers]
    fig, (ax, band) = plt.subplots(
        2, 1, figsize=(10, 3.8), sharex=True, gridspec_kw={"height_ratios": [4, 1]}
    )
    for y, role in enumerate(order[::-1]):
        sub = timeline[timeline["tier_role"] == role]
        ax.scatter(sub["t_s"], [y] * len(sub), marker="|", s=160, color=TIER_COLORS[role])
    names = {r: str(timeline[timeline["tier_role"] == r]["tier"].iloc[0]) for r in order}
    ax.set_yticks(range(len(order)))
    ax.set_yticklabels([names[r] for r in order[::-1]])
    ax.set_ylim(-0.6, len(order) - 0.4)
    ax.grid(axis="y", visible=False)
    for a in (ax, band):
        for s, e in outages:
            a.axvspan(s, e, color="#FEE4E2", zorder=0)
    states = {"closed": 0, "half_open": 1, "open": 2}
    colors = ["#D1FADF", "#FEF0C7", "#FDA29B"]
    vals = timeline["circuit"].map(states).fillna(0).to_numpy()
    t = timeline["t_s"].to_numpy()
    step = float(np.median(np.diff(t))) if len(t) > 1 else 0.2
    for k, c in enumerate(colors):
        mask = vals == k
        band.bar(t[mask], [1] * int(mask.sum()), width=step, color=c, align="edge")
    band.set_yticks([])
    band.set_ylabel("Circuit", rotation=0, ha="right", va="center")
    band.grid(False)
    band.set_xlabel("Call time, seconds")
    band.legend(
        handles=[
            Patch(color=c, label=n)
            for n, c in zip(("closed", "half open", "open"), colors, strict=True)
        ]
        + [Patch(color="#FEE4E2", label="injected outage")],
        frameon=False,
        fontsize=9,
        loc="upper center",
        bbox_to_anchor=(0.5, -1.4),
        ncol=4,
    )
    return _save(fig, path)
