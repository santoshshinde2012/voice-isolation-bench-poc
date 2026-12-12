"""Pure rendering helpers for the picker app: HTML, tables and form values built from a
:class:`SavedRun`. No Gradio import here, so every view is unit tested without a browser."""

from __future__ import annotations

import html
from typing import Any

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
/* Executive palette: navy #0F3F7D accent, slate text, white surfaces, light dividers. */
.gradio-container {background: #FFFFFF !important; color: #0F172A;}
.vip-header h1 {font-size: 1.6rem; margin: 0 0 4px 0; color: #0F172A; font-weight: 700;}
.vip-header p {color: #475569; margin: 0;}
/* labels: plain slate text, never a tinted box */
.block label, span[data-testid="block-info"], .block-title, .block-label,
label.container > span, .label-wrap span {
  background: transparent !important; color: #334155 !important; font-size: 13px !important;
  font-weight: 500 !important; box-shadow: none !important; border: none !important;
  padding-left: 0 !important;}
.block span[data-testid="block-info"] {padding: 0 !important;}
.vip-upload, .vip-chart {padding-top: 40px !important;}
.vip-chart label[data-testid="block-label"] {top: 10px !important; left: 12px !important;}
[role="columnheader"] {background: #F8FAFC !important; color: #334155 !important;}
.vip-upload label[data-testid="block-label"] {top: 10px !important; left: 12px !important;
  right: 12px !important; line-height: 1.35;}
/* data tables: one sans font, light slate header */
.gradio-container table th, .gradio-container table td, [role="grid"] [role="row"],
[role="grid"] [role="row"] *, [role="gridcell"], [role="gridcell"] *, [role="columnheader"],
[role="columnheader"] * {font-family: var(--font) !important; font-variant-numeric: tabular-nums;}
.gradio-container table thead th {background: #F8FAFC !important; color: #334155 !important;
  font-weight: 600 !important;}
input:not([type="checkbox"]):not([type="radio"]), textarea, select {
  background-color: #FFFFFF !important;}
input:not([type="checkbox"]):focus, textarea:focus {border-color: #0F3F7D !important;
  box-shadow: 0 0 0 3px rgba(15, 63, 125, .14) !important;}
/* tabs */
.tab-container button, .tab-wrapper button[role="tab"] {
  color: #64748B !important; font-weight: 500;}
.tab-container button.selected, button[role="tab"][aria-selected="true"] {
  color: #0F3F7D !important; font-weight: 600 !important;}
.tab-container button.selected::after, button[role="tab"][aria-selected="true"]::after {
  background: #0F3F7D !important; height: 2px !important;}
.tab-wrapper {border-bottom: 1px solid #E2E8F0 !important;}
/* cards */
.vip-card {border: 1px solid #E2E8F0; border-radius: 12px; padding: 18px 20px; background: #FFFFFF;
  box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);}
.vip-eyebrow {text-transform: uppercase; letter-spacing: .1em; font-size: 11px;
  color: #0F3F7D; font-weight: 700;}
.vip-title {font-size: 1.45rem; font-weight: 700; color: #0F172A; margin: 2px 0;}
.vip-sub {color: #475569; margin-bottom: 12px;}
.vip-stats {display: flex; flex-wrap: wrap; gap: 10px; margin: 6px 0 12px 0;}
.vip-stat {background: #F8FAFC; border: 1px solid #E2E8F0; border-radius: 10px;
  padding: 8px 12px; min-width: 128px;}
.vip-stat b {display: block; font-size: 1.15rem; color: #0F3F7D;}
.vip-stat span {font-size: .75rem; color: #64748B;}
/* pills and tags */
.vip-badges {display: flex; flex-wrap: wrap; gap: 6px;}
.vip-badge {display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: .76rem;
  font-weight: 600; line-height: 1.5; white-space: nowrap;}
.vip-warn {background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A;}
.vip-info {background: #EFF6FF; color: #0F3F7D; border: 1px solid #BFDBFE;}
.vip-ok {background: #DCFCE7; color: #166534; border: 1px solid #86EFAC;}
.vip-bad {background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA;}
.vip-finding {border-left: 3px solid #CBD5E1; padding: 6px 12px; margin: 8px 0;
  background: #F8FAFC; border-radius: 6px; color: #334155;}
.vip-finding.vip-l-warn {border-left-color: #D97706;}
.vip-finding.vip-l-ok {border-left-color: #16A34A;}
.vip-finding.vip-l-info {border-left-color: #0F3F7D;}
.vip-diff {line-height: 1.9; font-size: .92rem;}
/* tables: light header, hairline dividers, no heavy borders */
.vip-table, .prose .vip-table {border-collapse: collapse !important; width: 100%; font-size: .85rem;
  margin: 6px 0 12px 0; border: none !important;}
.vip-table th, .prose .vip-table th {text-align: left; color: #334155 !important; font-weight: 600;
  background: #F8FAFC !important; border: none !important;
  border-bottom: 1px solid #E2E8F0 !important; padding: 8px 10px;}
.vip-table td, .prose .vip-table td {border: none !important;
  border-bottom: 1px solid #E2E8F0 !important; padding: 8px 10px;
  vertical-align: middle; color: #1E293B;}
.vip-table tr {border: none !important;}
.vip-table tr:last-child td {border-bottom: none !important;}
.vip-card {overflow-x: auto;}
.vip-score th, .vip-score td, .prose .vip-score th, .prose .vip-score td {padding: 8px 6px;}
.vip-score td, .vip-score th {text-align: center;}
.vip-score td:first-child, .vip-score th:first-child {text-align: left;}
.prose h4 {color: #0F172A;}
/* architecture flow */
.vip-flow {display: flex; flex-wrap: wrap; align-items: stretch; gap: 6px; margin: 8px 0 14px 0;}
.vip-stage {border: 1px solid #BFDBFE; background: #F8FAFC; border-radius: 10px;
  padding: 8px 12px; min-width: 130px;}
.vip-stage b {display: block; color: #0F3F7D; font-size: .86rem;}
.vip-stage span {font-size: .76rem; color: #475569;}
.vip-arrow {align-self: center; color: #94A3B8; font-size: 1.2rem;}
.vip-empty {color: #64748B; padding: 28px; text-align: center; border: 1px dashed #CBD5E1;
  border-radius: 12px; background: #FFFFFF;}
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


def winner_html(run: SavedRun) -> str:
    meta = run.meta
    best = meta.get("best")
    raw = _row(run, "raw") or {}
    advice = meta.get("advice", [])
    if not best:
        return (
            f'<div class="vip-card"><div class="vip-eyebrow">No recommendation</div>'
            f'<div class="vip-title">{_e(meta["headline"])}</div>'
            f'<div class="vip-badges">{badges_html(advice)}</div></div>'
        )
    plan = meta.get("plan") or {}
    meaning = (plan.get("isolation") or {}).get("placement_meaning", best["placement"])

    def vs(key: str, unit: str) -> str:
        if not raw.get(key) or best.get("option") == "raw":
            return ""
        return f"raw {raw[key]}{unit}"

    stats = [
        _stat(best.get("score") or "n/a", "score (1 = best here)"),
        _stat(f"{best['wer_pct']}%" if best.get("wer_pct") else "n/a", "WER " + vs("wer_pct", "%")),
        _stat(
            best.get("false_barge_ins_per_min") or "n/a",
            "false barge-ins/min " + vs("false_barge_ins_per_min", ""),
        ),
        _stat(
            best.get("bystander_per_min") or "n/a",
            "bystander words/min " + vs("bystander_per_min", ""),
        ),
        _stat(
            f"{best['latency_ms']} ms" if best.get("latency_ms") else "n/a", "est. added latency"
        ),
    ]
    budget = f"{meta['budget_ms']:.0f} ms" if meta.get("budget_ms") else "none"
    tele = "on" if meta.get("telephony_check") else "off"
    return (
        '<div class="vip-card">'
        '<div class="vip-eyebrow">Recommended</div>'
        f'<div class="vip-title">{_e(best["label"])} &middot; {_e(best["placement"])}</div>'
        f'<div class="vip-sub">{_e(meaning)}</div>'
        f'<div class="vip-stats">{"".join(stats)}</div>'
        f'<div class="vip-badges">{badges_html(advice)}</div>'
        f'<div class="vip-sub" style="margin:10px 0 0 0;font-size:.78rem">Run {_e(meta["run_id"])}'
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
    '<div class="vip-empty"><b>No run yet.</b><br>Pick a sample on the left for a one-click '
    "evaluation, or upload a few of your own recordings and press <b>Run picker</b>.</div>"
)


# ------------------------------------------------------------- architecture (no code) --
def architecture_html(run: SavedRun) -> str:
    plan = run.meta.get("plan")
    if not plan:
        return '<div class="vip-empty">No pipeline plan for this run.</div>'
    stages = "".join(
        f'<div class="vip-stage"><b>{_e(stage)}</b><span>{_e(inp)}</span></div>'
        + ('<div class="vip-arrow">&rarr;</div>' if i < len(arch.flow(plan)) - 1 else "")
        for i, (stage, inp) in enumerate(arch.flow(plan))
    )
    rows = "".join(
        f"<tr><td>{_e(k)}</td><td><b>{_e(v)}</b></td></tr>" for k, v in arch.settings(plan)
    )
    notes = "".join(f"<li>{_e(n)}</li>" for n in plan.get("notes", []))
    files = [p.name for p in run.downloads() if p.suffix in (".yaml", ".json", ".py")]
    artifacts = (
        "<p class='vip-sub'>Engineer-ready configuration files (Pipecat, LiveKit, YAML, JSON) "
        f"are in the Downloads tab: {_e(', '.join(files))}.</p>"
        if files
        else ""
    )
    return (
        '<div class="vip-eyebrow">Audio routing, caller to agent</div>'
        f'<div class="vip-flow">{stages}</div>'
        f'<table class="vip-table"><tr><th>Setting</th><th>Value</th></tr>{rows}</table>'
        + (f"<h4>Why these settings</h4><ul>{notes}</ul>" if notes else "")
        + artifacts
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
        star = " &#9733;" if c["deployment"] == d.get("recommended") else ""
        body += (
            f"<tr><td><b>{_e(c['label'])}</b>{star}</td>{cells}<td>{_pill(c['overall'])}</td></tr>"
        )
    return (
        '<div class="vip-card" style="margin-top:10px">'
        '<div class="vip-eyebrow">Enterprise readiness</div>'
        f'<div class="vip-title" style="font-size:1.1rem">{_e(d.get("recommendation", ""))}</div>'
        f'<div class="vip-sub">Compliance: {_e(reqs)} &middot; Network: '
        f"{_e(d.get('network_label', ''))}. Hover a badge for the reason.</div>"
        f'<table class="vip-table vip-score"><tr>{head}</tr>{body}</table></div>'
    )


def enterprise_detail_html(run: SavedRun) -> str:
    d = run.meta.get("enterprise")
    if not d:
        return '<div class="vip-empty">No enterprise assessment for this run.</div>'
    assumptions = "".join(f"<li>{_e(a)}</li>" for a in d.get("assumptions", []))
    sources = "".join(
        f'<li><a href="{_e(s)}" target="_blank">{_e(s)}</a></li>' for s in d.get("sources", [])
    )
    return (
        "<h4>Latency budget (isolation stage, p95)</h4>"
        + _html_table(er.latency_rows(d), er.LATENCY_COLUMNS)
        + "<h4>Capacity and unit economics (estimate)</h4>"
        + _html_table(er.capacity_rows(d), er.CAPACITY_COLUMNS)
        + "<h4>Compliance and data residency gate</h4>"
        + _html_table(er.compliance_rows(d), er.compliance_columns(d))
        + f"<details><summary>Assumptions and sources</summary><ul>{assumptions}</ul>"
        f"<ul>{sources}</ul></details>"
    )


def enterprise_chart_path(run: SavedRun) -> str | None:
    name = run.meta.get("enterprise_chart")
    path = run.folder / name if name else None
    return str(path) if path and path.exists() else None
