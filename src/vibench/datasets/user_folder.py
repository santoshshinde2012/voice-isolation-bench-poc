"""A folder of a team's own recordings, with optional sidecar files.

For ``call1.wav`` the dataset looks for:

- ``call1.txt``: reference transcript (optional).
- ``call1.segments.json``: ``[{"start": 0.0, "end": 3.2, "label": "primary"}, ...]`` with the
  Krisp labels primary, mix, secondary, noise (optional).
- ``call1.labels.txt``: the same labels exported from Audacity (start, end, label per line).

Transcripts pasted in the UI override sidecars. Files that match a local Krisp benchmark
recording get its transcript and labels when they have none.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from vibench.audio import Segment
from vibench.datasets.base import DATASETS, Utterance
from vibench.datasets.krisp import parse_segments
from vibench.datasets.krisp_index import NullIndex, RecordingIndex

log = logging.getLogger(__name__)

AUDIO_SUFFIXES = (".wav", ".flac", ".ogg", ".mp3")
LABELS = ("primary", "mix", "secondary", "noise")


class InputError(ValueError):
    """The input folder or a sidecar file is not usable."""


def parse_audacity_labels(text: str) -> tuple[Segment, ...]:
    segments: list[Segment] = []
    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("\\"):
            continue  # Audacity writes frequency rows starting with a backslash
        parts = line.split("\t") if "\t" in line else line.split()
        if len(parts) < 3:
            raise InputError(f"label line {n} needs start, end and label: {line!r}")
        label = parts[2].strip().lower()
        if label not in LABELS:
            raise InputError(f"label line {n}: unknown label {label!r}; use one of {LABELS}")
        segments.append(Segment(float(parts[0]), float(parts[1]), label))
    return tuple(sorted(segments, key=lambda s: s.start))


def _read_segments(audio: Path) -> tuple[tuple[Segment, ...], str]:
    js = audio.with_suffix(".segments.json")
    if js.exists():
        try:
            raw: Any = json.loads(js.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise InputError(f"{js.name} is not valid JSON: {exc}") from None
        segs = parse_segments(raw)
        bad = sorted({s.label for s in segs} - set(LABELS))
        if bad:
            raise InputError(f"{js.name}: unknown labels {bad}; use one of {LABELS}")
        return segs, "segments_json"
    labels = audio.with_suffix(".labels.txt")
    if labels.exists():
        return parse_audacity_labels(labels.read_text(encoding="utf-8")), "audacity_labels"
    return (), "none"


class UserFolderDataset:
    name = "user_folder"

    def __init__(
        self,
        input_dir: Path,
        index: RecordingIndex | None = None,
        transcripts: Mapping[str, str] | None = None,
        max_files: int = 20,
    ) -> None:
        self._dir = input_dir
        self._index = index or NullIndex()
        self._pasted = {k: v for k, v in (transcripts or {}).items() if v.strip()}
        self._max = max_files

    def prepare(self) -> None:
        if not self._dir.is_dir():
            raise InputError(f"input folder not found: {self._dir}")

    def audio_files(self) -> list[Path]:
        self.prepare()
        files = sorted(
            p for p in self._dir.iterdir() if p.suffix.lower() in AUDIO_SUFFIXES and p.is_file()
        )
        if not files:
            raise InputError(f"no audio files ({', '.join(AUDIO_SUFFIXES)}) in {self._dir}")
        if len(files) > self._max:
            log.warning("too many files; using the first ones", extra={"max_files": self._max})
        return files[: self._max]

    def items(self) -> Iterator[Utterance]:
        for audio in self.audio_files():
            segments, seg_source = _read_segments(audio)
            ref_text, ref_source = "", "none"
            sidecar = audio.with_suffix(".txt")
            if audio.name in self._pasted or audio.stem in self._pasted:
                ref_text = self._pasted.get(audio.name) or self._pasted[audio.stem]
                ref_source = "pasted"
            elif sidecar.exists() and sidecar.read_text(encoding="utf-8").strip():
                ref_text, ref_source = sidecar.read_text(encoding="utf-8").strip(), "sidecar"
            meta: dict[str, str] = {"file_name": audio.name}
            known = self._index.lookup(audio)
            condition = "user"
            if known is not None:
                condition = known.scenario
                meta["krisp_match"] = f"{known.scenario}/{known.file_id}"
                for model, path in known.processed.items():
                    meta[f"ref:{model}"] = str(path)
                if ref_source == "none" and known.reference_text:
                    ref_text, ref_source = known.reference_text, "krisp_metadata"
                if seg_source == "none" and known.segments:
                    segments, seg_source = known.segments, "krisp_metadata"
            meta["reference_source"] = ref_source
            meta["segments_source"] = seg_source
            yield Utterance(
                key=audio.stem,
                dataset=self.name,
                condition=condition,
                audio_path=audio,
                reference_text=ref_text,
                segments=segments,
                meta=meta,
            )


@DATASETS.register("user_folder")
def _factory(**kwargs: Any) -> UserFolderDataset:
    return UserFolderDataset(**kwargs)
