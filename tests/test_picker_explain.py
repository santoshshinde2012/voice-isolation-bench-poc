from __future__ import annotations

from vibench.picker.explain import explain
from vibench.picker.models import NO_ISOLATION, ConfigSummary, InputInfo
from vibench.picker.scoring import rank
from vibench.picker_config import ScoreWeights


def s(
    option: str,
    placement: str,
    wer: float,
    fbi: float = 1.0,
    bys: float = 5.0,
    latency: float = 20.0,
) -> ConfigSummary:
    return ConfigSummary(
        option, option.upper(), placement, 3, 3, wer, bys, 2.0, fbi, 5.0, 100.0, 0.05, latency
    )


INPUTS = [InputInfo(f"f{i}.wav", 5.0, "sidecar", "segments_json", None) for i in range(3)]
PHONE = [
    InputInfo(f"p{i}.wav", 5.0, "krisp_metadata", "krisp_metadata", f"phone_calls/{i}")
    for i in range(3)
]


def test_raw_best_on_phone_audio_says_so() -> None:
    summaries = [s("raw", NO_ISOLATION, 7.9), s("dfn", "isolate_then_vad", 17.8)]
    r = rank(summaries, ScoreWeights(), None)
    rec = explain(r, PHONE, "any", unavailable={})
    assert rec.choice is not None and rec.choice.summary.option == "raw"
    assert "Raw" in rec.headline or "RAW" in rec.headline
    assert any("phone recordings raw audio had the lowest WER (7.9%)" in x for x in rec.reasons)


def test_placement_explains_vad_on_isolated_audio() -> None:
    summaries = [
        s("raw", NO_ISOLATION, 20.0, fbi=3.6, bys=40.0),
        s("dfn", "isolate_then_vad", 15.0, fbi=1.8, bys=10.0),
        s("dfn", "vad_then_isolate", 16.0, fbi=3.6, bys=12.0),
        s("dfn", "split", 18.0, fbi=1.8, bys=30.0),
    ]
    r = rank(summaries, ScoreWeights(), None)
    rec = explain(r, INPUTS, "call_center", unavailable={})
    assert rec.choice is not None
    assert (rec.choice.summary.option, rec.choice.summary.placement) == ("dfn", "isolate_then_vad")
    text = " ".join(rec.reasons)
    assert "1.80 false barge-ins per minute, versus 3.60" in text
    assert "split path gave 18.0% WER" in text
    assert "fell from 40.0 to 10.0 per minute" in text


def test_split_path_can_win_when_isolation_hurts_stt() -> None:
    summaries = [
        s("raw", NO_ISOLATION, 10.0, fbi=4.0),
        s("rn", "isolate_then_vad", 30.0, fbi=1.0),
        s("rn", "vad_then_isolate", 30.0, fbi=4.0),
        s("rn", "split", 10.0, fbi=1.0),
    ]
    r = rank(summaries, ScoreWeights(), None)
    assert r.best is not None and r.best.summary.placement == "split"


def test_budget_and_unavailable_are_reported() -> None:
    summaries = [s("raw", NO_ISOLATION, 10.0), s("nr", "isolate_then_vad", 5.0, latency=2000.0)]
    r = rank(summaries, ScoreWeights(), 100.0)
    rec = explain(r, INPUTS, "any", unavailable={"Krisp": "needs API key (set KRISP_API_KEY)"})
    text = " ".join(rec.reasons)
    assert "Left out: NR (over the latency budget: est. 2000 ms > 100 ms)" in text
    assert "Krisp: needs API key (set KRISP_API_KEY)." in text


def test_nothing_fits_budget() -> None:
    r = rank([s("nr", "isolate_then_vad", 5.0, latency=2000.0)], ScoreWeights(), 10.0)
    rec = explain(r, INPUTS, "any", unavailable={})
    assert rec.choice is None and "Nothing fits the 10 ms budget" in rec.headline


def test_pseudo_reference_caveat() -> None:
    inputs = [InputInfo("a.wav", 3.0, "pseudo_raw_whisper", "none", None)]
    r = rank([s("raw", NO_ISOLATION, 0.0)], ScoreWeights(), None, score_wer=False)
    rec = explain(r, inputs, "any", unavailable={})
    caveats = " ".join(rec.caveats)
    assert "pseudo-WER" in caveats and "labels" in caveats
