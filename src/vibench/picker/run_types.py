"""Data the picker run carries. Scoring behavior lives in ``passes`` and ``engine``."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from vibench.agent.vad import FrameVAD
from vibench.audio import FloatArray
from vibench.config import BargeInConfig, VADConfig
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.metrics.base import Metric
from vibench.picker.diff import Token
from vibench.picker.enterprise import EnterpriseAssessment
from vibench.picker.models import (
    CostRow,
    FileMeasurement,
    InputInfo,
    OptionSpec,
    Ranking,
    Recommendation,
    TelephonyCheck,
    VadSweep,
)
from vibench.picker.snippets import PipelinePlan
from vibench.picker.telephony import ChannelSimulator
from vibench.picker_config import PickerConfig
from vibench.transcribe.base import Transcriber

Progress = Callable[[float, str], None]
Normalizer = Callable[[str], str]
PSEUDO = "pseudo_raw_whisper"


@dataclass
class PickerComponents:
    transcriber: Transcriber
    vad: FrameVAD
    options: Sequence[OptionSpec]
    wer_metric: Metric
    bystander_metric: Metric
    vad_cfg: VADConfig
    barge_in: BargeInConfig
    sample_rate: int = 16000
    channel: ChannelSimulator | None = None
    normalize: Normalizer = str.lower
    #: Enhanced-audio cache; the engine builds one under ``cfg.cache_dir`` when it is None.
    cache: EnhancedAudioCache | None = None


@dataclass(frozen=True)
class PickRequest:
    budget_ms: float | None = None
    scenario: str = "any"
    telephony_check: bool = False
    monthly_hours: float = 0.0
    #: Enterprise compliance requirements (see ``vibench.picker.enterprise.REQUIREMENTS``).
    compliance: tuple[str, ...] = ()
    #: Network profile for cloud APIs ("" = the configured default).
    network: str = ""
    include_krisp: bool = True


@dataclass(frozen=True)
class DiffView:
    config_id: str
    label: str
    tokens: tuple[Token, ...]
    counts: dict[str, int]


@dataclass
class PickRun:
    run_id: str
    created: str
    request: PickRequest
    inputs: list[InputInfo]
    options: list[OptionSpec]
    measurements: list[FileMeasurement]
    ranking: Ranking
    recommendation: Recommendation
    #: file stem -> option name -> enhanced (or raw) audio, for side-by-side playback
    audio: dict[str, dict[str, FloatArray]] = field(default_factory=dict)
    sample_rate: int = 16000
    telephony: TelephonyCheck | None = None
    telephony_measurements: list[FileMeasurement] = field(default_factory=list)
    sweeps: dict[str, VadSweep] = field(default_factory=dict)
    costs: list[CostRow] = field(default_factory=list)
    plan: PipelinePlan | None = None
    #: file stem -> comparisons (raw, recommended, runner-up) against the reference
    diffs: dict[str, list[DiffView]] = field(default_factory=dict)
    enterprise: EnterpriseAssessment | None = None

    @property
    def scenario(self) -> str:
        return self.request.scenario

    @property
    def budget_ms(self) -> float | None:
        return self.request.budget_ms


def run_dir(cfg: PickerConfig, run_id: str) -> Path:
    return cfg.output_dir / run_id
