import json

import yaml

from vibench.config import VADConfig
from vibench.picker import snippets
from vibench.picker.models import (
    ConfigSummary,
    RankedConfig,
    Ranking,
    TelephonyCheck,
    VadSweep,
    VadSweepPoint,
)


def ranked(option: str, placement: str) -> RankedConfig:
    s = ConfigSummary(option, f"{option} label", placement, 1, 1, 1, 1, 1, 1, 1, 1, 0.01, 20)
    return RankedConfig(s, 1, 0.9)


def sweep(retune: bool) -> VadSweep:
    pts = (VadSweepPoint(0.25, 0.0, 1.0, 1.0), VadSweepPoint(0.35, 0.0, 9.0, 9.0))
    return VadSweep("deepfilternet", "DFN", pts, 0.35, 0.25, 0.4, retune)


def tel(bypass: bool) -> TelephonyCheck:
    return TelephonyCheck(Ranking((), {}, {}, None), None, None, bypass, False)


def test_split_plan_with_retune_bypass_and_onset_fix() -> None:
    plan = snippets.plan_pipeline(
        ranked("deepfilternet", "split"),
        VADConfig(threshold=0.35, speech_pad_s=0.1),
        telephony=tel(True),
        sweep=sweep(True),
        onset_clipping=True,
        digital_silence=True,
    )
    assert plan.vad_input == "isolated" and plan.stt_input == "raw"
    assert plan.vad_threshold == 0.25
    assert plan.vad_speech_pad_ms == 200
    assert plan.telephony_bypass
    assert plan.comfort_noise_dbfs == -60.0
    assert len(plan.notes) == 5
    data = yaml.safe_load(snippets.to_yaml(plan))["pipeline"]
    assert data["isolation"]["vibench_enhancer"] == "deepfilternet"
    assert data["isolation"]["bypass_on_8khz_telephony"] is True
    assert data["vad"]["threshold"] == 0.25
    assert json.loads(snippets.to_json(plan))["pipeline"]["stt"]["input"] == "raw"


def test_plan_keeps_config_when_no_findings() -> None:
    plan = snippets.plan_pipeline(
        ranked("rnnoise", "isolate_then_vad"), VADConfig(threshold=0.35), sweep=sweep(False)
    )
    assert plan.vad_threshold == 0.35 and not plan.telephony_bypass
    assert plan.comfort_noise_dbfs is None and plan.notes == ()
    assert plan.vad_input == plan.stt_input == "isolated"


def test_raw_choice_means_no_isolator() -> None:
    plan = snippets.plan_pipeline(ranked("raw", "none"), VADConfig(), telephony=tel(True))
    assert plan.isolator is None and not plan.telephony_bypass
    assert "No isolation" in snippets.describe(plan)
    assert snippets.plan_pipeline(None, VADConfig()).isolator is None


def test_python_snippets_compile_for_every_shape() -> None:
    cases = [
        snippets.plan_pipeline(ranked("raw", "none"), VADConfig()),
        snippets.plan_pipeline(
            ranked("deepfilternet", "split"),
            VADConfig(),
            telephony=tel(True),
            digital_silence=True,
        ),
        snippets.plan_pipeline(ranked("rnnoise", "vad_then_isolate"), VADConfig()),
        snippets.plan_pipeline(ranked("krisp", "isolate_then_vad"), VADConfig()),
    ]
    for plan in cases:
        code = snippets.python_snippet(plan)
        compile(code, "pipeline_example.py", "exec")
    krisp = snippets.python_snippet(cases[-1])
    assert "os.environ['KRISP_API_KEY']" in krisp and "sk-" not in krisp
    split = snippets.python_snippet(cases[1])
    assert "vad.probabilities(isolated" in split and "gate_audio(samples" in split
    assert "source_rate <= 8000" in split and "rng.normal" in split
