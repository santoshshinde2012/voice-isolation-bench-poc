"""End to end: real enhancers, real files on disk, real report; fake STT and VAD for speed.

Set VIBENCH_E2E=1 to also run the picker with the real Whisper and Silero models on local
controlled mixes (needs `vibench prepare` first).
"""

from __future__ import annotations

import csv
import json
import os
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

from picker_fakes import EnergyTranscriber, EnergyVAD, speech_like
from vibench.config import BargeInConfig, BenchConfig, VADConfig
from vibench.datasets.user_folder import UserFolderDataset
from vibench.enhancers.base import ENHANCERS
from vibench.factory import load_plugins
from vibench.metrics.base import METRICS
from vibench.picker.engine import PickerComponents, PickerEngine, PickRequest
from vibench.picker.models import OptionSpec
from vibench.picker.report import write_run
from vibench.picker.service import PickerService, make_request
from vibench.picker_config import PickerConfig

SR = 16000


def make_inputs(folder: Path) -> None:
    """Three short files: target speech, then a quieter bystander-only stretch, plus noise."""
    folder.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(3)
    for i in range(3):
        target = speech_like(2.0, seed=i)
        bystander = 0.35 * speech_like(1.0, seed=10 + i)
        audio = np.concatenate([target, bystander, target[: SR // 2]])
        audio = audio + 0.003 * rng.standard_normal(len(audio)).astype(np.float32)
        sf.write(folder / f"call{i}.wav", audio, SR)
        (folder / f"call{i}.txt").write_text(" ".join(["speech"] * 5))
        (folder / f"call{i}.segments.json").write_text(
            json.dumps(
                [
                    {"start": 0.0, "end": 2.0, "label": "primary"},
                    {"start": 2.0, "end": 3.0, "label": "secondary"},
                    {"start": 3.0, "end": 3.5, "label": "primary"},
                ]
            )
        )


def fake_engine(tmp_path: Path, option_names: tuple[str, ...]) -> PickerEngine:
    load_plugins()
    labels = {"raw": "Raw", "noisereduce": "noisereduce", "rnnoise": "RNNoise"}
    options = [OptionSpec(n, labels[n], ENHANCERS.create(n), n) for n in option_names]
    options.append(
        OptionSpec(
            "krisp",
            "Krisp VI 2.5 (published output)",
            ENHANCERS.create("krisp_reference"),
            "krisp_reference",
            unavailable_reason="needs API key (set KRISP_API_KEY)",
        )
    )
    comps = PickerComponents(
        transcriber=EnergyTranscriber(),
        vad=EnergyVAD(),
        options=options,
        wer_metric=METRICS.create("wer"),
        bystander_metric=METRICS.create("bystander_words", tolerance_s=0.1),
        vad_cfg=VADConfig(threshold=0.5, min_silence_s=0.1, min_speech_s=0.05, speech_pad_s=0.0),
        barge_in=BargeInConfig(min_interrupt_s=0.3, boundary_tolerance_s=0.1),
    )
    pc = PickerConfig(output_dir=tmp_path / "runs", cache_dir=tmp_path / "cache")
    return PickerEngine(pc, comps)


def test_pick_end_to_end_on_three_files(tmp_path: Path) -> None:
    pytest.importorskip("noisereduce")
    pytest.importorskip("pyrnnoise")
    inputs = tmp_path / "in"
    make_inputs(inputs)
    engine = fake_engine(tmp_path, ("raw", "noisereduce", "rnnoise"))
    steps: list[str] = []
    run = engine.run(
        UserFolderDataset(inputs),
        PickRequest(budget_ms=100.0, scenario="call_center"),
        progress=lambda _f, msg: steps.append(msg),
    )
    folder = write_run(run, tmp_path / "runs")

    # every option x placement was measured on all three files
    configs = {(r.summary.option, r.summary.placement) for r in run.ranking.ranked}
    assert ("raw", "none") in configs and ("rnnoise", "split") in configs
    assert len(configs) == 1 + 2 * 3 + 3
    # noisereduce is over a 100 ms budget (2 s non-causal smoothing), Krisp needs a key
    reasons = {r.summary.option: r.excluded_reason for r in run.ranking.ranked}
    assert "over the latency budget" in (reasons["noisereduce"] or "")
    assert "needs API key" in (reasons["krisp"] or "")
    assert run.recommendation.choice is not None
    assert run.recommendation.choice.summary.option in {"raw", "rnnoise"}
    assert steps and steps[-1] == "diagnostics"

    # report files
    summary = list(csv.DictReader((folder / "summary.csv").open()))
    assert summary[0]["rank"] == "1" and summary[0]["score"]
    per_file = list(csv.DictReader((folder / "per_file.csv").open()))
    assert {row["file"] for row in per_file} == {"call0", "call1", "call2"}
    report = (folder / "report.md").read_text()
    assert "## Recommendation" in report and "Krisp" in report
    meta = json.loads((folder / "run.json").read_text())
    assert set(meta["audio"]["call0"]) == {"raw", "noisereduce", "rnnoise"}
    assert (folder / meta["audio"]["call0"]["rnnoise"]).exists()


def test_service_round_trip(tmp_path: Path) -> None:
    inputs = tmp_path / "in"
    make_inputs(inputs)
    cfg = BenchConfig()
    cfg.picker.output_dir = tmp_path / "runs"
    service = PickerService(
        cfg,
        engine_factory=lambda: fake_engine(tmp_path, ("raw",)),
        dataset_factory=lambda folder, tr: UserFolderDataset(folder, transcripts=tr),
    )
    run = service.pick_uploads(sorted(inputs.iterdir()), make_request(0, "any"), transcripts={})
    assert service.list_runs() == [run.meta["run_id"]]
    assert run.meta["budget_ms"] is None  # 0 means no budget
    assert service.load(run.meta["run_id"]).summary[0]["option"] == "raw"
    assert run.audio_for("call1")["raw"].exists()

    local = service.pick_uploads(
        sorted(inputs.iterdir()), make_request(0, "any", include_krisp=False)
    )
    assert set(local.meta["options"]) == {"raw"}
    assert {row["option"] for row in local.summary} == {"raw"}
    assert "krisp" in {option.name for option in service.engine().c.options}


@pytest.mark.skipif(os.environ.get("VIBENCH_E2E") != "1", reason="set VIBENCH_E2E=1")
def test_pick_with_real_models_on_local_mixes(tmp_path: Path) -> None:
    mixes = Path("data/controlled/mixes")
    picks = sorted(mixes.glob("*__noise_ambient2_snr5.wav"))[:2]
    if not picks:
        pytest.skip("run `vibench prepare` first")
    folder = tmp_path / "in"
    folder.mkdir()
    for p in picks:
        (folder / p.name).write_bytes(p.read_bytes())
    from vibench.picker.factory import build_dataset, build_engine

    cfg = BenchConfig()
    cfg.picker.options = ["raw", "rnnoise"]
    cfg.picker.output_dir = tmp_path / "runs"
    cfg.picker.cache_dir = tmp_path / "cache"
    run = build_engine(cfg, env={}).run(build_dataset(cfg, folder), PickRequest())
    assert run.recommendation.choice is not None
    assert all(i.reference_source == "pseudo_raw_whisper" for i in run.inputs)
