"""Text normalization before WER. Same normalizer for reference and hypothesis."""

from __future__ import annotations

import re
from typing import Protocol

_FILLERS = {"um", "uh", "erm", "hmm", "mm", "ah", "eh"}
_PUNCT = re.compile(r"[^\w\s']")


class TextNormalizer(Protocol):
    def __call__(self, text: str) -> str: ...


class SimpleNormalizer:
    """Lowercase, strip punctuation, drop fillers, collapse spaces. Dependency-free."""

    def __call__(self, text: str) -> str:
        text = _PUNCT.sub(" ", text.lower().replace("\u2019", "'"))
        words = [w.strip("'") for w in text.split()]
        return " ".join(w for w in words if w and w not in _FILLERS)


class WhisperEnglishNormalizer:
    """OpenAI Whisper's English normalizer (numbers, spellings, contractions), then fillers out."""

    def __init__(self) -> None:
        from whisper_normalizer.english import EnglishTextNormalizer

        self._inner = EnglishTextNormalizer()
        self._simple = SimpleNormalizer()

    def __call__(self, text: str) -> str:
        return self._simple(str(self._inner(text)))
