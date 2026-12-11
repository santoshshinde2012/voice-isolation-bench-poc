import math

import numpy as np
import pytest

from vibench.agent.vad import SpeechRegion
from vibench.audio import Segment
from vibench.config import BargeInConfig, VADConfig
from vibench.picker import diagnostics as diag
from vibench.transcribe.base import Word

SR = 16000


def tone(seconds: float, amp: float = 0.1, hz: float = 440.0) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    return (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def test_onset_loss_detects_clipped_turn_start() -> None:
    raw = tone(2.0)
    seg = [Segment(0.5, 1.5, "primary")]
    clipped = raw.copy()
    a = int(0.5 * SR)
    clipped[a : a + int(0.15 * SR)] *= 0.1  # 20 dB down on the onset only
    assert diag.onset_loss_db(raw, clipped, SR, seg) == pytest.approx(20.0, abs=0.5)


def test_onset_loss_ignores_uniform_noise_removal_and_short_turns() -> None:
    raw = tone(2.0)
    seg = [Segment(0.5, 1.5, "primary")]
    assert diag.onset_loss_db(raw, raw * 0.5, SR, seg) == pytest.approx(0.0, abs=1e-6)
    assert math.isnan(diag.onset_loss_db(raw, raw, SR, [Segment(0.5, 0.7, "primary")]))
    assert math.isnan(diag.onset_loss_db(raw, raw, SR, [Segment(0.0, 2.0, "secondary")]))


def test_short_turn_counts() -> None:
    segs = [
        Segment(0.0, 0.5, "primary"),
        Segment(1.0, 1.6, "primary"),
        Segment(2.0, 5.0, "primary"),  # long turn, not counted
        Segment(6.0, 6.4, "secondary"),  # not the target
    ]
    regions = [SpeechRegion(0.1, 0.4)]
    assert diag.short_turn_counts(regions, segs, 1.0) == (2, 1)


def test_digital_silence_pct() -> None:
    x = np.concatenate([np.zeros(SR, dtype=np.float32), tone(1.0)])
    assert diag.digital_silence_pct(x, SR) == pytest.approx(50.0, abs=1.0)
    quiet = np.full(SR, 10 ** (-70 / 20), dtype=np.float32)  # -70 dBFS is not digital silence
    assert diag.digital_silence_pct(quiet, SR) == 0.0
    assert math.isnan(diag.digital_silence_pct(np.zeros(3, dtype=np.float32), SR))


def test_hallucinated_words_only_count_no_speech_time() -> None:
    segs = [Segment(0.0, 2.0, "primary"), Segment(2.0, 6.0, "noise"), Segment(6, 8, "secondary")]
    words = [Word("hi", 0.5, 0.7), Word("thank", 3.0, 3.2), Word("you", 5.85, 5.95)]
    words.append(Word("bystander", 7.0, 7.3))
    assert diag.hallucinated_words(words, segs) == 2
    assert diag.hallucinated_words(words, segs, tolerance_s=0.3) == 1  # edge word skipped
    assert diag.no_speech_seconds(segs) == pytest.approx(4.0)
    assert diag.no_speech_seconds(segs, 0.3) == pytest.approx(3.4)


def test_target_probability() -> None:
    frame = 0.5
    probs = np.array([0.1, 0.9, 0.7, 0.2])
    assert diag.target_probability(probs, frame, [Segment(0.5, 1.5, "primary")]) == 0.8
    assert math.isnan(diag.target_probability(probs, frame, []))


def _probs(target: float, bystander: float) -> np.ndarray:
    frame = 512 / SR
    times = (np.arange(int(6 / frame)) + 0.5) * frame
    p = np.zeros(len(times))
    p[(times >= 1.0) & (times < 2.0)] = target
    p[(times >= 3.0) & (times < 5.0)] = bystander
    return p


SEGS = (Segment(1.0, 2.0, "primary"), Segment(3.0, 5.0, "secondary"))
THRESHOLDS = [0.2, 0.25, 0.3, 0.35, 0.4, 0.5]


def _sweep(target: float, bystander: float) -> list:
    return diag.sweep_thresholds(
        [diag.SweepInput(_probs(target, bystander), SEGS)],
        512 / SR,
        VADConfig(threshold=0.35),
        BargeInConfig(),
        THRESHOLDS,
        barge_in_weight=5.0,
    )


def test_sweep_finds_configured_threshold_fine_on_raw_like_audio() -> None:
    points = _sweep(target=0.45, bystander=0.32)
    by_t = {p.threshold: p for p in points}
    assert by_t[0.3].false_barge_ins_per_min > 0  # bystander opens the VAD
    assert by_t[0.35].false_barge_ins_per_min == 0
    assert by_t[0.5].miss_pct == pytest.approx(100.0)
    assert diag.best_threshold(points, 0.35) == 0.35
    assert not diag.needs_retune(points, 0.35, margin=2.0)


def test_sweep_flags_retune_when_isolation_lowers_speech_probability() -> None:
    points = _sweep(target=0.3, bystander=0.05)
    best = diag.best_threshold(points, 0.35)
    assert best is not None and best <= 0.3
    assert diag.needs_retune(points, 0.35, margin=2.0)


def test_best_threshold_handles_no_labels() -> None:
    points = diag.sweep_thresholds(
        [diag.SweepInput(_probs(0.5, 0.0), ())],
        512 / SR,
        VADConfig(),
        BargeInConfig(),
        [0.3, 0.5],
        5.0,
    )
    assert diag.best_threshold(points, 0.35) is None
    assert not diag.needs_retune(points, 0.35, 2.0)
