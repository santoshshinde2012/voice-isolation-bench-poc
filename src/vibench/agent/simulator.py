"""Turn-taking metrics from VAD regions and ground-truth segment labels.

The simulated agent speaks whenever the true target speaker is silent (secondary-only and
noise-only stretches). Any VAD onset there is a false trigger; one that lasts at least
``min_interrupt_s`` makes the agent stop talking, which is a false barge-in.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum

from vibench.agent.vad import SpeechRegion
from vibench.audio import Segment
from vibench.config import BargeInConfig


class AgentState(Enum):
    LISTENING = "listening"
    SPEAKING = "speaking"
    FLUSHING = "flushing"


@dataclass(frozen=True)
class TurnMetrics:
    false_triggers: int
    false_barge_ins: int
    non_target_seconds: float
    target_segments: int
    missed_target_segments: int
    target_seconds: float
    missed_target_seconds: float
    turn_start_delays: tuple[float, ...]

    @property
    def false_triggers_per_min(self) -> float:
        return (
            60.0 * self.false_triggers / self.non_target_seconds
            if self.non_target_seconds
            else float("nan")
        )

    @property
    def miss_rate(self) -> float:
        return (
            self.missed_target_seconds / self.target_seconds
            if self.target_seconds
            else float("nan")
        )


def _overlap(a0: float, a1: float, b0: float, b1: float) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def simulate(
    regions: Sequence[SpeechRegion], segments: Sequence[Segment], cfg: BargeInConfig
) -> TurnMetrics:
    tol = cfg.boundary_tolerance_s
    false_triggers = 0
    false_barge_ins = 0
    non_target_s = 0.0
    target_s = 0.0
    missed_s = 0.0
    target_n = 0
    missed_n = 0
    delays: list[float] = []
    for seg in segments:
        s0, s1 = seg.start + tol, seg.end - tol
        if s1 <= s0:
            continue
        if not seg.has_target:
            non_target_s += s1 - s0
            state = AgentState.SPEAKING
            for r in regions:
                onset = max(r.start, s0)
                if onset >= min(r.end, s1):
                    continue
                if r.start >= s0:  # an onset that happens inside the bystander-only stretch
                    false_triggers += 1
                if state is AgentState.SPEAKING and min(r.end, s1) - onset >= cfg.min_interrupt_s:
                    false_barge_ins += 1
                    state = AgentState.FLUSHING  # bot yields; stays yielded for this stretch
            continue
        target_n += 1
        seg_len = seg.end - seg.start
        target_s += seg_len
        covered = sum(_overlap(r.start, r.end, seg.start, seg.end) for r in regions)
        missed_s += max(0.0, seg_len - covered)
        if covered <= 0.0:
            missed_n += 1
        onsets = [
            max(r.start, seg.start) for r in regions if r.end > seg.start and r.start < seg.end
        ]
        if onsets:
            delays.append(max(0.0, min(onsets) - seg.start))
    return TurnMetrics(
        false_triggers,
        false_barge_ins,
        non_target_s,
        target_n,
        missed_n,
        target_s,
        missed_s,
        tuple(delays),
    )
