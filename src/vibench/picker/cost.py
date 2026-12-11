"""Cost and scale estimate: CPU cores for local options, list price for paid APIs.

Local:  cores = (monthly_hours / hours_per_month) x peak_factor x RTF
        (average concurrent streams, scaled to the peak, times compute per stream).
API:    usd_per_month = monthly_hours x public list price per audio hour.

Both are estimates. RTF is measured on this machine for offline files (the enhancer may use
several threads), and list prices change; the report says so next to every number.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from vibench.picker.models import (
    COST_API,
    COST_LOCAL,
    COST_REFERENCE,
    ConfigSummary,
    CostRow,
    OptionSpec,
)
from vibench.picker_config import CostConfig


def cores_needed(monthly_hours: float, rtf: float, cfg: CostConfig) -> float:
    if not math.isfinite(rtf) or monthly_hours <= 0:
        return math.nan
    return monthly_hours / cfg.hours_per_month * cfg.peak_factor * rtf


def estimate_costs(
    monthly_hours: float,
    options: Sequence[OptionSpec],
    summaries: Sequence[ConfigSummary],
    cfg: CostConfig,
) -> list[CostRow]:
    """One row per option the picker ran, plus the configured reference prices."""
    if monthly_hours <= 0:
        return []
    rtf_by_option: dict[str, float] = {}
    for s in summaries:
        if math.isfinite(s.rtf):
            rtf_by_option.setdefault(s.option, s.rtf)
    rows: list[CostRow] = []
    for spec in options:
        price = cfg.api_prices_usd_per_hour.get(spec.name)
        rtf = rtf_by_option.get(spec.name, math.nan)
        if price is not None:
            rows.append(
                CostRow(
                    spec.label,
                    COST_API,
                    rtf,
                    math.nan,
                    monthly_hours * price,
                    f"list price ${price:g} per audio hour; network and concurrency limits apart",
                )
            )
            continue
        if spec.name == "raw":
            rows.append(CostRow(spec.label, COST_LOCAL, 0.0, 0.0, 0.0, "no isolation compute"))
            continue
        cores = cores_needed(monthly_hours, rtf, cfg)
        usd = (
            cores * cfg.cpu_core_usd_per_month
            if cfg.cpu_core_usd_per_month is not None and math.isfinite(cores)
            else math.nan
        )
        note = (
            "from RTF measured on this machine"
            if math.isfinite(rtf)
            else "RTF not measured on this input"
        )
        rows.append(CostRow(spec.label, COST_LOCAL, rtf, cores, usd, note))
    for ref in cfg.reference_prices:
        rows.append(
            CostRow(
                ref.name,
                COST_REFERENCE,
                math.nan,
                math.nan,
                max(ref.min_usd_per_month, monthly_hours * ref.usd_per_hour),
                f"{ref.note} ({ref.source})" if ref.note else ref.source,
            )
        )
    return rows
