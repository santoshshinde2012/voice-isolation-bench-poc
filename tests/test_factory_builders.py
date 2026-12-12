"""Composition root: builders replace name-based if/elif chains."""

from __future__ import annotations

from pathlib import Path

from vibench.config import BenchConfig
from vibench.enhancers.base import ENHANCERS, Enhancer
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


def test_offline_krisp_uses_only_the_cache_even_with_resilience_enabled() -> None:
    from vibench.enhancers.replay import CacheOnlyEnhancer
    from vibench.picker.factory import OFFLINE_ENV, build_options

    cfg = BenchConfig()
    cfg.picker.options = ["krisp"]
    cfg.picker.resilience.enabled = True
    env = {OFFLINE_ENV: "1", cfg.picker.krisp_api.api_key_env: "unused-test-key"}
    (option,) = build_options(cfg, env)
    assert option.label.startswith("Krisp API cache")
    assert isinstance(option.enhancer, CacheOnlyEnhancer)
