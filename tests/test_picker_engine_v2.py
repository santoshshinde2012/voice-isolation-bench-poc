import json
import math
from pathlib import Path

import pytest
import yaml

from picker_v2_fakes import engine, write_folder
from vibench.config import BenchConfig
from vibench.datasets.user_folder import InputError, UserFolderDataset
from vibench.picker.engine import PickRequest
from vibench.picker.report import write_run
from vibench.picker.service import PickerService, make_request
from vibench.picker_config import DemoPreset


@pytest.fixture(scope="module")
def run_and_folder(tmp_path_factory: pytest.TempPathFactory):  # type: ignore[no-untyped-def]
    tmp = tmp_path_factory.mktemp("pick")
    folder = write_folder(tmp / "in")
    eng, tr = engine(tmp)
    request = PickRequest(
        budget_ms=None, scenario="phone", telephony_check=True, monthly_hours=1000
    )
    run = eng.run(UserFolderDataset(folder), request)
    return run, write_run(run, tmp / "runs"), tr


def test_run_has_every_diagnostic(run_and_folder) -> None:  # type: ignore[no-untyped-def]
    run, _, _ = run_and_folder
    assert run.request.telephony_check and run.telephony is not None
    assert {m.option for m in run.telephony_measurements} >= {"raw", "half", "gate"}
    assert set(run.sweeps) == {"raw", "half", "gate"}
    assert all(s.points for s in run.sweeps.values())
    by = {(r.summary.option, r.summary.placement): r.summary for r in run.ranking.ranked}
    gate = by[("gate", "isolate_then_vad")]
    raw = by[("raw", "none")]
    assert gate.digital_silence_pct > 20.0 and raw.digital_silence_pct == 0.0
    assert raw.halluc_per_min == 0.0  # raw has a noise floor, so no 'thanks' words
    assert gate.halluc_per_min > 0.0  # digital silence makes the fake STT hallucinate
    assert by[("half", "split")].halluc_per_min == raw.halluc_per_min  # STT hears raw
    assert math.isfinite(raw.short_turn_drop_pct)
    assert math.isfinite(by[("half", "isolate_then_vad")].onset_loss_db)
    codes = {a.code for a in run.recommendation.advice}
    assert {"placement", "telephony", "sample_size", "unavailable"} <= codes
    assert run.plan is not None
    assert {c.name for c in run.costs} >= {"Raw", "Half", "Gate"}
    assert list(run.diffs) == ["call_0", "call_1"]
    assert run.diffs["call_0"][0].config_id == "raw/none"


def test_written_run_has_exports(run_and_folder) -> None:  # type: ignore[no-untyped-def]
    _run, folder, _ = run_and_folder
    for name in (
        "summary.csv",
        "per_file.csv",
        "telephony_summary.csv",
        "vad_sweep.csv",
        "costs.csv",
        "tradeoff.png",
        "pipeline.yaml",
        "pipeline.json",
        "pipeline_example.py",
        "report.md",
        "run.json",
    ):
        assert (folder / name).exists(), name
    meta = json.loads((folder / "run.json").read_text())
    assert meta["budget_ms"] is None and meta["telephony_check"] is True
    assert meta["monthly_hours"] == 1000 and meta["chart"] == "tradeoff.png"
    assert meta["advice"] and meta["diffs"]["call_0"][0]["tokens"]
    assert yaml.safe_load((folder / "pipeline.yaml").read_text())["pipeline"]["vad"]
    compile((folder / "pipeline_example.py").read_text(), "x.py", "exec")
    report = (folder / "report.md").read_text()
    for section in (
        "## Findings",
        "## 8 kHz telephony check",
        "## VAD threshold sweep",
        "## Cost at 1000",
        "## Recommended architecture",
        "## Enterprise readiness",
        "## Transcript diffs",
        "![Trade-off chart](tradeoff.png)",
    ):
        assert section in report
    assert "```" not in report  # the result analysis shows no source code
    assert meta["enterprise"]["scorecards"] and (folder / "enterprise.png").exists()


def test_telephony_off_skips_second_pass(tmp_path: Path) -> None:
    folder = write_folder(tmp_path / "in", n=1)
    eng, _tr = engine(tmp_path)
    run = eng.run(UserFolderDataset(folder), PickRequest())
    assert run.telephony is None and run.telephony_measurements == []
    assert run.costs == []


class _Factory:
    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.built: list[str] = []

    def demo(self, preset: DemoPreset) -> Path:
        self.built.append(preset.label)
        return write_folder(self.tmp / "demo", n=1)


def _service(tmp: Path) -> tuple[PickerService, _Factory]:
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp / "runs"
    eng, _ = engine(tmp)
    fac = _Factory(tmp)
    svc = PickerService(
        cfg,
        engine_factory=lambda: eng,
        dataset_factory=lambda folder, transcripts: UserFolderDataset(folder, None, transcripts),
        demo_factory=fac.demo,
    )
    return svc, fac


def test_service_preset_reload_and_export(tmp_path: Path) -> None:
    svc, fac = _service(tmp_path)
    run = svc.pick_preset("telephony")
    assert fac.built == ["Telephony check (8 kHz)"]
    assert run.meta["telephony_check"] is True and run.meta["scenario"] == "phone"
    assert run.budget_ms == 100.0
    again = svc.load(run.meta["run_id"])
    assert again.budget_ms == 100.0  # the saved budget survives a reload
    assert again.chart_path is not None and again.chart_path.exists()
    assert {p.name for p in again.downloads()} >= {"report.md", "pipeline.yaml"}
    y = svc.export_config(again, tmp_path / "out" / "p.yaml")
    assert "pipeline:" in y.read_text()
    j = svc.export_config(again, tmp_path / "out" / "p.json")
    assert json.loads(j.read_text())["pipeline"]["vad"]
    py = svc.export_config(again, tmp_path / "out" / "p.py")
    compile(py.read_text(), "p.py", "exec")
    with pytest.raises(InputError):
        svc.export_config(again, tmp_path / "out" / "p.txt")
    with pytest.raises(InputError):
        svc.pick_preset("nope")


def test_uploads_are_cleaned_up(tmp_path: Path) -> None:
    svc, _ = _service(tmp_path)
    folder = write_folder(tmp_path / "up", n=1)
    run = svc.pick_uploads(sorted(folder.iterdir()), make_request(None))
    assert run.meta["inputs"][0]["file"] == "call_0.wav"
    assert not any((tmp_path / "runs" / "_uploads").iterdir())


def test_duplicates_cannot_overwrite_staged_recordings(tmp_path: Path) -> None:
    svc, _ = _service(tmp_path)
    paths = [write_folder(tmp_path / name, n=1) / "call_0.wav" for name in ("a", "b")]
    with pytest.raises(InputError, match="More than one"):
        svc.pick_uploads(paths, make_request(None))
    assert not any((svc.runs_dir / "_uploads").iterdir())


def test_interrupted_run_stays_out_of_library(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    svc, _ = _service(tmp_path)
    folder = write_folder(tmp_path / "up", n=1)
    original = Path.write_text

    def interrupted(path: Path, data: str, *args, **kwargs):
        if path.name.startswith("run.json"):
            original(path, data[:10], *args, **kwargs)
            raise OSError("simulated disk full")
        return original(path, data, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", interrupted)
    with pytest.raises(OSError, match="disk full"):
        svc.pick_folder(folder, make_request(None))
    assert svc.list_runs() == []


def test_make_request_validates() -> None:
    r = make_request(0, "any", False, None)
    assert r.budget_ms is None and r.monthly_hours == 0.0
    assert make_request(80, "phone", True, 10).budget_ms == 80
    with pytest.raises(InputError):
        make_request(None, "moon")
    with pytest.raises(InputError):
        make_request(None, "any", False, -1)


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf])
def test_nonfinite_inputs_are_rejected(value: float) -> None:
    with pytest.raises(InputError, match="finite"):
        make_request(value)
    with pytest.raises(InputError, match="finite"):
        make_request(None, monthly_hours=value)


def test_invalid_network_rejected_before_scoring(tmp_path: Path) -> None:
    svc, _ = _service(tmp_path)
    with pytest.raises(InputError, match="unknown network profile"):
        svc.pick_folder(tmp_path / "absent", make_request(None, network="invalid"))


def test_no_shared_metric_keeps_measurements_without_a_recommendation(tmp_path: Path) -> None:
    eng, _ = engine(tmp_path)
    folder = write_folder(tmp_path / "in", n=1)
    (folder / "call_0.txt").unlink()
    (folder / "call_0.segments.json").unlink()
    eng.cfg.weights.rtf = 0  # only real references and labels can qualify
    run = eng.run(UserFolderDataset(folder), PickRequest(budget_ms=100, telephony_check=True))
    assert run.measurements and run.plan is None and run.ranking.best is None
    assert "No weighted metric" in run.recommendation.headline
    assert "budget" not in run.recommendation.headline
    assert all(item.code != "placement" for item in run.recommendation.advice)
    assert run.telephony is not None and not run.telephony.bypass
    assert run.enterprise is not None and run.enterprise.recommended is None
    saved = write_run(run, tmp_path / "runs")
    meta = json.loads((saved / "run.json").read_text())
    assert meta["best"] is None and not meta["exports"]
    assert not (saved / "pipeline.yaml").exists()


def test_cmd_pick_prints_and_exports(tmp_path: Path) -> None:
    import io

    from vibench.picker.cli import cmd_pick

    svc, _ = _service(tmp_path)
    folder = write_folder(tmp_path / "cli", n=1)
    out = io.StringIO()
    target = tmp_path / "cfg" / "pipeline.yaml"
    code = cmd_pick(
        svc,
        folder,
        None,
        "phone",
        None,
        out,
        telephony_check=True,
        monthly_hours=500,
        export_config=target,
    )
    text = out.getvalue()
    assert code == 0 and target.exists()
    assert "8 kHz telephony" in text and "Cost at 500" in text
    with pytest.raises(InputError):
        cmd_pick(svc, folder, None, "any", None, out, export_config=tmp_path / "x.txt")
