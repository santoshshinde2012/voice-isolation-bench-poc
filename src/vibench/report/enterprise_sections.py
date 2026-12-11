"""Enterprise sections of ``outputs/report.md``: readiness (latency, capacity, compliance),
8 kHz narrowband telephony and the failover drill. Tables, charts and plain text only."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from vibench import netprobe
from vibench.narrowband import MODE_LABELS
from vibench.picker import enterprise as ent
from vibench.picker import enterprise_report as er
from vibench.picker_config import NetworkProfile
from vibench.report import aggregate as agg
from vibench.report import charts
from vibench.report import enterprise_charts as ec
from vibench.report.sections import ReportContext, _fmt, _label, _records

#: Benchmark enhancer name -> picker option name used by the deployment profiles.
OPTION_OF = {"krisp_api": "krisp"}
NARROWBAND_COLORS = {
    "wideband": "#475467",
    "codec": "#98A2B3",
    "codec_then_isolate": "#F04438",
    "isolate_then_codec": "#12B76A",
}
SCENARIO_SETS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("No compliance constraint", ()),
    ("HIPAA", ("hipaa",)),
    ("PCI-DSS", ("pci_dss",)),
    ("GDPR / EU data residency", ("gdpr_eu_residency",)),
    ("Air-gapped / zero audio egress", ("zero_egress",)),
)
LIVE_ONLY = (
    "Live SIP or PSTN trunks: jitter, packet loss and codec switching on real carriers.",
    "True acoustic echo and double-talk (agent audio leaking into the caller's microphone).",
    "The on-prem Krisp VIVA SDK binary on your own CPUs (needs an Enterprise license).",
    "Multi-accent and multilingual callers; this corpus is English only.",
    "Krisp server-side isolation on codec audio (needs new live API calls, kept at $0 here).",
)


def _quality(krisp: pd.DataFrame) -> dict[str, ent.Quality]:
    wer = {
        str(r["enhancer"]): float(r["wer_pct"])
        for r in _records(agg.corpus_wer(krisp, ["enhancer"]))
    }
    turns = {
        str(r["enhancer"]): float(r["false_barge_ins_per_min"])
        for r in _records(agg.turn_summary(krisp, ["enhancer"]))
    }
    bys = {
        str(r["enhancer"]): float(r["words_per_min"])
        for r in _records(agg.bystander_rate(krisp, ["enhancer"]))
    }
    return {
        OPTION_OF.get(e, e): ent.Quality(w, turns.get(e, math.nan), bys.get(e, math.nan))
        for e, w in wer.items()
    }


def _rtf(main: pd.DataFrame) -> dict[str, ent.RtfStats]:
    out = {}
    for enh, group in main.dropna(subset=["rtf"]).groupby("enhancer"):
        out[str(enh)] = ent.RtfStats.of([float(v) for v in group["rtf"]])
    return out


def _networks(ctx: ReportContext) -> dict[str, NetworkProfile]:
    nets = dict(ctx.cfg.picker.enterprise.networks)
    measured = netprobe.load_profile(ctx.res / "network_rtt.json")
    if measured is not None:
        nets[netprobe.MEASURED] = measured
    return nets


def _assessment(ctx: ReportContext, network: str, reqs: tuple[str, ...] = ()) -> dict[str, Any]:
    a = ent.assess(
        ctx.cfg.picker.enterprise,
        _rtf(ctx.main),
        _quality(ctx.krisp),
        requirements=reqs,
        network=network,
        networks=_networks(ctx),
        peak_factor=ctx.cfg.picker.cost.peak_factor,
    )
    return er.to_dict(a)


SHORT_NET = {
    netprobe.MEASURED: "measured RTT from this machine",
    "us_hosted": "agent in a US region",
    "india_to_us": "agent in India, API in the US",
}


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def section_enterprise(ctx: ReportContext) -> list[str]:
    if ctx.krisp.empty:
        return []
    nets = _networks(ctx)
    primary_net = netprobe.MEASURED if netprobe.MEASURED in nets else "us_hosted"
    d = _assessment(ctx, primary_net)
    # One latency row per network profile for the cloud API, so both sites are visible.
    extra = []
    for name in nets:
        if name == primary_net:
            continue
        other = _assessment(ctx, name)
        for row in other["latency"]:
            if row["deployment"] == "krisp_cloud_api":
                extra.append(
                    row
                    | {
                        "label": f"{row['label']}, {_lower_first(nets[name].label)}",
                        "chart_label": f"Krisp API (cloud), {SHORT_NET.get(name, name)}",
                    }
                )
    for row in d["latency"]:
        if row["deployment"] == "krisp_cloud_api":
            row["label"] = f"{row['label']}, {_lower_first(nets[primary_net].label)}"
            row["chart_label"] = f"Krisp API (cloud), {SHORT_NET.get(primary_net, primary_net)}"
    d["latency"] = [*d["latency"], *extra]
    lat_chart = ec.latency_budget_chart(d, ctx.chart_dir / "enterprise_latency_budget.png")
    ec.capacity_cost_chart(d, ctx.chart_dir / "enterprise_capacity_cost.png")
    ec.compliance_matrix_chart(d, ctx.chart_dir / "enterprise_compliance.png")
    pd.DataFrame(er.latency_rows(d)).to_csv(ctx.summary_dir / "enterprise_latency.csv", index=False)
    pd.DataFrame(er.capacity_rows(d)).to_csv(
        ctx.summary_dir / "enterprise_capacity.csv", index=False
    )
    pd.DataFrame(er.compliance_rows(d)).to_csv(
        ctx.summary_dir / "enterprise_compliance.csv", index=False
    )
    choices = []
    for title, reqs in SCENARIO_SETS:
        rec = _assessment(ctx, primary_net, reqs)
        choices.append({"need": title, "deploy": rec["recommendation"]})
    lines = [
        "## Enterprise readiness",
        "",
        "Quality comes from the real recordings above; real-time factors from this machine; the "
        "network round trip to the Krisp API was probed from this machine (TCP connect only, no "
        "audio). Prices are public list prices; CPU price and the US-hosted round trip are "
        "labelled planning inputs.",
        "",
        "![Latency budget](charts/enterprise_latency_budget.png)",
        "",
        "### Scorecard",
        "",
    ]
    lines += er.md_table(
        er.scorecard_rows(d),
        [("label", "Deployment"), *((x, x) for x in er.SCORE_DIMS), ("overall", "Overall")],
    )
    lines += ["", "### Latency budget (isolation stage only)", ""]
    lines += er.md_table(er.latency_rows(d), er.LATENCY_COLUMNS)
    lines += [
        "",
        "### Capacity and unit economics (estimate)",
        "",
        "![Capacity and cost](charts/enterprise_capacity_cost.png)",
        "",
    ]
    lines += er.md_table(er.capacity_rows(d), er.CAPACITY_COLUMNS)
    lines += [
        "",
        "### Compliance and data residency gate",
        "",
        "![Compliance gate](charts/enterprise_compliance.png)",
        "",
    ]
    lines += er.md_table(er.compliance_rows(d), er.compliance_columns(d))
    lines += ["", "### Which deployment for which requirement", ""]
    lines += er.md_table(choices, [("need", "Requirement"), ("deploy", "Recommended")])
    lines += ["", "### Assumptions and sources", ""]
    lines += [f"- {a}" for a in d["assumptions"]] + [f"- Source: {s}" for s in d["sources"]]
    lines.append("")
    return lines if lat_chart else []


def section_narrowband(ctx: ReportContext) -> list[str]:
    path = ctx.res / "narrowband.csv"
    if not path.exists():
        return []
    df = pd.read_csv(path)
    if df.empty:
        return []
    summary = agg.turn_and_text_summary(df, ["enhancer", "mode"])
    summary.to_csv(ctx.summary_dir / "narrowband.csv", index=False)
    charts.mode_bars(
        summary,
        [("wer_pct", "WER (%)"), ("false_barge_ins_per_min", "False barge-ins per minute")],
        ctx.chart_dir / "narrowband_check.png",
        MODE_LABELS,
        NARROWBAND_COLORS,
    )
    tel = ctx.cfg.picker.telephony
    lines = [
        "## 8 kHz narrowband telephony (PSTN / G.711)",
        "",
        f"{df['key'].nunique()} real wideband recordings (work and call-center) sent through a "
        f"simulated phone channel: {tel.low_hz:g} to {tel.high_hz:g} Hz band, "
        f"{tel.sample_rate / 1000:g} kHz, 8-bit mu-law, back to 16 kHz. Isolation runs either on "
        "the server after the codec (a voice agent behind a SIP trunk) or on the caller's device "
        "before the codec (a softphone with on-device isolation). The Krisp arm reuses its saved "
        "live output, so only its on-device arm is measured.",
        "",
        "![Narrowband check](charts/narrowband_check.png)",
        "",
    ]
    for r in _records(summary):
        lines.append(
            f"- {_label(r['enhancer'])}, {MODE_LABELS.get(str(r['mode']), r['mode'])}: WER "
            f"{_fmt(float(r['wer_pct']))}%, false barge-ins/min "
            f"{_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander words/min "
            f"{_fmt(float(r['bystander_per_min']))}"
        )
    lines += ["", "Still needs live enterprise testing:", "", *[f"- {x}" for x in LIVE_ONLY], ""]
    return lines


def section_resilience(ctx: ReportContext) -> list[str]:
    path = ctx.res / "resilience.csv"
    if not path.exists():
        return []
    df = pd.read_csv(path)
    if df.empty:
        return []
    summary = agg.turn_and_text_summary(df, ["arm"])
    summary.to_csv(ctx.summary_dir / "resilience.csv", index=False)
    fo = df[df["arm"] == "failover"]
    timeline_path = ctx.res / "resilience_timeline.csv"
    rc = ctx.cfg.enterprise_checks.resilience
    if timeline_path.exists() and not fo.empty:
        tl = pd.read_csv(timeline_path)
        first = str(fo.iloc[0]["key"])
        dur = float(fo.iloc[0]["duration_s"])
        windows = [(a * dur, b * dur) for a, b in rc.outages]
        ec.failover_timeline_chart(
            tl[tl["key"] == first], windows, ctx.chart_dir / "resilience_failover.png"
        )
    totals = {
        k: int(fo[k].sum())
        for k in (
            "frames_in",
            "frames_out",
            "dropped_frames",
            "calls",
            "fallbacks",
            "timeouts",
            "circuit_opens",
            "short_circuits",
        )
        if k in fo.columns
    }
    names = {
        "raw": "Raw (no isolation)",
        "primary_only": "Krisp API, no faults",
        "failover": "Krisp API with faults + failover",
    }
    lines = [
        "## Production reliability: failover drill",
        "",
        f"{len(fo)} real recordings streamed in {rc.frame_ms:g} ms frames through the circuit "
        f"breaker. The primary tier replays the saved live Krisp output and is forced to fail: "
        f"a hard outage over {int(rc.outages[0][0] * 100)} to {int(rc.outages[0][1] * 100)}% of "
        f"each call and a {rc.slow_ms:g} ms stall every {rc.slow_every} calls (timeout "
        f"{rc.timeout_ms:g} ms). The breaker opens after {rc.failure_threshold} failures in a row "
        f"and probes again after {rc.reset_after_s:g} s of call time. Fallback: "
        f"{_label(rc.fallback)} with {rc.context_ms:g} ms warm-up context, then raw passthrough.",
        "",
        "![Failover timeline](charts/resilience_failover.png)",
        "",
        f"- Frames in {totals.get('frames_in', 0)}, frames out {totals.get('frames_out', 0)}, "
        f"dropped {totals.get('dropped_frames', 0)}.",
        f"- Calls {totals.get('calls', 0)}, served by a fallback {totals.get('fallbacks', 0)}, "
        f"timeouts {totals.get('timeouts', 0)}, circuit opens {totals.get('circuit_opens', 0)}, "
        f"calls that skipped the dead tier {totals.get('short_circuits', 0)}.",
        f"- Per-frame latency through the wrapper: p95 {_fmt(float(fo['p95_ms'].max()), 1)} ms "
        "(worst file).",
        "",
    ]
    for r in _records(summary):
        lines.append(
            f"- {names.get(str(r['arm']), r['arm'])}: WER {_fmt(float(r['wer_pct']))}%, false "
            f"barge-ins/min {_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander words/min "
            f"{_fmt(float(r['bystander_per_min']))}"
        )
    lines.append("")
    return lines
