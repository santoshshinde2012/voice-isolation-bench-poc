"""Builds summary CSVs, charts, short audio samples and ``outputs/report.md``.

The report is a list of sections (see :mod:`vibench.report.sections`). Add a section by
writing one function and adding it to ``SECTIONS``; nothing else changes."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from vibench.config import BenchConfig
from vibench.report import charts
from vibench.report import enterprise_sections as es
from vibench.report import sections as s

log = logging.getLogger(__name__)

SECTIONS: tuple[s.Section, ...] = (
    s.section_setup,
    s.section_controlled,
    s.section_krisp,
    s.section_speed,
    s.section_order,
    s.section_streaming,
    s.section_near_silence,
    es.section_narrowband,
    es.section_resilience,
    es.section_enterprise,
    s.section_files_and_limits,
)


def build_report(cfg: BenchConfig) -> Path:
    res = cfg.paths.output_dir / "results"
    charts.setup_style(cfg.paths.model_cache_dir / "fonts", cfg.download)
    main = pd.read_csv(res / "main.csv")
    main["condition_group"] = main["condition"].str.replace(r"^noise_[a-z0-9]+_", "", regex=True)
    summary_dir = cfg.paths.output_dir / "summary"
    summary_dir.mkdir(parents=True, exist_ok=True)
    ctx = s.ReportContext(
        cfg=cfg,
        res=res,
        chart_dir=cfg.paths.output_dir / "charts",
        summary_dir=summary_dir,
        main=main,
        ctrl=main[main["dataset"] == "controlled"],
        krisp=main[main["dataset"] == "krisp"],
    )
    lines: list[str] = [
        "# Results report",
        "",
        "Every number below comes from the result tables in outputs/results (built by the "
        "benchmark, the enterprise checks and the report step).",
        "",
    ]
    for section in SECTIONS:
        lines += section(ctx)
    report = cfg.paths.output_dir / "report.md"
    report.write_text("\n".join(lines))
    log.info("report written", extra={"path": str(report)})
    return report
