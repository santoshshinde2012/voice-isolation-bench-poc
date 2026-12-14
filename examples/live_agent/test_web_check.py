"""Offline checks for the WebRTC smoke harness, using PCM fixtures and a fake API."""

from __future__ import annotations

from array import array
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import AsyncMock, patch

import httpx
from av import AudioFrame

from vibench.calls.models import CallDetail
from vibench.calls.notes import render_notes

from . import check_web_live as harness

_ORIGIN = "http://127.0.0.1:7861"


def _frame(amplitude: int) -> AudioFrame:
    frame = AudioFrame(format="s16", layout="stereo", samples=960)
    data = array("h", [amplitude, amplitude, -amplitude, -amplitude] * 480)
    frame.planes[0].update(data.tobytes())
    return frame


def _call() -> CallDetail:
    return CallDetail.model_validate(
        {
            "id": "saved",
            "startedAt": "2026-12-10T12:00:00Z",
            "endedAt": "2026-12-10T12:01:00Z",
            "status": "complete",
            "failureMessage": None,
            "transcript": [],
            "summary": {
                "overview": "Send the quote",
                "notes": [],
                "actions": [
                    {"task": "Send the quote", "owner": "Alex", "dueDate": "2026-12-19"},
                    {"task": "Confirm receipt", "owner": "Alex", "dueDate": None},
                ],
            },
        }
    )


class WebCheckValidationTest(TestCase):
    def test_reply_needs_fresh_sustained_audio(self) -> None:
        received = harness.ReceivedAudio()
        for amplitude in (0, 1, 1, 1, 30000, 0, 30000, 30000):
            received.observe(_frame(amplitude))
        self.assertFalse(received.voiced.is_set())
        received.observe(_frame(30000))
        self.assertTrue(received.voiced.is_set())

        received.reset()
        received.observe(_frame(500))
        self.assertFalse(received.voiced.is_set())
        received.observe(_frame(500))
        received.observe(_frame(500))
        self.assertTrue(received.voiced.is_set())

    def test_download_requires_the_correct_call_and_every_task_in_the_action_section(self) -> None:
        call = _call()
        download = render_notes(call)
        self.assertEqual(harness._verify_download(call, download), 2)
        for invalid in (
            download.replace("Call saved", "Call other"),
            download.partition("## Action items")[0] + "## Action items\n",
            download.replace("Confirm receipt", "Other task"),
        ):
            with self.subTest(download=invalid), self.assertRaises(RuntimeError):
                harness._verify_download(call, invalid)


class WebCheckLifecycleTest(IsolatedAsyncioTestCase):
    async def test_sent_follows_the_last_partial_frame(self) -> None:
        caller = harness.SyntheticCaller()
        await caller.recv()
        self.assertFalse(caller.sent.is_set())
        caller.speak(bytes(322))
        await caller.recv()
        self.assertFalse(caller.sent.is_set())
        await caller.recv()
        self.assertTrue(caller.sent.is_set())

    async def test_failed_exchange_ends_the_selected_session_and_closes_the_peer(self) -> None:
        paths: list[str] = []

        def respond(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.path)
            return httpx.Response(200, json={"sessionId": "saved"})

        for mode in ("raw", "isolated", "split"):
            paths.clear()
            client = httpx.AsyncClient(base_url=_ORIGIN, transport=httpx.MockTransport(respond))
            close = AsyncMock()
            with (
                self.subTest(mode=mode),
                patch.object(harness.httpx, "AsyncClient", return_value=client),
                patch.object(harness, "RTCPeerConnection") as peer,
                patch.object(harness, "_exercise_peer", side_effect=RuntimeError("No reply")),
            ):
                peer.return_value.close = close
                with self.assertRaisesRegex(RuntimeError, "No reply"):
                    await harness.check(_ORIGIN, b"fixture", mode)
                root = f"/api/live-agent/{mode}"
                self.assertEqual(paths, [f"{root}/start", f"{root}/sessions/saved/end"])
                close.assert_awaited_once()

    async def test_failed_end_still_closes_the_peer_and_default_mode_is_isolated(self) -> None:
        def respond(request: httpx.Request) -> httpx.Response:
            if request.url.path == "/api/live-agent/isolated/start":
                return httpx.Response(200, json={"sessionId": "saved"})
            return httpx.Response(503)

        client = httpx.AsyncClient(base_url=_ORIGIN, transport=httpx.MockTransport(respond))
        close = AsyncMock()
        with (
            patch.object(harness.httpx, "AsyncClient", return_value=client),
            patch.object(harness, "RTCPeerConnection") as peer,
            patch.object(harness, "_exercise_peer"),
        ):
            peer.return_value.close = close
            with self.assertRaises(httpx.HTTPStatusError):
                await harness.check(_ORIGIN, b"fixture")
            close.assert_awaited_once()
