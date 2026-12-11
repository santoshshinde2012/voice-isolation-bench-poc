"""Benchmark wiring for the live Krisp API: optional by key, parallel cache prefill."""

from __future__ import annotations

import threading
from pathlib import Path

import numpy as np

from picker_fakes import EnergyTranscriber, EnergyVAD
from vibench.audio import AudioClip, save_audio
from vibench.config import BenchConfig
from vibench.datasets.base import Utterance
from vibench.enhancers.krisp_api import KrispApiEnhancer
from vibench.factory import build_enhancers, load_plugins
from vibench.pipeline import BenchmarkRunner, Components

SR = 16000


def _cfg(tmp: Path) -> BenchConfig:
    cfg = BenchConfig()
    cfg.paths.data_dir = tmp / "data"
    cfg.paths.output_dir = tmp / "out"
    cfg.enhancers = ["raw", "krisp_api"]
    return cfg


def test_krisp_api_is_skipped_without_a_key(tmp_path: Path) -> None:
    load_plugins()
    names = [e.name for e in build_enhancers(_cfg(tmp_path), env={})]
    assert names == ["raw"]


def test_krisp_api_is_built_with_a_key(tmp_path: Path) -> None:
    load_plugins()
    cfg = _cfg(tmp_path)
    cfg.picker.krisp_api.concurrency = 2
    enhancers = build_enhancers(cfg, env={"KRISP_API_KEY": "test-key-not-real"})
    api = enhancers[1]
    assert isinstance(api, KrispApiEnhancer) and api.concurrency == 2
    assert "test-key-not-real" not in repr(api)


class _Dataset:
    name = "fake"

    def __init__(self, utts: list[Utterance]) -> None:
        self._utts = utts

    def prepare(self) -> None:
        pass

    def items(self) -> list[Utterance]:
        return self._utts


class _Remote:
    """Stands in for a network enhancer: records peak parallelism, fails one key."""

    name = "remote"
    general = True
    concurrency = 3

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.active = 0
        self.peak = 0
        self.calls: list[str] = []

    def enhance(self, clip: AudioClip) -> AudioClip:
        with self.lock:
            self.active += 1
            self.peak = max(self.peak, self.active)
            self.calls.append(clip.key)
        try:
            threading.Event().wait(0.05)
            if clip.key == "bad":
                raise RuntimeError("simulated API failure")
            return clip.with_samples(clip.samples * 0.5)
        finally:
            with self.lock:
                self.active -= 1


def test_prefill_runs_in_parallel_and_leaves_failures_for_later(tmp_path: Path) -> None:
    cfg = _cfg(tmp_path)
    utts = []
    for key in ("a", "b", "c", "d", "bad"):
        path = tmp_path / f"{key}.wav"
        save_audio(path, np.full(SR // 2, 0.1, dtype=np.float32), SR)
        utts.append(Utterance(key, "fake", "x", path, "hello"))
    remote = _Remote()
    runner = BenchmarkRunner(
        cfg,
        Components(
            datasets=[_Dataset(utts)],
            enhancers=[remote],
            transcriber=EnergyTranscriber(),
            metrics=[],
            vad=EnergyVAD(),
            normalizer=str.lower,
        ),
    )
    runner.prefill()
    cache = cfg.paths.data_dir / "cache" / "enhanced" / "remote"
    assert sorted(p.stem for p in cache.glob("*.wav")) == ["a", "b", "c", "d"]
    assert not list(cache.glob("*.partial.wav"))
    assert remote.peak >= 2  # ran in parallel
    calls = len(remote.calls)
    runner.prefill()  # cached files are not sent again; only the failed one is retried
    assert remote.calls[calls:] == ["bad"]


def test_prefill_skips_sequential_enhancers(tmp_path: Path) -> None:
    remote = _Remote()
    remote.concurrency = 1
    runner = BenchmarkRunner(
        _cfg(tmp_path),
        Components([_Dataset([])], [remote], EnergyTranscriber(), [], EnergyVAD(), str.lower),
    )
    runner.prefill()
    assert remote.calls == []
