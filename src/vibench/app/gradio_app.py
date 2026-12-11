"""Gradio UI for the voice isolation picker (``vibench app``).

The UI only talks to :class:`PickerService`; it holds no scoring logic of its own.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from vibench.datasets.user_folder import InputError
from vibench.picker.service import PickerService, SavedRun, parse_pasted_transcripts
from vibench.picker_config import SCENARIOS

log = logging.getLogger(__name__)

MAX_PLAYERS = 6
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
    ("rtf", "RTF"),
    ("latency_ms", "Est. ms"),
    ("excluded_reason", "Not ranked because"),
]


def recommendation_markdown(run: SavedRun) -> str:
    meta = run.meta
    budget = f"{meta['budget_ms']:.0f} ms" if meta.get("budget_ms") else "none"
    lines = [
        f"### {meta['headline']}",
        "",
        *[f"- {r}" for r in meta.get("reasons", [])],
        "",
        f"<sub>Run `{meta['run_id']}` · scenario {meta['scenario']} · budget {budget} · "
        f"{len(meta.get('inputs', []))} file(s)</sub>",
        "",
        "<details><summary>Caveats</summary>",
        "",
        *[f"- {c}" for c in meta.get("caveats", [])],
        "",
        "</details>",
    ]
    return "\n".join(lines)


def table_rows(run: SavedRun) -> list[list[str]]:
    return [[row.get(key, "") for key, _ in TABLE_COLUMNS] for row in run.summary]


def _players(run: SavedRun | None, stem: str | None) -> list[Any]:
    import gradio as gr

    updates: list[Any] = []
    labels = run.meta.get("options", {}) if run else {}
    audio = run.audio_for(stem) if run and stem else {}
    names = list(labels)[:MAX_PLAYERS]
    for i in range(MAX_PLAYERS):
        if i < len(names) and names[i] in audio:
            updates.append(
                gr.update(value=str(audio[names[i]]), label=labels[names[i]], visible=True)
            )
        elif i < len(names):
            updates.append(
                gr.update(value=None, label=f"{labels[names[i]]} (not available)", visible=True)
            )
        else:
            updates.append(gr.update(value=None, visible=False))
    return updates


def build_app(service: PickerService) -> Any:
    import gradio as gr

    def _render(run: SavedRun) -> list[Any]:
        stems = list(run.meta.get("audio", {}))
        first = stems[0] if stems else None
        downloads = [
            str(run.report_path),
            str(run.folder / "summary.csv"),
            str(run.folder / "per_file.csv"),
        ]
        return [
            run.meta["run_id"],
            recommendation_markdown(run),
            table_rows(run),
            gr.update(choices=stems, value=first),
            downloads,
            gr.update(choices=service.list_runs(), value=run.meta["run_id"]),
            *_players(run, first),
        ]

    def on_run(
        files: list[str] | None,
        pasted: str,
        budget: float | None,
        scenario: str,
        progress: gr.Progress = gr.Progress(),  # noqa: B008 (Gradio injects this)
    ) -> list[Any]:
        if not files:
            raise gr.Error("Upload at least one recording.")
        try:
            run = service.pick_uploads(
                [Path(f) for f in files],
                budget_ms=float(budget) if budget else None,
                scenario=scenario,
                transcripts=parse_pasted_transcripts(pasted or ""),
                progress=lambda frac, msg: progress(frac, desc=msg),
            )
        except InputError as exc:
            raise gr.Error(str(exc)) from None
        except Exception as exc:
            log.exception("pick failed")
            raise gr.Error(f"The run failed: {type(exc).__name__}: {exc}") from None
        return _render(run)

    def on_open(run_id: str | None) -> list[Any]:
        if not run_id:
            raise gr.Error("Choose a saved run.")
        try:
            return _render(service.load(run_id))
        except InputError as exc:
            raise gr.Error(str(exc)) from None

    def on_file(run_id: str, stem: str | None) -> list[Any]:
        run = service.load(run_id) if run_id else None
        return _players(run, stem)

    def on_load(request: gr.Request) -> list[Any]:
        wanted = request.query_params.get("run") if request else None
        runs = service.list_runs()
        if wanted and wanted in runs:
            return _render(service.load(wanted))
        return [
            "",
            "Upload recordings and press **Run picker**, or open a saved run.",
            [],
            gr.update(choices=[], value=None),
            None,
            gr.update(choices=runs, value=None),
            *_players(None, None),
        ]

    # Gradio injects the request by annotation; with postponed annotations it needs the class.
    on_load.__annotations__["request"] = gr.Request

    with gr.Blocks(title="Voice isolation picker") as demo:
        gr.Markdown(
            "## Voice isolation picker\n"
            "Upload a few of your own recordings. Every option runs locally (Krisp needs an API "
            "key, or a Krisp benchmark file), is scored on transcription and turn-taking, and is "
            "ranked with a transparent weighted score."
        )
        run_id = gr.State("")
        with gr.Row():
            with gr.Column(scale=1, min_width=320):
                files = gr.File(
                    label="Recordings (plus optional .txt, .segments.json or .labels.txt)",
                    file_count="multiple",
                    type="filepath",
                )
                pasted = gr.Textbox(
                    label="Reference transcripts (optional), one per line: file.wav: text",
                    lines=3,
                )
                with gr.Row():
                    budget = gr.Number(label="Latency budget ms (0 = none)", value=0, precision=0)
                    scenario = gr.Dropdown(list(SCENARIOS), value="any", label="Scenario")
                run_btn = gr.Button("Run picker", variant="primary")
                with gr.Row():
                    saved = gr.Dropdown(choices=service.list_runs(), label="Saved runs")
                    open_btn = gr.Button("Open")
                downloads = gr.File(label="Report and CSVs", file_count="multiple")
            with gr.Column(scale=2):
                rec = gr.Markdown()
                table = gr.Dataframe(
                    headers=[title for _, title in TABLE_COLUMNS],
                    interactive=False,
                    wrap=True,
                )
                file_pick = gr.Dropdown(choices=[], label="Listen: file")
                with gr.Row():
                    players = [
                        gr.Audio(type="filepath", interactive=False, visible=False)
                        for _ in range(MAX_PLAYERS)
                    ]
        outputs = [run_id, rec, table, file_pick, downloads, saved, *players]
        run_btn.click(on_run, [files, pasted, budget, scenario], outputs)
        open_btn.click(on_open, [saved], outputs)
        file_pick.change(on_file, [run_id, file_pick], players)
        demo.load(on_load, None, outputs)
    return demo


def launch(service: PickerService, host: str, port: int) -> None:
    demo = build_app(service)
    service.runs_dir.mkdir(parents=True, exist_ok=True)
    log.info("app starting", extra={"url": f"http://{host}:{port}"})
    demo.queue(default_concurrency_limit=1).launch(
        server_name=host,
        server_port=port,
        allowed_paths=[str(service.runs_dir.resolve())],
        show_error=True,
    )
