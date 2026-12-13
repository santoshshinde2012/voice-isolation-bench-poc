"""Format a saved picker run as the web app's :class:`RunDocument`.

Numbers and labels only. Ranking, scoring, and file I/O stay in the picker.
Section builders live beside this module; ``present_run`` is the public entry.
"""

from __future__ import annotations

from vibench.app.web.labels import LATENCY_CHART_MAX_MS as LATENCY_CHART_MAX_MS
from vibench.app.web.labels import VOICE_BUDGET_MS as VOICE_BUDGET_MS
from vibench.app.web.models import DownloadLink, FormState, RunDocument
from vibench.app.web.present_enterprise import (
    _capacity,
    _compliance_rows,
    _latency_bars,
    _latency_detail,
    _scorecards,
)
from vibench.app.web.present_fields import AssetLinks as AssetLinks
from vibench.app.web.present_fields import _finding, _float, _strings, _text
from vibench.app.web.present_listen import _architecture, _listen
from vibench.app.web.present_panels import _costs, _krisp_results, _telephony, _vad
from vibench.app.web.present_ranking import _hero, _kpis, _point, _table_row
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker.service import SavedRun

__all__ = ["LATENCY_CHART_MAX_MS", "VOICE_BUDGET_MS", "AssetLinks", "present_run"]


def present_run(run: SavedRun, links: AssetLinks) -> RunDocument:
    """Build the document the React app renders. ``links`` supplies audio and file URLs."""
    meta = run.meta
    best = meta.get("best") if isinstance(meta.get("best"), dict) else None
    raw = next((row for row in run.summary if row.get("option") == "raw"), {})
    findings = [_finding(item) for item in meta.get("advice", []) if isinstance(item, dict)]
    pills = [item for item in findings if item.level in ("warn", "info")]
    pills.sort(key=lambda item: ("warn", "info").index(item.level))
    enterprise_raw = meta.get("enterprise")
    enterprise: dict[str, object] = enterprise_raw if isinstance(enterprise_raw, dict) else {}
    reqs = enterprise.get("requirements")
    req_names = [name for name in reqs if isinstance(name, str)] if isinstance(reqs, list) else []
    req_labels = [REQUIREMENTS[name].label for name in req_names if name in REQUIREMENTS]
    if isinstance(enterprise, dict):
        network_label = str(enterprise.get("network_label") or "")
    else:
        network_label = ""
    compliance_note = (
        f"Compliance: {', '.join(req_labels) or 'none'} · Network: {network_label or 'not set'}"
    )
    hero = _hero(meta, best)
    best_option = _text(best, "option") if best else None
    inputs = meta.get("inputs")
    return RunDocument(
        id=_text(meta, "run_id"),
        created=_text(meta, "created"),
        scenario=_text(meta, "scenario") or "any",
        budget_ms=_float(meta.get("budget_ms")),
        voice_budget_ms=VOICE_BUDGET_MS,
        telephony_check=bool(meta.get("telephony_check")),
        monthly_hours=_float(meta.get("monthly_hours")) or 0.0,
        file_count=len(inputs) if isinstance(inputs, list) else 0,
        headline=_text(meta, "headline"),
        reasons=_strings(meta.get("reasons")),
        caveats=_strings(meta.get("caveats")),
        findings=findings,
        insight_pills=pills,
        hero=hero,
        kpis=_kpis(meta, best, raw) if best else [],
        points=[_point(row) for row in run.summary],
        rows=[_table_row(row) for row in run.summary],
        scorecards=_scorecards(enterprise) if isinstance(enterprise, dict) else [],
        readiness_headline=str(enterprise.get("recommendation") or "")
        if isinstance(enterprise, dict)
        else "",
        compliance_note=compliance_note if enterprise else "",
        latency_bars=_latency_bars(enterprise) if isinstance(enterprise, dict) else [],
        latency_detail=_latency_detail(enterprise) if isinstance(enterprise, dict) else [],
        capacity=_capacity(enterprise) if isinstance(enterprise, dict) else [],
        compliance_rows=_compliance_rows(enterprise) if isinstance(enterprise, dict) else [],
        assumptions=_strings(enterprise.get("assumptions")) if isinstance(enterprise, dict) else [],
        sources=_strings(enterprise.get("sources")) if isinstance(enterprise, dict) else [],
        costs=_costs(meta, best),
        architecture=_architecture(run),
        listen=_listen(run, links, best_option),
        telephony=_telephony(meta, findings),
        vad=_vad(meta),
        downloads=[
            DownloadLink(name=path.name, url=links.download(path.name)) for path in run.downloads()
        ],
        krisp=_krisp_results(run),
        form=FormState(
            budget_ms=run.budget_ms,
            scenario=_text(meta, "scenario") or "any",
            telephony=bool(meta.get("telephony_check")),
            monthly_hours=_float(meta.get("monthly_hours")) or 0.0,
            compliance=[str(item) for item in reqs] if isinstance(reqs, list) else [],
            network=str(enterprise.get("network") or "") if isinstance(enterprise, dict) else "",
        ),
    )
