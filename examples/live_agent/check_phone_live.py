"""Run one opt-in, paid-provider call using synthetic audio and a simulated carrier."""

from __future__ import annotations

import argparse
import asyncio
import json
from base64 import b64encode
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast

import httpx
from examples.live_agent.check_audio import read_synthetic_wav
from examples.live_agent.config import load_config
from examples.live_agent.openai_notes import create_notes
from examples.live_agent.phone import PhoneConfig, create_phone_app, phone_pipeline
from loguru import logger
from pipecat.audio.g711 import pcm_to_ulaw
from starlette.types import ASGIApp, Message
from twilio.request_validator import RequestValidator

from vibench.calls.models import CallDetail
from vibench.calls.notes import render_notes
from vibench.calls.repository import SQLiteCallStore

_ACCOUNT = "AC" + "1" * 32
_CALL = "CA" + "2" * 32
_STREAM = "MZ" + "3" * 32
_PHONE = PhoneConfig("https://voice-fixture.example", _ACCOUNT, "local-fixture")
_PATH = f"/media/{_CALL}/"
_PACKET_BYTES = 320
_SILENCE = bytes(_PACKET_BYTES)


class CarrierSocket:
    """Drive Twilio's server-side WebSocket protocol without a phone account."""

    def __init__(self, app: ASGIApp, signature: str) -> None:
        self.incoming: asyncio.Queue[Message] = asyncio.Queue()
        self.outgoing: asyncio.Queue[Message] = asyncio.Queue()
        self.scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.4"},
            "scheme": "wss",
            "root_path": "",
            "path": _PATH,
            "query_string": b"",
            "headers": [(b"x-twilio-signature", signature.encode())],
            "client": ("127.0.0.1", 30000),
            "server": ("voice-fixture.example", 443),
            "subprotocols": [],
        }
        self.app = app
        self.sequence = 0

    async def connect(self) -> asyncio.Task[None]:
        await self.incoming.put({"type": "websocket.connect"})
        task = asyncio.create_task(self.app(self.scope, self.incoming.get, self.outgoing.put))
        response = await self.outgoing.get()
        if response["type"] != "websocket.accept":
            await task
            raise RuntimeError("The signed media stream was rejected.")
        await self.send({"event": "connected"})
        await self.send(
            {
                "event": "start",
                "streamSid": _STREAM,
                "start": {
                    "accountSid": _ACCOUNT,
                    "streamSid": _STREAM,
                    "callSid": _CALL,
                    "mediaFormat": {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1},
                },
            }
        )
        return task

    async def send(self, document: dict[str, Any]) -> None:
        await self.incoming.put({"type": "websocket.receive", "text": json.dumps(document)})

    async def audio(self, data: bytes) -> None:
        start = asyncio.get_running_loop().time()
        for index, offset in enumerate(range(0, len(data), _PACKET_BYTES), 1):
            self.sequence += 1
            chunk = data[offset : offset + _PACKET_BYTES].ljust(_PACKET_BYTES, b"\0")
            await self.send(
                {
                    "event": "media",
                    "streamSid": _STREAM,
                    "media": {
                        "track": "inbound",
                        "chunk": str(self.sequence),
                        "timestamp": str((self.sequence - 1) * 20),
                        "payload": b64encode(pcm_to_ulaw(chunk)).decode(),
                    },
                }
            )
            await asyncio.sleep(max(0.0, start + index * 0.02 - asyncio.get_running_loop().time()))

    def speech_packets(self) -> int:
        count = 0
        while not self.outgoing.empty():
            message = self.outgoing.get_nowait()
            if message["type"] == "websocket.send" and message.get("text"):
                count += json.loads(message["text"]).get("event") == "media"
        return count

    async def hang_up(self) -> None:
        await self.send({"event": "stop", "streamSid": _STREAM})
        await self.incoming.put({"type": "websocket.disconnect", "code": 1000})


async def _accept_call(app: ASGIApp, signer: RequestValidator) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app)) as client:
        for path, fields in (("/voice", {}), ("/voice/accept", {"Digits": "1"})):
            url = _PHONE.public_url + path
            payload = {"AccountSid": _ACCOUNT, "CallSid": _CALL, **fields}
            response = await client.post(
                url,
                data=payload,
                headers={"X-Twilio-Signature": signer.compute_signature(url, payload)},
            )
            response.raise_for_status()
            if path == "/voice/accept" and _PATH not in response.text:
                raise RuntimeError("The consented call did not receive a media stream.")


async def _place_call(app: ASGIApp, store: SQLiteCallStore, speech: bytes) -> CallDetail:
    signer = RequestValidator(_PHONE.auth_token)
    await _accept_call(app, signer)
    socket = CarrierSocket(app, signer.compute_signature(_PHONE.stream_url + _PATH, {}))
    async with asyncio.timeout(60):
        task = await socket.connect()
        try:
            await socket.audio(_SILENCE * 150)
            await socket.audio(speech)
            for _ in range(20):
                await socket.audio(_SILENCE * 50)
                call = await asyncio.to_thread(store.get, _CALL)
                if call and call.status != "in_progress":
                    raise RuntimeError(
                        f"The simulated call ended before the reply ({call.status})."
                    )
                if call and _has_reply(call):
                    break
            else:
                raise RuntimeError(
                    "The pipeline did not capture a caller turn and assistant reply."
                )
            if socket.speech_packets() == 0:
                raise RuntimeError("No synthesized audio reached the simulated carrier.")
        finally:
            await socket.hang_up()
            await task
    completed = await asyncio.to_thread(store.get, _CALL)
    if completed is None or completed.status != "complete" or not completed.summary:
        raise RuntimeError("The call did not produce structured notes.")
    return completed


def _has_reply(call: CallDetail) -> bool:
    caller_spoke = False
    for turn in call.transcript:
        if turn.speaker == "caller":
            caller_spoke = True
        elif caller_spoke:
            return True
    return False


async def check(path: Path) -> None:
    speech = read_synthetic_wav(path)
    config = replace(load_config(), mode="isolated")
    with TemporaryDirectory(prefix="vibench-phone-check-") as directory:
        store = SQLiteCallStore(Path(directory) / "calls.sqlite3")
        store.initialize()
        async with create_notes(config, timeout=25, max_retries=0) as notes:
            app = cast(ASGIApp, create_phone_app(_PHONE, store, phone_pipeline(config), notes))
            completed = await _place_call(app, store, speech)
        if not completed.summary or not completed.summary.actions or not render_notes(completed):
            raise RuntimeError("The synthetic follow-up did not produce an action item.")
        print(
            f"PASS: signed voice and media, {len(completed.transcript)} transcript turns, "
            f"{len(completed.summary.actions)} action item(s), and Markdown export."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("synthetic_wav", type=Path, help="PCM16 mono 8 kHz synthetic speech")
    args = parser.parse_args()
    logger.remove()
    logger.add(lambda message: print(message, end=""), level="WARNING")
    try:
        asyncio.run(check(args.synthetic_wav))
    except (OSError, TimeoutError, RuntimeError, ValueError) as exc:
        raise SystemExit(f"Phone integration check failed: {exc}") from None


if __name__ == "__main__":
    main()
