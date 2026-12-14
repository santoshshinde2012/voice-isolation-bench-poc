"""Benchmark orchestration. Components are injected; this module knows only interfaces."""

from __future__ import annotations

import logging
import math
from collections.abc import Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vibench.agent.simulator import TurnMetrics, simulate
from vibench.agent.vad import FrameVAD, SpeechRegion, gate_audio, probs_to_regions
from vibench.audio import AudioClip, FloatArray, Segment, load_audio
from vibench.config import BenchConfig
from vibench.datasets.base import Dataset, Utterance
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError, RemoteEnhancer
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.raw import RAW
from vibench.metrics.base import Metric, MetricInput
from vibench.metrics.bystander import count_words_in_spans, non_target_spans
from vibench.metrics.text import TextNormalizer
from vibench.metrics.wer import word_error_counts
from vibench.mixing import noise_at_dbfs, peak_normalize
from vibench.placement import NO_ISOLATION
from vibench.placement import get as get_placement
from vibench.results import CsvSink
from vibench.streaming import ChunkedEnhancer, boundary_jump_ratio
from vibench.transcribe.base import Transcriber

log = logging.getLogger(__name__)

#: Mode names in the streaming check.
WHOLE_FILE = "whole_file"
CHUNKED = "chunked"
CHUNKED_CONTEXT = "chunked_context"
NATIVE_STREAM = "native_stream"


@dataclass
class Components:
    datasets: Sequence[Dataset]
    enhancers: Sequence[Enhancer]
    transcriber: Transcriber
    metrics: Sequence[Metric]
    vad: FrameVAD
    normalizer: TextNormalizer
    cache: EnhancedAudioCache | None = None


def _target_audio(samples: FloatArray, sr: int, segments: Sequence[Segment]) -> FloatArray:
    """Concatenate target-speaker spans (used for DNSMOS on the real recordings)."""
    spans = [samples[int(s.start * sr) : int(s.end * sr)] for s in segments if s.has_target]
    spans = [s for s in spans if len(s)]
    return np.concatenate(spans).astype(np.float32) if spans else samples


def turn_columns(tm: TurnMetrics, prefix: str = "") -> dict[str, object]:
    """Flatten simulator output into CSV columns (summed later by ``turn_summary``)."""
    return {
        f"{prefix}false_triggers": tm.false_triggers,
        f"{prefix}false_barge_ins": tm.false_barge_ins,
        f"{prefix}non_target_s": round(tm.non_target_seconds, 3),
        f"{prefix}target_s": round(tm.target_seconds, 3),
        f"{prefix}missed_target_s": round(tm.missed_target_seconds, 3),
        f"{prefix}turn_start_delay_s": float(np.mean(tm.turn_start_delays))
        if tm.turn_start_delays
        else math.nan,
    }


class BenchmarkRunner:
    def __init__(self, cfg: BenchConfig, components: Components) -> None:
        self.cfg = cfg
        self.c = components
        self.sr = cfg.sample_rate
        self.out = cfg.paths.output_dir
        self.cache = components.cache or EnhancedAudioCache(
            cfg.paths.data_dir / "cache" / "enhanced", self.sr
        )

    # ---------------------------------------------------------------- shared helpers --
    def _clip(self, utt: Utterance) -> AudioClip:
        return AudioClip(utt.key, load_audio(utt.audio_path, self.sr), self.sr, dict(utt.meta))

    def _regions(self, samples: FloatArray) -> list[SpeechRegion]:
        probs = self.c.vad.probabilities(samples, self.sr)
        return probs_to_regions(probs, self.c.vad.frame_s, self.cfg.vad)

    def _trial_enhancers(self, names: Sequence[str] | None = None) -> list[Enhancer]:
        """Process arbitrary inputs or replay remote outputs, excluding published references."""
        return [
            e
            for e in self.c.enhancers
            if (names is None or e.name in names) and (e.general or isinstance(e, RemoteEnhancer))
        ]

    def _real_subset(self, per_scenario: int) -> Iterator[Utterance]:
        """The first ``per_scenario`` labeled real recordings of each scenario."""
        for ds in self.c.datasets:
            if ds.name != "krisp":
                continue
            counts: dict[str, int] = {}
            for utt in ds.items():
                if counts.get(utt.condition, 0) >= per_scenario:
                    continue
                counts[utt.condition] = counts.get(utt.condition, 0) + 1
                yield utt

    # ---------------------------------------------------------------- remote prefill --
    def prefill(self) -> None:
        """Fill the enhanced-audio cache in parallel for remote enhancers (paid APIs such as
        ``krisp_api`` spend most of their time waiting on the network). Failures are logged
        and left for the sequential pass to retry."""
        utts = [u for ds in self.c.datasets for u in ds.items()]
        for enh in self.c.enhancers:
            if not isinstance(enh, RemoteEnhancer) or enh.concurrency <= 1 or not enh.general:
                continue
            todo = [u for u in utts if not self.cache.has(enh, u.key)]
            if not todo:
                continue
            log.info(
                "prefill",
                extra={"enhancer": enh.name, "files": len(todo), "workers": enh.concurrency},
            )

            def one(utt: Utterance, enh: Enhancer = enh) -> None:
                try:
                    self.cache.get(enh, self._clip(utt))
                except Exception:
                    log.exception("prefill failed", extra={"enhancer": enh.name, "key": utt.key})

            with ThreadPoolExecutor(
                max_workers=enh.concurrency, thread_name_prefix="prefill"
            ) as pool:
                list(pool.map(one, todo))

    # ------------------------------------------------------------------- main bench --
    def run_main(self) -> Path:
        self.prefill()
        sink = CsvSink(self.out / "results" / "main.csv", ("dataset", "key", "enhancer"))
        for ds in self.c.datasets:
            for utt in ds.items():
                clip = self._clip(utt)
                clean = load_audio(utt.clean_path, self.sr) if utt.clean_path else None
                for enh in self.c.enhancers:
                    row_key = {"dataset": ds.name, "key": utt.key, "enhancer": enh.name}
                    if sink.done(row_key):
                        continue
                    try:
                        enhanced, rtf = self.cache.get(enh, clip)
                    except EnhancerUnavailableError:
                        continue
                    except Exception:
                        log.exception("enhancer failed", extra=row_key)
                        continue
                    transcript = self.c.transcriber.transcribe(enhanced, self.sr)
                    is_real = any(not s.has_target for s in utt.segments) or ds.name == "krisp"
                    dn_audio = (
                        _target_audio(enhanced, self.sr, utt.segments) if is_real else enhanced
                    )
                    row: dict[str, object] = {
                        **row_key,
                        "condition": utt.condition,
                        "duration_s": round(clip.duration, 3),
                        "rtf": rtf,
                        "hypothesis": transcript.text,
                    }
                    for metric in self.c.metrics:
                        audio = dn_audio if metric.name == "dnsmos" else enhanced
                        row.update(
                            metric.compute(MetricInput(utt, audio, self.sr, clean, transcript))
                        )
                    if any(not s.has_target for s in utt.segments):
                        tm = simulate(self._regions(enhanced), utt.segments, self.cfg.barge_in)
                        row.update(turn_columns(tm, "vad_"))
                    sink.write(row)
                    log.info("scored", extra={**row_key, "wer": row.get("wer")})
        return sink.path

    # ------------------------------------------------------------------- order test --
    def run_order_test(self) -> Path:
        """Score each placement (where the isolator sits) on real recordings. Raw audio is
        the baseline. Every stream comes from the cache, so this spends no API time."""
        sink = CsvSink(self.out / "results" / "order_test.csv", ("key", "enhancer", "order"))
        enhancers = self._trial_enhancers(self.cfg.order_test.enhancers)
        placements = [get_placement(p) for p in self.cfg.order_test.placements]
        spans_tol = self.cfg.barge_in.boundary_tolerance_s
        for utt in self._real_subset(self.cfg.order_test.files_per_scenario):
            clip = self._clip(utt)
            raw_regions = self._regions(clip.samples)
            jobs: list[tuple[str, str, FloatArray, list[SpeechRegion]]] = [
                (RAW, NO_ISOLATION, clip.samples, raw_regions)
            ]
            for enh in enhancers:
                keys = [{"key": utt.key, "enhancer": enh.name, "order": p.name} for p in placements]
                if all(sink.done(k) for k in keys):
                    continue
                try:
                    enhanced, _ = self.cache.get(
                        enh, clip, cache_only=isinstance(enh, RemoteEnhancer)
                    )
                except EnhancerUnavailableError:
                    log.info("order test: not available, skipped", extra=keys[0])
                    continue
                enh_regions = self._regions(enhanced)
                for p in placements:
                    stt_audio = p.stt_source(clip.samples, enhanced)
                    jobs.append(
                        (enh.name, p.name, stt_audio, p.vad_source(raw_regions, enh_regions))
                    )
            for name, order, stt_audio, regions in jobs:
                key = {"key": utt.key, "enhancer": name, "order": order}
                if sink.done(key):
                    continue
                tr = self.c.transcriber.transcribe(gate_audio(stt_audio, self.sr, regions), self.sr)
                tm = simulate(regions, utt.segments, self.cfg.barge_in)
                sink.write(
                    {
                        **key,
                        "scenario": utt.condition,
                        **turn_columns(tm),
                        "bystander_words": count_words_in_spans(
                            tr.words, non_target_spans(utt.segments, spans_tol)
                        ),
                        **word_error_counts(utt.reference_text, tr.text, self.c.normalizer),
                    }
                )
            log.info("order test", extra={"key": utt.key})
        return sink.path

    # -------------------------------------------------------------- streaming check --
    def streaming_variants(self, enh: Enhancer) -> list[tuple[str, Enhancer, float]]:
        """(mode, enhancer, chunk grid in ms) for one enhancer in the streaming check."""
        sc = self.cfg.streaming_check
        if isinstance(enh, RemoteEnhancer):
            # Remote APIs already stream with state in fixed frames; reuse their cached output.
            return [(NATIVE_STREAM, enh, sc.native_frame_ms)]
        ahead = sc.lookahead_ms.get(enh.name, 0.0)
        return [
            (WHOLE_FILE, enh, sc.chunk_ms),
            (CHUNKED, ChunkedEnhancer(enh, sc.chunk_ms, 0.0, ahead), sc.chunk_ms),
            (
                CHUNKED_CONTEXT,
                ChunkedEnhancer(enh, sc.chunk_ms, sc.context_ms, ahead),
                sc.chunk_ms,
            ),
        ]

    def run_streaming_check(self) -> Path:
        """Whole-file versus chunk-by-chunk processing on real recordings. Remote enhancers
        are read from the cache only and skipped when a file is missing, so the check never
        spends API time."""
        sc = self.cfg.streaming_check
        sink = CsvSink(self.out / "results" / "streaming.csv", ("key", "enhancer", "mode"))
        enhancers = self._trial_enhancers(sc.enhancers)
        tol = self.cfg.barge_in.boundary_tolerance_s
        for utt in self._real_subset(sc.files_per_scenario):
            clip = self._clip(utt)
            for enh in enhancers:
                for mode, variant, grid_ms in self.streaming_variants(enh):
                    key = {"key": utt.key, "enhancer": enh.name, "mode": mode}
                    if sink.done(key):
                        continue
                    try:
                        out, rtf = self.cache.get(
                            variant, clip, cache_only=isinstance(variant, RemoteEnhancer)
                        )
                    except EnhancerUnavailableError:
                        log.info("streaming check: not available, skipped", extra=key)
                        continue
                    tr = self.c.transcriber.transcribe(out, self.sr)
                    tm = simulate(self._regions(out), utt.segments, self.cfg.barge_in)
                    sink.write(
                        {
                            **key,
                            "scenario": utt.condition,
                            "chunk_ms": grid_ms,
                            "context_ms": sc.context_ms if mode == CHUNKED_CONTEXT else 0.0,
                            "rtf": rtf,
                            "boundary_ratio": boundary_jump_ratio(out, self.sr, grid_ms),
                            **turn_columns(tm),
                            "bystander_words": count_words_in_spans(
                                tr.words, non_target_spans(utt.segments, tol)
                            ),
                            **word_error_counts(utt.reference_text, tr.text, self.c.normalizer),
                        }
                    )
            log.info("streaming check", extra={"key": utt.key})
        return sink.path

    # ----------------------------------------------------------------- near silence --
    def near_silence_inputs(self) -> list[AudioClip]:
        cfg = self.cfg.near_silence
        n = int(cfg.synthetic_seconds * self.sr)
        rng = np.random.default_rng(self.cfg.seed)
        clips = [AudioClip("digital_silence", np.zeros(n, dtype=np.float32), self.sr)]
        for dbfs in cfg.low_noise_dbfs:
            clips.append(
                AudioClip(f"white_noise_{dbfs:g}dBFS", noise_at_dbfs(n, dbfs, rng), self.sr)
            )
        noise_dir = self.cfg.paths.data_dir / "controlled" / "noise"
        for src in self.cfg.controlled.noise_sources:
            path = noise_dir / f"{src.name}.wav"
            if path.exists():
                audio = load_audio(path, self.sr)
                start = int(rng.integers(0, max(1, len(audio) - n)))
                seg, _ = peak_normalize(audio[start : start + n], 0.3)
                clips.append(AudioClip(f"noise_only_{src.name}", seg, self.sr))
        return clips

    def run_near_silence(self) -> Path:
        sink = CsvSink(
            self.out / "results" / "near_silence.csv", ("input", "enhancer", "vad_filter")
        )
        enhancers = self._trial_enhancers()
        for clip in self.near_silence_inputs():
            for enh in enhancers:
                keys = [
                    {"input": clip.key, "enhancer": enh.name, "vad_filter": vf}
                    for vf in (False, True)
                ]
                if all(sink.done(k) for k in keys):
                    continue  # never re-run (or re-pay for) a finished enhancer
                try:
                    out, _ = self.cache.get(enh, clip, f"near_silence/{clip.key}")
                except EnhancerUnavailableError:
                    log.info("near silence: not available, skipped", extra=keys[0])
                    continue
                for key in keys:
                    if sink.done(key):
                        continue
                    tr = self.c.transcriber.transcribe(
                        out, self.sr, vad_filter=bool(key["vad_filter"])
                    )
                    sink.write({**key, "words": len(tr.words), "text": tr.text})
        return sink.path
