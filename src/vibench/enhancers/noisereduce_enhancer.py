from __future__ import annotations

from typing import Any

import numpy as np

from vibench.audio import AudioClip
from vibench.enhancers.base import ENHANCERS


class NoiseReduceEnhancer:
    """Spectral gating (non-stationary mode) from the noisereduce package. No neural network."""

    name = "noisereduce"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        import noisereduce as nr

        out = nr.reduce_noise(y=clip.samples, sr=clip.sample_rate, stationary=False)
        return clip.with_samples(np.asarray(out, dtype=np.float32))


@ENHANCERS.register("noisereduce")
def _factory(**_: Any) -> NoiseReduceEnhancer:
    return NoiseReduceEnhancer()
