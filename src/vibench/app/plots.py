"""Interactive Plotly figures for the picker app, built from a :class:`SavedRun`.

Pure functions: they return a ``plotly.graph_objects.Figure`` (or None when the run has no
data), so the views stay testable without a browser. Point names live in hover tooltips and a
legend; only two callouts are drawn on the canvas, placed in empty space with arrows.
"""

from __future__ import annotations

import math
from typing import Any

from vibench.picker.service import SavedRun

NAVY = "#0F3F7D"
TEAL = "#0D9488"
AMBER = "#F59E0B"
GOLD = "#FBBF24"
CRIMSON = "#DC2626"
SLATE = "#334155"
MUTED = "#94A3B8"
GRID = "#EEF2F6"
FONT = "Inter, ui-sans-serif, system-ui, -apple-system, sans-serif"
LOG_FLOOR_MS = 1.0  # raw audio adds 0 ms; drawn at 1 ms on the log axis, labelled "0"

PLACEMENT_SHORT = {
    "isolate_then_vad": "Isolate → VAD",
    "vad_then_isolate": "VAD → Isolate",
    "split": "Split path",
    "none": "No isolation",
}


def _num(value: Any) -> float | None:
    try:
        f = float(value)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def point_group(row: dict[str, Any]) -> str:
    """Legend group of a summary row."""
    if row.get("excluded_reason") or not str(row.get("rank", "")).strip():
        return "Not ranked (over budget)"
    if str(row.get("rank")) == "1":
        return "Recommended"
    if row.get("option") == "raw":
        return "Raw (no isolation)"
    if "api" in str(row.get("label", "")).lower():
        return "Cloud API"
    return "Local filter"


GROUP_STYLE: dict[str, dict[str, Any]] = {
    "Recommended": {
        "symbol": "star",
        "size": 22,
        "color": GOLD,
        "line": {"color": NAVY, "width": 1.6},
    },
    "Cloud API": {
        "symbol": "circle",
        "size": 11,
        "color": NAVY,
        "line": {"color": "#FFFFFF", "width": 1.2},
    },
    "Local filter": {
        "symbol": "circle",
        "size": 11,
        "color": TEAL,
        "line": {"color": "#FFFFFF", "width": 1.2},
    },
    "Raw (no isolation)": {
        "symbol": "square",
        "size": 11,
        "color": SLATE,
        "line": {"color": "#FFFFFF", "width": 1.2},
    },
    "Not ranked (over budget)": {
        "symbol": "x-thin",
        "size": 11,
        "color": MUTED,
        "line": {"color": MUTED, "width": 2},
    },
}


def _base_layout(height: int) -> dict[str, Any]:
    return {
        "height": height,
        "paper_bgcolor": "#FFFFFF",
        "plot_bgcolor": "#FFFFFF",
        "font": {"family": FONT, "size": 12, "color": SLATE},
        "hoverlabel": {
            "bgcolor": "#FFFFFF",
            "bordercolor": "#E2E8F0",
            "font": {"family": FONT, "size": 12, "color": "#0F172A"},
        },
    }


def _axis(title: str, **extra: Any) -> dict[str, Any]:
    return {
        "title": {"text": title, "font": {"size": 12, "color": "#475569"}},
        "gridcolor": GRID,
        "zeroline": False,
        "linecolor": "#E2E8F0",
        "showline": True,
        "ticks": "outside",
        "tickcolor": "#E2E8F0",
        "tickfont": {"size": 11, "color": "#64748B"},
        **extra,
    }


def _hover(row: dict[str, Any]) -> str:
    rank = str(row.get("rank") or "").strip()
    placement = str(row.get("placement", ""))
    head = f"<b>{row.get('label', '')}</b><br>{PLACEMENT_SHORT.get(placement, placement)}"
    lines = [
        head,
        f"Rank: {rank}" if rank else f"Not ranked: {row.get('excluded_reason', '')}",
        f"Score: {row.get('score') or 'n/a'}",
        f"WER: {row.get('wer_pct', 'n/a')}%",
        f"Added latency: {row.get('latency_ms', 'n/a')} ms",
        f"False barge-ins/min: {row.get('false_barge_ins_per_min', 'n/a')}",
        f"Bystander words/min: {row.get('bystander_per_min', 'n/a')}",
    ]
    return "<br>".join(lines)


def tradeoff_figure(run: SavedRun) -> Any | None:
    """Side by side: WER vs added latency (log), and bystander words vs false barge-ins."""
    rows = [r for r in run.summary if _num(r.get("wer_pct")) is not None]
    if not rows:
        return None
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.1)
    budget = _num(run.meta.get("budget_ms"))
    lat = [max(_num(r.get("latency_ms")) or 0.0, LOG_FLOOR_MS) for r in rows]
    x_max = max([*lat, budget or 0.0]) * 2.2
    if budget:
        fig.add_shape(
            type="rect",
            xref="x",
            yref="paper",
            x0=LOG_FLOOR_MS / 1.6,
            x1=budget,
            y0=0,
            y1=1,
            fillcolor="#F0FDF4",
            line={"width": 0},
            layer="below",
        )
        fig.add_shape(
            type="line",
            xref="x",
            yref="paper",
            x0=budget,
            x1=budget,
            y0=0,
            y1=1,
            line={"color": CRIMSON, "width": 1.5, "dash": "dash"},
        )
        fig.add_annotation(
            x=math.log10(budget),
            y=1.0,
            xref="x",
            yref="paper",
            text=f"{budget:.0f} ms budget",
            showarrow=False,
            xanchor="left",
            yanchor="top",
            xshift=6,
            yshift=-4,
            font={"size": 11, "color": CRIMSON},
        )
    order = [
        "Cloud API",
        "Local filter",
        "Raw (no isolation)",
        "Not ranked (over budget)",
        "Recommended",  # drawn last so the star sits on top; legendrank keeps it first
    ]
    for group in order:
        members = [(r, x) for r, x in zip(rows, lat, strict=True) if point_group(r) == group]
        if not members:
            continue
        style = GROUP_STYLE[group]
        marker = {k: style[k] for k in ("symbol", "size", "color", "line")}
        texts = [_hover(r) for r, _ in members]
        common = {
            "mode": "markers",
            "marker": marker,
            "name": group,
            "legendgroup": group,
            "legendrank": 1 if group == "Recommended" else 10 + order.index(group),
            "hovertext": texts,
            "hovertemplate": "%{hovertext}<extra></extra>",
        }
        fig.add_trace(
            go.Scatter(
                x=[x for _, x in members], y=[_num(r["wer_pct"]) for r, _ in members], **common
            ),
            row=1,
            col=1,
        )
        right = [r for r, _ in members if _num(r.get("false_barge_ins_per_min")) is not None]
        fig.add_trace(
            go.Scatter(
                x=[_num(r["false_barge_ins_per_min"]) for r in right],
                y=[_num(r.get("bystander_per_min")) for r in right],
                showlegend=False,
                **{**common, "hovertext": [_hover(r) for r in right]},
            ),
            row=1,
            col=2,
        )
    best = next((r for r in rows if point_group(r) == "Recommended"), None)
    raw = next((r for r in rows if r.get("option") == "raw"), None)
    callout = {
        "showarrow": True,
        "arrowhead": 0,
        "arrowwidth": 1,
        "arrowcolor": "#94A3B8",
        "bgcolor": "#FFFFFF",
        "bordercolor": "#E2E8F0",
        "borderpad": 4,
        "font": {"size": 11, "color": "#0F172A"},
        "xref": "x",
        "yref": "y",
    }
    if raw is not None:
        fig.add_annotation(
            x=math.log10(LOG_FLOOR_MS), y=_num(raw["wer_pct"]), text="Raw", ax=34, ay=46, **callout
        )
    if best is not None:
        name = str(best.get("label", "")).split(" (")[0]
        bx = max(_num(best.get("latency_ms")) or 0.0, LOG_FLOOR_MS)
        fig.add_annotation(
            x=math.log10(bx),
            y=_num(best["wer_pct"]),
            text=f"<b>Recommended: {name}</b>",
            ax=-70,
            ay=34,
            **{**callout, "font": {"size": 11, "color": NAVY}, "bordercolor": "#BFDBFE"},
        )
    wers = [_num(r["wer_pct"]) or 0.0 for r in rows]
    span = max(wers) - min(wers) or 1.0
    ticks = [t for t in (1, 10, 30, 100, 300, 1000, 3000, 10000) if t <= x_max]
    fig.update_xaxes(
        **_axis(
            "Added latency (ms, log scale)",
            type="log",
            range=[math.log10(LOG_FLOOR_MS / 1.6), math.log10(x_max)],
            tickvals=ticks,
            ticktext=["0" if t == 1 else (f"{t // 1000}k" if t >= 1000 else str(t)) for t in ticks],
        ),
        row=1,
        col=1,
    )
    fig.update_yaxes(
        **_axis("WER %", range=[min(wers) - 0.45 * span, max(wers) + 0.15 * span]), row=1, col=1
    )
    fbi = [_num(r.get("false_barge_ins_per_min")) or 0.0 for r in rows]
    bys = [_num(r.get("bystander_per_min")) or 0.0 for r in rows]
    fig.update_xaxes(
        **_axis(
            "False barge-ins per minute", range=[-0.12 * (max(fbi) or 1), max(fbi) * 1.12 or 1]
        ),
        row=1,
        col=2,
    )
    fig.update_yaxes(
        **_axis("Bystander words per minute", range=[-0.08 * (max(bys) or 1), max(bys) * 1.1 or 1]),
        row=1,
        col=2,
    )
    fig.update_layout(
        **_base_layout(400),
        margin={"l": 56, "r": 18, "t": 44, "b": 52},
        legend={
            "orientation": "h",
            "x": 0,
            "y": 1.13,
            "xanchor": "left",
            "font": {"size": 12},
            "itemclick": "toggle",
            "bgcolor": "rgba(0,0,0,0)",
        },
        hovermode="closest",
    )
    return fig


LATENCY_SEGMENTS = (
    ("algorithmic_ms", "Frame + model look-ahead", NAVY),
    ("compute_p95_ms", "Compute (p95)", TEAL),
    ("network_p95_ms", "Network round trip (p95)", AMBER),
)


def latency_figure(run: SavedRun) -> Any | None:
    """Stacked horizontal bars: added latency of the isolation stage per deployment (p95)."""
    rows = (run.meta.get("enterprise") or {}).get("latency", [])
    if not rows:
        return None
    import plotly.graph_objects as go

    labels = [str(r.get("chart_label") or r["label"]) for r in rows][::-1]
    data = rows[::-1]
    fig = go.Figure()
    for key, name, color in LATENCY_SEGMENTS:
        vals = [_num(r.get(key)) or 0.0 for r in data]
        fig.add_trace(
            go.Bar(
                y=labels,
                x=vals,
                name=name,
                orientation="h",
                marker={"color": color, "line": {"width": 0}},
                hovertemplate="<b>%{y}</b><br>" + name + ": %{x:.0f} ms<extra></extra>",
            )
        )
    totals = [_num(r.get("total_p95_ms")) or 0.0 for r in data]
    budgets = sorted(float(k) for k in (rows[0].get("budget_share_pct") or {}))
    top = max([*totals, *budgets, 1.0]) * 1.16
    for y, total in zip(labels, totals, strict=True):
        fig.add_annotation(
            x=total,
            y=y,
            text=f"<b>{total:.0f} ms</b>",
            showarrow=False,
            xanchor="left",
            xshift=8,
            font={"size": 12, "color": "#0F172A"},
        )
    for i, b in enumerate(budgets):
        color = CRIMSON if i == 0 else MUTED
        fig.add_shape(
            type="line",
            xref="x",
            yref="paper",
            x0=b,
            x1=b,
            y0=0,
            y1=1,
            line={"color": color, "width": 1.5, "dash": "dash"},
        )
        fig.add_annotation(
            x=b,
            y=1.0,
            xref="x",
            yref="paper",
            text=f"{b:g} ms budget",
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            xshift=4,
            font={"size": 11, "color": color},
        )
    fig.update_layout(
        **_base_layout(110 + 62 * len(rows)),
        barmode="stack",
        bargap=0.42,
        margin={"l": 12, "r": 18, "t": 34, "b": 70},
        legend={
            "orientation": "h",
            "traceorder": "normal",
            "x": 0,
            "y": -0.22,
            "xanchor": "left",
            "yanchor": "top",
            "font": {"size": 12},
        },
        xaxis=_axis("Added latency of the isolation stage, ms (p95)", range=[0, top]),
        yaxis={
            "automargin": True,
            "tickfont": {"size": 12, "color": "#0F172A"},
            "ticksuffix": "  ",
        },
    )
    return fig
