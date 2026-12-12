"""Environment configuration for the optional Pipecat worker."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Literal, cast

from vibench.envfile import load_default_env

AgentMode = Literal["raw", "isolated", "split"]


@dataclass(frozen=True)
class AgentConfig:
    mode: AgentMode
    openai_api_key: str = field(repr=False)
    openai_model: str = "gpt-6-luna"
    openai_stt_model: str = "gpt-live-transcribe"
    openai_tts_model: str = "gpt-realtime-2.1-mini"
    openai_voice: str = "marin"


def load_config(environ: Mapping[str, str] | None = None) -> AgentConfig:
    if environ is None:
        load_default_env()
        environ = os.environ
    mode = environ.get("VIBENCH_AGENT_MODE", "raw").strip()
    if mode not in ("raw", "isolated", "split"):
        raise ValueError("VIBENCH_AGENT_MODE must be raw, isolated, or split.")

    api_key = environ.get("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise ValueError("Set OPENAI_API_KEY in .env or the shell before starting the agent.")

    return AgentConfig(
        mode=cast(AgentMode, mode),
        openai_api_key=api_key,
        openai_model=environ.get("OPENAI_MODEL", "").strip() or "gpt-6-luna",
        openai_stt_model=environ.get("OPENAI_STT_MODEL", "").strip() or "gpt-live-transcribe",
        openai_tts_model=environ.get("OPENAI_TTS_MODEL", "").strip() or "gpt-realtime-2.1-mini",
        openai_voice=environ.get("OPENAI_VOICE", "").strip() or "marin",
    )
