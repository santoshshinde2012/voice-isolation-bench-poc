"""Runs every option and placement on a set of recordings. Components are injected."""

from __future__ import annotations

import math
import time
import uuid
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import numpy as np

from vibench.datasets.base import Dataset
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.picker import diagnostics as diag
from vibench.picker.advice import build_advice
from vibench.picker.cost import estimate_costs
from vibench.picker.diff import counts, word_diff
from vibench.picker.enterprise import assess, quality_from_ranking, rtf_from_rows
from vibench.picker.explain import explain
from vibench.picker.models import (
    ADVICE_WARN,
    ConfigSummary,
    FileMeasurement,
    OptionSpec,
    RankedConfig,
    Ranking,
    TelephonyCheck,
    VadSweep,
)
from vibench.picker.passes import FilePass, PassResult
from vibench.picker.run_types import (
    PSEUDO,
    DiffView,
    PickerComponents,
    PickRequest,
    PickRun,
    Progress,
    run_dir,
)
from vibench.picker.scoring import common_files, rank, summarize
from vibench.picker.snippets import plan_pipeline
from vibench.picker.telephony import telephony_verdict
from vibench.picker_config import PickerConfig
from vibench.placement import Stream
from vibench.placement import get as get_placement

__all__ = [
    "DiffView",
    "PickRequest",
    "PickRun",
    "PickerComponents",
    "PickerEngine",
    "Progress",
    "run_dir",
]


def _new_run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


class PickerEngine:
    def __init__(
        self,
        cfg: PickerConfig,
        components: PickerComponents,
        clock: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.cfg = cfg
        self.c = components
        self.sr = components.sample_rate
        self.cache = components.cache or EnhancedAudioCache(cfg.cache_dir, self.sr, clock)
        self._files = FilePass(cfg, components, self.cache)

    def _rank(
        self, res: PassResult, request: PickRequest, options: Sequence[OptionSpec]
    ) -> tuple[list[ConfigSummary], Ranking, bool]:
        files = [u.key for u in res.utterances]
        restrict = common_files(res.rows) if self.cfg.partial_policy == "common" else None
        summaries = summarize(
            res.rows,
            options,
            self.cfg.algorithmic_latency_ms,
            self.cfg.chunk_ms,
            files,
            restrict,
        )
        pseudo = any(i.reference_source == PSEUDO for i in res.inputs)
        ranking = rank(
            summaries,
            self.cfg.weights_for(request.scenario),
            request.budget_ms,
            score_wer=self.cfg.score_pseudo_wer or not pseudo,
        )
        return summaries, ranking, pseudo

    def _sweeps(self, res: PassResult) -> dict[str, VadSweep]:
        dc = self.cfg.diagnostics
        configured = self.c.vad_cfg.threshold
        thresholds = sorted({*dc.vad_thresholds, configured})
        segs = {u.key: u.segments for u in res.utterances if u.segments}
        if not segs:
            return {}
        labels = {o.name: o.label for o in self.c.options}
        out: dict[str, VadSweep] = {}
        for stream, by_file in res.probs.items():
            items = [diag.SweepInput(p, segs[k]) for k, p in by_file.items() if k in segs]
            if not items:
                continue
            points = diag.sweep_thresholds(
                items,
                self.c.vad.frame_s,
                self.c.vad_cfg,
                self.c.barge_in,
                thresholds,
                dc.barge_in_weight,
            )
            probs = [
                diag.target_probability(i.probs, self.c.vad.frame_s, i.segments) for i in items
            ]
            finite = [p for p in probs if math.isfinite(p)]
            out[stream] = VadSweep(
                option=stream,
                label=labels.get(stream, stream),
                points=tuple(points),
                configured=configured,
                best_threshold=diag.best_threshold(points, configured),
                target_prob=float(np.mean(finite)) if finite else math.nan,
                retune=diag.needs_retune(points, configured, dc.retune_margin),
            )
        return out

    def _diffs(self, res: PassResult, ranking: Ranking) -> dict[str, list[DiffView]]:
        picks: list[RankedConfig] = []
        raw = next((r for r in ranking.ranked if r.summary.option == "raw"), None)
        if raw is not None:
            picks.append(raw)
        for r in ranking.eligible:
            if len(picks) >= 3:
                break
            if r.summary.option != "raw":
                picks.append(r)
        out: dict[str, list[DiffView]] = {}
        for utt in res.utterances:
            views: list[DiffView] = []
            for r in picks:
                words = res.words.get(utt.key, {}).get(r.summary.config_id)
                if words is None:
                    continue
                tokens = word_diff(utt.reference_text, words, utt.segments, self.c.normalize)
                views.append(
                    DiffView(r.summary.config_id, r.summary.label, tuple(tokens), counts(tokens))
                )
            out[utt.key] = views
        return out

    # -------------------------------------------------------------------- run --
    def run(
        self,
        dataset: Dataset,
        request: PickRequest | None = None,
        *,
        progress: Progress | None = None,
    ) -> PickRun:
        request = request or PickRequest()
        options = [
            option for option in self.c.options if request.include_krisp or option.name != "krisp"
        ]
        notify = progress or (lambda _f, _m: None)
        utterances = list(dataset.items())
        telephony_on = request.telephony_check and self.c.channel is not None
        main_span = (0.0, 0.6 if telephony_on else 0.95)
        main = self._files._pass(utterances, notify, main_span, options, probe=True, stage="main")
        summaries, ranking, pseudo = self._rank(main, request, options)
        telephony: TelephonyCheck | None = None
        tel_rows: list[FileMeasurement] = []
        if telephony_on:
            tel_utts = self._files._telephony_utterances(main.utterances)
            tel = self._files._pass(
                tel_utts, notify, (0.6, 0.95), options, probe=False, stage="8 kHz"
            )
            tel_rows = tel.rows
            _, tel_ranking, tel_pseudo = self._rank(tel, request, options)
            telephony = telephony_verdict(
                tel_ranking, tel_pseudo, self.cfg.telephony.bypass_margin_wer
            )
        notify(0.96, "diagnostics")
        sweeps = self._sweeps(main)
        unavailable = {
            s.label: s.unavailable_reason
            for s in summaries
            if s.unavailable_reason and s.files_ok < s.files_total
        }
        advice = build_advice(
            ranking,
            main.inputs,
            self.cfg.diagnostics,
            telephony=telephony,
            sweeps=sweeps,
            unavailable=unavailable,
        )
        recommendation = explain(
            ranking, main.inputs, request.scenario, unavailable=unavailable, advice=advice
        )
        choice = ranking.best
        plan = None
        if choice is not None:
            warn_codes = {a.code for a in advice if a.level == ADVICE_WARN}
            placement = get_placement(choice.summary.placement)
            vad_stream = choice.summary.option if placement.vad_hears is Stream.ISOLATED else "raw"
            plan = plan_pipeline(
                choice,
                self.c.vad_cfg,
                telephony=telephony,
                sweep=sweeps.get(vad_stream),
                onset_clipping="onset" in warn_codes,
                digital_silence="silence" in warn_codes,
            )
        return PickRun(
            run_id=_new_run_id(),
            created=datetime.now(UTC).isoformat(timespec="seconds"),
            request=request,
            inputs=main.inputs,
            options=options,
            measurements=main.rows,
            ranking=ranking,
            recommendation=recommendation,
            audio=main.audio,
            sample_rate=self.sr,
            telephony=telephony,
            telephony_measurements=tel_rows,
            sweeps=sweeps,
            costs=estimate_costs(request.monthly_hours, options, summaries, self.cfg.cost),
            plan=plan,
            diffs=self._diffs(main, ranking),
            enterprise=assess(
                self.cfg.enterprise,
                rtf_from_rows(main.rows),
                {} if pseudo else quality_from_ranking(ranking),
                requirements=request.compliance,
                network=request.network or None,
                peak_factor=self.cfg.cost.peak_factor,
            ),
        )
