"""Report sections. Each section is a function of the loaded results that writes its own
summary CSVs and charts and returns its Markdown lines; ``build.py`` only runs the list.

The section bodies live in focused modules. This module keeps the names callers already import.
"""

from __future__ import annotations

from vibench.report.context import (
    SCENARIO_LABELS,
    ReportContext,
    Section,
    _controlled_conditions,
    _fmt,
    _label,
    _records,
    _write_samples,
)
from vibench.report.section_appendix import (
    section_files_and_limits,
    section_near_silence,
    section_setup,
)
from vibench.report.section_pipeline import (
    ORDER_BAR_LABELS,
    ORDER_NAMES,
    STREAM_MODE_NAMES,
    _order_line,
    _sorted_arms,
    complete_files,
    section_order,
    section_streaming,
)
from vibench.report.section_results import section_controlled, section_krisp, section_speed

__all__ = [
    "ORDER_BAR_LABELS",
    "ORDER_NAMES",
    "SCENARIO_LABELS",
    "STREAM_MODE_NAMES",
    "ReportContext",
    "Section",
    "_controlled_conditions",
    "_fmt",
    "_label",
    "_order_line",
    "_records",
    "_sorted_arms",
    "_write_samples",
    "complete_files",
    "section_controlled",
    "section_files_and_limits",
    "section_krisp",
    "section_near_silence",
    "section_order",
    "section_setup",
    "section_speed",
    "section_streaming",
]
