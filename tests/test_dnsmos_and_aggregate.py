from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from vibench.metrics.dnsmos import INPUT_SECONDS, dnsmos_windows
from vibench.report.aggregate import turn_summary

SR = 16000


def test_dnsmos_windows_match_official_slicing():
    audio = np.zeros(SR * 30, dtype=np.float32)
    windows = dnsmos_windows(audio, SR)
    assert windows.shape[1] == int(INPUT_SECONDS * SR)
    # official loop: int(floor(30) - 9.01) + 1 = 21 candidates, short float slices dropped
    assert 1 <= windows.shape[0] <= 21


def test_dnsmos_windows_repeat_short_audio():
    audio = np.arange(SR * 3, dtype=np.float32)
    windows = dnsmos_windows(audio, SR)
    # 3 s -> 6 s -> 12 s after repeating, then the normal 1 s hop applies
    assert windows.shape[1] == int(INPUT_SECONDS * SR) and windows.shape[0] >= 1
    assert windows[0, SR * 3] == 0.0  # the repeat starts again from the first sample


def test_turn_summary_rates():
    df = pd.DataFrame(
        {
            "enhancer": ["raw", "raw"],
            "vad_false_triggers": [3, 1],
            "vad_false_barge_ins": [1, 1],
            "vad_non_target_s": [60.0, 60.0],
            "vad_target_s": [100.0, 100.0],
            "vad_missed_target_s": [10.0, 0.0],
            "vad_turn_start_delay_s": [0.2, 0.4],
        }
    )
    out = turn_summary(df, ["enhancer"])
    assert float(out.false_triggers_per_min.iloc[0]) == pytest.approx(2.0)
    assert float(out.false_barge_ins_per_min.iloc[0]) == pytest.approx(1.0)
    assert float(out.miss_pct.iloc[0]) == pytest.approx(5.0)
    assert float(out.turn_start_delay_ms.iloc[0]) == pytest.approx(300.0)


def test_noise_condition_group_regex() -> None:
    import pandas as pd

    s = pd.Series(["noise_ambient1_snr20", "noise_ambient3_snr0", "voice_sir5", "work"])
    grouped = s.str.replace(r"^noise_[a-z0-9]+_", "", regex=True).tolist()
    assert grouped == ["snr20", "snr0", "voice_sir5", "work"]


def test_wrap_label_splits_long_snake_case_but_keeps_short_labels() -> None:
    from vibench.report.charts import wrap_label

    assert wrap_label("Work") == "Work"
    assert wrap_label("Call center") == "Call center"
    wrapped = wrap_label("white_noise_-60dBFS")
    assert "\n" in wrapped and "_" not in wrapped
    assert all(len(line) <= 12 for line in wrap_label("noise_only_ambient1").split("\n"))
