"""Enhancer interfaces and the output contract every enhancer must keep."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np

from vibench.audio import AudioClip
from vibench.registry import Registry


class EnhancerUnavailableError(RuntimeError):
    """Raised when an enhancer cannot process a given clip (for example, no reference output)."""


class EnhancerContractError(RuntimeError):
    """Raised when an enhancer returns audio that breaks the ``Enhancer`` contract."""


@runtime_checkable
class Enhancer(Protocol):
    """Takes a mono clip and returns a cleaned mono clip with the same sample rate, the same
    number of samples (time-aligned with the input) and finite float32 samples.

    It raises ``EnhancerUnavailableError`` when it cannot process this clip at all; any other
    exception means it tried and failed.
    """

    name: str
    #: True when the enhancer can process arbitrary audio (not only precomputed references).
    general: bool

    def enhance(self, clip: AudioClip) -> AudioClip: ...


@runtime_checkable
class RemoteEnhancer(Enhancer, Protocol):
    """An enhancer backed by a paid network service. Callers may run up to ``concurrency``
    sessions in parallel and must not spend audio on warm-up runs. A replay has
    ``general=False`` and only serves previously saved outputs."""

    concurrency: int


def checked_enhance(enhancer: Enhancer, clip: AudioClip) -> AudioClip:
    """Run ``enhancer`` and enforce the contract, so a bad plugin fails loudly at the source
    instead of skewing VAD timing or WER further down the pipeline."""
    out = enhancer.enhance(clip)
    who = f"enhancer '{enhancer.name}'"
    if out.sample_rate != clip.sample_rate:
        raise EnhancerContractError(
            f"{who} changed the sample rate from {clip.sample_rate} to {out.sample_rate} Hz"
        )
    samples = np.asarray(out.samples)
    if samples.ndim != 1:
        raise EnhancerContractError(f"{who} returned {samples.ndim}-D audio; expected mono")
    if len(samples) != len(clip.samples):
        raise EnhancerContractError(
            f"{who} returned {len(samples)} samples for a {len(clip.samples)}-sample input"
        )
    if not np.all(np.isfinite(samples)):
        raise EnhancerContractError(f"{who} returned NaN or infinite samples")
    return out.with_samples(samples.astype(np.float32, copy=False))


ENHANCERS: Registry[Enhancer] = Registry("enhancer")
