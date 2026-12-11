"""Report sections. Each section is a function of the loaded results that writes its own
summary CSVs and charts and returns its Markdown lines; ``build.py`` only runs the list."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from vibench.audio import load_audio, save_audio
from vibench.config import BenchConfig
from vibench.report import aggregate as agg
from vibench.report import charts
from vibench.report.charts import LABELS

SCENARIO_LABELS = {"work": "Work", "call_center": "Call center", "phone_calls": "Phone calls"}


def _records(df: pd.DataFrame) -> list[dict[str, Any]]:
    return [{str(k): v for k, v in row.items()} for row in df.to_dict(orient="records")]


def _label(name: object) -> str:
    return LABELS.get(str(name), str(name))


def _fmt(value: float, digits: int = 1) -> str:
    return (
        "n/a"
        if value is None or (isinstance(value, float) and math.isnan(value))
        else f"{value:.{digits}f}"
    )


def _controlled_conditions(cfg: BenchConfig) -> tuple[list[str], list[str]]:
    conds: list[str] = []
    labels: list[str] = []
    for snr in cfg.controlled.noise_snrs_db:
        conds.append(f"snr{snr:g}")
        labels.append(f"Noise {snr:g} dB")
    for sir in cfg.controlled.interferer_sirs_db:
        conds.append(f"voice_sir{sir:g}")
        labels.append(f"Voice {sir:g} dB")
    return conds, labels


def _write_samples(cfg: BenchConfig, main: pd.DataFrame) -> list[Path]:
    """Short samples from OUR controlled mixes only (never Krisp audio)."""
    ctrl = main[main["dataset"] == "controlled"]
    if ctrl.empty:
        return []
    picks: list[str] = []
    for pattern in ("voice_sir0", "noise_ambient1_snr0", "noise_ambient2_snr5", "voice_sir5"):
        keys = sorted(set(ctrl[ctrl["condition"] == pattern]["key"]))
        if keys:
            picks.append(keys[0])
    picks = picks[: cfg.controlled.sample_audio_count]
    out_dir = cfg.paths.output_dir / "audio"
    written: list[Path] = []
    mix_dir = cfg.paths.data_dir / "controlled" / "mixes"
    seconds = int(6 * cfg.sample_rate)
    for key in picks:
        base = key.replace("/", "__")
        sources = {
            "input": mix_dir / f"{key}.wav",
            "clean": mix_dir / f"{key.split('__')[0]}__clean.wav",
        }
        for enh in cfg.enhancers:
            sources[enh] = cfg.paths.data_dir / "cache" / "enhanced" / enh / f"{base}.wav"
        for name, src in sources.items():
            if src.exists():
                dest = out_dir / f"{base}__{name}.wav"
                save_audio(dest, load_audio(src, cfg.sample_rate)[:seconds], cfg.sample_rate)
                written.append(dest)
    return written


@dataclass(frozen=True)
class ReportContext:
    cfg: BenchConfig
    res: Path
    chart_dir: Path
    summary_dir: Path
    main: pd.DataFrame
    ctrl: pd.DataFrame
    krisp: pd.DataFrame


Section = Callable[[ReportContext], list[str]]


def section_setup(ctx: ReportContext) -> list[str]:
    """Machine, packages and settings."""
    cfg = ctx.cfg
    res = ctx.res
    lines: list[str] = []
    info_path = res / "run_info.json"
    if info_path.exists():
        info = json.loads(info_path.read_text())
        lines += [
            "## Setup",
            "",
            f"- Machine: {info.get('platform')} ({info.get('machine')})",
            f"- Python {info.get('python')}; packages: "
            + ", ".join(f"{k} {v}" for k, v in info.get("packages", {}).items()),
            f"- Speech-to-text: faster-whisper `{cfg.transcriber.model_size}`, CPU, "
            f"{cfg.transcriber.compute_type}, beam size {cfg.transcriber.beam_size}, "
            "no VAD filter (unless stated)",
            f"- VAD: Silero, threshold {cfg.vad.threshold}, min silence "
            f"{cfg.vad.min_silence_s}s; barge-in needs {cfg.barge_in.min_interrupt_s}s of "
            "speech",
            f"- Seed {cfg.seed}",
            "",
        ]
    return lines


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
                    if not b.empty:
                        txt += f" (bystander words/min {_fmt(float(b.words_per_min.iloc[0]))}"
                        if not t.empty:
                            txt += (
                                ", false barge-ins/min "
                                f"{_fmt(float(t.false_barge_ins_per_min.iloc[0]), 2)}"
                            )
                        if not d.empty:
                            txt += f", OVRL {_fmt(float(d.dnsmos_ovrl.iloc[0]), 2)}"
                        txt += ")"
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


ORDER_NAMES = {
    "none": "no isolation",
    "isolate_then_vad": "isolate then VAD",
    "vad_then_isolate": "VAD then isolate",
    "split": "split path",
}


ORDER_BAR_LABELS = {
    "none": "No isolation",
    "isolate_then_vad": "Isolate, then VAD",
    "vad_then_isolate": "VAD, then isolate",
    "split": "Split path",
}


def _order_line(r: dict[str, Any]) -> str:
    return (
        f"{_label(r['enhancer'])}, {ORDER_NAMES.get(str(r['order']), r['order'])}: WER "
        f"{_fmt(float(r['wer_pct']))}%, false barge-ins/min "
        f"{_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander words/min "
        f"{_fmt(float(r['bystander_per_min']))}, missed target speech "
        f"{_fmt(float(r['miss_pct']))}%, turn-start delay "
        f"{_fmt(float(r['turn_start_delay_ms']), 0)} ms"
    )


def complete_files(df: pd.DataFrame, arm_cols: list[str]) -> pd.DataFrame:
    """Keep only files that have a row for every arm, so pooled numbers compare like with
    like even while a resumable run is still filling in."""
    arms = df[arm_cols].drop_duplicates().shape[0]
    per_file = df.groupby("key")[arm_cols].apply(lambda g: g.drop_duplicates().shape[0])
    return df[df["key"].isin(per_file[per_file == arms].index)]


def _sorted_arms(df: pd.DataFrame, cfg: BenchConfig, second: str, order: list[str]) -> pd.DataFrame:
    enh_rank = {e: i for i, e in enumerate(["raw", *cfg.enhancers])}
    sub_rank = {o: i for i, o in enumerate(order)}
    key = df["enhancer"].map(lambda e: enh_rank.get(str(e), 99)) * 100 + df[second].map(
        lambda o: sub_rank.get(str(o), 99)
    )
    return df.assign(_k=key).sort_values("_k").drop(columns="_k")


def section_order(ctx: ReportContext) -> list[str]:
    """Placement test: where the isolator sits (including the split path) on real audio."""
    path = ctx.res / "order_test.csv"
    if not path.exists():
        return []
    od = complete_files(pd.read_csv(path), ["enhancer", "order"])
    if od.empty:
        return []
    pooled = _sorted_arms(
        agg.turn_and_text_summary(od, ["enhancer", "order"]), ctx.cfg, "order", list(ORDER_NAMES)
    )
    pooled.to_csv(ctx.summary_dir / "order_test.csv", index=False)
    by_scen = _sorted_arms(
        agg.turn_and_text_summary(od, ["scenario", "enhancer", "order"]),
        ctx.cfg,
        "order",
        list(ORDER_NAMES),
    )
    by_scen.to_csv(ctx.summary_dir / "order_test_by_scenario.csv", index=False)
    charts.grouped_bars(
        pooled.assign(series=pooled["enhancer"]).rename(columns={"order": "grp"}),
        "grp",
        "series",
        "false_triggers_per_min",
        "VAD false triggers per minute",
        ctx.chart_dir / "order_test_false_triggers.png",
        ORDER_BAR_LABELS,
    )
    panels = [("All scenarios", pooled)]
    phone = by_scen[by_scen["scenario"] == "phone_calls"]
    if not phone.empty:
        panels.append(("Phone calls", phone))
    charts.placement_tradeoff(
        panels, "false_barge_ins_per_min", "wer_pct", ctx.chart_dir / "placement_tradeoff.png"
    )
    per_scenario = ", ".join(
        f"{SCENARIO_LABELS.get(str(k), k)} {v}"
        for k, v in od.groupby("scenario")["key"].nunique().items()
    )
    lines = [
        "## Placement test: where should the isolator sit?",
        "",
        f"{od['key'].nunique()} real recordings ({per_scenario}). Speech-to-text hears the "
        "audio gated by the VAD. Four placements:",
        "",
        "- no isolation: VAD and STT hear raw audio (the baseline)",
        "- isolate then VAD: VAD and STT hear isolated audio",
        "- VAD then isolate: VAD hears raw audio, STT hears isolated audio",
        "- split path: VAD hears isolated audio, STT hears raw audio",
        "",
        "Every isolated stream comes from the cache, so the split path cost no extra API time.",
        "",
        "All scenarios:",
        "",
    ]
    lines += [f"- {_order_line(r)}" for r in _records(pooled)]
    for scen in [s for s in ctx.cfg.krisp.scenarios if s in set(by_scen["scenario"])]:
        sub = by_scen[by_scen["scenario"] == scen]
        lines += ["", f"{SCENARIO_LABELS.get(scen, scen)}:", ""]
        lines += [f"- {_order_line(r)}" for r in _records(sub)]
    lines.append("")
    return lines


STREAM_MODE_NAMES = {
    "whole_file": "whole file",
    "chunked": "chunked, state restarts",
    "chunked_context": "chunked with warm-up context",
    "native_stream": "native stream",
}


def section_streaming(ctx: ReportContext) -> list[str]:
    """Whole file versus chunk-by-chunk processing."""
    path = ctx.res / "streaming.csv"
    if not path.exists():
        return []
    sd = complete_files(pd.read_csv(path), ["enhancer", "mode"])
    if sd.empty:
        return []
    summary = agg.turn_and_text_summary(sd, ["enhancer", "mode"])
    ratio = sd.groupby(["enhancer", "mode"], sort=False)["boundary_ratio"].mean().reset_index()
    summary = _sorted_arms(
        summary.merge(ratio, on=["enhancer", "mode"]), ctx.cfg, "mode", list(STREAM_MODE_NAMES)
    )
    summary.to_csv(ctx.summary_dir / "streaming.csv", index=False)
    sc = ctx.cfg.streaming_check
    names = {
        **charts.MODE_NAMES,
        "chunked": f"{sc.chunk_ms:g} ms chunks, state restarts",
        "chunked_context": f"{sc.chunk_ms:g} ms chunks + {sc.context_ms / 1000:g} s context",
        "native_stream": f"native stream ({sc.native_frame_ms:g} ms frames)",
    }
    charts.mode_bars(
        summary,
        [("wer_pct", "WER (%)"), ("boundary_ratio", "Edge jump vs neighbors (1 = invisible)")],
        ctx.chart_dir / "streaming_check.png",
        names,
    )
    lines = [
        "## Streaming check: whole file versus chunk by chunk",
        "",
        f"{sd['key'].nunique()} real recordings. Offline numbers can hide what happens when a "
        f"framework feeds a denoiser {sc.chunk_ms:g} ms at a time and the model's state restarts "
        f"at every chunk. The fix, feeding {sc.context_ms / 1000:g} s of past audio before each "
        "chunk and keeping only the new part, is measured too. Edge jump compares the "
        "sample-to-sample jump at chunk edges with the jumps within 1 ms of them (about 1 means "
        "no clicks). The live Krisp API already streams in 30 ms frames with server-side state, "
        "so its cached output is its streaming result (no extra API time).",
        "",
    ]
    for r in _records(summary):
        lines.append(
            f"- {_label(r['enhancer'])}, {STREAM_MODE_NAMES.get(str(r['mode']), r['mode'])}: "
            f"WER {_fmt(float(r['wer_pct']))}%, edge jump {_fmt(float(r['boundary_ratio']), 2)}, "
            f"false barge-ins/min {_fmt(float(r['false_barge_ins_per_min']), 2)}, bystander "
            f"words/min {_fmt(float(r['bystander_per_min']))}"
        )
    lines.append("")
    return lines


def section_near_silence(ctx: ReportContext) -> list[str]:
    """Whisper on near-silence."""
    cfg = ctx.cfg
    res = ctx.res
    chart_dir = ctx.chart_dir
    summary_dir = ctx.summary_dir
    lines: list[str] = []
    # near silence
    ns_path = res / "near_silence.csv"
    if ns_path.exists():
        ns = pd.read_csv(ns_path)
        ns.to_csv(summary_dir / "near_silence.csv", index=False)
        nsp = ns[~ns["vad_filter"]]
        charts.grouped_bars(
            nsp,
            "input",
            "enhancer",
            "words",
            "Words Whisper wrote (truth: none)",
            chart_dir / "near_silence_words.png",
        )
        lines += [
            "## Whisper on near-silence",
            "",
            f"Each input is {cfg.near_silence.synthetic_seconds:g} seconds with no speech. "
            "Any word is invented.",
            "",
        ]
        for r in _records(ns):
            text = r["text"] if isinstance(r["text"], str) else ""
            lines.append(
                f"- {r['input']}, {_label(r['enhancer'])}, vad_filter="
                f"{r['vad_filter']}: {int(r['words'])} words"
                + (f' ("{text[:80]}")' if text else "")
            )
        lines.append("")
    return lines


def section_files_and_limits(ctx: ReportContext) -> list[str]:
    """Output files and limits."""
    cfg = ctx.cfg
    main = ctx.main
    lines: list[str] = []
    samples = _write_samples(cfg, main)
    lines += [
        "## Files",
        "",
        "- Per-file results: `outputs/results/*.csv`",
        "- Summaries: `outputs/summary/*.csv`",
        "- Charts: `outputs/charts/*.png`",
        f"- Audio samples (our mixes only, not committed): {len(samples)} files in "
        "`outputs/audio/`",
        "",
        "## Limits",
        "",
        "- Small subset; differences of a point or two of WER may be noise.",
        "- One speech-to-text model (faster-whisper base.en). Absolute WER is not "
        "comparable with other published numbers that use other engines or text "
        "normalizers; compare options within this report.",
        "- DNSMOS here is Microsoft's DNSMOS P.835, not other MOS predictors.",
        "- Real-time factor is whole-file, offline processing on one laptop, not "
        "streaming latency.",
        "- The live Krisp API arm depends on the network path from this machine, the model "
        "the API serves on the day of the run, and the account's session limits.",
        "- The VAD simulator treats every non-target stretch as time when the agent is speaking.",
        "- The split path is scored offline on time-aligned streams. In a live pipeline the "
        "isolated stream can lag the raw one by the isolator's frame delay, so the VAD decision "
        "can arrive a few tens of milliseconds late.",
        "- The streaming check restarts each local model per chunk by running it on the chunk "
        "alone. Real streaming builds that carry model state across frames sit between the "
        "chunked and whole-file numbers.",
        "",
    ]
    return lines
