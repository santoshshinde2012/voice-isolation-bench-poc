"""Setup, near-silence probe, and the files-and-limits close of the report."""

from __future__ import annotations

import json

import pandas as pd

from vibench.report import charts
from vibench.report.context import ReportContext, _label, _records, _write_samples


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
