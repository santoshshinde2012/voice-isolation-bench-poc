"""Enterprise readiness: latency budget, capacity, compliance gate and their rendering."""

from __future__ import annotations

import math
from pathlib import Path

import pytest

from vibench import netprobe
from vibench.datasets.user_folder import InputError
from vibench.picker import architecture as arch
from vibench.picker import enterprise as ent
from vibench.picker import enterprise_report as er
from vibench.picker.service import make_request
from vibench.picker_config import EnterpriseConfig, NetworkProfile

RTF = {
    "deepfilternet": ent.RtfStats.of([0.06, 0.064, 0.07]),
    "rnnoise": ent.RtfStats.of([0.07, 0.073, 0.08]),
}
QUALITY = {
    "raw": ent.Quality(24.8, 3.0, 50.0),
    "krisp": ent.Quality(12.2, 0.5, 2.0),
    "deepfilternet": ent.Quality(22.4, 2.0, 30.0),
    "rnnoise": ent.Quality(24.8, 2.5, 40.0),
}


def _assess(reqs: tuple[str, ...] = (), network: str = "us_hosted") -> ent.EnterpriseAssessment:
    return ent.assess(EnterpriseConfig(), RTF, QUALITY, requirements=reqs, network=network)


def _by(rows: tuple, key: str):  # type: ignore[no-untyped-def,type-arg]
    return next(r for r in rows if r.deployment == key)


def test_rtf_stats_ignore_nan() -> None:
    s = ent.RtfStats.of([0.1, math.nan, 0.3])
    assert s.files == 2 and s.p50 == pytest.approx(0.2)
    assert ent.RtfStats.of([]).files == 0


def test_latency_adds_network_only_for_the_cloud_api() -> None:
    a = _assess()
    cloud = _by(a.latency, "krisp_cloud_api")
    assert cloud.total_p95_ms == pytest.approx(45 + 45)
    assert cloud.verdict.status == ent.CONDITIONAL  # 30% of a 300 ms budget
    dfn = _by(a.latency, "deepfilternet_local")
    assert dfn.network_p95_ms == 0
    assert dfn.compute_p95_ms == pytest.approx(RTF["deepfilternet"].p95 * 20)
    assert dfn.verdict.status == ent.PASS
    far = _by(_assess(network="india_to_us").latency, "krisp_cloud_api")
    assert far.verdict.status == ent.FAIL and far.budget_share_pct["300"] > 100


def test_capacity_and_unit_economics() -> None:
    a = _assess()
    dfn = _by(a.capacity, "deepfilternet_local")
    assert dfn.streams_per_core == pytest.approx(0.7 / 0.064)
    v = dfn.volumes[0]
    assert v.peak_streams == pytest.approx(100_000 / (730 * 60) * 3)
    assert v.usd_per_month == pytest.approx(v.cores * 32.6)
    cloud = _by(a.capacity, "krisp_cloud_api")
    small, big = cloud.volumes
    assert small.usd_per_month == pytest.approx(100_000 / 60 * 0.18)  # Starter is cheaper
    assert big.usd_per_month == pytest.approx(1_000_000 / 60 * 0.12)  # Growth is cheaper
    sdk = _by(a.capacity, "krisp_viva_sdk")
    assert math.isnan(sdk.volumes[0].usd_per_month)  # Enterprise quote, never invented


def test_compliance_gate_flags_cloud_egress() -> None:
    a = _assess(("hipaa", "pci_dss", "gdpr_eu_residency", "zero_egress", "soc2"))
    cloud = _by(a.compliance, "krisp_cloud_api")
    assert cloud.cells["zero_egress"].status == ent.FAIL
    assert cloud.cells["gdpr_eu_residency"].status == ent.FAIL
    assert cloud.cells["hipaa"].status == ent.CONDITIONAL
    sdk = _by(a.compliance, "krisp_viva_sdk")
    assert sdk.cells["zero_egress"].status == ent.CONDITIONAL  # license check uses network
    assert sdk.cells["hipaa"].status == ent.PASS
    assert _by(a.compliance, "rnnoise_local").cells["zero_egress"].status == ent.PASS


def test_recommendation_follows_requirements() -> None:
    assert _assess().recommended == "krisp_viva_sdk"
    assert _assess(("hipaa",)).recommended == "krisp_viva_sdk"
    gated = _assess(("zero_egress",))
    # a full pass beats a conditional one: the SDK still needs a license check over the network
    assert gated.recommended == "deepfilternet_local"
    assert "Ruled out: Krisp Voice Isolation API (cloud) (compliance" in gated.recommendation
    cfg = EnterpriseConfig()
    del cfg.deployments["krisp_viva_sdk"]
    strict = ent.assess(cfg, RTF, QUALITY, requirements=("zero_egress",))
    assert strict.recommended == "deepfilternet_local"


def test_quality_verdicts() -> None:
    raw = QUALITY["raw"]
    assert ent.quality_verdict(QUALITY["krisp"], raw, False).status == ent.PASS
    worse = ent.Quality(30.0, 1.0, 1.0)
    assert ent.quality_verdict(worse, raw, False).status == ent.CONDITIONAL
    assert ent.quality_verdict(None, raw, False).status == ent.NOT_MEASURED
    assert "Krisp API" in ent.quality_verdict(QUALITY["krisp"], raw, True).note


def test_missing_quality_is_inconclusive_and_cannot_win() -> None:
    cfg = EnterpriseConfig()
    raw = QUALITY["raw"]
    missing = ent.Quality(15.0, math.nan, math.nan)
    verdict = ent.quality_verdict(missing, raw, False)
    assert verdict.status == ent.NOT_MEASURED and "nan" not in verdict.note
    result = ent.assess(cfg, RTF, {"raw": raw, "krisp": missing})
    assert result.recommended is None
    conditional = ent.Quality(30.0, 1.0, 1.0)
    result = ent.assess(cfg, RTF, {"raw": raw, "rnnoise": conditional})
    assert result.recommended == "rnnoise_local"


def test_failed_quality_never_wins_even_with_stronger_compliance() -> None:
    cfg = EnterpriseConfig()
    quality = {"raw": ent.Quality(15, 1, 0), "rnnoise": ent.Quality(40, 2, 9)}
    failed = ent.assess(cfg, RTF, quality)
    assert _by(failed.scorecards, "rnnoise_local").dims["Quality"].status == ent.FAIL
    assert failed.recommended is None
    assert "quality" in failed.recommendation.lower()

    # Zero egress is a pass for local RNNoise and conditional for the VIVA SDK.
    quality["krisp"] = QUALITY["krisp"]
    conditional = ent.assess(cfg, RTF, quality, requirements=("zero_egress",))
    assert conditional.recommended == "krisp_viva_sdk"


def test_unknown_inputs_are_rejected() -> None:
    with pytest.raises(ValueError, match="requirements"):
        _assess(("moon",))
    with pytest.raises(ValueError, match="network"):
        _assess(network="mars")
    with pytest.raises(InputError):
        make_request(None, "any", False, None, ["moon"])
    r = make_request(None, "any", False, None, ["hipaa", "hipaa"], "measured")
    assert r.compliance == ("hipaa",) and r.network == "measured"


def test_rendering_has_tables_and_no_code() -> None:
    d = er.to_dict(_assess(("hipaa",)))
    md = "\n".join(er.markdown(d, chart="enterprise.png"))
    assert "```" not in md and "import " not in md
    assert "| Deployment |" in md and "HIPAA" in md and "enterprise.png" in md
    assert er.latency_rows(d)[0]["verdict"] in ("Pass", "Conditional", "Fail")
    assert len(er.capacity_rows(d)) == 2 * len(d["capacity"])
    assert er.compliance_columns(d)[1][1] == "HIPAA"


def test_architecture_is_plain_language() -> None:
    plan = {
        "isolation": {
            "option": "krisp",
            "label": "Krisp API",
            "placement": "split",
            "placement_meaning": "VAD hears isolated audio, STT hears raw audio",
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
        "notes": ["Split path needs two streams."],
    }
    stages = arch.flow(plan)
    assert stages[1][0] == "Isolation: Krisp API"
    assert ("Voice activity detection and barge-in", "isolated audio") in stages
    md = "\n".join(arch.markdown(plan, ["bot_pipecat.py"]))
    assert "```" not in md and "bot_pipecat.py" in md


def test_network_probe_and_profile(tmp_path: Path) -> None:
    ticks = iter([0.0, 0.25, 1.0, 1.2, 2.0])
    calls: list[str] = []

    def connect(host: str, port: int, timeout: float) -> None:
        calls.append(host)
        if len(calls) == 3:
            raise OSError("refused")

    values = netprobe.probe_rtt("h", samples=3, connect=connect, timer=lambda: next(ticks))
    assert values == pytest.approx([250.0, 200.0])
    path = netprobe.save(tmp_path / "rtt.json", netprobe.summarize("h", values))
    profile = netprobe.load_profile(path)
    assert isinstance(profile, NetworkProfile) and profile.rtt_p50_ms == pytest.approx(225.0)
    assert netprobe.load_profile(tmp_path / "missing.json") is None
