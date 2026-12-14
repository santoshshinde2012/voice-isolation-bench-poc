"""Composition root for the picker: builds options, components, datasets and the service."""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path

from vibench.agent.vad import VADS
from vibench.audio import AudioClip
from vibench.config import BenchConfig
from vibench.datasets.krisp_index import KrispLocalIndex
from vibench.datasets.user_folder import UserFolderDataset
from vibench.enhancers.base import ENHANCERS, Enhancer, EnhancerUnavailableError
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.replay import CacheOnlyEnhancer
from vibench.enhancers.resilient import ResilienceSettings, ResilientEnhancer
from vibench.krisp_protocol import OFFLINE_ENV as OFFLINE_ENV
from vibench.krisp_protocol import offline as offline
from vibench.metrics.base import METRICS
from vibench.metrics.text import WhisperEnglishNormalizer
from vibench.picker.demo import DemoBuilder
from vibench.picker.engine import PickerComponents, PickerEngine
from vibench.picker.models import OptionSpec
from vibench.picker.service import PickerService
from vibench.picker.telephony import G711Telephony
from vibench.transcribe.base import TRANSCRIBERS

log = logging.getLogger(__name__)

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


class _RemoteMeasurement:
    """Only primary output can be scored and cached under the paid option's name."""

    general = True
    concurrency = 1  # preserve remote treatment and serialize the stateful breaker

    def __init__(self, chain: ResilientEnhancer) -> None:
        self._chain = chain
        self.name = chain.tiers[0].name

    def enhance(self, clip: AudioClip) -> AudioClip:
        out = self._chain.enhance(clip)
        if self._chain.last_tier != self.name:
            raise EnhancerUnavailableError(
                f"{self.name} unavailable. Excluded fallback audio from {self._chain.last_tier}."
            )
        return out


def _resilient(cfg: BenchConfig, primary: Enhancer) -> Enhancer:
    """Wrap the paid option in the circuit breaker and fallback chain when enabled."""
    rc = cfg.picker.resilience
    if not rc.enabled:
        return primary
    fallbacks = [ENHANCERS.create(name) for name in rc.fallbacks]
    settings = ResilienceSettings(
        rc.timeout_ms, rc.failure_threshold, rc.reset_after_s, rc.timeout_rtf
    )
    return _RemoteMeasurement(ResilientEnhancer([primary, *fallbacks], settings))


def _krisp_option(cfg: BenchConfig, env: Mapping[str, str]) -> OptionSpec:
    """Explicit replay uses cached audio regardless of local credentials."""
    pc = cfg.picker
    api = pc.krisp_api
    if offline(env):
        log.info("krisp api offline: saved outputs only", extra={"env": OFFLINE_ENV})
        return OptionSpec(
            "krisp",
            f"Krisp API cache ({api.model})",
            CacheOnlyEnhancer("krisp_api", pc.cache_dir),
            "krisp_api",
        )
    key = env.get(api.api_key_env, "").strip()
    if key:
        log.info("krisp api enabled", extra={"env": api.api_key_env})
        primary = ENHANCERS.create("krisp_api", cfg=api, api_key=key)
        return OptionSpec(
            "krisp", f"Krisp API ({api.model})", _resilient(cfg, primary), "krisp_api"
        )
    return OptionSpec(
        "krisp",
        "Krisp VI 2.5 (published output)",
        ENHANCERS.create("krisp_reference", model=pc.krisp_reference_model),
        "krisp_reference",
        unavailable_reason=needs_key_reason(api.api_key_env),
    )


def build_options(cfg: BenchConfig, env: Mapping[str, str]) -> list[OptionSpec]:
    """Resolve configured options to enhancers, including cached, live or published Krisp."""
    options: list[OptionSpec] = []
    for name in cfg.picker.options:
        if name == "krisp":
            options.append(_krisp_option(cfg, env))
        else:
            options.append(
                OptionSpec(name, OPTION_LABELS.get(name, name), ENHANCERS.create(name), name)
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
