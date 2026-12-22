"""Uniform random sampling (trivial baseline)."""

from __future__ import annotations

import numpy as np


def random_selection(
    N: int, k: int, rng: np.random.Generator | None = None
) -> np.ndarray:
    rng = rng or np.random.default_rng()
    return rng.choice(N, size=k, replace=False)
