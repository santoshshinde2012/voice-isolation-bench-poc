import dataclasses
import math

from vibench.picker.advice import build_advice
from vibench.picker.models import (
    ConfigSummary,
    InputInfo,
    RankedConfig,
    Ranking,
    TelephonyCheck,
    VadSweep,
    VadSweepPoint,
)
from vibench.picker_config import DiagnosticsConfig

INPUTS = [InputInfo("a.wav", 10.0, "sidecar", "sidecar", None)]


def summary(option: str, placement: str, **kw: float) -> ConfigSummary:
    base = ConfigSummary(option, option.upper(), placement, 1, 1, 10, 1, 1, 1, 1, 1, 0.01, 20)
    return dataclasses.replace(base, **kw)


def ranking(best: ConfigSummary, raw: ConfigSummary) -> Ranking:
    return Ranking((RankedConfig(best, 1, 0.9), RankedConfig(raw, 2, 0.1)), {}, {}, None)


def codes(advice: tuple) -> dict[str, str]:
    return {a.code: a.level for a in advice}


def test_warnings_for_onset_short_turns_silence_and_threshold() -> None:
    best = summary(
        "dfn",
        "split",
        onset_loss_db=6.0,
        short_turn_drop_pct=50.0,
        halluc_per_min=4.0,
        digital_silence_pct=30.0,
    )
    raw = summary("raw", "none", short_turn_drop_pct=0.0, halluc_per_min=0.5)
    pts = (VadSweepPoint(0.25, 0.0, 2.0, 2.0), VadSweepPoint(0.35, 0.0, 20.0, 20.0))
    sweeps = {"dfn": VadSweep("dfn", "DFN", pts, 0.35, 0.25, 0.3, True)}
    advice = build_advice(ranking(best, raw), INPUTS, DiagnosticsConfig(), sweeps=sweeps)
    c = codes(advice)
    assert c["placement"] == "info"
    assert c["onset"] == c["short_turns"] == c["silence"] == c["vad_threshold"] == "warn"
    assert c["sample_size"] == "info"
    text = {a.code: a.text for a in advice}
    assert "split path" in text["placement"]
    assert "0.25" in text["vad_threshold"] and "isolated" in text["vad_threshold"]
    assert "comfort noise" in text["silence"]


def test_ok_findings_and_telephony_bypass() -> None:
    best = summary("dfn", "isolate_then_vad", onset_loss_db=0.5, halluc_per_min=0.0)
    raw = summary("raw", "none", halluc_per_min=0.0, wer_pct=8.0)
    tel_rank = ranking(summary("dfn", "split", wer_pct=12.0), raw)
    check = TelephonyCheck(
        tel_rank,
        RankedConfig(raw, 1, 1.0),
        RankedConfig(summary("dfn", "split", wer_pct=12.0), 2, 0.0),
        True,
        False,
    )
    advice = build_advice(
        ranking(best, raw),
        INPUTS * 12,
        DiagnosticsConfig(),
        telephony=check,
        unavailable={"Krisp": "needs an API key in KRISP_API_KEY"},
    )
    c = codes(advice)
    assert c["telephony"] == "warn" and c["onset"] == "ok" and c["silence"] == "ok"
    assert c["unavailable"] == "info" and "sample_size" not in c
    tel = next(a for a in advice if a.code == "telephony")
    assert tel.title == "Bypass on 8 kHz telephony" and "8.0%" in tel.text and "12.0%" in tel.text


def test_raw_winner_gets_bypass_placement_only() -> None:
    raw = summary("raw", "none")
    r = Ranking((RankedConfig(raw, 1, 1.0),), {}, {}, None)
    advice = build_advice(r, INPUTS, DiagnosticsConfig())
    assert advice[0].text.startswith("Bypass isolation")
    assert not any(a.code in ("onset", "silence") for a in advice)
    assert math.isnan(raw.onset_loss_db)


def test_telephony_tie_is_not_reported_as_help() -> None:
    raw = summary("raw", "none", wer_pct=10.0)
    iso = summary("dfn", "split", wer_pct=10.0)
    check = TelephonyCheck(
        ranking(iso, raw), RankedConfig(raw, 2, 0.1), RankedConfig(iso, 1, 0.9), False, False
    )
    advice = build_advice(ranking(iso, raw), INPUTS * 12, DiagnosticsConfig(), telephony=check)
    tel = next(a for a in advice if a.code == "telephony")
    assert tel.level == "info" and tel.title == "No transcription gain on 8 kHz"
    better = summary("dfn", "split", wer_pct=6.0)
    check = TelephonyCheck(
        ranking(better, raw), RankedConfig(raw, 2, 0.1), RankedConfig(better, 1, 0.9), False, False
    )
    advice = build_advice(ranking(better, raw), INPUTS * 12, DiagnosticsConfig(), telephony=check)
    tel = next(a for a in advice if a.code == "telephony")
    assert tel.level == "ok" and tel.title == "Holds up on 8 kHz"


def test_krisp_api_gets_a_network_latency_note() -> None:
    api = summary("krisp", "isolate_then_vad")
    api = dataclasses.replace(api, label="Krisp API (VIVA-tel)")
    raw = summary("raw", "none")
    advice = build_advice(ranking(api, raw), INPUTS * 12, DiagnosticsConfig())
    note = next(a for a in advice if a.code == "krisp_network")
    assert note.level == "info" and "network" in note.title
    assert "krisp_network" not in codes(
        build_advice(ranking(summary("dfn", "split"), raw), INPUTS * 12, DiagnosticsConfig())
    )
