"""Report context and the formatters every section shares.

Section modules import this file. It does not import them.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from vibench.audio import load_audio, save_audio
from vibench.config import BenchConfig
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
