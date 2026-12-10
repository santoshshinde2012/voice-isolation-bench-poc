from __future__ import annotations

from pathlib import Path
from typing import Any

from vibench.audio import AudioClip, load_audio, match_length
from vibench.enhancers.base import ENHANCERS, EnhancerUnavailableError


class KrispReferenceEnhancer:
    """Looks up Krisp's published processed output for a clip. It runs no model.

    Only works for clips from the Krisp dataset, whose metadata carries ``ref:<model>`` paths.
    """

    general = False

    def __init__(self, model: str = "vi_2_5_default") -> None:
        self.model = model
        self.name = "krisp_reference"

    def enhance(self, clip: AudioClip) -> AudioClip:
        ref = clip.meta.get(f"ref:{self.model}")
        if not ref or not Path(ref).exists():
            raise EnhancerUnavailableError(f"no Krisp reference output for {clip.key}")
        out = load_audio(Path(ref), clip.sample_rate)
        return clip.with_samples(match_length(out, len(clip.samples)))


@ENHANCERS.register("krisp_reference")
def _factory(**kwargs: Any) -> KrispReferenceEnhancer:
    return KrispReferenceEnhancer(**kwargs)
