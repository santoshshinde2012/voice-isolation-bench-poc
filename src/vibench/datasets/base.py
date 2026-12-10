"""Dataset interface."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol, runtime_checkable

from vibench.audio import Segment
from vibench.registry import Registry


@dataclass(frozen=True)
class Utterance:
    """One benchmark item.

    ``audio_path`` is the noisy input. ``clean_path`` is set only for the controlled set and
    enables reference-based metrics (STOI, SI-SDR).
    """

    key: str
    dataset: str
    condition: str
    audio_path: Path
    reference_text: str
    segments: tuple[Segment, ...] = ()
    clean_path: Path | None = None
    meta: dict[str, str] = field(default_factory=dict)


@runtime_checkable
class Dataset(Protocol):
    name: str

    def prepare(self) -> None:
        """Download or build whatever is needed. Must be idempotent."""

    def items(self) -> Iterator[Utterance]:
        """Yield the prepared utterances in a deterministic order."""


DATASETS: Registry[Dataset] = Registry("dataset")
