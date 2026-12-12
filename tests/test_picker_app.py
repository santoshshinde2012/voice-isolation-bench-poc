import json
from pathlib import Path

from vibench.app import views as ui
from vibench.picker.service import SavedRun


def saved(tmp_path: Path, **meta_over: object) -> SavedRun:
    meta = {
        "run_id": "r1",
        "scenario": "phone",
        "budget_ms": 100.0,
        "telephony_check": True,
        "monthly_hours": 500.0,
        "headline": "Recommended: DFN, split.",
        "reasons": ["because"],
        "caveats": ["small"],
        "advice": [
            {
                "level": "warn",
                "code": "telephony",
                "title": "Bypass on 8 kHz telephony",
                "text": "t",
            },
            {
                "level": "info",
                "code": "sample_size",
                "title": "Small sample (2 files)",
                "text": "s",
            },
            {"level": "ok", "code": "onset", "title": "Turn onsets intact", "text": "o"},
        ],
        "best": {
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "split",
            "score": "0.810",
            "wer_pct": "13.48",
            "false_barge_ins_per_min": "1.76",
            "bystander_per_min": "1.76",
            "latency_ms": "41",
        },
        "options": {"raw": "Raw", "rnnoise": "RNNoise", "deepfilternet": "DFN"},
        "inputs": [{"file": "a.wav"}, {"file": "b.wav"}],
        "audio": {"a": {"raw": "audio/a/raw.wav", "deepfilternet": "audio/a/deepfilternet.wav"}},
        "telephony": {"bypass": True, "summary": [{"rank": "1", "label": "Raw"}]},
        "sweeps": [{"label": "DFN", "threshold": "0.35"}],
        "costs": [{"name": "DFN", "cores": "1.2"}],
        "diffs": {
            "a": [
                {
                    "config_id": "raw/none",
                    "label": "Raw",
                    "tokens": [["ok", "hi"], ["bystander", "tv"]],
                    "counts": {"bystander": 1},
                }
            ]
        },
        "plan": {"isolation": {"placement_meaning": "split path meaning"}},
    }
    meta.update(meta_over)
    (tmp_path / "run.json").write_text(json.dumps(meta))
    summary = [
        {
            "rank": "1",
            "option": "deepfilternet",
            "label": "DFN",
            "placement": "split",
            "score": "0.810",
        },
        {
            "rank": "2",
            "option": "raw",
            "label": "Raw",
            "placement": "none",
            "wer_pct": "26.33",
            "false_barge_ins_per_min": "3.53",
            "bystander_per_min": "79.36",
        },
        {
            "rank": "",
            "option": "noisereduce",
            "label": "nr",
            "placement": "split",
            "excluded_reason": "over the latency budget",
        },
    ]
    return SavedRun(tmp_path, meta, summary)


def test_form_values_restore_saved_budget(tmp_path: Path) -> None:
    run = saved(tmp_path)
    assert ui.form_values(run) == (100.0, "phone", True, 500.0, [], "")
    none = saved(tmp_path, budget_ms=None, monthly_hours=None, telephony_check=None)
    assert ui.form_values(none) == (0.0, "phone", False, 0.0, [], "")


def test_winner_card_shows_numbers_raw_comparison_and_badges(tmp_path: Path) -> None:
    html = ui.winner_html(saved(tmp_path))
    assert "DFN" in html and "split path meaning" in html
    assert "13.48%" in html and "vs 26.33% raw" in html and "vs 3.53 raw" in html
    assert "vip-delta-good" in html and "Within 100 ms budget" in html and "0.810" in html
    assert "Bypass on 8 kHz telephony" in html and "Small sample" in html
    assert "Turn onsets intact" not in html  # ok findings live in the Findings tab
    assert "budget 100 ms" in html and "8 kHz check on" in html
    empty = ui.winner_html(saved(tmp_path, best=None, headline="No option could be ranked."))
    assert "No recommendation" in empty


def test_findings_tables_and_text(tmp_path: Path) -> None:
    run = saved(tmp_path)
    assert "Turn onsets intact" in ui.findings_html(run)
    assert len(ui.top_rows(run)) == 2  # unranked rows are left out of the compact table
    assert len(ui.table_rows(run)) == 3
    assert ui.telephony_rows(run)[0][0] == "1"
    assert "Bypass on 8 kHz" in ui.telephony_markdown(run)
    assert ui.sweep_rows(run)[0][1] == "0.35"
    assert ui.cost_rows(run)[0][3] == "1.2"
    assert "500 audio hours" in ui.cost_markdown(run)
    off = saved(tmp_path, telephony=None, monthly_hours=0)
    assert "was off" in ui.telephony_markdown(off) and "monthly audio hours" in ui.cost_markdown(
        off
    )


def test_diff_and_players(tmp_path: Path) -> None:
    run = saved(tmp_path)
    html = ui.diff_html(run, "a")
    assert "tv" in html and "1 bystander" in html
    assert ui.diff_html(run, None) == ""
    specs = ui.player_specs(run, "a")
    assert len(specs) == ui.MAX_PLAYERS
    assert specs[0][1] == "Raw" and specs[1][1] == "DFN (recommended)"
    assert specs[2] == (None, "RNNoise (not available)", True)
    assert specs[3] == (None, "", False)


def test_header_top_table_and_cost_cards(tmp_path: Path) -> None:
    run = saved(tmp_path)
    assert (
        "Voice Isolation Picker" in ui.header_html(None) and "vip-runchip" not in ui.header_html()
    )
    assert "Run r1" in ui.header_html(run) and "vip-runchip" in ui.header_html(run)
    top = ui.top_html(run)
    assert "vip-rank-1" in top and "Split path" in top and "nr" not in top
    assert ui.top_html(saved(tmp_path), n=0) == ""
    costs = [
        {"name": "DFN", "kind": "local", "rtf": "0.05", "cores": "0.33", "usd_per_month": ""},
        {"name": "Cloud", "kind": "api", "usd_per_month": "300.06", "note": "list price"},
    ]
    html = ui.cost_html(saved(tmp_path, costs=costs))
    assert "vip-strip" in html and "$300.06" in html and "0.33-0.33" in html
    assert "list price" in html and "500 audio hours" in html
    assert "vip-empty" in ui.cost_html(saved(tmp_path, monthly_hours=0))
    over = ui.winner_html(saved(tmp_path, budget_ms=10.0))
    assert "Over 10 ms budget" in over
    assert "No budget set" in ui.winner_html(saved(tmp_path, budget_ms=None))
