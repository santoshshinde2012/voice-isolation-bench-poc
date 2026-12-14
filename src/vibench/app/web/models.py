"""JSON contract shared by the live API and the static demo bundle.

Field names are snake_case in Python and camelCase on the wire.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Group = Literal["recommended", "raw", "local", "cloud", "excluded"]
Tone = Literal["good", "bad", "flat"]
Level = Literal["warn", "info", "ok"]
PlayerRole = Literal["raw", "recommended", "other"]
Status = Literal["pass", "conditional", "fail", "not measured"]
KrispSelection = Literal["auto", "live", "off"]


def _camel(name: str) -> str:
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


class APIModel(BaseModel):
    """Base model: accept either alias, serialize camelCase, reject unknown keys."""

    model_config = ConfigDict(
        alias_generator=_camel,
        populate_by_name=True,
        extra="forbid",
        allow_inf_nan=False,
    )


class NamedChoice(APIModel):
    id: str
    label: str


class PresetInfo(APIModel):
    name: str
    label: str
    detail: str


class KrispCapability(APIModel):
    status: Literal["ready", "key_required", "offline", "disabled"]
    model: str | None = None


class Catalog(APIModel):
    presets: list[PresetInfo]
    scenarios: list[NamedChoice]
    compliance: list[NamedChoice]
    networks: list[NamedChoice]
    default_network: str
    default_monthly_hours: float
    voice_budget_ms: float = 300
    max_recordings: int | None = None
    krisp: KrispCapability = Field(default_factory=lambda: KrispCapability(status="disabled"))


class RunSummary(APIModel):
    id: str
    headline: str
    scenario: str
    created: str
    recommended_label: str
    recommended_placement: str
    score: float | None
    file_count: int


class Finding(APIModel):
    level: Level
    code: str
    title: str
    text: str


class Hero(APIModel):
    label: str
    placement_label: str
    meaning: str
    score: float | None
    meta: str


class Kpi(APIModel):
    label: str
    value: str
    unit: str
    delta: str
    tone: Tone


class ScatterPoint(APIModel):
    id: str
    option: str
    label: str
    placement: str
    placement_label: str
    group: Group
    wer_pct: float | None
    latency_ms: float | None
    bystander_per_min: float | None
    false_barge_ins_per_min: float | None
    score: float | None
    rank: int | None
    excluded_reason: str | None
    latency_chart: bool
    quality_chart: bool


class TableRow(APIModel):
    rank: str
    option: str
    label: str
    placement: str
    placement_label: str
    group: Group
    score: str
    wer_pct: str
    bystander_per_min: str
    false_barge_ins_per_min: str
    false_triggers_per_min: str
    miss_pct: str
    turn_delay_ms: str
    short_turn_drop_pct: str
    onset_loss_db: str
    halluc_per_min: str
    digital_silence_pct: str
    rtf: str
    latency_ms: str
    excluded_reason: str


class DimCell(APIModel):
    name: str
    status: str
    note: str


class Scorecard(APIModel):
    deployment: str
    label: str
    recommended: bool
    overall: str
    dims: list[DimCell]


class LatencyBar(APIModel):
    label: str
    algorithmic_ms: float
    compute_p95_ms: float
    network_p95_ms: float
    total_p95_ms: float
    verdict: str


class LatencyDetail(APIModel):
    label: str
    algorithmic_ms: str
    compute_p95_ms: str
    network_p95_ms: str
    total_p50_ms: str
    total_p95_ms: str
    share: str
    verdict: str


class CapacityRow(APIModel):
    label: str
    rtf_p50: str
    streams_per_core: str
    minutes: str
    peak_streams: str
    cores: str
    usd_per_month: str
    basis: str


class ComplianceCell(APIModel):
    name: str
    label: str
    status: str
    note: str


class ComplianceRow(APIModel):
    label: str
    cells: list[ComplianceCell]


class CostCard(APIModel):
    label: str
    value: str
    unit: str
    note: str


class CostLine(APIModel):
    name: str
    kind: str
    rtf: str
    cores: str
    usd_per_month: str
    note: str


class CostView(APIModel):
    cards: list[CostCard]
    rows: list[CostLine]
    footnote: str


class FlowStep(APIModel):
    title: str
    receives: str
    emphasis: bool = False


class SettingItem(APIModel):
    label: str
    value: str


class ArchitectureView(APIModel):
    steps: list[FlowStep]
    settings: list[SettingItem]
    notes: list[str]
    downloads: list[str]


class TokenView(APIModel):
    tag: str
    text: str


class DiffView(APIModel):
    label: str
    config_id: str
    summary: str
    tokens: list[TokenView]


class PlayerView(APIModel):
    option: str
    label: str
    url: str | None
    recommended: bool
    role: PlayerRole


class ListenFile(APIModel):
    stem: str
    file: str
    players: list[PlayerView]
    diffs: list[DiffView]


class TelephonyRow(APIModel):
    rank: str
    label: str
    placement_label: str
    score: str
    wer_pct: str
    false_barge_ins_per_min: str
    bystander_per_min: str
    miss_pct: str
    turn_delay_ms: str


class TelephonyView(APIModel):
    enabled: bool
    title: str
    text: str
    rows: list[TelephonyRow]


class VadRow(APIModel):
    label: str
    threshold: str
    miss_pct: str
    false_barge_ins_per_min: str
    cost: str
    configured: str
    best: str


class VadView(APIModel):
    intro: str
    rows: list[VadRow]


class DownloadLink(APIModel):
    name: str
    url: str


class FormState(APIModel):
    budget_ms: float
    scenario: str
    telephony: bool
    monthly_hours: float
    compliance: list[str]
    network: str


class KrispRun(APIModel):
    mode: Literal["api", "cache_only", "published", "not_included"]
    measured: bool


class RunDocument(APIModel):
    id: str
    created: str
    scenario: str
    budget_ms: float | None
    voice_budget_ms: float
    telephony_check: bool
    monthly_hours: float
    file_count: int
    headline: str
    reasons: list[str]
    caveats: list[str]
    findings: list[Finding]
    insight_pills: list[Finding]
    hero: Hero | None
    kpis: list[Kpi]
    points: list[ScatterPoint]
    rows: list[TableRow]
    scorecards: list[Scorecard]
    readiness_headline: str
    compliance_note: str
    latency_bars: list[LatencyBar]
    latency_detail: list[LatencyDetail]
    capacity: list[CapacityRow]
    compliance_rows: list[ComplianceRow]
    assumptions: list[str]
    sources: list[str]
    costs: CostView
    architecture: ArchitectureView | None
    listen: list[ListenFile]
    telephony: TelephonyView
    vad: VadView
    downloads: list[DownloadLink]
    form: FormState
    krisp: KrispRun | None = None


class PickCommand(APIModel):
    budget_ms: float | None = None
    scenario: str = "any"
    telephony: bool = False
    monthly_hours: float | None = None
    compliance: list[str] = Field(default_factory=list)
    network: str = ""
    transcripts: str = ""
    krisp: KrispSelection = "auto"


def summary_from_document(doc: RunDocument) -> RunSummary:
    """Index row for the run switcher, derived from a full document."""
    hero = doc.hero
    return RunSummary(
        id=doc.id,
        headline=doc.headline,
        scenario=doc.scenario,
        created=doc.created,
        recommended_label=hero.label if hero else "",
        recommended_placement=hero.placement_label if hero else "",
        score=hero.score if hero else None,
        file_count=doc.file_count,
    )
