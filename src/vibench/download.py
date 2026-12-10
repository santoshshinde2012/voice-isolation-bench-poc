"""HTTP downloads with retries and exponential backoff."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

import requests

from vibench.config import DownloadConfig

log = logging.getLogger(__name__)
T = TypeVar("T")


class DownloadError(RuntimeError):
    pass


def with_retries(action: Callable[[], T], cfg: DownloadConfig, what: str) -> T:
    """Run ``action`` up to ``cfg.retries`` times with exponential backoff."""
    last: Exception | None = None
    for attempt in range(1, cfg.retries + 1):
        try:
            return action()
        except Exception as exc:  # network and server errors are retried
            last = exc
            wait = cfg.backoff_s * (2 ** (attempt - 1))
            log.warning(
                "retrying",
                extra={"what": what, "attempt": attempt, "wait_s": wait, "error": str(exc)},
            )
            if attempt < cfg.retries:
                time.sleep(wait)
    raise DownloadError(f"failed after {cfg.retries} attempts: {what}") from last


def download_file(url: str, dest: Path, cfg: DownloadConfig) -> Path:
    """Download ``url`` to ``dest`` atomically. Skips work when ``dest`` already exists."""
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".part")

    def _get() -> Path:
        with requests.get(url, stream=True, timeout=cfg.timeout_s) as resp:
            resp.raise_for_status()
            with tmp.open("wb") as handle:
                for chunk in resp.iter_content(chunk_size=1 << 20):
                    handle.write(chunk)
        tmp.replace(dest)
        return dest

    log.info("download", extra={"url": url, "dest": str(dest)})
    return with_retries(_get, cfg, url)


def get_json(url: str, params: dict[str, str | int], cfg: DownloadConfig) -> object:
    def _get() -> object:
        resp = requests.get(url, params=params, timeout=cfg.timeout_s)
        resp.raise_for_status()
        return resp.json()

    return with_retries(_get, cfg, url)
