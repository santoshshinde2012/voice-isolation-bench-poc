"""Reference-based metrics (need the clean signal): STOI and SI-SDR."""

from __future__ import annotations

from typing import Any

import numpy as np

from vibench.audio import FloatArray
from vibench.metrics.base import METRICS, MetricInput

_EPS = 1e-12


def si_sdr(reference: FloatArray, estimate: FloatArray) -> float:
    """Scale-invariant SDR in dB (Le Roux et al.). Both signals are mean-removed."""
    n = min(len(reference), len(estimate))
    ref = reference[:n].astype(np.float64) - float(np.mean(reference[:n]))
    est = estimate[:n].astype(np.float64) - float(np.mean(estimate[:n]))
    alpha = float(np.dot(est, ref) / (np.dot(ref, ref) + _EPS))
    target = alpha * ref
    noise = est - target
    return float(10.0 * np.log10((np.dot(target, target) + _EPS) / (np.dot(noise, noise) + _EPS)))


class SiSdrMetric:
    name = "si_sdr"
    needs_transcript = False

    def compute(self, inp: MetricInput) -> dict[str, float]:
        if inp.clean is None:
            return {}
        return {"si_sdr": si_sdr(inp.clean, inp.enhanced)}


class StoiMetric:
    name = "stoi"
    needs_transcript = False

    def compute(self, inp: MetricInput) -> dict[str, float]:
        if inp.clean is None:
            return {}
        from pystoi import stoi

        n = min(len(inp.clean), len(inp.enhanced))
        return {
            "stoi": float(stoi(inp.clean[:n], inp.enhanced[:n], inp.sample_rate, extended=False))
        }


@METRICS.register("si_sdr")
def _sisdr(**_: Any) -> SiSdrMetric:
    return SiSdrMetric()


@METRICS.register("stoi")
def _stoi(**_: Any) -> StoiMetric:
    return StoiMetric()
