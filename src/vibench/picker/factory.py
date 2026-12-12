"""Composition root for the picker: builds options, components, datasets and the service."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path

from vibench.agent.vad import VADS
from vibench.config import BenchConfig
from vibench.datasets.krisp_index import KrispLocalIndex
from vibench.datasets.user_folder import UserFolderDataset
from vibench.enhancers.base import ENHANCERS, Enhancer
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.replay import CacheOnlyEnhancer
from vibench.enhancers.resilient import ResilienceSettings, ResilientEnhancer
from vibench.metrics.base import METRICS
from vibench.metrics.text import WhisperEnglishNormalizer
from vibench.picker.demo import DemoBuilder
from vibench.picker.engine import PickerComponents, PickerEngine
from vibench.picker.models import OptionSpec
from vibench.picker.service import PickerService
from vibench.picker.telephony import G711Telephony
from vibench.transcribe.base import TRANSCRIBERS

log = logging.getLogger(__name__)

OFFLINE_ENV = "VIBENCH_KRISP_OFFLINE"

OPTION_LABELS = {
    "raw": "Raw (no isolation)",
    "rnnoise": "RNNoise",
    "deepfilternet": "DeepFilterNet3",
    "noisereduce": "noisereduce",
}


def needs_key_reason(env_name: str) -> str:
    return (
        f"needs an API key in {env_name}; Krisp's published outputs cover only Krisp "
        "benchmark files"
    )


def offline(env: Mapping[str, str]) -> bool:
    """``VIBENCH_KRISP_OFFLINE=1``: reuse saved Krisp API outputs only, never call the API."""
    return env.get(OFFLINE_ENV, "").strip().lower() in ("1", "true", "yes")


def _krisp_api(cfg: BenchConfig, key: str, env: Mapping[str, str]) -> Enhancer:
    if offline(env):
        log.info("krisp api offline: saved outputs only", extra={"env": OFFLINE_ENV})
        return CacheOnlyEnhancer("krisp_api", cfg.picker.cache_dir)
    return ENHANCERS.create("krisp_api", cfg=cfg.picker.krisp_api, api_key=key)


def _resilient(cfg: BenchConfig, primary: Enhancer) -> Enhancer:
    """Wrap the paid option in the circuit breaker and fallback chain when enabled."""
    rc = cfg.picker.resilience
    if not rc.enabled:
        return primary
    fallbacks = [ENHANCERS.create(name) for name in rc.fallbacks]
    settings = ResilienceSettings(
        rc.timeout_ms, rc.failure_threshold, rc.reset_after_s, rc.timeout_rtf
    )
    wrapped = ResilientEnhancer([primary, *fallbacks], settings)
    wrapped.name = primary.name  # results stay under the option's own cache folder
    return wrapped


def build_options(cfg: BenchConfig, env: Mapping[str, str]) -> list[OptionSpec]:
    """Resolve configured option names to enhancers. 'krisp' picks the API or published files."""
    pc = cfg.picker
    options: list[OptionSpec] = []
    for name in pc.options:
        if name != "krisp":
            options.append(
                OptionSpec(name, OPTION_LABELS.get(name, name), ENHANCERS.create(name), name)
            )
            continue
        key = env.get(pc.krisp_api.api_key_env, "").strip()
        if key:
            cache_only = offline(env)
            enhancer = _krisp_api(cfg, key, env)
            options.append(
                OptionSpec(
                    "krisp",
                    f"Krisp API cache ({pc.krisp_api.model})"
                    if cache_only
                    else f"Krisp API ({pc.krisp_api.model})",
                    enhancer if cache_only else _resilient(cfg, enhancer),
                    "krisp_api",
                )
            )
            log.info("krisp api enabled", extra={"env": pc.krisp_api.api_key_env})
        else:
            options.append(
                OptionSpec(
                    "krisp",
                    "Krisp VI 2.5 (published output)",
                    ENHANCERS.create("krisp_reference", model=pc.krisp_reference_model),
                    "krisp_reference",
                    unavailable_reason=needs_key_reason(pc.krisp_api.api_key_env),
                )
            )
    return options


def build_engine(cfg: BenchConfig, env: Mapping[str, str] | None = None) -> PickerEngine:
    from vibench.factory import load_plugins

    load_plugins()
    os.environ.setdefault("HF_HOME", str(cfg.paths.model_cache_dir.resolve() / "hf"))
    normalizer = WhisperEnglishNormalizer()
    tel = cfg.picker.telephony
    components = PickerComponents(
        transcriber=TRANSCRIBERS.create(
            cfg.transcriber.name,
            cfg=cfg.transcriber,
            cache_dir=cfg.paths.model_cache_dir / "whisper",
        ),
        vad=VADS.create(cfg.vad.name),
        options=build_options(cfg, os.environ if env is None else env),
        wer_metric=METRICS.create("wer", normalizer=normalizer),
        bystander_metric=METRICS.create(
            "bystander_words", tolerance_s=cfg.barge_in.boundary_tolerance_s
        ),
        vad_cfg=cfg.vad,
        barge_in=cfg.barge_in,
        sample_rate=cfg.sample_rate,
        channel=G711Telephony(tel.sample_rate, tel.low_hz, tel.high_hz),
        normalize=normalizer,
        cache=EnhancedAudioCache(cfg.picker.cache_dir, cfg.sample_rate),
    )
    return PickerEngine(cfg.picker, components)


def build_dataset(
    cfg: BenchConfig, input_dir: Path, transcripts: Mapping[str, str] | None = None
) -> UserFolderDataset:
    root = cfg.paths.data_dir / "krisp"
    index = KrispLocalIndex(
        root / cfg.krisp.repo_id.split("/")[-1],
        root / cfg.krisp.processed_repo_id.split("/")[-1],
        (cfg.picker.krisp_reference_model,),
    )
    return UserFolderDataset(input_dir, index, transcripts, cfg.picker.max_files)


def build_service(cfg: BenchConfig) -> PickerService:
    """Wire the service. Models load lazily on the first run, not at start-up."""
    holder: list[PickerService] = []

    def engine() -> PickerEngine:
        return build_engine(cfg)

    demo = DemoBuilder(cfg, transcriber=lambda: holder[0].engine().c.transcriber)
    service = PickerService(
        cfg,
        engine_factory=engine,
        dataset_factory=lambda folder, transcripts: build_dataset(cfg, folder, transcripts),
        demo_factory=demo.ensure,
    )
    holder.append(service)
    return service
