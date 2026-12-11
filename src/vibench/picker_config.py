"""Typed configuration for the voice isolation picker (``picker:`` in the YAML config)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from vibench.placement import isolating

PLACEMENTS = isolating()
SCENARIOS = ("any", "phone", "call_center", "open_office")


class KrispApiConfig(BaseModel):
    """Krisp Voice Isolation API (developers-docs.krisp.ai, checked Dec 2026).

    The API key is read from the environment variable named by ``api_key_env`` and is never
    stored in config files or logs.
    """

    api_key_env: str = "KRISP_API_KEY"
    token_url: str = "https://api.developers.krisp.ai/v2/sdk/tokens/session"
    ws_url: str = "wss://streaming.krisp.ai/voice-isolation"
    model: str = "VIVA-tel"
    sample_rate: int = 16000
    suppression_level: float = Field(default=100.0, ge=0.0, le=100.0)
    frame_ms: int = 30
    #: 1.0 sends audio at real-time pace like Krisp's example client; 0 sends as fast as possible.
    pace: float = Field(default=1.0, ge=0.0)
    token_ttl_min: int = Field(default=5, ge=5, le=300)
    http_timeout_s: float = 15.0
    open_timeout_s: float = 15.0
    recv_timeout_s: float = 10.0
    retries: int = Field(default=3, ge=1)
    backoff_s: float = 2.0
    #: Output is re-aligned to the input by cross-correlation within this window.
    max_align_ms: float = 200.0
    #: A response shorter than this share of the input is an error (retried), not a result.
    min_return_ratio: float = Field(default=0.98, gt=0.0, le=1.0)
    #: Parallel sessions the benchmark runner may open to prefill its cache (1 = sequential).
    concurrency: int = Field(default=1, ge=1, le=8)

    @field_validator("sample_rate")
    @classmethod
    def _rate(cls, value: int) -> int:
        if value not in (8000, 16000):
            raise ValueError("Krisp Voice Isolation accepts 8000 or 16000 Hz")
        return value


class ScoreWeights(BaseModel):
    """Weights of the transparent score. Every metric is 'lower is better'."""

    wer: float = Field(default=0.35, ge=0.0)
    bystander_words: float = Field(default=0.2, ge=0.0)
    false_barge_ins: float = Field(default=0.15, ge=0.0)
    false_triggers: float = Field(default=0.05, ge=0.0)
    missed_speech: float = Field(default=0.1, ge=0.0)
    turn_start_delay: float = Field(default=0.1, ge=0.0)
    rtf: float = Field(default=0.05, ge=0.0)
    #: Off by default: shown as diagnostics, scored only when you give them a weight.
    short_turn_drop: float = Field(default=0.0, ge=0.0)
    silence_hallucinations: float = Field(default=0.0, ge=0.0)


def _default_presets() -> dict[str, ScoreWeights]:
    return {
        "phone": ScoreWeights(wer=0.5, bystander_words=0.1, false_barge_ins=0.1),
        "call_center": ScoreWeights(wer=0.3, bystander_words=0.25, false_barge_ins=0.2),
        "open_office": ScoreWeights(wer=0.25, bystander_words=0.3, false_barge_ins=0.2),
    }


def _default_latency() -> dict[str, float]:
    # Algorithmic latency in ms, before compute cost. Sources:
    # rnnoise: 20 ms output delay measured in this repo (constant lag on 168 mixes).
    # deepfilternet: about 40 ms (20 ms window plus 2-frame look-ahead, DeepFilterNet papers).
    # noisereduce: non-stationary mode smooths over time_constant_s = 2.0 s and is not causal.
    # krisp_api: 30 ms frames (API docs) plus 15 ms model latency (krisp.ai), network excluded.
    # krisp_reference: 15 ms model latency stated by Krisp; offline files, no compute measured.
    return {
        "raw": 0.0,
        "rnnoise": 20.0,
        "deepfilternet": 40.0,
        "noisereduce": 2000.0,
        "krisp_api": 45.0,
        "krisp_reference": 15.0,
    }


class ReferencePrice(BaseModel):
    """A public list price for an isolation service that the picker does not run."""

    name: str
    usd_per_hour: float = Field(ge=0.0)
    source: str
    note: str = ""
    #: Plan minimum per month, if any (the estimate never goes below it).
    min_usd_per_month: float = Field(default=0.0, ge=0.0)


def _default_api_prices() -> dict[str, float]:
    # Krisp Voice Isolation API, pay as you go: $0.18 per audio hour (krisp.ai/pricing, Dec 2026).
    return {"krisp": 0.18}


def _default_reference_prices() -> list[ReferencePrice]:
    return [
        ReferencePrice(
            name="Krisp Voice Isolation API (Growth plan)",
            usd_per_hour=0.12,
            source="https://krisp.ai/pricing/",
            note="$400 per month includes $400 of usage at $0.12 per hour",
            min_usd_per_month=400.0,
        ),
        ReferencePrice(
            name="ElevenLabs Voice Isolator API",
            usd_per_hour=7.20,
            source="https://elevenlabs.io/pricing/api",
            note="$0.12 per minute; batch file API, not live streaming",
        ),
    ]


class CostConfig(BaseModel):
    """Inputs of the cost and scale estimate. Every output is labelled as an estimate."""

    hours_per_month: float = Field(default=730.0, gt=0.0)
    #: Peak concurrent calls divided by average concurrent calls.
    peak_factor: float = Field(default=3.0, ge=1.0)
    #: Optional price of one CPU core for a month, to put local options in dollars too.
    cpu_core_usd_per_month: float | None = Field(default=None, ge=0.0)
    #: Public list price per audio hour for options the picker can run, by option name.
    api_prices_usd_per_hour: dict[str, float] = Field(default_factory=_default_api_prices)
    reference_prices: list[ReferencePrice] = Field(default_factory=_default_reference_prices)


class TelephonyConfig(BaseModel):
    """8 kHz telephony stress check: G.711 mu-law, 300 to 3400 Hz, then back to 16 kHz."""

    sample_rate: int = 8000
    low_hz: float = 300.0
    high_hz: float = 3400.0
    #: Raw must be better than the best isolated option by this many WER points to call bypass.
    bypass_margin_wer: float = Field(default=0.0, ge=0.0)


class DiagnosticsConfig(BaseModel):
    """Thresholds for the forum-driven failure checks. All are plain, documented heuristics."""

    onset_window_s: float = Field(default=0.15, gt=0.0)
    #: Warn when the first part of each turn loses this many dB more than the rest of the turn.
    onset_warn_db: float = 3.0
    short_turn_max_s: float = Field(default=1.0, gt=0.0)
    digital_silence_dbfs: float = -80.0
    digital_silence_warn_pct: float = 5.0
    #: Warn when hallucinated words per minute of no-speech time exceed raw by this much.
    halluc_warn_per_min: float = 1.0
    vad_thresholds: list[float] = Field(
        default_factory=lambda: [0.2, 0.25, 0.3, 0.35, 0.4, 0.5, 0.6, 0.7]
    )
    #: Cost of one false barge-in per minute, in missed-speech percentage points.
    barge_in_weight: float = Field(default=5.0, ge=0.0)
    #: Suggest a retune when the best threshold beats the configured one by this many points.
    retune_margin: float = Field(default=2.0, ge=0.0)


class DemoPreset(BaseModel):
    """A one-click sample run in the app. Folders are built from local data when missing."""

    label: str
    folder: Path
    kind: str = "mixed"
    scenario: str = "any"
    budget_ms: float | None = None
    telephony_check: bool = False

    @field_validator("kind")
    @classmethod
    def _kind(cls, value: str) -> str:
        if value not in ("mixed", "krisp", "conversation"):
            raise ValueError("kind must be mixed, krisp or conversation")
        return value


def _default_presets_demo() -> dict[str, DemoPreset]:
    return {
        "mixed": DemoPreset(
            label="Sample mixed set",
            folder=Path("data/picker_demo/mixed"),
            kind="mixed",
            budget_ms=100,
        ),
        "krisp": DemoPreset(
            label="Sample Krisp set",
            folder=Path("data/picker_demo/krisp_only"),
            kind="krisp",
            budget_ms=100,
        ),
        "telephony": DemoPreset(
            label="Telephony check (8 kHz)",
            folder=Path("data/picker_demo/conversations"),
            kind="conversation",
            scenario="phone",
            budget_ms=100,
            telephony_check=True,
        ),
    }


class DemoDataConfig(BaseModel):
    """Which local files the demo presets copy. Data stays under data/ and is never committed."""

    mixes: list[str] = Field(
        default_factory=lambda: [
            "1089-134691-0001__noise_ambient2_snr5",
            "1221-135767-0005__noise_ambient1_snr0",
            "1089-134691-0001__voice_sir5",
        ]
    )
    krisp_files: list[str] = Field(
        default_factory=lambda: ["work/185.wav", "call_center/015.wav", "phone_calls/122.wav"]
    )
    conversations: int = Field(default=3, ge=1, le=10)
    conversation_snr_db: float = 10.0
    bystander_sir_db: float = 6.0
    seed: int = 7


class NetworkProfile(BaseModel):
    """Round-trip time from the agent's media server to a cloud isolation endpoint."""

    label: str
    rtt_p50_ms: float = Field(ge=0.0)
    rtt_p95_ms: float = Field(ge=0.0)
    basis: str


def _default_networks() -> dict[str, NetworkProfile]:
    # The Krisp API runs in the US region only (see docs/realtime-api-overview on
    # developers-docs.krisp.ai).
    # These are configurable planning inputs; ``vibench enterprise`` replaces "measured" with
    # TCP connect times probed from this machine to streaming.krisp.ai (no audio, no auth).
    return {
        "us_hosted": NetworkProfile(
            label="Agent hosted in a US region",
            rtt_p50_ms=20.0,
            rtt_p95_ms=45.0,
            basis="planning assumption for an in-region US data center",
        ),
        "india_to_us": NetworkProfile(
            label="Agent hosted in India, API in the US",
            rtt_p50_ms=230.0,
            rtt_p95_ms=300.0,
            basis="planning assumption; replace with your own measurement",
        ),
    }


class DeploymentProfile(BaseModel):
    """One way to deploy an isolation option. Facts carry the public page they come from."""

    label: str
    #: Picker option / benchmark enhancer whose measured quality this deployment uses.
    option: str
    kind: str  # cloud_api | on_prem_sdk | local_oss | none
    #: Algorithmic latency (frame + model look-ahead), ms.
    algorithmic_ms: float = Field(ge=0.0)
    #: Benchmark enhancer whose CPU real-time factor applies (None: not measurable here).
    rtf_source: str | None = None
    audio_egress: bool = False
    processing_region: str = "your premises"
    license_network: bool = False
    baa_available: bool = False
    vendor_pci_attested: bool = False
    vendor_soc2: bool = False
    usd_per_audio_hour: float | None = None
    #: Optional second list price (for example a monthly plan with a minimum spend).
    alt_usd_per_audio_hour: float | None = None
    alt_plan_minimum_usd: float = 0.0
    price_note: str = ""
    integration: str = ""
    native_integration: bool = False
    sources: list[str] = Field(default_factory=list)

    @field_validator("kind")
    @classmethod
    def _kind(cls, value: str) -> str:
        if value not in ("cloud_api", "on_prem_sdk", "local_oss", "none"):
            raise ValueError("kind must be cloud_api, on_prem_sdk, local_oss or none")
        return value


KRISP_DOCS = "https://developers-docs.krisp.ai/docs/sdk-or-api"
KRISP_SECURITY = "https://krisp.ai/security/"
KRISP_PRICING = "https://krisp.ai/pricing/"


def _default_deployments() -> dict[str, DeploymentProfile]:
    return {
        "krisp_cloud_api": DeploymentProfile(
            label="Krisp Voice Isolation API (cloud)",
            option="krisp",
            kind="cloud_api",
            algorithmic_ms=45.0,
            audio_egress=True,
            processing_region="US (Krisp cloud)",
            baa_available=True,
            vendor_pci_attested=True,
            vendor_soc2=True,
            usd_per_audio_hour=0.18,
            alt_usd_per_audio_hour=0.12,
            alt_plan_minimum_usd=400.0,
            price_note="Starter $0.18 per audio hour; Growth $0.12 with $400 monthly minimum",
            integration="WebSocket API; any language",
            native_integration=True,
            sources=[
                KRISP_DOCS,
                "https://developers-docs.krisp.ai/docs/realtime-api-overview",
                KRISP_PRICING,
                KRISP_SECURITY,
            ],
        ),
        "krisp_viva_sdk": DeploymentProfile(
            label="Krisp VIVA SDK (on-prem server)",
            option="krisp",
            kind="on_prem_sdk",
            algorithmic_ms=20.0,
            license_network=True,
            vendor_soc2=True,
            vendor_pci_attested=True,
            baa_available=True,
            price_note="Enterprise plan, committed pricing agreed with Krisp",
            integration="Pipecat KrispVivaFilter, LiveKit Krisp plugin, C/C++/Python/Node/Go/Rust",
            native_integration=True,
            sources=[
                "https://developers-docs.krisp.ai/docs/voice-isolation",
                "https://developers-docs.krisp.ai/docs/security",
                KRISP_PRICING,
            ],
        ),
        "deepfilternet_local": DeploymentProfile(
            label="DeepFilterNet3 (self-hosted)",
            option="deepfilternet",
            kind="local_oss",
            algorithmic_ms=40.0,
            rtf_source="deepfilternet",
            integration="custom frame filter with warm-up context",
        ),
        "rnnoise_local": DeploymentProfile(
            label="RNNoise (self-hosted)",
            option="rnnoise",
            kind="local_oss",
            algorithmic_ms=20.0,
            rtf_source="rnnoise",
            integration="custom frame filter with warm-up context",
        ),
    }


class EnterpriseConfig(BaseModel):
    """Inputs of the enterprise readiness analysis. Every price and network number is a
    labelled input (verified list price or planning assumption), never a vendor quote."""

    budgets_ms: list[float] = Field(default_factory=lambda: [300.0, 500.0])
    #: Share of the voice-to-voice budget the isolation stage may use before it is flagged.
    stage_share_warn: float = Field(default=0.15, gt=0.0, le=1.0)
    stage_share_fail: float = Field(default=0.3, gt=0.0, le=1.0)
    frame_ms: float = Field(default=20.0, gt=0.0)
    target_utilization: float = Field(default=0.7, gt=0.0, le=1.0)
    volumes_minutes: list[float] = Field(default_factory=lambda: [100_000.0, 1_000_000.0])
    #: Planning assumption: one general-purpose vCPU for a month, on demand (configurable).
    vcpu_usd_per_month: float = Field(default=32.6, ge=0.0)
    vcpu_price_basis: str = "assumption: about $0.0446 per vCPU hour on demand x 730 h"
    default_network: str = "us_hosted"
    networks: dict[str, NetworkProfile] = Field(default_factory=_default_networks)
    deployments: dict[str, DeploymentProfile] = Field(default_factory=_default_deployments)
    rtt_probe_host: str = "streaming.krisp.ai"
    rtt_probe_samples: int = Field(default=15, ge=3, le=100)


class ResilienceConfig(BaseModel):
    """Circuit breaker and fallback chain around the picker's paid isolation option."""

    enabled: bool = False
    timeout_ms: float = Field(default=2000.0, gt=0.0)
    #: Extra timeout per second of audio: the picker sends whole files at real-time pace.
    timeout_rtf: float = Field(default=1.5, ge=0.0)
    failure_threshold: int = Field(default=3, ge=1)
    reset_after_s: float = Field(default=5.0, ge=0.0)
    #: Local enhancers tried after the primary, in order; raw passthrough is always last.
    fallbacks: list[str] = Field(default_factory=lambda: ["deepfilternet"])


class PickerConfig(BaseModel):
    options: list[str] = Field(
        default_factory=lambda: ["raw", "rnnoise", "deepfilternet", "noisereduce", "krisp"]
    )
    placements: list[str] = Field(default_factory=lambda: list(PLACEMENTS))
    weights: ScoreWeights = Field(default_factory=ScoreWeights)
    scenario_weights: dict[str, ScoreWeights] = Field(default_factory=_default_presets)
    algorithmic_latency_ms: dict[str, float] = Field(default_factory=_default_latency)
    #: Compute cost is counted as rtf x chunk_ms on top of the algorithmic latency.
    chunk_ms: float = 20.0
    #: Pseudo-WER against the raw transcript favors raw, so it is shown but not scored.
    score_pseudo_wer: bool = False
    #: "exclude": rank only options that worked on every file. "common": rank on shared files.
    partial_policy: str = "exclude"
    krisp_reference_model: str = "vi_2_5_default"
    max_files: int = Field(default=20, ge=1)
    output_dir: Path = Path("outputs/picker/runs")
    cache_dir: Path = Path("data/cache/picker")
    app_host: str = "127.0.0.1"
    app_port: int = 7861
    krisp_api: KrispApiConfig = Field(default_factory=KrispApiConfig)
    cost: CostConfig = Field(default_factory=CostConfig)
    telephony: TelephonyConfig = Field(default_factory=TelephonyConfig)
    diagnostics: DiagnosticsConfig = Field(default_factory=DiagnosticsConfig)
    demo_presets: dict[str, DemoPreset] = Field(default_factory=_default_presets_demo)
    demo_data: DemoDataConfig = Field(default_factory=DemoDataConfig)
    enterprise: EnterpriseConfig = Field(default_factory=EnterpriseConfig)
    resilience: ResilienceConfig = Field(default_factory=ResilienceConfig)
    #: Default monthly audio hours for the cost estimate (0 hides it).
    monthly_hours: float = Field(default=0.0, ge=0.0)

    @field_validator("placements")
    @classmethod
    def _known_placements(cls, value: list[str]) -> list[str]:
        unknown = sorted(set(value) - set(PLACEMENTS))
        if unknown:
            raise ValueError(f"unknown placements {unknown}; known: {list(PLACEMENTS)}")
        return value

    @field_validator("partial_policy")
    @classmethod
    def _policy(cls, value: str) -> str:
        if value not in ("exclude", "common"):
            raise ValueError("partial_policy must be 'exclude' or 'common'")
        return value

    def weights_for(self, scenario: str) -> ScoreWeights:
        return self.scenario_weights.get(scenario, self.weights)
