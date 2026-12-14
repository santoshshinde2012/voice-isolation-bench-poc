"""Errors the HTTP layer turns into JSON responses."""

from __future__ import annotations


class RunNotFoundError(Exception):
    """No saved run or shipped demo uses this id."""

    def __init__(self, run_id: str) -> None:
        super().__init__(run_id)
        self.run_id = run_id


class UnreadableRunError(Exception):
    """The run exists but its files cannot be decoded into a complete document."""
