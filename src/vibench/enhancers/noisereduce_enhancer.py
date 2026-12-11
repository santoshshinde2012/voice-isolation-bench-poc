from __future__ import annotations

from typing import Any

import numpy as np

from vibench.audio import AudioClip, match_length
from vibench.enhancers.base import ENHANCERS


class NoiseReduceEnhancer:
    """Spectral gating (non-stationary mode) from the noisereduce package. No neural network."""

    name = "noisereduce"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        import noisereduce as nr

        # Digital silence makes the spectral gate divide 0 by 0; silence in means silence out.
        with np.errstate(invalid="ignore", divide="ignore"):
            out = nr.reduce_noise(y=clip.samples, sr=clip.sample_rate, stationary=False)
        out = np.nan_to_num(np.asarray(out, dtype=np.float32), nan=0.0, posinf=0.0, neginf=0.0)
        return clip.with_samples(match_length(out, len(clip.samples)))


@ENHANCERS.register("noisereduce")
def _factory(**_: Any) -> NoiseReduceEnhancer:
    return NoiseReduceEnhancer()
