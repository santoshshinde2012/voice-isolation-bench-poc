"""Exercise browser-equivalent WebRTC, configured providers, and the call history API."""

from __future__ import annotations

import argparse
import asyncio
import json
from fractions import Fraction
from pathlib import Path
from time import monotonic
from urllib.parse import urlsplit

import httpx
from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
from aiortc.mediastreams import AudioStreamTrack, MediaStreamError, MediaStreamTrack
from av import AudioFrame
from examples.live_agent.check_audio import read_synthetic_wav

from vibench.calls.models import CallDetail

_RATE = 8000
_SAMPLES = 160
_FRAME_BYTES = _SAMPLES * 2


class SyntheticCaller(AudioStreamTrack):
    def __init__(self) -> None:
        super().__init__()
        self._start: float | None = None
        self._pts = 0
        self._speech = b""

    def speak(self, speech: bytes) -> None:
        self._speech = speech

    async def recv(self) -> AudioFrame:
        if self.readyState != "live":
            raise MediaStreamError
        if self._start is None:
            self._start = monotonic()
        await asyncio.sleep(max(0.0, self._start + self._pts / _RATE - monotonic()))
        frame = AudioFrame(format="s16", layout="mono", samples=_SAMPLES)
        frame.planes[0].update(self._speech[:_FRAME_BYTES].ljust(_FRAME_BYTES, b"\0"))
        self._speech = self._speech[_FRAME_BYTES:]
        frame.sample_rate = _RATE
        frame.time_base = Fraction(1, _RATE)
        frame.pts = self._pts
        self._pts += _SAMPLES
        return frame


async def _wait_for_record(client: httpx.AsyncClient, session: str, *, notes: bool) -> CallDetail:
    async with asyncio.timeout(45):
        while True:
            response = await client.get(f"/api/calls/{session}")
            if response.status_code != 404:
                response.raise_for_status()
                call = CallDetail.model_validate(response.json())
                if call.status in {"failed", "no_transcript"}:
                    raise RuntimeError(f"The browser call finished with status {call.status}.")
                if notes:
                    if call.status == "complete" and call.summary:
                        return call
                else:
                    caller_spoke = False
                    for turn in call.transcript:
                        if turn.speaker == "caller":
                            caller_spoke = True
                        elif caller_spoke:
                            return call
            await asyncio.sleep(0.5)


async def check(origin: str, speech: bytes) -> None:
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use the local picker over HTTP on a loopback address.")
    peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
    caller = SyntheticCaller()
    peer.addTrack(caller)
    channel = peer.createDataChannel("chat")
    ready = asyncio.Event()
    audio_received = asyncio.Event()

    @channel.on("open")
    def announce() -> None:
        channel.send(
            json.dumps(
                {
                    "label": "rtvi-ai",
                    "type": "client-ready",
                    "id": "web-check",
                    "data": {
                        "version": "2.4.0",
                        "about": {"library": "vibench-smoke", "library_version": "1.0.0"},
                    },
                }
            )
        )

    @channel.on("message")
    def handle(message: str | bytes) -> None:
        if (
            isinstance(message, str)
            and message.startswith("{")
            and json.loads(message).get("type") == "bot-ready"
        ):
            ready.set()

    @peer.on("track")
    async def hear(track: MediaStreamTrack) -> None:
        if track.kind != "audio":
            return
        try:
            while True:
                frame = await track.recv()
                if any(bytes(frame.planes[0])):
                    audio_received.set()
        except MediaStreamError:
            pass

    async def ping() -> None:
        while True:
            if channel.readyState == "open":
                channel.send(f"ping: {int(monotonic() * 1000)}")
            await asyncio.sleep(1)

    root = "/api/live-agent/isolated"
    async with httpx.AsyncClient(base_url=origin, timeout=20) as client:
        session = (
            (await client.post(f"{root}/start", json={})).raise_for_status().json()["sessionId"]
        )
        ping_task = asyncio.create_task(ping())
        try:
            await peer.setLocalDescription(await peer.createOffer())
            assert peer.localDescription is not None
            answer = (
                (
                    await client.post(
                        f"{root}/sessions/{session}/api/offer",
                        json={"sdp": peer.localDescription.sdp, "type": peer.localDescription.type},
                    )
                )
                .raise_for_status()
                .json()
            )
            await peer.setRemoteDescription(RTCSessionDescription(answer["sdp"], answer["type"]))
            await asyncio.wait_for(ready.wait(), 30)
            await asyncio.wait_for(audio_received.wait(), 15)
            await asyncio.sleep(2)
            caller.speak(speech)
            await _wait_for_record(client, session, notes=False)
        finally:
            try:
                (await client.post(f"{root}/sessions/{session}/end")).raise_for_status()
            finally:
                ping_task.cancel()
                await asyncio.gather(ping_task, return_exceptions=True)
                await peer.close()
        call = await _wait_for_record(client, session, notes=True)
        download = (await client.get(f"/api/calls/{session}/notes.md")).raise_for_status()
        if not call.summary or not call.summary.actions or "## Action items" not in download.text:
            raise RuntimeError("The test follow-up did not appear in the notes download.")
        print(
            f"PASS: WebRTC audio in and out, {len(call.transcript)} saved turns, "
            f"{len(call.summary.actions)} action item(s), and Markdown over the web API."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_wav", type=Path, help="PCM16 mono 8 kHz synthetic speech")
    parser.add_argument("--origin", default="http://127.0.0.1:7861")
    args = parser.parse_args()
    try:
        asyncio.run(check(args.origin, read_synthetic_wav(args.synthetic_wav)))
    except (OSError, TimeoutError, RuntimeError, ValueError, httpx.HTTPError) as exc:
        raise SystemExit(f"Browser integration check failed: {exc or type(exc).__name__}") from None


if __name__ == "__main__":
    main()
