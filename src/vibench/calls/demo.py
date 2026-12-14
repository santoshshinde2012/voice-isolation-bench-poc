"""Scripted demo call for the live test bench.

The demo call needs no microphone, no voice worker and no provider key, so it costs nothing.
It replays one short intake call on the Raw, Isolated or Split-path route and writes its text
turns through the same call store and post-call path as a real call. Each route shows the
effect the offline benchmark measures: background speech that leaks into the transcript,
false barge-ins, and short words that isolation can clip.

The turn text and the per-turn events are a fixed script. They illustrate the trade-offs;
they are not measurements. Turn-start delays reuse the placement test in outputs/report.md.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock
from typing import Literal
from uuid import uuid4

from vibench.calls.models import ActionItem, CallSummary, Speaker, Utterance
from vibench.calls.notes import finalize_call
from vibench.calls.repository import CallRecorder

DemoRoute = Literal["raw", "isolated", "split"]
DEMO_ROUTES: tuple[DemoRoute, ...] = ("raw", "isolated", "split")
ROUTE_LABELS: dict[DemoRoute, str] = {
    "raw": "Raw audio",
    "isolated": "Krisp isolation",
    "split": "Krisp split path",
}
# Turn-start delay from the placement test (Krisp, 18 recordings): VAD on raw audio, or on
# isolated audio (isolate then VAD and split path share the same VAD input).
TURN_START_DELAY_MS: dict[DemoRoute, int] = {"raw": 85, "isolated": 113, "split": 113}
MAX_SESSIONS = 16


@dataclass(frozen=True)
class DemoTurn:
    speaker: Speaker
    text: str
    pause_ms: int
    bystander_words: int = 0
    clipped_words: int = 0
    false_barge_in: bool = False
    leaked: str = ""


@dataclass(frozen=True)
class RouteMetrics:
    turns: int
    false_barge_ins: int
    bystander_words: int
    clipped_words: int
    turn_start_delay_ms: int


def _a(text: str, pause_ms: int = 1500, *, barge_in: bool = False) -> DemoTurn:
    return DemoTurn("assistant", text, pause_ms, false_barge_in=barge_in)


def _c(text: str, pause_ms: int = 1700, *, leaked: str = "", clipped: int = 0) -> DemoTurn:
    return DemoTurn(
        "caller",
        text,
        pause_ms,
        bystander_words=len(leaked.split()),
        clipped_words=clipped,
        leaked=leaked,
    )


_GREETING = _a("Thanks for calling. I'm the intake assistant. How can I help today?", 900)
_PROBLEM = "Hi, my internet keeps dropping every evening, so I'd like a technician visit."
_POSTCODE_Q = "I can book that. Can you confirm the postcode on the account?"
_SLOTS_Q = "Thanks. I have Thursday morning or Friday afternoon. Which works better?"
_CHOICE = "Thursday morning, please. And can the technician call me before arriving?"
_CHOICE_OVERLAP = (
    "Thursday morning, please. Weather update. And can the technician call me before arriving?"
)
_BOOKED = (
    "Done. I'll book the Thursday morning visit and ask the technician to call you first. "
    "I'll also send a text confirmation. Anything else?"
)
_BYE = _a("You're welcome. Goodbye.", 1300)

SCRIPTS: dict[DemoRoute, tuple[DemoTurn, ...]] = {
    # Raw audio everywhere: the TV in the room reaches the transcript and interrupts the agent.
    "raw": (
        _GREETING,
        _c(
            "Hi, my internet keeps dropping every evening, and tonight looks clear, "
            "so I'd like a technician visit.",
            leaked="and tonight looks clear,",
        ),
        _a("I can book that. Can you confirm the...", barge_in=True),
        _a("Sorry, go ahead. What's the postcode on the account?", 1300),
        _c("Yes, it's 411 038."),
        _a("Thanks. I have Thursday morning or...", barge_in=True),
        _a("Sorry about that. Thursday morning or Friday afternoon?", 1300),
        _c(_CHOICE_OVERLAP, leaked="Weather update."),
        _a(_BOOKED, 1800),
        _c("No, that's everything. Thanks."),
        _BYE,
    ),
    # Isolation for every step: no bystander words, but short turn onsets get clipped.
    "isolated": (
        _GREETING,
        _c(_PROBLEM),
        _a(_POSTCODE_Q),
        _c("it's 411 038.", clipped=1),
        _a(_SLOTS_Q),
        _c(_CHOICE),
        _a(_BOOKED, 1800),
        _c("that's everything. Thanks.", clipped=1),
        _BYE,
    ),
    # Split path: isolated audio for turn detection, original audio for speech to text, so
    # the TV stops interrupting while overlapping background words can still be transcribed.
    "split": (
        _GREETING,
        _c(_PROBLEM),
        _a(_POSTCODE_Q),
        _c("Yes, it's 411 038."),
        _a(_SLOTS_Q),
        _c(_CHOICE_OVERLAP, leaked="Weather update."),
        _a(_BOOKED, 1800),
        _c("No, that's everything. Thanks."),
        _BYE,
    ),
}


def route_metrics(route: DemoRoute, *, turns: int | None = None) -> RouteMetrics:
    """Show the entire route for comparison, or only the turns saved before hang-up."""
    script = SCRIPTS[route][:turns]
    return RouteMetrics(
        turns=len(script),
        false_barge_ins=sum(turn.false_barge_in for turn in script),
        bystander_words=sum(turn.bystander_words for turn in script),
        clipped_words=sum(turn.clipped_words for turn in script),
        turn_start_delay_ms=TURN_START_DELAY_MS[route],
    )


_ACTION = re.compile(r"\bI'll ([^.?!]+)")


def _task(text: str) -> str:
    text = text.strip().replace(" call you ", " call the caller ")
    return text[:1].upper() + text[1:]


def _count(n: int, event: str) -> str:
    return f"{n} {event}" if n == 1 else f"{n} {event}s"


def offline_summary(route: DemoRoute, transcript: Sequence[Utterance]) -> CallSummary:
    """Deterministic notes from the saved turns, with no model or network call.

    The notes quote what the speech-to-text step heard, so background words that leaked into
    the transcript also leak into the notes. That is the point of comparing routes.
    """
    caller = [turn.text for turn in transcript if turn.speaker == "caller"]
    tasks: list[str] = []
    for turn in transcript:
        if turn.speaker != "assistant":
            continue
        for match in _ACTION.finditer(turn.text):
            task = _task(match.group(1))
            if task not in tasks:
                tasks.append(task)
    metrics = route_metrics(route, turns=len(transcript))
    request = caller[0] if caller else "No caller speech was captured."
    overview = f"Demo call on the {ROUTE_LABELS[route]} route. The caller said: {request}"
    notes = [f"Caller: {text}" for text in caller[1:]]
    notes.append(
        f"Route check: {_count(metrics.false_barge_ins, 'false barge-in')}, "
        f"{_count(metrics.bystander_words, 'bystander word')} and "
        f"{_count(metrics.clipped_words, 'clipped word')} in this call."
    )
    return CallSummary(
        overview=overview,
        notes=notes,
        actions=[ActionItem(task=task, owner="Assistant", due_date=None) for task in tasks],
    )


class DemoCallError(LookupError):
    """The demo session does not exist or the turn is out of order."""


@dataclass
class _Session:
    route: DemoRoute
    next_turn: int = 0


class DemoCallService:
    """Write one scripted call through the real call store, one turn at a time."""

    def __init__(self, store: CallRecorder) -> None:
        self.store = store
        self._sessions: dict[str, _Session] = {}
        self._lock = Lock()
        self._ready = False

    def start(self, route: DemoRoute) -> str:
        call_id = f"demo-{uuid4()}"
        with self._lock:
            if not self._ready:
                self.store.initialize()
                self._ready = True
            if len(self._sessions) >= MAX_SESSIONS:
                expired = next(iter(self._sessions))
                self.store.interrupt(expired, "The demo session expired before it finished.")
                del self._sessions[expired]
            if not self.store.begin(call_id):
                raise DemoCallError(call_id)
            self._sessions[call_id] = _Session(route)
        return call_id

    def append_turn(self, call_id: str, index: int) -> DemoTurn:
        with self._lock:
            session = self._sessions.get(call_id)
            if session is None or index != session.next_turn:
                raise DemoCallError(call_id)
            script = SCRIPTS[session.route]
            if index >= len(script):
                raise DemoCallError(call_id)
            # A hang-up or retry must see the same turn count as the saved transcript.
            turn = script[index]
            self.store.append(
                call_id,
                Utterance(speaker=turn.speaker, text=turn.text, timestamp=datetime.now(UTC)),
            )
            session.next_turn += 1
        return turn

    def _take_session(self, call_id: str) -> _Session:
        with self._lock:
            session = self._sessions.pop(call_id, None)
        if session is None:
            raise DemoCallError(call_id)
        return session

    async def end(self, call_id: str) -> None:
        # The mutex can be held by a writer on the worker thread.
        session = await asyncio.to_thread(self._take_session, call_id)

        async def summarize(transcript: Sequence[Utterance]) -> CallSummary:
            return offline_summary(session.route, transcript)

        await finalize_call(self.store, call_id, summarize)
