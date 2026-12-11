"""``vibench pick`` and ``vibench app`` command handlers."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TextIO

from vibench.config import BenchConfig
from vibench.datasets.user_folder import InputError
from vibench.picker.service import PickerService


def make_service(cfg: BenchConfig) -> PickerService:
    from vibench.picker import factory

    return PickerService(
        cfg,
        engine_factory=lambda: factory.build_engine(cfg),
        dataset_factory=lambda folder, transcripts: factory.build_dataset(cfg, folder, transcripts),
    )


def _load_transcripts(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read transcripts file {path}: {exc}") from None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise InputError("transcripts file must be a JSON object of file name -> text")
    return {str(k): v for k, v in data.items()}


def cmd_pick(
    service: PickerService,
    input_dir: Path,
    budget_ms: float | None,
    scenario: str,
    transcripts: Path | None,
    out: TextIO = sys.stdout,
) -> int:
    run = service.pick_folder(
        input_dir,
        budget_ms=budget_ms,
        scenario=scenario,
        transcripts=_load_transcripts(transcripts),
    )
    out.write(f"{run.meta['headline']}\n")
    for reason in run.meta.get("reasons", []):
        out.write(f"  - {reason}\n")
    out.write("\nRanking:\n")
    for row in run.summary:
        tag = f"#{row['rank']}" if row["rank"] else "--"
        extra = f"  ({row['excluded_reason']})" if row["excluded_reason"] else ""
        out.write(f"  {tag:>4} {row['label']} / {row['placement']}  score {row['score']}{extra}\n")
    out.write(f"\nReport: {run.report_path}\n")
    return 0


def cmd_app(service: PickerService, host: str, port: int) -> int:
    from vibench.app.gradio_app import launch

    launch(service, host, port)
    return 0
