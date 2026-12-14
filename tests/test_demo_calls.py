"""Scripted demo call: real call store and notes path, no microphone, worker or provider."""

from __future__ import annotations

import pytest
from starlette.testclient import TestClient

from vibench.app.web.catalog import catalog_from_config
from vibench.app.web.http import create_app
from vibench.app.web.paths import demo_dir
from vibench.app.web.repository import StaticDemoStore
from vibench.calls.demo import (
    DEMO_ROUTES,
    SCRIPTS,
    DemoCallError,
    DemoCallService,
    offline_summary,
    route_metrics,
)
from vibench.calls.repository import SQLiteCallStore
from vibench.config import BenchConfig

LOCAL = {"base_url": "http://127.0.0.1", "client": ("127.0.0.1", 30000)}


def _app(tmp_path):
    store = SQLiteCallStore(tmp_path / "calls.db")
    return create_app(
        store=StaticDemoStore(demo_dir()),
        picker=None,
        catalog=catalog_from_config(BenchConfig()),
        dist=None,
        calls=store,
        demo_calls=DemoCallService(store),
    )


def test_routes_show_the_benchmark_trade_offs():
    raw, isolated, split = (route_metrics(mode) for mode in DEMO_ROUTES)
    assert raw.false_barge_ins == 2 and raw.bystander_words == 6 and raw.clipped_words == 0
    assert isolated.false_barge_ins == 0 and isolated.bystander_words == 0
    assert isolated.clipped_words == 2
    assert split.false_barge_ins == 0 and split.clipped_words == 0
    assert 0 < split.bystander_words < raw.bystander_words
    for script in SCRIPTS.values():
        assert script[0].speaker == "assistant" and script[-1].speaker == "assistant"
        assert all(turn.pause_ms > 0 for turn in script)
        for turn in script:
            assert turn.leaked in turn.text
            assert turn.bystander_words == len(turn.leaked.split())


@pytest.mark.parametrize("mode", DEMO_ROUTES)
def test_demo_call_runs_end_to_end_through_the_call_store(tmp_path, mode):
    with TestClient(_app(tmp_path), **LOCAL) as client:
        routes = client.get("/api/demo-calls").json()["routes"]
        assert [route["mode"] for route in routes] == list(DEMO_ROUTES)
        script = next(route for route in routes if route["mode"] == mode)
        started = client.post("/api/demo-calls", json={"mode": mode})
        assert started.status_code == 201
        call_id = started.json()["id"]
        assert client.get(f"/api/calls/{call_id}").json()["status"] == "in_progress"
        for index in range(len(script["turns"])):
            assert client.post(f"/api/demo-calls/{call_id}/turns/{index}").status_code == 204
        assert client.post(f"/api/demo-calls/{call_id}/end").status_code == 200

        call = client.get(f"/api/calls/{call_id}").json()
        assert call["status"] == "complete"
        assert [turn["text"] for turn in call["transcript"]] == [
            turn["text"] for turn in script["turns"]
        ]
        assert call["summary"]["overview"].startswith("Demo call on the")
        tasks = [action["task"] for action in call["summary"]["actions"]]
        assert tasks == [
            "Book the Thursday morning visit and ask the technician to call the caller first",
            "Also send a text confirmation",
        ]
        notes = client.get(f"/api/calls/{call_id}/notes.md")
        assert notes.status_code == 200
        assert "## Action items" in notes.text
        assert client.get("/api/calls").json()["calls"][0]["id"] == call_id


def test_raw_route_notes_carry_the_leaked_background_words(tmp_path):
    with TestClient(_app(tmp_path), **LOCAL) as client:
        call_id = client.post("/api/demo-calls", json={"mode": "raw"}).json()["id"]
        for index in range(len(SCRIPTS["raw"])):
            client.post(f"/api/demo-calls/{call_id}/turns/{index}")
        client.post(f"/api/demo-calls/{call_id}/end")
        summary = client.get(f"/api/calls/{call_id}").json()["summary"]
    assert "tonight looks clear" in summary["overview"]
    assert summary["notes"][-1].startswith("Route check: 2 false barge-ins, 6 bystander words")


@pytest.mark.parametrize(
    ("mode", "turns", "expected"),
    [
        ("raw", 2, "0 false barge-ins, 4 bystander words and 0 clipped words"),
        ("isolated", 4, "0 false barge-ins, 0 bystander words and 1 clipped word in this call"),
        ("split", 5, "0 false barge-ins, 0 bystander words and 0 clipped words"),
    ],
)
def test_early_hang_up_counts_only_completed_turns(tmp_path, mode, turns, expected):
    with TestClient(_app(tmp_path), **LOCAL) as client:
        call_id = client.post("/api/demo-calls", json={"mode": mode}).json()["id"]
        for index in range(turns):
            assert client.post(f"/api/demo-calls/{call_id}/turns/{index}").status_code == 204
        assert client.post(f"/api/demo-calls/{call_id}/end").status_code == 200
        call = client.get(f"/api/calls/{call_id}").json()
        assert len(call["transcript"]) == turns
        assert expected in call["summary"]["notes"][-1]
        assert call["summary"]["actions"] == []
        assert expected in client.get(f"/api/calls/{call_id}/notes.md").text


def test_demo_calls_reject_bad_input_and_remote_clients(tmp_path):
    app = _app(tmp_path)
    with TestClient(app, **LOCAL) as client:
        assert client.post("/api/demo-calls", json={"mode": "loud"}).status_code == 400
        assert client.post("/api/demo-calls", content=b"nope").status_code == 400
        call_id = client.post("/api/demo-calls", json={"mode": "split"}).json()["id"]
        assert client.post(f"/api/demo-calls/{call_id}/turns/1").status_code == 409
        assert client.post(f"/api/demo-calls/{call_id}/turns/x").status_code == 409
        assert client.post("/api/demo-calls/missing/end").status_code == 404
        cross = client.post(
            "/api/demo-calls", json={"mode": "raw"}, headers={"origin": "http://evil.example"}
        )
        assert cross.status_code == 403
    with TestClient(app, base_url="http://127.0.0.1", client=("203.0.113.1", 30000)) as client:
        assert client.get("/api/demo-calls").status_code == 404
        assert client.post("/api/demo-calls", json={"mode": "raw"}).status_code == 404


def test_demo_service_bounds_sessions_and_ignores_turns_after_the_end(tmp_path):
    service = DemoCallService(SQLiteCallStore(tmp_path / "calls.db"))
    first = service.start("raw")
    turn = service.append_turn(first, 0)
    for _ in range(16):
        service.start("split")
    with pytest.raises(DemoCallError):
        service.append_turn(first, 1)
    expired = service.store.get(first)
    assert expired and expired.status == "failed" and expired.ended_at and expired.failure_message
    assert [item.text for item in expired.transcript] == [turn.text]


def test_demo_turn_can_be_retried_after_a_write_failure(tmp_path, monkeypatch):
    service = DemoCallService(SQLiteCallStore(tmp_path / "calls.db"))
    call_id = service.start("raw")

    def fail(*_args):
        raise OSError("unavailable storage")

    with monkeypatch.context() as patch:
        patch.setattr(service.store, "append", fail)
        with pytest.raises(OSError):
            service.append_turn(call_id, 0)
    assert service.append_turn(call_id, 0) == SCRIPTS["raw"][0]
    assert len(service.store.get(call_id).transcript) == 1


def test_offline_summary_handles_a_call_with_no_caller_speech():
    summary = offline_summary("split", [])
    assert summary.overview.endswith("No caller speech was captured.")
    assert summary.actions == []
