"""Main benchmark sections: controlled mixes, Krisp recordings, and speed."""

from __future__ import annotations

import math

import pandas as pd

from vibench.report import aggregate as agg
from vibench.report import charts
from vibench.report.charts import LABELS
from vibench.report.context import (
    SCENARIO_LABELS,
    ReportContext,
    _controlled_conditions,
    _fmt,
    _label,
    _records,
)


def section_controlled(ctx: ReportContext) -> list[str]:
    """Our LibriSpeech + MUSAN mixes."""
    cfg = ctx.cfg
    chart_dir = ctx.chart_dir
    summary_dir = ctx.summary_dir
    ctrl = ctx.ctrl
    lines: list[str] = []
    # controlled set
    if not ctrl.empty:
        conds, xlabels = _controlled_conditions(cfg)
        wer_c = agg.corpus_wer(ctrl, ["enhancer", "condition_group"]).rename(
            columns={"condition_group": "condition"}
        )
        wer_c.to_csv(summary_dir / "controlled_wer.csv", index=False)
        charts.lines_by_condition(
            wer_c,
            conds,
            "wer_pct",
            "Word error rate (%)",
            chart_dir / "controlled_wer.png",
            xlabels,
        )
        ref_m = agg.mean_of(
            ctrl,
            ["enhancer", "condition_group"],
            ["stoi", "si_sdr", "dnsmos_sig", "dnsmos_bak", "dnsmos_ovrl"],
        ).rename(columns={"condition_group": "condition"})
        ref_m.to_csv(summary_dir / "controlled_quality.csv", index=False)
        charts.lines_by_condition(
            ref_m, conds, "stoi", "STOI (0 to 1)", chart_dir / "controlled_stoi.png", xlabels
        )
        charts.lines_by_condition(
            ref_m, conds, "si_sdr", "SI-SDR (dB)", chart_dir / "controlled_si_sdr.png", xlabels
        )
        charts.lines_by_condition(
            ref_m,
            conds,
            "dnsmos_ovrl",
            "DNSMOS OVRL (1 to 5)",
            chart_dir / "controlled_dnsmos_ovrl.png",
            xlabels,
        )
        lines += [
            "## Controlled set (our mixes)",
            "",
            f"{ctrl['key'].str.split('__').str[0].nunique()} LibriSpeech utterances, "
            "each mixed with MUSAN background noise or a second LibriSpeech speaker.",
            "",
        ]
        for cond, label in zip(conds, xlabels, strict=True):
            parts = []
            for enh in cfg.enhancers:
                w = wer_c[(wer_c.enhancer == enh) & (wer_c.condition == cond)]
                q = ref_m[(ref_m.enhancer == enh) & (ref_m.condition == cond)]
                if w.empty:
                    continue
                parts.append(
                    f"{LABELS.get(enh, enh)}: WER {_fmt(float(w.wer_pct.iloc[0]))}%"
                    + (
                        f", STOI {_fmt(float(q.stoi.iloc[0]), 3)}, SI-SDR "
                        f"{_fmt(float(q.si_sdr.iloc[0]))} dB, OVRL "
                        f"{_fmt(float(q.dnsmos_ovrl.iloc[0]), 2)}"
                        if not q.empty
                        else ""
                    )
                )
            lines.append(f"- {label}: " + "; ".join(parts))
        lines.append("")
    return lines


def section_krisp(ctx: ReportContext) -> list[str]:
    """Krisp real recordings (subset)."""
    cfg = ctx.cfg
    chart_dir = ctx.chart_dir
    summary_dir = ctx.summary_dir
    krisp = ctx.krisp
    lines: list[str] = []
    # Krisp real recordings
    if not krisp.empty:
        wer_k = agg.corpus_wer(krisp, ["enhancer", "condition"])
        wer_all = agg.corpus_wer(krisp, ["enhancer"])
        wer_all["condition"] = "all"
        wer_k = pd.concat([wer_k, wer_all], ignore_index=True)
        wer_k.to_csv(summary_dir / "krisp_wer.csv", index=False)
        charts.grouped_bars(
            wer_k,
            "condition",
            "enhancer",
            "wer_pct",
            "Word error rate (%)",
            chart_dir / "krisp_wer.png",
            {**SCENARIO_LABELS, "all": "All"},
        )
        by = agg.bystander_rate(krisp, ["enhancer", "condition"])
        by.to_csv(summary_dir / "krisp_bystander_words.csv", index=False)
        if not by.empty:
            charts.grouped_bars(
                by,
                "condition",
                "enhancer",
                "words_per_min",
                "Words written per minute of bystander-only audio",
                chart_dir / "krisp_bystander_words.png",
                SCENARIO_LABELS,
            )
        dn = agg.mean_of(
            krisp, ["enhancer", "condition"], ["dnsmos_sig", "dnsmos_bak", "dnsmos_ovrl"]
        )
        dn.to_csv(summary_dir / "krisp_dnsmos.csv", index=False)
        if "dnsmos_ovrl" in dn:
            charts.grouped_bars(
                dn,
                "condition",
                "enhancer",
                "dnsmos_ovrl",
                "DNSMOS OVRL on target-speaker spans (1 to 5)",
                chart_dir / "krisp_dnsmos_ovrl.png",
                SCENARIO_LABELS,
            )
        turns = agg.turn_summary(krisp, ["enhancer", "condition"])
        turns.to_csv(summary_dir / "krisp_turns.csv", index=False)
        charts.grouped_bars(
            turns,
            "condition",
            "enhancer",
            "false_barge_ins_per_min",
            "False barge-ins per minute (agent speaking)",
            chart_dir / "krisp_false_barge_ins.png",
            SCENARIO_LABELS,
        )
        n_files = krisp["key"].nunique()
        per_scenario = ", ".join(
            f"{SCENARIO_LABELS.get(s, s)} {krisp[krisp.condition == s].key.nunique()}"
            for s in cfg.krisp.scenarios
        )
        lines += [
            "## Krisp real recordings (subset)",
            "",
            f"{n_files} recordings ({per_scenario}). Downloaded by the user under CC BY-NC 4.0; "
            "not included in this repo. 'Krisp VI 2.5 (published output)' is Krisp's own "
            "processed file for each recording. "
            + (
                "'Krisp API VIVA-tel (live)' is the same recording sent through the live Krisp "
                "Voice Isolation API from this machine. "
                if (krisp["enhancer"] == "krisp_api").any()
                else ""
            )
            + "Every arm is scored with the same tools.",
            "",
        ]
        if by.empty:
            lines += ["Bystander word rate is unavailable for these recordings.", ""]
        for scen in [*cfg.krisp.scenarios, "all"]:
            parts = []
            for enh in [*cfg.enhancers]:
                w = wer_k[(wer_k.enhancer == enh) & (wer_k.condition == scen)]
                if w.empty:
                    continue
                txt = f"{LABELS.get(enh, enh)} {_fmt(float(w.wer_pct.iloc[0]))}%"
                if scen != "all":
                    b = by[(by.enhancer == enh) & (by.condition == scen)]
                    t = turns[(turns.enhancer == enh) & (turns.condition == scen)]
                    d = dn[(dn.enhancer == enh) & (dn.condition == scen)]
                    details = []
                    if not b.empty:
                        details.append(
                            f"bystander words/min {_fmt(float(b.words_per_min.iloc[0]))}"
                        )
                    if not t.empty:
                        rate = float(t.false_barge_ins_per_min.iloc[0])
                        details.append(f"false barge-ins/min {_fmt(rate, 2)}")
                    if not d.empty and "dnsmos_ovrl" in d:
                        details.append(f"OVRL {_fmt(float(d.dnsmos_ovrl.iloc[0]), 2)}")
                    if details:
                        txt += f" ({', '.join(details)})"
                parts.append(txt)
            lines.append(
                f"- WER, {SCENARIO_LABELS.get(scen, 'All scenarios')}: " + "; ".join(parts)
            )
        lines.append("")
    return lines


def section_speed(ctx: ReportContext) -> list[str]:
    """Real-time factor and speed versus WER."""
    chart_dir = ctx.chart_dir
    summary_dir = ctx.summary_dir
    main = ctx.main
    krisp = ctx.krisp
    lines: list[str] = []
    # speed
    speed = main[main["enhancer"].isin(["rnnoise", "deepfilternet", "noisereduce"])]
    speed = speed.dropna(subset=["rtf"]).groupby("enhancer")["rtf"].median().reset_index()
    if not speed.empty:
        speed.to_csv(summary_dir / "speed.csv", index=False)
        charts.grouped_bars(
            speed.assign(group="CPU"),
            "group",
            "enhancer",
            "rtf",
            "Real-time factor (lower is faster)",
            chart_dir / "speed_rtf.png",
        )
        lines += [
            "## Speed",
            "",
            "Median real-time factor (processing time divided by audio "
            "length, whole file, single process, model load excluded):",
            "",
        ]
        lines += [f"- {_label(r['enhancer'])}: {_fmt(float(r['rtf']), 4)}" for r in _records(speed)]
        lines += [
            "",
            "Krisp's published outputs were not run here, so no speed is measured for them.",
            "",
        ]
        live = main[main["enhancer"] == "krisp_api"].dropna(subset=["rtf"])
        if not live.empty:
            audio_min = float(live.drop_duplicates("key")["duration_s"].sum()) / 60.0
            lines += [
                f"Krisp API (live): {live['key'].nunique()} files, {_fmt(audio_min)} minutes of "
                f"audio, median wall time / audio length {_fmt(float(live['rtf'].median()), 2)}. "
                "This is a network stream sent at real-time pace plus session setup (token, "
                "WebSocket, close), so it is not comparable with the CPU numbers above.",
                "",
            ]
        if not krisp.empty:
            wer_by = {
                str(r["enhancer"]): float(r["wer_pct"])
                for r in _records(agg.corpus_wer(krisp, ["enhancer"]))
            }
            raw = wer_by.get("raw", math.nan)
            sc = speed.copy()
            sc["wer_change"] = [wer_by.get(str(e), math.nan) - raw for e in sc["enhancer"]]
            charts.speed_quality_scatter(
                sc,
                "rtf",
                "wer_change",
                "Real-time factor",
                "WER change vs raw, real recordings (points)",
                chart_dir / "speed_vs_wer.png",
            )
    return lines
