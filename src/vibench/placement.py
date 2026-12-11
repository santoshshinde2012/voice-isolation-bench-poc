"""Where the isolator sits in a voice pipeline. One registry for the benchmark and the picker.

A placement answers two questions: which stream does the VAD (turn-taking) hear, and which
stream does the speech-to-text hear? Add a placement by registering one more value here; the
order test, the picker, the snippets and the reports all read this registry.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")


class Stream(StrEnum):
    RAW = "raw"
    ISOLATED = "isolated"


@dataclass(frozen=True)
class Placement:
    name: str
    #: Full sentence used in reports and the app.
    label: str
    #: Short phrase used inside sentences ("... with the split path").
    short: str
    #: Very short tag used on chart points.
    tag: str
    vad_hears: Stream
    stt_hears: Stream
    #: Advice shown when this placement wins.
    why: str

    @property
    def isolates(self) -> bool:
        return Stream.ISOLATED in (self.vad_hears, self.stt_hears)

    def vad_source(self, raw: T, isolated: T) -> T:
        """Pick the VAD input (audio, probabilities or regions) for this placement."""
        return isolated if self.vad_hears is Stream.ISOLATED else raw

    def stt_source(self, raw: T, isolated: T) -> T:
        """Pick the speech-to-text input for this placement."""
        return isolated if self.stt_hears is Stream.ISOLATED else raw


NO_ISOLATION = "none"
ISOLATE_THEN_VAD = "isolate_then_vad"
VAD_THEN_ISOLATE = "vad_then_isolate"
SPLIT = "split"

_REGISTRY: dict[str, Placement] = {}


def register(placement: Placement) -> Placement:
    if placement.name in _REGISTRY:
        raise ValueError(f"placement '{placement.name}' is already registered")
    _REGISTRY[placement.name] = placement
    return placement


def get(name: str) -> Placement:
    try:
        return _REGISTRY[name]
    except KeyError as exc:
        raise KeyError(f"Unknown placement '{name}'. Known: {', '.join(_REGISTRY)}") from exc


def isolating() -> tuple[str, ...]:
    """Names of placements that use an isolator, in registration order."""
    return tuple(name for name, p in _REGISTRY.items() if p.isolates)


def all_placements() -> tuple[Placement, ...]:
    return tuple(_REGISTRY.values())


register(
    Placement(
        NO_ISOLATION,
        "no isolation",
        "no isolation",
        "",
        Stream.RAW,
        Stream.RAW,
        "Bypass isolation: no option beat raw audio on these files.",
    )
)
register(
    Placement(
        ISOLATE_THEN_VAD,
        "isolate, then VAD (VAD and STT hear isolated audio)",
        "isolate then VAD",
        "iso>VAD",
        Stream.ISOLATED,
        Stream.ISOLATED,
        "Isolate first, then run VAD and STT on the isolated audio: isolation helped both "
        "turn-taking and transcription on these files.",
    )
)
register(
    Placement(
        VAD_THEN_ISOLATE,
        "VAD on raw audio, STT hears isolated audio",
        "VAD then isolate",
        "VAD>iso",
        Stream.RAW,
        Stream.ISOLATED,
        "Run the VAD on raw audio and send isolated audio only to the STT: isolation helped "
        "transcription but made the VAD worse on these files.",
    )
)
register(
    Placement(
        SPLIT,
        "split path (VAD hears isolated audio, STT hears raw audio)",
        "the split path",
        "split",
        Stream.ISOLATED,
        Stream.RAW,
        "Use the split path: the VAD hears isolated audio, so bystanders and noise trigger "
        "fewer barge-ins, while the STT hears raw audio, so isolation artifacts cost no words.",
    )
)
