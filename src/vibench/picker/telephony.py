"""Simulated narrowband phone channel for the 8 kHz telephony stress check.

PSTN and SIP calls arrive as 8 kHz G.711 (mu-law or A-law) with a passband of roughly
300 to 3400 Hz. Most enhancers and STT models are trained on 16 kHz or wider audio, so an
option that helps on wideband recordings can hurt on phone audio. The channel here is a
plain, documented approximation: band-limit, resample to 8 kHz, 8-bit mu-law round trip,
then resample back to the pipeline rate (what a framework does before a 16 kHz model).
"""

from __future__ import annotations

import math
from typing import Protocol, runtime_checkable

import numpy as np
from scipy.signal import butter, sosfiltfilt

from vibench.audio import FloatArray, resample
from vibench.picker.models import Ranking, TelephonyCheck

MU = 255.0


@runtime_checkable
class ChannelSimulator(Protocol):
    name: str

    def apply(self, samples: FloatArray, sample_rate: int) -> FloatArray: ...


def mulaw_roundtrip(samples: FloatArray, mu: float = MU) -> FloatArray:
    """Encode to 8-bit mu-law and decode again (G.711-style companding and quantization)."""
    x = np.clip(samples.astype(np.float64), -1.0, 1.0)
    encoded = np.sign(x) * np.log1p(mu * np.abs(x)) / np.log1p(mu)
    quantized = np.round((encoded + 1.0) / 2.0 * mu) / mu * 2.0 - 1.0
    decoded = np.sign(quantized) * ((1.0 + mu) ** np.abs(quantized) - 1.0) / mu
    return np.asarray(decoded, dtype=np.float32)


class G711Telephony:
    """300 to 3400 Hz band, 8 kHz, mu-law, back to the input rate."""

    name = "g711_8k"

    def __init__(
        self, sample_rate: int = 8000, low_hz: float = 300.0, high_hz: float = 3400.0
    ) -> None:
        if not 0 < low_hz < high_hz < sample_rate / 2:
            raise ValueError("telephony band must satisfy 0 < low < high < sample_rate / 2")
        self.channel_rate = sample_rate
        self._sos = butter(4, [low_hz, high_hz], btype="bandpass", fs=sample_rate, output="sos")

    def apply(self, samples: FloatArray, sample_rate: int) -> FloatArray:
        narrow = resample(samples, sample_rate, self.channel_rate)
        if len(narrow) > 27:  # sosfiltfilt needs a few samples of padding
            narrow = sosfiltfilt(self._sos, narrow).astype(np.float32)
        narrow = mulaw_roundtrip(narrow)
        wide = resample(narrow, self.channel_rate, sample_rate)
        out = np.zeros(len(samples), dtype=np.float32)
        m = min(len(out), len(wide))
        out[:m] = wide[:m]
        return out


def telephony_verdict(ranking: Ranking, pseudo: bool, margin_wer: float) -> TelephonyCheck:
    """Bypass when raw ranks first on the 8 kHz channel, or beats every isolated option's WER
    by more than ``margin_wer`` points."""
    raw = next((r for r in ranking.ranked if r.summary.option == "raw"), None)
    isolated = [r for r in ranking.eligible if r.summary.option != "raw"]
    with_wer = [r for r in isolated if math.isfinite(r.summary.wer_pct)]
    best_iso = min(with_wer, key=lambda r: r.summary.wer_pct) if with_wer else None
    if best_iso is None and isolated:
        best_iso = isolated[0]
    bypass = False
    if raw is not None and raw.excluded_reason is None:
        if (ranking.best is not None and ranking.best.summary.option == "raw") or best_iso is None:
            bypass = True
        elif math.isfinite(raw.summary.wer_pct) and math.isfinite(best_iso.summary.wer_pct):
            bypass = best_iso.summary.wer_pct - raw.summary.wer_pct > margin_wer
    return TelephonyCheck(ranking, raw, best_iso, bypass, pseudo)
