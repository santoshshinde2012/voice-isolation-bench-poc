"""``vibench enterprise``: the enterprise checks that need no paid API time.

1. Network probe to the cloud isolation endpoint (TCP connect only, no audio).
2. 8 kHz narrowband telephony check on real recordings (``vibench.narrowband``).
3. Failover drill through the circuit breaker (``vibench.resilience_drill``).

Saved live Krisp API outputs are read through ``CacheOnlyEnhancer``, which cannot call the API.
Results go to ``outputs/results`` and feed the enterprise sections of ``outputs/report.md``.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Iterator
from pathlib import Path

from vibench import netprobe
from vibench.audio import load_audio
from vibench.config import BenchConfig
from vibench.datasets.base import Utterance
from vibench.enhancers.base import ENHANCERS, Enhancer
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.replay import CacheOnlyEnhancer
from vibench.enhancers.resilient import ResilienceSettings
from vibench.narrowband import NarrowbandCheck, NarrowbandDeps
from vibench.picker.telephony import G711Telephony
from vibench.resilience_drill import FaultPlan, FaultyReplay, MediaClock, WarmContext, run_drill
from vibench.results import CsvSink
from vibench.stream_scorer import StreamScorer

log = logging.getLogger(__name__)

NETWORK_FILE = "network_rtt.json"


def _scorer(cfg: BenchConfig) -> StreamScorer:
    from vibench.agent.vad import VADS
    from vibench.metrics.text import WhisperEnglishNormalizer
    from vibench.transcribe.base import TRANSCRIBERS

    os.environ.setdefault("HF_HOME", str(cfg.paths.model_cache_dir.resolve() / "hf"))
    transcriber = TRANSCRIBERS.create(
        cfg.transcriber.name, cfg=cfg.transcriber, cache_dir=cfg.paths.model_cache_dir / "whisper"
    )
    return StreamScorer(
        transcriber,
        VADS.create(cfg.vad.name),
        cfg.vad,
        cfg.barge_in,
        WhisperEnglishNormalizer(),
        cfg.sample_rate,
    )


def _real(cfg: BenchConfig, scenarios: list[str] | None, per_scenario: int) -> Iterator[Utterance]:
    from vibench.factory import build_datasets

    for ds in build_datasets(cfg):
        if ds.name != "krisp":
            continue
        counts: dict[str, int] = {}
        for utt in ds.items():
            if scenarios is not None and utt.condition not in scenarios:
                continue
            if not utt.segments or counts.get(utt.condition, 0) >= per_scenario:
                continue
            counts[utt.condition] = counts.get(utt.condition, 0) + 1
            yield utt


def _enhancer(name: str, cache_only: set[str], cache_root: Path) -> Enhancer:
    if name in cache_only:
        return CacheOnlyEnhancer(name, cache_root)
    return ENHANCERS.create(name)


def probe_network(cfg: BenchConfig) -> Path | None:
    ent = cfg.picker.enterprise
    values = netprobe.probe_rtt(ent.rtt_probe_host, samples=ent.rtt_probe_samples)
    if not values:
        log.warning("network probe failed", extra={"host": ent.rtt_probe_host})
        return None
    out = cfg.paths.output_dir / "results" / NETWORK_FILE
    return netprobe.save(out, netprobe.summarize(ent.rtt_probe_host, values))


def run_narrowband(cfg: BenchConfig, scorer: StreamScorer) -> Path:
    nb = cfg.enterprise_checks.narrowband
    tel = cfg.picker.telephony
    root = cfg.paths.data_dir / "cache"
    cache_only = set(nb.cache_only)
    enhancers = [_enhancer(n, cache_only, root / "enhanced") for n in nb.enhancers]
    deps = NarrowbandDeps(
        scorer=scorer,
        channel=G711Telephony(tel.sample_rate, tel.low_hz, tel.high_hz),
        wide_cache=EnhancedAudioCache(root / "enhanced", cfg.sample_rate),
        narrow_cache=EnhancedAudioCache(root / "narrowband", cfg.sample_rate),
        sample_rate=cfg.sample_rate,
    )
    check = NarrowbandCheck(deps, enhancers, remote_names=cache_only)
    utts = _real(cfg, nb.scenarios, nb.files_per_scenario)
    return check.run(utts, cfg.paths.output_dir / "results" / "narrowband.csv")


def run_resilience(cfg: BenchConfig, scorer: StreamScorer) -> Path:
    rc = cfg.enterprise_checks.resilience
    sr = cfg.sample_rate
    saved_dir = CacheOnlyEnhancer(rc.primary, cfg.paths.data_dir / "cache" / "enhanced")
    res = cfg.paths.output_dir / "results"
    sink = CsvSink(res / "resilience.csv", ("key", "arm"))
    timeline = CsvSink(res / "resilience_timeline.csv", ("key", "frame"))
    plan = FaultPlan(tuple(rc.outages), rc.slow_every, rc.slow_ms)
    settings = ResilienceSettings(rc.timeout_ms, rc.failure_threshold, rc.reset_after_s)
    fallback_model = ENHANCERS.create(rc.fallback)
    for utt in _real(cfg, None, rc.files_per_scenario):
        if not saved_dir.has(utt.key):
            log.info("resilience drill: primary output not saved, skipped", extra={"key": utt.key})
            continue
        if sink.done({"key": utt.key, "arm": "failover"}):
            continue
        raw = load_audio(utt.audio_path, sr)
        saved = load_audio(saved_dir.path(utt.key), sr)
        primary = FaultyReplay(rc.primary, saved, sr, plan)
        fallback = WarmContext(fallback_model, raw, round(rc.context_ms * sr / 1000))
        result = run_drill(
            utt.key, raw, primary, [fallback], sr, settings, rc.frame_ms, MediaClock()
        )
        base = {"scenario": utt.condition, "duration_s": round(len(raw) / sr, 3)}
        arms = {"raw": raw, "primary_only": saved[: len(raw)], "failover": result.output}
        for arm, samples in arms.items():
            row: dict[str, object] = {"key": utt.key, "arm": arm, **base}
            if arm == "failover":
                windows = plan.windows_s(len(raw) / sr)
                row |= {
                    "frames_in": result.frames_in,
                    "frames_out": result.frames_out,
                    "dropped_frames": result.frames_in - result.frames_out,
                    "samples_match": int(len(result.output) == len(raw)),
                    "outage_s": round(sum(b - a for a, b in windows), 3),
                    **result.telemetry,
                }
            sink.write(row | scorer.score(utt, samples))
        for i, (t, tier, role, state) in enumerate(result.timeline):
            timeline.write(
                {
                    "key": utt.key,
                    "frame": i,
                    "t_s": round(t, 3),
                    "tier": tier,
                    "tier_role": role,
                    "circuit": state,
                }
            )
        log.info("resilience drill", extra={"key": utt.key, **result.telemetry})
    return sink.path


def run_enterprise_checks(cfg: BenchConfig) -> list[Path]:
    from vibench.factory import load_plugins

    load_plugins()
    ec = cfg.enterprise_checks
    out: list[Path] = []
    if ec.probe_network:
        probed = probe_network(cfg)
        if probed:
            out.append(probed)
    scorer = _scorer(cfg)
    if ec.narrowband.enabled:
        out.append(run_narrowband(cfg, scorer))
    if ec.resilience.enabled:
        out.append(run_resilience(cfg, scorer))
    return out
