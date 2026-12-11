"""Builds components from config through the registries (composition root)."""

from __future__ import annotations

import importlib
import logging
import os
from collections.abc import Mapping

from vibench.agent.vad import VADS
from vibench.config import BenchConfig
from vibench.datasets.base import DATASETS, Dataset
from vibench.enhancers.base import ENHANCERS, Enhancer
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


def build_enhancers(cfg: BenchConfig, env: Mapping[str, str] | None = None) -> list[Enhancer]:
    """Build the configured enhancers. ``krisp_api`` is added only when its API key is set
    (from the shell or ``.env``), so the benchmark still runs for anyone without a key."""
    environ = os.environ if env is None else env
    out: list[Enhancer] = []
    for name in cfg.enhancers:
        if name == "krisp_api":
            api = cfg.picker.krisp_api
            key = environ.get(api.api_key_env, "").strip()
            if not key:
                log.warning("krisp_api skipped: no API key", extra={"env": api.api_key_env})
                continue
            out.append(ENHANCERS.create(name, cfg=api, api_key=key))
        elif name == "krisp_reference":
            for model in cfg.krisp.reference_models:
                out.append(ENHANCERS.create(name, model=model))
        else:
            out.append(ENHANCERS.create(name))
    return out


def build_components(cfg: BenchConfig) -> Components:
    os.environ.setdefault("HF_HOME", str(cfg.paths.model_cache_dir.resolve() / "hf"))
    cfg.paths.model_cache_dir.mkdir(parents=True, exist_ok=True)
    normalizer: TextNormalizer = WhisperEnglishNormalizer()
    metrics: list[Metric] = []
    for name in cfg.metrics:
        if name == "wer":
            metrics.append(METRICS.create(name, normalizer=normalizer))
        elif name == "bystander_words":
            metrics.append(METRICS.create(name, tolerance_s=cfg.barge_in.boundary_tolerance_s))
        else:
            metrics.append(
                METRICS.create(name, cache_dir=cfg.paths.model_cache_dir)
                if name == "dnsmos"
                else METRICS.create(name)
            )
    transcriber = TRANSCRIBERS.create(
        cfg.transcriber.name, cfg=cfg.transcriber, cache_dir=cfg.paths.model_cache_dir / "whisper"
    )
    return Components(
        datasets=build_datasets(cfg),
        enhancers=build_enhancers(cfg),
        transcriber=transcriber,
        metrics=metrics,
        vad=VADS.create(cfg.vad.name),
        normalizer=normalizer,
    )
