import math

import pytest

from vibench.picker.cost import cores_needed, estimate_costs
from vibench.picker.models import COST_API, COST_LOCAL, COST_REFERENCE, ConfigSummary, OptionSpec
from vibench.picker_config import CostConfig, ReferencePrice


def summary(option: str, rtf: float) -> ConfigSummary:
    return ConfigSummary(option, option, "split", 1, 1, 1, 1, 1, 1, 1, 1, rtf, 1)


OPTIONS = [
    OptionSpec("raw", "Raw", None, "raw"),
    OptionSpec("deepfilternet", "DFN", None, "deepfilternet"),
    OptionSpec("krisp", "Krisp", None, "krisp_reference"),
    OptionSpec("mystery", "Mystery", None, "mystery"),
]


def test_cores_formula() -> None:
    cfg = CostConfig(hours_per_month=730, peak_factor=3)
    # 7300 h/month = 10 concurrent on average, x3 at peak, x0.05 RTF = 1.5 cores
    assert cores_needed(7300, 0.05, cfg) == pytest.approx(1.5)
    assert math.isnan(cores_needed(7300, math.nan, cfg))
    assert math.isnan(cores_needed(0, 0.05, cfg))


def test_estimate_costs_rows() -> None:
    cfg = CostConfig(
        cpu_core_usd_per_month=20.0,
        api_prices_usd_per_hour={"krisp": 0.18},
        reference_prices=[
            ReferencePrice(
                name="Plan", usd_per_hour=0.12, source="https://x", min_usd_per_month=400
            )
        ],
    )
    rows = estimate_costs(1000, OPTIONS, [summary("deepfilternet", 0.04), summary("raw", 0.0)], cfg)
    by = {r.name: r for r in rows}
    assert by["Raw"].kind == COST_LOCAL and by["Raw"].cores == 0.0
    dfn = by["DFN"]
    assert dfn.cores == pytest.approx(1000 / 730 * 3 * 0.04)
    assert dfn.usd_per_month == pytest.approx(dfn.cores * 20.0)
    assert by["Krisp"].kind == COST_API and by["Krisp"].usd_per_month == pytest.approx(180.0)
    assert math.isnan(by["Mystery"].cores) and "not measured" in by["Mystery"].note
    assert by["Plan"].kind == COST_REFERENCE and by["Plan"].usd_per_month == 400.0  # minimum


def test_no_hours_no_rows() -> None:
    assert estimate_costs(0, OPTIONS, [], CostConfig()) == []


def test_default_prices_are_labelled_with_sources() -> None:
    cfg = CostConfig()
    assert cfg.api_prices_usd_per_hour["krisp"] == 0.18
    assert all(r.source.startswith("https://") for r in cfg.reference_prices)
