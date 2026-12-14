"""Plain-language recommendation built only from the measured numbers."""

from __future__ import annotations

import math
from collections.abc import Sequence

from vibench.picker.models import (
    NO_ISOLATION,
    NO_METRICS,
    PLACEMENT_LABELS,
    PLACEMENT_SHORT,
    Advice,
    InputInfo,
    RankedConfig,
    Ranking,
    Recommendation,
)
from vibench.placement import ISOLATE_THEN_VAD, SPLIT, VAD_THEN_ISOLATE

SCENARIO_PHRASES = {
    "phone": "phone",
    "phone_calls": "phone",
    "call_center": "call center",
    "open_office": "open office",
    "work": "open office",
}

SMALL_SAMPLE_FILES = 10


def _fmt(value: float, digits: int = 1) -> str:
    return "n/a" if not math.isfinite(value) else f"{value:.{digits}f}"


def _scenario_phrase(scenario: str, inputs: Sequence[InputInfo]) -> str:
    if scenario in SCENARIO_PHRASES:
        return SCENARIO_PHRASES[scenario] + " "
    matched = {i.krisp_match.split("/")[0] for i in inputs if i.krisp_match}
    if len(matched) == 1 and len(inputs) == sum(1 for i in inputs if i.krisp_match):
        return SCENARIO_PHRASES.get(matched.pop(), "") + " "
    return ""


def _find(ranking: Ranking, option: str, placement: str) -> RankedConfig | None:
    for r in ranking.ranked:
        if r.summary.option == option and r.summary.placement == placement:
            return r
    return None


def _wer_sentence(ranking: Ranking, phrase: str, pseudo: bool) -> str | None:
    eligible = [r for r in ranking.eligible if math.isfinite(r.summary.wer_pct)]
    raw = _find(ranking, "raw", NO_ISOLATION)
    if not eligible or raw is None or not math.isfinite(raw.summary.wer_pct):
        return None
    label = "pseudo-WER" if pseudo else "WER"
    best = min(eligible, key=lambda r: r.summary.wer_pct)
    if raw.summary.wer_pct <= best.summary.wer_pct:
        return (
            f"On these {phrase}recordings raw audio had the lowest {label} "
            f"({_fmt(raw.summary.wer_pct)}%): isolation did not help transcription."
        )
    return (
        f"{best.summary.label} with {PLACEMENT_SHORT[best.summary.placement]} had the lowest "
        f"{label}: {_fmt(best.summary.wer_pct)}% versus {_fmt(raw.summary.wer_pct)}% for raw audio."
    )


def _bystander_sentence(ranking: Ranking, choice: RankedConfig) -> str | None:
    raw = _find(ranking, "raw", NO_ISOLATION)
    if raw is None or choice.summary.option == "raw":
        return None
    a, b = raw.summary.bystander_per_min, choice.summary.bystander_per_min
    if not (math.isfinite(a) and math.isfinite(b)):
        return None
    if _fmt(a) == _fmt(b):
        return (
            "Words written while only a bystander or noise was audible stayed at "
            f"{_fmt(a)} per minute with {choice.summary.label}, the same as raw audio."
        )
    verb = "fell" if b < a else "rose"
    return (
        "Words written while only a bystander or noise was audible "
        f"{verb} from {_fmt(a)} to {_fmt(b)} per minute with {choice.summary.label}."
    )


def _placement_sentence(ranking: Ranking, choice: RankedConfig) -> str | None:
    option = choice.summary.option
    if option == "raw":
        return None
    iso = _find(ranking, option, ISOLATE_THEN_VAD)
    vad_raw = _find(ranking, option, VAD_THEN_ISOLATE)
    split = _find(ranking, option, SPLIT)
    parts: list[str] = []
    if iso and vad_raw:
        a = iso.summary.false_barge_ins_per_min
        b = vad_raw.summary.false_barge_ins_per_min
        if math.isfinite(a) and math.isfinite(b):
            parts.append(
                f"With the VAD on isolated audio there were {_fmt(a, 2)} false barge-ins per "
                f"minute, versus {_fmt(b, 2)} when the VAD heard raw audio"
            )
    if split and iso:
        a, b = split.summary.wer_pct, iso.summary.wer_pct
        if math.isfinite(a) and math.isfinite(b):
            parts.append(
                f"the split path gave {_fmt(a)}% WER (STT on raw audio) versus {_fmt(b)}% "
                "when the STT heard isolated audio"
            )
    if not parts:
        return None
    return "Placement: " + "; ".join(parts) + "."


def explain(
    ranking: Ranking,
    inputs: Sequence[InputInfo],
    scenario: str,
    *,
    unavailable: dict[str, str],
    advice: Sequence[Advice] = (),
) -> Recommendation:
    choice = ranking.best
    pseudo = any(i.reference_source == "pseudo_raw_whisper" for i in inputs)
    phrase = _scenario_phrase(scenario, inputs)
    if choice is None:
        headline = "No option could be ranked."
        if any(r.excluded_reason == NO_METRICS for r in ranking.ranked):
            headline += f" {NO_METRICS}"
        elif ranking.budget_ms is not None and any(
            "over the latency budget" in (r.excluded_reason or "") for r in ranking.ranked
        ):
            headline += f" Nothing fits the {ranking.budget_ms:.0f} ms budget; try a larger one."
        reasons: list[str] = []
    else:
        s = choice.summary
        how = PLACEMENT_LABELS[s.placement]
        headline = f"Recommended: {s.label}, {how}. Score {_fmt(choice.score or 0.0, 2)}."
        reasons = [
            r
            for r in (
                _wer_sentence(ranking, phrase, pseudo),
                _bystander_sentence(ranking, choice),
                _placement_sentence(ranking, choice),
            )
            if r
        ]
        if s.option == "raw":
            reasons.append("Raw audio needs no extra compute and adds no latency.")
        elif math.isfinite(s.latency_ms) and math.isfinite(s.rtf):
            reasons.append(
                f"Estimated added latency: {s.latency_ms:.0f} ms (RTF {_fmt(s.rtf, 3)})."
            )
        elif math.isfinite(s.latency_ms):
            reasons.append(
                f"Estimated added latency: {s.latency_ms:.0f} ms (algorithmic delay only; "
                "compute was not measured here)."
            )
    over = sorted(
        {
            f"{r.summary.label} ({r.excluded_reason})"
            for r in ranking.ranked
            if r.excluded_reason and "budget" in r.excluded_reason
        }
    )
    if over:
        reasons.append("Left out: " + "; ".join(over) + ".")
    for label, why in sorted(unavailable.items()):
        reasons.append(f"{label}: {why}.")

    caveats: list[str] = [
        "Score 1.00 means best on every scored metric among the options compared here; it is "
        "relative, not absolute."
    ]
    if pseudo:
        caveats.append(
            "Some files had no reference transcript. Their WER is pseudo-WER against the raw "
            "Whisper transcript, which favors raw audio."
        )
    if any(i.segments_source == "none" for i in inputs):
        caveats.append(
            "Files without speaker labels cannot measure bystander words, false triggers or "
            "barge-ins; add a .segments.json or Audacity .labels.txt file to measure them."
        )
    if len(inputs) < SMALL_SAMPLE_FILES:
        caveats.append(f"Only {len(inputs)} file(s): differences of a few points may be noise.")
    caveats.append(
        "Latency is algorithmic delay from config plus measured compute (RTF x chunk), not a "
        "streaming measurement; network time for cloud APIs is not included."
    )
    for metric, why in sorted(ranking.dropped_metrics.items()):
        caveats.append(f"Not scored: {metric} ({why}).")
    return Recommendation(choice, headline, tuple(reasons), tuple(caveats), tuple(advice))
