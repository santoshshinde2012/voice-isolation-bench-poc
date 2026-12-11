"""Typed configuration for the voice isolation picker (``picker:`` in the YAML config)."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, Field, field_validator

PLACEMENTS = ("isolate_then_vad", "vad_then_isolate", "split")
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
