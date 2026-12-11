"""Use-case layer shared by the CLI and the web app: run a pick and load saved runs."""

from __future__ import annotations

import csv
import json
import logging
import shutil
import threading
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from vibench.config import BenchConfig
from vibench.datasets.base import Dataset
from vibench.datasets.user_folder import AUDIO_SUFFIXES, InputError
from vibench.picker.engine import PickerEngine, Progress
from vibench.picker.report import write_run
from vibench.picker_config import SCENARIOS

log = logging.getLogger(__name__)

EngineFactory = Callable[[], PickerEngine]
DatasetFactory = Callable[[Path, Mapping[str, str]], Dataset]


def parse_pasted_transcripts(text: str) -> dict[str, str]:
    """Parse lines like ``call1.wav: hello there`` into ``{"call1.wav": "hello there"}``."""
    out: dict[str, str] = {}
    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip():
            continue
        name, sep, transcript = line.partition(":")
        if not sep or not name.strip():
            raise InputError(f"transcript line {n} must look like 'file.wav: text'")
        out[name.strip()] = transcript.strip()
    return out


@dataclass(frozen=True)
class SavedRun:
    folder: Path
    meta: dict[str, Any]
    summary: list[dict[str, str]]

    @property
    def report_path(self) -> Path:
        return self.folder / "report.md"

    def audio_for(self, stem: str) -> dict[str, Path]:
        return {k: self.folder / v for k, v in self.meta.get("audio", {}).get(stem, {}).items()}


class PickerService:
    def __init__(
        self,
        cfg: BenchConfig,
        engine_factory: EngineFactory,
        dataset_factory: DatasetFactory,
    ) -> None:
        self.cfg = cfg
        self._engine_factory = engine_factory
        self._dataset_factory = dataset_factory
        self._engine: PickerEngine | None = None
        self._lock = threading.Lock()

    @property
    def runs_dir(self) -> Path:
        return self.cfg.picker.output_dir

    def engine(self) -> PickerEngine:
        if self._engine is None:
            self._engine = self._engine_factory()
        return self._engine

    def pick_folder(
        self,
        input_dir: Path,
        *,
        budget_ms: float | None,
        scenario: str = "any",
        transcripts: Mapping[str, str] | None = None,
        progress: Progress | None = None,
    ) -> SavedRun:
        if scenario not in SCENARIOS:
            raise InputError(f"scenario must be one of {SCENARIOS}")
        if budget_ms is not None and budget_ms <= 0:
            budget_ms = None
        dataset = self._dataset_factory(input_dir, transcripts or {})
        dataset.prepare()  # validate the input before loading any model
        with self._lock:  # one run at a time; models are not shared across threads
            run = self.engine().run(
                dataset, budget_ms=budget_ms, scenario=scenario, progress=progress
            )
            folder = write_run(run, self.runs_dir)
        log.info("pick written", extra={"run": run.run_id, "folder": str(folder)})
        return self.load(run.run_id)

    def pick_uploads(
        self,
        files: Sequence[Path],
        *,
        budget_ms: float | None,
        scenario: str = "any",
        transcripts: Mapping[str, str] | None = None,
        progress: Progress | None = None,
    ) -> SavedRun:
        audio = [Path(f) for f in files if Path(f).suffix.lower() in AUDIO_SUFFIXES]
        if not audio:
            raise InputError("upload at least one audio file (.wav, .flac, .ogg or .mp3)")
        staging = self.runs_dir / "_uploads" / uuid.uuid4().hex
        staging.mkdir(parents=True)
        for f in files:  # sidecars (.txt, .segments.json, .labels.txt) travel with the audio
            shutil.copy2(f, staging / Path(f).name)
        return self.pick_folder(
            staging,
            budget_ms=budget_ms,
            scenario=scenario,
            transcripts=transcripts,
            progress=progress,
        )

    def list_runs(self) -> list[str]:
        if not self.runs_dir.exists():
            return []
        return sorted(
            (p.name for p in self.runs_dir.iterdir() if (p / "run.json").exists()), reverse=True
        )

    def load(self, run_id: str) -> SavedRun:
        folder = self.runs_dir / run_id
        if Path(run_id).name != run_id or not (folder / "run.json").exists():
            raise InputError(f"no saved run named {run_id!r}")
        meta = json.loads((folder / "run.json").read_text(encoding="utf-8"))
        with (folder / "summary.csv").open(encoding="utf-8") as handle:
            summary = list(csv.DictReader(handle))
        return SavedRun(folder, meta, summary)
