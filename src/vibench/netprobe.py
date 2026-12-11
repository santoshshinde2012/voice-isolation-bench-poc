"""Network round-trip probe for the cloud latency budget.

Times TCP connects to the cloud endpoint's host on port 443. No TLS session, no credentials
and no audio are sent, so it costs nothing and touches no account. A TCP connect takes one
network round trip, which is what each streamed frame adds on top of the model latency.
"""

from __future__ import annotations

import json
import socket
import time
from collections.abc import Callable
from pathlib import Path

import numpy as np

from vibench.picker_config import NetworkProfile

Connector = Callable[[str, int, float], None]
MEASURED = "measured"


def _connect(host: str, port: int, timeout: float) -> None:
    with socket.create_connection((host, port), timeout=timeout):
        pass


def probe_rtt(
    host: str,
    port: int = 443,
    samples: int = 15,
    timeout_s: float = 3.0,
    connect: Connector = _connect,
    timer: Callable[[], float] = time.perf_counter,
) -> list[float]:
    """Connect times in ms; failed attempts are skipped."""
    out: list[float] = []
    for _ in range(samples):
        t0 = timer()
        try:
            connect(host, port, timeout_s)
        except OSError:
            continue
        out.append((timer() - t0) * 1000.0)
    return out


def summarize(host: str, values: list[float]) -> dict[str, object]:
    arr = np.asarray(values, dtype=np.float64)
    return {
        "host": host,
        "samples": len(values),
        "p50_ms": float(np.percentile(arr, 50)) if len(arr) else None,
        "p95_ms": float(np.percentile(arr, 95)) if len(arr) else None,
        "values_ms": [round(v, 2) for v in values],
    }


def save(path: Path, summary: dict[str, object]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(summary, indent=1), encoding="utf-8")
    return path


def load_profile(path: Path) -> NetworkProfile | None:
    """The measured profile saved by ``vibench enterprise``, or None."""
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    if not data.get("p50_ms") or not data.get("p95_ms"):
        return None
    return NetworkProfile(
        label=f"Measured from this machine to {data['host']}",
        rtt_p50_ms=float(data["p50_ms"]),
        rtt_p95_ms=float(data["p95_ms"]),
        basis=f"TCP connect time, {data['samples']} samples, no audio sent",
    )
