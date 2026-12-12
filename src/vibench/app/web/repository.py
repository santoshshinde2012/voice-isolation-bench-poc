"""Run storage. Saved picker folders and the shipped static demo share one protocol."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Protocol
from unicodedata import category
from urllib.parse import quote

from vibench.app.web.errors import RunNotFoundError
from vibench.app.web.models import RunDocument, RunSummary, summary_from_document
from vibench.app.web.presenter import present_run
from vibench.datasets.user_folder import InputError
from vibench.picker.service import PickerService

_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,80}$")


class RunStore(Protocol):
    """Read-only access to run documents and their files."""

    def list_summaries(self) -> list[RunSummary]: ...

    def get(self, run_id: str) -> RunDocument: ...

    def audio_path(self, run_id: str, stem: str, option: str) -> Path: ...

    def download_path(self, run_id: str, name: str) -> Path: ...


class ApiLinks:
    """Audio and download URLs on the live API."""

    def __init__(self, run_id: str) -> None:
        self._run_id = run_id

    def audio(self, stem: str, option: str) -> str:
        return f"/api/runs/{self._run_id}/audio/{quote(stem, safe='')}/{option}"

    def download(self, name: str) -> str:
        return f"/api/runs/{self._run_id}/downloads/{name}"


def _token(value: str) -> str:
    if not _TOKEN.fullmatch(value):
        raise RunNotFoundError(value)
    return value


def _audio_stem(value: str) -> None:
    if (
        value in {"", ".", ".."}
        or "/" in value
        or "\\" in value
        or any(category(char) == "Cc" for char in value)
    ):
        raise RunNotFoundError(value)


def _inside(path: Path, root: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise RunNotFoundError(path.name)
    return resolved


class SavedRunStore:
    """Adapter from :class:`PickerService` saved runs to :class:`RunDocument`."""

    def __init__(self, service: PickerService) -> None:
        self._service = service

    def list_summaries(self) -> list[RunSummary]:
        summaries: list[RunSummary] = []
        for run_id in self._service.list_runs():
            try:
                summaries.append(summary_from_document(self.get(run_id)))
            except RunNotFoundError:
                continue
        return summaries

    def get(self, run_id: str) -> RunDocument:
        _token(run_id)
        try:
            saved = self._service.load(run_id)
        except InputError as exc:
            raise RunNotFoundError(run_id) from exc
        return present_run(saved, ApiLinks(run_id))

    def audio_path(self, run_id: str, stem: str, option: str) -> Path:
        _token(run_id)
        _audio_stem(stem)
        _token(option)
        try:
            saved = self._service.load(run_id)
        except InputError as exc:
            raise RunNotFoundError(run_id) from exc
        path = saved.audio_for(stem).get(option)
        if path is None or not path.is_file():
            raise RunNotFoundError(option)
        return _inside(path, saved.folder)

    def download_path(self, run_id: str, name: str) -> Path:
        _token(run_id)
        _token(name)
        try:
            saved = self._service.load(run_id)
        except InputError as exc:
            raise RunNotFoundError(run_id) from exc
        match = next((path for path in saved.downloads() if path.name == name), None)
        if match is None or not match.is_file():
            raise RunNotFoundError(name)
        return _inside(match, saved.folder)


class StaticDemoStore:
    """Shipped JSON under ``web/public/demo``. Hosting this folder needs no Python."""

    def __init__(self, root: Path) -> None:
        self._root = root

    def _ids(self) -> list[str]:
        index = self._root / "index.json"
        if not index.is_file():
            return []
        payload = json.loads(index.read_text(encoding="utf-8"))
        ids = payload.get("ids") if isinstance(payload, dict) else None
        if not isinstance(ids, list):
            return []
        return [str(item) for item in ids if isinstance(item, str) and _TOKEN.fullmatch(item)]

    def _document(self, run_id: str) -> RunDocument:
        if run_id not in self._ids():
            raise RunNotFoundError(run_id)
        path = _inside(self._root / "runs" / f"{run_id}.json", self._root)
        if not path.is_file():
            raise RunNotFoundError(run_id)
        return RunDocument.model_validate(json.loads(path.read_text(encoding="utf-8")))

    def list_summaries(self) -> list[RunSummary]:
        return [summary_from_document(self._document(run_id)) for run_id in self._ids()]

    def get(self, run_id: str) -> RunDocument:
        _token(run_id)
        return self._document(run_id)

    def audio_path(self, run_id: str, stem: str, option: str) -> Path:
        _token(run_id)
        _audio_stem(stem)
        _token(option)
        self._document(run_id)
        path = _inside(self._root / "audio" / stem / f"{option}.wav", self._root)
        if not path.is_file():
            raise RunNotFoundError(option)
        return path

    def download_path(self, run_id: str, name: str) -> Path:
        _token(run_id)
        _token(name)
        document = self._document(run_id)
        known = {item.name for item in document.downloads}
        if name not in known:
            raise RunNotFoundError(name)
        path = _inside(self._root / "files" / name, self._root)
        if not path.is_file():
            raise RunNotFoundError(name)
        return path


class CompositeRunStore:
    """Saved runs first, then the static demo, so a real run id wins on a clash."""

    def __init__(self, primary: RunStore, fallback: RunStore) -> None:
        self._primary = primary
        self._fallback = fallback

    def list_summaries(self) -> list[RunSummary]:
        seen: set[str] = set()
        out: list[RunSummary] = []
        for store in (self._primary, self._fallback):
            for item in store.list_summaries():
                if item.id in seen:
                    continue
                seen.add(item.id)
                out.append(item)
        return out

    def get(self, run_id: str) -> RunDocument:
        try:
            return self._primary.get(run_id)
        except RunNotFoundError:
            return self._fallback.get(run_id)

    def audio_path(self, run_id: str, stem: str, option: str) -> Path:
        try:
            return self._primary.audio_path(run_id, stem, option)
        except RunNotFoundError:
            return self._fallback.audio_path(run_id, stem, option)

    def download_path(self, run_id: str, name: str) -> Path:
        try:
            return self._primary.download_path(run_id, name)
        except RunNotFoundError:
            return self._fallback.download_path(run_id, name)
