"""Pool per-file measurements and rank configurations with a transparent weighted score.

Score = 1 - sum(weight_m * norm_m) / sum(weight_m), where norm_m is the min-max normalized
value of metric m among the eligible configurations (0 = best, 1 = worst). A score of 1
means best on every scored metric. Metrics missing for any eligible configuration are
dropped from the score and reported, never silently imputed.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence

from vibench.picker.models import (
    NO_METRICS,
    STATUS_OK,
    ConfigSummary,
    FileMeasurement,
    OptionSpec,
    RankedConfig,
    Ranking,
)
from vibench.picker_config import ScoreWeights

#: score metric name -> ConfigSummary attribute (all "lower is better")
METRIC_FIELDS: dict[str, str] = {
    "wer": "wer_pct",
    "bystander_words": "bystander_per_min",
    "false_barge_ins": "false_barge_ins_per_min",
    "false_triggers": "false_triggers_per_min",
    "missed_speech": "miss_pct",
    "turn_start_delay": "turn_delay_ms",
    "rtf": "rtf",
    "short_turn_drop": "short_turn_drop_pct",
    "silence_hallucinations": "halluc_per_min",
}


def _ratio(num: float, den: float, scale: float) -> float:
    ok = math.isfinite(den) and den > 0 and math.isfinite(num)
    return scale * num / den if ok else math.nan


def _finite_sum(values: Iterable[float]) -> float:
    vals = [v for v in values if math.isfinite(v)]
    return float(sum(vals)) if vals else math.nan


def summarize(
    measurements: Sequence[FileMeasurement],
    options: Sequence[OptionSpec],
    latency_ms: Mapping[str, float],
    chunk_ms: float,
    files: Sequence[str],
    restrict_to: set[str] | None = None,
) -> list[ConfigSummary]:
    """One summary per (option, placement), pooled over files (corpus-level ratios)."""
    by_cfg: dict[tuple[str, str], list[FileMeasurement]] = {}
    for m in measurements:
        by_cfg.setdefault((m.option, m.placement), []).append(m)
    labels = {o.name: o for o in options}
    out: list[ConfigSummary] = []
    for (option, placement), rows in by_cfg.items():
        spec = labels[option]
        considered = [r for r in rows if restrict_to is None or r.file in restrict_to]
        ok = [r for r in considered if r.status == STATUS_OK]
        reasons = sorted({r.reason for r in considered if r.status != STATUS_OK and r.reason})
        delays = [d for r in ok for d in r.turn_start_delays]
        rtfs = [r.rtf for r in ok if math.isfinite(r.rtf)]
        rtf = statistics.median(rtfs) if rtfs else math.nan
        algo = latency_ms.get(spec.latency_key, math.nan)
        latency = algo + (rtf * chunk_ms if math.isfinite(rtf) else 0.0)
        total = len(considered) if restrict_to is not None else len(files)
        onsets = [r.onset_loss_db for r in ok if math.isfinite(r.onset_loss_db)]
        silences = [r.digital_silence_pct for r in ok if math.isfinite(r.digital_silence_pct)]
        probed = [r for r in ok if math.isfinite(r.halluc_words)]
        out.append(
            ConfigSummary(
                option=option,
                label=spec.label,
                placement=placement,
                files_ok=len(ok),
                files_total=total,
                wer_pct=_ratio(
                    _finite_sum(r.errors for r in ok), _finite_sum(r.ref_words for r in ok), 100
                ),
                bystander_per_min=_ratio(
                    _finite_sum(r.bystander_words for r in ok),
                    sum(r.bystander_seconds for r in ok),
                    60,
                ),
                false_triggers_per_min=_ratio(
                    _finite_sum(r.false_triggers for r in ok), sum(r.non_target_s for r in ok), 60
                ),
                false_barge_ins_per_min=_ratio(
                    _finite_sum(r.false_barge_ins for r in ok), sum(r.non_target_s for r in ok), 60
                ),
                miss_pct=_ratio(
                    _finite_sum(r.missed_target_s for r in ok), sum(r.target_s for r in ok), 100
                ),
                turn_delay_ms=1000.0 * statistics.fmean(delays) if delays else math.nan,
                rtf=rtf,
                latency_ms=latency,
                onset_loss_db=statistics.median(onsets) if onsets else math.nan,
                short_turn_drop_pct=_ratio(
                    _finite_sum(r.short_turns_dropped for r in ok),
                    _finite_sum(r.short_turns for r in ok),
                    100,
                ),
                digital_silence_pct=statistics.fmean(silences) if silences else math.nan,
                halluc_per_min=_ratio(
                    _finite_sum(r.halluc_words for r in probed),
                    sum(r.no_speech_s for r in probed),
                    60,
                ),
                unavailable_reason="; ".join(reasons)
                or (spec.unavailable_reason if len(ok) < total else None),
            )
        )
    return out


def common_files(measurements: Sequence[FileMeasurement]) -> set[str]:
    """Files on which every option that worked at least once worked."""
    files = {m.file for m in measurements}
    working = {m.option for m in measurements if m.status == STATUS_OK}
    for m in measurements:
        if m.option in working and m.status != STATUS_OK:
            files.discard(m.file)
    return files


def rank(
    summaries: Sequence[ConfigSummary],
    weights: ScoreWeights,
    budget_ms: float | None,
    *,
    score_wer: bool = True,
) -> Ranking:
    excluded: dict[str, str] = {}
    for s in summaries:
        if s.files_ok == 0:
            excluded[s.config_id] = s.unavailable_reason or "did not run on any file"
        elif s.files_ok < s.files_total:
            missing = s.files_total - s.files_ok
            why = s.unavailable_reason or "failed"
            excluded[s.config_id] = f"missing on {missing} of {s.files_total} files: {why}"
        elif budget_ms is not None and math.isfinite(s.latency_ms) and s.latency_ms > budget_ms:
            excluded[s.config_id] = (
                f"over the latency budget: est. {s.latency_ms:.0f} ms > {budget_ms:.0f} ms"
            )
    eligible = [s for s in summaries if s.config_id not in excluded]

    wanted = {k: float(v) for k, v in weights.model_dump().items() if v > 0}
    dropped: dict[str, str] = {}
    if not score_wer and "wer" in wanted:
        wanted.pop("wer")
        dropped["wer"] = "reference is the raw Whisper transcript (pseudo-WER favors raw)"
    used: dict[str, float] = {}
    for metric, weight in wanted.items():
        values = [getattr(s, METRIC_FIELDS[metric]) for s in eligible]
        if not values:
            continue
        if all(math.isfinite(v) for v in values):
            used[metric] = weight
        else:
            dropped[metric] = "not measured for every option (needs labels, a reference or timing)"

    if not used:
        # An empty sum of penalties is not evidence of a perfect score.
        excluded.update({s.config_id: NO_METRICS for s in eligible})
        eligible = []

    total_w = sum(used.values())
    scored: list[RankedConfig] = []
    for s in eligible:
        penalties: dict[str, float] = {}
        for metric, weight in used.items():
            values = [getattr(e, METRIC_FIELDS[metric]) for e in eligible]
            lo, hi = min(values), max(values)
            value = getattr(s, METRIC_FIELDS[metric])
            norm = (value - lo) / (hi - lo) if hi > lo else 0.0
            penalties[metric] = weight * norm / total_w
        score = 1.0 - sum(penalties.values())
        scored.append(RankedConfig(s, None, score, penalties))
    scored.sort(
        key=lambda r: (
            -(r.score or 0.0),
            r.summary.latency_ms if math.isfinite(r.summary.latency_ms) else math.inf,
            r.summary.config_id,
        )
    )
    ranked = [RankedConfig(r.summary, i + 1, r.score, r.penalties) for i, r in enumerate(scored)]
    ranked += [
        RankedConfig(s, None, None, {}, excluded[s.config_id])
        for s in summaries
        if s.config_id in excluded
    ]
    return Ranking(tuple(ranked), used, dropped, budget_ms)
