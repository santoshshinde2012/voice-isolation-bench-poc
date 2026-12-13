"""Small parsers shared by the presenter sections."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Protocol

from vibench.app.web.labels import PLACEMENT_SHORT
from vibench.app.web.models import Finding, Group, Level

_LEVELS = {"warn", "info", "ok"}
_CLOUD_OPTIONS = {"krisp", "krisp_api"}


class AssetLinks(Protocol):
    """URLs for audio and downloads. The presenter does not know live vs static hosting."""

    def audio(self, stem: str, option: str) -> str: ...

    def download(self, name: str) -> str: ...


def _text(row: Mapping[str, object], key: str) -> str:
    value = row.get(key, "")
    return "" if value is None else str(value)


def _float(value: object) -> float | None:
    if value is None or value == "":
        return None
    try:
        number = float(str(value))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _level(value: object) -> Level:
    text = str(value)
    if text in _LEVELS:
        return text  # type: ignore[return-value]
    return "info"


def _group(row: Mapping[str, object]) -> Group:
    rank = _text(row, "rank").strip()
    if _text(row, "excluded_reason").strip() or not rank:
        return "excluded"
    if rank == "1":
        return "recommended"
    if _text(row, "option") == "raw":
        return "raw"
    label = _text(row, "label").lower()
    if _text(row, "option") in _CLOUD_OPTIONS or "api" in label or "cloud" in label:
        return "cloud"
    return "local"


def _placement(name: object) -> str:
    key = str(name)
    return str(PLACEMENT_SHORT.get(key, key))


def _rank(value: object) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(text)
    except ValueError:
        return None


def _finding(raw: Mapping[str, object]) -> Finding:
    return Finding(
        level=_level(raw.get("level")),
        code=_text(raw, "code"),
        title=_text(raw, "title"),
        text=_text(raw, "text"),
    )


def _money(value: object) -> str:
    number = _float(value)
    if number is None:
        return ""
    return f"${number:,.2f}"


def _count(counts: Mapping[str, object], key: str) -> int:
    value = counts.get(key, 0)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return int(value)


def _strings(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    return [str(item) for item in value]
