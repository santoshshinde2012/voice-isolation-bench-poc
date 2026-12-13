"""Display copy for the web presenter.

These short placement names are the chart and table labels. Sentence-form names
live on the placement registry and are a different string.
"""

from __future__ import annotations

PLACEMENT_SHORT = {
    "isolate_then_vad": "Isolate → VAD",
    "vad_then_isolate": "VAD → Isolate",
    "split": "Split path",
    "none": "No isolation",
}

#: Voice-to-voice budget drawn on the readiness chart. The picker budget is separate.
VOICE_BUDGET_MS = 300.0
#: Points past this added latency stay in the table so the 300 ms line stays readable.
LATENCY_CHART_MAX_MS = 600.0
