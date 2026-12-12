"""Krisp Voice Isolation API as an enhancer plugin.

Implements the documented flow (developers-docs.krisp.ai: Authentication, Realtime API
overview, Voice Isolation API):

1. ``POST /v2/sdk/tokens/session`` with ``Authorization: api-key <API key>`` and
   ``{"usage_type": "viva", "expiration_ttl": N}`` returns ``data.session_key``.
2. Open ``wss://streaming.krisp.ai/voice-isolation`` with
   ``Authorization: api-key <session token>`` (never the API key).
3. Send the client hello as JSON (``model``, ``sample_rate``, ``suppression_level``) within
   15 s, wait for ``{"type": "ready"}`` or ``{"type": "error"}``.
4. Send 16-bit mono PCM as binary messages of exactly 30 ms; receive cleaned binary frames.
5. Close the WebSocket.

The API key comes from the environment only. It is kept in a private attribute, masked in
``repr`` and never logged. Network access is injected (``HttpPost`` and ``WsConnect``) so
tests run against fakes.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

import numpy as np

from vibench.audio import AudioClip, FloatArray, match_length, resample
from vibench.enhancers.base import ENHANCERS
from vibench.krisp_protocol import (
    HttpPost,
    KrispApiError,
    KrispSessionTokens,
    _requests_post,
    decode_control,
    expect_ready,
    voice_isolation_hello,
)
from vibench.krisp_protocol import HttpResponse as HttpResponse
from vibench.krisp_protocol import error_from_payload as error_from_payload
from vibench.picker_config import KrispApiConfig

log = logging.getLogger(__name__)


class WsConnection(Protocol):
    def send(self, message: str | bytes) -> None: ...

    def recv(self, timeout: float | None = None) -> str | bytes: ...

    def close(self) -> None: ...


class WsConnect(Protocol):
    def __call__(
        self, url: str, *, headers: Mapping[str, str], open_timeout: float
    ) -> WsConnection: ...


def _websockets_connect(
    url: str, *, headers: Mapping[str, str], open_timeout: float
) -> WsConnection:
    from websockets.sync.client import connect

    # legacy=True: we hold the connection object instead of using `with`, which websockets
    # 17.1+ otherwise flags with a DeprecationWarning.
    conn: WsConnection = connect(
        url,
        additional_headers=dict(headers),
        open_timeout=open_timeout,
        max_size=2**20,
        legacy=True,
        # Audio flows both ways every 30 ms, so a dead link shows up as a recv timeout.
        # Client keepalive pings only added failures on long clips over a flaky link.
        ping_interval=None,
    )
    return conn


def _is_connection_closed(exc: BaseException) -> bool:
    """websockets raises ConnectionClosed* (not OSError) when the server closes the socket."""
    return type(exc).__name__.startswith("ConnectionClosed")


def _closed_error(exc: BaseException) -> KrispApiError:
    rcvd = getattr(exc, "rcvd", None)
    sent = getattr(exc, "sent", None)
    code = getattr(rcvd, "code", None)
    reason = getattr(rcvd, "reason", "") or "connection closed"
    if rcvd is None:
        # No close frame from the server: the connection dropped (network) or our side gave
        # up (for example a keepalive timeout, sent code 1011). Safe to retry.
        sent_code = getattr(sent, "code", None)
        detail = f"connection dropped without a close frame (sent close code {sent_code})"
        return KrispApiError(detail, code="ws_dropped", retryable=True)
    # 1008 = auth, billing or policy problem: not retryable. 1011-1013 = server side: retry.
    return KrispApiError(
        str(reason),
        code=f"ws_close_{code}" if code is not None else "ws_closed",
        retryable=code in (1011, 1012, 1013),
    )


def align_to_input(output: FloatArray, reference: FloatArray, max_lag: int) -> FloatArray:
    """Shift ``output`` so it lines up with ``reference`` (positive lag means output is late)."""
    n = min(len(output), len(reference))
    if n == 0 or max_lag <= 0:
        return output
    a = output[:n].astype(np.float64)
    b = reference[:n].astype(np.float64)
    size = 1 << int(np.ceil(np.log2(2 * n)))
    corr = np.fft.irfft(np.fft.rfft(a, size) * np.conj(np.fft.rfft(b, size)), size)
    lags = np.concatenate([np.arange(0, max_lag + 1), np.arange(-max_lag, 0)])
    values = np.concatenate([corr[: max_lag + 1], corr[size - max_lag :]])
    lag = int(lags[int(np.argmax(np.abs(values)))])
    if lag > 0:
        shifted = np.concatenate([output[lag:], np.zeros(lag, dtype=np.float32)])
    elif lag < 0:
        shifted = np.concatenate([np.zeros(-lag, dtype=np.float32), output[:lag]])
    else:
        shifted = output
    return np.asarray(shifted, dtype=np.float32)


@dataclass
class _StreamResult:
    audio: bytes
    error: BaseException | None = None


class KrispApiEnhancer:
    """Runs a clip through the Krisp Voice Isolation WebSocket API."""

    name = "krisp_api"
    general = True

    def __init__(
        self,
        cfg: KrispApiConfig,
        api_key: str,
        *,
        post: HttpPost = _requests_post,
        connect: WsConnect = _websockets_connect,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._cfg = cfg
        self._clock = clock
        #: Sessions the benchmark runner may run in parallel for this enhancer.
        self.concurrency = cfg.concurrency
        self._tokens = KrispSessionTokens(api_key, cfg, post)
        self._connect = connect
        self._sleep = sleep

    def __repr__(self) -> str:
        return f"KrispApiEnhancer(model={self._cfg.model!r}, api_key=***)"

    # ------------------------------------------------------------------ public API --
    def enhance(self, clip: AudioClip) -> AudioClip:
        sr = self._cfg.sample_rate
        samples = resample(clip.samples, clip.sample_rate, sr)
        pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes()
        cleaned = self._with_retries(lambda: self._stream(pcm), clip.key)
        out = np.frombuffer(cleaned, dtype="<i2").astype(np.float32) / 32768.0
        out = match_length(out, len(samples))
        out = align_to_input(out, samples, int(self._cfg.max_align_ms * sr / 1000))
        back = resample(out, sr, clip.sample_rate)
        return clip.with_samples(match_length(back, len(clip.samples)))

    # ----------------------------------------------------------------- internals --
    def _with_retries(self, action: Callable[[], bytes], what: str) -> bytes:
        last: KrispApiError | None = None
        for attempt in range(1, self._cfg.retries + 1):
            try:
                return action()
            except KrispApiError as exc:
                if not exc.retryable:
                    raise
                last = exc
            except (OSError, TimeoutError) as exc:
                last = KrispApiError(type(exc).__name__, code="network", retryable=True)
            wait = (
                last.retry_after_s
                if last.retry_after_s is not None
                else self._cfg.backoff_s * 2 ** (attempt - 1)
            )
            log.warning(
                "krisp api retry",
                extra={"clip": what, "attempt": attempt, "wait_s": wait, "code": last.code},
            )
            if attempt < self._cfg.retries:
                self._sleep(wait)
        assert last is not None
        raise KrispApiError(
            f"gave up after {self._cfg.retries} attempts: {last}", code=last.code
        ) from None

    def _frames(self, pcm: bytes) -> list[bytes]:
        frame_bytes = self._cfg.sample_rate * self._cfg.frame_ms // 1000 * 2
        frames = [pcm[i : i + frame_bytes] for i in range(0, len(pcm), frame_bytes)]
        if frames and len(frames[-1]) < frame_bytes:
            frames[-1] = frames[-1].ljust(frame_bytes, b"\x00")  # docs: pad with silence
        return frames

    def _stream(self, pcm: bytes) -> bytes:
        token = self._tokens.create()
        ws = self._connect(
            self._cfg.ws_url,
            headers={"Authorization": f"api-key {token}"},
            open_timeout=self._cfg.open_timeout_s,
        )
        try:
            ws.send(voice_isolation_hello(self._cfg))
            try:
                hello = ws.recv(timeout=self._cfg.open_timeout_s)
            except TimeoutError:
                raise KrispApiError(
                    "no hello within timeout", code="timeout", retryable=True
                ) from None
            except Exception as exc:
                if _is_connection_closed(exc):
                    raise _closed_error(exc) from None
                raise
            expect_ready(hello)
            frames = self._frames(pcm)
            return self._exchange(ws, frames)
        finally:
            ws.close()

    def _exchange(self, ws: WsConnection, frames: list[bytes]) -> bytes:
        expected = sum(len(f) for f in frames)
        frame_s = self._cfg.frame_ms / 1000.0
        sent_all = threading.Event()
        sender_error: list[BaseException] = []

        def _send() -> None:
            try:
                # Absolute schedule: sleeping a fixed 30 ms per frame drifts to about 1.14x
                # real time (send and sleep overhead add up), so aim at start + n frames.
                start = self._clock()
                for n, frame in enumerate(frames, start=1):
                    ws.send(frame)
                    if self._cfg.pace > 0:
                        wait = start + n * frame_s * self._cfg.pace - self._clock()
                        if wait > 0:
                            self._sleep(wait)
            except BaseException as exc:  # surfaced in the caller thread
                sender_error.append(exc)
            finally:
                sent_all.set()

        sender = threading.Thread(target=_send, name="krisp-sender", daemon=True)
        sender.start()
        received = bytearray()
        try:
            while len(received) < expected:
                try:
                    message = ws.recv(timeout=self._cfg.recv_timeout_s)
                except TimeoutError:
                    if sent_all.is_set():
                        break  # nothing more is coming
                    continue
                except Exception as exc:
                    if not _is_connection_closed(exc):
                        raise
                    if len(received) >= expected // 2:
                        break  # closed after most audio came back
                    raise _closed_error(exc) from None
                if isinstance(message, bytes):
                    received.extend(message)
                    continue
                decode_control(message)
        finally:
            sender.join(timeout=self._cfg.recv_timeout_s)
        if sender_error:
            failure = sender_error[0]
            if isinstance(failure, KrispApiError):
                raise failure
            raise KrispApiError(
                f"send failed: {type(failure).__name__}", code="network", retryable=True
            )
        if not received:
            raise KrispApiError("no audio came back", code="empty_response", retryable=True)
        if len(received) < expected * self._cfg.min_return_ratio:
            # never hand back (and cache) a truncated clip as if it were complete
            raise KrispApiError(
                f"only {len(received)} of {expected} bytes came back",
                code="short_response",
                retryable=True,
            )
        if len(received) < expected:
            log.warning(
                "krisp api returned slightly less audio than sent",
                extra={"sent_bytes": expected, "received_bytes": len(received)},
            )
        return bytes(received)


@ENHANCERS.register("krisp_api")
def _factory(**kwargs: Any) -> KrispApiEnhancer:
    return KrispApiEnhancer(**kwargs)
