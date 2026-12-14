from __future__ import annotations

import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol

from vibench.calls.models import CallDetail, CallListItem, CallSummary, Utterance

_SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    id TEXT PRIMARY KEY,
    started_at TEXT NOT NULL,
    ended_at TEXT,
    status TEXT NOT NULL,
    summary TEXT,
    failure_message TEXT
);
CREATE TABLE IF NOT EXISTS utterances (
    sequence INTEGER PRIMARY KEY,
    call_id TEXT NOT NULL REFERENCES calls(id),
    speaker TEXT NOT NULL,
    text TEXT NOT NULL,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS utterances_by_call ON utterances(call_id, sequence);
"""


class CallReader(Protocol):
    def list(self) -> list[CallListItem]: ...

    def get(self, call_id: str) -> CallDetail | None: ...


class NoteStore(Protocol):
    """A notes generator claims one finished call and publishes its result."""

    def end(self, call_id: str, failure_message: str | None = None) -> bool: ...

    def get(self, call_id: str) -> CallDetail | None: ...

    def complete(self, call_id: str, summary: CallSummary) -> None: ...

    def fail_summary(self, call_id: str) -> None: ...


class CallRecorder(NoteStore, Protocol):
    """Conversation writers do not need access to the call history."""

    def initialize(self) -> None: ...

    def begin(self, call_id: str) -> bool: ...

    def append(self, call_id: str, turn: Utterance) -> None: ...

    def interrupt(self, call_id: str, message: str) -> None: ...


def call_database_path() -> Path:
    value = os.environ.get("VIBENCH_CALLS_DB")
    if value:
        return Path(value).expanduser().resolve()
    return Path(__file__).resolve().parents[3] / "outputs" / "calls" / "calls.sqlite3"


def _timestamp() -> str:
    return datetime.now(UTC).isoformat()


class SQLiteCallStore:
    """Persist call turns as they arrive, and publish notes atomically."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with self._connect() as db:
            db.executescript(_SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        finally:
            db.close()

    def begin(self, call_id: str) -> bool:
        with self._connect() as db:
            result = db.execute(
                "INSERT OR IGNORE INTO calls(id, started_at, status) VALUES (?, ?, 'in_progress')",
                (call_id, _timestamp()),
            )
            return result.rowcount == 1

    def append(self, call_id: str, turn: Utterance) -> None:
        with self._connect() as db:
            db.execute(
                """
                INSERT INTO utterances(call_id, speaker, text, timestamp)
                SELECT id, ?, ?, ? FROM calls WHERE id = ? AND status = 'in_progress'
                """,
                (turn.speaker, turn.text, turn.timestamp.isoformat(), call_id),
            )

    def interrupt(self, call_id: str, message: str) -> None:
        """Close an abandoned conversation, preserving all turns and any finished notes."""
        with self._connect() as db:
            db.execute(
                "UPDATE calls SET ended_at = ?, status = 'failed', failure_message = ? "
                "WHERE id = ? AND status = 'in_progress'",
                (_timestamp(), message, call_id),
            )

    def end(self, call_id: str, failure_message: str | None = None) -> bool:
        """Claim post-call processing once, including when disconnect fires twice."""
        with self._connect() as db:
            result = db.execute(
                """
                UPDATE calls SET ended_at = ?, failure_message = ?,
                    status = CASE
                        WHEN EXISTS (SELECT 1 FROM utterances
                            WHERE call_id = calls.id AND speaker = 'caller') THEN 'summarizing'
                        WHEN ? IS NOT NULL THEN 'failed'
                        ELSE 'no_transcript'
                    END
                WHERE id = ? AND status = 'in_progress'
                RETURNING status
                """,
                (_timestamp(), failure_message, failure_message, call_id),
            ).fetchone()
            return result is not None and result["status"] == "summarizing"

    def complete(self, call_id: str, summary: CallSummary) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE calls SET status = 'complete', summary = ? "
                "WHERE id = ? AND status = 'summarizing'",
                (summary.model_dump_json(), call_id),
            )

    def fail_summary(self, call_id: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE calls SET status = 'failed', failure_message = ? "
                "WHERE id = ? AND status = 'summarizing'",
                ("Notes could not be generated. The transcript is available.", call_id),
            )

    def list(self) -> list[CallListItem]:
        if not self.path.is_file():
            return []
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, started_at, ended_at, status, summary FROM calls "
                "ORDER BY started_at DESC LIMIT 100"
            ).fetchall()
        return [
            CallListItem.model_validate(
                dict(row)
                | {
                    "summary": _summary(row["summary"]).overview if row["summary"] else None,
                }
            )
            for row in rows
        ]

    def get(self, call_id: str) -> CallDetail | None:
        if not self.path.is_file():
            return None
        with self._connect() as db:
            row = db.execute("SELECT * FROM calls WHERE id = ?", (call_id,)).fetchone()
            if row is None:
                return None
            turns = db.execute(
                "SELECT speaker, text, timestamp FROM utterances "
                "WHERE call_id = ? ORDER BY sequence",
                (call_id,),
            ).fetchall()
        return CallDetail.model_validate(
            dict(row)
            | {
                "summary": _summary(row["summary"]) if row["summary"] else None,
                "transcript": [dict(turn) for turn in turns],
            }
        )


def _summary(value: str) -> CallSummary:
    return CallSummary.model_validate_json(value)
