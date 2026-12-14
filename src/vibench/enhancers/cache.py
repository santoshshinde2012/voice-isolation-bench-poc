"""Enhanced-audio cache shared by the benchmark and the picker.

Each enhancer runs once per input. Outputs are written atomically (an interrupted run never
leaves a file that looks finished), so reruns spend no extra CPU or paid API time.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from vibench.audio import AudioClip, FloatArray, load_audio, save_audio
from vibench.enhancers.base import (
    Enhancer,
    EnhancerUnavailableError,
    RemoteEnhancer,
    checked_enhance,
)
from vibench.enhancers.raw import RAW


class EnhancedAudioCache:
    def __init__(
        self,
        root: Path,
        sample_rate: int,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.root = root
        self.sr = sample_rate
        self._clock = clock
        self._warmed: set[str] = set()

    def path(self, enhancer: Enhancer, key: str) -> Path:
        return self.root / enhancer.name / f"{key.replace('/', '__')}.wav"

    def has(self, enhancer: Enhancer, key: str) -> bool:
        return enhancer.name == RAW or self.path(enhancer, key).exists()

    def get(
        self,
        enhancer: Enhancer,
        clip: AudioClip,
        key: str | None = None,
        *,
        cache_only: bool = False,
    ) -> tuple[FloatArray, float]:
        """Return the enhanced audio and its real-time factor (NaN when it was not timed, for
        example for a reference lookup or a cache file without timing). Cache-only reads
        never invoke the enhancer, even if the file disappears before the read."""
        if enhancer.name == RAW:
            return clip.samples, 0.0
        path = self.path(enhancer, key or clip.key)
        timing = path.with_suffix(".rtf")
        if path.exists():
            rtf = float(timing.read_text()) if timing.exists() else math.nan
            return load_audio(path, self.sr), rtf
        if cache_only or (not enhancer.general and isinstance(enhancer, RemoteEnhancer)):
            # In particular, a missing content digest must not fall back to a filename lookup.
            raise EnhancerUnavailableError(f"{enhancer.name}: no cached output for {clip.key}")
        self._warm_up(enhancer)
        t0 = self._clock()
        out = checked_enhance(enhancer, clip).samples
        elapsed = self._clock() - t0
        partial = path.with_name(path.stem + ".partial.wav")
        save_audio(partial, out, self.sr)
        partial.replace(path)
        rtf = elapsed / clip.duration if enhancer.general and clip.duration else math.nan
        timing.write_text(repr(rtf))
        return out, rtf

    def _warm_up(self, enhancer: Enhancer) -> None:
        """Run once on a short silent clip so model loading is not counted in timing.
        Remote, paid enhancers are never warmed up."""
        if (
            not enhancer.general
            or isinstance(enhancer, RemoteEnhancer)
            or enhancer.name in self._warmed
        ):
            return
        enhancer.enhance(AudioClip("warmup", np.zeros(self.sr, dtype=np.float32), self.sr))
        self._warmed.add(enhancer.name)
