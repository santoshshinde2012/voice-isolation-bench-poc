from __future__ import annotations

from typing import Any

from vibench.audio import AudioClip
from vibench.enhancers.base import ENHANCERS

#: Registry name of the pass-through baseline.
RAW = "raw"


class RawEnhancer:
    """Baseline: returns the input unchanged."""

    name = RAW
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        return clip


@ENHANCERS.register(RAW)
def _factory(**_: Any) -> RawEnhancer:
    return RawEnhancer()
