"""Pure rendering helpers for the picker app: HTML, tables and form values built from a
:class:`SavedRun`. No Gradio import here, so every view is unit tested without a browser."""

from __future__ import annotations

import html
from typing import Any

from vibench.picker.diff import Token, legend_html, to_html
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
.vip-header h1 {font-size: 1.6rem; margin: 0 0 4px 0;}
.vip-header p {color: #475467; margin: 0;}
.vip-card {border: 1px solid #d0d5dd; border-radius: 14px; padding: 18px 20px;
  background: linear-gradient(135deg, #f5f8ff 0%, #ffffff 60%);}
.vip-eyebrow {text-transform: uppercase; letter-spacing: .08em; font-size: .72rem;
  color: #3538cd; font-weight: 700;}
.vip-title {font-size: 1.45rem; font-weight: 700; color: #101828; margin: 2px 0;}
.vip-sub {color: #475467; margin-bottom: 12px;}
.vip-stats {display: flex; flex-wrap: wrap; gap: 10px; margin: 6px 0 12px 0;}
.vip-stat {background: #fff; border: 1px solid #eaecf0; border-radius: 10px;
  padding: 8px 12px; min-width: 128px;}
.vip-stat b {display: block; font-size: 1.15rem; color: #101828;}
.vip-stat span {font-size: .75rem; color: #667085;}
.vip-badges {display: flex; flex-wrap: wrap; gap: 6px;}
.vip-badge {border-radius: 999px; padding: 3px 10px; font-size: .78rem; font-weight: 600;}
.vip-warn {background: #fef0c7; color: #93370d; border: 1px solid #fedf89;}
.vip-info {background: #eff8ff; color: #175cd3; border: 1px solid #b2ddff;}
.vip-ok {background: #ecfdf3; color: #067647; border: 1px solid #abefc6;}
.vip-finding {border-left: 4px solid #d0d5dd; padding: 6px 12px; margin: 8px 0;
  background: #fcfcfd; border-radius: 6px;}
.vip-finding.vip-l-warn {border-left-color: #f79009;}
.vip-finding.vip-l-ok {border-left-color: #17b26a;}
.vip-finding.vip-l-info {border-left-color: #2e90fa;}
.vip-diff {line-height: 1.9; font-size: .92rem;}
.vip-empty {color: #667085; padding: 28px; text-align: center; border: 1px dashed #d0d5dd;
  border-radius: 14px;}
"""

LEVEL_CLASS = {"warn": "vip-warn", "info": "vip-info", "ok": "vip-ok"}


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
            f" <small style='color:#667085'>{_e(summary)}</small></h4>"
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


def form_values(run: SavedRun) -> tuple[float, str, bool, float]:
    """Budget, scenario, telephony and monthly hours of a saved run (the reload fix)."""
    meta = run.meta
    return (
        run.budget_ms,
        str(meta.get("scenario", "any")),
        bool(meta.get("telephony_check", False)),
        float(meta.get("monthly_hours") or 0.0),
    )


EMPTY_CARD = (
    '<div class="vip-empty"><b>No run yet.</b><br>Pick a sample on the left for a one-click '
    "evaluation, or upload a few of your own recordings and press <b>Run picker</b>.</div>"
)
