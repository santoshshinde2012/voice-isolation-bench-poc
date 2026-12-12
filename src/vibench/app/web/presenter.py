"""Format a saved picker run as the web app's :class:`RunDocument`.

Numbers and labels only. Ranking, scoring, and file I/O stay in the picker.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Protocol

from vibench.app.plots import PLACEMENT_SHORT
from vibench.app.web.models import (
    ArchitectureView,
    CapacityRow,
    ComplianceCell,
    ComplianceRow,
    CostCard,
    CostLine,
    CostView,
    DiffView,
    DimCell,
    DownloadLink,
    Finding,
    FlowStep,
    FormState,
    Group,
    Hero,
    Kpi,
    KrispRun,
    LatencyBar,
    LatencyDetail,
    Level,
    ListenFile,
    PlayerView,
    RunDocument,
    ScatterPoint,
    Scorecard,
    SettingItem,
    TableRow,
    TelephonyRow,
    TelephonyView,
    TokenView,
    Tone,
    VadRow,
    VadView,
)
from vibench.picker import architecture as arch
from vibench.picker import enterprise_report as er
from vibench.picker.enterprise import REQUIREMENTS
from vibench.picker.service import SavedRun

#: Voice-to-voice budget drawn on the readiness chart. The picker budget is separate.
VOICE_BUDGET_MS = 300.0
#: Points past this added latency stay in the table so the 300 ms line stays readable.
LATENCY_CHART_MAX_MS = 600.0

_LEVELS = {"warn", "info", "ok"}
_CLOUD_OPTIONS = {"krisp", "krisp_api"}


class AssetLinks(Protocol):
    """URLs for audio and downloads. The presenter does not know live vs static hosting."""

    def audio(self, stem: str, option: str) -> str: ...

    def download(self, name: str) -> str: ...


def _text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key, "")
    return "" if value is None else str(value)


def _float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _level(value: object) -> Level:
    text = str(value)
    if text in _LEVELS:
        return text  # type: ignore[return-value]
    return "info"


def _group(row: Mapping[str, object]) -> Group:
    rank = _text(row, "rank").strip()
    if _text(row, "excluded_reason").strip() or not rank:
        return "excluded"
    if rank == "1":
        return "recommended"
    if _text(row, "option") == "raw":
        return "raw"
    label = _text(row, "label").lower()
    if _text(row, "option") in _CLOUD_OPTIONS or "api" in label or "cloud" in label:
        return "cloud"
    return "local"


def _placement(name: object) -> str:
    key = str(name)
    return str(PLACEMENT_SHORT.get(key, key))


def _rank(value: object) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _finding(raw: Mapping[str, object]) -> Finding:
    return Finding(
        level=_level(raw.get("level")),
        code=_text(raw, "code"),
        title=_text(raw, "title"),
        text=_text(raw, "text"),
    )


def _delta_parts(
    best: Mapping[str, object], raw: Mapping[str, object], key: str, suffix: str
) -> tuple[str, Tone]:
    if _text(best, "option") == "raw" or not _text(raw, key):
        return "baseline", "flat"
    left, right = _float(best.get(key)), _float(raw.get(key))
    shown = f"vs {_text(raw, key)}{suffix} raw"
    if left is None or right is None or left == right:
        return shown, "flat"
    if left < right:
        return f"↓ {shown}", "good"
    return f"↑ {shown}", "bad"


def _kpis(
    meta: Mapping[str, object], best: Mapping[str, object], raw: Mapping[str, object]
) -> list[Kpi]:
    wer_delta, wer_tone = _delta_parts(best, raw, "wer_pct", "%")
    fbi_delta, fbi_tone = _delta_parts(best, raw, "false_barge_ins_per_min", "")
    by_delta, by_tone = _delta_parts(best, raw, "bystander_per_min", "")
    budget = _float(meta.get("budget_ms"))
    latency = _float(best.get("latency_ms"))
    if budget and latency is not None:
        inside = latency <= budget
        latency_delta = f"{'Within' if inside else 'Over'} {budget:.0f} ms budget"
        latency_tone = "good" if inside else "bad"
    else:
        latency_delta, latency_tone = "No budget set", "flat"
    wer = _text(best, "wer_pct") or "n/a"
    fbi = _text(best, "false_barge_ins_per_min") or "n/a"
    bystander = _text(best, "bystander_per_min") or "n/a"
    added = _text(best, "latency_ms") or "n/a"
    return [
        Kpi(
            label="WER",
            value=wer,
            unit="%" if wer != "n/a" else "",
            delta=wer_delta,
            tone=wer_tone,
        ),
        Kpi(
            label="False barge-ins",
            value=fbi,
            unit="/ min" if fbi != "n/a" else "",
            delta=fbi_delta,
            tone=fbi_tone,
        ),
        Kpi(
            label="Bystander words",
            value=bystander,
            unit="/ min" if bystander != "n/a" else "",
            delta=by_delta,
            tone=by_tone,
        ),
        Kpi(
            label="Added latency",
            value=added,
            unit="ms" if added != "n/a" else "",
            delta=latency_delta,
            tone=latency_tone,
        ),
    ]


def _hero(meta: Mapping[str, object], best: Mapping[str, object] | None) -> Hero | None:
    if not best:
        return None
    plan = meta.get("plan") if isinstance(meta.get("plan"), dict) else {}
    isolation = plan.get("isolation") if isinstance(plan, dict) else {}
    meaning = ""
    if isinstance(isolation, dict):
        meaning = str(isolation.get("placement_meaning") or "")
    if not meaning:
        meaning = _placement(best.get("placement"))
    budget = _float(meta.get("budget_ms"))
    budget_text = f"{budget:.0f} ms" if budget else "none"
    tele = "on" if meta.get("telephony_check") else "off"
    files = meta.get("inputs")
    count = len(files) if isinstance(files, list) else 0
    return Hero(
        label=_text(best, "label"),
        placement_label=_placement(best.get("placement")),
        meaning=meaning,
        score=_float(best.get("score")),
        meta=(
            f"{count} files · {_text(meta, 'scenario') or 'any'} · "
            f"budget {budget_text} · 8 kHz check {tele}"
        ),
    )


def _point(row: Mapping[str, object]) -> ScatterPoint:
    latency = _float(row.get("latency_ms"))
    wer = _float(row.get("wer_pct"))
    bystander = _float(row.get("bystander_per_min"))
    barge = _float(row.get("false_barge_ins_per_min"))
    return ScatterPoint(
        id=f"{_text(row, 'option')}/{_text(row, 'placement')}",
        option=_text(row, "option"),
        label=_text(row, "label"),
        placement=_text(row, "placement"),
        placement_label=_placement(row.get("placement")),
        group=_group(row),
        wer_pct=wer,
        latency_ms=latency,
        bystander_per_min=bystander,
        false_barge_ins_per_min=barge,
        score=_float(row.get("score")),
        rank=_rank(row.get("rank")),
        excluded_reason=_text(row, "excluded_reason") or None,
        latency_chart=latency is not None and wer is not None and latency <= LATENCY_CHART_MAX_MS,
        quality_chart=bystander is not None and barge is not None,
    )


def _table_row(row: Mapping[str, object]) -> TableRow:
    return TableRow(
        rank=_text(row, "rank"),
        option=_text(row, "option"),
        label=_text(row, "label"),
        placement=_text(row, "placement"),
        placement_label=_placement(row.get("placement")),
        group=_group(row),
        score=_text(row, "score"),
        wer_pct=_text(row, "wer_pct"),
        bystander_per_min=_text(row, "bystander_per_min"),
        false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
        false_triggers_per_min=_text(row, "false_triggers_per_min"),
        miss_pct=_text(row, "miss_pct"),
        turn_delay_ms=_text(row, "turn_delay_ms"),
        short_turn_drop_pct=_text(row, "short_turn_drop_pct"),
        onset_loss_db=_text(row, "onset_loss_db"),
        halluc_per_min=_text(row, "halluc_per_min"),
        digital_silence_pct=_text(row, "digital_silence_pct"),
        rtf=_text(row, "rtf"),
        latency_ms=_text(row, "latency_ms"),
        excluded_reason=_text(row, "excluded_reason"),
    )


def _scorecards(enterprise: Mapping[str, object]) -> list[Scorecard]:
    recommended = enterprise.get("recommended")
    cards: list[Scorecard] = []
    raw_cards = enterprise.get("scorecards")
    if not isinstance(raw_cards, list):
        return cards
    for card in raw_cards:
        if not isinstance(card, dict):
            continue
        dims_raw = card.get("dims") if isinstance(card.get("dims"), dict) else {}
        dims: list[DimCell] = []
        for name in er.SCORE_DIMS:
            cell = dims_raw.get(name) if isinstance(dims_raw, dict) else None
            status = "not measured"
            note = ""
            if isinstance(cell, dict):
                status = str(cell.get("status") or status)
                note = str(cell.get("note") or "")
            dims.append(DimCell(name=name, status=status, note=note))
        cards.append(
            Scorecard(
                deployment=str(card.get("deployment") or ""),
                label=str(card.get("label") or ""),
                recommended=card.get("deployment") == recommended,
                overall=str(card.get("overall") or "not measured"),
                dims=dims,
            )
        )
    return cards


def _latency_bars(enterprise: Mapping[str, object]) -> list[LatencyBar]:
    rows = enterprise.get("latency")
    if not isinstance(rows, list):
        return []
    bars: list[LatencyBar] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        verdict = row.get("verdict")
        status = verdict.get("status") if isinstance(verdict, dict) else "not measured"
        bars.append(
            LatencyBar(
                label=str(row.get("label") or ""),
                algorithmic_ms=float(row.get("algorithmic_ms") or 0),
                compute_p95_ms=float(row.get("compute_p95_ms") or 0),
                network_p95_ms=float(row.get("network_p95_ms") or 0),
                total_p95_ms=float(row.get("total_p95_ms") or 0),
                verdict=str(status or "not measured"),
            )
        )
    return bars


def _latency_ready(enterprise: Mapping[str, object]) -> bool:
    rows = enterprise.get("latency")
    return isinstance(rows, list) and all(
        isinstance(row, dict) and isinstance(row.get("budget_share_pct"), dict) for row in rows
    )


def _latency_detail(enterprise: Mapping[str, object]) -> list[LatencyDetail]:
    if not _latency_ready(enterprise):
        return []
    return [
        LatencyDetail(
            label=row["label"],
            algorithmic_ms=row["algorithmic_ms"],
            compute_p95_ms=row["compute_p95_ms"],
            network_p95_ms=row["network_p95_ms"],
            total_p50_ms=row["total_p50_ms"],
            total_p95_ms=row["total_p95_ms"],
            share=row["share"],
            verdict=row["verdict"],
        )
        for row in er.latency_rows(dict(enterprise))
    ]


def _capacity(enterprise: Mapping[str, object]) -> list[CapacityRow]:
    rows = enterprise.get("capacity")
    if not isinstance(rows, list) or not all(
        isinstance(row, dict) and isinstance(row.get("volumes"), list) for row in rows
    ):
        return []
    return [
        CapacityRow(
            label=row["label"],
            rtf_p50=row["rtf_p50"],
            streams_per_core=row["streams_per_core"],
            minutes=row["minutes"],
            peak_streams=row["peak_streams"],
            cores=row["cores"],
            usd_per_month=row["usd_per_month"],
            basis=row["basis"],
        )
        for row in er.capacity_rows(dict(enterprise))
    ]


def _compliance_rows(enterprise: Mapping[str, object]) -> list[ComplianceRow]:
    raw_rows = enterprise.get("compliance")
    if not isinstance(raw_rows, list):
        return []
    columns = er.compliance_columns(dict(enterprise))
    out: list[ComplianceRow] = []
    for row in raw_rows:
        if not isinstance(row, dict):
            continue
        cells: list[ComplianceCell] = []
        values = row.get("cells") if isinstance(row.get("cells"), dict) else {}
        for name, title in columns[1:]:
            verdict = values.get(name) if isinstance(values, dict) else None
            if not isinstance(verdict, dict):
                continue
            cells.append(
                ComplianceCell(
                    name=name,
                    label=title,
                    status=str(verdict.get("status") or "not measured"),
                    note=str(verdict.get("note") or ""),
                )
            )
        out.append(ComplianceRow(label=str(row.get("label") or ""), cells=cells))
    return out


def _money(value: object) -> str:
    number = _float(value)
    if number is None:
        return ""
    return f"${number:,.2f}"


def _costs(meta: Mapping[str, object], best: Mapping[str, object] | None) -> CostView:
    hours = _float(meta.get("monthly_hours")) or 0.0
    raw_rows = meta.get("costs")
    costs = [row for row in raw_rows if isinstance(row, dict)] if isinstance(raw_rows, list) else []
    if hours <= 0 or not costs:
        return CostView(
            cards=[],
            rows=[],
            footnote=("Set monthly audio hours and run again to estimate CPU cores and API cost."),
        )
    label = _text(best, "label") if best else ""
    pick = next((row for row in costs if _text(row, "name") == label), None)
    if pick and _text(pick, "usd_per_month"):
        pick_value, pick_unit = _money(pick.get("usd_per_month")), "/ month"
    elif pick and _text(pick, "cores"):
        pick_value, pick_unit = _text(pick, "cores"), "vCPU at peak"
    else:
        pick_value, pick_unit = "n/a", ""
    local = [
        number
        for row in costs
        if _text(row, "kind") == "local"
        for number in (_float(row.get("cores")),)
        if number is not None and number > 0
    ]
    local_value = f"{min(local):.2f}-{max(local):.2f}" if local else "n/a"
    cards = [
        CostCard(
            label="Monthly audio",
            value=f"{hours:,.0f}",
            unit="hours",
            note="Peak factor x measured RTF",
        ),
        CostCard(label="Recommended option", value=pick_value, unit=pick_unit, note=label),
        CostCard(
            label="Local filters at peak",
            value=local_value,
            unit="vCPU",
            note="No per-hour fees",
        ),
    ]
    lines = [
        CostLine(
            name=_text(row, "name"),
            kind=_text(row, "kind"),
            rtf=_text(row, "rtf"),
            cores=_text(row, "cores"),
            usd_per_month=_money(row.get("usd_per_month")),
            note=_text(row, "note"),
        )
        for row in costs
    ]
    return CostView(
        cards=cards,
        rows=lines,
        footnote=(
            f"Estimates for {hours:,.0f} audio hours per month. Local options: CPU cores at peak "
            "= hours / 730 x peak factor x measured RTF on this machine. APIs: public list price "
            "x hours. Check current prices before deciding."
        ),
    )


def _architecture(run: SavedRun) -> ArchitectureView | None:
    plan = run.meta.get("plan")
    if not isinstance(plan, dict) or "isolation" not in plan:
        return None
    steps = [
        FlowStep(title=stage, receives=receives, emphasis=stage.startswith("Isolation"))
        for stage, receives in arch.flow(plan)
    ]
    settings = [SettingItem(label=label, value=value) for label, value in arch.settings(plan)]
    downloads = [
        path.name
        for path in run.downloads()
        if path.suffix.lower() in {".yaml", ".yml", ".json", ".py"}
    ]
    notes = plan.get("notes")
    return ArchitectureView(
        steps=steps,
        settings=settings,
        notes=[str(note) for note in notes] if isinstance(notes, list) else [],
        downloads=downloads,
    )


def _listen(run: SavedRun, links: AssetLinks, best_option: str | None) -> list[ListenFile]:
    audio = run.meta.get("audio")
    options = run.meta.get("options")
    diffs = run.meta.get("diffs")
    if not isinstance(audio, dict) or not isinstance(options, dict):
        return []
    diff_map = diffs if isinstance(diffs, dict) else {}
    names = sorted(
        (str(name) for name in options),
        key=lambda name: (name != "raw", name != best_option, list(options).index(name)),
    )
    files: list[ListenFile] = []
    for stem, by_option in audio.items():
        if not isinstance(by_option, dict):
            continue
        players: list[PlayerView] = []
        for name in names:
            recommended = name == best_option and name != "raw"
            role = "raw" if name == "raw" else "recommended" if recommended else "other"
            label = str(options.get(name, name))
            if recommended:
                label = f"{label} (recommended)"
            url = links.audio(str(stem), name) if name in by_option else None
            players.append(
                PlayerView(
                    option=name,
                    label=label,
                    url=url,
                    recommended=recommended,
                    role=role,
                )
            )
        views: list[DiffView] = []
        raw_views = diff_map.get(stem)
        if isinstance(raw_views, list):
            for view in raw_views:
                if not isinstance(view, dict):
                    continue
                tokens_raw = view.get("tokens")
                tokens = (
                    [
                        TokenView(tag=str(pair[0]), text=str(pair[1]))
                        for pair in tokens_raw
                        if isinstance(pair, (list, tuple)) and len(pair) == 2
                    ]
                    if isinstance(tokens_raw, list)
                    else []
                )
                raw_counts = view.get("counts")
                counts: Mapping[str, object] = raw_counts if isinstance(raw_counts, dict) else {}
                wrong = _count(counts, "wrong") + _count(counts, "extra")
                summary = (
                    f"{_count(counts, 'missing')} dropped, {wrong} wrong or extra, "
                    f"{_count(counts, 'bystander')} bystander, "
                    f"{_count(counts, 'hallucination')} in silence"
                )
                views.append(
                    DiffView(
                        label=str(view.get("label") or ""),
                        config_id=str(view.get("config_id") or ""),
                        summary=summary,
                        tokens=tokens,
                    )
                )
        files.append(ListenFile(stem=str(stem), file=f"{stem}.wav", players=players, diffs=views))
    return files


def _telephony(meta: Mapping[str, object], findings: list[Finding]) -> TelephonyView:
    tel = meta.get("telephony")
    advice = next((item for item in findings if item.code == "telephony"), None)
    if not isinstance(tel, dict):
        return TelephonyView(
            enabled=False,
            title="8 kHz telephony check is off",
            text=(
                "Turn on the 8 kHz check to see how each option behaves on a G.711 phone channel "
                "(300 to 3400 Hz, 8 kHz mu-law, then back to 16 kHz)."
            ),
            rows=[],
        )
    if advice is not None:
        title, text = advice.title, advice.text
    elif tel.get("bypass"):
        title, text = "Bypass on 8 kHz telephony", ""
    else:
        title, text = "8 kHz check", ""
    summary = tel.get("summary")
    rows: list[TelephonyRow] = []
    if isinstance(summary, list):
        for row in summary:
            if not isinstance(row, dict):
                continue
            rows.append(
                TelephonyRow(
                    rank=_text(row, "rank"),
                    label=_text(row, "label"),
                    placement_label=_placement(row.get("placement")),
                    score=_text(row, "score"),
                    wer_pct=_text(row, "wer_pct"),
                    false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
                    bystander_per_min=_text(row, "bystander_per_min"),
                    miss_pct=_text(row, "miss_pct"),
                    turn_delay_ms=_text(row, "turn_delay_ms"),
                )
            )
    return TelephonyView(enabled=True, title=title, text=text, rows=rows)


def _vad(meta: Mapping[str, object]) -> VadView:
    sweeps = meta.get("sweeps")
    rows: list[VadRow] = []
    if isinstance(sweeps, list):
        for row in sweeps:
            if not isinstance(row, dict):
                continue
            rows.append(
                VadRow(
                    label=_text(row, "label"),
                    threshold=_text(row, "threshold"),
                    miss_pct=_text(row, "miss_pct"),
                    false_barge_ins_per_min=_text(row, "false_barge_ins_per_min"),
                    cost=_text(row, "cost"),
                    configured=_text(row, "configured"),
                    best=_text(row, "best"),
                )
            )
    return VadView(
        intro=(
            "Isolation changes speech probabilities, so a threshold tuned on raw audio can be "
            "wrong on the isolated stream. Cost = missed speech % + 5 x false barge-ins per minute."
        ),
        rows=rows,
    )


def _count(counts: Mapping[str, object], key: str) -> int:
    value = counts.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]


def _krisp_results(run: SavedRun) -> KrispRun | None:
    options = run.meta.get("options")
    rows = [row for row in run.summary if row.get("option") in _CLOUD_OPTIONS]
    if not isinstance(options, dict) and not rows:
        return None
    label = (
        str((options or {}).get("krisp") or (options or {}).get("krisp_api") or "")
        if isinstance(options, dict)
        else ""
    )
    if not label and rows:
        label = _text(rows[0], "label")
    measured = any((_float(row.get("files_ok")) or 0) > 0 for row in rows)
    if label.startswith("Krisp API cache"):
        return KrispRun(mode="cache_only", measured=measured)
    if label.startswith("Krisp API"):
        return KrispRun(mode="api", measured=measured)
    if "published output" in label:
        return KrispRun(mode="published", measured=measured)
    if label or rows:
        return None
    return KrispRun(mode="not_included", measured=False)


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
