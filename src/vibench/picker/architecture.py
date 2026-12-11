"""Plain-language architecture of a recommended pipeline (no code): the audio routing as a
list of stages and the settings as a table. Built from the saved plan dictionary
(``snippets.plan_dict``) so the report, the CLI and the web app show the same thing."""

from __future__ import annotations

from typing import Any

STREAM_NAMES = {"raw": "raw caller audio", "isolated": "isolated audio"}


def _stream(name: object) -> str:
    return STREAM_NAMES.get(str(name), str(name))


def flow(plan: dict[str, Any]) -> list[tuple[str, str]]:
    """(stage, what it receives) from the caller to the language model."""
    iso = plan["isolation"]
    stages: list[tuple[str, str]] = [("Caller", "phone, SIP or WebRTC audio")]
    if iso["option"] != "none":
        stages.append((f"Isolation: {iso['label']}", "raw caller audio"))
    stages.append(("Voice activity detection and barge-in", _stream(plan["vad"]["input"])))
    stages.append(("Speech-to-text", _stream(plan["stt"]["input"])))
    stages.append(("Language model and text-to-speech", "transcript and turn events"))
    return stages


def settings(plan: dict[str, Any]) -> list[tuple[str, str]]:
    iso, vad, stt = plan["isolation"], plan["vad"], plan["stt"]
    rows = [
        ("Isolation option", str(iso["label"])),
        ("Placement", str(iso["placement_meaning"])),
        ("VAD hears", _stream(vad["input"])),
        ("Speech-to-text hears", _stream(stt["input"])),
        ("VAD threshold", f"{float(vad['threshold']):g}"),
        ("Minimum silence to end a turn", f"{vad['min_silence_ms']} ms"),
        ("Minimum speech to start a turn", f"{vad['min_speech_ms']} ms"),
        ("Speech padding", f"{vad['speech_pad_ms']} ms"),
        ("Speech-to-text voice filter", "on" if stt["vad_filter"] else "off"),
        (
            "Comfort noise on isolated audio",
            f"{iso['comfort_noise_dbfs']:g} dBFS" if iso.get("comfort_noise_dbfs") else "off",
        ),
        ("Bypass isolation on 8 kHz calls", "yes" if iso["bypass_on_8khz_telephony"] else "no"),
    ]
    return rows


def markdown(plan: dict[str, Any], artifacts: list[str]) -> list[str]:
    lines = ["## Recommended architecture", "", "Audio routing, caller to agent:", ""]
    lines += [f"{i}. **{stage}** receives {inp}." for i, (stage, inp) in enumerate(flow(plan), 1)]
    lines += ["", "| Setting | Value |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in settings(plan)]
    if plan.get("notes"):
        lines += ["", "Why these settings:", "", *[f"- {n}" for n in plan["notes"]]]
    if artifacts:
        lines += [
            "",
            "Ready-to-use configuration files for engineers are saved next to this report: "
            + ", ".join(artifacts)
            + ".",
        ]
    lines.append("")
    return lines
