"""Composition root: builders replace name-based if/elif chains."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from vibench.audio import AudioClip, save_audio
from vibench.config import BenchConfig
from vibench.enhancers.base import ENHANCERS, Enhancer, EnhancerUnavailableError
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.factory import ENHANCER_BUILDERS, build_enhancers, build_metrics, load_plugins
from vibench.metrics.text import SimpleNormalizer


def test_metrics_get_their_config_from_builders() -> None:
    load_plugins()
    cfg = BenchConfig(metrics=["wer", "bystander_words", "stoi", "si_sdr"])
    names = [m.name for m in build_metrics(cfg, SimpleNormalizer())]
    assert names == ["wer", "bystander_words", "stoi", "si_sdr"]


def test_reference_builder_makes_one_enhancer_per_model(tmp_path: Path) -> None:
    load_plugins()
    cfg = BenchConfig(enhancers=["raw", "krisp_reference"])
    cfg.krisp.reference_models = ["vi_2_5_default", "other"]
    built = build_enhancers(cfg, env={})
    assert [e.name for e in built] == ["raw", "krisp_reference", "krisp_reference"]


def test_a_new_builder_plugs_in_without_editing_build_enhancers() -> None:
    load_plugins()

    def twice(_cfg: BenchConfig, _env: object) -> list[Enhancer]:
        return [ENHANCERS.create("raw"), ENHANCERS.create("raw")]

    ENHANCER_BUILDERS["double_raw"] = twice  # type: ignore[assignment]
    try:
        built = build_enhancers(BenchConfig(enhancers=["double_raw"]), env={})
        assert [e.name for e in built] == ["raw", "raw"]
    finally:
        ENHANCER_BUILDERS.pop("double_raw")


def test_published_krisp_remains_the_default_without_a_key() -> None:
    from vibench.picker.factory import build_options

    load_plugins()
    cfg = BenchConfig()
    cfg.picker.options = ["krisp"]
    (option,) = build_options(cfg, {})
    assert option.enhancer is not None and option.enhancer.name == "krisp_reference"
    assert "published output" in option.label


@pytest.mark.parametrize("api_key", [None, "unused-test-key"])
def test_offline_krisp_uses_only_the_cache_even_with_resilience_enabled(
    tmp_path: Path, api_key: str | None
) -> None:
    from vibench.enhancers.replay import CacheOnlyEnhancer
    from vibench.picker.factory import OFFLINE_ENV, build_options

    cfg = BenchConfig()
    cfg.picker.options = ["krisp"]
    cfg.picker.cache_dir = tmp_path
    cfg.picker.resilience.enabled = True
    env = {OFFLINE_ENV: "1"}
    if api_key is not None:
        env[cfg.picker.krisp_api.api_key_env] = api_key
    (option,) = build_options(cfg, env)
    assert option.label.startswith("Krisp API cache")
    assert isinstance(option.enhancer, CacheOnlyEnhancer)
    # A different recording with the same filename must never satisfy a digest lookup.
    cache = EnhancedAudioCache(tmp_path, 16000)
    clip = AudioClip("same_name", np.ones(100, np.float32), 16000)
    save_audio(option.enhancer.path(clip.key), clip.samples, clip.sample_rate)
    with pytest.raises(EnhancerUnavailableError, match="no cached output"):
        cache.get(option.enhancer, clip, "different_digest")
    save_audio(option.enhancer.path("matching_digest"), clip.samples * 0.5, clip.sample_rate)
    samples, _ = cache.get(option.enhancer, clip, "matching_digest")
    assert np.allclose(samples, 0.5)


def test_resilient_remote_never_warms_up_or_caches_fallback(tmp_path: Path) -> None:
    from vibench.picker.factory import _resilient

    class Primary:
        name = "cloud"
        general = True
        concurrency = 1

        def __init__(self) -> None:
            self.calls: list[str] = []

        def enhance(self, clip: AudioClip) -> AudioClip:
            self.calls.append(clip.key)
            if len(self.calls) == 1:
                raise ConnectionError("simulated outage")
            return clip.with_samples(clip.samples * 0.5)

    cfg = BenchConfig()
    cfg.picker.resilience.enabled = True
    cfg.picker.resilience.fallbacks = []  # use raw as the safety net
    primary = Primary()
    remote = _resilient(cfg, primary)
    cache = EnhancedAudioCache(tmp_path, 16000)
    clip = AudioClip("call", np.full(16000, 0.2, np.float32), 16000)

    with pytest.raises(EnhancerUnavailableError, match="fallback audio from raw"):
        cache.get(remote, clip)
    assert primary.calls == ["call"] and not cache.has(remote, clip.key)
    samples, _ = cache.get(remote, clip)
    assert np.allclose(samples, 0.1) and cache.has(primary, clip.key)
    cache.get(remote, clip)
    assert primary.calls == ["call", "call"]
