"""``vibench pick`` and ``vibench app`` command handlers."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TextIO

from vibench.config import BenchConfig
from vibench.datasets.user_folder import InputError
from vibench.picker.service import PickerService, SavedRun, make_request

LEVEL_MARK = {"warn": "!", "info": "i", "ok": "+"}


def with_measured_network(cfg: BenchConfig) -> BenchConfig:
    """Add the round trip probed by ``vibench enterprise`` as the "measured" network profile."""
    from vibench import netprobe

    measured = netprobe.load_profile(cfg.paths.output_dir / "results" / "network_rtt.json")
    if measured is not None:
        cfg.picker.enterprise.networks[netprobe.MEASURED] = measured
    return cfg


def make_service(cfg: BenchConfig) -> PickerService:
    from vibench.picker import factory

    return factory.build_service(with_measured_network(cfg))


def _load_transcripts(path: Path | None) -> dict[str, str]:
    if path is None:
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise InputError(f"cannot read transcripts file {path}: {exc}") from None
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        raise InputError("transcripts file must be a JSON object of file name -> text")
    return {str(k): v for k, v in data.items()}


def print_run(run: SavedRun, out: TextIO) -> None:
    meta = run.meta
    out.write(f"{meta['headline']}\n")
    for reason in meta.get("reasons", []):
        out.write(f"  - {reason}\n")
    advice = meta.get("advice", [])
    if advice:
        out.write("\nFindings:\n")
        for a in advice:
            out.write(f"  [{LEVEL_MARK.get(a['level'], '?')}] {a['title']}: {a['text']}\n")
    out.write("\nRanking:\n")
    for row in run.summary:
        tag = f"#{row['rank']}" if row["rank"] else "--"
        extra = f"  ({row['excluded_reason']})" if row["excluded_reason"] else ""
        out.write(f"  {tag:>4} {row['label']} / {row['placement']}  score {row['score']}{extra}\n")
    tel = meta.get("telephony")
    if tel:
        advice = next((a for a in meta.get("advice", []) if a["code"] == "telephony"), None)
        verdict = advice["title"] if advice else ("bypass" if tel["bypass"] else "see ranking")
        out.write(f"\n8 kHz telephony check: {verdict}\n")
        for row in tel["summary"][:5]:
            if row["rank"]:
                out.write(
                    f"  #{row['rank']} {row['label']} / {row['placement']}  "
                    f"WER {row['wer_pct'] or 'n/a'}%  score {row['score']}\n"
                )
    costs = meta.get("costs", [])
    if costs:
        out.write(f"\nCost at {meta['monthly_hours']:g} audio hours per month (estimates):\n")
        for c in costs:
            parts = []
            if c["cores"]:
                parts.append(f"{c['cores']} CPU cores at peak")
            if c["usd_per_month"]:
                parts.append(f"${c['usd_per_month']}/month")
            out.write(f"  {c['name']}: {', '.join(parts) or 'n/a'}  ({c['note']})\n")
    ent = meta.get("enterprise")
    if ent:
        out.write(f"\nEnterprise readiness: {ent['recommendation']}\n")
        for c in ent.get("scorecards", []):
            dims = ", ".join(f"{k} {v['status']}" for k, v in c["dims"].items())
            out.write(f"  {c['label']}: {c['overall']} ({dims})\n")
    out.write(f"\nReport: {run.report_path}\n")


def cmd_pick(
    service: PickerService,
    input_dir: Path,
    budget_ms: float | None,
    scenario: str,
    transcripts: Path | None,
    out: TextIO | None = None,
    *,
    telephony_check: bool = False,
    monthly_hours: float | None = None,
    export_config: Path | None = None,
    compliance: list[str] | None = None,
    network: str = "",
) -> int:
    if export_config is not None and export_config.suffix.lower() not in (
        ".yaml",
        ".yml",
        ".json",
        ".py",
    ):
        raise InputError("--export-config must end in .yaml, .yml, .json or .py")
    out = out if out is not None else sys.stdout
    request = make_request(
        budget_ms, scenario, telephony_check, monthly_hours, compliance or [], network
    )
    run = service.pick_folder(input_dir, request, transcripts=_load_transcripts(transcripts))
    print_run(run, out)
    if export_config is not None:
        path = service.export_config(run, export_config)
        out.write(f"Pipeline config: {path}\n")
    return 0


def cmd_app(service: PickerService, host: str, port: int) -> int:
    from vibench.app.gradio_app import launch

    launch(service, host, port)
    return 0
