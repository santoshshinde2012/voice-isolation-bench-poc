"""Enhancer interface."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from vibench.audio import AudioClip
from vibench.registry import Registry


class EnhancerUnavailableError(RuntimeError):
    """Raised when an enhancer cannot process a given clip (for example, no reference output)."""


@runtime_checkable
class Enhancer(Protocol):
    """Takes a mono 16 kHz clip and returns a cleaned mono 16 kHz clip of the same length."""

    name: str
    #: True when the enhancer can process arbitrary audio (not only precomputed references).
    general: bool

    def enhance(self, clip: AudioClip) -> AudioClip: ...


ENHANCERS: Registry[Enhancer] = Registry("enhancer")
