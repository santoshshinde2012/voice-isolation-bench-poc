"""Read a bounded synthetic speech fixture for the live integration checks."""

from __future__ import annotations

import wave
from pathlib import Path


def read_synthetic_wav(path: Path) -> bytes:
    with wave.open(str(path), "rb") as source:
        if (source.getframerate(), source.getsampwidth(), source.getnchannels()) != (8000, 2, 1):
            raise ValueError("Use an 8 kHz mono PCM16 WAV file.")
        if not 8000 <= source.getnframes() <= 15 * 8000:
            raise ValueError("Use a synthetic speech clip between 1 and 15 seconds.")
        return source.readframes(source.getnframes())
