"""A damaged run should leave healthy saved runs and the bundled demo usable."""

from __future__ import annotations

import json
from pathlib import Path
from typing import NoReturn

import pytest
from starlette.testclient import TestClient

from vibench.app.web.http import create_service_app
from vibench.app.web.paths import demo_dir
from vibench.config import BenchConfig
from vibench.picker.service import PickerService


def _unexpected_factory(*_args: object) -> NoReturn:
    raise AssertionError("Reading the library must not load a model")


def _client(tmp_path: Path, demo: Path) -> TestClient:
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp_path
    service = PickerService(cfg, _unexpected_factory, _unexpected_factory)
    folder = tmp_path / "good"
    folder.mkdir()
    (folder / "run.json").write_text('{"run_id":"good"}', encoding="utf-8")
    (folder / "summary.csv").write_text("option\n", encoding="utf-8")
    return TestClient(create_service_app(service, dist=tmp_path, demo=demo))


@pytest.mark.parametrize(
    ("metadata", "missing_summary"),
    [
        ('{"run_id":', False),
        ("[]", False),
        ('{"run_id":"broken","budget_ms":"NaN"}', False),
        ('{"run_id":"broken","plan":{"isolation":{}}}', False),
        ('{"run_id":"broken"}', True),
    ],
)
def test_saved_run_damage_is_isolated(tmp_path, metadata, missing_summary):
    broken = tmp_path / "broken"
    broken.mkdir()
    (broken / "run.json").write_text(metadata, encoding="utf-8")
    if not missing_summary:
        (broken / "summary.csv").write_text("option\n", encoding="utf-8")
    with _client(tmp_path, demo_dir()) as client:
        listed = client.get("/api/runs").json()
        assert [row["id"] for row in listed] == ["good", "enterprise-demo"]
        assert client.get("/api/runs/good").status_code == 200
        response = client.get("/api/runs/broken")
        assert response.status_code == 422
        assert "unreadable" in response.json()["error"]
        assert str(tmp_path) not in response.text
    assert (broken / "run.json").read_text(encoding="utf-8") == metadata


def test_invalid_demo_bundle_leaves_saved_runs_accessible(tmp_path):
    demo = tmp_path / "demo"
    (demo / "runs").mkdir(parents=True)
    index = demo / "index.json"
    index.write_text(json.dumps({"ids": ["missing", "broken"]}), encoding="utf-8")
    (demo / "runs" / "broken.json").write_text("{}", encoding="utf-8")
    with _client(tmp_path, demo) as client:
        assert [row["id"] for row in client.get("/api/runs").json()] == ["good"]
        index.write_text("{", encoding="utf-8")
        assert [row["id"] for row in client.get("/api/runs").json()] == ["good"]
