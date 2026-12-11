"""Benchmark orchestration. Components are injected; this module knows only interfaces."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from vibench.agent.simulator import simulate
from vibench.agent.vad import FrameVAD, SpeechRegion, gate_audio, probs_to_regions
from vibench.audio import AudioClip, FloatArray, Segment, load_audio, save_audio
from vibench.config import BenchConfig
from vibench.datasets.base import Dataset, Utterance
from vibench.enhancers.base import Enhancer, EnhancerUnavailableError
from vibench.metrics.base import Metric, MetricInput
from vibench.metrics.bystander import count_words_in_spans, non_target_spans
from vibench.metrics.text import TextNormalizer
from vibench.metrics.wer import word_error_counts
from vibench.mixing import noise_at_dbfs, peak_normalize
from vibench.results import CsvSink
from vibench.transcribe.base import Transcriber

log = logging.getLogger(__name__)


@dataclass
class Components:
    datasets: Sequence[Dataset]
    enhancers: Sequence[Enhancer]
    transcriber: Transcriber
    metrics: Sequence[Metric]
    vad: FrameVAD
    normalizer: TextNormalizer


def _target_audio(samples: FloatArray, sr: int, segments: Sequence[Segment]) -> FloatArray:
    """Concatenate target-speaker spans (used for DNSMOS on the real recordings)."""
    spans = [samples[int(s.start * sr) : int(s.end * sr)] for s in segments if s.has_target]
    spans = [s for s in spans if len(s)]
    return np.concatenate(spans).astype(np.float32) if spans else samples


class BenchmarkRunner:
    def __init__(self, cfg: BenchConfig, components: Components) -> None:
        self.cfg = cfg
        self.c = components
        self.sr = cfg.sample_rate
        self.out = cfg.paths.output_dir
        self.cache = cfg.paths.data_dir / "cache" / "enhanced"
        self._warmed: set[str] = set()

    # ---------------------------------------------------------------- shared helpers --
    def _clip(self, utt: Utterance) -> AudioClip:
        return AudioClip(utt.key, load_audio(utt.audio_path, self.sr), self.sr, dict(utt.meta))

    def _enhanced(self, enhancer: Enhancer, clip: AudioClip) -> tuple[FloatArray, float]:
        """Return enhanced audio and the real-time factor (NaN when loaded from cache)."""
        path = self._cache_path(enhancer, clip.key)
        timing = path.with_suffix(".rtf")
        if enhancer.name == "raw":
            return clip.samples, 0.0
        if path.exists():
            rtf_cached = float(timing.read_text()) if timing.exists() else math.nan
            return load_audio(path, self.sr), rtf_cached
        self._warm_up(enhancer)
        t0 = time.perf_counter()
        out = enhancer.enhance(clip).samples
        elapsed = time.perf_counter() - t0
        partial = path.with_name(path.stem + ".partial.wav")
        save_audio(partial, out, self.sr)
        partial.replace(path)  # atomic: an interrupted write never looks like a finished file
        rtf = math.nan if not enhancer.general else elapsed / clip.duration
        timing.write_text(repr(rtf))
        return out, rtf

    def _warm_up(self, enhancer: Enhancer) -> None:
        """Run once on a short silent clip so model loading is not counted in timing."""
        if enhancer.general and enhancer.name not in self._warmed:
            enhancer.enhance(AudioClip("warmup", np.zeros(self.sr, dtype=np.float32), self.sr))
            self._warmed.add(enhancer.name)

    def _regions(self, samples: FloatArray) -> list[SpeechRegion]:
        probs = self.c.vad.probabilities(samples, self.sr)
        return probs_to_regions(probs, self.c.vad.frame_s, self.cfg.vad)

    # ---------------------------------------------------------------- remote prefill --
    def prefill(self) -> None:
        """Fill the enhanced-audio cache in parallel for enhancers that allow it (remote APIs
        such as ``krisp_api``, which spend most of their time waiting on the network).
        Failures are logged and left for the sequential pass to retry."""
        for enh in self.c.enhancers:
            workers = int(getattr(enh, "concurrency", 1))
            if workers <= 1 or not enh.general:
                continue
            utts = [u for ds in self.c.datasets for u in ds.items()]
            todo = [u for u in utts if not self._cache_path(enh, u.key).exists()]
            if not todo:
                continue
            self._warm_up(enh)
            log.info(
                "prefill", extra={"enhancer": enh.name, "files": len(todo), "workers": workers}
            )

            def one(utt: Utterance, enh: Enhancer = enh) -> None:
                try:
                    self._enhanced(enh, self._clip(utt))
                except Exception:
                    log.exception("prefill failed", extra={"enhancer": enh.name, "key": utt.key})

            with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="prefill") as pool:
                list(pool.map(one, todo))

    def _cache_path(self, enhancer: Enhancer, key: str) -> Path:
        return self.cache / enhancer.name / f"{key.replace('/', '__')}.wav"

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
                        enhanced, rtf = self._enhanced(enh, clip)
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
                        row.update(
                            {
                                "vad_false_triggers": tm.false_triggers,
                                "vad_false_barge_ins": tm.false_barge_ins,
                                "vad_non_target_s": round(tm.non_target_seconds, 3),
                                "vad_target_s": round(tm.target_seconds, 3),
                                "vad_missed_target_s": round(tm.missed_target_seconds, 3),
                                "vad_turn_start_delay_s": float(np.mean(tm.turn_start_delays))
                                if tm.turn_start_delays
                                else math.nan,
                            }
                        )
                    sink.write(row)
                    log.info("scored", extra={**row_key, "wer": row.get("wer")})
        return sink.path

    # ------------------------------------------------------------------- order test --
    def run_order_test(self) -> Path:
        sink = CsvSink(self.out / "results" / "order_test.csv", ("key", "enhancer", "order"))
        wanted = set(self.cfg.order_test.enhancers)
        enhancers = [e for e in self.c.enhancers if e.name in wanted and e.general]
        per = self.cfg.order_test.files_per_scenario
        for ds in self.c.datasets:
            if ds.name != "krisp":
                continue
            counts: dict[str, int] = {}
            for utt in ds.items():
                if counts.get(utt.condition, 0) >= per:
                    continue
                counts[utt.condition] = counts.get(utt.condition, 0) + 1
                clip = self._clip(utt)
                raw_regions = self._regions(clip.samples)
                for enh in enhancers:
                    enhanced, _ = self._enhanced(enh, clip)
                    enh_regions = self._regions(enhanced)
                    for order, regions in (
                        ("isolate_then_vad", enh_regions),
                        ("vad_then_isolate", raw_regions),
                    ):
                        key = {"key": utt.key, "enhancer": enh.name, "order": order}
                        if sink.done(key):
                            continue
                        gated = gate_audio(enhanced, self.sr, regions)
                        tr = self.c.transcriber.transcribe(gated, self.sr)
                        tm = simulate(regions, utt.segments, self.cfg.barge_in)
                        counts_w = word_error_counts(utt.reference_text, tr.text, self.c.normalizer)
                        spans = non_target_spans(
                            utt.segments, self.cfg.barge_in.boundary_tolerance_s
                        )
                        sink.write(
                            {
                                **key,
                                "scenario": utt.condition,
                                "false_triggers": tm.false_triggers,
                                "false_barge_ins": tm.false_barge_ins,
                                "non_target_s": round(tm.non_target_seconds, 3),
                                "target_s": round(tm.target_seconds, 3),
                                "missed_target_s": round(tm.missed_target_seconds, 3),
                                "turn_start_delay_s": float(np.mean(tm.turn_start_delays))
                                if tm.turn_start_delays
                                else math.nan,
                                "bystander_words": count_words_in_spans(tr.words, spans),
                                **counts_w,
                            }
                        )
                log.info("order test", extra={"key": utt.key})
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
        for clip in self.near_silence_inputs():
            for enh in self.c.enhancers:
                if not enh.general:
                    continue
                out = enh.enhance(clip).samples if enh.name != "raw" else clip.samples
                for vad_filter in (False, True):
                    key = {"input": clip.key, "enhancer": enh.name, "vad_filter": vad_filter}
                    if sink.done(key):
                        continue
                    tr = self.c.transcriber.transcribe(out, self.sr, vad_filter=vad_filter)
                    sink.write({**key, "words": len(tr.words), "text": tr.text})
        return sink.path
