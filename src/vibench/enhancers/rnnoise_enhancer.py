from __future__ import annotations

from typing import Any

import numpy as np

from vibench.audio import AudioClip, match_length, resample
from vibench.enhancers.base import ENHANCERS

_RNNOISE_SR = 48000
# RNNoise output lags its input by a constant 20 ms (measured by cross-correlation against
# the clean reference on all 168 controlled mixes). Remove it so the output stays aligned
# with the input timeline used by the segment labels, the VAD simulator and SI-SDR/STOI.
_DELAY_S = 0.020


class RNNoiseEnhancer:
    """Xiph RNNoise (BSD-3-Clause) through the low-level pyrnnoise binding.

    RNNoise runs at 48 kHz in 480-sample (10 ms) frames; we resample in and out.
    """

    name = "rnnoise"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        from pyrnnoise.rnnoise import FRAME_SIZE, create, destroy, process_mono_frame

        hi = resample(clip.samples, clip.sample_rate, _RNNOISE_SR)
        pcm = (np.clip(hi, -1.0, 1.0) * 32767.0).astype(np.int16)
        state = create()
        try:
            frames = [
                process_mono_frame(state, pcm[i : i + FRAME_SIZE])[0]
                for i in range(0, len(pcm), FRAME_SIZE)
            ]
        finally:
            destroy(state)
        out = (
            np.concatenate(frames).astype(np.float32) / 32768.0
            if frames
            else np.zeros(0, dtype=np.float32)
        )
        low = resample(out, _RNNOISE_SR, clip.sample_rate)
        delay = round(_DELAY_S * clip.sample_rate)
        low = np.concatenate([low[delay:], np.zeros(delay, dtype=np.float32)])
        return clip.with_samples(match_length(low, len(clip.samples)))


@ENHANCERS.register("rnnoise")
def _factory(**_: Any) -> RNNoiseEnhancer:
    return RNNoiseEnhancer()
