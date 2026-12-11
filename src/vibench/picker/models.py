"""Plain data types shared by the picker modules."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from vibench.enhancers.base import Enhancer

#: Placement used for the "raw" option: VAD and speech-to-text both hear the raw audio.
NO_ISOLATION = "none"

PLACEMENT_LABELS = {
    NO_ISOLATION: "no isolation",
    "isolate_then_vad": "isolate, then VAD (VAD and STT hear isolated audio)",
    "vad_then_isolate": "VAD on raw audio, STT hears isolated audio",
    "split": "split path (VAD hears isolated audio, STT hears raw audio)",
}

PLACEMENT_SHORT = {
    NO_ISOLATION: "no isolation",
    "isolate_then_vad": "isolate then VAD",
    "vad_then_isolate": "VAD then isolate",
    "split": "the split path",
}

STATUS_OK = "ok"
STATUS_UNAVAILABLE = "unavailable"
STATUS_FAILED = "failed"


@dataclass(frozen=True)
class OptionSpec:
    """One isolation option offered to the picker."""

    name: str
    label: str
    enhancer: Enhancer | None
    latency_key: str
    unavailable_reason: str | None = None
    #: Run a short warm-up before timing (off for remote, paid APIs).
    warm_up: bool = True


@dataclass(frozen=True)
class InputInfo:
    file: str
    duration_s: float
    reference_source: str
    segments_source: str
    krisp_match: str | None


@dataclass(frozen=True)
class FileMeasurement:
    """Measurements for one file, one option and one placement."""

    file: str
    option: str
    placement: str
    status: str
    reason: str = ""
    rtf: float = math.nan
    errors: float = math.nan
    ref_words: float = math.nan
    bystander_words: float = math.nan
    bystander_seconds: float = 0.0
    false_triggers: float = math.nan
    false_barge_ins: float = math.nan
    non_target_s: float = 0.0
    target_s: float = 0.0
    missed_target_s: float = math.nan
    turn_start_delays: tuple[float, ...] = ()
    #: Extra attenuation of turn onsets versus the rest of the turn, in dB (isolation only).
    onset_loss_db: float = math.nan
    short_turns: float = math.nan
    short_turns_dropped: float = math.nan
    #: Share of 20 ms frames at or below the digital-silence floor, in percent.
    digital_silence_pct: float = math.nan
    #: Words the STT wrote in no-speech time when it heard the whole, ungated output.
    halluc_words: float = math.nan
    no_speech_s: float = 0.0


@dataclass(frozen=True)
class ConfigSummary:
    """Pooled measurements for one option and placement across files."""

    option: str
    label: str
    placement: str
    files_ok: int
    files_total: int
    wer_pct: float
    bystander_per_min: float
    false_triggers_per_min: float
    false_barge_ins_per_min: float
    miss_pct: float
    turn_delay_ms: float
    rtf: float
    latency_ms: float
    unavailable_reason: str | None = None
    onset_loss_db: float = math.nan
    short_turn_drop_pct: float = math.nan
    digital_silence_pct: float = math.nan
    halluc_per_min: float = math.nan

    @property
    def config_id(self) -> str:
        return f"{self.option}/{self.placement}"


@dataclass(frozen=True)
class RankedConfig:
    summary: ConfigSummary
    rank: int | None
    score: float | None
    penalties: dict[str, float] = field(default_factory=dict)
    excluded_reason: str | None = None


@dataclass(frozen=True)
class Ranking:
    ranked: tuple[RankedConfig, ...]
    used_metrics: dict[str, float]
    dropped_metrics: dict[str, str]
    budget_ms: float | None

    @property
    def eligible(self) -> list[RankedConfig]:
        return [r for r in self.ranked if r.excluded_reason is None]

    @property
    def best(self) -> RankedConfig | None:
        eligible = self.eligible
        return eligible[0] if eligible else None


ADVICE_WARN = "warn"
ADVICE_INFO = "info"
ADVICE_OK = "ok"


@dataclass(frozen=True)
class Advice:
    """One actionable finding, shown as a badge plus a sentence."""

    level: str
    code: str
    title: str
    text: str


@dataclass(frozen=True)
class Recommendation:
    choice: RankedConfig | None
    headline: str
    reasons: tuple[str, ...]
    caveats: tuple[str, ...]
    advice: tuple[Advice, ...] = ()


@dataclass(frozen=True)
class TelephonyCheck:
    """Result of running every option again on a simulated 8 kHz G.711 version of the input."""

    ranking: Ranking
    raw: RankedConfig | None
    best_isolated: RankedConfig | None
    bypass: bool
    pseudo_reference: bool


@dataclass(frozen=True)
class VadSweepPoint:
    threshold: float
    false_barge_ins_per_min: float
    miss_pct: float
    cost: float


@dataclass(frozen=True)
class VadSweep:
    """VAD threshold sensitivity for one audio stream (raw, or one option's isolated output)."""

    option: str
    label: str
    points: tuple[VadSweepPoint, ...]
    configured: float
    best_threshold: float | None
    #: Mean VAD speech probability on labelled target speech.
    target_prob: float
    retune: bool

    def at(self, threshold: float) -> VadSweepPoint | None:
        for p in self.points:
            if math.isclose(p.threshold, threshold):
                return p
        return None


COST_LOCAL = "local"
COST_API = "api"
COST_REFERENCE = "reference"


@dataclass(frozen=True)
class CostRow:
    name: str
    kind: str
    rtf: float
    cores: float
    usd_per_month: float
    note: str = ""
