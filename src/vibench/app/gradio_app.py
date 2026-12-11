"""Gradio UI for the voice isolation picker (``vibench app``).

The UI only talks to :class:`PickerService` and reads saved runs; it holds no scoring logic.
Layout and event wiring only; rendering lives in :mod:`vibench.app.views`.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, NoReturn

from vibench.app.views import (
    COST_COLUMNS,
    CSS,
    EMPTY_CARD,
    MAX_PLAYERS,
    SWEEP_COLUMNS,
    TABLE_COLUMNS,
    TOP_COLUMNS,
    architecture_html,
    cost_markdown,
    cost_rows,
    diff_html,
    enterprise_card_html,
    enterprise_chart_path,
    enterprise_detail_html,
    findings_html,
    form_values,
    player_specs,
    sweep_rows,
    table_rows,
    telephony_markdown,
    telephony_rows,
    top_rows,
    winner_html,
)
from vibench.datasets.user_folder import InputError
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker.service import (
    PickerService,
    SavedRun,
    make_request,
    parse_pasted_transcripts,
)
from vibench.picker_config import SCENARIOS

log = logging.getLogger(__name__)


def build_app(service: PickerService) -> Any:
    import gradio as gr

    with gr.Blocks(title="Voice isolation picker") as demo:
        run_id = gr.State("")
        gr.HTML(
            '<div class="vip-header"><h1>Voice isolation picker</h1><p>Find the isolation '
            "option and pipeline placement that work on <i>your</i> audio. Every option is "
            "scored on transcription, barge-ins, bystander speech, short turns, silence "
            "hallucinations and latency, with an optional 8 kHz phone check, then checked against "
            "enterprise latency budgets, scale and cost, and compliance needs.</p></div>"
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
                ent_cfg = service.cfg.picker.enterprise
                compliance = gr.CheckboxGroup(
                    choices=[(r.label, r.name) for r in REQUIREMENTS.values()],
                    value=[],
                    label="Enterprise compliance requirements",
                )
                network = gr.Dropdown(
                    choices=[(n.label, k) for k, n in ent_cfg.networks.items()],
                    value=ent_cfg.default_network,
                    label="Where your agent runs (cloud API round trip)",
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
                ent_card = gr.HTML()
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
                    with gr.Tab("Enterprise readiness"):
                        ent_chart = gr.Image(
                            label="Latency budget of the isolation stage (p95)",
                            type="filepath",
                            interactive=False,
                            buttons=["fullscreen"],
                        )
                        ent_detail = gr.HTML()
                    with gr.Tab("Architecture"):
                        arch = gr.HTML()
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
            ent_card,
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
            ent_chart,
            ent_detail,
            arch,
            table,
            downloads,
            saved,
            budget,
            scenario,
            telephony,
            hours,
            compliance,
            network,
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
            b, sc, tel, hrs, reqs, net = form_values(run)
            return [
                run.meta["run_id"],
                winner_html(run),
                enterprise_card_html(run),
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
                enterprise_chart_path(run),
                enterprise_detail_html(run),
                architecture_html(run),
                table_rows(run),
                [str(p) for p in run.downloads()],
                gr.update(choices=service.list_runs(), value=run.meta["run_id"]),
                b,
                sc,
                tel,
                hrs,
                reqs,
                net or service.cfg.picker.enterprise.default_network,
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
            reqs: list[str] | None,
            net: str | None,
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
                    reqs or [],
                    net or "",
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
                "",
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
                None,
                "",
                "",
                [],
                None,
                gr.update(choices=runs, value=None),
                0,
                "any",
                False,
                service.cfg.picker.monthly_hours,
                [],
                service.cfg.picker.enterprise.default_network,
                *_players(None, None),
            ]

        # Gradio injects the request by annotation; with postponed annotations it needs the class.
        on_load.__annotations__["request"] = gr.Request

        run_btn.click(
            on_run,
            [files, pasted, budget, scenario, telephony, hours, compliance, network],
            outputs,
        )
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
