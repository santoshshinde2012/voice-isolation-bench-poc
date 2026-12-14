"""Exercise the local WebRTC API, configured providers, and call history with synthetic speech."""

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
from vibench.live_agent import AGENT_PORTS

_RATE = 8000
_SAMPLES = 160
_FRAME_BYTES = _SAMPLES * 2
_MIN_RMS = 160  # About -46 dBFS on the decoded PCM16 stream.
_VOICED_FRAMES = 3  # 60 ms for the usual 20 ms WebRTC frames.


class SyntheticCaller(AudioStreamTrack):
    def __init__(self) -> None:
        super().__init__()
        self._start: float | None = None
        self._pts = 0
        self._speech = b""
        self.sent = asyncio.Event()

    def speak(self, speech: bytes) -> None:
        self.sent.clear()
        self._speech = speech

    async def recv(self) -> AudioFrame:
        if self.readyState != "live":
            raise MediaStreamError
        if self._start is None:
            self._start = monotonic()
        await asyncio.sleep(max(0.0, self._start + self._pts / _RATE - monotonic()))
        frame = AudioFrame(format="s16", layout="mono", samples=_SAMPLES)
        frame.planes[0].update(self._speech[:_FRAME_BYTES].ljust(_FRAME_BYTES, b"\0"))
        if self._speech:
            self._speech = self._speech[_FRAME_BYTES:]
            if not self._speech:
                self.sent.set()
        frame.sample_rate = _RATE
        frame.time_base = Fraction(1, _RATE)
        frame.pts = self._pts
        self._pts += _SAMPLES
        return frame


class ReceivedAudio:
    """Detect sustained audio in a single phase, ignoring silence and isolated clicks."""

    def __init__(self) -> None:
        self.voiced = asyncio.Event()
        self._consecutive = 0

    def reset(self) -> None:
        self._consecutive = 0
        self.voiced.clear()

    def observe(self, frame: AudioFrame) -> None:
        if self.voiced.is_set() or not frame.samples:
            return
        # aiortc decodes Opus and G.711 to PCM16. Exclude plane padding and avoid
        # integer overflow when measuring energy across all channels.
        pcm = frame.to_ndarray().astype("float32")
        audible = (pcm * pcm).mean() >= _MIN_RMS**2
        self._consecutive = self._consecutive + 1 if audible else 0
        if self._consecutive >= _VOICED_FRAMES:
            self.voiced.set()


async def _wait(event: asyncio.Event, seconds: float, stage: str) -> None:
    try:
        await asyncio.wait_for(event.wait(), seconds)
    except TimeoutError as exc:
        raise RuntimeError(f"Timed out waiting for {stage}.") from exc


def _has_reply(call: CallDetail) -> bool:
    caller_spoke = False
    for turn in call.transcript:
        if turn.speaker == "caller":
            caller_spoke = True
        elif caller_spoke:
            return True
    return False


async def _wait_for_record(client: httpx.AsyncClient, session: str, *, notes: bool) -> CallDetail:
    stage = "structured notes" if notes else "a saved caller turn and assistant reply"
    try:
        async with asyncio.timeout(45):
            while True:
                response = await client.get(f"/api/calls/{session}")
                if response.status_code != 404:
                    response.raise_for_status()
                    call = CallDetail.model_validate(response.json())
                    if call.id != session:
                        raise RuntimeError("The API returned a different call.")
                    if call.status in {"failed", "no_transcript"}:
                        raise RuntimeError(f"The browser call finished with status {call.status}.")
                    if notes and call.status == "complete" and call.summary:
                        return call
                    if not notes and _has_reply(call):
                        return call
                    if call.status == "complete":
                        raise RuntimeError(f"Call finished without {stage}.")
                await asyncio.sleep(0.5)
    except TimeoutError as exc:
        raise RuntimeError(f"Timed out waiting for {stage}.") from exc


async def _exercise_peer(
    peer: RTCPeerConnection, client: httpx.AsyncClient, root: str, session: str, speech: bytes
) -> None:
    caller = SyntheticCaller()
    peer.addTrack(caller)
    channel = peer.createDataChannel("chat")
    ready = asyncio.Event()
    received = ReceivedAudio()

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

    async def hear(track: MediaStreamTrack) -> None:
        try:
            while True:
                frame = await track.recv()
                if isinstance(frame, AudioFrame):
                    received.observe(frame)
        except MediaStreamError:
            pass

    async def ping() -> None:
        while True:
            if channel.readyState == "open":
                channel.send(f"ping: {int(monotonic() * 1000)}")
            await asyncio.sleep(1)

    tasks = [asyncio.create_task(ping())]

    @peer.on("track")
    def listen(track: MediaStreamTrack) -> None:
        if track.kind == "audio":
            tasks.append(asyncio.create_task(hear(track)))

    try:
        async with asyncio.timeout(30):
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
        await _wait(ready, 30, "the WebRTC agent to become ready")
        await _wait(received.voiced, 15, "audible greeting audio")
        await asyncio.sleep(2)
        caller.speak(speech)
        await _wait(caller.sent, len(speech) / (2 * _RATE) + 5, "the caller audio to finish")
        # The greeting and any audio received during the request cannot count as a reply.
        received.reset()
        await _wait_for_record(client, session, notes=False)
        await _wait(received.voiced, 5, "audible reply audio after the caller finished")
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def _verify_download(call: CallDetail, markdown: str) -> int:
    actions = call.summary.actions if call.summary else []
    body = markdown.partition("\n## Action items\n")[2]
    if (
        f"Call {call.id}\n" not in markdown
        or not actions
        or not all(action.task.strip() and f"- [ ] {action.task} (" in body for action in actions)
    ):
        raise RuntimeError("The call and its follow-up tasks did not match the notes download.")
    return len(actions)


async def check(origin: str, speech: bytes, mode: str = "isolated") -> None:
    url = urlsplit(origin)
    if url.scheme != "http" or url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use the local picker over HTTP on a loopback address.")
    if mode not in AGENT_PORTS:
        raise ValueError("Select a supported live agent mode.")
    root = f"/api/live-agent/{mode}"
    async with httpx.AsyncClient(base_url=origin, timeout=20, trust_env=False) as client:
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        try:
            start = (await client.post(f"{root}/start", json={})).raise_for_status()
            session = start.json()["sessionId"]
            try:
                await _exercise_peer(peer, client, root, session, speech)
            finally:
                async with asyncio.timeout(10):
                    (await client.post(f"{root}/sessions/{session}/end")).raise_for_status()
        finally:
            async with asyncio.timeout(5):
                await peer.close()
        call = await _wait_for_record(client, session, notes=True)
        download = (await client.get(f"/api/calls/{session}/notes.md")).raise_for_status()
        count = _verify_download(call, download.text)
        print(
            f"PASS: {mode} WebRTC greeting and reply audio, {len(call.transcript)} saved turns, "
            f"{count} action item(s), and matching Markdown over the web API."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_wav", type=Path, help="PCM16 mono 8 kHz synthetic speech")
    parser.add_argument("--origin", default="http://127.0.0.1:7861")
    parser.add_argument("--mode", choices=tuple(AGENT_PORTS), default="isolated")
    args = parser.parse_args()
    try:
        asyncio.run(check(args.origin, read_synthetic_wav(args.synthetic_wav), args.mode))
    except (OSError, TimeoutError, RuntimeError, ValueError, httpx.HTTPError) as exc:
        raise SystemExit(f"Browser integration check failed: {exc or type(exc).__name__}") from None


if __name__ == "__main__":
    main()
