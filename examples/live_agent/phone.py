"""Signed inbound Twilio webhook and bidirectional phone audio transport."""

from __future__ import annotations

import asyncio
import os
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from examples.live_agent.config import AgentConfig, load_config
from examples.live_agent.openai_notes import create_notes
from examples.live_agent.prompts import CALL_INTAKE_PROMPT
from examples.live_agent.recording import TranscriptSink as TranscriptSink
from examples.live_agent.recording import store_call
from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from starlette.responses import Response
from starlette.websockets import WebSocketState
from twilio.request_validator import RequestValidator
from twilio.twiml.voice_response import VoiceResponse

from vibench.calls.notes import Summarize
from vibench.calls.repository import SQLiteCallStore, call_database_path
from vibench.envfile import load_default_env

_SID = re.compile(r"(?:CA|AC|MZ)[0-9a-fA-F]{32}")
_TWILIO_FORMAT = {"encoding": "audio/x-mulaw", "sampleRate": 8000, "channels": 1}
_PIPELINE_INPUT_RATE = 16000


@dataclass(frozen=True)
class PhoneConfig:
    public_url: str
    account_sid: str
    auth_token: str = field(repr=False)

    @property
    def stream_url(self) -> str:
        return "wss://" + urlsplit(self.public_url).netloc

    @classmethod
    def from_environment(cls) -> PhoneConfig:
        url = os.environ.get("PHONE_PUBLIC_URL", "").strip().rstrip("/")
        parsed = urlsplit(url)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.path
            or parsed.query
            or parsed.fragment
            or parsed.port not in (None, 443)
        ):
            raise ValueError("Set PHONE_PUBLIC_URL to the public HTTPS origin on port 443.")
        account_sid = os.environ.get("TWILIO_ACCOUNT_SID", "").strip()
        if not _valid_sid(account_sid, "AC"):
            raise ValueError("Set TWILIO_ACCOUNT_SID for the Twilio account receiving the call.")
        token = os.environ.get("TWILIO_AUTH_TOKEN", "").strip()
        if not token:
            raise ValueError("Set TWILIO_AUTH_TOKEN for Twilio signature validation.")
        return cls(url, account_sid, token)


def _valid_sid(value: object, prefix: str) -> bool:
    return isinstance(value, str) and value.startswith(prefix) and _SID.fullmatch(value) is not None


@dataclass(frozen=True)
class CallStream:
    call_sid: str
    stream_sid: str


RunCall = Callable[[WebSocket, CallStream, TranscriptSink], Awaitable[None]]


async def _read_start(websocket: WebSocket, call_sid: str, account_sid: str) -> CallStream:
    async with asyncio.timeout(5):
        connected = await websocket.receive_json()
        event = await websocket.receive_json()
    if not isinstance(connected, dict) or connected.get("event") != "connected":
        raise ValueError("Expected Twilio connected event.")
    if not isinstance(event, dict) or event.get("event") != "start":
        raise ValueError("Expected Twilio start event.")
    start = event.get("start")
    if not isinstance(start, dict):
        raise ValueError("Expected Twilio start event.")
    stream_sid = start.get("streamSid")
    if (
        start.get("accountSid") != account_sid
        or start.get("callSid") != call_sid
        or not isinstance(stream_sid, str)
        or not _valid_sid(stream_sid, "MZ")
        or start.get("mediaFormat") != _TWILIO_FORMAT
    ):
        raise ValueError("Unexpected Twilio call stream.")
    return CallStream(call_sid, stream_sid)


def _twiml(document: VoiceResponse) -> Response:
    return Response(str(document), media_type="application/xml")


def create_phone_app(
    config: PhoneConfig, store: SQLiteCallStore, run_call: RunCall, summarize: Summarize
) -> FastAPI:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    validator = RequestValidator(config.auth_token)

    async def signed_form(request: Request) -> tuple[str, str]:
        if request.url.query:
            raise HTTPException(400)
        async with request.form(max_files=0, max_fields=64) as form:
            signature = request.headers.get("x-twilio-signature", "")
            if not validator.validate(config.public_url + request.url.path, form, signature):
                raise HTTPException(403)
            call_sid = str(form.get("CallSid", ""))
            if form.get("AccountSid") != config.account_sid or not _valid_sid(call_sid, "CA"):
                raise HTTPException(403)
            return call_sid, str(form.get("Digits", ""))

    @app.post("/voice")
    async def voice(request: Request) -> Response:
        await signed_form(request)
        reply = VoiceResponse()
        reply.gather(num_digits=1, timeout=8, action="/voice/accept", method="POST").say(
            "This call uses an AI assistant and is transcribed to create notes. "
            "Press 1 to continue."
        )
        reply.hangup()
        return _twiml(reply)

    @app.post("/voice/accept")
    async def accept(request: Request) -> Response:
        call_sid, digits = await signed_form(request)
        reply = VoiceResponse()
        if digits == "1":
            reply.connect().stream(url=f"{config.stream_url}/media/{call_sid}/")
        reply.hangup()
        return _twiml(reply)

    @app.websocket("/media/{call_sid}/")
    async def media(websocket: WebSocket, call_sid: str) -> None:
        signature = websocket.headers.get("x-twilio-signature", "")
        url = f"{config.stream_url}/media/{call_sid}/"
        if (
            not _valid_sid(call_sid, "CA")
            or websocket.url.query
            or not any(
                validator.validate(candidate, {}, signature)
                for candidate in (url, url.replace("wss://", "https://", 1))
            )
        ):
            await websocket.close(code=1008)
            return
        await websocket.accept()
        try:
            stream = await _read_start(websocket, call_sid, config.account_sid)
        except (TimeoutError, ValueError, KeyError, WebSocketDisconnect):
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.close(code=1008)
            return

        async def conversation(on_transcript: TranscriptSink) -> None:
            try:
                async with asyncio.timeout(30 * 60):
                    await run_call(websocket, stream, on_transcript)
            except WebSocketDisconnect:
                pass
            finally:
                try:
                    if (
                        websocket.client_state == WebSocketState.CONNECTED
                        and websocket.application_state == WebSocketState.CONNECTED
                    ):
                        await websocket.close()
                except (RuntimeError, WebSocketDisconnect):
                    pass

        if not await store_call(store, call_sid, summarize, conversation):
            await websocket.close(code=1008)

    return app


def phone_pipeline(agent_config: AgentConfig) -> RunCall:
    from examples.live_agent.bot import run_agent
    from pipecat.serializers.twilio import TwilioFrameSerializer
    from pipecat.transports.websocket.fastapi import (
        FastAPIWebsocketParams,
        FastAPIWebsocketTransport,
    )

    async def call(websocket: WebSocket, stream: CallStream, on_transcript: TranscriptSink) -> None:
        serializer = TwilioFrameSerializer(
            stream_sid=stream.stream_sid,
            params=TwilioFrameSerializer.InputParams(auto_hang_up=False),
        )
        transport = FastAPIWebsocketTransport(
            websocket,
            FastAPIWebsocketParams(
                audio_in_enabled=True,
                audio_out_enabled=True,
                serializer=serializer,
                allowed_origins=[],
            ),
        )
        await run_agent(
            transport,
            agent_config,
            on_transcript=on_transcript,
            system_prompt=CALL_INTAKE_PROMPT,
            greeting="Hello. How can I help you today?",
            audio_in_sample_rate=_PIPELINE_INPUT_RATE,
            audio_out_sample_rate=24000,
        )

    return call


async def serve() -> None:
    import uvicorn
    from examples.live_agent.bot import validate_krisp

    load_default_env()
    try:
        phone_config = PhoneConfig.from_environment()
        agent_config = replace(load_config(), mode="isolated")
        await validate_krisp(_PIPELINE_INPUT_RATE)
    except ValueError as exc:
        raise SystemExit(str(exc)) from None
    store = SQLiteCallStore(call_database_path())
    store.initialize()
    async with create_notes(agent_config) as notes:
        app = create_phone_app(phone_config, store, phone_pipeline(agent_config), notes)
        await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=7866)).serve()


if __name__ == "__main__":
    asyncio.run(serve())
