"""Pure aggregation of per-file results (no plotting, no I/O)."""

from __future__ import annotations

import pandas as pd

ERR_COLS = ("substitutions", "deletions", "insertions")


def corpus_wer(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Corpus-level WER: total errors divided by total reference words, per group."""
    work = df.copy()
    work["errors"] = work[list(ERR_COLS)].sum(axis=1)
    grouped = work.groupby(by, sort=False)[["errors", "ref_words"]].sum().reset_index()
    grouped["wer_pct"] = 100.0 * grouped["errors"] / grouped["ref_words"]
    return grouped


def bystander_rate(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Bystander words per minute of bystander-only (or noise-only) audio."""
    # Short non-target spans may all disappear after the boundary tolerance.
    # CsvSink has no measurement columns at all if no file supplied them.
    measures = ["bystander_words", "bystander_seconds"]
    work = df.reindex(columns=[*by, *measures]).dropna(subset=measures)
    work = work[work["bystander_seconds"] > 0]
    if work.empty:
        return pd.DataFrame(columns=[*by, *measures, "words_per_min"])
    grouped = work.groupby(by, sort=False)[["bystander_words", "bystander_seconds"]].sum()
    grouped = grouped.reset_index()
    grouped["words_per_min"] = 60.0 * grouped["bystander_words"] / grouped["bystander_seconds"]
    return grouped


def mean_of(df: pd.DataFrame, by: list[str], cols: list[str]) -> pd.DataFrame:
    present = [c for c in cols if c in df.columns]
    return df.groupby(by, sort=False)[present].mean().reset_index()


def turn_summary(df: pd.DataFrame, by: list[str], prefix: str = "vad_") -> pd.DataFrame:
    cols = {
        k: f"{prefix}{k}"
        for k in (
            "false_triggers",
            "false_barge_ins",
            "non_target_s",
            "target_s",
            "missed_target_s",
        )
    }
    work = df.dropna(subset=[cols["non_target_s"]])
    grouped = work.groupby(by, sort=False)[list(cols.values())].sum().reset_index()
    grouped["false_triggers_per_min"] = (
        60.0 * grouped[cols["false_triggers"]] / grouped[cols["non_target_s"]]
    )
    grouped["false_barge_ins_per_min"] = (
        60.0 * grouped[cols["false_barge_ins"]] / grouped[cols["non_target_s"]]
    )
    grouped["miss_pct"] = 100.0 * grouped[cols["missed_target_s"]] / grouped[cols["target_s"]]
    delay_col = f"{prefix}turn_start_delay_s"
    if delay_col in work.columns:
        delays = work.groupby(by, sort=False)[delay_col].mean().reset_index(drop=True)
        grouped["turn_start_delay_ms"] = 1000.0 * delays
    return grouped


def turn_and_text_summary(df: pd.DataFrame, by: list[str]) -> pd.DataFrame:
    """Turn-taking (per minute of non-target audio), corpus WER and bystander words per minute
    for per-file rows that carry unprefixed turn columns (order test, streaming check)."""
    turns = turn_summary(df, by, prefix="")
    wer = corpus_wer(df, by)[[*by, "wer_pct"]]
    bys = df.groupby(by, sort=False)[["bystander_words", "non_target_s"]].sum().reset_index()
    bys["bystander_per_min"] = 60.0 * bys["bystander_words"] / bys["non_target_s"]
    keep = [
        *by,
        "false_triggers_per_min",
        "false_barge_ins_per_min",
        "miss_pct",
        "turn_start_delay_ms",
    ]
    return turns[keep].merge(wer, on=by).merge(bys[[*by, "bystander_per_min"]], on=by)
