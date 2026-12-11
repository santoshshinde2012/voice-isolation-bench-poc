import math

import numpy as np
import pytest

from vibench.picker.engine import telephony_verdict
from vibench.picker.models import ConfigSummary
from vibench.picker.scoring import rank
from vibench.picker.telephony import ChannelSimulator, G711Telephony, mulaw_roundtrip
from vibench.picker_config import ScoreWeights

SR = 16000


def tone(hz: float, seconds: float = 1.0, amp: float = 0.3) -> np.ndarray:
    t = np.arange(int(seconds * SR)) / SR
    return (amp * np.sin(2 * np.pi * hz * t)).astype(np.float32)


def energy_db(x: np.ndarray) -> float:
    return 10 * math.log10(float(np.mean(x.astype(np.float64) ** 2)) + 1e-12)


def test_mulaw_roundtrip_is_close_and_keeps_sign() -> None:
    x = np.linspace(-0.9, 0.9, 1001).astype(np.float32)
    y = mulaw_roundtrip(x)
    assert np.all(np.sign(y[x != 0]) == np.sign(x[x != 0]))
    assert float(np.max(np.abs(y - x))) < 0.03
    assert len(np.unique(np.round(mulaw_roundtrip(np.linspace(-1, 1, 20000)), 6))) <= 256


def test_g711_keeps_voice_band_and_removes_high_frequencies() -> None:
    ch = G711Telephony()
    assert isinstance(ch, ChannelSimulator)
    low, high = tone(1000), tone(6000)
    out_low, out_high = ch.apply(low, SR), ch.apply(high, SR)
    assert len(out_low) == len(low)
    mid = slice(SR // 10, -SR // 10)
    assert abs(energy_db(out_low[mid]) - energy_db(low[mid])) < 3.0
    assert energy_db(out_high[mid]) < energy_db(high[mid]) - 30.0


def test_g711_rejects_bad_band() -> None:
    with pytest.raises(ValueError):
        G711Telephony(8000, 300, 4500)


def s(option: str, placement: str, wer: float, fbi: float = 1.0) -> ConfigSummary:
    return ConfigSummary(
        option=option,
        label=option,
        placement=placement,
        files_ok=2,
        files_total=2,
        wer_pct=wer,
        bystander_per_min=1.0,
        false_triggers_per_min=1.0,
        false_barge_ins_per_min=fbi,
        miss_pct=1.0,
        turn_delay_ms=100.0,
        rtf=0.01,
        latency_ms=20.0,
    )


def test_telephony_verdict_bypasses_when_raw_wins() -> None:
    ranking = rank([s("raw", "none", 10.0), s("dfn", "split", 15.0)], ScoreWeights(), None)
    check = telephony_verdict(ranking, pseudo=False, margin_wer=0.0)
    assert check.bypass
    assert check.raw is not None and check.best_isolated is not None
    assert check.best_isolated.summary.option == "dfn"


def test_telephony_verdict_keeps_isolation_when_it_helps() -> None:
    ranking = rank(
        [s("raw", "none", 20.0, 3.0), s("dfn", "split", 12.0, 1.0)], ScoreWeights(), None
    )
    assert not telephony_verdict(ranking, pseudo=False, margin_wer=0.0).bypass


def test_telephony_verdict_bypasses_on_wer_even_if_score_prefers_isolation() -> None:
    # isolation wins the score on barge-ins but loses WER by more than the margin
    weights = ScoreWeights(wer=0.1, false_barge_ins=0.9)
    ranking = rank([s("raw", "none", 10.0, 5.0), s("dfn", "split", 14.0, 0.0)], weights, None)
    assert ranking.best is not None and ranking.best.summary.option == "dfn"
    assert telephony_verdict(ranking, pseudo=False, margin_wer=0.0).bypass
    assert not telephony_verdict(ranking, pseudo=False, margin_wer=5.0).bypass
