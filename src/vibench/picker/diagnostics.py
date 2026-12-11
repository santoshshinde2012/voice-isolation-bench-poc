"""Pure checks for failure modes voice-agent engineers report in public forums.

* Onset clipping: isolation that eats the first syllable of a turn.
* Short-turn drops: one-word turns ("yes", "no") that never open the VAD.
* Digital silence: suppressors that output exact zeros, which Whisper-style STT may fill
  with hallucinated text.
* Hallucinated words: text written while nobody was speaking.
* VAD threshold sensitivity: isolation shifts speech probabilities, so the threshold tuned on
  raw audio may no longer be the right one.

Every function is deterministic and model-free; the engine feeds them measured data.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np
import numpy.typing as npt

from vibench.agent.simulator import simulate
from vibench.agent.vad import SpeechRegion, probs_to_regions
from vibench.audio import FloatArray, Segment
from vibench.config import BargeInConfig, VADConfig
from vibench.picker.models import VadSweepPoint
from vibench.transcribe.base import Word

NO_SPEECH_LABEL = "noise"
_EPS = 1e-12


def _energy(samples: FloatArray) -> float:
    return float(np.sum(np.square(samples, dtype=np.float64)))


def _db(ratio: float) -> float:
    return 10.0 * math.log10(max(ratio, _EPS))


def onset_loss_db(
    raw: FloatArray,
    enhanced: FloatArray,
    sample_rate: int,
    segments: Sequence[Segment],
    window_s: float = 0.15,
) -> float:
    """Median extra attenuation (dB) of each target turn's first ``window_s`` versus the rest.

    Positive values mean the isolator removes more of the turn start than of the turn body,
    which is what a clipped first syllable looks like. Noise removal alone lowers both parts
    by a similar amount, so it does not count. Returns NaN when no turn is long enough.
    """
    n = min(len(raw), len(enhanced))
    w = int(window_s * sample_rate)
    losses: list[float] = []
    for seg in segments:
        if not seg.has_target:
            continue
        a = int(seg.start * sample_rate)
        b = min(n, int(seg.end * sample_rate))
        if w <= 0 or b - a < 2 * w:
            continue
        raw_on, raw_body = _energy(raw[a : a + w]), _energy(raw[a + w : b])
        enh_on, enh_body = _energy(enhanced[a : a + w]), _energy(enhanced[a + w : b])
        if raw_on <= _EPS or raw_body <= _EPS:
            continue
        losses.append(_db(enh_body / raw_body) - _db(enh_on / raw_on))
    return float(np.median(losses)) if losses else math.nan


def short_turn_counts(
    regions: Sequence[SpeechRegion], segments: Sequence[Segment], max_s: float = 1.0
) -> tuple[int, int]:
    """(short target turns, short target turns the VAD never opened for)."""
    total = dropped = 0
    for seg in segments:
        if not seg.has_target or seg.end - seg.start > max_s:
            continue
        total += 1
        if not any(r.end > seg.start and r.start < seg.end for r in regions):
            dropped += 1
    return total, dropped


def digital_silence_pct(
    samples: FloatArray, sample_rate: int, floor_dbfs: float = -80.0, frame_ms: float = 20.0
) -> float:
    """Percent of frames whose RMS is at or below ``floor_dbfs`` (near digital zero)."""
    hop = max(1, int(sample_rate * frame_ms / 1000))
    n = len(samples) // hop
    if n == 0:
        return math.nan
    frames = samples[: n * hop].reshape(n, hop).astype(np.float64)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    floor = 10.0 ** (floor_dbfs / 20.0)
    return float(100.0 * np.mean(rms <= floor))


def _no_speech_spans(segments: Sequence[Segment], tolerance_s: float) -> list[tuple[float, float]]:
    return [
        (s.start + tolerance_s, s.end - tolerance_s)
        for s in segments
        if s.label == NO_SPEECH_LABEL and s.end - s.start > 2 * tolerance_s
    ]


def no_speech_seconds(segments: Sequence[Segment], tolerance_s: float = 0.0) -> float:
    return sum(b - a for a, b in _no_speech_spans(segments, tolerance_s))


def hallucinated_words(
    words: Sequence[Word], segments: Sequence[Segment], tolerance_s: float = 0.0
) -> int:
    """Words whose midpoint falls in a no-speech ('noise') segment, away from its edges."""
    spans = _no_speech_spans(segments, tolerance_s)
    return sum(1 for w in words if any(a <= w.mid < b for a, b in spans))


def target_probability(
    probs: npt.NDArray[np.float64], frame_s: float, segments: Sequence[Segment]
) -> float:
    """Mean VAD speech probability over frames inside labelled target speech."""
    if len(probs) == 0:
        return math.nan
    times = (np.arange(len(probs)) + 0.5) * frame_s
    mask = np.zeros(len(probs), dtype=bool)
    for seg in segments:
        if seg.has_target:
            mask |= (times >= seg.start) & (times < seg.end)
    return float(np.mean(probs[mask])) if mask.any() else math.nan


@dataclass(frozen=True)
class SweepInput:
    probs: npt.NDArray[np.float64]
    segments: tuple[Segment, ...]


def sweep_thresholds(
    inputs: Sequence[SweepInput],
    frame_s: float,
    vad_cfg: VADConfig,
    barge_in: BargeInConfig,
    thresholds: Sequence[float],
    barge_in_weight: float,
) -> list[VadSweepPoint]:
    """Pooled false barge-ins per minute and missed speech % at each VAD threshold.

    cost = missed speech % + barge_in_weight x false barge-ins per minute (lower is better).
    """
    points: list[VadSweepPoint] = []
    for t in thresholds:
        cfg = vad_cfg.model_copy(update={"threshold": float(t)})
        fbi = non_target = missed = target = 0.0
        for item in inputs:
            tm = simulate(probs_to_regions(item.probs, frame_s, cfg), item.segments, barge_in)
            fbi += tm.false_barge_ins
            non_target += tm.non_target_seconds
            missed += tm.missed_target_seconds
            target += tm.target_seconds
        fbi_rate = 60.0 * fbi / non_target if non_target > 0 else math.nan
        miss_pct = 100.0 * missed / target if target > 0 else math.nan
        if math.isfinite(miss_pct):
            cost = miss_pct + barge_in_weight * (fbi_rate if math.isfinite(fbi_rate) else 0.0)
        else:
            cost = math.nan
        points.append(VadSweepPoint(float(t), fbi_rate, miss_pct, cost))
    return points


def best_threshold(points: Sequence[VadSweepPoint], configured: float) -> float | None:
    """Lowest-cost threshold; ties go to the one closest to the configured threshold."""
    finite = [p for p in points if math.isfinite(p.cost)]
    if not finite:
        return None
    return min(finite, key=lambda p: (round(p.cost, 6), abs(p.threshold - configured))).threshold


def needs_retune(points: Sequence[VadSweepPoint], configured: float, margin: float) -> bool:
    """True when some threshold beats the configured one by more than ``margin`` cost points."""
    finite = [p for p in points if math.isfinite(p.cost)]
    at_cfg = [p for p in finite if math.isclose(p.threshold, configured)]
    if not finite or not at_cfg:
        return False
    return at_cfg[0].cost - min(p.cost for p in finite) > margin
