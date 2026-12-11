"""Ready-to-drop Pipecat and LiveKit Agents code for a measured pipeline plan.

Templates live in ``templates/``; this module only fills in values from the plan, so every
setting in the generated code traces back to a measurement in the same run.
"""

from __future__ import annotations

from dataclasses import dataclass
from importlib import resources
from string import Template

from vibench.picker.snippets import PipelinePlan, describe
from vibench.placement import Stream


@dataclass(frozen=True)
class _PipecatFilter:
    imports: str
    expr: str
    custom_class: str = ""


_PASSTHROUGH = '''

class {name}(BaseAudioFilter):
    """{doc}"""

    async def start(self, sample_rate: int):
        self._sample_rate = sample_rate

    async def stop(self):
        pass

    async def process_frame(self, frame: FilterControlFrame):
        pass

    async def filter(self, audio: bytes) -> bytes:
        return audio  # replace with your isolator
'''

_PIPECAT_FILTERS = {
    "rnnoise": _PipecatFilter(
        "from pipecat.audio.filters.rnnoise_filter import RNNoiseFilter\n", "RNNoiseFilter()"
    ),
    "krisp": _PipecatFilter(
        "# Krisp server SDK filter: needs KRISP_VIVA_FILTER_MODEL_PATH and KRISP_VIVA_API_KEY.\n"
        "# vibench measured the Krisp Voice Isolation API with the same VIVA family.\n"
        "from pipecat.audio.filters.krisp_viva_filter import KrispVivaFilter\n",
        "KrispVivaFilter()",
    ),
}


def _pipecat_filter(plan: PipelinePlan) -> _PipecatFilter:
    known = _PIPECAT_FILTERS.get(plan.isolator or "")
    if known is not None:
        return known
    if plan.isolator is None:
        doc = "No isolation: raw audio won on your files, so audio passes through."
        name = "PassThroughFilter"
    else:
        doc = (
            f"Pipecat ships no {plan.isolator_label} filter. Wrap your isolator here and keep "
            "its state\n    across frames: the vibench streaming check shows what restarting "
            "it per chunk costs."
        )
        name = "".join(part.title() for part in plan.isolator.split("_")) + "Filter"
    return _PipecatFilter("", f"{name}()", _PASSTHROUGH.format(name=name, doc=doc))


def _routing(plan: PipelinePlan) -> str:
    return f"The VAD hears {plan.vad_input} audio; the STT hears {plan.stt_input} audio."


def _notes(plan: PipelinePlan) -> str:
    lines = [f"# {n}" for n in plan.notes]
    if plan.telephony_bypass:
        lines.append("# Phone calls (8 kHz): build the tap with the pass-through filter instead.")
    return ("\n" + "\n".join(lines) + "\n") if lines else ""


def _template(name: str) -> Template:
    text = resources.files("vibench.picker").joinpath("templates", name).read_text("utf-8")
    return Template(text)


def pipecat_snippet(plan: PipelinePlan) -> str:
    filt = _pipecat_filter(plan)
    return _template("pipecat_tap.py.tmpl").substitute(
        headline=describe(plan),
        routing=_routing(plan),
        filter_import=filt.imports,
        filter_class=filt.custom_class,
        filter_expr=filt.expr,
        threshold=f"{plan.vad_threshold:g}",
        start_secs=f"{plan.vad_min_speech_ms / 1000:g}",
        stop_secs=f"{plan.vad_min_silence_ms / 1000:g}",
        vad_iso=str(plan.vad_input == Stream.ISOLATED),
        stt_iso=str(plan.stt_input == Stream.ISOLATED),
        notes=_notes(plan),
    )


_NC_IMPORT = "from livekit.plugins import noise_cancellation\n"


def livekit_snippet(plan: PipelinePlan) -> str:
    krisp = plan.isolator == "krisp"
    vad_iso = plan.vad_input == Stream.ISOLATED
    stt_iso = plan.stt_input == Stream.ISOLATED
    room_only = (
        " LiveKit runs Krisp BVC on the room input only (VAD and STT both hear it), so for "
        "this placement put the Krisp server SDK or another isolator here."
        if krisp
        else ""
    )
    nc_expr, vad_expr, agent_class = "None", "silero_vad", "Agent"
    if plan.isolator is None:
        doc = "No isolation: raw audio won on your files, so this class is unused."
    elif vad_iso and stt_iso:
        if krisp:
            model = "BVCTelephony" if plan.telephony_bypass else "BVC"
            nc_expr = f"noise_cancellation.{model}()"
            doc = "Unused: Krisp BVC runs on the room input."
        else:
            nc_expr = "Isolator()"
            doc = f"Runs {plan.isolator_label} on the room input (VAD and STT hear it)."
    elif vad_iso:
        vad_expr = "IsolatedVAD(silero_vad, Isolator())"
        doc = "Split path: only the VAD hears it; the STT keeps raw audio." + room_only
    else:
        agent_class = "IsolatedSTTAgent"
        doc = "Only the STT hears it; the VAD keeps raw audio." + room_only
    return _template("livekit_agent.py.tmpl").substitute(
        headline=describe(plan),
        routing=_routing(plan),
        nc_import="from livekit.plugins import noise_cancellation\n"
        if "noise_cancellation" in nc_expr
        else "",
        isolator_doc=doc,
        threshold=f"{plan.vad_threshold:g}",
        min_silence_s=f"{plan.vad_min_silence_ms / 1000:g}",
        min_speech_s=f"{plan.vad_min_speech_ms / 1000:g}",
        pad_s=f"{plan.vad_speech_pad_ms / 1000:g}",
        vad_expr=vad_expr,
        nc_expr=nc_expr,
        agent_class=agent_class,
        notes=_notes(plan),
    )
