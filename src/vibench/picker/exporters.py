"""Pipeline config exporters. Add a format by registering one more ``ConfigExporter``; the
run folder, the saved run, the app's Integration tab and ``--export-config`` all use this
registry."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vibench.picker import frameworks, snippets
from vibench.picker.snippets import PipelinePlan


class ConfigExporter(Protocol):
    @property
    def name(self) -> str: ...

    @property
    def title(self) -> str:
        """Tab title in the app."""

    @property
    def filename(self) -> str:
        """File written in the run folder."""

    @property
    def language(self) -> str:
        """Code highlighting in the app."""

    def render(self, plan: PipelinePlan) -> str: ...


@dataclass(frozen=True)
class FunctionExporter:
    name: str
    title: str
    filename: str
    language: str
    fn: Callable[[PipelinePlan], str]

    def render(self, plan: PipelinePlan) -> str:
        return self.fn(plan)


EXPORTERS: dict[str, ConfigExporter] = {}


def register(exporter: ConfigExporter) -> ConfigExporter:
    if exporter.name in EXPORTERS:
        raise ValueError(f"exporter '{exporter.name}' is already registered")
    EXPORTERS[exporter.name] = exporter
    return exporter


def render_all(plan: PipelinePlan) -> dict[str, str]:
    return {name: e.render(plan) for name, e in EXPORTERS.items()}


def exporter_for(path: Path) -> ConfigExporter | None:
    """Pick an exporter from a target file name: an exact run-folder file name, then a
    framework name in the stem (``my_pipecat.py``), then the suffix."""
    name = path.name.lower()
    for e in EXPORTERS.values():
        if name == e.filename:
            return e
    for e in EXPORTERS.values():
        if e.name in path.stem.lower() and path.suffix.lower() == Path(e.filename).suffix:
            return e
    by_suffix = {".yaml": "yaml", ".yml": "yaml", ".json": "json", ".py": "python"}
    key = by_suffix.get(path.suffix.lower())
    return EXPORTERS.get(key) if key else None


register(FunctionExporter("yaml", "YAML", "pipeline.yaml", "yaml", snippets.to_yaml))
register(FunctionExporter("json", "JSON", "pipeline.json", "json", snippets.to_json))
register(
    FunctionExporter("python", "Python", "pipeline_example.py", "python", snippets.python_snippet)
)
register(
    FunctionExporter(
        "pipecat", "Pipecat", "pipecat_pipeline.py", "python", frameworks.pipecat_snippet
    )
)
register(
    FunctionExporter("livekit", "LiveKit", "livekit_agent.py", "python", frameworks.livekit_snippet)
)
