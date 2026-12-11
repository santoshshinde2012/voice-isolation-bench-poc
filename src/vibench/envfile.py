"""Tiny ``.env`` loader: no dependencies, never logs or returns values.

Format: ``KEY=VALUE`` lines, optional ``export`` prefix, ``#`` comments, blank lines, and
single or double quoted values. A variable already set to a non-empty value in the process
environment always wins over the file.
"""

from __future__ import annotations

import logging
import os
import re
from collections.abc import MutableMapping
from pathlib import Path

log = logging.getLogger(__name__)

_KEY = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_PROJECT_ROOT = Path(__file__).resolve().parents[2]


def parse_env(text: str) -> dict[str, str]:
    """Parse ``.env`` text into a dict. Malformed lines are skipped."""
    values: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export ") or line.startswith("export\t"):
            line = line[len("export") :].lstrip()
        key, sep, rest = line.partition("=")
        key = key.strip()
        if not sep or not _KEY.fullmatch(key):
            continue
        values[key] = _value(rest.strip())
    return values


def _value(rest: str) -> str:
    if rest[:1] in ("'", '"'):
        quote = rest[0]
        end = rest.find(quote, 1)
        if end != -1:
            return rest[1:end]
        return rest[1:]
    # unquoted: a trailing comment starts at " #"
    cut = rest.find(" #")
    return (rest[:cut] if cut != -1 else rest).strip()


def load_env_file(path: Path, environ: MutableMapping[str, str] | None = None) -> list[str]:
    """Load ``path`` into ``environ`` (default ``os.environ``) without overriding values that
    are already set. Returns the names that were set, never the values."""
    target = os.environ if environ is None else environ
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return []
    loaded: list[str] = []
    for key, value in parse_env(text).items():
        if target.get(key):
            continue
        target[key] = value
        loaded.append(key)
    if loaded:
        log.info("loaded env file", extra={"file": str(path), "names": loaded})
    return loaded


def load_default_env(
    cwd: Path | None = None,
    environ: MutableMapping[str, str] | None = None,
    project_root: Path = _PROJECT_ROOT,
) -> list[str]:
    """Load ``.env`` from the working directory, then from the project root."""
    here = (cwd or Path.cwd()).resolve()
    seen: list[Path] = []
    loaded: list[str] = []
    for folder in (here, project_root.resolve()):
        path = folder / ".env"
        if path in seen:
            continue
        seen.append(path)
        loaded += load_env_file(path, environ)
    return loaded
