"""Enhancers that replay saved outputs instead of running a model or calling a paid API.

``CacheOnlyEnhancer`` lets enterprise checks reuse the live Krisp API outputs saved by the
benchmark without any chance of a new (paid) request: it raises ``EnhancerUnavailableError``
for any clip that is not in the cache.
"""

from __future__ import annotations

from pathlib import Path

from vibench.audio import AudioClip, load_audio, match_length
from vibench.enhancers.base import EnhancerUnavailableError


class CacheOnlyEnhancer:
    """Reads ``root/<name>/<key>.wav``; never computes anything."""

    #: Not general: it can only return audio that was produced earlier for the same key.
    general = False
    #: Preserve the remote service's native-stream treatment without enabling prefill.
    concurrency = 1

    def __init__(self, name: str, cache_root: Path) -> None:
        self.name = name
        self._dir = cache_root / name

    def path(self, key: str) -> Path:
        return self._dir / f"{key.replace('/', '__')}.wav"

    def has(self, key: str) -> bool:
        return self.path(key).exists()

    def enhance(self, clip: AudioClip) -> AudioClip:
        path = self.path(clip.key)
        if not path.exists():
            raise EnhancerUnavailableError(f"{self.name}: no cached output for {clip.key}")
        samples = load_audio(path, clip.sample_rate)
        return clip.with_samples(match_length(samples, len(clip.samples)))
