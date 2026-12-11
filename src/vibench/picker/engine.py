"""Runs every option and placement on a set of recordings. Components are injected."""

from __future__ import annotations

import dataclasses
import logging
import math
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import numpy.typing as npt

from vibench.agent.simulator import simulate
from vibench.agent.vad import FrameVAD, SpeechRegion, gate_audio, probs_to_regions
from vibench.audio import AudioClip, FloatArray, load_audio, save_audio
from vibench.config import BargeInConfig, VADConfig
from vibench.datasets.base import Dataset, Utterance
from vibench.datasets.krisp_index import file_sha256
from vibench.enhancers.base import EnhancerUnavailableError
from vibench.metrics.base import Metric, MetricInput
from vibench.picker import diagnostics as diag
from vibench.picker.advice import build_advice
from vibench.picker.cost import estimate_costs
from vibench.picker.diff import Token, counts, word_diff
from vibench.picker.explain import explain
from vibench.picker.models import (
    ADVICE_WARN,
    NO_ISOLATION,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    ConfigSummary,
    CostRow,
    FileMeasurement,
    InputInfo,
    OptionSpec,
    RankedConfig,
    Ranking,
    Recommendation,
    TelephonyCheck,
    VadSweep,
)
from vibench.picker.scoring import common_files, rank, summarize
from vibench.picker.snippets import PipelinePlan, plan_pipeline
from vibench.picker.telephony import ChannelSimulator
from vibench.picker_config import PickerConfig
from vibench.transcribe.base import Transcriber, Transcript, Word

log = logging.getLogger(__name__)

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


@dataclass(frozen=True)
class PickRequest:
    budget_ms: float | None = None
    scenario: str = "any"
    telephony_check: bool = False
    monthly_hours: float = 0.0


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

    @property
    def scenario(self) -> str:
        return self.request.scenario

    @property
    def budget_ms(self) -> float | None:
        return self.request.budget_ms


@dataclass
class _PassResult:
    utterances: list[Utterance]
    inputs: list[InputInfo]
    rows: list[FileMeasurement]
    audio: dict[str, dict[str, FloatArray]]
    #: stream ("raw" or option name) -> file key -> VAD probabilities
    probs: dict[str, dict[str, npt.NDArray[np.float64]]]
    #: file key -> config id -> words the STT wrote (VAD-gated)
    words: dict[str, dict[str, tuple[Word, ...]]]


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
        self._clock = clock
        self._warmed: set[str] = set()

    # ---------------------------------------------------------------- helpers --
    def _probs(self, samples: FloatArray) -> npt.NDArray[np.float64]:
        return self.c.vad.probabilities(samples, self.sr)

    def _regions(self, probs: npt.NDArray[np.float64]) -> list[SpeechRegion]:
        return probs_to_regions(probs, self.c.vad.frame_s, self.c.vad_cfg)

    def _enhance(self, spec: OptionSpec, clip: AudioClip, digest: str) -> tuple[FloatArray, float]:
        assert spec.enhancer is not None
        if spec.name == "raw":
            return clip.samples, 0.0
        path = self.cfg.cache_dir / spec.enhancer.name / f"{digest[:24]}.wav"
        timing = path.with_suffix(".rtf")
        if path.exists() and timing.exists():
            return load_audio(path, self.sr), float(timing.read_text())
        if spec.warm_up and spec.enhancer.general and spec.name not in self._warmed:
            spec.enhancer.enhance(AudioClip("warmup", np.zeros(self.sr, dtype=np.float32), self.sr))
            self._warmed.add(spec.name)
        t0 = self._clock()
        out = spec.enhancer.enhance(clip).samples
        elapsed = self._clock() - t0
        rtf = elapsed / clip.duration if spec.enhancer.general and clip.duration else math.nan
        save_audio(path, out, self.sr)
        timing.write_text(repr(rtf))
        return out, rtf

    def _stream_checks(
        self, utt: Utterance, samples: FloatArray, probe: bool
    ) -> tuple[float, float, float]:
        """(digital silence %, hallucinated words, no-speech seconds) for one audio stream."""
        dc = self.cfg.diagnostics
        silence = diag.digital_silence_pct(samples, self.sr, dc.digital_silence_dbfs)
        tol = self.c.barge_in.boundary_tolerance_s
        no_speech = diag.no_speech_seconds(utt.segments, tol)
        if not probe or no_speech <= 0:
            return silence, math.nan, 0.0
        words = self.c.transcriber.transcribe(samples, self.sr, vad_filter=False).words
        return silence, float(diag.hallucinated_words(words, utt.segments, tol)), no_speech

    def _measure(
        self,
        utt: Utterance,
        option: str,
        placement: str,
        stt_audio: FloatArray,
        regions: Sequence[SpeechRegion],
        rtf: float,
        extra: Mapping[str, float],
    ) -> tuple[FileMeasurement, Transcript]:
        gated = gate_audio(stt_audio, self.sr, regions)
        transcript = self.c.transcriber.transcribe(gated, self.sr)
        inp = MetricInput(utt, gated, self.sr, None, transcript)
        wer = self.c.wer_metric.compute(inp) if utt.reference_text.strip() else {}
        bys = self.c.bystander_metric.compute(inp)
        errors = wer["substitutions"] + wer["deletions"] + wer["insertions"] if wer else math.nan
        base = FileMeasurement(
            file=utt.key,
            option=option,
            placement=placement,
            status=STATUS_OK,
            rtf=rtf,
            errors=errors,
            ref_words=wer.get("ref_words", math.nan) if wer else math.nan,
            bystander_words=bys.get("bystander_words", math.nan),
            bystander_seconds=bys.get("bystander_seconds", 0.0),
            onset_loss_db=extra.get("onset_loss_db", math.nan),
            digital_silence_pct=extra.get("digital_silence_pct", math.nan),
            halluc_words=extra.get("halluc_words", math.nan),
            no_speech_s=extra.get("no_speech_s", 0.0),
        )
        if not utt.segments:
            return base, transcript
        tm = simulate(regions, utt.segments, self.c.barge_in)
        short, dropped = diag.short_turn_counts(
            regions, utt.segments, self.cfg.diagnostics.short_turn_max_s
        )
        return (
            dataclasses.replace(
                base,
                false_triggers=float(tm.false_triggers),
                false_barge_ins=float(tm.false_barge_ins),
                non_target_s=tm.non_target_seconds,
                target_s=tm.target_seconds,
                missed_target_s=tm.missed_target_seconds,
                turn_start_delays=tm.turn_start_delays,
                short_turns=float(short) if short else math.nan,
                short_turns_dropped=float(dropped) if short else math.nan,
            ),
            transcript,
        )

    def _placements(self, spec: OptionSpec) -> list[str]:
        return [NO_ISOLATION] if spec.name == "raw" else list(self.cfg.placements)

    # ------------------------------------------------------------------ passes --
    def _pass(
        self,
        utterances: Sequence[Utterance],
        notify: Progress,
        span: tuple[float, float],
        *,
        probe: bool,
        stage: str,
    ) -> _PassResult:
        options = list(self.c.options)
        steps = max(1, len(utterances) * len(options))
        done = 0
        res = _PassResult([], [], [], {}, {"raw": {}}, {})
        onset_window = self.cfg.diagnostics.onset_window_s
        for utt in utterances:
            clip = AudioClip(utt.key, load_audio(utt.audio_path, self.sr), self.sr, dict(utt.meta))
            digest = file_sha256(utt.audio_path)
            raw_probs = self._probs(clip.samples)
            raw_regions = self._regions(raw_probs)
            res.probs["raw"][utt.key] = raw_probs
            ref_source = utt.meta.get("reference_source", "none")
            if not utt.reference_text.strip():
                pseudo_text = self.c.transcriber.transcribe(clip.samples, self.sr).text
                utt = dataclasses.replace(
                    utt, reference_text=pseudo_text, meta={**utt.meta, "reference_source": PSEUDO}
                )
                ref_source = PSEUDO
            res.utterances.append(utt)
            res.inputs.append(
                InputInfo(
                    file=utt.audio_path.name if stage == "main" else utt.meta.get("name", ""),
                    duration_s=round(clip.duration, 2),
                    reference_source=ref_source,
                    segments_source=utt.meta.get("segments_source", "none"),
                    krisp_match=utt.meta.get("krisp_match"),
                )
            )
            res.audio[utt.key] = {}
            res.words[utt.key] = {}
            raw_silence, raw_halluc, no_speech = self._stream_checks(utt, clip.samples, probe)
            raw_extra = {
                "onset_loss_db": 0.0,
                "digital_silence_pct": raw_silence,
                "halluc_words": raw_halluc,
                "no_speech_s": no_speech,
            }
            for spec in options:
                frac = span[0] + (span[1] - span[0]) * done / steps
                notify(frac, f"{stage}: {utt.audio_path.name}: {spec.label}")
                done += 1
                placements = self._placements(spec)
                if spec.enhancer is None:
                    reason = spec.unavailable_reason or "not available"
                    res.rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                try:
                    enhanced, rtf = self._enhance(spec, clip, digest)
                except EnhancerUnavailableError as exc:
                    reason = spec.unavailable_reason or str(exc)
                    res.rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                except Exception as exc:
                    log.exception("option failed", extra={"file": utt.key, "option": spec.name})
                    res.rows += [
                        FileMeasurement(
                            utt.key, spec.name, p, STATUS_FAILED, f"{type(exc).__name__}: {exc}"
                        )
                        for p in placements
                    ]
                    continue
                res.audio[utt.key][spec.name] = enhanced
                if spec.name == "raw":
                    row, tr = self._measure(
                        utt, "raw", NO_ISOLATION, clip.samples, raw_regions, rtf, raw_extra
                    )
                    res.rows.append(row)
                    res.words[utt.key][f"raw/{NO_ISOLATION}"] = tr.words
                    continue
                enh_probs = self._probs(enhanced)
                res.probs.setdefault(spec.name, {})[utt.key] = enh_probs
                enh_regions = self._regions(enh_probs)
                silence, halluc, _ = self._stream_checks(utt, enhanced, probe)
                onset = diag.onset_loss_db(
                    clip.samples, enhanced, self.sr, utt.segments, onset_window
                )
                enh_extra = {
                    "onset_loss_db": onset,
                    "digital_silence_pct": silence,
                    "halluc_words": halluc,
                    "no_speech_s": no_speech,
                }
                split_extra = {**raw_extra, "onset_loss_db": onset}
                plan = {
                    "isolate_then_vad": (enhanced, enh_regions, enh_extra),
                    "vad_then_isolate": (enhanced, raw_regions, enh_extra),
                    "split": (clip.samples, enh_regions, split_extra),
                }
                for placement in placements:
                    stt_audio, regions, extra = plan[placement]
                    row, tr = self._measure(
                        utt, spec.name, placement, stt_audio, regions, rtf, extra
                    )
                    res.rows.append(row)
                    res.words[utt.key][f"{spec.name}/{placement}"] = tr.words
            log.info("picker file done", extra={"file": utt.key, "stage": stage})
        return res

    def _telephony_utterances(self, utterances: Sequence[Utterance]) -> list[Utterance]:
        assert self.c.channel is not None
        out: list[Utterance] = []
        folder = self.cfg.cache_dir / "telephony" / self.c.channel.name
        for utt in utterances:
            digest = file_sha256(utt.audio_path)
            path = folder / f"{digest[:24]}.wav"
            if not path.exists():
                samples = load_audio(utt.audio_path, self.sr)
                save_audio(path, self.c.channel.apply(samples, self.sr), self.sr)
            # Krisp's published outputs are for the wideband files, so drop the match here.
            meta = {
                k: v for k, v in utt.meta.items() if k != "krisp_match" and not k.startswith("ref:")
            }
            meta["name"] = utt.audio_path.name
            out.append(dataclasses.replace(utt, audio_path=path, meta=meta))
        return out

    def _rank(
        self, res: _PassResult, request: PickRequest
    ) -> tuple[list[ConfigSummary], Ranking, bool]:
        files = [u.key for u in res.utterances]
        restrict = common_files(res.rows) if self.cfg.partial_policy == "common" else None
        summaries = summarize(
            res.rows,
            list(self.c.options),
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

    def _sweeps(self, res: _PassResult) -> dict[str, VadSweep]:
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

    def _diffs(self, res: _PassResult, ranking: Ranking) -> dict[str, list[DiffView]]:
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
        notify = progress or (lambda _f, _m: None)
        utterances = list(dataset.items())
        telephony_on = request.telephony_check and self.c.channel is not None
        main_span = (0.0, 0.6 if telephony_on else 0.95)
        main = self._pass(utterances, notify, main_span, probe=True, stage="main")
        summaries, ranking, _pseudo = self._rank(main, request)
        telephony: TelephonyCheck | None = None
        tel_rows: list[FileMeasurement] = []
        if telephony_on:
            tel_utts = self._telephony_utterances(main.utterances)
            tel = self._pass(tel_utts, notify, (0.6, 0.95), probe=False, stage="8 kHz")
            tel_rows = tel.rows
            _, tel_ranking, tel_pseudo = self._rank(tel, request)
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
        warn_codes = {a.code for a in advice if a.level == ADVICE_WARN}
        choice = ranking.best
        vad_stream = (
            choice.summary.option
            if choice and choice.summary.placement in ("isolate_then_vad", "split")
            else "raw"
        )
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
            options=list(self.c.options),
            measurements=main.rows,
            ranking=ranking,
            recommendation=recommendation,
            audio=main.audio,
            sample_rate=self.sr,
            telephony=telephony,
            telephony_measurements=tel_rows,
            sweeps=sweeps,
            costs=estimate_costs(
                request.monthly_hours, list(self.c.options), summaries, self.cfg.cost
            ),
            plan=plan,
            diffs=self._diffs(main, ranking),
        )


def telephony_verdict(ranking: Ranking, pseudo: bool, margin_wer: float) -> TelephonyCheck:
    """Bypass when raw ranks first on the 8 kHz channel, or beats every isolated option's WER
    by more than ``margin_wer`` points."""
    raw = next((r for r in ranking.ranked if r.summary.option == "raw"), None)
    isolated = [r for r in ranking.eligible if r.summary.option != "raw"]
    with_wer = [r for r in isolated if math.isfinite(r.summary.wer_pct)]
    best_iso = min(with_wer, key=lambda r: r.summary.wer_pct) if with_wer else None
    if best_iso is None and isolated:
        best_iso = isolated[0]
    bypass = False
    if raw is not None and raw.excluded_reason is None:
        if (ranking.best is not None and ranking.best.summary.option == "raw") or best_iso is None:
            bypass = True
        elif math.isfinite(raw.summary.wer_pct) and math.isfinite(best_iso.summary.wer_pct):
            bypass = best_iso.summary.wer_pct - raw.summary.wer_pct > margin_wer
    return TelephonyCheck(ranking, raw, best_iso, bypass, pseudo)


def run_dir(cfg: PickerConfig, run_id: str) -> Path:
    return cfg.output_dir / run_id
