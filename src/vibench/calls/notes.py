from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence

from vibench.calls.models import CallDetail, CallSummary, Utterance
from vibench.calls.repository import SQLiteCallStore

log = logging.getLogger(__name__)

Summarize = Callable[[Sequence[Utterance]], Awaitable[CallSummary]]


async def finalize_call(
    store: SQLiteCallStore, call_id: str, summarize: Summarize, failure_message: str | None = None
) -> None:
    """Keep the transcript usable if post-call extraction fails."""
    if not store.end(call_id, failure_message):
        return
    call = store.get(call_id)
    if call is None:
        return
    try:
        summary = await summarize(call.transcript)
    except asyncio.CancelledError:
        store.fail_summary(call_id)
        raise
    except Exception as exc:
        log.warning("Call note generation failed (%s)", type(exc).__name__)
        store.fail_summary(call_id)
        return
    store.complete(call_id, summary)


def render_notes(call: CallDetail) -> str:
    summary = call.summary
    if summary is None:
        raise ValueError("This call does not have generated notes yet.")
    lines = [
        "# Call notes",
        "",
        f"Call {call.id}",
        f"Started {call.started_at.isoformat()}",
        "",
        "## Summary",
        "",
        summary.overview,
        "",
        "## Notes",
        "",
        *[f"- {note}" for note in summary.notes],
        "",
        "## Action items",
        "",
    ]
    if not summary.actions:
        lines.append("No action items were identified.")
    for action in summary.actions:
        owner = action.owner or "Unassigned"
        due = action.due_date.isoformat() if action.due_date else "No due date"
        lines.append(f"- [ ] {action.task} ({owner}, {due})")
    return "\n".join(lines) + "\n"
