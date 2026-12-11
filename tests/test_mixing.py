from __future__ import annotations

import numpy as np
import pytest

from vibench.mixing import (
    loop_to_length,
    measured_ratio_db,
    mix_at_ratio,
    noise_at_dbfs,
    peak_normalize,
    rms,
    scale_to_ratio,
)


@pytest.mark.parametrize("ratio", [20.0, 10.0, 0.0, -5.0])
def test_scale_to_ratio_hits_requested_snr(tone, rng, ratio):
    noise = rng.standard_normal(len(tone)).astype(np.float32)
    scaled = scale_to_ratio(tone, noise, ratio)
    assert measured_ratio_db(tone, scaled) == pytest.approx(ratio, abs=1e-3)


def test_mix_is_sum_of_target_and_scaled_other(tone, rng):
    noise = rng.standard_normal(len(tone)).astype(np.float32)
    mixed = mix_at_ratio(tone, noise, 5.0)
    np.testing.assert_allclose(mixed - tone, scale_to_ratio(tone, noise, 5.0), atol=1e-6)


def test_mix_rejects_length_mismatch(tone):
    with pytest.raises(ValueError):
        mix_at_ratio(tone, tone[:-1], 0.0)


def test_loop_to_length_wraps_and_offsets():
    sig = np.arange(5, dtype=np.float32)
    out = loop_to_length(sig, 12, offset=3)
    assert out.tolist() == [3, 4, 0, 1, 2, 3, 4, 0, 1, 2, 3, 4]


def test_loop_rejects_empty():
    with pytest.raises(ValueError):
        loop_to_length(np.zeros(0, dtype=np.float32), 3)


def test_peak_normalize(tone):
    out, gain = peak_normalize(tone, 0.5)
    assert float(np.max(np.abs(out))) == pytest.approx(0.5, abs=1e-6)
    assert gain == pytest.approx(0.5 / 0.3, rel=1e-3)


def test_noise_at_dbfs_is_deterministic_and_calibrated():
    a = noise_at_dbfs(16000, -50.0, np.random.default_rng(1))
    b = noise_at_dbfs(16000, -50.0, np.random.default_rng(1))
    np.testing.assert_array_equal(a, b)
    assert 20 * np.log10(rms(a)) == pytest.approx(-50.0, abs=1e-3)


def test_rnnoise_output_is_aligned_with_input() -> None:
    pytest = __import__("pytest")
    pytest.importorskip("pyrnnoise")
    import numpy as np
    from scipy.signal import correlate

    from vibench.audio import AudioClip
    from vibench.enhancers.rnnoise_enhancer import RNNoiseEnhancer

    rng = np.random.default_rng(0)
    sr = 16000
    t = np.arange(sr * 3) / sr
    speech = (0.3 * np.sin(2 * np.pi * 180 * t) * (np.sin(2 * np.pi * 3 * t) > 0)).astype(
        np.float32
    )
    speech += 0.01 * rng.standard_normal(len(t)).astype(np.float32)
    out = RNNoiseEnhancer().enhance(AudioClip("t", speech, sr)).samples
    n = min(len(speech), len(out))
    cc = correlate(out[:n], speech[:n], mode="full", method="fft")
    lag = int(np.argmax(np.abs(cc))) - (n - 1)
    assert len(out) == len(speech)
    assert abs(lag) <= 80, f"lag {lag} samples"
