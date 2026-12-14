"""A saved recording's filename must survive the browser URL round trip."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NoReturn

import pytest
from starlette.testclient import TestClient

from vibench.app.web.errors import RunNotFoundError
from vibench.app.web.http import create_service_app
from vibench.app.web.paths import demo_dir
from vibench.app.web.repository import SavedRunStore
from vibench.config import BenchConfig
from vibench.picker.service import PickerService


def _unexpected_factory(*_args: object) -> NoReturn:
    raise AssertionError("Serving saved audio must not initialize scoring")


def test_demo_links_work_before_building_the_frontend(tmp_path: Path) -> None:
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp_path / "runs"
    service = PickerService(cfg, _unexpected_factory, _unexpected_factory)
    demo = demo_dir()
    fixture = demo / "runs" / "enterprise-demo.json"
    original = fixture.read_bytes()
    static = json.loads(original)
    with TestClient(create_service_app(service, dist=tmp_path / "absent")) as client:
        live = client.get("/api/runs/enterprise-demo").json()

        def assets(run):
            return [
                p for recording in run["listen"] for p in recording["players"] if p["url"]
            ] + run["downloads"]

        for player, bundled in zip(assets(live), assets(static), strict=True):
            assert bundled["url"].startswith("/demo/")
            response = client.get(player["url"])
            assert response.status_code == 200
            assert response.content == (demo / bundled["url"].removeprefix("/demo/")).read_bytes()
    assert fixture.read_bytes() == original


def _saved_audio(
    tmp_path: Path, stem: str, relative_audio_path: Path, content: bytes
) -> PickerService:
    folder = tmp_path / "r1"
    folder.mkdir()
    audio_path = folder / relative_audio_path
    audio_path.parent.mkdir(parents=True, exist_ok=True)
    audio_path.write_bytes(content)
    (folder / "run.json").write_text(
        json.dumps(
            {
                "run_id": "r1",
                "options": {"raw": "Raw"},
                "audio": {stem: {"raw": str(relative_audio_path)}},
            }
        ),
        encoding="utf-8",
    )
    (folder / "summary.csv").write_text("option\n", encoding="utf-8")
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp_path
    return PickerService(cfg, _unexpected_factory, _unexpected_factory)


def test_saved_recording_url_round_trips_spaces_unicode_and_url_delimiters(tmp_path: Path) -> None:
    stem = "Llamada café 01 #50%?"
    clip = b"saved audio fixture"
    service = _saved_audio(tmp_path, stem, Path("audio") / stem / "raw.wav", clip)
    client = TestClient(create_service_app(service, dist=tmp_path, demo=tmp_path))
    result = client.get("/api/runs/r1")
    assert result.status_code == 200
    recording = result.json()["listen"][0]
    assert recording["stem"] == stem
    url = recording["players"][0]["url"]
    assert url == "/api/runs/r1/audio/Llamada%20caf%C3%A9%2001%20%2350%25%3F/raw"
    audio = client.get(url)
    assert audio.status_code == 200
    assert audio.headers["content-type"] == "audio/wav"
    assert audio.content == clip


@pytest.mark.parametrize("stem", ["", ".", "..", "../audio", "dir\\audio", "\x00clip", "a\nb"])
def test_audio_path_rejects_unsafe_stems_even_if_present_in_metadata(
    tmp_path: Path, stem: str
) -> None:
    service = _saved_audio(tmp_path, stem, Path("audio") / "raw.wav", b"fixture")
    with pytest.raises(RunNotFoundError):
        SavedRunStore(service).audio_path("r1", stem, "raw")


def test_audio_path_rejects_saved_metadata_that_escapes_the_run_folder(tmp_path: Path) -> None:
    stem = "Valid recording name"
    service = _saved_audio(tmp_path, stem, Path("..") / "outside.wav", b"outside")
    with pytest.raises(RunNotFoundError):
        SavedRunStore(service).audio_path("r1", stem, "raw")
