import json
from pathlib import Path

from vibench.app import plots
from vibench.picker.service import SavedRun


def _run(tmp_path: Path, **meta: object) -> SavedRun:
    summary = [
        {
            "rank": "1",
            "option": "krisp",
            "label": "Krisp API (VIVA-tel)",
            "placement": "split",
            "score": "0.857",
            "wer_pct": "11.81",
            "latency_ms": "66",
            "false_barge_ins_per_min": "0.00",
            "bystander_per_min": "0.00",
        },
        {
            "rank": "2",
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "isolate_then_vad",
            "wer_pct": "14.39",
            "latency_ms": "41",
            "false_barge_ins_per_min": "1.76",
            "bystander_per_min": "1.76",
        },
        {
            "rank": "3",
            "option": "raw",
            "label": "Raw",
            "placement": "none",
            "wer_pct": "29.52",
            "latency_ms": "0",
            "false_barge_ins_per_min": "3.53",
            "bystander_per_min": "79.36",
        },
        {
            "rank": "",
            "option": "nr",
            "label": "nr",
            "placement": "split",
            "wer_pct": "12.9",
            "latency_ms": "2000",
            "false_barge_ins_per_min": "3.53",
            "bystander_per_min": "1.76",
            "excluded_reason": "over the latency budget",
        },
        {"rank": "4", "option": "x", "label": "X", "placement": "split", "wer_pct": "n/a"},
    ]
    base = {"budget_ms": 300.0}
    base.update(meta)
    (tmp_path / "run.json").write_text(json.dumps(base))
    return SavedRun(tmp_path, base, summary)


def test_point_groups() -> None:
    assert plots.point_group({"rank": "1", "label": "A"}) == "Recommended"
    assert plots.point_group({"rank": "2", "option": "raw"}) == "Raw (no isolation)"
    assert plots.point_group({"rank": "2", "label": "Krisp API"}) == "Cloud API"
    assert plots.point_group({"rank": "2", "label": "DFN"}) == "Local filter"
    assert plots.point_group({"rank": "", "label": "nr"}) == "Not ranked (over budget)"


def test_tradeoff_figure_has_legend_groups_budget_and_two_callouts(tmp_path: Path) -> None:
    fig = plots.tradeoff_figure(_run(tmp_path))
    assert fig is not None
    names = {t.name for t in fig.data if t.showlegend is not False}
    assert names == {
        "Recommended",
        "Local filter",
        "Raw (no isolation)",
        "Not ranked (over budget)",
    }
    texts = [a.text for a in fig.layout.annotations]
    assert "300 ms budget" in texts and "Raw" in texts
    assert any("Recommended: Krisp API" in t for t in texts)
    assert fig.layout.xaxis.type == "log" and fig.layout.xaxis.ticktext[0] == "0"
    assert all(t.mode == "markers" for t in fig.data)  # names only in legend and hover
    no_budget = plots.tradeoff_figure(_run(tmp_path, budget_ms=None))
    assert no_budget is not None and len(no_budget.layout.shapes) == 0
    empty = SavedRun(tmp_path, {}, [])
    assert plots.tradeoff_figure(empty) is None


def test_latency_figure_stacks_segments_with_budget_lines(tmp_path: Path) -> None:
    ent = {
        "latency": [
            {
                "label": "Cloud",
                "algorithmic_ms": 45,
                "compute_p95_ms": 0,
                "network_p95_ms": 286,
                "total_p95_ms": 331,
                "budget_share_pct": {"300": 110, "500": 66},
            },
            {
                "label": "Local",
                "algorithmic_ms": 20,
                "compute_p95_ms": 1.2,
                "network_p95_ms": 0,
                "total_p95_ms": 21,
                "budget_share_pct": {"300": 7, "500": 4},
            },
        ]
    }
    fig = plots.latency_figure(_run(tmp_path, enterprise=ent))
    assert fig is not None and fig.layout.barmode == "stack" and len(fig.data) == 3
    texts = [a.text for a in fig.layout.annotations]
    assert "300 ms budget" in texts and "500 ms budget" in texts and "<b>331 ms</b>" in texts
    assert plots.latency_figure(_run(tmp_path)) is None
