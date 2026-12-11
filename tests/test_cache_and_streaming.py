"""Enhanced-audio cache and the chunk-by-chunk streaming simulation."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest

from vibench.audio import AudioClip, FloatArray
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.raw import RawEnhancer
from vibench.streaming import ChunkedEnhancer, boundary_jump_ratio, chunked_name

SR = 16000


class Halve:
    name = "halve"
    general = True

    def __init__(self) -> None:
        self.calls: list[int] = []

    def enhance(self, clip: AudioClip) -> AudioClip:
        self.calls.append(len(clip.samples))
        return clip.with_samples((clip.samples * 0.5).astype(np.float32))


class Remote(Halve):
    name = "remote"
    concurrency = 2


class SlowStart:
    """A stateful model in miniature: its gain ramps up from zero over the first 100 ms of
    every call, the way a recurrent model needs time before its state settles."""

    name = "slow_start"
    general = True

    def enhance(self, clip: AudioClip) -> AudioClip:
        ramp = np.minimum(1.0, np.arange(len(clip.samples)) / (0.1 * SR))
        return clip.with_samples((clip.samples * ramp).astype(np.float32))


def _tone(seconds: float = 2.0) -> FloatArray:
    t = np.arange(int(seconds * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 173.3 * t)).astype(np.float32)


def test_cache_runs_once_and_writes_atomically(tmp_path: Path) -> None:
    clock = iter([0.0, 0.5])
    cache = EnhancedAudioCache(tmp_path, SR, clock=lambda: next(clock))
    enh = Halve()
    clip = AudioClip("a/b", _tone(1.0), SR)
    out, rtf = cache.get(enh, clip)
    # one warm-up call on 1 s of silence, then the timed call
    assert enh.calls == [SR, SR]
    assert rtf == pytest.approx(0.5)
    assert cache.path(enh, "a/b").name == "a__b.wav"
    assert not list(tmp_path.rglob("*.partial.wav"))
    again, rtf2 = cache.get(enh, clip)
    assert enh.calls == [SR, SR]  # served from the cache
    assert np.allclose(again, out, atol=1e-4) and rtf2 == pytest.approx(0.5)


def test_raw_is_never_cached_and_remote_is_never_warmed(tmp_path: Path) -> None:
    cache = EnhancedAudioCache(tmp_path, SR)
    clip = AudioClip("k", _tone(0.5), SR)
    out, rtf = cache.get(RawEnhancer(), clip)
    assert out is clip.samples and rtf == 0.0 and not list(tmp_path.rglob("*.wav"))
    remote = Remote()
    cache.get(remote, clip)
    assert remote.calls == [len(clip.samples)]  # no warm-up: it would cost money
    assert cache.has(remote, "k") and cache.has(RawEnhancer(), "anything")


def test_rtf_is_nan_without_timing_file(tmp_path: Path) -> None:
    cache = EnhancedAudioCache(tmp_path, SR)
    enh = Halve()
    cache.get(enh, AudioClip("k", _tone(0.5), SR))
    cache.path(enh, "k").with_suffix(".rtf").unlink()
    _, rtf = cache.get(enh, AudioClip("k", _tone(0.5), SR))
    assert math.isnan(rtf)


def test_chunked_enhancer_keeps_the_contract_and_is_exact_for_stateless_models() -> None:
    clip = AudioClip("k", _tone(1.03), SR)
    chunked = ChunkedEnhancer(Halve(), chunk_ms=200)
    out = chunked.enhance(clip)
    assert out.samples.shape == clip.samples.shape and out.samples.dtype == np.float32
    assert np.allclose(out.samples, clip.samples * 0.5)
    assert chunked.name == "halve@200ms"
    assert chunked_name("dfn", 200, 1000) == "dfn@200ms+1000ms_context"


def test_restarting_state_per_chunk_hurts_and_context_fixes_it() -> None:
    clip = AudioClip("k", _tone(2.0), SR)
    whole = SlowStart().enhance(clip).samples
    naive = ChunkedEnhancer(SlowStart(), chunk_ms=200).enhance(clip).samples
    fixed = ChunkedEnhancer(SlowStart(), chunk_ms=200, context_ms=200).enhance(clip).samples
    err = lambda x: float(np.mean(np.abs(x - whole)))  # noqa: E731
    assert err(naive) > 10 * max(err(fixed), 1e-6)
    assert boundary_jump_ratio(naive, SR, 200) > 3 * boundary_jump_ratio(whole, SR, 200)
    assert boundary_jump_ratio(fixed, SR, 200) < 1.5


class DelayRemoved:
    """Like a whole-file wrapper that removes a model delay: shift left, zero-fill the end."""

    name = "delayed"
    general = True
    delay = 320  # 20 ms

    def enhance(self, clip: AudioClip) -> AudioClip:
        x = clip.samples
        out = np.concatenate([x[self.delay :], np.zeros(self.delay, dtype=np.float32)])
        return clip.with_samples(out[: len(x)])


def test_lookahead_stops_delay_compensation_from_blanking_chunk_ends() -> None:
    clip = AudioClip("k", _tone(1.0), SR)
    whole = DelayRemoved().enhance(clip).samples
    blank = ChunkedEnhancer(DelayRemoved(), chunk_ms=200).enhance(clip).samples
    fixed = ChunkedEnhancer(DelayRemoved(), chunk_ms=200, lookahead_ms=20).enhance(clip).samples
    chunk = 3200
    assert np.all(blank[chunk - DelayRemoved.delay : chunk] == 0.0)  # end of chunk 1 lost
    assert np.allclose(fixed, whole)
    assert boundary_jump_ratio(fixed, SR, 200) < 1.5 < boundary_jump_ratio(blank, SR, 200)
    assert (
        ChunkedEnhancer(DelayRemoved(), 200, 1000, 20).name
        == "delayed@200ms+1000ms_context+20ms_lookahead"
    )


def test_boundary_ratio_is_about_one_for_smooth_audio_and_nan_when_too_short() -> None:
    assert boundary_jump_ratio(_tone(2.0), SR, 200) == pytest.approx(1.0, abs=0.1)
    assert math.isnan(boundary_jump_ratio(_tone(0.3), SR, 200))
    assert math.isnan(boundary_jump_ratio(np.zeros(SR, dtype=np.float32), SR, 30))


def test_chunked_enhancer_rejects_bad_sizes() -> None:
    with pytest.raises(ValueError):
        ChunkedEnhancer(Halve(), chunk_ms=0)
    with pytest.raises(ValueError):
        ChunkedEnhancer(Halve(), chunk_ms=20, context_ms=-1)
    with pytest.raises(ValueError):
        ChunkedEnhancer(Halve(), chunk_ms=20, lookahead_ms=-1)
