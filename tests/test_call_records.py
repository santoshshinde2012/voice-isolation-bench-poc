from __future__ import annotations

import asyncio
from datetime import UTC, datetime

import pytest
from starlette.testclient import TestClient

from vibench.app.web.catalog import catalog_from_config
from vibench.app.web.http import create_app
from vibench.app.web.paths import demo_dir
from vibench.app.web.repository import StaticDemoStore
from vibench.calls.models import ActionItem, CallSummary, Utterance
from vibench.calls.notes import finalize_call
from vibench.calls.repository import SQLiteCallStore
from vibench.config import BenchConfig


def test_post_call_notes_are_saved_once_and_downloadable(tmp_path):
    store = SQLiteCallStore(tmp_path / "calls.db")
    store.initialize()
    assert store.begin("call-1")
    assert not store.begin("call-1")
    turn = Utterance(speaker="caller", text="Please send the quote.", timestamp=datetime.now(UTC))
    store.append("call-1", turn)
    summary = CallSummary(
        overview="The caller requested a quote.",
        notes=["Send a written quote."],
        actions=[ActionItem(task="Send the quote", owner=None, due_date=None)],
    )
    generated = []

    async def summarize(transcript):
        generated.append(transcript)
        return summary

    asyncio.run(finalize_call(store, "call-1", summarize))
    asyncio.run(finalize_call(store, "call-1", summarize))
    assert generated == [[turn]]

    app = create_app(
        store=StaticDemoStore(demo_dir()),
        picker=None,
        catalog=catalog_from_config(BenchConfig()),
        dist=None,
        calls=store,
    )
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 30000)) as client:
        listed = client.get("/api/calls")
        assert listed.json()["calls"][0]["summary"] == summary.overview
        assert listed.headers["cache-control"] == "no-store"
        call = client.get("/api/calls/call-1").json()
        assert call["status"] == "complete"
        assert call["transcript"][0]["text"] == turn.text
        assert call["summary"]["actions"][0]["dueDate"] is None
        notes = client.get("/api/calls/call-1/notes.md")
        assert notes.status_code == 200
        assert "- [ ] Send the quote (Unassigned, No due date)" in notes.text
        assert notes.headers["content-disposition"].startswith("attachment;")
    with TestClient(app, base_url="http://127.0.0.1", client=("203.0.113.1", 30000)) as client:
        assert client.get("/api/calls/call-1").status_code == 404


def test_note_generation_failure_preserves_transcript_and_empty_call_skips_model(tmp_path):
    store = SQLiteCallStore(tmp_path / "calls.db")
    assert store.list() == []
    store.initialize()
    store.begin("partial")
    store.begin("silent")
    turn = Utterance(speaker="caller", text="Testing a call", timestamp=datetime.now(UTC))
    store.append("partial", turn)
    store.append("silent", turn.model_copy(update={"speaker": "assistant"}))
    generated = []

    async def unavailable(transcript):
        generated.append(transcript)
        raise RuntimeError("Test provider outage")

    asyncio.run(finalize_call(store, "partial", unavailable))
    asyncio.run(finalize_call(store, "silent", unavailable))
    partial = store.get("partial")
    silent = store.get("silent")
    assert generated == [[turn]]
    assert partial and partial.status == "failed" and partial.transcript == [turn]
    assert silent and silent.status == "no_transcript" and silent.summary is None


def test_cancelled_summary_does_not_leave_call_pending(tmp_path):
    store = SQLiteCallStore(tmp_path / "calls.db")
    store.initialize()
    store.begin("call-1")
    utterance = Utterance(speaker="caller", text="Please call me.", timestamp=datetime.now(UTC))
    store.append("call-1", utterance)

    async def cancel_during_notes():
        started = asyncio.Event()

        async def summarize(_transcript):
            started.set()
            await asyncio.Future()

        task = asyncio.create_task(finalize_call(store, "call-1", summarize))
        await started.wait()
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(cancel_during_notes())
    call = store.get("call-1")
    assert call and call.status == "failed" and call.transcript == [utterance]
