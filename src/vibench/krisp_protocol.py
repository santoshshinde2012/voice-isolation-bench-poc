"""Shared authentication and message handling for Krisp Cloud Voice Isolation."""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any, Protocol

from vibench.picker_config import KrispApiConfig

OFFLINE_ENV = "VIBENCH_KRISP_OFFLINE"


def offline(env: Mapping[str, str]) -> bool:
    """Whether benchmarks and picks must replay saved Krisp API output only."""
    return env.get(OFFLINE_ENV, "").strip().lower() in ("1", "true", "yes")


# error codes the docs mark as safe to retry (session-level)
_RETRYABLE_CODES = frozenset(
    {
        "internal_server_error",
        "upstream_connection_failed",
        "upstream_initialization_failed",
        "service_shutting_down",
        "capacity_exhausted",
        "model_unavailable",
        "CACHE_UNAVAILABLE",
        # seen live (HTTP 403 in the error payload) when parallel sessions exceed the plan's
        # limit; waiting for a session to finish clears it
        "concurrency_limit_exceeded",
    }
)


class KrispApiError(RuntimeError):
    """A clear, key-free error from the Krisp API."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "unknown",
        status: int | None = None,
        retryable: bool = False,
        retry_after_s: float | None = None,
        request_id: str | None = None,
    ) -> None:
        detail = f"Krisp API error {code}"
        if status is not None:
            detail += f" (HTTP {status})"
        detail += f": {message}"
        if request_id:
            detail += f" [request_id {request_id}]"
        super().__init__(detail)
        self.code = code
        self.status = status
        self.retryable = retryable
        self.retry_after_s = retry_after_s
        self.request_id = request_id


class HttpResponse(Protocol):
    status_code: int

    def json(self) -> Any: ...


class HttpPost(Protocol):
    def __call__(
        self, url: str, *, json: Mapping[str, Any], headers: Mapping[str, str], timeout: float
    ) -> HttpResponse: ...


def _requests_post(
    url: str, *, json: Mapping[str, Any], headers: Mapping[str, str], timeout: float
) -> HttpResponse:
    import requests

    resp: HttpResponse = requests.post(url, json=dict(json), headers=dict(headers), timeout=timeout)
    return resp


def error_from_payload(payload: Mapping[str, Any]) -> KrispApiError:
    """Build an error from a WebSocket ``{"type": "error"}`` message."""
    info = payload.get("error") or {}
    details = info.get("details") or {}
    code = str(info.get("code", "unknown"))
    retry_ms = details.get("retry_after_ms")
    retryable = bool(details.get("retryable", code in _RETRYABLE_CODES))
    return KrispApiError(
        str(info.get("message", "no message")),
        code=code,
        status=info.get("status_code"),
        retryable=retryable,
        retry_after_s=float(retry_ms) / 1000.0 if retry_ms is not None else None,
        request_id=payload.get("request_id"),
    )


class KrispSessionTokens:
    """Creates short-lived session tokens from the API key (Authentication page)."""

    def __init__(self, api_key: str, cfg: KrispApiConfig, post: HttpPost = _requests_post) -> None:
        if not api_key:
            raise ValueError(f"{cfg.api_key_env} is empty")
        self._api_key = api_key
        self._cfg = cfg
        self._post = post

    def __repr__(self) -> str:
        return "KrispSessionTokens(api_key=***)"

    def create(self) -> str:
        try:
            resp = self._post(
                self._cfg.token_url,
                json={"usage_type": "viva", "expiration_ttl": self._cfg.token_ttl_min},
                headers={
                    "Authorization": f"api-key {self._api_key}",
                    "Content-Type": "application/json",
                },
                timeout=self._cfg.http_timeout_s,
            )
        except OSError as exc:  # requests' errors subclass OSError
            raise KrispApiError(
                f"token request failed: {type(exc).__name__}", code="network", retryable=True
            ) from None
        try:
            body: Any = resp.json()
        except ValueError:
            body = {}
        if resp.status_code != 200 or not isinstance(body, dict) or body.get("code") != 0:
            code = str(body.get("error_code", "unknown")) if isinstance(body, dict) else "unknown"
            message = str(body.get("message", "token request rejected")) if body else "no body"
            raise KrispApiError(
                message,
                code=code,
                status=resp.status_code,
                retryable=code in _RETRYABLE_CODES or resp.status_code >= 500,
                request_id=body.get("req_id") if isinstance(body, dict) else None,
            )
        token = (body.get("data") or {}).get("session_key")
        if not token:
            raise KrispApiError("response has no data.session_key", code="bad_response")
        return str(token)


def voice_isolation_hello(cfg: KrispApiConfig) -> str:
    return json.dumps(
        {
            "model": cfg.model,
            "sample_rate": cfg.sample_rate,
            "suppression_level": cfg.suppression_level,
        }
    )


def decode_control(message: str | bytes) -> Mapping[str, Any]:
    """Decode a gateway control message and surface a structured provider error."""
    if isinstance(message, bytes):
        raise KrispApiError("expected a JSON response, got binary", code="bad_response")
    try:
        payload = json.loads(message)
    except ValueError as exc:
        raise KrispApiError("invalid JSON response", code="bad_response") from exc
    if not isinstance(payload, dict):
        raise KrispApiError("expected a JSON object", code="bad_response")
    if payload.get("type") == "error":
        raise error_from_payload(payload)
    return payload


def expect_ready(message: str | bytes) -> None:
    payload = decode_control(message)
    if payload.get("type") != "ready":
        raise KrispApiError(f"unexpected hello type {payload.get('type')!r}")
