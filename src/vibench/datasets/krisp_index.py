"""Recognize files from the Krisp benchmark set by content hash.

When a user uploads a file that is byte-identical to a local Krisp recording, its reference
transcript, segment labels and Krisp's published processed output can be used. Nothing is
downloaded here; only files the user already fetched with ``vibench prepare`` are indexed.
"""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from vibench.audio import Segment
from vibench.datasets.krisp import parse_segments

log = logging.getLogger(__name__)


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


@dataclass(frozen=True)
class KnownRecording:
    scenario: str
    file_id: str
    reference_text: str
    segments: tuple[Segment, ...]
    processed: dict[str, Path]


class RecordingIndex(Protocol):
    def lookup(self, path: Path) -> KnownRecording | None: ...


class NullIndex:
    def lookup(self, path: Path) -> KnownRecording | None:
        return None


class KrispLocalIndex:
    """Index of locally downloaded Krisp recordings, built lazily on first lookup."""

    def __init__(self, raw_root: Path, processed_root: Path, models: tuple[str, ...]) -> None:
        self._raw = raw_root
        self._processed = processed_root
        self._models = models
        self._by_hash: dict[str, KnownRecording] | None = None

    def _build(self) -> dict[str, KnownRecording]:
        out: dict[str, KnownRecording] = {}
        if not self._raw.exists():
            return out
        for meta in sorted(self._raw.glob("*/metadata.jsonl")):
            scenario = meta.parent.name
            for line in meta.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                row = json.loads(line)
                audio = meta.parent / str(row["file_name"])
                if not audio.exists():
                    continue
                processed = {
                    m: self._processed / scenario / m / str(row["file_name"]) for m in self._models
                }
                out[file_sha256(audio)] = KnownRecording(
                    scenario=scenario,
                    file_id=str(row["id"]),
                    reference_text=str(row.get("full_transcript", "")),
                    segments=parse_segments(row.get("segments")),
                    processed={m: p for m, p in processed.items() if p.exists()},
                )
        log.info("krisp index built", extra={"files": len(out)})
        return out

    def lookup(self, path: Path) -> KnownRecording | None:
        if self._by_hash is None:
            self._by_hash = self._build()
        return self._by_hash.get(file_sha256(path))
