"""GSP-based optimal sampling set selection.

Greedy E-optimal maximises sigma_min(U_r[S, :]); greedy D-optimal maximises
log det(U_r[S, :]^T U_r[S, :]). Both are the classical Chen 2015 / Anis-Gadde
2016 baselines; the log-det variant is also a submodular objective
(Nemhauser-Wolsey-Fisher 1978) so it doubles as Theorem 2's greedy bound.
"""

from __future__ import annotations

import numpy as np


def e_optimal_selection(U_r: np.ndarray, k: int) -> np.ndarray:
    """Greedy maximisation of sigma_min(U_r[S, :]) over |S| up to k."""
    N, r = U_r.shape
    if k < r:
        raise ValueError(f"k={k} < r={r}: cannot preserve bandlimited recovery")
    selected: list[int] = []
    remaining = list(range(N))
    for _ in range(k):
        best_v, best_score = -1, -np.inf
        for v in remaining:
            M = U_r[selected + [v]]
            s = np.linalg.svd(M, compute_uv=False)
            # until we have r samples, sigma_min is ill-defined; use last singular value
            score = float(s[-1]) if len(s) >= r else float(np.sum(s))
            if score > best_score:
                best_score, best_v = score, v
        selected.append(best_v)
        remaining.remove(best_v)
    return np.array(selected, dtype=int)


def d_optimal_selection(U_r: np.ndarray, k: int, eps: float = 1e-12) -> np.ndarray:
    """Greedy maximisation of log det(U_r[S, :]^T U_r[S, :] + eps I)."""
    N, r = U_r.shape
    selected: list[int] = []
    remaining = list(range(N))
    eye = eps * np.eye(r)
    for _ in range(k):
        best_v, best_score = -1, -np.inf
        for v in remaining:
            M = U_r[selected + [v]]
            sign, logdet = np.linalg.slogdet(M.T @ M + eye)
            score = float(logdet) if sign > 0 else -np.inf
            if score > best_score:
                best_score, best_v = score, v
        selected.append(best_v)
        remaining.remove(best_v)
    return np.array(selected, dtype=int)
