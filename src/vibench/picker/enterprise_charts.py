"""Latency budget chart for a saved pick.

The picker report draws this figure. The benchmark report re-exports it so both
documents share one implementation, and the picker does not import ``vibench.report``.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.patches import Patch

from vibench.figures import save_figure, wrap_label

SEGMENTS = (
    ("algorithmic_ms", "Frame + model look-ahead", "#3538CD"),
    ("compute_p95_ms", "Compute (p95)", "#12B76A"),
    ("network_p95_ms", "Network round trip (p95)", "#F79009"),
)


def latency_budget_chart(d: dict[str, Any], path: Path) -> Path | None:
    """Stacked p95 latency of each deployment against the configured budgets."""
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
    return save_figure(fig, path)
