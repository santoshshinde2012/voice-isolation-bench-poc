from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vibench.audio import Segment
from vibench.datasets.base import Utterance
from vibench.metrics.base import MetricInput
from vibench.metrics.reference import SiSdrMetric, StoiMetric, si_sdr

SR = 16000


def _utt() -> Utterance:
    return Utterance("k", "test", "c", Path("x.wav"), "hello", (Segment(0, 1, "primary"),))


def test_si_sdr_is_scale_invariant(tone, rng):
    assert si_sdr(tone, 0.5 * tone) > 100.0
    est = tone + 0.05 * rng.standard_normal(len(tone)).astype(np.float32)
    assert si_sdr(tone, 3.0 * est) == pytest.approx(si_sdr(tone, 0.5 * est), abs=1e-4)


def test_si_sdr_matches_known_snr(tone, rng):
    noise = rng.standard_normal(len(tone)).astype(np.float32)
    noise -= noise.mean()
    noise *= np.sqrt(np.sum((tone - tone.mean()) ** 2) / np.sum(noise**2)) / 10.0
    # projection of uncorrelated noise is ~0, so SI-SDR ~= SNR (20 dB here)
    assert si_sdr(tone, tone + noise) == pytest.approx(20.0, abs=0.5)


def test_reference_metrics_skip_without_clean(tone):
    inp = MetricInput(_utt(), tone, SR, clean=None)
    assert SiSdrMetric().compute(inp) == {}
    assert StoiMetric().compute(inp) == {}


def test_stoi_identical_signal_is_near_one(rng):
    speechlike = (rng.standard_normal(SR * 2) * np.hanning(SR * 2)).astype(np.float32)
    out = StoiMetric().compute(MetricInput(_utt(), speechlike, SR, clean=speechlike))
    assert out["stoi"] == pytest.approx(1.0, abs=1e-3)
