"""Production reliability for any enhancer: timeout, circuit breaker and a fallback chain.

``ResilientEnhancer`` is a Decorator over the ``Enhancer`` protocol. It tries each tier in
order (for example a paid cloud isolator, then a local open-source model, then raw
passthrough) and always returns audio that keeps the ``Enhancer`` contract, so a vendor outage
or a slow network never drops a frame of the caller's audio. Each tier except the last sits
behind its own circuit breaker:

- closed: calls go through; ``failure_threshold`` failures in a row open the circuit.
- open: calls skip the tier for ``reset_after_s`` (no time is spent waiting on a dead tier).
- half-open: after the cool-down one probe call is allowed; success closes the circuit,
  failure opens it again.

Every call updates plain counters (``calls``, ``fallbacks``, ``timeouts``, ``circuit_opens``
and so on) and records its latency, so operators can alert on fallback rate and p95.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field

import numpy as np

from vibench.audio import AudioClip
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError, checked_enhance
from vibench.enhancers.raw import RawEnhancer

log = logging.getLogger(__name__)

Clock = Callable[[], float]

CLOSED = "closed"
OPEN = "open"
HALF_OPEN = "half_open"


class CircuitBreaker:
    """Consecutive-failure circuit breaker with a cool-down and a single half-open probe."""

    def __init__(
        self, failure_threshold: int = 3, reset_after_s: float = 5.0, clock: Clock = time.monotonic
    ) -> None:
        if failure_threshold < 1:
            raise ValueError("failure_threshold must be at least 1")
        if reset_after_s < 0:
            raise ValueError("reset_after_s must not be negative")
        self.failure_threshold = failure_threshold
        self.reset_after_s = reset_after_s
        self._clock = clock
        self._state = CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self.opens = 0

    @property
    def state(self) -> str:
        if self._state == OPEN and self._clock() - self._opened_at >= self.reset_after_s:
            self._state = HALF_OPEN
        return self._state

    def allow(self) -> bool:
        return self.state != OPEN

    def record_success(self) -> None:
        self._failures = 0
        self._state = CLOSED

    def record_failure(self) -> None:
        if self.state == HALF_OPEN:
            self._trip()
            return
        self._failures += 1
        if self._failures >= self.failure_threshold:
            self._trip()

    def _trip(self) -> None:
        self._state = OPEN
        self._opened_at = self._clock()
        self._failures = 0
        self.opens += 1


@dataclass
class Telemetry:
    """Counters for dashboards and alerts. ``served_by`` counts calls per tier name."""

    calls: int = 0
    primary_ok: int = 0
    fallbacks: int = 0
    timeouts: int = 0
    errors: int = 0
    short_circuits: int = 0
    circuit_opens: int = 0
    served_by: dict[str, int] = field(default_factory=dict)
    latencies_ms: list[float] = field(default_factory=list)

    def percentile_ms(self, q: float) -> float:
        if not self.latencies_ms:
            return math.nan
        return float(np.percentile(np.asarray(self.latencies_ms), q))

    @property
    def p50_ms(self) -> float:
        return self.percentile_ms(50)

    @property
    def p95_ms(self) -> float:
        return self.percentile_ms(95)

    @property
    def fallback_rate(self) -> float:
        return self.fallbacks / self.calls if self.calls else 0.0

    def as_dict(self) -> dict[str, float | int]:
        return {
            "calls": self.calls,
            "primary_ok": self.primary_ok,
            "fallbacks": self.fallbacks,
            "timeouts": self.timeouts,
            "errors": self.errors,
            "short_circuits": self.short_circuits,
            "circuit_opens": self.circuit_opens,
            "fallback_rate": round(self.fallback_rate, 4),
            "p50_ms": round(self.p50_ms, 2) if self.latencies_ms else math.nan,
            "p95_ms": round(self.p95_ms, 2) if self.latencies_ms else math.nan,
        }


@dataclass(frozen=True)
class ResilienceSettings:
    """Per-call timeout for every tier but the last, and the breaker settings.

    The timeout is ``timeout_ms`` plus ``timeout_rtf`` seconds per second of audio in the call,
    so the same wrapper suits 20 ms frames (``timeout_rtf`` 0) and whole files sent to a
    real-time-paced API (``timeout_rtf`` above 1)."""

    timeout_ms: float = 100.0
    failure_threshold: int = 3
    reset_after_s: float = 5.0
    timeout_rtf: float = 0.0

    def __post_init__(self) -> None:
        if self.timeout_ms <= 0:
            raise ValueError("timeout_ms must be positive")
        if self.timeout_rtf < 0:
            raise ValueError("timeout_rtf must not be negative")

    def timeout_s(self, audio_s: float) -> float:
        return self.timeout_ms / 1000.0 + self.timeout_rtf * audio_s


class ResilientEnhancer:
    """Decorator: tries ``tiers`` in order and keeps the ``Enhancer`` contract.

    The last tier is the safety net and runs without a timeout or breaker; when none is given,
    raw passthrough is appended, so ``enhance`` never raises for a valid clip.
    """

    general = True

    def __init__(
        self,
        tiers: Sequence[Enhancer],
        settings: ResilienceSettings | None = None,
        *,
        clock: Clock = time.monotonic,
        timer: Clock = time.perf_counter,
        max_workers: int = 4,
    ) -> None:
        if not tiers:
            raise ValueError("ResilientEnhancer needs at least one tier")
        chain = list(tiers)
        if not isinstance(chain[-1], RawEnhancer):
            chain.append(RawEnhancer())
        self.tiers: tuple[Enhancer, ...] = tuple(chain)
        self.settings = settings or ResilienceSettings()
        self.breakers = [
            CircuitBreaker(self.settings.failure_threshold, self.settings.reset_after_s, clock)
            for _ in self.tiers[:-1]
        ]
        self.telemetry = Telemetry()
        self.name = f"resilient({'>'.join(t.name for t in self.tiers)})"
        self._timer = timer
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="resilient")
        #: Name of the tier that served the most recent call.
        self.last_tier = ""

    def _call(self, tier: Enhancer, clip: AudioClip) -> AudioClip:
        future = self._pool.submit(checked_enhance, tier, clip)
        return future.result(timeout=self.settings.timeout_s(clip.duration))

    def enhance(self, clip: AudioClip) -> AudioClip:
        t = self.telemetry
        t.calls += 1
        start = self._timer()
        out: AudioClip | None = None
        served = ""
        for i, tier in enumerate(self.tiers[:-1]):
            breaker = self.breakers[i]
            if not breaker.allow():
                t.short_circuits += 1
                continue
            opens_before = breaker.opens
            try:
                out = self._call(tier, clip)
            except FutureTimeout:
                t.timeouts += 1
                breaker.record_failure()
            except EnhancerUnavailableError:
                t.errors += 1
                breaker.record_failure()
            except Exception as exc:  # any failure of one tier must not reach the caller
                t.errors += 1
                breaker.record_failure()
                log.warning("tier failed", extra={"tier": tier.name, "error": type(exc).__name__})
            else:
                breaker.record_success()
                served = tier.name
                break
            finally:
                t.circuit_opens += breaker.opens - opens_before
        if out is None:
            last = self.tiers[-1]
            out = checked_enhance(last, clip)
            served = last.name
        if served == self.tiers[0].name:
            t.primary_ok += 1
        else:
            t.fallbacks += 1
        t.served_by[served] = t.served_by.get(served, 0) + 1
        t.latencies_ms.append((self._timer() - start) * 1000.0)
        self.last_tier = served
        return out

    def states(self) -> dict[str, str]:
        return {tier.name: b.state for tier, b in zip(self.tiers, self.breakers, strict=False)}

    def close(self) -> None:
        self._pool.shutdown(wait=False, cancel_futures=True)
