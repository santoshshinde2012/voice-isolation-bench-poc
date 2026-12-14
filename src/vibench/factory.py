"""Builds components from config through the registries (composition root)."""

from __future__ import annotations

import importlib
import logging
import os
from collections.abc import Callable, Mapping

from vibench.agent.vad import VADS
from vibench.config import BenchConfig
from vibench.datasets.base import DATASETS, Dataset
from vibench.enhancers.base import ENHANCERS, Enhancer
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.replay import CacheOnlyEnhancer
from vibench.krisp_protocol import OFFLINE_ENV, offline
from vibench.metrics.base import METRICS, Metric
from vibench.metrics.text import TextNormalizer, WhisperEnglishNormalizer
from vibench.pipeline import Components
from vibench.transcribe.base import TRANSCRIBERS

log = logging.getLogger(__name__)

# Importing these modules registers their components. Add a module here to add an option.
PLUGIN_MODULES = (
    "vibench.datasets.controlled",
    "vibench.datasets.krisp",
    "vibench.datasets.user_folder",
    "vibench.enhancers.raw",
    "vibench.enhancers.rnnoise_enhancer",
    "vibench.enhancers.deepfilter_enhancer",
    "vibench.enhancers.noisereduce_enhancer",
    "vibench.enhancers.krisp_reference",
    "vibench.enhancers.krisp_api",
    "vibench.metrics.wer",
    "vibench.metrics.bystander",
    "vibench.metrics.reference",
    "vibench.metrics.dnsmos",
    "vibench.transcribe.faster_whisper_transcriber",
)


def load_plugins(extra: tuple[str, ...] = ()) -> None:
    for module in (*PLUGIN_MODULES, *extra):
        importlib.import_module(module)


def build_datasets(cfg: BenchConfig) -> list[Dataset]:
    out: list[Dataset] = []
    if cfg.controlled.enabled:
        out.append(
            DATASETS.create(
                "controlled",
                cfg=cfg.controlled,
                download=cfg.download,
                data_dir=cfg.paths.data_dir,
                sample_rate=cfg.sample_rate,
                seed=cfg.seed,
            )
        )
    if cfg.krisp.enabled:
        out.append(
            DATASETS.create(
                "krisp", cfg=cfg.krisp, download=cfg.download, data_dir=cfg.paths.data_dir
            )
        )
    return out


#: Builds the enhancers for one configured name. Most names map to one plugin with no
#: arguments; a builder is registered only when a plugin needs config or secrets.
EnhancerBuilder = Callable[[BenchConfig, Mapping[str, str]], list[Enhancer]]
#: Keyword arguments for one metric plugin, derived from the config.
MetricKwargs = Callable[[BenchConfig, TextNormalizer], dict[str, object]]


def _krisp_api(cfg: BenchConfig, environ: Mapping[str, str]) -> list[Enhancer]:
    if offline(environ):
        log.info("krisp api offline: saved outputs only", extra={"env": OFFLINE_ENV})
        return [CacheOnlyEnhancer("krisp_api", cfg.paths.data_dir / "cache" / "enhanced")]
    api = cfg.picker.krisp_api
    key = environ.get(api.api_key_env, "").strip()
    if not key:
        log.warning("krisp_api skipped: no API key", extra={"env": api.api_key_env})
        return []
    return [ENHANCERS.create("krisp_api", cfg=api, api_key=key)]


def _krisp_reference(cfg: BenchConfig, _env: Mapping[str, str]) -> list[Enhancer]:
    return [ENHANCERS.create("krisp_reference", model=m) for m in cfg.krisp.reference_models]


ENHANCER_BUILDERS: dict[str, EnhancerBuilder] = {
    "krisp_api": _krisp_api,
    "krisp_reference": _krisp_reference,
}

METRIC_KWARGS: dict[str, MetricKwargs] = {
    "wer": lambda _cfg, normalizer: {"normalizer": normalizer},
    "bystander_words": lambda cfg, _n: {"tolerance_s": cfg.barge_in.boundary_tolerance_s},
    "dnsmos": lambda cfg, _n: {"cache_dir": cfg.paths.model_cache_dir},
}


def build_enhancers(cfg: BenchConfig, env: Mapping[str, str] | None = None) -> list[Enhancer]:
    """Build the configured enhancers. Live Krisp requires a key and online mode."""
    environ = os.environ if env is None else env
    out: list[Enhancer] = []
    for name in cfg.enhancers:
        builder = ENHANCER_BUILDERS.get(name)
        out += builder(cfg, environ) if builder else [ENHANCERS.create(name)]
    return out


def build_metrics(cfg: BenchConfig, normalizer: TextNormalizer) -> list[Metric]:
    return [
        METRICS.create(
            name, **(METRIC_KWARGS[name](cfg, normalizer) if name in METRIC_KWARGS else {})
        )
        for name in cfg.metrics
    ]


def build_components(cfg: BenchConfig) -> Components:
    os.environ.setdefault("HF_HOME", str(cfg.paths.model_cache_dir.resolve() / "hf"))
    cfg.paths.model_cache_dir.mkdir(parents=True, exist_ok=True)
    normalizer: TextNormalizer = WhisperEnglishNormalizer()
    transcriber = TRANSCRIBERS.create(
        cfg.transcriber.name, cfg=cfg.transcriber, cache_dir=cfg.paths.model_cache_dir / "whisper"
    )
    return Components(
        datasets=build_datasets(cfg),
        enhancers=build_enhancers(cfg),
        transcriber=transcriber,
        metrics=build_metrics(cfg, normalizer),
        vad=VADS.create(cfg.vad.name),
        normalizer=normalizer,
        cache=EnhancedAudioCache(cfg.paths.data_dir / "cache" / "enhanced", cfg.sample_rate),
    )
