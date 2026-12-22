"""BLUE / kriging reconstruction from a selected subset of sensors.

Given X (T, N) and a selection S (subset of sensor indices), the Best Linear
Unbiased Estimator of X[V\\S] from X[S] under the Gaussian-process model is

    X_hat[V\\S, t] = Sigma[V\\S, S] @ inv(Sigma[S, S]) @ X[S, t]

This is just kriging / Gaussian-process regression at the selected covariance.
We then measure reconstruction quality via the per-node R^2 averaged over
unselected nodes.

For Stage 2 evaluation we sweep k over {5%, 10%, 20%, 50%} of N (mirroring the
proposal §5.5 module E "六维评估" five thresholds) and plot reconstruction R^2
vs k for each algorithm (Plan B GSP / Plan C greedy / random baseline).
"""

from __future__ import annotations

from typing import Callable

import numpy as np


def blue_reconstruct(
    X: np.ndarray,
    S: np.ndarray,
    Sigma: np.ndarray | None = None,
    ridge: float = 1e-6,
) -> np.ndarray:
    """Reconstruct X[V\\S, :] from X[S, :] via BLUE.

    Parameters
    ----------
    X : ndarray (T, N)
        Mean-centered signal.
    S : ndarray (k,)
        Selected sensor indices.
    Sigma : ndarray (N, N), optional
        Empirical covariance; if None, computed from X.
    ridge : float
        Diagonal regulariser for Sigma[S,S]^{-1}.

    Returns
    -------
    X_hat : ndarray (T, N)
        Reconstructed signal. Columns in S equal X[:, S]; columns in V\\S are
        BLUE-predicted from X[:, S].
    """
    T, N = X.shape
    if Sigma is None:
        Sigma = (X.T @ X) / max(T - 1, 1)
    S = np.asarray(S, dtype=int)
    notS = np.setdiff1d(np.arange(N), S, assume_unique=False)

    Sigma_SS = Sigma[np.ix_(S, S)] + ridge * np.eye(len(S))
    Sigma_NS = Sigma[np.ix_(notS, S)]
    # Predictor: X[notS, t] = (Sigma_NS @ inv(Sigma_SS)) @ X[S, t]
    K = np.linalg.solve(Sigma_SS, X[:, S].T).T          # shape (T, k)
    X_hat = np.empty_like(X)
    X_hat[:, S] = X[:, S]
    X_hat[:, notS] = K @ Sigma_NS.T                     # shape (T, |notS|)
    return X_hat


def reconstruction_r2(
    X: np.ndarray,
    X_hat: np.ndarray,
    indices: np.ndarray | None = None,
) -> float:
    """Average R^2 over the requested column indices (defaults to all)."""
    if indices is None:
        indices = np.arange(X.shape[1])
    indices = np.asarray(indices, dtype=int)
    if len(indices) == 0:
        return 1.0
    Xt = X[:, indices]
    Ht = X_hat[:, indices]
    ss_res = ((Xt - Ht) ** 2).sum(axis=0)
    ss_tot = (Xt ** 2).sum(axis=0) + 1e-12
    r2_per_col = 1.0 - ss_res / ss_tot
    return float(r2_per_col.mean())


def evaluate_selection_curve(
    X: np.ndarray,
    selector: Callable[[np.ndarray, int], np.ndarray],
    k_grid: list[int],
    Sigma: np.ndarray | None = None,
    ridge: float = 1e-6,
) -> dict:
    """Run a selector for each k in k_grid; report unselected-set R^2 at each k.

    The selector returns sensors in greedy order; we re-use the prefix
    selector(X, k_max)[:k] for each smaller k (no need to re-run).

    Returns
    -------
    dict with keys:
      'k'       : list[int]              k values evaluated
      'S_full'  : ndarray (k_max,)       full ordered selection
      'r2_unsel': ndarray (len(k_grid),) reconstruction R^2 of V\\S_k
      'r2_all'  : ndarray (len(k_grid),) reconstruction R^2 over all N nodes
                                          (S included; trivially R^2=1 there)
    """
    if Sigma is None:
        Sigma = (X.T @ X) / max(X.shape[0] - 1, 1)
    k_max = max(k_grid)
    S_full = np.asarray(selector(X, k_max), dtype=int)

    r2_unsel: list[float] = []
    r2_all: list[float] = []
    for k in k_grid:
        Sk = S_full[:k]
        notSk = np.setdiff1d(np.arange(X.shape[1]), Sk)
        X_hat = blue_reconstruct(X, Sk, Sigma=Sigma, ridge=ridge)
        r2_unsel.append(reconstruction_r2(X, X_hat, indices=notSk))
        r2_all.append(reconstruction_r2(X, X_hat))
    return {
        "k": list(k_grid),
        "S_full": S_full,
        "r2_unsel": np.array(r2_unsel, dtype=float),
        "r2_all":   np.array(r2_all,   dtype=float),
    }


def random_baseline(X: np.ndarray, k: int, seed: int = 0) -> np.ndarray:
    """Random sensor selection — pure baseline. Returns array of length k."""
    rng = np.random.default_rng(seed)
    return rng.permutation(X.shape[1])[:k]
