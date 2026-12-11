"""Streaming simulation: run a whole-file enhancer chunk by chunk, the way voice-agent
frameworks feed it, and measure what that costs.

Many Python wrappers call an offline denoiser on independent 100 to 200 ms chunks. Recurrent
state and overlap-add buffers then restart at every chunk, which adds clicks at the chunk
edges and can change what the VAD and the speech-to-text hear. ``ChunkedEnhancer`` reproduces
that. With ``context_ms`` > 0 it also reproduces the usual fix: feed some past audio before
each chunk so the model is warmed up, then keep only the new part.

``lookahead_ms`` is the enhancer's own output delay. A live stream returns each chunk that
much later (that latency is reported separately), so it never loses the end of a chunk. A
whole-file wrapper that removes its delay would instead blank the last few milliseconds of
every chunk, so the simulation lets each chunk see that much future audio.
"""

from __future__ import annotations

import numpy as np

from vibench.audio import AudioClip, FloatArray, match_length
from vibench.enhancers.base import Enhancer, checked_enhance


class ChunkedEnhancer:
    """Wraps any ``Enhancer`` and keeps its contract (same rate, same length, float32)."""

    general = True

    def __init__(
        self,
        inner: Enhancer,
        chunk_ms: float,
        context_ms: float = 0.0,
        lookahead_ms: float = 0.0,
    ) -> None:
        if chunk_ms <= 0:
            raise ValueError("chunk_ms must be positive")
        if context_ms < 0 or lookahead_ms < 0:
            raise ValueError("context_ms and lookahead_ms must not be negative")
        self.inner = inner
        self.chunk_ms = chunk_ms
        self.context_ms = context_ms
        self.lookahead_ms = lookahead_ms
        self.name = chunked_name(inner.name, chunk_ms, context_ms, lookahead_ms)

    def enhance(self, clip: AudioClip) -> AudioClip:
        sr = clip.sample_rate
        chunk = max(1, round(self.chunk_ms * sr / 1000))
        context = round(self.context_ms * sr / 1000)
        ahead = round(self.lookahead_ms * sr / 1000)
        x = clip.samples
        parts: list[FloatArray] = []
        for start in range(0, len(x), chunk):
            end = min(len(x), start + chunk)
            lead = min(context, start)
            tail = min(ahead, len(x) - end)
            piece = clip.with_samples(x[start - lead : end + tail].astype(np.float32, copy=False))
            out = checked_enhance(self.inner, piece).samples
            parts.append(out[lead : lead + end - start])
        joined = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
        return clip.with_samples(match_length(joined.astype(np.float32), len(x)))


def chunked_name(
    inner: str, chunk_ms: float, context_ms: float = 0.0, lookahead_ms: float = 0.0
) -> str:
    name = f"{inner}@{chunk_ms:g}ms"
    name += f"+{context_ms:g}ms_context" if context_ms else ""
    return name + (f"+{lookahead_ms:g}ms_lookahead" if lookahead_ms else "")


#: Neighborhood on each side of a chunk edge used as the local reference, in ms.
EDGE_NEIGHBORHOOD_MS = 1.0


def boundary_jump_ratio(samples: FloatArray, sample_rate: int, chunk_ms: float) -> float:
    """How much bigger the sample-to-sample jump is at chunk edges than right next to them.

    About 1.0 means the edges are invisible; values well above 1 are clicks. Each edge is
    compared with the jumps within 1 ms on either side (the "mean boundary jump" idea used
    for block-streamed denoisers, made local so loudness and pitch do not matter).
    """
    chunk = max(1, round(chunk_ms * sample_rate / 1000))
    k = max(2, round(EDGE_NEIGHBORHOOD_MS * sample_rate / 1000))
    if len(samples) <= 2 * chunk:
        return float("nan")
    diff = np.abs(np.diff(samples.astype(np.float64)))
    edges = np.arange(chunk, len(samples), chunk) - 1  # diff[i] = x[i+1] - x[i]
    edges = edges[(edges >= k) & (edges + k < len(diff))]
    if not len(edges):
        return float("nan")
    offsets = np.concatenate([np.arange(-k, 0), np.arange(1, k + 1)])
    local = diff[edges[:, None] + offsets[None, :]].mean(axis=1)
    reference = float(local.sum())
    if reference <= 0.0:
        return float("nan")
    return float(diff[edges].sum()) / reference
