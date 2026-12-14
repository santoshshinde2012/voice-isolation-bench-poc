"""Launcher contract shared by the benchmark web app and the optional agent process."""

from __future__ import annotations

import json
import os
import re
from collections.abc import Callable, Mapping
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


def agent_ports(env: Mapping[str, str] | None = None) -> dict[str, int]:
    """Resolve the same local worker ports in the launcher and the signaling relay."""
    values = os.environ if env is None else env
    ports = {}
    for mode, default in AGENT_PORTS.items():
        name = f"VIBENCH_AGENT_{mode.upper()}_PORT"
        value = values.get(name, "").strip() or str(default)
        if not re.fullmatch(r"[0-9]{1,5}", value) or not 1 <= int(value) <= 65535:
            raise ValueError(f"{name} must be a port between 1 and 65535.")
        ports[mode] = int(value)
    if len(set(ports.values())) != len(ports):
        raise ValueError("Each live agent mode needs a different port.")
    return ports


def _probe(port: int, *, timeout: float = 1.0) -> object:
    connection = HTTPConnection(AGENT_HOST, port, timeout=timeout)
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
        for mode, port in agent_ports().items()
        if probe(port) == {"service": AGENT_SERVICE, "mode": mode}
    }


def signal_agent(
    mode: str, operation: SignalOperation, session_id: str, payload: bytes
) -> tuple[int, bytes]:
    """Relay WebRTC signaling to a verified worker on its local port."""
    port = agent_ports()[mode]
    # The first offer loads local VAD and turn models. The worker may take longer
    # than the discovery budget to answer a simultaneous ICE or hang-up probe.
    if _probe(port, timeout=5.0) != {"service": AGENT_SERVICE, "mode": mode}:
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


def _print_port() -> None:
    """Print a mode's configured port for the local launcher."""
    import argparse

    from vibench.envfile import load_default_env

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=AGENT_PORTS)
    args = parser.parse_args()
    load_default_env()
    try:
        print(agent_ports()[args.mode])
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    _print_port()
