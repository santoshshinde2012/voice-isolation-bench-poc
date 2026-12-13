"""End to end over real HTTP: the shipped server on a real socket, no fakes, no network access.

It starts the real composition root (create_service_app) with uvicorn on an ephemeral
loopback port and walks the user's path: health, catalog, saved runs, listening audio, report
downloads, the three demo calls with their notes, the cross-site guard and the zero-audio rule.
"""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NoReturn

import httpx
import pytest
import uvicorn

from vibench.app.web.http import create_service_app
from vibench.calls.demo import DEMO_ROUTES, SCRIPTS
from vibench.config import BenchConfig
from vibench.picker.service import PickerService

EVIL = {"origin": "https://example.invalid"}


def _unexpected_factory(*_args: object) -> NoReturn:
    raise AssertionError("Reading saved results and demo calls must not load a scoring model")


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@pytest.fixture
def server(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[str]:
    calls_dir = tmp_path / "calls"
    calls_dir.mkdir()
    monkeypatch.setenv("VIBENCH_CALLS_DB", str(calls_dir / "calls.sqlite3"))
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp_path / "runs"
    service = PickerService(cfg, _unexpected_factory, _unexpected_factory)
    service.runs_dir.mkdir()
    port = _free_port()
    config = uvicorn.Config(
        create_service_app(service, dist=None), host="127.0.0.1", port=port, log_level="warning"
    )
    instance = uvicorn.Server(config)
    thread = threading.Thread(target=instance.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 15
    while not instance.started and time.monotonic() < deadline:
        time.sleep(0.05)
    assert instance.started, "the server did not start"
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        instance.should_exit = True
        thread.join(timeout=10)


def test_saved_benchmark_catalog_and_downloads_over_http(server: str) -> None:
    with httpx.Client(base_url=server, timeout=20) as client:
        assert client.get("/api/health").json() == {"ok": True, "mode": "live"}
        catalog = client.get("/api/catalog").json()
        assert catalog["presets"] and catalog["scenarios"]
        runs = client.get("/api/runs").json()
        assert "enterprise-demo" in [run["id"] for run in runs]
        run = client.get("/api/runs/enterprise-demo").json()
        assert run["hero"]["label"] == "Krisp Voice Isolation"
        player = run["listen"][0]["players"][0]
        audio = client.get(player["url"])
        assert audio.status_code == 200 and audio.content[:4] == b"RIFF"
        report = client.get("/api/runs/enterprise-demo/downloads/report.md")
        assert report.status_code == 200 and report.text.lstrip().startswith("#")
        assert client.get("/api/runs/missing").status_code == 404
        assert client.get("/api/runs/enterprise-demo/audio/..%2F..%2Fetc/passwd").status_code == 404


@pytest.mark.parametrize("mode", DEMO_ROUTES)
def test_demo_call_on_each_route_saves_text_notes_only(
    server: str, mode: str, tmp_path: Path
) -> None:
    with httpx.Client(base_url=server, timeout=20) as client:
        routes = {route["mode"]: route for route in client.get("/api/demo-calls").json()["routes"]}
        assert list(routes) == list(DEMO_ROUTES)
        started = client.post("/api/demo-calls", json={"mode": mode})
        assert started.status_code == 201
        call_id = started.json()["id"]
        for index in range(len(routes[mode]["turns"])):
            assert client.post(f"/api/demo-calls/{call_id}/turns/{index}").status_code == 204
        assert client.post(f"/api/demo-calls/{call_id}/end").status_code == 200
        call = client.get(f"/api/calls/{call_id}").json()
        assert call["status"] == "complete"
        assert [turn["text"] for turn in call["transcript"]] == [
            turn.text for turn in SCRIPTS[mode]
        ]
        assert call["summary"]["actions"]
        notes = client.get(f"/api/calls/{call_id}/notes.md")
        assert notes.status_code == 200 and "## Action items" in notes.text
        assert call_id in [item["id"] for item in client.get("/api/calls").json()["calls"]]
    for suffix in ("wav", "flac", "mp3", "ogg"):
        assert not list(tmp_path.rglob(f"*.{suffix}")), "a call must never write audio to disk"


def test_routes_differ_the_way_the_benchmark_predicts(server: str) -> None:
    with httpx.Client(base_url=server, timeout=20) as client:
        metrics = {
            route["mode"]: route["metrics"]
            for route in client.get("/api/demo-calls").json()["routes"]
        }
    assert metrics["raw"]["falseBargeIns"] > metrics["split"]["falseBargeIns"] == 0
    assert metrics["raw"]["bystanderWords"] > metrics["split"]["bystanderWords"]
    assert metrics["isolated"]["clippedWords"] > metrics["split"]["clippedWords"] == 0


def test_cross_site_requests_cannot_start_runs_or_demo_calls(server: str, tmp_path: Path) -> None:
    files = {"files": ("call.wav", b"sample audio", "audio/wav")}
    with httpx.Client(base_url=server, timeout=20) as client:
        assert client.post("/api/runs", files=files, headers=EVIL).status_code == 403
        assert client.post("/api/presets/mixed?krisp=live", headers=EVIL).status_code == 403
        assert client.post("/api/demo-calls", json={"mode": "raw"}, headers=EVIL).status_code == 403
        assert client.get("/api/calls").json()["calls"] == []
    assert not list(tmp_path.rglob("*.wav"))
