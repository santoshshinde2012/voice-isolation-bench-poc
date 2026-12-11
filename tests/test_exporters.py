"""Exporter registry and the ready-to-drop Pipecat and LiveKit code.

The generated code was also run against pipecat-ai 1.18 and livekit-agents 1.9 (frames in,
routed frames out); these tests pin the routing so that check stays true."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from test_picker_snippets import ranked, tel
from vibench.config import VADConfig
from vibench.datasets.user_folder import InputError
from vibench.picker import snippets
from vibench.picker.exporters import EXPORTERS, exporter_for, render_all
from vibench.picker.frameworks import livekit_snippet, pipecat_snippet
from vibench.picker.service import PickerService, SavedRun
from vibench.placement import isolating

OPTIONS = ("rnnoise", "deepfilternet", "noisereduce", "krisp")


def _plan(option: str | None, placement: str, bypass: bool = False) -> snippets.PipelinePlan:
    choice = ranked(option, placement) if option else ranked("raw", "none")
    return snippets.plan_pipeline(choice, VADConfig(threshold=0.4), telephony=tel(bypass))


def test_registry_lists_every_format_once() -> None:
    assert list(EXPORTERS) == ["yaml", "json", "python", "pipecat", "livekit"]
    names = {e.filename for e in EXPORTERS.values()}
    assert len(names) == len(EXPORTERS)
    out = render_all(_plan("rnnoise", "split"))
    assert set(out) == set(EXPORTERS) and all(out.values())
    assert json.loads(out["json"])["pipeline"]["isolation"]["placement"] == "split"


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("pipeline.yaml", "yaml"),
        ("x.yml", "yaml"),
        ("x.json", "json"),
        ("x.py", "python"),
        ("my_pipecat_bot.py", "pipecat"),
        ("livekit_agent.py", "livekit"),
        ("x.txt", None),
    ],
)
def test_exporter_is_chosen_from_the_file_name(name: str, expected: str | None) -> None:
    found = exporter_for(Path(name))
    assert (found.name if found else None) == expected


@pytest.mark.parametrize("option", OPTIONS)
@pytest.mark.parametrize("placement", isolating())
def test_framework_code_is_valid_python_and_routes_like_the_placement(
    option: str, placement: str
) -> None:
    plan = _plan(option, placement)
    pc, lk = pipecat_snippet(plan), livekit_snippet(plan)
    ast.parse(pc)
    ast.parse(lk)
    vad_iso = plan.vad_input == "isolated"
    stt_iso = plan.stt_input == "isolated"
    assert f"vad_hears_isolated={vad_iso}" in pc
    assert f"stt_hears_isolated={stt_iso}" in pc
    assert "confidence=0.4" in pc and "activation_threshold=0.4" in lk
    if placement == "split":
        assert "IsolatedVAD(silero_vad, Isolator())" in lk
        assert "noise_cancellation=None" in lk  # STT keeps raw room audio
    if placement == "vad_then_isolate":
        assert "agent=IsolatedSTTAgent(" in lk
    if placement == "isolate_then_vad" and option == "krisp":
        assert "noise_cancellation.BVC()" in lk
    if option == "rnnoise":
        assert "RNNoiseFilter()" in pc
    if option in ("deepfilternet", "noisereduce"):
        assert "Pipecat ships no" in pc  # honest placeholder, not an invented API


def test_raw_plan_and_telephony_bypass() -> None:
    raw = _plan(None, "none")
    assert "PassThroughFilter()" in pipecat_snippet(raw)
    assert "vad_hears_isolated=False" in pipecat_snippet(raw)
    lk = livekit_snippet(_plan("krisp", "isolate_then_vad", bypass=True))
    assert "noise_cancellation.BVCTelephony()" in lk
    assert "8 kHz" in pipecat_snippet(_plan("rnnoise", "split", bypass=True))


def test_export_config_uses_the_registry(tmp_path: Path) -> None:
    plan = _plan("rnnoise", "split")
    run = SavedRun(tmp_path, {"plan": snippets.plan_dict(plan), "exports": render_all(plan)}, [])
    service = PickerService.__new__(PickerService)
    out = service.export_config(run, tmp_path / "bot_pipecat.py")
    assert "class IsolationTap" in out.read_text()
    with pytest.raises(InputError, match=r"\.yaml"):
        service.export_config(run, tmp_path / "x.txt")


def test_runs_saved_before_the_registry_still_export(tmp_path: Path) -> None:
    run = SavedRun(tmp_path, {"plan": {"a": 1}, "plan_yaml": "y: 1\n", "plan_python": "p"}, [])
    assert run.exports == {"yaml": "y: 1\n", "python": "p"}
