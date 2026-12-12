"""Full-duplex realtime Krisp Cloud Voice Isolation for one Pipecat call."""

from __future__ import annotations

import asyncio
import os
from collections import deque
from collections.abc import Awaitable, Callable
from typing import Protocol

from pipecat.frames.frames import Frame, InputAudioRawFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor, FrameProcessorSetup
from websockets.asyncio.client import connect

from vibench.krisp_protocol import (
    KrispApiError,
    KrispSessionTokens,
    decode_control,
    expect_ready,
    voice_isolation_hello,
)
from vibench.picker_config import KrispApiConfig

from .routing import copy_audio_frame, isolated_frame


class AudioSocket(Protocol):
    async def send(self, message: str | bytes) -> None: ...

    async def recv(self) -> str | bytes: ...

    async def close(self) -> None: ...


ConnectAudio = Callable[[KrispApiConfig, str], Awaitable[AudioSocket]]


async def _connect_audio(cfg: KrispApiConfig, token: str) -> AudioSocket:
    return await connect(
        cfg.ws_url,
        additional_headers={"Authorization": f"api-key {token}"},
        open_timeout=cfg.open_timeout_s,
        close_timeout=2,
        max_size=65_536,
    )


def cloud_config(sample_rate: int) -> KrispApiConfig:
    api_config = KrispApiConfig(
        sample_rate=sample_rate, http_timeout_s=5, open_timeout_s=5, recv_timeout_s=5
    )
    if not os.getenv(api_config.api_key_env, "").strip():
        raise ValueError("Set KRISP_API_KEY to use Krisp Cloud Voice Isolation.")
    return api_config


class CloudIsolationInput(FrameProcessor):
    """Send fixed-size frames while receipt and downstream audio progress independently."""

    def __init__(
        self,
        cfg: KrispApiConfig,
        *,
        split: bool,
        token: Callable[[], str] | None = None,
        open_socket: ConnectAudio = _connect_audio,
    ) -> None:
        super().__init__()
        self._cfg = cfg
        self._split = split
        self._token = token or KrispSessionTokens(os.environ[cfg.api_key_env].strip(), cfg).create
        self._open_socket = open_socket
        self._socket: AudioSocket | None = None
        self._reader: asyncio.Task | None = None
        self._audio_ready = asyncio.Event()
        self._buffer = bytearray()
        self._pending: deque[InputAudioRawFrame] = deque()
        self._frame_bytes = cfg.sample_rate * cfg.frame_ms // 1000 * 2
        self._max_pending = int(cfg.recv_timeout_s * 1000 / cfg.frame_ms) + 1

    async def setup(self, setup: FrameProcessorSetup) -> None:
        await super().setup(setup)
        if setup.audio_in_sample_rate != self._cfg.sample_rate:
            raise ValueError("Krisp Cloud requires audio at the configured input rate.")
        token = await asyncio.to_thread(self._token)
        self._socket = await self._open_socket(self._cfg, token)
        try:
            async with asyncio.timeout(self._cfg.open_timeout_s):
                await self._socket.send(voice_isolation_hello(self._cfg))
                expect_ready(await self._socket.recv())
        except (Exception, asyncio.CancelledError):
            await self._socket.close()
            self._socket = None
            raise
        self._reader = self.create_task(self._receive_audio(self._socket), "krisp-audio")

    async def cleanup(self) -> None:
        try:
            if self._reader is not None:
                await self.cancel_task(self._reader)
                self._reader = None
            if self._socket is not None:
                await self._socket.close()
                self._socket = None
        finally:
            self._buffer.clear()
            self._pending.clear()
            self._audio_ready.clear()
            await super().cleanup()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if not isinstance(frame, InputAudioRawFrame) or direction != FrameDirection.DOWNSTREAM:
            await self.push_frame(frame, direction)
            return
        if frame.num_channels != 1 or frame.sample_rate != self._cfg.sample_rate:
            await self.push_error(
                "Krisp Cloud requires mono audio at the configured input rate.",
                force_treat_as_permanent=True,
            )
            return
        try:
            await self._send_audio(frame)
        except Exception as exc:
            await self._report_failure(exc)

    async def _send_audio(self, frame: InputAudioRawFrame) -> None:
        if self._socket is None:
            raise KrispApiError("audio connection is closed", code="ws_closed")
        self._buffer.extend(frame.audio)
        while len(self._buffer) >= self._frame_bytes:
            if len(self._pending) >= self._max_pending:
                raise KrispApiError("too many unreturned audio frames", code="backpressure")
            raw = bytes(self._buffer[: self._frame_bytes])
            del self._buffer[: self._frame_bytes]
            self._pending.append(copy_audio_frame(frame, raw))
            self._audio_ready.set()
            async with asyncio.timeout(self._cfg.recv_timeout_s):
                await self._socket.send(raw)

    async def _receive_audio(self, socket: AudioSocket) -> None:
        try:
            while True:
                await self._audio_ready.wait()
                async with asyncio.timeout(self._cfg.recv_timeout_s):
                    cleaned = await socket.recv()
                if isinstance(cleaned, str):
                    decode_control(cleaned)
                    raise KrispApiError("unexpected control message", code="bad_response")
                if len(cleaned) != self._frame_bytes:
                    raise KrispApiError("unexpected cleaned frame size", code="bad_response")
                raw = self._pending.popleft()
                if not self._pending:
                    self._audio_ready.clear()
                await self.push_frame(isolated_frame(raw, cleaned, split=self._split))
        except Exception as exc:
            await self._report_failure(exc)

    async def _report_failure(self, exc: Exception) -> None:
        await self.push_error(
            f"Krisp Cloud isolation failed ({type(exc).__name__}).",
            exception=exc,
            force_treat_as_permanent=True,
        )
