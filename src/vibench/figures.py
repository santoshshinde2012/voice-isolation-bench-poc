"""Matplotlib helpers shared by the benchmark report and the picker.

Leaf module: it imports neither ``vibench.report`` nor ``vibench.picker``, so both
packages can draw figures without a cycle.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.figure import Figure


def save_figure(fig: Figure, path: Path) -> Path:
    """Write ``fig`` to ``path`` at report resolution and close it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


def wrap_label(label: str, width: int = 12) -> str:
    """Break long snake_case labels onto several lines so neighbors do not overlap."""
    if len(label) <= width:
        return label
    return textwrap.fill(label.replace("_", " "), width=width, break_long_words=False)
