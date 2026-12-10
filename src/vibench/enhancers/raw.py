from __future__ import annotations

from typing import Any

from vibench.audio import AudioClip
from vibench.enhancers.base import ENHANCERS


class RawEnhancer:
    """Baseline: returns the input unchanged."""

    name = "raw"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        return clip


@ENHANCERS.register("raw")
def _factory(**_: Any) -> RawEnhancer:
    return RawEnhancer()
