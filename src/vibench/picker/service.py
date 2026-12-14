"""Use-case layer shared by the CLI and the web app: run a pick and load saved runs."""

from __future__ import annotations

import csv
import json
import logging
import math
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
from vibench.picker.engine import PickerEngine, PickRequest, Progress
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker.exporters import EXPORTERS, exporter_for
from vibench.picker.report import write_run
from vibench.picker_config import SCENARIOS, DemoPreset

log = logging.getLogger(__name__)

EngineFactory = Callable[[], PickerEngine]
DatasetFactory = Callable[[Path, Mapping[str, str]], Dataset]
#: Builds a demo folder when it is missing and returns its path.
DemoFactory = Callable[[DemoPreset], Path]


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


def make_request(
    budget_ms: float | None,
    scenario: str = "any",
    telephony_check: bool = False,
    monthly_hours: float | None = None,
    compliance: Sequence[str] = (),
    network: str = "",
    *,
    include_krisp: bool = True,
) -> PickRequest:
    """Validate user input into a :class:`PickRequest` (0 or less means 'not set')."""
    if scenario not in SCENARIOS:
        raise InputError(f"scenario must be one of {SCENARIOS}")
    if budget_ms is not None and not math.isfinite(budget_ms):
        raise InputError("latency budget must be finite")
    if monthly_hours is not None and not math.isfinite(monthly_hours):
        raise InputError("monthly hours must be finite")
    if monthly_hours is not None and monthly_hours < 0:
        raise InputError("monthly hours cannot be negative")
    unknown = sorted(set(compliance) - set(REQUIREMENTS))
    if unknown:
        raise InputError(
            f"unknown compliance requirements {unknown}; known: {sorted(REQUIREMENTS)}"
        )
    return PickRequest(
        budget_ms=budget_ms if budget_ms and budget_ms > 0 else None,
        scenario=scenario,
        telephony_check=bool(telephony_check),
        monthly_hours=float(monthly_hours or 0.0),
        compliance=tuple(dict.fromkeys(compliance)),
        network=network or "",
        include_krisp=include_krisp,
    )


@dataclass(frozen=True)
class SavedRun:
    folder: Path
    meta: dict[str, Any]
    summary: list[dict[str, str]]

    @property
    def exports(self) -> dict[str, str]:
        """Exported pipeline configs by exporter name (runs saved by older versions kept
        only YAML and Python)."""
        saved = self.meta.get("exports")
        if isinstance(saved, dict):
            return {str(k): str(v) for k, v in saved.items()}
        legacy = {"yaml": self.meta.get("plan_yaml"), "python": self.meta.get("plan_python")}
        return {k: str(v) for k, v in legacy.items() if v}

    @property
    def report_path(self) -> Path:
        return self.folder / "report.md"

    @property
    def chart_path(self) -> Path | None:
        name = self.meta.get("chart")
        return self.folder / name if name else None

    @property
    def budget_ms(self) -> float:
        """Budget for the form: the saved value, or 0 when the run had none."""
        value = self.meta.get("budget_ms")
        return float(value) if value else 0.0

    def downloads(self) -> list[Path]:
        names = (
            "report.md",
            "summary.csv",
            "per_file.csv",
            "telephony_summary.csv",
            "vad_sweep.csv",
            "costs.csv",
            "enterprise_latency.csv",
            "enterprise_capacity.csv",
            "enterprise_compliance.csv",
            *(e.filename for e in EXPORTERS.values()),
            "tradeoff.png",
            "enterprise.png",
        )
        return [self.folder / n for n in names if (self.folder / n).exists()]

    def audio_for(self, stem: str) -> dict[str, Path]:
        return {k: self.folder / v for k, v in self.meta.get("audio", {}).get(stem, {}).items()}


class PickerService:
    def __init__(
        self,
        cfg: BenchConfig,
        engine_factory: EngineFactory,
        dataset_factory: DatasetFactory,
        demo_factory: DemoFactory | None = None,
    ) -> None:
        self.cfg = cfg
        self._engine_factory = engine_factory
        self._dataset_factory = dataset_factory
        self._demo_factory = demo_factory
        self._engine: PickerEngine | None = None
        self._lock = threading.Lock()

    @property
    def runs_dir(self) -> Path:
        return self.cfg.picker.output_dir

    @property
    def presets(self) -> dict[str, DemoPreset]:
        return dict(self.cfg.picker.demo_presets)

    def engine(self) -> PickerEngine:
        if self._engine is None:
            self._engine = self._engine_factory()
        return self._engine

    def pick_folder(
        self,
        input_dir: Path,
        request: PickRequest,
        *,
        transcripts: Mapping[str, str] | None = None,
        progress: Progress | None = None,
    ) -> SavedRun:
        profiles = self.cfg.picker.enterprise.networks
        if request.network and request.network not in profiles:
            raise InputError(
                f"unknown network profile {request.network!r}; known: {sorted(profiles)}"
            )
        dataset = self._dataset_factory(input_dir, transcripts or {})
        dataset.prepare()  # validate the input before loading any model
        with self._lock:  # one run at a time; models are not shared across threads
            run = self.engine().run(dataset, request, progress=progress)
            folder = write_run(run, self.runs_dir)
        log.info("pick written", extra={"run": run.run_id, "folder": str(folder)})
        return self.load(run.run_id)

    def pick_uploads(
        self,
        files: Sequence[Path],
        request: PickRequest,
        *,
        transcripts: Mapping[str, str] | None = None,
        progress: Progress | None = None,
    ) -> SavedRun:
        audio = [Path(f) for f in files if Path(f).suffix.lower() in AUDIO_SUFFIXES]
        if not audio:
            raise InputError("upload at least one audio file (.wav, .flac, .ogg or .mp3)")
        staging = self.runs_dir / "_uploads" / uuid.uuid4().hex
        staging.mkdir(parents=True)
        try:
            for f in files:  # sidecars (.txt, .segments.json, .labels.txt) travel with audio
                dest = staging / Path(f).name
                if dest.exists():
                    raise InputError(f"More than one uploaded file is named {dest.name!r}.")
                shutil.copy2(f, dest)
            return self.pick_folder(staging, request, transcripts=transcripts, progress=progress)
        finally:
            shutil.rmtree(staging, ignore_errors=True)

    def pick_preset(
        self, name: str, *, progress: Progress | None = None, include_krisp: bool = True
    ) -> SavedRun:
        preset = self.presets.get(name)
        if preset is None:
            raise InputError(f"unknown demo preset {name!r}; known: {sorted(self.presets)}")
        if self._demo_factory is None:
            raise InputError("demo presets are not configured")
        if progress:
            progress(0.0, f"preparing {preset.label}")
        folder = self._demo_factory(preset)
        request = make_request(
            preset.budget_ms,
            preset.scenario,
            preset.telephony_check,
            include_krisp=include_krisp,
        )
        return self.pick_folder(folder, request, progress=progress)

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

    def export_config(self, run: SavedRun, path: Path) -> Path:
        """Write the run's pipeline config in the format the file name asks for (see
        ``vibench.picker.exporters``)."""
        exporter = exporter_for(path)
        if exporter is None:
            known = ", ".join(e.filename for e in EXPORTERS.values())
            raise InputError(f"--export-config must end in .yaml, .yml, .json or .py ({known})")
        text = run.exports.get(exporter.name, "")
        if not run.meta.get("plan") or not text:
            raise InputError("this run has no pipeline plan")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path
