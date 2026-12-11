"""Gradio UI for the voice isolation picker (``vibench app``).

The UI only talks to :class:`PickerService` and reads saved runs; it holds no scoring logic.
Rendering helpers are plain functions of a :class:`SavedRun` so they can be unit tested
without Gradio.
"""

from __future__ import annotations

import html
import logging
from pathlib import Path
from typing import Any, NoReturn

from vibench.datasets.user_folder import InputError
from vibench.picker.diff import Token, legend_html, to_html
from vibench.picker.service import (
    PickerService,
    SavedRun,
    make_request,
    parse_pasted_transcripts,
)
from vibench.picker_config import SCENARIOS

log = logging.getLogger(__name__)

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


def build_app(service: PickerService) -> Any:
    import gradio as gr

    with gr.Blocks(title="Voice isolation picker") as demo:
        run_id = gr.State("")
        gr.HTML(
            '<div class="vip-header"><h1>Voice isolation picker</h1><p>Find the isolation '
            "option and pipeline placement that work on <i>your</i> audio. Every option is "
            "scored on transcription, barge-ins, bystander speech, short turns, silence "
            "hallucinations and latency, with an optional 8 kHz phone check.</p></div>"
        )
        with gr.Row(equal_height=False):
            with gr.Column(scale=1, min_width=330):
                gr.Markdown("#### 1. Try a sample")
                preset_buttons = []
                for name, preset in service.presets.items():
                    btn = gr.Button(preset.label, size="sm", variant="secondary")
                    preset_buttons.append((name, btn))
                gr.Markdown("#### 2. Or upload recordings")
                files = gr.File(
                    label="Audio, plus optional .txt, .segments.json or .labels.txt sidecars",
                    file_count="multiple",
                    type="filepath",
                    height=130,
                )
                with gr.Row():
                    budget = gr.Number(label="Latency budget ms (0 = none)", value=0, precision=0)
                    scenario = gr.Dropdown(list(SCENARIOS), value="any", label="Scenario")
                with gr.Row():
                    telephony = gr.Checkbox(label="8 kHz telephony check", value=False)
                    hours = gr.Number(
                        label="Monthly audio hours (cost)",
                        value=service.cfg.picker.monthly_hours,
                        precision=0,
                    )
                with gr.Accordion("Reference transcripts (optional)", open=False):
                    pasted = gr.Textbox(
                        label="One per line: file.wav: text",
                        lines=3,
                        show_label=True,
                    )
                run_btn = gr.Button("Run picker", variant="primary")
                with gr.Accordion("Saved runs", open=False):
                    saved = gr.Dropdown(choices=service.list_runs(), label="Run")
                    open_btn = gr.Button("Open", size="sm")
            with gr.Column(scale=3):
                card = gr.HTML(EMPTY_CARD)
                chart = gr.Image(
                    label="Trade-offs (lower left is better)",
                    type="filepath",
                    interactive=False,
                    buttons=["fullscreen"],
                )
                top = gr.Dataframe(
                    headers=[t for _, t in TOP_COLUMNS],
                    label="Top configurations",
                    interactive=False,
                    wrap=True,
                )
                with gr.Tabs():
                    with gr.Tab("Findings"):
                        findings = gr.HTML()
                    with gr.Tab("Listen and compare"):
                        file_pick = gr.Dropdown(choices=[], label="File")
                        with gr.Row():
                            players = [
                                gr.Audio(type="filepath", interactive=False, visible=False)
                                for _ in range(MAX_PLAYERS)
                            ]
                        diff = gr.HTML()
                    with gr.Tab("8 kHz telephony"):
                        tel_md = gr.Markdown()
                        tel_table = gr.Dataframe(
                            headers=[t for _, t in TABLE_COLUMNS[:9]], interactive=False, wrap=True
                        )
                    with gr.Tab("VAD threshold"):
                        gr.Markdown(
                            "Isolation changes speech probabilities, so the threshold tuned on "
                            "raw audio may be wrong. cost = missed speech % + 5 x false "
                            "barge-ins per minute (weight is configurable)."
                        )
                        sweep = gr.Dataframe(
                            headers=[t for _, t in SWEEP_COLUMNS], interactive=False, wrap=True
                        )
                    with gr.Tab("Cost at scale"):
                        cost_md = gr.Markdown()
                        cost = gr.Dataframe(
                            headers=[t for _, t in COST_COLUMNS], interactive=False, wrap=True
                        )
                    with gr.Tab("Integration"):
                        yaml_code = gr.Code(label="pipeline.yaml", language="yaml")
                        py_code = gr.Code(label="pipeline_example.py", language="python")
                    with gr.Tab("Full table"):
                        table = gr.Dataframe(
                            headers=[t for _, t in TABLE_COLUMNS], interactive=False, wrap=True
                        )
                    with gr.Tab("Downloads"):
                        downloads = gr.File(
                            label="Report, CSVs, chart, config", file_count="multiple"
                        )

        outputs = [
            run_id,
            card,
            chart,
            top,
            findings,
            file_pick,
            diff,
            tel_md,
            tel_table,
            sweep,
            cost_md,
            cost,
            yaml_code,
            py_code,
            table,
            downloads,
            saved,
            budget,
            scenario,
            telephony,
            hours,
            *players,
        ]

        def _players(run: SavedRun | None, stem: str | None) -> list[Any]:
            return [
                gr.update(value=path, label=label, visible=visible)
                for path, label, visible in player_specs(run, stem)
            ]

        def _render(run: SavedRun) -> list[Any]:
            stems = list(run.meta.get("audio", {}))
            first = stems[0] if stems else None
            chart_path = run.chart_path
            b, sc, tel, hrs = form_values(run)
            return [
                run.meta["run_id"],
                winner_html(run),
                str(chart_path) if chart_path and chart_path.exists() else None,
                top_rows(run),
                findings_html(run),
                gr.update(choices=stems, value=first),
                diff_html(run, first),
                telephony_markdown(run),
                telephony_rows(run),
                sweep_rows(run),
                cost_markdown(run),
                cost_rows(run),
                run.meta.get("plan_yaml", ""),
                run.meta.get("plan_python", ""),
                table_rows(run),
                [str(p) for p in run.downloads()],
                gr.update(choices=service.list_runs(), value=run.meta["run_id"]),
                b,
                sc,
                tel,
                hrs,
                *_players(run, first),
            ]

        def _fail(exc: Exception) -> NoReturn:
            if isinstance(exc, InputError):
                raise gr.Error(str(exc)) from None
            log.exception("pick failed")
            raise gr.Error(f"The run failed: {type(exc).__name__}: {exc}") from None

        def on_run(
            upload: list[str] | None,
            pasted_text: str,
            budget_ms: float | None,
            scenario_name: str,
            telephony_on: bool,
            monthly_hours: float | None,
            progress: gr.Progress = gr.Progress(),  # noqa: B008 (Gradio injects this)
        ) -> list[Any]:
            if not upload:
                raise gr.Error("Upload at least one recording, or pick a sample.")
            try:
                request = make_request(
                    float(budget_ms) if budget_ms else None,
                    scenario_name,
                    telephony_on,
                    float(monthly_hours) if monthly_hours else None,
                )
                run = service.pick_uploads(
                    [Path(f) for f in upload],
                    request,
                    transcripts=parse_pasted_transcripts(pasted_text or ""),
                    progress=lambda frac, msg: progress(frac, desc=msg),
                )
            except Exception as exc:
                _fail(exc)
            return _render(run)

        def make_preset_handler(name: str) -> Any:
            def handler(
                progress: gr.Progress = gr.Progress(),  # noqa: B008 (Gradio injects this)
            ) -> list[Any]:
                try:
                    run = service.pick_preset(
                        name, progress=lambda frac, msg: progress(frac, desc=msg)
                    )
                except Exception as exc:
                    _fail(exc)
                return _render(run)

            handler.__name__ = f"on_preset_{name}"
            return handler

        def on_open(chosen: str | None) -> list[Any]:
            if not chosen:
                raise gr.Error("Choose a saved run.")
            try:
                return _render(service.load(chosen))
            except InputError as exc:
                raise gr.Error(str(exc)) from None

        def on_file(current: str, stem: str | None) -> list[Any]:
            run = service.load(current) if current else None
            return [diff_html(run, stem) if run else "", *_players(run, stem)]

        def on_load(request: gr.Request) -> list[Any]:
            wanted = request.query_params.get("run") if request else None
            runs = service.list_runs()
            if wanted and wanted in runs:
                return _render(service.load(wanted))
            return [
                "",
                EMPTY_CARD,
                None,
                [],
                "",
                gr.update(choices=[], value=None),
                "",
                "",
                [],
                [],
                "",
                [],
                "",
                "",
                [],
                None,
                gr.update(choices=runs, value=None),
                0,
                "any",
                False,
                service.cfg.picker.monthly_hours,
                *_players(None, None),
            ]

        # Gradio injects the request by annotation; with postponed annotations it needs the class.
        on_load.__annotations__["request"] = gr.Request

        run_btn.click(on_run, [files, pasted, budget, scenario, telephony, hours], outputs)
        for name, btn in preset_buttons:
            btn.click(make_preset_handler(name), None, outputs)
        open_btn.click(on_open, [saved], outputs)
        file_pick.change(on_file, [run_id, file_pick], [diff, *players])
        demo.load(on_load, None, outputs)
    return demo


def launch(service: PickerService, host: str, port: int) -> None:
    import gradio as gr

    demo = build_app(service)
    service.runs_dir.mkdir(parents=True, exist_ok=True)
    log.info("app starting", extra={"url": f"http://{host}:{port}"})
    demo.queue(default_concurrency_limit=1).launch(
        server_name=host,
        server_port=port,
        allowed_paths=[str(service.runs_dir.resolve())],
        show_error=True,
        css=CSS,
        theme=gr.themes.Soft(primary_hue="indigo"),
    )
