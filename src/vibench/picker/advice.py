"""Actionable findings (badges) from the diagnostics, written from measured numbers only."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence

from vibench.picker.models import (
    ADVICE_INFO,
    ADVICE_OK,
    ADVICE_WARN,
    NO_ISOLATION,
    Advice,
    ConfigSummary,
    InputInfo,
    RankedConfig,
    Ranking,
    TelephonyCheck,
    VadSweep,
)
from vibench.picker_config import DiagnosticsConfig

SMALL_SAMPLE_FILES = 10

PLACEMENT_WHY = {
    "split": (
        "Use the split path: the VAD hears isolated audio, so bystanders and noise trigger "
        "fewer barge-ins, while the STT hears raw audio, so isolation artifacts cost no words."
    ),
    "isolate_then_vad": (
        "Isolate first, then run VAD and STT on the isolated audio: isolation helped both "
        "turn-taking and transcription on these files."
    ),
    "vad_then_isolate": (
        "Run the VAD on raw audio and send isolated audio only to the STT: isolation helped "
        "transcription but made the VAD worse on these files."
    ),
    NO_ISOLATION: "Bypass isolation: no option beat raw audio on these files.",
}


def _f(value: float, digits: int = 1) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.{digits}f}"


def _raw(ranking: Ranking) -> ConfigSummary | None:
    for r in ranking.ranked:
        if r.summary.option == "raw":
            return r.summary
    return None


def _telephony_advice(check: TelephonyCheck) -> Advice:
    raw, best = check.raw, check.best_isolated
    metric = "pseudo-WER" if check.pseudo_reference else "WER"
    if raw is None:
        return Advice(ADVICE_INFO, "telephony", "8 kHz check incomplete", "Raw audio failed.")
    raw_wer = raw.summary.wer_pct
    if best is None:
        return Advice(
            ADVICE_WARN,
            "telephony",
            "Bypass on 8 kHz telephony",
            "No isolation option could be ranked on the 8 kHz G.711 version of these files.",
        )
    best_wer = best.summary.wer_pct
    numbers = (
        f"{metric} {_f(raw_wer)}% raw vs {_f(best_wer)}% for {best.summary.label} "
        f"({best.summary.placement})"
    )
    if check.bypass:
        return Advice(
            ADVICE_WARN,
            "telephony",
            "Bypass on 8 kHz telephony",
            f"On a simulated 8 kHz G.711 phone channel, raw audio did best: {numbers}. Route "
            "phone calls around the isolator, or test a telephony-specific model.",
        )
    if math.isfinite(raw_wer) and math.isfinite(best_wer) and best_wer >= raw_wer - 0.05:
        return Advice(
            ADVICE_INFO,
            "telephony",
            "No transcription gain on 8 kHz",
            f"On a simulated 8 kHz G.711 phone channel, isolation did not lower {metric}: "
            f"{numbers}. Keep it only for the barge-in and bystander gains in the ranking, or "
            "bypass it on phone calls to save compute.",
        )
    return Advice(
        ADVICE_OK,
        "telephony",
        "Holds up on 8 kHz",
        f"On a simulated 8 kHz G.711 phone channel, isolation still helped: {numbers}.",
    )


def _sweep_advice(sweep: VadSweep, stream: str) -> Advice | None:
    if sweep.best_threshold is None:
        return None
    cfg = sweep.at(sweep.configured)
    best = sweep.at(sweep.best_threshold)
    if cfg is None or best is None:
        return None
    if not sweep.retune:
        return Advice(
            ADVICE_OK,
            "vad_threshold",
            "VAD threshold fine",
            f"On {stream} audio the configured threshold {sweep.configured:g} is within the "
            "margin of the best one in the sweep.",
        )
    return Advice(
        ADVICE_WARN,
        "vad_threshold",
        "Retune VAD threshold",
        f"On {stream} audio a threshold of {sweep.best_threshold:g} gave {_f(best.miss_pct)}% "
        f"missed speech and {_f(best.false_barge_ins_per_min, 2)} false barge-ins/min, versus "
        f"{_f(cfg.miss_pct)}% and {_f(cfg.false_barge_ins_per_min, 2)} at "
        f"{sweep.configured:g}. Isolation shifts speech probabilities "
        f"(mean on target speech {_f(sweep.target_prob, 2)}).",
    )


def build_advice(
    ranking: Ranking,
    inputs: Sequence[InputInfo],
    cfg: DiagnosticsConfig,
    *,
    telephony: TelephonyCheck | None = None,
    sweeps: Mapping[str, VadSweep] | None = None,
    unavailable: Mapping[str, str] | None = None,
) -> tuple[Advice, ...]:
    out: list[Advice] = []
    choice: RankedConfig | None = ranking.best
    raw = _raw(ranking)
    placement = choice.summary.placement if choice else NO_ISOLATION
    out.append(Advice(ADVICE_INFO, "placement", "Placement", PLACEMENT_WHY[placement]))
    if telephony is not None:
        out.append(_telephony_advice(telephony))
    if choice is not None and choice.summary.option != "raw":
        s = choice.summary
        if math.isfinite(s.onset_loss_db):
            if s.onset_loss_db > cfg.onset_warn_db:
                out.append(
                    Advice(
                        ADVICE_WARN,
                        "onset",
                        "Onset clipping",
                        f"{s.label} removes {_f(s.onset_loss_db)} dB more from the first "
                        f"{cfg.onset_window_s * 1000:.0f} ms of each turn than from the rest. "
                        "Raise VAD speech padding to 200 to 300 ms or lower the suppression "
                        "level.",
                    )
                )
            else:
                out.append(
                    Advice(
                        ADVICE_OK,
                        "onset",
                        "Turn onsets intact",
                        f"First {cfg.onset_window_s * 1000:.0f} ms of each turn lose "
                        f"{_f(s.onset_loss_db)} dB relative to the rest (warn above "
                        f"{cfg.onset_warn_db:g} dB).",
                    )
                )
        raw_drop = raw.short_turn_drop_pct if raw else math.nan
        if math.isfinite(s.short_turn_drop_pct):
            worse = math.isfinite(raw_drop) and s.short_turn_drop_pct > raw_drop
            out.append(
                Advice(
                    ADVICE_WARN if worse else ADVICE_OK,
                    "short_turns",
                    "Short turns dropped" if worse else "Short turns kept",
                    f"{_f(s.short_turn_drop_pct, 0)}% of turns under "
                    f"{cfg.short_turn_max_s:g} s never opened the VAD, versus "
                    f"{_f(raw_drop, 0)}% with raw audio.",
                )
            )
        raw_h = raw.halluc_per_min if raw else math.nan
        silence = s.digital_silence_pct
        more_halluc = (
            math.isfinite(s.halluc_per_min)
            and math.isfinite(raw_h)
            and s.halluc_per_min - raw_h > cfg.halluc_warn_per_min
        )
        zeros = math.isfinite(silence) and silence > cfg.digital_silence_warn_pct
        if more_halluc or zeros:
            out.append(
                Advice(
                    ADVICE_WARN,
                    "silence",
                    "Silence hallucination risk",
                    f"Ungated STT wrote {_f(s.halluc_per_min)} words/min during no-speech time "
                    f"(raw {_f(raw_h)}), and {_f(silence)}% of the output is digital "
                    "silence. Keep STT vad_filter on and add comfort noise near -60 dBFS.",
                )
            )
        elif math.isfinite(s.halluc_per_min) or math.isfinite(silence):
            out.append(
                Advice(
                    ADVICE_OK,
                    "silence",
                    "No extra silence hallucinations",
                    f"Ungated STT wrote {_f(s.halluc_per_min)} words/min during no-speech time "
                    f"(raw {_f(raw_h)}); {_f(silence)}% of the output is digital silence.",
                )
            )
    if sweeps:
        stream_option = "raw"
        if choice is not None and placement in ("isolate_then_vad", "split"):
            stream_option = choice.summary.option
        sweep = sweeps.get(stream_option)
        if sweep is not None:
            item = _sweep_advice(sweep, "isolated" if stream_option != "raw" else "raw")
            if item:
                out.append(item)
    for label, why in sorted((unavailable or {}).items()):
        out.append(Advice(ADVICE_INFO, "unavailable", f"{label} not run", why))
    if len(inputs) < SMALL_SAMPLE_FILES:
        out.append(
            Advice(
                ADVICE_INFO,
                "sample_size",
                f"Small sample ({len(inputs)} files)",
                "Differences of a few points may be noise; add more recordings to confirm.",
            )
        )
    if any(
        r.excluded_reason is None and r.summary.label.startswith("Krisp API")
        for r in ranking.ranked
    ):
        out.append(
            Advice(
                ADVICE_INFO,
                "krisp_network",
                "Krisp API latency excludes the network",
                "The estimated latency covers the 30 ms frame and the model only. Each frame "
                "also travels to Krisp and back, and the measured RTF of a streaming API "
                "includes real-time pacing. Measure the round trip from your own servers "
                "before relying on a tight latency budget.",
            )
        )
    return tuple(out)
