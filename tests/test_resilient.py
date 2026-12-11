"""Circuit breaker, fallback chain and the failover drill (no network, no models)."""

from __future__ import annotations

import time

import numpy as np
import pytest

from vibench.audio import AudioClip, FloatArray
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError, checked_enhance
from vibench.enhancers.resilient import (
    CLOSED,
    HALF_OPEN,
    OPEN,
    CircuitBreaker,
    ResilienceSettings,
    ResilientEnhancer,
)
from vibench.resilience_drill import (
    FaultPlan,
    FaultyReplay,
    MediaClock,
    WarmContext,
    run_drill,
)

SR = 16000


class Clock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


class Scale:
    general = True

    def __init__(self, name: str, gain: float) -> None:
        self.name = name
        self.gain = gain
        self.calls = 0

    def enhance(self, clip: AudioClip) -> AudioClip:
        self.calls += 1
        return clip.with_samples((clip.samples * self.gain).astype(np.float32))


class Flaky(Scale):
    """Fails while ``down`` is True; ``mode`` picks how."""

    def __init__(self, mode: str = "error") -> None:
        super().__init__("cloud", 0.5)
        self.down = True
        self.mode = mode

    def enhance(self, clip: AudioClip) -> AudioClip:
        self.calls += 1
        if self.down:
            if self.mode == "slow":
                time.sleep(0.2)
            elif self.mode == "short":
                return clip.with_samples(clip.samples[:-1])
            elif self.mode == "unavailable":
                raise EnhancerUnavailableError("no")
            else:
                raise ConnectionError("down")
        return clip.with_samples((clip.samples * self.gain).astype(np.float32))


def _clip(n: int = 320) -> AudioClip:
    return AudioClip("k", np.full(n, 0.4, dtype=np.float32), SR)


def test_breaker_opens_after_threshold_then_half_open_then_closes() -> None:
    clock = Clock()
    b = CircuitBreaker(failure_threshold=2, reset_after_s=5.0, clock=clock)
    b.record_failure()
    assert b.state == CLOSED and b.allow()
    b.record_failure()
    assert b.state == OPEN and not b.allow() and b.opens == 1
    clock.t = 5.0
    assert b.state == HALF_OPEN and b.allow()
    b.record_failure()  # failed probe opens again immediately
    assert b.state == OPEN and b.opens == 2
    clock.t = 10.0
    b.record_success()
    assert b.state == CLOSED


def test_breaker_rejects_bad_settings() -> None:
    with pytest.raises(ValueError):
        CircuitBreaker(failure_threshold=0)
    with pytest.raises(ValueError):
        ResilienceSettings(timeout_ms=0)
    with pytest.raises(ValueError):
        ResilientEnhancer([])


def test_primary_serves_when_healthy_and_is_a_valid_enhancer() -> None:
    primary = Scale("cloud", 0.5)
    r = ResilientEnhancer([primary, Scale("local", 0.25)])
    assert isinstance(r, Enhancer)
    out = checked_enhance(r, _clip())  # Liskov: the decorator keeps the contract
    assert np.allclose(out.samples, 0.2)
    assert r.telemetry.primary_ok == 1 and r.telemetry.fallbacks == 0
    assert r.tiers[-1].name == "raw"  # passthrough is always the safety net
    r.close()


@pytest.mark.parametrize("mode", ["error", "short", "unavailable"])
def test_failures_and_contract_breaks_fall_back(mode: str) -> None:
    r = ResilientEnhancer([Flaky(mode), Scale("local", 0.25)])
    out = r.enhance(_clip())
    assert np.allclose(out.samples, 0.1) and len(out.samples) == 320
    assert r.telemetry.fallbacks == 1 and r.telemetry.errors == 1
    assert r.last_tier == "local"
    r.close()


def test_timeout_falls_back_within_the_timeout() -> None:
    r = ResilientEnhancer([Flaky("slow"), Scale("local", 0.25)], ResilienceSettings(timeout_ms=30))
    t0 = time.perf_counter()
    out = r.enhance(_clip())
    assert time.perf_counter() - t0 < 0.15
    assert np.allclose(out.samples, 0.1)
    assert r.telemetry.timeouts == 1
    r.close()


def test_timeout_grows_with_audio_length() -> None:
    s = ResilienceSettings(timeout_ms=100, timeout_rtf=1.5)
    assert s.timeout_s(10.0) == pytest.approx(15.1)


def test_circuit_opens_short_circuits_and_recovers() -> None:
    clock = Clock()
    cloud = Flaky()
    r = ResilientEnhancer(
        [cloud, Scale("local", 0.25)],
        ResilienceSettings(timeout_ms=100, failure_threshold=2, reset_after_s=3.0),
        clock=clock,
    )
    for _ in range(5):
        r.enhance(_clip())
    t = r.telemetry
    assert cloud.calls == 2  # the open circuit stops calls to the dead tier
    assert t.circuit_opens == 1 and t.short_circuits == 3 and t.fallbacks == 5
    cloud.down = False
    clock.t = 3.0  # cool-down over: one probe, which succeeds and closes the circuit
    out = r.enhance(_clip())
    assert np.allclose(out.samples, 0.2) and r.breakers[0].state == CLOSED
    assert t.primary_ok == 1 and t.calls == 6
    assert t.served_by == {"local": 5, "cloud": 1}
    assert t.p95_ms >= t.p50_ms >= 0
    assert t.as_dict()["fallback_rate"] == pytest.approx(5 / 6, abs=1e-3)
    r.close()


def test_raw_passthrough_when_every_tier_fails() -> None:
    r = ResilientEnhancer([Flaky(), Flaky()])
    out = r.enhance(_clip())
    assert np.allclose(out.samples, 0.4) and r.last_tier == "raw"
    r.close()


def _tone(seconds: float) -> FloatArray:
    t = np.arange(int(seconds * SR)) / SR
    return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_drill_keeps_every_frame_and_records_failover() -> None:
    raw = _tone(10.0)
    saved = (raw * 0.5).astype(np.float32)
    plan = FaultPlan(outages=((0.3, 0.6),), slow_every=0)
    primary = FaultyReplay("krisp_api", saved, SR, plan, sleep=lambda _s: None)
    fallback = WarmContext(Scale("rnnoise", 0.25), raw, SR // 2)
    settings = ResilienceSettings(timeout_ms=500, failure_threshold=2, reset_after_s=1.0)
    res = run_drill("k", raw, primary, [fallback], SR, settings, 200.0, MediaClock())
    assert res.frames_in == res.frames_out == 50
    assert len(res.output) == len(raw)
    roles = [role for _, _, role, _ in res.timeline]
    assert roles[0] == "primary" and "fallback" in roles and roles[-1] == "primary"
    states = {state for *_, state in res.timeline}
    assert {"closed", "open"} <= states
    # Outside the outage the primary's own output comes through; inside it the fallback's.
    assert np.allclose(res.output[:SR], saved[:SR])
    mid = int(4.5 * SR)
    assert np.allclose(res.output[mid : mid + 100], raw[mid : mid + 100] * 0.25)
    assert res.telemetry["circuit_opens"] >= 1 and res.telemetry["fallbacks"] > 0


def test_faulty_replay_stalls_every_nth_call() -> None:
    stalls: list[float] = []
    raw = _tone(1.0)
    plan = FaultPlan(outages=(), slow_every=2, slow_ms=50)
    rep = FaultyReplay("p", raw, SR, plan, sleep=stalls.append)
    for i in range(4):
        rep.enhance(AudioClip("k", raw[:160], SR, {"start": str(i * 160)}))
    assert stalls == [0.05, 0.05]
