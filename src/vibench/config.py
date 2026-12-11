"""Typed configuration loaded from YAML."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator

from vibench.picker_config import PickerConfig
from vibench.placement import isolating


class PathsConfig(BaseModel):
    data_dir: Path = Path("data")
    output_dir: Path = Path("outputs")
    model_cache_dir: Path = Path(".cache/models")


class NoiseSource(BaseModel):
    name: str
    url: str


class ControlledConfig(BaseModel):
    enabled: bool = True
    n_utterances: int = Field(default=24, ge=1)
    min_seconds: float = 4.0
    max_seconds: float = 12.0
    noise_snrs_db: list[float] = Field(default_factory=lambda: [20.0, 10.0, 5.0, 0.0])
    interferer_sirs_db: list[float] = Field(default_factory=lambda: [10.0, 5.0, 0.0])
    noise_sources: list[NoiseSource] = Field(default_factory=list)
    librispeech_rows_url: str = "https://datasets-server.huggingface.co/rows"
    librispeech_dataset: str = "openslr/librispeech_asr"
    sample_audio_count: int = 4


class KrispConfig(BaseModel):
    enabled: bool = True
    repo_id: str = "Krisp-AI/VoiceIsolation-Benchmark-Dataset"
    processed_repo_id: str = "Krisp-AI/VoiceIsolation-Benchmark-Dataset-Processed"
    scenarios: list[str] = Field(default_factory=lambda: ["work", "call_center", "phone_calls"])
    files_per_scenario: int = Field(default=20, ge=1)
    reference_models: list[str] = Field(default_factory=lambda: ["vi_2_5_default"])


class TranscriberConfig(BaseModel):
    name: str = "faster_whisper"
    model_size: str = "base.en"
    compute_type: str = "int8"
    cpu_threads: int = 8
    beam_size: int = 1
    language: str = "en"


class VADConfig(BaseModel):
    name: str = "silero"
    threshold: float = Field(default=0.35, gt=0.0, lt=1.0)
    min_silence_s: float = 0.2
    min_speech_s: float = 0.1
    speech_pad_s: float = 0.1


class BargeInConfig(BaseModel):
    min_interrupt_s: float = 0.3
    boundary_tolerance_s: float = 0.3


class OrderTestConfig(BaseModel):
    enabled: bool = True
    files_per_scenario: int = 8
    enhancers: list[str] = Field(default_factory=lambda: ["rnnoise", "deepfilternet"])
    #: Placements to score (see ``vibench.placement``); raw audio is always the baseline.
    placements: list[str] = Field(default_factory=lambda: list(isolating()))

    @field_validator("placements")
    @classmethod
    def _known(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(isolating()))
        if unknown:
            raise ValueError(f"unknown placements {unknown}; known: {list(isolating())}")
        return value


class StreamingCheckConfig(BaseModel):
    """Whole-file versus chunk-by-chunk processing (see ``vibench.streaming``)."""

    enabled: bool = True
    files_per_scenario: int = Field(default=6, ge=1)
    enhancers: list[str] = Field(default_factory=lambda: ["rnnoise", "deepfilternet"])
    #: Chunk size that typical Python framework wrappers use for offline denoisers.
    chunk_ms: float = Field(default=200.0, gt=0.0)
    #: Past audio fed before each chunk (the warm-up fix); 0 disables that mode.
    context_ms: float = Field(default=1000.0, ge=0.0)
    #: Frame size of natively streaming remote APIs, used for their edge measure.
    native_frame_ms: float = Field(default=30.0, gt=0.0)
    #: Output delay each local enhancer removes (ms). A live stream returns each chunk this
    #: much later instead of losing its end, so chunks may see this much future audio.
    lookahead_ms: dict[str, float] = Field(
        default_factory=lambda: {"rnnoise": 20.0, "deepfilternet": 40.0}
    )


class NearSilenceConfig(BaseModel):
    enabled: bool = True
    synthetic_seconds: float = 10.0
    low_noise_dbfs: list[float] = Field(default_factory=lambda: [-60.0, -50.0])


class NarrowbandCheckConfig(BaseModel):
    """8 kHz G.711 stress check on real wideband recordings (see ``vibench.narrowband``)."""

    enabled: bool = True
    files_per_scenario: int = Field(default=6, ge=1)
    #: Wideband scenarios only: the phone-call recordings are narrowband already.
    scenarios: list[str] = Field(default_factory=lambda: ["work", "call_center"])
    enhancers: list[str] = Field(
        default_factory=lambda: ["raw", "rnnoise", "deepfilternet", "noisereduce", "krisp_api"]
    )
    #: Enhancers read from the saved benchmark outputs only (never called).
    cache_only: list[str] = Field(default_factory=lambda: ["krisp_api"])


class ResilienceDrillConfig(BaseModel):
    """Failover drill through the circuit breaker (see ``vibench.resilience_drill``)."""

    enabled: bool = True
    files_per_scenario: int = Field(default=1, ge=1)
    primary: str = "krisp_api"
    fallback: str = "rnnoise"
    frame_ms: float = Field(default=200.0, gt=0.0)
    context_ms: float = Field(default=500.0, ge=0.0)
    timeout_ms: float = Field(default=200.0, gt=0.0)
    failure_threshold: int = Field(default=3, ge=1)
    reset_after_s: float = Field(default=3.0, ge=0.0)
    outages: list[tuple[float, float]] = Field(default_factory=lambda: [(0.35, 0.6)])
    slow_every: int = Field(default=40, ge=0)
    slow_ms: float = Field(default=450.0, ge=0.0)


class EnterpriseChecksConfig(BaseModel):
    narrowband: NarrowbandCheckConfig = Field(default_factory=NarrowbandCheckConfig)
    resilience: ResilienceDrillConfig = Field(default_factory=ResilienceDrillConfig)
    probe_network: bool = True


class DownloadConfig(BaseModel):
    retries: int = Field(default=5, ge=1)
    backoff_s: float = 2.0
    timeout_s: float = 120.0


class BenchConfig(BaseModel):
    seed: int = 1234
    sample_rate: int = 16000
    paths: PathsConfig = Field(default_factory=PathsConfig)
    controlled: ControlledConfig = Field(default_factory=ControlledConfig)
    krisp: KrispConfig = Field(default_factory=KrispConfig)
    enhancers: list[str] = Field(default_factory=lambda: ["raw"])
    transcriber: TranscriberConfig = Field(default_factory=TranscriberConfig)
    metrics: list[str] = Field(default_factory=lambda: ["wer"])
    vad: VADConfig = Field(default_factory=VADConfig)
    barge_in: BargeInConfig = Field(default_factory=BargeInConfig)
    order_test: OrderTestConfig = Field(default_factory=OrderTestConfig)
    streaming_check: StreamingCheckConfig = Field(default_factory=StreamingCheckConfig)
    near_silence: NearSilenceConfig = Field(default_factory=NearSilenceConfig)
    enterprise_checks: EnterpriseChecksConfig = Field(default_factory=EnterpriseChecksConfig)
    download: DownloadConfig = Field(default_factory=DownloadConfig)
    picker: PickerConfig = Field(default_factory=PickerConfig)

    @field_validator("sample_rate")
    @classmethod
    def _sixteen_k(cls, value: int) -> int:
        if value != 16000:
            raise ValueError("sample_rate must be 16000 (Whisper, Silero and DNSMOS expect it)")
        return value


def load_config(path: Path) -> BenchConfig:
    """Load and validate a YAML config file."""
    with path.open("r", encoding="utf-8") as handle:
        raw = yaml.safe_load(handle) or {}
    return BenchConfig.model_validate(raw)
