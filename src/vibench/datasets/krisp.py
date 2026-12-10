"""Krisp Voice Isolation benchmark recordings (CC BY-NC 4.0).

The audio is downloaded to the user's machine on demand and is never committed or
redistributed by this project.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from vibench.audio import Segment
from vibench.config import DownloadConfig, KrispConfig
from vibench.datasets.base import DATASETS, Utterance
from vibench.download import with_retries

log = logging.getLogger(__name__)


def parse_segments(raw: list[dict[str, Any]] | None) -> tuple[Segment, ...]:
    """Convert Krisp segment dicts to Segment objects, sorted by start time."""
    if not raw:
        return ()
    segs = [Segment(float(s["start"]), float(s["end"]), str(s["label"])) for s in raw]
    return tuple(sorted(segs, key=lambda s: s.start))


def select_rows(rows: list[dict[str, Any]], count: int) -> list[dict[str, Any]]:
    """Deterministic subset: the first ``count`` rows ordered by file id."""
    return sorted(rows, key=lambda r: str(r["id"]))[:count]


class KrispDataset:
    name = "krisp"

    def __init__(self, cfg: KrispConfig, download: DownloadConfig, data_dir: Path) -> None:
        self._cfg = cfg
        self._dl = download
        self._root = data_dir / "krisp"

    def _hf_download(self, repo_id: str, filename: str) -> Path:
        from huggingface_hub import hf_hub_download

        def _get() -> Path:
            return Path(
                hf_hub_download(
                    repo_id=repo_id,
                    filename=filename,
                    repo_type="dataset",
                    local_dir=str(self._root / repo_id.split("/")[-1]),
                )
            )

        return with_retries(_get, self._dl, f"{repo_id}/{filename}")

    def _rows(self, scenario: str) -> list[dict[str, Any]]:
        meta = self._hf_download(self._cfg.repo_id, f"{scenario}/metadata.jsonl")
        rows = [json.loads(line) for line in meta.read_text().splitlines() if line.strip()]
        return select_rows(rows, self._cfg.files_per_scenario)

    def reference_path(self, scenario: str, model: str, file_name: str) -> Path:
        return (
            self._root / self._cfg.processed_repo_id.split("/")[-1] / scenario / model / file_name
        )

    def prepare(self) -> None:
        for scenario in self._cfg.scenarios:
            for row in self._rows(scenario):
                self._hf_download(self._cfg.repo_id, f"{scenario}/{row['file_name']}")
                for model in self._cfg.reference_models:
                    self._hf_download(
                        self._cfg.processed_repo_id, f"{scenario}/{model}/{row['file_name']}"
                    )
            log.info("krisp scenario ready", extra={"scenario": scenario})

    def items(self) -> Iterator[Utterance]:
        for scenario in self._cfg.scenarios:
            for row in self._rows(scenario):
                path = self._root / self._cfg.repo_id.split("/")[-1] / scenario / row["file_name"]
                meta = {"scenario": scenario, "file_name": str(row["file_name"])}
                for model in self._cfg.reference_models:
                    ref = self.reference_path(scenario, model, str(row["file_name"]))
                    meta[f"ref:{model}"] = str(ref)
                yield Utterance(
                    key=f"{scenario}/{row['id']}",
                    dataset=self.name,
                    condition=scenario,
                    audio_path=path,
                    reference_text=str(row["full_transcript"]),
                    segments=parse_segments(row.get("segments")),
                    meta=meta,
                )


@DATASETS.register("krisp")
def _factory(**kwargs: Any) -> KrispDataset:
    return KrispDataset(**kwargs)
