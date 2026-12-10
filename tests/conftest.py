from __future__ import annotations

import numpy as np
import pytest

SR = 16000


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(0)


@pytest.fixture
def tone(rng: np.random.Generator) -> np.ndarray:
    t = np.arange(SR) / SR
    return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
