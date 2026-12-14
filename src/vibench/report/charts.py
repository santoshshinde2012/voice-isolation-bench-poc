"""Charts: white background, Roboto, no titles."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager
from matplotlib.axes import Axes
from matplotlib.lines import Line2D

from vibench.config import DownloadConfig
from vibench.download import download_file
from vibench.figures import save_figure as _save
from vibench.figures import wrap_label as wrap_label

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


def _unavailable_panel(ax: Axes, metric: str) -> None:
    """Keep missing measurements visually distinct from measured zeroes."""
    ax.set_axis_off()
    ax.text(
        0.5,
        0.5,
        f"{metric}\nNo eligible measurements",
        transform=ax.transAxes,
        ha="center",
        va="center",
        color="#475467",
        linespacing=1.6,
    )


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
    if df[value_col].dropna().empty:
        _unavailable_panel(ax, ylabel)
        return _save(fig, path)
    for i, s in enumerate(series):
        sub = df[df[series_col] == s].set_index(group_col)
        vals = [float(sub[value_col].get(g, float("nan"))) for g in groups]
        xs = [j + (i - (len(series) - 1) / 2) * width for j in range(len(groups))]
        ax.bar(xs, vals, width=width * 0.95, color=PALETTE[s], label=LABELS.get(s, s))
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([wrap_label((group_labels or {}).get(g, g)) for g in groups])
    ax.set_ylabel(ylabel)
    # Legend under the axes so it never covers a tall bar.
    ax.legend(
        frameon=False,
        fontsize=9,
        loc="upper center",
        bbox_to_anchor=(0.5, -0.18),
        ncol=len(series) if len(series) <= 5 else (len(series) + 1) // 2,
    )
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


PLACEMENT_MARKERS = {"none": "s", "isolate_then_vad": "o", "vad_then_isolate": "^", "split": "*"}
PLACEMENT_NAMES = {
    "none": "no isolation",
    "isolate_then_vad": "isolate, then VAD",
    "vad_then_isolate": "VAD, then isolate",
    "split": "split path",
}


def placement_tradeoff(
    panels: Sequence[tuple[str, pd.DataFrame]], x_col: str, y_col: str, path: Path
) -> Path:
    """One point per enhancer and placement: false barge-ins (x) against WER (y).
    Color = enhancer, marker = placement; lower left is better."""
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 * len(panels), 4.6), squeeze=False)
    for ax, (title, df) in zip(axes[0], panels, strict=True):
        ax.set_title(title, fontsize=11, color="#475467")
        if df.dropna(subset=[x_col, y_col]).empty:
            _unavailable_panel(ax, "False barge-ins and word error rate")
            continue
        for _, row in df.iterrows():
            enh, order = str(row["enhancer"]), str(row["order"])
            ax.scatter(
                row[x_col],
                row[y_col],
                s=150 if order == "split" else 70,
                marker=PLACEMENT_MARKERS.get(order, "o"),
                color=PALETTE.get(enh, "#333333"),
                edgecolors="#222222" if order == "split" else "none",
                linewidths=0.6,
                zorder=3,
            )
        ax.set_xlabel("False barge-ins per minute")
        ax.set_ylabel("WER (%)")
    enh_handles = [
        Line2D([], [], marker="o", ls="", color=PALETTE[e], label=LABELS.get(e, e))
        for e in PALETTE
        if any(e in set(df["enhancer"]) for _, df in panels)
    ]
    place_handles = [
        Line2D([], [], marker=m, ls="", color="#667085", label=PLACEMENT_NAMES[p])
        for p, m in PLACEMENT_MARKERS.items()
    ]
    fig.legend(
        handles=enh_handles + place_handles,
        loc="lower center",
        ncol=min(5, len(enh_handles) + len(place_handles)),
        frameon=False,
        fontsize=9,
    )
    fig.tight_layout(rect=(0, 0.14, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path


MODE_COLORS = {
    "whole_file": "#475467",
    "chunked": "#F04438",
    "chunked_context": "#12B76A",
    "native_stream": "#D81B60",
}
MODE_NAMES = {
    "whole_file": "whole file (offline)",
    "chunked": "200 ms chunks, state restarts",
    "chunked_context": "200 ms chunks + 1 s context",
    "native_stream": "native stream (30 ms frames)",
}


def mode_bars(
    df: pd.DataFrame,
    panels: Sequence[tuple[str, str]],
    path: Path,
    mode_names: dict[str, str],
    colors: dict[str, str] | None = None,
) -> Path:
    """Grouped bars per enhancer (x) and processing mode (bars), one panel per metric."""
    palette = colors or MODE_COLORS
    enhancers = [e for e in PALETTE if e in set(df["enhancer"])]
    modes = [m for m in palette if m in set(df["mode"])]
    width = 0.8 / max(1, len(modes))
    fig, axes = plt.subplots(1, len(panels), figsize=(6.2 * len(panels), 4.6), squeeze=False)
    for ax, (col, ylabel) in zip(axes[0], panels, strict=True):
        if df[col].dropna().empty:
            _unavailable_panel(ax, ylabel)
            continue
        for i, m in enumerate(modes):
            sub = df[df["mode"] == m].set_index("enhancer")
            vals = [float(sub[col].get(e, float("nan"))) for e in enhancers]
            xs = [j + (i - (len(modes) - 1) / 2) * width for j in range(len(enhancers))]
            ax.bar(xs, vals, width=width * 0.95, color=palette[m], label=mode_names[m])
        ax.set_xticks(range(len(enhancers)))
        ax.set_xticklabels([wrap_label(LABELS.get(e, e), 14) for e in enhancers], fontsize=9)
        ax.set_ylabel(ylabel)
    for ax in axes[0]:
        handles, labels = ax.get_legend_handles_labels()
        if handles:
            fig.legend(
                handles,
                labels,
                loc="lower center",
                ncol=min(len(modes), 3),
                frameon=False,
                fontsize=9,
            )
            break
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=180)
    plt.close(fig)
    return path
