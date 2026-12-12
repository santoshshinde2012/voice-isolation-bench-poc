from __future__ import annotations

import json
import logging
import time
from collections.abc import Mapping
from typing import Any

import numpy as np
import pytest

from vibench.audio import AudioClip
from vibench.enhancers import krisp_api
from vibench.enhancers.krisp_api import (
    KrispApiEnhancer,
    KrispApiError,
    KrispSessionTokens,
    align_to_input,
)
from vibench.picker_config import KrispApiConfig

API_KEY = "sk-test-secret-123"
SESSION = "session_key_abc"


class FakeResponse:
    def __init__(self, status: int, body: Any) -> None:
        self.status_code = status
        self._body = body

    def json(self) -> Any:
        return self._body


class FakePost:
    def __init__(self, *responses: FakeResponse) -> None:
        self.responses = list(responses)
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self, url: str, *, json: Mapping[str, Any], headers: Mapping[str, str], timeout: float
    ) -> FakeResponse:
        self.calls.append({"url": url, "json": dict(json), "headers": dict(headers)})
        return self.responses.pop(0) if len(self.responses) > 1 else self.responses[0]


def ok_token() -> FakeResponse:
    return FakeResponse(
        200,
        {"code": 0, "message": "Success", "data": {"session_key": SESSION, "type": "session"}},
    )


class FakeWs:
    """Echoes each 30 ms binary frame back at half amplitude, like a mild suppressor."""

    def __init__(self, hello: dict[str, Any] | None = None, error_after: int | None = None) -> None:
        self.hello_reply = hello or {"type": "ready", "request_id": "r1"}
        self.sent_text: list[str] = []
        self.sent_frames: list[bytes] = []
        self.inbox: list[str | bytes] = []
        self.closed = False
        self.error_after = error_after

    def send(self, message: str | bytes) -> None:
        if isinstance(message, str):
            self.sent_text.append(message)
            self.inbox.append(json.dumps(self.hello_reply))
            return
        self.sent_frames.append(message)
        if self.error_after is not None and len(self.sent_frames) > self.error_after:
            self.inbox.append(
                json.dumps(
                    {
                        "type": "error",
                        "request_id": "r1",
                        "error": {
                            "code": "invalid_frame_duration",
                            "status_code": 400,
                            "message": "Expected 30 ms",
                            "details": {"retryable": False},
                        },
                    }
                )
            )
            return
        pcm = np.frombuffer(message, dtype="<i2") // 2
        self.inbox.append(pcm.astype("<i2").tobytes())

    def recv(self, timeout: float | None = None) -> str | bytes:
        # Block up to the caller's timeout so a slow sender thread is not a false timeout.
        deadline = time.monotonic() + (0.0 if timeout is None else timeout)
        while not self.inbox:
            if time.monotonic() >= deadline:
                raise TimeoutError
            time.sleep(0.001)
        return self.inbox.pop(0)

    def close(self) -> None:
        self.closed = True


class FakeConnect:
    def __init__(self, *sockets: FakeWs) -> None:
        self.sockets = list(sockets)
        self.calls: list[dict[str, Any]] = []

    def __call__(self, url: str, *, headers: Mapping[str, str], open_timeout: float) -> FakeWs:
        self.calls.append({"url": url, "headers": dict(headers)})
        return self.sockets.pop(0)


CFG = KrispApiConfig(pace=0.0, recv_timeout_s=0.5, backoff_s=0.0, max_align_ms=0.0)


def clip(seconds: float = 0.1) -> AudioClip:
    t = np.arange(int(16000 * seconds)) / 16000
    return AudioClip("c", (0.5 * np.sin(2 * np.pi * 200 * t)).astype(np.float32), 16000)


def test_documented_flow_token_then_hello_then_30ms_frames() -> None:
    post, ws = FakePost(ok_token()), FakeWs()
    connect = FakeConnect(ws)
    enh = KrispApiEnhancer(CFG, API_KEY, post=post, connect=connect, sleep=lambda _s: None)
    src = clip(0.1)  # 1600 samples = 3 full frames + a 10 ms remainder
    out = enh.enhance(src)

    (token_call,) = post.calls
    assert token_call["url"] == "https://api.developers.krisp.ai/v2/sdk/tokens/session"
    assert token_call["headers"]["Authorization"] == f"api-key {API_KEY}"
    assert token_call["json"] == {"usage_type": "viva", "expiration_ttl": 5}

    (ws_call,) = connect.calls
    assert ws_call["url"] == "wss://streaming.krisp.ai/voice-isolation"
    assert ws_call["headers"] == {"Authorization": f"api-key {SESSION}"}  # session token only
    assert json.loads(ws.sent_text[0]) == {
        "model": "VIVA-tel",
        "sample_rate": 16000,
        "suppression_level": 100.0,
    }
    assert [len(f) for f in ws.sent_frames] == [960, 960, 960, 960]  # last frame padded
    assert ws.closed
    assert len(out.samples) == len(src.samples)
    assert np.allclose(out.samples, src.samples / 2, atol=2e-4)


def test_server_error_on_hello_is_clear_and_not_retried() -> None:
    hello = {
        "type": "error",
        "request_id": "r9",
        "error": {"code": "unauthorized", "status_code": 403, "message": "token expired"},
    }
    connect = FakeConnect(FakeWs(hello))
    enh = KrispApiEnhancer(CFG, API_KEY, post=FakePost(ok_token()), connect=connect)
    with pytest.raises(KrispApiError, match=r"unauthorized \(HTTP 403\): token expired"):
        enh.enhance(clip())
    assert len(connect.calls) == 1


def test_retryable_error_is_retried_then_succeeds() -> None:
    busy = {
        "type": "error",
        "error": {
            "code": "capacity_exhausted",
            "status_code": 503,
            "message": "busy",
            "details": {"retryable": True, "retry_after_ms": 5},
        },
    }
    waits: list[float] = []
    connect = FakeConnect(FakeWs(busy), FakeWs())
    enh = KrispApiEnhancer(
        CFG, API_KEY, post=FakePost(ok_token()), connect=connect, sleep=waits.append
    )
    out = enh.enhance(clip())
    assert len(connect.calls) == 2 and waits[0] == pytest.approx(0.005)
    assert len(out.samples) == len(clip().samples)


def test_mid_stream_error_raises() -> None:
    connect = FakeConnect(FakeWs(error_after=1))
    enh = KrispApiEnhancer(CFG, API_KEY, post=FakePost(ok_token()), connect=connect)
    with pytest.raises(KrispApiError, match="invalid_frame_duration"):
        enh.enhance(clip())


def test_token_errors_follow_documented_shape() -> None:
    post = FakePost(
        FakeResponse(
            401,
            {"code": 1, "error_code": "AUTH_API_KEY_INVALID", "message": "bad key", "req_id": "q"},
        )
    )
    with pytest.raises(KrispApiError, match="AUTH_API_KEY_INVALID") as info:
        KrispSessionTokens(API_KEY, CFG, post).create()
    assert not info.value.retryable
    assert API_KEY not in str(info.value)


def test_cache_unavailable_token_error_is_retryable() -> None:
    post = FakePost(FakeResponse(502, {"code": 1, "error_code": "CACHE_UNAVAILABLE"}))
    with pytest.raises(KrispApiError) as info:
        KrispSessionTokens(API_KEY, CFG, post).create()
    assert info.value.retryable


def test_key_is_never_shown(caplog: pytest.LogCaptureFixture) -> None:
    enh = KrispApiEnhancer(CFG, API_KEY, post=FakePost(ok_token()), connect=FakeConnect(FakeWs()))
    caplog.set_level(logging.DEBUG)
    enh.enhance(clip())
    assert API_KEY not in repr(enh)
    assert API_KEY not in caplog.text and SESSION not in caplog.text


def test_empty_key_is_rejected() -> None:
    with pytest.raises(ValueError, match="KRISP_API_KEY"):
        KrispSessionTokens("", CFG)


def test_align_to_input_removes_constant_delay() -> None:
    rng = np.random.default_rng(1)
    ref = rng.standard_normal(4000).astype(np.float32)
    late = np.concatenate([np.zeros(48, dtype=np.float32), ref[:-48]])
    fixed = align_to_input(late, ref, 160)
    assert np.allclose(fixed[:-48], ref[:-48])


def test_pacing_follows_an_absolute_schedule_without_drift() -> None:
    """Each frame is due at n x 30 ms from the start, even when sends take time."""
    now = [0.0]
    waits: list[float] = []

    def sleep(seconds: float) -> None:
        waits.append(seconds)
        now[0] += seconds

    class SlowWs:
        def send(self, message: object) -> None:
            now[0] += 0.005  # each send costs 5 ms

        def recv(self, timeout: float | None = None) -> bytes:
            raise TimeoutError

        def close(self) -> None:
            pass

    enh = KrispApiEnhancer(KrispApiConfig(pace=1.0), API_KEY, sleep=sleep, clock=lambda: now[0])
    with pytest.raises(KrispApiError):  # nothing comes back from this stub
        enh._exchange(SlowWs(), [b"\0" * 960] * 10)
    assert now[0] == pytest.approx(0.3)  # ten 30 ms frames end exactly on schedule


def test_websocket_connect_opts_into_legacy_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from websockets.sync import client

    seen: dict[str, object] = {}

    def fake_connect(url: str, **kwargs: object) -> object:
        seen.update(kwargs)
        return object()

    monkeypatch.setattr(client, "connect", fake_connect)
    krisp_api._websockets_connect("wss://example.invalid", headers={}, open_timeout=1.0)
    assert seen["legacy"] is True


def test_concurrency_limit_is_retryable() -> None:
    err = krisp_api.error_from_payload(
        {
            "type": "error",
            "error": {
                "code": "concurrency_limit_exceeded",
                "status_code": 403,
                "message": "Concurrent session limit reached.",
            },
        }
    )
    assert err.retryable and err.status == 403


class _DropAfter(FakeWs):
    """Echoes ``keep`` frames, then nothing more comes back (a stalled or dropped link)."""

    def __init__(self, keep: int) -> None:
        super().__init__()
        self.keep = keep

    def send(self, message: str | bytes) -> None:
        if isinstance(message, bytes) and len(self.sent_frames) >= self.keep:
            self.sent_frames.append(message)
            return
        super().send(message)


def test_truncated_response_is_retried_never_returned() -> None:
    clip = AudioClip("c", np.full(16000, 0.2, dtype=np.float32), 16000)
    good = FakeWs()
    connect = FakeConnect(_DropAfter(keep=5), good)
    enh = KrispApiEnhancer(
        CFG, API_KEY, post=FakePost(ok_token()), connect=connect, sleep=lambda _s: None
    )
    out = enh.enhance(clip)
    assert len(connect.calls) == 2  # first, truncated session was retried
    assert np.allclose(out.samples[100:-100], 0.1, atol=1e-3)


def test_drop_without_close_frame_is_retryable() -> None:
    class ClosedError(Exception):
        rcvd = None

        class sent:  # noqa: N801 - mimics websockets' Close object
            code = 1011

    ClosedError.__name__ = "ConnectionClosedError"
    err = krisp_api._closed_error(ClosedError())
    assert err.retryable and err.code == "ws_dropped" and "1011" in str(err)


def test_websocket_connect_disables_client_pings(monkeypatch: pytest.MonkeyPatch) -> None:
    from websockets.sync import client

    seen: dict[str, object] = {}
    monkeypatch.setattr(client, "connect", lambda url, **kw: seen.update(kw) or object())
    krisp_api._websockets_connect("wss://example.invalid", headers={}, open_timeout=1.0)
    assert seen["ping_interval"] is None
