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
import math
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any
from unicodedata import category, normalize

import soundfile as sf

from vibench.audio import Segment
from vibench.datasets.base import DATASETS, Utterance
from vibench.datasets.krisp import parse_segments
from vibench.datasets.krisp_index import NullIndex, RecordingIndex

log = logging.getLogger(__name__)

AUDIO_SUFFIXES = (".wav", ".flac", ".ogg", ".mp3")
LABELS = ("primary", "mix", "secondary", "noise")


class InputError(ValueError):
    """The input folder or a sidecar file is not usable."""


def recording_id(path: Path) -> str:
    """Compare recording stems consistently across filesystems and upload paths."""
    if (
        not path.name
        or path.stem in {".", ".."}
        or "\\" in path.name
        or any(category(char) == "Cc" for char in path.name)
    ):
        raise InputError("Upload file names must be plain file names.")
    return normalize("NFC", path.stem).casefold()


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"Save {path.name} as UTF-8 text.") from None


def _validate_segment(segment: Segment, source: str) -> None:
    if segment.label not in LABELS:
        raise InputError(f"{source}: unknown label {segment.label!r}; use one of {LABELS}")
    if not (0 <= segment.start < segment.end and math.isfinite(segment.end)):
        raise InputError(f"{source}: times must be finite with 0 <= start < end.")


def parse_audacity_labels(text: str) -> tuple[Segment, ...]:
    segments: list[Segment] = []
    for n, line in enumerate(text.splitlines(), start=1):
        if not line.strip() or line.lstrip().startswith("\\"):
            continue  # Audacity writes frequency rows starting with a backslash
        parts = line.split("\t") if "\t" in line else line.split()
        if len(parts) < 3:
            raise InputError(f"label line {n} needs start, end and label: {line!r}")
        try:
            segment = Segment(float(parts[0]), float(parts[1]), parts[2].strip().lower())
        except ValueError:
            raise InputError(f"label line {n}: start and end must be numbers.") from None
        _validate_segment(segment, f"label line {n}")
        segments.append(segment)
    return tuple(sorted(segments, key=lambda s: s.start))


def _read_segments(audio: Path) -> tuple[tuple[Segment, ...], str]:
    js = audio.with_suffix(".segments.json")
    if js.exists():
        try:
            raw = json.loads(_read_text(js))
        except json.JSONDecodeError as exc:
            raise InputError(f"{js.name} is not valid JSON: {exc}") from None
        if not isinstance(raw, list):
            raise InputError(f"{js.name} must contain an array of speaker segments.")
        try:
            segs = parse_segments(raw)
        except (TypeError, KeyError, ValueError, OverflowError):
            raise InputError(f"{js.name}: each segment needs start, end and label.") from None
        for segment in segs:
            _validate_segment(segment, js.name)
        return segs, "segments_json"
    labels = audio.with_suffix(".labels.txt")
    if labels.exists():
        return parse_audacity_labels(_read_text(labels)), "audacity_labels"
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
        selected = files[: self._max]
        stems: set[str] = set()
        for path in selected:
            stem = recording_id(path)
            if stem in stems:
                raise InputError("Give each recording a unique name before its extension.")
            stems.add(stem)
            try:
                info = sf.info(str(path))
            except (sf.SoundFileError, OSError):
                raise InputError(f"Cannot read {path.name}. Check the audio format.") from None
            if not info.frames:
                raise InputError(f"{path.name} contains no audio.")
        return selected

    def items(self) -> Iterator[Utterance]:
        for audio in self.audio_files():
            segments, seg_source = _read_segments(audio)
            ref_text, ref_source = "", "none"
            sidecar = audio.with_suffix(".txt")
            if audio.name in self._pasted or audio.stem in self._pasted:
                ref_text = self._pasted.get(audio.name) or self._pasted[audio.stem]
                ref_source = "pasted"
            elif sidecar.exists() and (text := _read_text(sidecar).strip()):
                ref_text, ref_source = text, "sidecar"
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
