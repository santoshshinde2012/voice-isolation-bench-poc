"""Runs every option and placement on a set of recordings. Components are injected."""

from __future__ import annotations

import dataclasses
import logging
import math
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from vibench.agent.simulator import simulate
from vibench.agent.vad import FrameVAD, SpeechRegion, gate_audio, probs_to_regions
from vibench.audio import AudioClip, FloatArray, load_audio, save_audio
from vibench.config import BargeInConfig, VADConfig
from vibench.datasets.base import Dataset, Utterance
from vibench.datasets.krisp_index import file_sha256
from vibench.enhancers.base import EnhancerUnavailableError
from vibench.metrics.base import Metric, MetricInput
from vibench.picker.explain import explain
from vibench.picker.models import (
    NO_ISOLATION,
    STATUS_FAILED,
    STATUS_OK,
    STATUS_UNAVAILABLE,
    FileMeasurement,
    InputInfo,
    OptionSpec,
    Ranking,
    Recommendation,
)
from vibench.picker.scoring import common_files, rank, summarize
from vibench.picker_config import PickerConfig
from vibench.transcribe.base import Transcriber

log = logging.getLogger(__name__)

Progress = Callable[[float, str], None]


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


@dataclass
class PickRun:
    run_id: str
    created: str
    scenario: str
    budget_ms: float | None
    inputs: list[InputInfo]
    options: list[OptionSpec]
    measurements: list[FileMeasurement]
    ranking: Ranking
    recommendation: Recommendation
    #: file stem -> option name -> enhanced (or raw) audio, for side-by-side playback
    audio: dict[str, dict[str, FloatArray]] = field(default_factory=dict)
    sample_rate: int = 16000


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
    def _regions(self, samples: FloatArray) -> list[SpeechRegion]:
        probs = self.c.vad.probabilities(samples, self.sr)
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

    def _measure(
        self,
        utt: Utterance,
        option: str,
        placement: str,
        stt_audio: FloatArray,
        regions: Sequence[SpeechRegion],
        rtf: float,
    ) -> FileMeasurement:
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
        )
        if not utt.segments:
            return base
        tm = simulate(regions, utt.segments, self.c.barge_in)
        return dataclasses.replace(
            base,
            false_triggers=float(tm.false_triggers),
            false_barge_ins=float(tm.false_barge_ins),
            non_target_s=tm.non_target_seconds,
            target_s=tm.target_seconds,
            missed_target_s=tm.missed_target_seconds,
            turn_start_delays=tm.turn_start_delays,
        )

    def _placements(self, spec: OptionSpec) -> list[str]:
        return [NO_ISOLATION] if spec.name == "raw" else list(self.cfg.placements)

    # -------------------------------------------------------------------- run --
    def run(
        self,
        dataset: Dataset,
        *,
        budget_ms: float | None,
        scenario: str = "any",
        progress: Progress | None = None,
    ) -> PickRun:
        notify = progress or (lambda _f, _m: None)
        utterances = list(dataset.items())
        options = list(self.c.options)
        steps = max(1, len(utterances) * len(options))
        done = 0
        inputs: list[InputInfo] = []
        rows: list[FileMeasurement] = []
        audio: dict[str, dict[str, FloatArray]] = {}
        for utt in utterances:
            clip = AudioClip(utt.key, load_audio(utt.audio_path, self.sr), self.sr, dict(utt.meta))
            digest = file_sha256(utt.audio_path)
            raw_regions = self._regions(clip.samples)
            ref_source = utt.meta.get("reference_source", "none")
            if not utt.reference_text.strip():
                pseudo_text = self.c.transcriber.transcribe(clip.samples, self.sr).text
                utt = dataclasses.replace(utt, reference_text=pseudo_text)
                ref_source = "pseudo_raw_whisper"
            inputs.append(
                InputInfo(
                    file=utt.audio_path.name,
                    duration_s=round(clip.duration, 2),
                    reference_source=ref_source,
                    segments_source=utt.meta.get("segments_source", "none"),
                    krisp_match=utt.meta.get("krisp_match"),
                )
            )
            audio[utt.key] = {}
            for spec in options:
                notify(done / steps, f"{utt.audio_path.name}: {spec.label}")
                done += 1
                placements = self._placements(spec)
                if spec.enhancer is None:
                    reason = spec.unavailable_reason or "not available"
                    rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                try:
                    enhanced, rtf = self._enhance(spec, clip, digest)
                except EnhancerUnavailableError as exc:
                    reason = spec.unavailable_reason or str(exc)
                    rows += [
                        FileMeasurement(utt.key, spec.name, p, STATUS_UNAVAILABLE, reason)
                        for p in placements
                    ]
                    continue
                except Exception as exc:
                    log.exception("option failed", extra={"file": utt.key, "option": spec.name})
                    rows += [
                        FileMeasurement(
                            utt.key, spec.name, p, STATUS_FAILED, f"{type(exc).__name__}: {exc}"
                        )
                        for p in placements
                    ]
                    continue
                audio[utt.key][spec.name] = enhanced
                if spec.name == "raw":
                    rows.append(
                        self._measure(utt, "raw", NO_ISOLATION, clip.samples, raw_regions, rtf)
                    )
                    continue
                enh_regions = self._regions(enhanced)
                plan = {
                    "isolate_then_vad": (enhanced, enh_regions),
                    "vad_then_isolate": (enhanced, raw_regions),
                    "split": (clip.samples, enh_regions),
                }
                for placement in placements:
                    stt_audio, regions = plan[placement]
                    rows.append(self._measure(utt, spec.name, placement, stt_audio, regions, rtf))
            log.info("picker file done", extra={"file": utt.key})
        notify(1.0, "ranking")
        files = [u.key for u in utterances]
        restrict = common_files(rows) if self.cfg.partial_policy == "common" else None
        summaries = summarize(
            rows, options, self.cfg.algorithmic_latency_ms, self.cfg.chunk_ms, files, restrict
        )
        pseudo = any(i.reference_source == "pseudo_raw_whisper" for i in inputs)
        ranking = rank(
            summaries,
            self.cfg.weights_for(scenario),
            budget_ms,
            score_wer=self.cfg.score_pseudo_wer or not pseudo,
        )
        unavailable = {
            s.label: s.unavailable_reason
            for s in summaries
            if s.unavailable_reason and s.files_ok < s.files_total
        }
        recommendation = explain(ranking, inputs, scenario, unavailable=unavailable)
        return PickRun(
            run_id=_new_run_id(),
            created=datetime.now(UTC).isoformat(timespec="seconds"),
            scenario=scenario,
            budget_ms=budget_ms,
            inputs=inputs,
            options=options,
            measurements=rows,
            ranking=ranking,
            recommendation=recommendation,
            audio=audio,
            sample_rate=self.sr,
        )


def run_dir(cfg: PickerConfig, run_id: str) -> Path:
    return cfg.output_dir / run_id
