from __future__ import annotations

from typing import Any

import numpy as np

from vibench.audio import AudioClip, match_length, resample
from vibench.enhancers.base import ENHANCERS


class DeepFilterNetEnhancer:
    """DeepFilterNet3 (default model of the ``deepfilternet`` package), CPU, 48 kHz."""

    name = "deepfilternet"
    general = True

    def __init__(self) -> None:
        self._model: Any = None
        self._state: Any = None

    def _load(self) -> None:
        if self._model is None:
            from df.enhance import init_df

            self._model, self._state, _ = init_df(log_level="WARNING", log_file=None)

    def enhance(self, clip: AudioClip) -> AudioClip:
        import torch
        from df.enhance import enhance

        self._load()
        df_sr = int(self._state.sr())
        hi = resample(clip.samples, clip.sample_rate, df_sr)
        with torch.no_grad():
            out = enhance(self._model, self._state, torch.from_numpy(hi).unsqueeze(0))
        low = resample(
            np.asarray(out.squeeze(0).numpy(), dtype=np.float32), df_sr, clip.sample_rate
        )
        return clip.with_samples(match_length(low, len(clip.samples)))


@ENHANCERS.register("deepfilternet")
def _factory(**_: Any) -> DeepFilterNetEnhancer:
    return DeepFilterNetEnhancer()
