from __future__ import annotations

import numpy as np
import pytest

from vibench.agent.simulator import simulate
from vibench.agent.vad import SpeechRegion, gate_audio, merge_regions, probs_to_regions
from vibench.audio import Segment
from vibench.config import BargeInConfig, VADConfig

FRAME = 0.032
VCFG = VADConfig(threshold=0.5, min_silence_s=0.1, min_speech_s=0.05, speech_pad_s=0.0)
BCFG = BargeInConfig(min_interrupt_s=0.3, boundary_tolerance_s=0.0)


def _probs(pattern: list[tuple[float, float]]) -> list[float]:
    out: list[float] = []
    for value, seconds in pattern:
        out += [value] * round(seconds / FRAME)
    return out


def test_probs_to_regions_basic():
    regions = probs_to_regions(_probs([(0.0, 1.0), (0.9, 1.0), (0.0, 1.0)]), FRAME, VCFG)
    assert len(regions) == 1
    assert regions[0].start == pytest.approx(1.0, abs=FRAME)
    assert regions[0].end == pytest.approx(2.0, abs=FRAME)


def test_short_dips_do_not_split_a_region():
    regions = probs_to_regions(_probs([(0.9, 0.5), (0.0, 0.064), (0.9, 0.5)]), FRAME, VCFG)
    assert len(regions) == 1


def test_too_short_blips_are_dropped():
    assert probs_to_regions(_probs([(0.0, 0.5), (0.9, 0.032), (0.0, 0.5)]), FRAME, VCFG) == []


def test_merge_regions():
    merged = merge_regions([SpeechRegion(2, 3), SpeechRegion(0, 1), SpeechRegion(0.5, 2.5)])
    assert merged == [SpeechRegion(0, 3)]


def test_gate_audio_zeros_outside_regions():
    x = np.ones(16000, dtype=np.float32)
    y = gate_audio(x, 16000, [SpeechRegion(0.25, 0.5)])
    assert y.sum() == pytest.approx(4000)
    assert y[0] == 0 and y[5000] == 1


SEGS = (
    Segment(0.0, 5.0, "primary"),
    Segment(5.0, 10.0, "secondary"),
    Segment(10.0, 15.0, "primary"),
)


def test_perfect_vad_has_no_false_triggers_or_misses():
    m = simulate([SpeechRegion(0.0, 5.0), SpeechRegion(10.0, 15.0)], SEGS, BCFG)
    assert m.false_triggers == 0 and m.false_barge_ins == 0
    assert m.miss_rate == pytest.approx(0.0)
    assert m.turn_start_delays == (0.0, 0.0)


def test_bystander_speech_causes_false_trigger_and_barge_in():
    regions = [
        SpeechRegion(0.0, 5.0),
        SpeechRegion(6.0, 7.0),
        SpeechRegion(8.0, 8.1),
        SpeechRegion(10.4, 15.0),
    ]
    m = simulate(regions, SEGS, BCFG)
    assert m.false_triggers == 2  # onsets at 6.0 and 8.0
    assert m.false_barge_ins == 1  # only one; the bot has already yielded
    assert m.turn_start_delays == (0.0, pytest.approx(0.4))
    assert m.false_triggers_per_min == pytest.approx(24.0)


def test_short_blip_triggers_but_does_not_barge_in():
    m = simulate([SpeechRegion(6.0, 6.1)], SEGS, BCFG)
    assert m.false_triggers == 1 and m.false_barge_ins == 0


def test_missed_target_segment():
    m = simulate([SpeechRegion(0.0, 5.0)], SEGS, BCFG)
    assert m.missed_target_segments == 1
    assert m.miss_rate == pytest.approx(0.5)
