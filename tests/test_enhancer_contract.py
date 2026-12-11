"""Liskov check: every enhancer keeps the same contract (rate, length, dtype, errors)."""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest

from test_krisp_api import CFG, FakeConnect, FakePost, FakeWs, ok_token
from vibench.audio import AudioClip, save_audio
from vibench.enhancers.base import (
    Enhancer,
    EnhancerContractError,
    EnhancerUnavailableError,
    RemoteEnhancer,
    checked_enhance,
)
from vibench.enhancers.krisp_api import KrispApiEnhancer
from vibench.enhancers.krisp_reference import KrispReferenceEnhancer
from vibench.enhancers.noisereduce_enhancer import NoiseReduceEnhancer
from vibench.enhancers.raw import RawEnhancer
from vibench.enhancers.rnnoise_enhancer import RNNoiseEnhancer

SR = 16000


def _clip(n: int = 4321, seed: int = 0) -> AudioClip:
    rng = np.random.default_rng(seed)
    t = np.arange(n) / SR
    x = 0.3 * np.sin(2 * np.pi * 220 * t) + 0.02 * rng.standard_normal(n)
    return AudioClip("k", x.astype(np.float32), SR)


def _krisp_api() -> Enhancer:
    n_frames = 10  # enough sockets' worth of echo for one short clip
    ws = FakeWs()
    return KrispApiEnhancer(
        CFG, "k", post=FakePost(*[ok_token()] * n_frames), connect=FakeConnect(ws)
    )


FACTORIES: dict[str, Callable[[], Enhancer]] = {
    "raw": RawEnhancer,
    "noisereduce": NoiseReduceEnhancer,
    "rnnoise": RNNoiseEnhancer,
    "krisp_api": _krisp_api,
}


@pytest.mark.parametrize("name", sorted(FACTORIES))
def test_enhancer_keeps_the_contract(name: str) -> None:
    enh = FACTORIES[name]()
    assert isinstance(enh, Enhancer)
    src = _clip()
    out = checked_enhance(enh, src)
    assert out.sample_rate == src.sample_rate
    assert out.samples.dtype == np.float32
    assert out.samples.shape == src.samples.shape
    assert np.all(np.isfinite(out.samples))
    assert out.key == src.key


@pytest.mark.parametrize("name", ["raw", "noisereduce", "rnnoise"])
def test_local_enhancers_keep_the_contract_on_digital_silence(name: str) -> None:
    # Streaming chunks of pure digital silence are common in real calls.
    src = AudioClip("k", np.zeros(SR // 5, dtype=np.float32), SR)
    out = checked_enhance(FACTORIES[name](), src)
    assert out.samples.shape == src.samples.shape
    assert np.all(np.isfinite(out.samples))


@pytest.mark.skipif(not os.environ.get("VIBENCH_E2E"), reason="loads the DeepFilterNet model")
def test_deepfilternet_keeps_the_contract() -> None:
    from vibench.enhancers.deepfilter_enhancer import DeepFilterNetEnhancer

    out = checked_enhance(DeepFilterNetEnhancer(), _clip())
    assert out.samples.shape == (4321,) and out.samples.dtype == np.float32


def test_reference_enhancer_contract_and_unavailable(tmp_path: Path) -> None:
    ref = tmp_path / "ref.wav"
    save_audio(ref, np.zeros(1000, dtype=np.float32), SR)
    enh = KrispReferenceEnhancer()
    src = _clip()
    with pytest.raises(EnhancerUnavailableError):
        checked_enhance(enh, src)
    out = checked_enhance(enh, AudioClip("k", src.samples, SR, {"ref:vi_2_5_default": str(ref)}))
    assert out.samples.shape == src.samples.shape  # padded to the input length


def test_only_network_enhancers_are_remote() -> None:
    assert isinstance(_krisp_api(), RemoteEnhancer)
    for name in ("raw", "noisereduce", "rnnoise"):
        assert not isinstance(FACTORIES[name](), RemoteEnhancer)


class _Bad:
    general = True

    def __init__(self, name: str, fn: Callable[[AudioClip], AudioClip]) -> None:
        self.name = name
        self._fn = fn

    def enhance(self, clip: AudioClip) -> AudioClip:
        return self._fn(clip)


@pytest.mark.parametrize(
    ("name", "fn", "message"),
    [
        ("short", lambda c: c.with_samples(c.samples[:-1]), "samples for a"),
        ("rate", lambda c: c.with_samples(c.samples, 8000), "sample rate"),
        ("nan", lambda c: c.with_samples(np.full_like(c.samples, np.nan)), "NaN"),
        ("stereo", lambda c: c.with_samples(np.stack([c.samples, c.samples])), "mono"),
    ],
)
def test_contract_violations_fail_at_the_source(
    name: str, fn: Callable[[AudioClip], AudioClip], message: str
) -> None:
    with pytest.raises(EnhancerContractError, match=message):
        checked_enhance(_Bad(name, fn), _clip())


def test_float64_output_is_normalized_to_float32() -> None:
    enh = _Bad("f64", lambda c: c.with_samples(c.samples.astype(np.float64)))  # type: ignore[arg-type]
    assert checked_enhance(enh, _clip()).samples.dtype == np.float32
