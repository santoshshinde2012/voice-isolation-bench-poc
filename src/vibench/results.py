"""Append-only CSV result sink that supports resuming a run."""

from __future__ import annotations

import csv
from collections.abc import Mapping
from pathlib import Path


class CsvSink:
    def __init__(self, path: Path, key_fields: tuple[str, ...]) -> None:
        self.path = path
        self._key_fields = key_fields
        self._done: set[tuple[str, ...]] = set()
        self._fields: list[str] | None = None
        if path.exists():
            with path.open(newline="") as handle:
                reader = csv.DictReader(handle)
                self._fields = list(reader.fieldnames or [])
                for row in reader:
                    self._done.add(tuple(row[k] for k in key_fields))

    def done(self, key: Mapping[str, object]) -> bool:
        return tuple(str(key[k]) for k in self._key_fields) in self._done

    def write(self, row: Mapping[str, object]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self._fields is None:
            self._fields = list(row)
        extra = [k for k in row if k not in self._fields]
        if extra:
            self._rewrite_with(self._fields + extra)
        new = not self.path.exists()
        with self.path.open("a", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=self._fields, restval="")
            if new:
                writer.writeheader()
            writer.writerow({k: row.get(k, "") for k in self._fields})
        self._done.add(tuple(str(row[k]) for k in self._key_fields))

    def _rewrite_with(self, fields: list[str]) -> None:
        rows: list[dict[str, str]] = []
        if self.path.exists():
            with self.path.open(newline="") as handle:
                rows = list(csv.DictReader(handle))
        with self.path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fields, restval="")
            writer.writeheader()
            writer.writerows(rows)
        self._fields = fields
