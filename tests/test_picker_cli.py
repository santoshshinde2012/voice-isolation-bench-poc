from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from test_picker_e2e import fake_engine, make_inputs
from vibench import cli
from vibench.datasets.user_folder import UserFolderDataset
from vibench.picker import factory


def _config(tmp_path: Path) -> Path:
    path = tmp_path / "cfg.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "paths": {"data_dir": str(tmp_path / "data"), "output_dir": str(tmp_path / "out")},
                "picker": {
                    "output_dir": str(tmp_path / "runs"),
                    "cache_dir": str(tmp_path / "cache"),
                },
            }
        )
    )
    return path


def test_cli_pick_prints_recommendation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    inputs = tmp_path / "in"
    make_inputs(inputs)
    monkeypatch.setattr(
        factory, "build_engine", lambda cfg, env=None: fake_engine(tmp_path, ("raw",))
    )
    monkeypatch.setattr(
        factory, "build_dataset", lambda cfg, folder, tr=None: UserFolderDataset(folder)
    )
    code = cli.main(
        ["pick", "--config", str(_config(tmp_path)), "--input", str(inputs), "--budget-ms", "50"]
    )
    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("Recommended: Raw, no isolation.")
    assert "Ranking:" in out and "Report:" in out
    assert len(list((tmp_path / "runs").glob("*/report.md"))) == 1


def test_cli_pick_requires_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["pick", "--config", str(_config(tmp_path))]) == 2
    assert "--input" in capsys.readouterr().err


def test_cli_pick_reports_bad_folder(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    code = cli.main(["pick", "--config", str(_config(tmp_path)), "--input", str(tmp_path / "nope")])
    assert code == 2
    assert "input folder not found" in capsys.readouterr().err
