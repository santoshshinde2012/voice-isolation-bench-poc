"""Trade-off chart for a pick: WER versus latency, and bystander words versus barge-ins."""

from __future__ import annotations

import math
from collections.abc import Sequence
from pathlib import Path

from vibench.picker.models import NO_ISOLATION, RankedConfig

SHORT_PLACEMENT = {
    NO_ISOLATION: "",
    "isolate_then_vad": "iso>VAD",
    "vad_then_isolate": "VAD>iso",
    "split": "split",
}


def point_label(r: RankedConfig) -> str:
    s = r.summary
    name = s.label.split(" (")[0]
    tag = SHORT_PLACEMENT.get(s.placement, s.placement)
    return f"{name} {tag}".strip()


def _finite(*values: float) -> bool:
    return all(math.isfinite(v) for v in values)


def tradeoff_chart(
    ranked: Sequence[RankedConfig], budget_ms: float | None, path: Path, title: str = ""
) -> Path | None:
    """Write a two-panel PNG. Returns None when no configuration has the needed numbers."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    left = [r for r in ranked if _finite(r.summary.latency_ms, r.summary.wer_pct)]
    right = [
        r for r in ranked if _finite(r.summary.false_barge_ins_per_min, r.summary.bystander_per_min)
    ]
    if not left and not right:
        return None
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=110)
    panels = (
        (axes[0], left, "latency_ms", "wer_pct", "Estimated added latency (ms)", "WER %"),
        (
            axes[1],
            right,
            "false_barge_ins_per_min",
            "bystander_per_min",
            "False barge-ins per minute",
            "Bystander words per minute",
        ),
    )
    for ax, rows, xf, yf, xl, yl in panels:
        for r in rows:
            x, y = getattr(r.summary, xf), getattr(r.summary, yf)
            if r.excluded_reason:
                ax.scatter(x, y, marker="x", color="#98a2b3", s=40, zorder=2)
            elif r.rank == 1:
                ax.scatter(x, y, marker="*", color="#f79009", s=260, zorder=4, edgecolor="#93370d")
            elif r.summary.option == "raw":
                ax.scatter(x, y, marker="s", color="#344054", s=60, zorder=3)
            else:
                ax.scatter(x, y, marker="o", color="#2e90fa", s=55, zorder=3)
            ax.annotate(
                point_label(r),
                (x, y),
                textcoords="offset points",
                xytext=(6, 4),
                fontsize=7.5,
                color="#475467" if r.excluded_reason else "#101828",
            )
        ax.set_xlabel(xl)
        ax.set_ylabel(yl)
        ax.grid(alpha=0.3)
        ax.set_axisbelow(True)
    axes[0].set_xscale("symlog", linthresh=10)
    if budget_ms is not None and left:
        axes[0].axvline(budget_ms, color="#d92d20", linestyle="--", linewidth=1)
        axes[0].annotate(
            f"budget {budget_ms:.0f} ms",
            (budget_ms, axes[0].get_ylim()[1]),
            fontsize=7.5,
            color="#d92d20",
            xytext=(4, -12),
            textcoords="offset points",
        )
    axes[0].set_title("Lower left is better", fontsize=9, color="#475467")
    axes[1].set_title("Lower left is better", fontsize=9, color="#475467")
    if title:
        fig.suptitle(title, fontsize=10)
    fig.text(
        0.01,
        0.01,
        "star = recommended, square = raw, x = not ranked (over budget or missing files)",
        fontsize=7,
        color="#667085",
    )
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)
    return path
