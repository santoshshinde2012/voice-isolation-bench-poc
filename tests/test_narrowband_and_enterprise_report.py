"""8 kHz narrowband check, enterprise report sections and the code-free app views."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from picker_v2_fakes import SEGMENTS, EnergyTranscriber, EnergyVAD, Halver, conversation
from vibench.app import views as ui
from vibench.audio import AudioClip, Segment, save_audio
from vibench.config import BargeInConfig, BenchConfig, VADConfig
from vibench.datasets.base import Utterance
from vibench.enhancers.base import EnhancerUnavailableError
from vibench.enhancers.cache import EnhancedAudioCache
from vibench.enhancers.raw import RawEnhancer
from vibench.enhancers.replay import CacheOnlyEnhancer
from vibench.metrics.text import TextNormalizer
from vibench.narrowband import (
    CODEC,
    CODEC_THEN_ISOLATE,
    ISOLATE_THEN_CODEC,
    WIDEBAND,
    NarrowbandCheck,
    NarrowbandDeps,
    modes_for,
)
from vibench.picker import enterprise as ent
from vibench.picker import enterprise_report as er
from vibench.picker.service import SavedRun
from vibench.picker.telephony import G711Telephony
from vibench.picker_config import EnterpriseConfig
from vibench.report import enterprise_sections as es
from vibench.report import sections as s
from vibench.stream_scorer import StreamScorer

SR = 16000


def _utt(tmp: Path, key: str = "work/1") -> Utterance:
    path = tmp / f"{key.replace('/', '__')}.wav"
    save_audio(path, conversation(0), SR)
    segs = tuple(Segment(x["start"], x["end"], x["label"]) for x in SEGMENTS)
    return Utterance(key, "krisp", "work", path, "hello hello hello", segs)


def _scorer() -> StreamScorer:
    norm: TextNormalizer = str.lower  # type: ignore[assignment]
    return StreamScorer(EnergyTranscriber(), EnergyVAD(), VADConfig(), BargeInConfig(), norm)


def test_cache_only_enhancer_never_computes(tmp_path: Path) -> None:
    enh = CacheOnlyEnhancer("krisp_api", tmp_path)
    clip = AudioClip("work/1", np.ones(1600, dtype=np.float32) * 0.1, SR)
    with pytest.raises(EnhancerUnavailableError):
        enh.enhance(clip)
    save_audio(enh.path("work/1"), np.ones(1000, dtype=np.float32) * 0.2, SR)
    out = enh.enhance(clip)
    assert len(out.samples) == 1600 and enh.has("work/1") and not enh.general


def test_modes_per_enhancer_kind() -> None:
    assert modes_for(RawEnhancer(), False) == [WIDEBAND, CODEC]
    assert modes_for(Halver(), False) == [WIDEBAND, CODEC_THEN_ISOLATE, ISOLATE_THEN_CODEC]
    assert modes_for(Halver(), True) == [WIDEBAND, ISOLATE_THEN_CODEC]


def test_narrowband_check_scores_every_arm_without_calling_remote(tmp_path: Path) -> None:
    utt = _utt(tmp_path)
    wide = EnhancedAudioCache(tmp_path / "enhanced", SR)
    remote = CacheOnlyEnhancer("krisp_api", tmp_path / "enhanced")
    save_audio(remote.path(utt.key), conversation(0) * 0.5, SR)
    deps = NarrowbandDeps(
        _scorer(), G711Telephony(), wide, EnhancedAudioCache(tmp_path / "narrow", SR), SR
    )
    missing = CacheOnlyEnhancer("other_api", tmp_path / "enhanced")
    check = NarrowbandCheck(
        deps, [RawEnhancer(), Halver(), remote, missing], remote_names=["krisp_api", "other_api"]
    )
    out = check.run([utt], tmp_path / "nb.csv")
    df = pd.read_csv(out)
    arms = set(zip(df["enhancer"], df["mode"], strict=True))
    assert ("raw", CODEC) in arms and ("half", CODEC_THEN_ISOLATE) in arms
    assert ("krisp_api", ISOLATE_THEN_CODEC) in arms
    assert ("krisp_api", CODEC_THEN_ISOLATE) not in arms
    assert not (df["enhancer"] == "other_api").any()
    assert {"wer", "false_barge_ins", "bystander_words"} <= set(df.columns)
    assert len(check.run([utt], tmp_path / "nb.csv").read_text().splitlines()) == len(df) + 1


def _ctx(tmp: Path) -> s.ReportContext:
    res, charts_dir, summary = tmp / "results", tmp / "charts", tmp / "summary"
    for d in (res, charts_dir, summary):
        d.mkdir(parents=True)
    rows = []
    for enh, wer, fb, rtf in [
        ("raw", 0.25, 4, 0.0),
        ("deepfilternet", 0.22, 3, 0.06),
        ("rnnoise", 0.25, 3, 0.07),
        ("krisp_api", 0.12, 1, 1.0),
    ]:
        for k in range(3):
            rows.append(
                {
                    "dataset": "krisp",
                    "key": f"work/{k}",
                    "enhancer": enh,
                    "condition": "work",
                    "rtf": rtf,
                    "ref_words": 100.0,
                    "substitutions": wer * 100,
                    "deletions": 0.0,
                    "insertions": 0.0,
                    "bystander_words": 2,
                    "bystander_seconds": 30.0,
                    "vad_false_triggers": fb,
                    "vad_false_barge_ins": fb,
                    "vad_non_target_s": 60.0,
                    "vad_target_s": 60.0,
                    "vad_missed_target_s": 1.0,
                    "vad_turn_start_delay_s": 0.1,
                }
            )
    main = pd.DataFrame(rows)
    return s.ReportContext(BenchConfig(), res, charts_dir, summary, main, main.iloc[0:0], main)


def test_enterprise_section_writes_charts_tables_and_no_code(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    (ctx.res / "network_rtt.json").write_text(
        json.dumps({"host": "h", "samples": 3, "p50_ms": 250.0, "p95_ms": 290.0})
    )
    lines = es.section_enterprise(ctx)
    text = "\n".join(lines)
    assert "## Enterprise readiness" in text and "```" not in text
    for name in ("latency_budget", "capacity_cost", "compliance"):
        assert (ctx.chart_dir / f"enterprise_{name}.png").exists()
    lat = pd.read_csv(ctx.summary_dir / "enterprise_latency.csv")
    assert lat["label"].str.contains("measured from this machine").any()
    assert lat["label"].str.contains("us region", case=False).any()
    assert "Air-gapped / zero audio egress" in text


def test_narrowband_and_resilience_sections(tmp_path: Path) -> None:
    ctx = _ctx(tmp_path)
    base = {
        "ref_words": 100.0,
        "substitutions": 10.0,
        "deletions": 0.0,
        "insertions": 0.0,
        "false_triggers": 1,
        "false_barge_ins": 1,
        "non_target_s": 60.0,
        "target_s": 60.0,
        "missed_target_s": 1.0,
        "turn_start_delay_s": 0.1,
        "bystander_words": 1,
    }
    nb = [
        {"key": "work/1", "enhancer": e, "mode": m, **base}
        for e, m in [
            ("raw", "wideband"),
            ("raw", "codec"),
            ("rnnoise", "codec_then_isolate"),
            ("krisp_api", "isolate_then_codec"),
        ]
    ]
    pd.DataFrame(nb).to_csv(ctx.res / "narrowband.csv", index=False)
    text = "\n".join(es.section_narrowband(ctx))
    assert "8 kHz narrowband" in text and (ctx.chart_dir / "narrowband_check.png").exists()
    assert "Still needs live enterprise testing" in text
    rs = [
        {"key": "work/1", "arm": a, "scenario": "work", "duration_s": 10.0, **base}
        for a in ("raw", "primary_only", "failover")
    ]
    rs[2] |= {
        "frames_in": 50,
        "frames_out": 50,
        "dropped_frames": 0,
        "calls": 50,
        "fallbacks": 12,
        "timeouts": 1,
        "circuit_opens": 2,
        "short_circuits": 8,
        "p95_ms": 3.2,
    }
    pd.DataFrame(rs).to_csv(ctx.res / "resilience.csv", index=False)
    tl = [
        {"key": "work/1", "frame": i, "t_s": i * 0.2, "tier": t, "tier_role": r, "circuit": c}
        for i, (t, r, c) in enumerate(
            [("krisp_api", "primary", "closed")] * 10 + [("rnnoise", "fallback", "open")] * 10
        )
    ]
    pd.DataFrame(tl).to_csv(ctx.res / "resilience_timeline.csv", index=False)
    text = "\n".join(es.section_resilience(ctx))
    assert "dropped 0" in text and (ctx.chart_dir / "resilience_failover.png").exists()


def test_app_views_show_architecture_and_enterprise_without_code(tmp_path: Path) -> None:
    rtf = {"deepfilternet": ent.RtfStats.of([0.06])}
    quality = {"raw": ent.Quality(25, 3, 50), "deepfilternet": ent.Quality(22, 2, 30)}
    d = er.to_dict(ent.assess(EnterpriseConfig(), rtf, quality, requirements=("hipaa",)))
    plan = {
        "isolation": {
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "split",
            "placement_meaning": "split path",
            "comfort_noise_dbfs": None,
            "bypass_on_8khz_telephony": False,
        },
        "vad": {
            "input": "isolated",
            "threshold": 0.35,
            "min_silence_ms": 200,
            "min_speech_ms": 100,
            "speech_pad_ms": 100,
        },
        "stt": {"input": "raw", "vad_filter": True},
        "notes": [],
    }
    (tmp_path / "pipecat_pipeline.py").write_text("x = 1\n")
    run = SavedRun(tmp_path, {"plan": plan, "enterprise": d}, [])
    html = ui.architecture_html(run) + ui.enterprise_card_html(run)
    html += ui.enterprise_detail_html(run)
    assert "<code" not in html and "<pre" not in html and "x = 1" not in html
    assert "vip-flow" in html and "Speech-to-text" in html and "pipecat_pipeline.py" in html
    assert "Enterprise readiness" in html and "HIPAA" in html and "vip-badge" in html
    empty = SavedRun(tmp_path, {}, [])
    assert "No pipeline plan" in ui.architecture_html(empty)
    assert ui.enterprise_card_html(empty) == "" and ui.enterprise_chart_path(empty) is None
