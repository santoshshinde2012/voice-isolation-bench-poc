"""Failover drill: stream a real call through ``ResilientEnhancer`` with injected faults.

The primary tier replays the saved live Krisp API output frame by frame (no new API time) and
fails the way a cloud dependency fails in production: a hard outage window (connection
errors) and occasional slow responses that exceed the timeout. The fallback is a local model
fed with warm-up context. The drill checks that every input frame comes out (zero dropped
frames), measures how quality moves during the outage, and records which tier served each
frame and the primary's circuit state for the failover timeline chart.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

from vibench.audio import AudioClip, FloatArray
from vibench.enhancers.base import Enhancer, checked_enhance
from vibench.enhancers.resilient import ResilienceSettings, ResilientEnhancer

START = "start"


class InjectedOutageError(ConnectionError):
    """Raised by the fault injector inside an outage window."""


@dataclass(frozen=True)
class FaultPlan:
    #: Outage windows as fractions of the call, for example ((0.35, 0.6),).
    outages: tuple[tuple[float, float], ...] = ((0.35, 0.6),)
    #: Every Nth call outside an outage answers late (0 disables).
    slow_every: int = 40
    slow_ms: float = 250.0

    def windows_s(self, duration_s: float) -> list[tuple[float, float]]:
        return [(a * duration_s, b * duration_s) for a, b in self.outages]


class FaultyReplay:
    """Primary tier: returns the saved output for each frame, with injected faults."""

    general = True

    def __init__(
        self,
        name: str,
        saved: FloatArray,
        sample_rate: int,
        plan: FaultPlan,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.name = name
        self._saved = saved
        self._sr = sample_rate
        self._windows = plan.windows_s(len(saved) / sample_rate)
        self._plan = plan
        self._sleep = sleep
        self.calls = 0

    def enhance(self, clip: AudioClip) -> AudioClip:
        self.calls += 1
        start = int(clip.meta[START])
        t = start / self._sr
        if any(a <= t < b for a, b in self._windows):
            raise InjectedOutageError("injected outage")
        if self._plan.slow_every and self.calls % self._plan.slow_every == 0:
            self._sleep(self._plan.slow_ms / 1000.0)
        piece = self._saved[start : start + len(clip.samples)]
        out = np.zeros(len(clip.samples), dtype=np.float32)
        out[: len(piece)] = piece
        return clip.with_samples(out)


class WarmContext:
    """Fallback tier: runs a local enhancer on the frame plus past audio, keeps the frame."""

    general = True

    def __init__(self, inner: Enhancer, full: FloatArray, context_samples: int) -> None:
        self.inner = inner
        self.name = inner.name
        self._full = full
        self._ctx = context_samples

    def enhance(self, clip: AudioClip) -> AudioClip:
        start = int(clip.meta[START])
        lead = min(self._ctx, start)
        window = self._full[start - lead : start + len(clip.samples)]
        out = checked_enhance(self.inner, clip.with_samples(window.astype(np.float32))).samples
        return clip.with_samples(out[lead : lead + len(clip.samples)])


@dataclass(frozen=True)
class DrillResult:
    output: FloatArray
    frames_in: int
    frames_out: int
    telemetry: dict[str, float | int]
    #: (time s, tier name, role, primary circuit state) per frame.
    timeline: list[tuple[float, str, str, str]]


class MediaClock:
    """Breaker clock that follows call time, so cool-downs are in seconds of audio."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def run_drill(
    key: str,
    raw: FloatArray,
    primary: Enhancer,
    fallbacks: Sequence[Enhancer],
    sample_rate: int,
    settings: ResilienceSettings,
    frame_ms: float,
    clock: MediaClock,
) -> DrillResult:
    frame = max(1, round(frame_ms * sample_rate / 1000))
    resilient = ResilientEnhancer([primary, *fallbacks], settings, clock=clock)
    roles = {primary.name: "primary", resilient.tiers[-1].name: "raw"}
    roles.update({f.name: "fallback" for f in fallbacks})
    parts: list[FloatArray] = []
    timeline: list[tuple[float, str, str, str]] = []
    frames_in = 0
    try:
        for start in range(0, len(raw), frame):
            frames_in += 1
            clock.t = start / sample_rate
            piece = raw[start : start + frame].astype(np.float32)
            clip = AudioClip(key, piece, sample_rate, {START: str(start)})
            out = resilient.enhance(clip)
            parts.append(out.samples)
            tier = resilient.last_tier
            state = resilient.breakers[0].state
            timeline.append((clock.t, tier, roles.get(tier, "fallback"), state))
    finally:
        resilient.close()
    t = resilient.telemetry
    output = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
    return DrillResult(
        output.astype(np.float32),
        frames_in,
        len(parts),
        {**t.as_dict(), **{f"served_{k}": v for k, v in t.served_by.items()}},
        timeline,
    )
