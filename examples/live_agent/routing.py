"""One per-call isolation filter with separate STT and voice-detection routes."""

from __future__ import annotations

from dataclasses import replace

from pipecat.audio.filters.base_audio_filter import BaseAudioFilter
from pipecat.frames.frames import Frame, InputAudioRawFrame
from pipecat.processors.frame_processor import FrameDirection, FrameProcessor, FrameProcessorSetup

_ISOLATED_AUDIO = "vibench.isolated_audio"


def copy_audio_frame(frame: InputAudioRawFrame, audio: bytes) -> InputAudioRawFrame:
    updated = replace(frame, audio=audio)
    updated.pts = frame.pts
    updated.metadata.update(frame.metadata)
    updated.transport_source = frame.transport_source
    updated.transport_destination = frame.transport_destination
    return updated


def isolated_frame(frame: InputAudioRawFrame, cleaned: bytes, *, split: bool) -> InputAudioRawFrame:
    if not split:
        return copy_audio_frame(frame, cleaned)
    frame.metadata[_ISOLATED_AUDIO] = cleaned
    return frame


class IsolationInput(FrameProcessor):
    """Send cleaned audio to STT, or attach it for downstream voice detection."""

    def __init__(self, audio_filter: BaseAudioFilter, *, split: bool) -> None:
        super().__init__()
        self._filter = audio_filter
        self._split = split
        self._raw = bytearray()
        self._rate = 0

    async def setup(self, setup: FrameProcessorSetup) -> None:
        await super().setup(setup)
        self._rate = setup.audio_in_sample_rate
        try:
            await self._filter.start(self._rate)
        except Exception:
            await self._filter.stop()
            raise

    async def cleanup(self) -> None:
        try:
            await self._filter.stop()
        finally:
            self._raw.clear()
            await super().cleanup()

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if not isinstance(frame, InputAudioRawFrame) or direction != FrameDirection.DOWNSTREAM:
            await self.push_frame(frame, direction)
            return
        if frame.num_channels != 1 or frame.sample_rate != self._rate:
            await self.push_error(
                "Krisp isolation requires mono audio at the configured input rate.",
                force_treat_as_permanent=True,
            )
            return
        if self._split:
            self._raw.extend(frame.audio)
        try:
            isolated = await self._filter.filter(frame.audio)
        except Exception as exc:
            await self.push_error(
                "Krisp isolation failed.", exception=exc, force_treat_as_permanent=True
            )
            return
        if not isolated:
            # The SDK buffers partial frames until a complete model frame is available.
            return
        if not self._split:
            await self.push_frame(isolated_frame(frame, isolated, split=False), direction)
            return
        if len(isolated) > len(self._raw):
            raise ValueError("Isolation emitted more audio than the transport provided.")
        routed = copy_audio_frame(frame, bytes(self._raw[: len(isolated)]))
        del self._raw[: len(isolated)]
        await self.push_frame(isolated_frame(routed, isolated, split=True), direction)


class IsolatedTurnInput(FrameProcessor):
    """Select the isolated PCM on input frames passed through by STT."""

    async def process_frame(self, frame: Frame, direction: FrameDirection) -> None:
        await super().process_frame(frame, direction)
        if isinstance(frame, InputAudioRawFrame) and direction == FrameDirection.DOWNSTREAM:
            isolated = frame.metadata.pop(_ISOLATED_AUDIO, None)
            if not isinstance(isolated, bytes):
                raise ValueError("Split routing requires STT to pass through its audio input.")
            frame = copy_audio_frame(frame, isolated)
        await self.push_frame(frame, direction)
