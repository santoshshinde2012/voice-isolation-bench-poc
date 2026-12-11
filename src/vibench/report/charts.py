"""Charts: white background, Roboto, no titles."""

from __future__ import annotations

import logging
import textwrap
from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager
from matplotlib.figure import Figure

from vibench.config import DownloadConfig
from vibench.download import download_file

log = logging.getLogger(__name__)

ROBOTO_URL = "https://github.com/googlefonts/roboto-2/raw/main/src/hinted/Roboto-Regular.ttf"
PALETTE = {
    "raw": "#9E9E9E",
    "rnnoise": "#1E88E5",
    "deepfilternet": "#43A047",
    "noisereduce": "#FB8C00",
    "krisp_reference": "#8E24AA",
    "krisp_api": "#D81B60",
}
LABELS = {
    "raw": "Raw",
    "rnnoise": "RNNoise",
    "deepfilternet": "DeepFilterNet3",
    "noisereduce": "noisereduce",
    "krisp_reference": "Krisp VI 2.5 (published output)",
    "krisp_api": "Krisp API VIVA-tel (live)",
}


def setup_style(font_dir: Path, dl: DownloadConfig) -> None:
    """Use Roboto. Downloads the Apache-2.0 font into the cache if it is not installed."""
    if not any("Roboto" in f.name for f in font_manager.fontManager.ttflist):
        try:
            path = download_file(ROBOTO_URL, font_dir / "Roboto-Regular.ttf", dl)
            font_manager.fontManager.addfont(str(path))
        except Exception:
            log.warning("Roboto unavailable; falling back to the default font")
    plt.rcParams.update(
        {
            "font.family": "Roboto",
            "figure.facecolor": "#FFFFFF",
            "axes.facecolor": "#FFFFFF",
            "savefig.facecolor": "#FFFFFF",
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": True,
            "grid.color": "#EEEEEE",
            "font.size": 11,
        }
    )


def _save(fig: Figure, path: Path) -> Path:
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


def grouped_bars(
    df: pd.DataFrame,
    group_col: str,
    series_col: str,
    value_col: str,
    ylabel: str,
    path: Path,
    group_labels: dict[str, str] | None = None,
) -> Path:
    groups = list(dict.fromkeys(df[group_col]))
    series = [s for s in PALETTE if s in set(df[series_col])]
    width = 0.8 / max(1, len(series))
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for i, s in enumerate(series):
        sub = df[df[series_col] == s].set_index(group_col)
        vals = [float(sub[value_col].get(g, float("nan"))) for g in groups]
        xs = [j + (i - (len(series) - 1) / 2) * width for j in range(len(groups))]
        ax.bar(xs, vals, width=width * 0.95, color=PALETTE[s], label=LABELS.get(s, s))
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([wrap_label((group_labels or {}).get(g, g)) for g in groups])
    ax.set_ylabel(ylabel)
    ax.legend(frameon=False, fontsize=9)
    return _save(fig, path)


def lines_by_condition(
    df: pd.DataFrame,
    conditions: Sequence[str],
    value_col: str,
    ylabel: str,
    path: Path,
    xlabels: Sequence[str],
) -> Path:
    fig, ax = plt.subplots(figsize=(9, 4.8))
    for s in [s for s in PALETTE if s in set(df["enhancer"])]:
        sub = df[df["enhancer"] == s].set_index("condition")
        vals = [float(sub[value_col].get(c, float("nan"))) for c in conditions]
        ax.plot(range(len(conditions)), vals, marker="o", color=PALETTE[s], label=LABELS.get(s, s))
    ax.set_xticks(range(len(conditions)))
    ax.set_xticklabels(list(xlabels))
    ax.set_ylabel(ylabel)
    ax.legend(frameon=False, fontsize=9)
    return _save(fig, path)


def speed_quality_scatter(
    df: pd.DataFrame, x_col: str, y_col: str, xlabel: str, ylabel: str, path: Path
) -> Path:
    fig, ax = plt.subplots(figsize=(7, 4.8))
    for _, row in df.iterrows():
        name = str(row["enhancer"])
        ax.scatter(
            row[x_col],
            row[y_col],
            s=90,
            color=PALETTE.get(name, "#333333"),
            label=LABELS.get(name, name),
        )
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    ax.legend(frameon=False, fontsize=9)
    return _save(fig, path)
