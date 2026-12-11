"""Benchmark stages built on the cache: placement order test, streaming check, near silence.

None of them may call a remote (paid) enhancer when its output is already cached."""

from __future__ import annotations

import csv
from pathlib import Path

import numpy as np
import pytest

from picker_fakes import EnergyVAD, speech_like
from vibench.audio import AudioClip, FloatArray, Segment, save_audio
from vibench.config import BenchConfig
from vibench.datasets.base import Utterance
from vibench.enhancers.raw import RawEnhancer
from vibench.pipeline import BenchmarkRunner, Components
from vibench.transcribe.base import Transcript, Word

SR = 16000


class RecordingTranscriber:
    """Remembers the loudness of every input, so tests can tell raw from isolated audio."""

    name = "rec"

    def __init__(self) -> None:
        self.peaks: list[float] = []

    def transcribe(
        self, samples: FloatArray, sample_rate: int, *, vad_filter: bool = False
    ) -> Transcript:
        self.peaks.append(round(float(np.max(np.abs(samples))) if len(samples) else 0.0, 3))
        return Transcript("hello world", (Word("hello", 0.1, 0.4), Word("world", 0.5, 0.9)))


class Quarter:
    name = "quarter"
    general = True

    def __init__(self) -> None:
        self.calls = 0

    def enhance(self, clip: AudioClip) -> AudioClip:
        self.calls += 1
        return clip.with_samples((clip.samples * 0.25).astype(np.float32))


class PaidRemote(Quarter):
    name = "paid"
    concurrency = 1


class _Krisp:
    name = "krisp"

    def __init__(self, utts: list[Utterance]) -> None:
        self._utts = utts

    def prepare(self) -> None:
        pass

    def items(self) -> list[Utterance]:
        return self._utts


def _setup(tmp: Path, n: int = 2) -> tuple[BenchConfig, list[Utterance]]:
    cfg = BenchConfig()
    cfg.paths.data_dir = tmp / "data"
    cfg.paths.output_dir = tmp / "out"
    cfg.order_test.files_per_scenario = n
    cfg.order_test.enhancers = ["quarter", "paid"]
    cfg.streaming_check.files_per_scenario = n
    cfg.streaming_check.enhancers = ["quarter", "paid"]
    cfg.streaming_check.context_ms = 200
    utts = []
    for i in range(n + 1):  # one more than the subset size
        path = tmp / f"u{i}.wav"
        save_audio(path, speech_like(3.0, seed=i), SR)
        segs = (Segment(0.0, 1.5, "primary"), Segment(1.5, 3.0, "secondary"))
        utts.append(Utterance(f"work/{i}", "krisp", "work", path, "hello world", segs))
    return cfg, utts


def _runner(
    cfg: BenchConfig, utts: list[Utterance], enhancers: list[object]
) -> tuple[BenchmarkRunner, RecordingTranscriber]:
    tr = RecordingTranscriber()
    comps = Components([_Krisp(utts)], enhancers, tr, [], EnergyVAD(), str.lower)  # type: ignore[arg-type]
    return BenchmarkRunner(cfg, comps), tr


def _rows(path: Path) -> list[dict[str, str]]:
    with path.open() as handle:
        return list(csv.DictReader(handle))


def test_order_test_scores_raw_and_every_placement(tmp_path: Path) -> None:
    cfg, utts = _setup(tmp_path)
    quarter = Quarter()
    runner, tr = _runner(cfg, utts, [RawEnhancer(), quarter])
    rows = _rows(runner.run_order_test())
    pairs = sorted({(r["enhancer"], r["order"]) for r in rows})
    assert pairs == [
        ("quarter", "isolate_then_vad"),
        ("quarter", "split"),
        ("quarter", "vad_then_isolate"),
        ("raw", "none"),
    ]
    assert len(rows) == 8  # two files, the subset limit holds
    # split: the STT heard raw audio (full level); the other placements heard isolated audio
    raw_peak = max(tr.peaks)
    order = [(r["enhancer"], r["order"]) for r in rows[:4]]
    peaks = dict(zip(order, tr.peaks[:4], strict=True))
    assert peaks[("quarter", "split")] == pytest.approx(raw_peak, rel=0.05)
    assert peaks[("quarter", "isolate_then_vad")] < 0.5 * raw_peak
    assert {"false_barge_ins", "non_target_s", "wer", "bystander_words"} <= set(rows[0])
    calls = tr.peaks.copy()
    runner.run_order_test()  # resumable: nothing is redone
    assert tr.peaks == calls


def test_order_test_reuses_cached_remote_output(tmp_path: Path) -> None:
    cfg, utts = _setup(tmp_path)
    paid = PaidRemote()
    runner, _ = _runner(cfg, utts, [paid])
    for utt in utts:
        runner.cache.get(paid, AudioClip(utt.key, speech_like(3.0), SR))
    before = paid.calls
    runner.run_order_test()
    assert paid.calls == before


def test_streaming_check_modes_and_no_remote_spend(tmp_path: Path) -> None:
    cfg, utts = _setup(tmp_path)
    quarter, paid = Quarter(), PaidRemote()
    runner, _ = _runner(cfg, utts, [quarter, paid])
    runner.cache.get(paid, AudioClip(utts[0].key, speech_like(3.0, seed=0), SR))
    paid_calls = paid.calls
    rows = _rows(runner.run_streaming_check())
    modes = sorted({(r["enhancer"], r["mode"]) for r in rows})
    assert modes == [
        ("paid", "native_stream"),
        ("quarter", "chunked"),
        ("quarter", "chunked_context"),
        ("quarter", "whole_file"),
    ]
    assert paid.calls == paid_calls  # uncached remote files were skipped, never sent
    assert sum(r["enhancer"] == "paid" for r in rows) == 1
    native = next(r for r in rows if r["mode"] == "native_stream")
    assert float(native["chunk_ms"]) == 30.0
    ctx = next(r for r in rows if r["mode"] == "chunked_context")
    assert float(ctx["context_ms"]) == 200.0 and float(ctx["chunk_ms"]) == 200.0
    assert all(r["boundary_ratio"] for r in rows)


def test_near_silence_does_not_rerun_finished_enhancers(tmp_path: Path) -> None:
    cfg, _ = _setup(tmp_path)
    cfg.controlled.noise_sources = []
    paid = PaidRemote()
    runner, _ = _runner(cfg, [], [paid])
    runner.run_near_silence()
    first = paid.calls
    assert first == len(runner.near_silence_inputs())
    runner.run_near_silence()
    assert paid.calls == first
