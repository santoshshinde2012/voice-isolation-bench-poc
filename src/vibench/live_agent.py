"""Launcher contract shared by the benchmark web app and the optional agent process."""

from __future__ import annotations

import json
from collections.abc import Callable
from http.client import HTTPConnection, HTTPException
from typing import Literal

AGENT_HOST = "127.0.0.1"
AGENT_PORTS = {"raw": 7862, "isolated": 7864, "split": 7865}
AGENT_HEALTH_PATH = "/vibench-health"
AGENT_SERVICE = "vibench-live-agent"
SIGNAL_LIMIT = 128 * 1024
SignalOperation = Literal["start", "offer", "ice", "end"]
SignalAgent = Callable[[str, SignalOperation, str, bytes], tuple[int, bytes]]


class AgentUnavailableError(RuntimeError):
    """The expected local voice worker did not respond."""


def _probe(port: int) -> object:
    connection = HTTPConnection(AGENT_HOST, port, timeout=0.25)
    try:
        connection.request("GET", AGENT_HEALTH_PATH)
        response = connection.getresponse()
        return json.loads(response.read(512)) if response.status == 200 else None
    except (OSError, HTTPException, ValueError):
        return None
    finally:
        connection.close()


def discover_agent_modes(probe: Callable[[int], object] = _probe) -> dict[str, str]:
    """Link only to this project's runner on the local development ports."""
    return {
        mode: f"http://{AGENT_HOST}:{port}/client/"
        for mode, port in AGENT_PORTS.items()
        if probe(port) == {"service": AGENT_SERVICE, "mode": mode}
    }


def signal_agent(
    mode: str, operation: SignalOperation, session_id: str, payload: bytes
) -> tuple[int, bytes]:
    """Relay WebRTC signaling to a verified worker on a fixed loopback port."""
    port = AGENT_PORTS[mode]
    if _probe(port) != {"service": AGENT_SERVICE, "mode": mode}:
        raise AgentUnavailableError
    if operation == "start":
        path = "/start"
        payload = b'{"transport":"webrtc"}'
    elif operation == "end":
        path = f"/vibench-end/{session_id}"
    else:
        path = f"/sessions/{session_id}/api/offer"
    connection = HTTPConnection(AGENT_HOST, port, timeout=15)
    try:
        connection.request(
            "PATCH" if operation == "ice" else "POST",
            path,
            body=payload,
            headers={"Content-Type": "application/json"},
        )
        response = connection.getresponse()
        if response.status >= 400:
            return response.status, b""
        result = response.read(SIGNAL_LIMIT + 1)
        if len(result) > SIGNAL_LIMIT:
            raise AgentUnavailableError
        return response.status, result
    except (OSError, HTTPException) as exc:
        raise AgentUnavailableError from exc
    finally:
        connection.close()
