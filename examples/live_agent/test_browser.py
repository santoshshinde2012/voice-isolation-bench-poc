"""Browser runner regression test with fake provider speech and notes."""

from __future__ import annotations

import asyncio
import sys
from collections.abc import AsyncIterator, Sequence
from contextlib import asynccontextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from typing import cast
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient
from pipecat.runner.types import SmallWebRTCRunnerArguments
from pipecat.transports.base_transport import BaseTransport

from vibench.calls.models import CallSummary, Utterance
from vibench.calls.notes import Summarize
from vibench.calls.repository import SQLiteCallStore

from . import bot
from .config import AgentConfig
from .recording import TranscriptSink


class Peer:
    def __init__(self) -> None:
        self.disconnects = 0
        self.closed = asyncio.Event()
        self.pc = SimpleNamespace(connectionState="connected")

    async def disconnect(self) -> None:
        self.disconnects += 1
        self.pc.connectionState = "closed"
        self.closed.set()


class BrowserTest(IsolatedAsyncioTestCase):
    async def test_explicit_end_finalizes_the_started_session(self) -> None:
        config = AgentConfig(mode="raw", openai_api_key="unused-test-key")
        peer = Peer()
        speaking = asyncio.Event()

        async def run_replies(
            _transport: BaseTransport, _config: AgentConfig, **kwargs: object
        ) -> None:
            on_transcript = cast(TranscriptSink, kwargs["on_transcript"])
            end_requested = cast(asyncio.Event, kwargs["end_requested"])
            self.assertTrue(kwargs["wait_for_client_ready"])
            await on_transcript("assistant", "How can I help?")
            await on_transcript("user", "Please send me the details in writing.")
            speaking.set()
            await end_requested.wait()

        async def summarize(turns: Sequence[Utterance]) -> CallSummary:
            self.assertEqual([turn.speaker for turn in turns], ["assistant", "caller"])
            return CallSummary(
                overview="The caller requested written details.", notes=[], actions=[]
            )

        @asynccontextmanager
        async def notes(_config: AgentConfig) -> AsyncIterator[Summarize]:
            yield summarize

        with (
            TemporaryDirectory() as directory,
            patch.object(bot, "load_config", return_value=config),
            patch.object(bot, "run_agent", side_effect=run_replies),
            patch.object(bot, "call_database_path", return_value=Path(directory) / "calls.sqlite3"),
            patch("examples.live_agent.openai_notes.create_notes", side_effect=notes),
            patch("pipecat.runner.utils.create_transport"),
            patch.object(sys, "argv", ["bot.py", "--transport", "webrtc", "--host", "127.0.0.1"]),
            patch("uvicorn.run") as uvicorn_run,
        ):
            bot.serve_browser()
            app = uvicorn_run.call_args.args[0]
            origin = "http://127.0.0.1:7860"
            async with AsyncClient(transport=ASGITransport(app=app), base_url=origin) as client:
                self.assertEqual((await client.get("/client/")).status_code, 200)
                start = await client.post("/start", json={"transport": "webrtc"})
                start.raise_for_status()
                call_id = start.json()["sessionId"]
                args = SmallWebRTCRunnerArguments(webrtc_connection=peer, session_id=call_id)
                active = asyncio.create_task(bot.bot(args))
                try:
                    await asyncio.wait_for(speaking.wait(), 2)
                    end = f"/vibench-end/{call_id}"
                    blocked = await client.post(end, headers={"Origin": "https://foreign.example"})
                    self.assertEqual(blocked.status_code, 403)
                    self.assertEqual(
                        (await client.post(f"/vibench-end/{uuid4()}")).status_code, 204
                    )
                    self.assertFalse(peer.closed.is_set())
                    self.assertEqual(
                        (await client.post(end, headers={"Origin": origin})).status_code, 204
                    )
                    await asyncio.wait_for(active, 2)
                    self.assertEqual((await client.post(end)).status_code, 204)
                finally:
                    if not active.done():
                        active.cancel()
                    await asyncio.wait_for(active, 2)

            self.assertEqual(peer.disconnects, 1)
            record = SQLiteCallStore(Path(directory) / "calls.sqlite3").get(call_id)
            assert record is not None and record.summary is not None
            self.assertEqual(record.status, "complete")
            self.assertEqual(record.summary.overview, "The caller requested written details.")
