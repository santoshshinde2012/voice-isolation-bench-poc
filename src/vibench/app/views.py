"""Pure rendering helpers for the picker app: HTML, tables and form values built from a
:class:`SavedRun`. No Gradio import here, so every view is unit tested without a browser."""

from __future__ import annotations

import html
import math
from typing import Any

from vibench.app.plots import PLACEMENT_SHORT
from vibench.picker import architecture as arch
from vibench.picker import enterprise_report as er
from vibench.picker.diff import Token, legend_html, to_html
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker.service import SavedRun

MAX_PLAYERS = 6
TOP_COLUMNS = [
    ("rank", "#"),
    ("label", "Option"),
    ("placement", "Placement"),
    ("score", "Score"),
    ("wer_pct", "WER %"),
    ("false_barge_ins_per_min", "False barge-ins/min"),
    ("bystander_per_min", "Bystander words/min"),
    ("latency_ms", "Est. ms"),
]
TABLE_COLUMNS = [
    ("rank", "Rank"),
    ("label", "Option"),
    ("placement", "Placement"),
    ("score", "Score"),
    ("wer_pct", "WER %"),
    ("bystander_per_min", "Bystander words/min"),
    ("false_barge_ins_per_min", "False barge-ins/min"),
    ("false_triggers_per_min", "False triggers/min"),
    ("miss_pct", "Missed %"),
    ("turn_delay_ms", "Delay ms"),
    ("short_turn_drop_pct", "Short turns dropped %"),
    ("onset_loss_db", "Onset loss dB"),
    ("halluc_per_min", "Silence words/min"),
    ("digital_silence_pct", "Digital silence %"),
    ("rtf", "RTF"),
    ("latency_ms", "Est. ms"),
    ("excluded_reason", "Not ranked because"),
]
SWEEP_COLUMNS = [
    ("label", "Stream"),
    ("threshold", "Threshold"),
    ("miss_pct", "Missed %"),
    ("false_barge_ins_per_min", "False barge-ins/min"),
    ("cost", "Cost"),
    ("configured", "Configured"),
    ("best", "Best"),
]
COST_COLUMNS = [
    ("name", "Option"),
    ("kind", "Kind"),
    ("rtf", "RTF"),
    ("cores", "CPU cores at peak (est.)"),
    ("usd_per_month", "USD/month (est.)"),
    ("note", "Basis"),
]

CSS = """
/* Crisp light executive design system: white canvas, navy #0F3F7D accent, slate surfaces. */
.gradio-container {background: #FFFFFF !important; color: #0F172A;
  max-width: 1280px !important; padding-top: 0 !important;}
footer {display: none !important;}
.html-container {padding: 0 !important;}
.vip-rail input[role="listbox"], .vip-rail .wrap-inner input {text-overflow: ellipsis;}
.vip-topbar {display: flex; align-items: center; justify-content: space-between; gap: 16px;
  border-top: 3px solid #0F3F7D; border-bottom: 1px solid #E2E8F0; background: #FFFFFF;
  padding: 14px 4px 14px 4px; margin: 0 0 6px 0;}
.vip-brand {display: flex; align-items: center; gap: 12px; min-width: 0;}
.vip-brand svg {flex: 0 0 auto;}
.vip-brand-row {display: flex; align-items: center; gap: 10px;}
.vip-brand-title {font-size: 1.25rem; font-weight: 700; color: #0F172A; letter-spacing: -0.01em;}
.vip-pill-ent {font-size: 11px; font-weight: 600; color: #0F3F7D; background: #EFF6FF;
  border: 1px solid #BFDBFE; border-radius: 999px; padding: 2px 9px; white-space: nowrap;}
.vip-brand-sub {font-size: 13px; color: #475569; margin-top: 2px;}
.vip-runchip {display: inline-flex; align-items: center; gap: 8px; font-size: 12px; color: #334155;
  background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 999px; padding: 6px 12px;
  white-space: nowrap;}
.vip-runchip i {width: 8px; height: 8px; border-radius: 50%; background: #16A34A;
  box-shadow: 0 0 0 3px #DCFCE7; display: inline-block;}
/* left control rail */
.vip-rail {background: #F8FAFC !important; border: 1px solid #E2E8F0 !important;
  border-radius: 14px !important; padding: 14px !important; gap: 10px !important;}
.vip-rail-eyebrow {font-size: 11px; font-weight: 700; letter-spacing: .1em; color: #64748B;
  text-transform: uppercase; margin: 4px 0 -2px 2px;}
.vip-rail-eyebrow b {color: #0F3F7D;}
.vip-rail .block, .vip-rail .form {box-shadow: none !important;}
.vip-rail button.primary {box-shadow: 0 1px 2px rgba(15, 63, 125, .25),
  0 4px 12px rgba(15, 63, 125, .18) !important; transition: all .15s ease; font-weight: 600;}
.vip-rail button.primary:hover {transform: translateY(-1px);}
.vip-rail button.secondary {justify-content: flex-start; font-weight: 500; font-size: 13px;
  min-height: 34px; padding: 0 12px; transition: all .15s ease;}
/* labels: plain slate text, one line, never a tinted box */
.block label, span[data-testid="block-info"], .block-title, .block-label,
label.container > span, .label-wrap span {
  background: transparent !important; color: #334155 !important; font-size: 13px !important;
  font-weight: 500 !important; box-shadow: none !important; border: none !important;
  padding-left: 0 !important; white-space: nowrap;}
.block span[data-testid="block-info"] {padding: 0 !important;}
.vip-upload {padding-top: 40px !important;}
.vip-upload label[data-testid="block-label"] {top: 10px !important; left: 12px !important;}
input:not([type="checkbox"]):not([type="radio"]), textarea, select {
  background-color: #FFFFFF !important;}
input:not([type="checkbox"]):focus, textarea:focus {border-color: #0F3F7D !important;
  box-shadow: 0 0 0 3px rgba(15, 63, 125, .14) !important;}
/* single-row pill tab strip */
.tab-wrapper {border: 1px solid #E2E8F0 !important; background: #F8FAFC !important;
  border-radius: 12px !important; padding: 4px !important; margin-bottom: 10px !important;}
.tab-container {gap: 6px !important; height: auto !important; border: none !important;}
.tab-container::after, .tab-wrapper::after {display: none !important;}
button[role="tab"] {padding: 8px 14px !important; font-size: 13px !important;
  font-weight: 500 !important;
  color: #475569 !important; border-radius: 8px !important; border: none !important;
  background: transparent !important; height: auto !important; line-height: 1.2 !important;
  margin: 0 !important; transition: background .15s ease, color .15s ease;}
button[role="tab"]:hover {background: #EEF2F6 !important; color: #0F172A !important;}
button[role="tab"][aria-selected="true"], button[role="tab"].selected {
  background: #0F3F7D !important; color: #FFFFFF !important; font-weight: 600 !important;
  box-shadow: 0 1px 2px rgba(15, 63, 125, .25);}
button[role="tab"]::after {display: none !important;}
/* cards and sections */
.vip-card, .vip-hero {border: 1px solid #E2E8F0; border-radius: 14px; padding: 18px 20px;
  background: #FFFFFF; box-shadow: 0 1px 3px rgba(15, 23, 42, .04); overflow-x: auto;}
.vip-panel {border: 1px solid #E2E8F0 !important; border-radius: 14px !important;
  background: #FFFFFF !important; box-shadow: 0 1px 3px rgba(15, 23, 42, .04) !important;
  padding: 14px 16px 6px 16px !important; gap: 4px !important;}
.vip-panel .block {border: none !important; box-shadow: none !important; padding: 0 !important;}
.vip-head {display: flex; align-items: baseline; justify-content: space-between; gap: 12px;
  margin-bottom: 8px;}
.vip-head-title {font-size: 15px; font-weight: 700; color: #0F172A;}
.vip-head-sub {font-size: 12px; color: #64748B;}
.vip-eyebrow {text-transform: uppercase; letter-spacing: .1em; font-size: 11px;
  color: #0F3F7D; font-weight: 700;}
.vip-title {font-size: 1.2rem; font-weight: 700; color: #0F172A; margin: 4px 0 2px 0;}
.vip-sub {color: #475569; margin-bottom: 12px; font-size: 13px;}
/* bento hero */
.vip-hero-top {display: flex; justify-content: space-between; align-items: center; gap: 18px;}
.vip-hero-title {display: flex; flex-wrap: wrap; align-items: center; gap: 10px;
  font-size: 1.55rem; font-weight: 700; color: #0F172A; letter-spacing: -0.015em;
  margin: 6px 0 4px 0;}
.vip-place {font-size: 12px; font-weight: 600; color: #0F3F7D; background: #EFF6FF;
  border: 1px solid #BFDBFE; border-radius: 999px; padding: 3px 10px; letter-spacing: 0;}
.vip-hero-sub {color: #475569; font-size: 14px;}
.vip-gauge {display: flex; flex-direction: column; align-items: center; gap: 2px; flex: 0 0 auto;}
.vip-gauge span {font-size: 11px; color: #64748B; font-weight: 500;}
.vip-kpis {display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 10px;
  margin: 16px 0 14px 0;}
.vip-kpi {background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 12px; padding: 12px 14px;}
.vip-kpi-label {font-size: 12px; color: #475569; font-weight: 500;}
.vip-kpi-value {font-size: 1.45rem; font-weight: 700; color: #0F172A; margin: 4px 0 8px 0;
  font-variant-numeric: tabular-nums; letter-spacing: -0.01em;}
.vip-kpi-value small {font-size: 12px; color: #64748B; font-weight: 500; margin-left: 3px;}
.vip-delta {display: inline-block; font-size: 11.5px; font-weight: 600; border-radius: 999px;
  padding: 2px 9px; white-space: nowrap;}
.vip-delta-good {background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;}
.vip-delta-bad {background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA;}
.vip-delta-flat {background: #F1F5F9; color: #475569; border: 1px solid #E2E8F0;}
.vip-meta {color: #64748B; font-size: 12px; margin-top: 12px; padding-top: 10px;
  border-top: 1px solid #F1F5F9;}
/* pills and tags */
.vip-badges {display: flex; flex-wrap: wrap; gap: 6px;}
.vip-badge {display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: 12px;
  font-weight: 600; line-height: 1.5; white-space: nowrap;}
.vip-warn {background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;}
.vip-info {background: #EFF6FF; color: #0F3F7D; border: 1px solid #BFDBFE;}
.vip-ok {background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;}
.vip-bad {background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA;}
.vip-finding {display: flex; gap: 10px; align-items: flex-start; border: 1px solid #E2E8F0;
  border-left: 3px solid #CBD5E1; padding: 10px 12px; margin: 8px 0; background: #FFFFFF;
  border-radius: 10px; color: #334155; font-size: 13px;}
.vip-finding.vip-l-warn {border-left-color: #F59E0B;}
.vip-finding.vip-l-ok {border-left-color: #16A34A;}
.vip-finding.vip-l-info {border-left-color: #0F3F7D;}
.vip-diff {line-height: 1.9; font-size: .92rem;}
/* tables */
.vip-table, .prose .vip-table {border-collapse: separate !important; border-spacing: 0;
  width: 100%; font-size: 13px; margin: 6px 0 4px 0; border: none !important;}
.vip-table th, .prose .vip-table th {text-align: left; color: #334155 !important; font-weight: 600;
  background: #F8FAFC !important; border: none !important;
  border-bottom: 1px solid #E2E8F0 !important; padding: 9px 10px; vertical-align: bottom;}
.vip-top th {white-space: nowrap;}
.vip-table th:first-child {border-top-left-radius: 8px;}
.vip-table th:last-child {border-top-right-radius: 8px;}
.vip-table td, .prose .vip-table td {border: none !important;
  border-bottom: 1px solid #EEF2F6 !important; padding: 9px 10px;
  vertical-align: middle; color: #1E293B;}
.vip-table tr {border: none !important;}
.vip-table tr:last-child td {border-bottom: none !important;}
.vip-num {font-variant-numeric: tabular-nums; text-align: right;}
.vip-table th.vip-num {text-align: right;}
.vip-score th, .vip-score td, .prose .vip-score th, .prose .vip-score td {padding: 9px 6px;
  text-align: center;}
.vip-score td:first-child, .vip-score th:first-child {text-align: left;}
.vip-top tr.vip-first td {background: #F5F9FF;}
.vip-score td:first-child .vip-place {display: table; margin-top: 4px; font-size: 11px;
  padding: 1px 8px;}
.vip-rank {display: inline-flex; align-items: center; justify-content: center; width: 24px;
  height: 24px; border-radius: 7px; background: #F1F5F9; color: #475569; font-size: 12px;
  font-weight: 700;}
.vip-rank-1 {background: #EFF6FF; color: #0F3F7D; border: 1px solid #BFDBFE;}
.vip-kind {font-size: 11.5px; font-weight: 600; border-radius: 6px; padding: 2px 8px;
  background: #F1F5F9; color: #334155; white-space: nowrap;}
.vip-kind-api {background: #EFF6FF; color: #0F3F7D;}
.vip-kind-local {background: #F0FDFA; color: #0F766E;}
.vip-note {font-size: 12px; color: #64748B; margin: 10px 2px 2px 2px;}
.vip-strip {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px;
  margin-bottom: 12px;}
.vip-strip .vip-kpi {background: #FFFFFF; box-shadow: 0 1px 3px rgba(15, 23, 42, .04);}
.vip-sec {margin-bottom: 12px;}
.vip-sec h4, .prose .vip-sec h4 {margin: 0 0 8px 0; font-size: 14px; color: #0F172A;}
.vip-comp-cell {display: flex; flex-direction: column; gap: 4px; align-items: flex-start;}
.vip-comp-cell span.vip-comp-note {font-size: 12px; color: #475569;}
/* architecture */
.vip-flow {display: flex; flex-wrap: wrap; align-items: stretch; gap: 8px; margin: 10px 0 4px 0;}
.vip-stage {border: 1px solid #E2E8F0; background: #F8FAFC; border-radius: 12px;
  padding: 10px 12px; min-width: 120px; flex: 1 1 0;}
.vip-stage em {display: block; font-style: normal; font-size: 10.5px; font-weight: 700;
  color: #64748B; letter-spacing: .08em; text-transform: uppercase; margin-bottom: 2px;}
.vip-stage b {display: block; color: #0F172A; font-size: 13px;}
.vip-stage span {display: block; font-size: 12px; color: #475569; overflow-wrap: anywhere;}
.vip-stage.vip-stage-iso {background: #EFF6FF; border-color: #BFDBFE;}
.vip-stage.vip-stage-iso b {color: #0F3F7D;}
.vip-arrow {align-self: center; color: #94A3B8; font-size: 1.1rem;}
.vip-grid {display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px;}
.vip-set {background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px; padding: 9px 12px;}
.vip-set span {display: block; font-size: 11.5px; color: #64748B;}
.vip-set b {display: block; font-size: 13px; color: #0F172A; margin-top: 2px;}
.vip-empty {color: #64748B; padding: 36px 28px; text-align: center; border: 1px dashed #CBD5E1;
  border-radius: 14px; background: #FFFFFF;}
.vip-empty b {color: #0F172A;}
/* data tables (Dataframe): one sans font, light slate header */
.gradio-container table th, .gradio-container table td, [role="grid"] [role="row"],
[role="grid"] [role="row"] *, [role="gridcell"], [role="gridcell"] *, [role="columnheader"],
[role="columnheader"] * {font-family: var(--font) !important; font-variant-numeric: tabular-nums;}
[role="columnheader"] {background: #F8FAFC !important; color: #334155 !important;}
.prose h4 {color: #0F172A;}
"""

LEVEL_CLASS = {"warn": "vip-warn", "info": "vip-info", "ok": "vip-ok"}
PILL_CLASS = {
    "pass": "vip-ok",
    "conditional": "vip-warn",
    "fail": "vip-bad",
    "not measured": "vip-info",
}


def _e(text: object) -> str:
    return html.escape(str(text))


def _row(run: SavedRun, option: str) -> dict[str, str] | None:
    return next((r for r in run.summary if r.get("option") == option), None)


def _stat(value: str, label: str) -> str:
    return f'<div class="vip-stat"><b>{_e(value)}</b><span>{_e(label)}</span></div>'


def badges_html(advice: list[dict[str, str]], levels: tuple[str, ...] = ("warn", "info")) -> str:
    items = [a for a in advice if a.get("level") in levels]
    items.sort(key=lambda a: levels.index(a["level"]))
    return "".join(
        f'<span class="vip-badge {LEVEL_CLASS[a["level"]]}" title="{_e(a["text"])}">'
        f"{_e(a['title'])}</span>"
        for a in items
    )


LOGO_SVG = (
    '<svg width="38" height="38" viewBox="0 0 38 38" aria-hidden="true">'
    '<rect width="38" height="38" rx="10" fill="#0F3F7D"/>'
    '<g stroke-linecap="round" stroke-width="2.6">'
    '<line x1="9" y1="16" x2="9" y2="22" stroke="#FFFFFF" stroke-opacity=".45"/>'
    '<line x1="14" y1="12" x2="14" y2="26" stroke="#FFFFFF" stroke-opacity=".7"/>'
    '<line x1="19" y1="8" x2="19" y2="30" stroke="#FFFFFF"/>'
    '<line x1="24" y1="12" x2="24" y2="26" stroke="#FFFFFF" stroke-opacity=".7"/>'
    '<line x1="29" y1="16" x2="29" y2="22" stroke="#FFFFFF" stroke-opacity=".45"/>'
    "</g></svg>"
)


def header_html(run: SavedRun | None = None) -> str:
    """Product header; shows a live run chip when a run is loaded."""
    chip = ""
    if run is not None and run.meta.get("run_id"):
        meta = run.meta
        files = len(meta.get("inputs", []))
        chip = (
            f'<div class="vip-runchip"><i></i>Run {_e(meta["run_id"])} &middot; {files} file(s)'
            f" &middot; {_e(meta.get('scenario', 'any'))}</div>"
        )
    return (
        '<div class="vip-topbar"><div class="vip-brand">'
        f"{LOGO_SVG}<div>"
        '<div class="vip-brand-row"><span class="vip-brand-title">Voice Isolation Picker</span>'
        '<span class="vip-pill-ent">Enterprise Benchmark</span></div>'
        '<div class="vip-brand-sub">Find the isolation option and pipeline placement that work '
        "on your audio, checked against latency, scale, cost and compliance.</div>"
        f"</div></div>{chip}</div>"
    )


def rail_eyebrow(number: str, text: str) -> str:
    return f'<div class="vip-rail-eyebrow"><b>{_e(number)}</b> &middot; {_e(text)}</div>'


def _gauge(score: float | None) -> str:
    r, width = 30.0, 7.0
    circ = 2 * math.pi * r
    frac = min(max(score or 0.0, 0.0), 1.0)
    text = f"{score:.3f}" if score is not None else "n/a"
    return (
        '<div class="vip-gauge">'
        '<svg width="84" height="84" viewBox="0 0 84 84" role="img" aria-label="score">'
        f'<circle cx="42" cy="42" r="{r:g}" fill="none" stroke="#E2E8F0" stroke-width="{width:g}"/>'
        f'<circle cx="42" cy="42" r="{r:g}" fill="none" stroke="#0F3F7D" stroke-width="{width:g}"'
        f' stroke-linecap="round" stroke-dasharray="{frac * circ:.1f} {circ:.1f}"'
        ' transform="rotate(-90 42 42)"/>'
        '<text x="42" y="47" text-anchor="middle" font-size="16" font-weight="700" '
        f'fill="#0F172A" font-family="Inter, ui-sans-serif, system-ui">{_e(text)}</text>'
        "</svg><span>Score &middot; 1 = best here</span></div>"
    )


def _float(value: object) -> float | None:
    try:
        f = float(str(value))
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _delta(best: dict[str, Any], raw: dict[str, Any], key: str, unit: str) -> str:
    """Badge comparing the winner with raw audio; lower is better for every KPI here."""
    if best.get("option") == "raw" or not raw.get(key):
        return '<span class="vip-delta vip-delta-flat">baseline</span>'
    b, r = _float(best.get(key)), _float(raw.get(key))
    cls = "vip-delta-flat"
    arrow = ""
    if b is not None and r is not None and b < r:
        cls, arrow = "vip-delta-good", "&darr; "
    elif b is not None and r is not None and b > r:
        cls, arrow = "vip-delta-bad", "&uarr; "
    return f'<span class="vip-delta {cls}">{arrow}vs {_e(raw[key])}{unit} raw</span>'


def _kpi(label: str, value: str, unit: str, badge: str) -> str:
    small = f"<small>{_e(unit)}</small>" if unit else ""
    return (
        f'<div class="vip-kpi"><div class="vip-kpi-label">{_e(label)}</div>'
        f'<div class="vip-kpi-value">{_e(value)}{small}</div>{badge}</div>'
    )


def winner_html(run: SavedRun) -> str:
    meta = run.meta
    best = meta.get("best")
    raw = _row(run, "raw") or {}
    advice = meta.get("advice", [])
    if not best:
        return (
            f'<div class="vip-hero"><div class="vip-eyebrow">No recommendation</div>'
            f'<div class="vip-title">{_e(meta["headline"])}</div>'
            f'<div class="vip-badges">{badges_html(advice)}</div></div>'
        )
    plan = meta.get("plan") or {}
    meaning = (plan.get("isolation") or {}).get("placement_meaning", best["placement"])
    place = PLACEMENT_SHORT.get(best["placement"], best["placement"])
    budget_ms = meta.get("budget_ms")
    latency = _float(best.get("latency_ms"))
    if budget_ms and latency is not None:
        ok = latency <= float(budget_ms)
        word = "Within" if ok else "Over"
        latency_badge = (
            f'<span class="vip-delta {"vip-delta-good" if ok else "vip-delta-bad"}">'
            f"{word} {float(budget_ms):.0f} ms budget</span>"
        )
    else:
        latency_badge = '<span class="vip-delta vip-delta-flat">No budget set</span>'
    kpis = [
        _kpi(
            "Word error rate",
            f"{best['wer_pct']}%" if best.get("wer_pct") else "n/a",
            "",
            _delta(best, raw, "wer_pct", "%"),
        ),
        _kpi(
            "False barge-ins",
            best.get("false_barge_ins_per_min") or "n/a",
            "/ min",
            _delta(best, raw, "false_barge_ins_per_min", ""),
        ),
        _kpi(
            "Bystander words",
            best.get("bystander_per_min") or "n/a",
            "/ min",
            _delta(best, raw, "bystander_per_min", ""),
        ),
        _kpi(
            "Added latency",
            f"{best['latency_ms']}" if best.get("latency_ms") else "n/a",
            "ms" if best.get("latency_ms") else "",
            latency_badge,
        ),
    ]
    budget = f"{float(budget_ms):.0f} ms" if budget_ms else "none"
    tele = "on" if meta.get("telephony_check") else "off"
    return (
        '<div class="vip-hero"><div class="vip-hero-top"><div>'
        '<div class="vip-eyebrow">Recommended configuration</div>'
        f'<div class="vip-hero-title">{_e(best["label"])}'
        f'<span class="vip-place">{_e(place)}</span></div>'
        f'<div class="vip-hero-sub">{_e(meaning)}</div></div>'
        f"{_gauge(_float(best.get('score')))}</div>"
        f'<div class="vip-kpis">{"".join(kpis)}</div>'
        f'<div class="vip-badges">{badges_html(advice)}</div>'
        f'<div class="vip-meta">Run {_e(meta["run_id"])}'
        f" &middot; {len(meta.get('inputs', []))} file(s) &middot; scenario {_e(meta['scenario'])}"
        f" &middot; budget {_e(budget)} &middot; 8 kHz check {tele}</div>"
        "</div>"
    )


def findings_html(run: SavedRun) -> str:
    meta = run.meta
    parts = []
    for a in meta.get("advice", []):
        parts.append(
            f'<div class="vip-finding vip-l-{_e(a["level"])}">'
            f'<span class="vip-badge {LEVEL_CLASS.get(a["level"], "vip-info")}">'
            f"{_e(a['title'])}</span> {_e(a['text'])}</div>"
        )
    reasons = "".join(f"<li>{_e(r)}</li>" for r in meta.get("reasons", []))
    caveats = "".join(f"<li>{_e(c)}</li>" for c in meta.get("caveats", []))
    return (
        "".join(parts)
        + f"<h4>Why this option</h4><ul>{reasons}</ul>"
        + f"<details><summary>Caveats</summary><ul>{caveats}</ul></details>"
    )


def _table(rows: list[dict[str, Any]], columns: list[tuple[str, str]]) -> list[list[str]]:
    return [[str(r.get(k, "")) for k, _ in columns] for r in rows]


def table_rows(run: SavedRun) -> list[list[str]]:
    return _table(run.summary, TABLE_COLUMNS)


def top_rows(run: SavedRun, n: int = 6) -> list[list[str]]:
    return _table([r for r in run.summary if r.get("rank")][:n], TOP_COLUMNS)


def telephony_markdown(run: SavedRun) -> str:
    tel = run.meta.get("telephony")
    if not tel:
        return (
            "The 8 kHz telephony check was off for this run. Tick **8 kHz telephony check** and "
            "run again to see how each option behaves on a G.711 phone channel."
        )
    verdict = next((a for a in run.meta.get("advice", []) if a["code"] == "telephony"), None)
    head = (
        verdict["title"]
        if verdict
        else ("Bypass on 8 kHz telephony" if tel["bypass"] else "8 kHz check")
    )
    text = verdict["text"] if verdict else ""
    return (
        f"### {head}\n\n{text}\n\nChannel: 300 to 3400 Hz band, 8 kHz, 8-bit mu-law (G.711), "
        "then back to 16 kHz, as a framework does before a 16 kHz model."
    )


def telephony_rows(run: SavedRun) -> list[list[str]]:
    tel = run.meta.get("telephony")
    return _table(tel["summary"], TABLE_COLUMNS[:9]) if tel else []


def sweep_rows(run: SavedRun) -> list[list[str]]:
    return _table(run.meta.get("sweeps", []), SWEEP_COLUMNS)


def cost_markdown(run: SavedRun) -> str:
    hours = run.meta.get("monthly_hours") or 0
    if not hours:
        return "Enter **monthly audio hours** and run again to estimate CPU cores and API cost."
    return (
        f"Estimates for **{hours:g} audio hours per month**. Local options: CPU cores at peak = "
        "hours / 730 x peak factor x measured RTF (offline, this machine). APIs: public list "
        "price x hours. Check current prices before deciding."
    )


def cost_rows(run: SavedRun) -> list[list[str]]:
    return _table(run.meta.get("costs", []), COST_COLUMNS)


def diff_html(run: SavedRun, stem: str | None) -> str:
    if not stem:
        return ""
    views = run.meta.get("diffs", {}).get(stem, [])
    if not views:
        return "<p>No transcripts for this file.</p>"
    blocks = []
    for v in views:
        tokens = [Token(tag, text) for tag, text in v["tokens"]]
        c = v["counts"]
        summary = (
            f"{c.get('missing', 0)} dropped, {c.get('wrong', 0) + c.get('extra', 0)} wrong or "
            f"extra, {c.get('bystander', 0)} bystander, {c.get('hallucination', 0)} in silence"
        )
        blocks.append(
            f"<h4 style='margin:12px 0 4px 0'>{_e(v['label'])} <code>{_e(v['config_id'])}</code>"
            f" <small style='color:#64748B'>{_e(summary)}</small></h4>"
            f"<div class='vip-diff'>{to_html(tokens)}</div>"
        )
    return f"<div style='margin-bottom:6px'>{legend_html()}</div>" + "".join(blocks)


def player_specs(run: SavedRun | None, stem: str | None) -> list[tuple[str | None, str, bool]]:
    """(audio path or None, label, visible) for each of the MAX_PLAYERS slots."""
    labels: dict[str, str] = run.meta.get("options", {}) if run else {}
    audio = run.audio_for(stem) if run and stem else {}
    best = (run.meta.get("best") or {}).get("option") if run else None
    names = sorted(labels, key=lambda n: (n != "raw", n != best, list(labels).index(n)))
    specs: list[tuple[str | None, str, bool]] = []
    for i in range(MAX_PLAYERS):
        if i >= len(names):
            specs.append((None, "", False))
            continue
        name = names[i]
        tag = " (recommended)" if name == best and name != "raw" else ""
        if name in audio:
            specs.append((str(audio[name]), labels[name] + tag, True))
        else:
            specs.append((None, f"{labels[name]} (not available)", True))
    return specs


def form_values(run: SavedRun) -> tuple[float, str, bool, float, list[str], str]:
    """Budget, scenario, telephony, monthly hours, compliance and network of a saved run."""
    meta = run.meta
    ent = meta.get("enterprise") or {}
    return (
        run.budget_ms,
        str(meta.get("scenario", "any")),
        bool(meta.get("telephony_check", False)),
        float(meta.get("monthly_hours") or 0.0),
        list(ent.get("requirements", [])),
        str(ent.get("network", "")),
    )


EMPTY_CARD = (
    '<div class="vip-empty"><b>No run yet.</b><br>Pick a quick sample on the left for a '
    "one-click evaluation, or upload a few of your own recordings and press "
    "<b>Run picker</b>.</div>"
)


# ------------------------------------------------------------- architecture (no code) --
def architecture_html(run: SavedRun) -> str:
    plan = run.meta.get("plan")
    if not plan:
        return '<div class="vip-empty">No pipeline plan for this run.</div>'
    steps = arch.flow(plan)
    stages = "".join(
        f'<div class="vip-stage{" vip-stage-iso" if stage.startswith("Isolation") else ""}">'
        f"<em>Step {i + 1}</em><b>{_e(stage)}</b><span>{_e(inp)}</span></div>"
        + ('<div class="vip-arrow">&rarr;</div>' if i < len(steps) - 1 else "")
        for i, (stage, inp) in enumerate(steps)
    )
    cells = "".join(
        f'<div class="vip-set"><span>{_e(k)}</span><b>{_e(v)}</b></div>'
        for k, v in arch.settings(plan)
    )
    notes = "".join(f"<li>{_e(n)}</li>" for n in plan.get("notes", []))
    files = [p.name for p in run.downloads() if p.suffix in (".yaml", ".json", ".py")]
    artifacts = (
        "<p class='vip-note'>Engineer-ready configuration files (Pipecat, LiveKit, YAML, JSON) "
        f"are in the Downloads tab: {_e(', '.join(files))}.</p>"
        if files
        else ""
    )
    return (
        '<div class="vip-card vip-sec">'
        + section_head("Audio routing", "Caller to agent, left to right")
        + f'<div class="vip-flow">{stages}</div></div>'
        '<div class="vip-card vip-sec">'
        + section_head("Pipeline settings", "Tuned for the recommended configuration")
        + f'<div class="vip-grid">{cells}</div>'
        + (
            f"<h4 style='margin:14px 0 4px 0'>Why these settings</h4><ul>{notes}</ul>"
            if notes
            else ""
        )
        + artifacts
        + "</div>"
    )


# --------------------------------------------------------------- enterprise readiness --
def _pill(status: str, title: str = "") -> str:
    cls = PILL_CLASS.get(status, "vip-info")
    return f'<span class="vip-badge {cls}" title="{_e(title)}">{_e(er.status_text(status))}</span>'


def _html_table(rows: list[dict[str, str]], columns: list[tuple[str, str]]) -> str:
    head = "".join(f"<th>{_e(t)}</th>" for _, t in columns)
    body = "".join(
        "<tr>" + "".join(f"<td>{_e(r.get(k, ''))}</td>" for k, _ in columns) + "</tr>" for r in rows
    )
    return f'<table class="vip-table"><tr>{head}</tr>{body}</table>'


def enterprise_card_html(run: SavedRun) -> str:
    d = run.meta.get("enterprise")
    if not d:
        return ""
    reqs = ", ".join(REQUIREMENTS[r].label for r in d.get("requirements", [])) or "none"
    head = "".join(f"<th>{_e(x)}</th>" for x in ("Deployment", *er.SCORE_DIMS, "Overall"))
    body = ""
    for c in d.get("scorecards", []):
        cells = "".join(
            f"<td>{_pill(c['dims'][dim]['status'], c['dims'][dim]['note'])}</td>"
            for dim in er.SCORE_DIMS
        )
        star = (
            ' <span class="vip-place">Best fit</span>'
            if c["deployment"] == d.get("recommended")
            else ""
        )
        body += (
            f"<tr><td><b>{_e(c['label'])}</b>{star}</td>{cells}<td>{_pill(c['overall'])}</td></tr>"
        )
    return (
        '<div class="vip-card">'
        '<div class="vip-eyebrow">Enterprise readiness</div>'
        f'<div class="vip-title">{_e(d.get("recommendation", ""))}</div>'
        f'<div class="vip-sub">Compliance: {_e(reqs)} &middot; Network: '
        f"{_e(d.get('network_label', ''))}. Hover a badge for the reason.</div>"
        f'<table class="vip-table vip-score"><tr>{head}</tr>{body}</table></div>'
    )


def _compliance_html(d: dict[str, Any]) -> str:
    cols = er.compliance_columns(d)
    head = "".join(f"<th>{_e(t)}</th>" for _, t in cols)
    body = ""
    for r in d.get("compliance", []):
        cells = f"<td><b>{_e(r['label'])}</b></td>"
        for name, _ in cols[1:]:
            v = r["cells"].get(name)
            cells += (
                f'<td><div class="vip-comp-cell">{_pill(v["status"])}'
                f'<span class="vip-comp-note">{_e(v["note"])}</span></div></td>'
                if v
                else "<td></td>"
            )
        body += f"<tr>{cells}</tr>"
    return f'<table class="vip-table"><tr>{head}</tr>{body}</table>'


def enterprise_detail_html(run: SavedRun) -> str:
    d = run.meta.get("enterprise")
    if not d:
        return '<div class="vip-empty">No enterprise assessment for this run.</div>'
    assumptions = "".join(f"<li>{_e(a)}</li>" for a in d.get("assumptions", []))
    sources = "".join(
        f'<li><a href="{_e(s)}" target="_blank">{_e(s)}</a></li>' for s in d.get("sources", [])
    )
    return (
        '<div class="vip-card vip-sec"><h4>Compliance and data residency gate</h4>'
        + _compliance_html(d)
        + "</div>"
        '<div class="vip-card vip-sec"><h4>Latency budget (isolation stage, p95)</h4>'
        + _html_table(er.latency_rows(d), er.LATENCY_COLUMNS)
        + "</div>"
        '<div class="vip-card vip-sec"><h4>Capacity and unit economics (estimate)</h4>'
        + _html_table(er.capacity_rows(d), er.CAPACITY_COLUMNS)
        + "</div>"
        + f"<details><summary>Assumptions and sources</summary><ul>{assumptions}</ul>"
        f"<ul>{sources}</ul></details>"
    )


def enterprise_chart_path(run: SavedRun) -> str | None:
    name = run.meta.get("enterprise_chart")
    path = run.folder / name if name else None
    return str(path) if path and path.exists() else None


# ------------------------------------------------------------------ bento tables --
def top_html(run: SavedRun, n: int = 6) -> str:
    """Top configurations as a clean table with rank badges."""
    rows = [r for r in run.summary if r.get("rank")][:n]
    if not rows:
        return ""
    nums = {"score", "wer_pct", "false_barge_ins_per_min", "bystander_per_min", "latency_ms"}
    head = "".join(
        f'<th class="vip-num">{_e(t)}</th>' if k in nums else f"<th>{_e(t)}</th>"
        for k, t in TOP_COLUMNS
    )
    body = ""
    for r in rows:
        first = str(r.get("rank")) == "1"
        cells = ""
        for k, _ in TOP_COLUMNS:
            v = r.get(k, "")
            if k == "rank":
                cls = "vip-rank vip-rank-1" if first else "vip-rank"
                cells += f'<td><span class="{cls}">{_e(v)}</span></td>'
            elif k == "label":
                cells += f"<td><b>{_e(v)}</b></td>"
            elif k == "placement":
                cells += f"<td>{_e(PLACEMENT_SHORT.get(str(v), v))}</td>"
            else:
                cells += f'<td class="vip-num">{_e(v)}</td>'
        body += f'<tr class="vip-first">{cells}</tr>' if first else f"<tr>{cells}</tr>"
    return (
        '<div class="vip-card"><div class="vip-head"><span class="vip-head-title">'
        'Top configurations</span><span class="vip-head-sub">Ranked by score on your audio'
        f'</span></div><table class="vip-table vip-top"><tr>{head}</tr>{body}</table></div>'
    )


def cost_html(run: SavedRun) -> str:
    """Cost at scale: a three-card summary strip and the full comparison table."""
    hours = run.meta.get("monthly_hours") or 0
    costs = run.meta.get("costs", [])
    if not hours or not costs:
        return f'<div class="vip-empty">{_e(cost_markdown(run).replace("**", ""))}</div>'
    best = run.meta.get("best") or {}
    pick = next((c for c in costs if c.get("name") == best.get("label")), None)
    if pick and pick.get("usd_per_month"):
        pick_value, pick_unit = f"${float(pick['usd_per_month']):,.0f}", "/ month"
    elif pick and pick.get("cores"):
        pick_value, pick_unit = pick["cores"], "vCPU at peak"
    else:
        pick_value, pick_unit = "n/a", ""
    local = [
        _float(c.get("cores"))
        for c in costs
        if c.get("kind") == "local" and (_float(c.get("cores")) or 0) > 0
    ]
    local_vals = [v for v in local if v is not None]
    local_value = f"{min(local_vals):.2f}-{max(local_vals):.2f}" if local_vals else "n/a"
    strip = (
        _kpi(
            "Monthly audio",
            f"{float(hours):,.0f}",
            "hours",
            '<span class="vip-delta vip-delta-flat">Peak factor x measured RTF</span>',
        )
        + _kpi(
            "Recommended option",
            pick_value,
            pick_unit,
            f'<span class="vip-delta vip-delta-flat">{_e(best.get("label", ""))}</span>',
        )
        + _kpi(
            "Local filters at peak",
            local_value,
            "vCPU",
            '<span class="vip-delta vip-delta-good">No per-hour fees</span>',
        )
    )
    nums = {"rtf", "cores", "usd_per_month"}
    head = "".join(
        f'<th class="vip-num">{_e(t)}</th>' if k in nums else f"<th>{_e(t)}</th>"
        for k, t in COST_COLUMNS
    )
    body = ""
    for c in costs:
        cells = ""
        for k, _ in COST_COLUMNS:
            v = str(c.get(k, ""))
            if k == "kind":
                cells += f'<td><span class="vip-kind vip-kind-{_e(v)}">{_e(v)}</span></td>'
            elif k == "name":
                cells += f"<td><b>{_e(v)}</b></td>"
            elif k == "usd_per_month" and v:
                cells += f'<td class="vip-num">${float(v):,.2f}</td>'
            elif k in nums:
                cells += f'<td class="vip-num">{_e(v)}</td>'
            else:
                cells += f"<td>{_e(v)}</td>"
        body += f"<tr>{cells}</tr>"
    return (
        f'<div class="vip-strip">{strip}</div>'
        '<div class="vip-card"><div class="vip-head"><span class="vip-head-title">'
        "Cost comparison</span>"
        f'<span class="vip-head-sub">{float(hours):,.0f} audio hours per month</span></div>'
        f'<table class="vip-table"><tr>{head}</tr>{body}</table>'
        f'<div class="vip-note">{_e(cost_markdown(run).replace("**", ""))}</div></div>'
    )


def section_head(title: str, sub: str) -> str:
    return (
        f'<div class="vip-head"><span class="vip-head-title">{_e(title)}</span>'
        f'<span class="vip-head-sub">{_e(sub)}</span></div>'
    )
