"""Repository paths for the static bundle and the shipped demo run."""

from __future__ import annotations

from pathlib import Path


def repo_root() -> Path:
    """Project root (the directory that contains ``src`` and ``web``)."""
    return Path(__file__).resolve().parents[4]


def demo_dir() -> Path:
    """Pre-exported run JSON and synthetic listen clips. No backend required."""
    return repo_root() / "web" / "public" / "demo"


def dist_dir() -> Path:
    """Vite build output served by ``vibench app``."""
    return repo_root() / "web" / "dist"
