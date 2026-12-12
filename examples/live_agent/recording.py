"""Record finalized dialogue and produce notes for either call transport."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from vibench.calls.models import Utterance
from vibench.calls.notes import Summarize, finalize_call
from vibench.calls.repository import SQLiteCallStore

log = logging.getLogger(__name__)
TranscriptSink = Callable[[str, str], Awaitable[None]]
Conversation = Callable[[TranscriptSink], Awaitable[None]]
_PARTIAL_CALL = "The call ended early. Any captured transcript was saved."


async def store_call(
    store: SQLiteCallStore, call_id: str, summarize: Summarize, run: Conversation
) -> bool:
    """Own the saved record for one conversation and finish notes exactly once."""
    if not store.begin(call_id):
        return False

    async def persist_turn(role: str, text: str) -> None:
        if role not in {"user", "caller", "assistant"} or not (text := text.strip()):
            return
        turn = Utterance(
            speaker="assistant" if role == "assistant" else "caller",
            text=text,
            timestamp=datetime.now(UTC),
        )
        await asyncio.to_thread(store.append, call_id, turn)

    failure_message = None
    try:
        await run(persist_turn)
    except asyncio.CancelledError:
        failure_message = _PARTIAL_CALL
        raise
    except Exception as exc:
        log.warning("Call pipeline ended early (%s)", type(exc).__name__)
        failure_message = _PARTIAL_CALL
    finally:
        await finalize_call(store, call_id, summarize, failure_message)
    return True
