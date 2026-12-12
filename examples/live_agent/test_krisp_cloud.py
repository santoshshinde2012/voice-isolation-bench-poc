"""Exercise the realtime Cloud wire adapter with no provider calls."""

from __future__ import annotations

import asyncio
import json
from unittest import IsolatedAsyncioTestCase

from pipecat.frames.frames import ErrorFrame, Frame, InputAudioRawFrame
from pipecat.pipeline.pipeline import Pipeline
from pipecat.pipeline.worker import PipelineParams, PipelineWorker, ProcessorUnusablePolicy
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor
from pipecat.workers.runner import WorkerRunner

from vibench.picker_config import KrispApiConfig

from .krisp_cloud import CloudIsolationInput
from .routing import IsolatedTurnInput


class FakeSocket:
    def __init__(self) -> None:
        self.hello = ""
        self.sent: asyncio.Queue[bytes] = asyncio.Queue()
        self.reply: asyncio.Queue[bytes] = asyncio.Queue()
        self.hello_read = False
        self.closed = False

    async def send(self, message: str | bytes) -> None:
        if isinstance(message, str):
            self.hello = message
        else:
            self.sent.put_nowait(message)

    async def recv(self) -> str | bytes:
        if not self.hello_read:
            self.hello_read = True
            return '{"type":"ready"}'
        return await self.reply.get()

    async def close(self) -> None:
        self.closed = True


class AudioTap(FrameProcessor):
    def __init__(self) -> None:
        super().__init__()
        self.audio: asyncio.Queue[bytes] = asyncio.Queue()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame):
            self.audio.put_nowait(frame.audio)
        await self.push_frame(frame, direction)


class CloudTest(IsolatedAsyncioTestCase):
    async def test_split_pipelines_upload_and_releases_delayed_cleaned_audio(self) -> None:
        await self._check_audio_flow(split=True)

    async def test_isolated_forwards_cleaned_audio_to_stt(self) -> None:
        await self._check_audio_flow(split=False)

    async def _check_audio_flow(self, *, split: bool) -> None:
        socket, stt, vad = FakeSocket(), AudioTap(), AudioTap()
        cfg = KrispApiConfig(sample_rate=16000)

        async def open_audio(config: KrispApiConfig, token: str) -> FakeSocket:
            self.assertEqual(config, cfg)
            self.assertEqual(token, "test-session-token")
            return socket

        isolation = CloudIsolationInput(
            cfg, split=split, token=lambda: "test-session-token", open_socket=open_audio
        )
        pipeline = [isolation, stt, IsolatedTurnInput(), vad] if split else [isolation, stt, vad]
        worker = PipelineWorker(Pipeline(pipeline), enable_rtvi=False)
        runner = WorkerRunner(handle_sigint=False)
        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        try:
            # Twilio usually supplies 20 ms. Three pieces form two 30 ms Krisp frames.
            source = b"\x12\x34" * 320 + b"\x56\x78" * 320 + b"\x9a\xbc" * 320
            for offset in range(0, len(source), 640):
                await worker.queue_frames(
                    [InputAudioRawFrame(source[offset : offset + 640], 16000, 1)]
                )
            expected_packets = [source[:960], source[960:]]
            for packet in expected_packets:
                self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), packet)
            self.assertEqual(json.loads(socket.hello)["model"], "VIVA-tel")
            self.assertTrue(stt.audio.empty())
            self.assertTrue(vad.audio.empty())

            # Deliver audio without providing more input frames to drive receipt.
            for index, packet in enumerate(expected_packets):
                cleaned = bytes([index]) * len(packet)
                socket.reply.put_nowait(cleaned)
                self.assertEqual(
                    await asyncio.wait_for(stt.audio.get(), 1), packet if split else cleaned
                )
                self.assertEqual(await asyncio.wait_for(vad.audio.get(), 1), cleaned)
        finally:
            await runner.cancel()
            await asyncio.wait_for(running, 2)
        self.assertTrue(socket.closed)

    async def test_bad_cloud_frame_cancels_call(self) -> None:
        socket = FakeSocket()
        cfg = KrispApiConfig(sample_rate=8000)
        tap = AudioTap()

        async def open_audio(_config: KrispApiConfig, _token: str) -> FakeSocket:
            return socket

        isolation = CloudIsolationInput(
            cfg, split=False, token=lambda: "test", open_socket=open_audio
        )
        worker = PipelineWorker(
            Pipeline([isolation, tap]),
            enable_rtvi=False,
            params=PipelineParams(audio_in_sample_rate=8000),
            processor_unusable_policy=ProcessorUnusablePolicy.CANCEL,
        )
        runner = WorkerRunner(handle_sigint=False)
        errors: list[ErrorFrame] = []

        @worker.event_handler("on_pipeline_error")
        async def on_failure(_worker: PipelineWorker, error: ErrorFrame) -> None:
            errors.append(error)

        await runner.add_workers(worker)
        running = asyncio.create_task(runner.run())
        try:
            await worker.queue_frames([InputAudioRawFrame(bytes(480), 8000, 1)])
            self.assertEqual(await asyncio.wait_for(socket.sent.get(), 1), bytes(480))
            socket.reply.put_nowait(bytes(478))
            await asyncio.wait_for(running, 2)
        finally:
            if not running.done():
                await runner.cancel()
                await asyncio.wait_for(running, 2)
        self.assertTrue(socket.closed)
        self.assertTrue(tap.audio.empty())
        self.assertEqual(len(errors), 1)
        self.assertFalse(isolation.is_usable)
