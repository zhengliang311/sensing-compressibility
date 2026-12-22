"""Plan C: submodular greedy sensor selection (Krause-Singh-Guestrin 2008).

Per 立项书 §4.2 Theorem 2 (line 158-170):

    max_{S, |S|=k}  F(S) = I(X_S; X_(V\\S))

Under the Gaussian-process assumption, F(·) is approximately submodular
(Krause 2008 Theorems 4-5; Bian et al. 2017 for the non-submodular bound).
The Nemhauser-Wolsey-Fisher (1978) analysis then guarantees that the greedy
algorithm output S_greedy achieves

    F(S_greedy) >= (1 - 1/e) F(S*) - k*gamma

where gamma is the submodularity-deviation constant.

We implement two greedy variants:

  entropy_greedy(X, k):
    F_ent(S) = H(X_S) = (1/2) log |Sigma_{S,S}| + const
    Greedy increment: argmax_{v not in S}  log sigma^2_{v|S}
    "Uncertainty sampling": picks the most uncertain unselected node given S.

  mi_greedy(X, k):
    F_mi(S) = I(X_S; X_{V\\S})
    Greedy increment per Krause Theorem 5:
       argmax_{v not in S}  log[ sigma^2_{v|S} / sigma^2_{v | V\\(S U {v})} ]
    Picks v that maximally informs the unselected set. Strictly submodular under
    a regularity condition; this is the "recommended main" Plan-C algorithm in
    Krause 2008 §3.2.

Both functions take a (T, N) signal matrix (rows = timesteps, cols = sensors,
already mean-centered) and return an index array of length k giving the order
in which sensors are selected.
"""

from __future__ import annotations

import numpy as np

try:
    from tqdm.auto import tqdm as _tqdm
except Exception:  # pragma: no cover
    _tqdm = None


def _progress(iterable, *, enabled: bool, **kwargs):
    if enabled and _tqdm is not None:
        return _tqdm(iterable, **kwargs)
    return iterable


def _build_covariance(X: np.ndarray, ridge: float = 1e-8) -> np.ndarray:
    """Empirical covariance Sigma = (1/T) X^T X with a small diagonal ridge.

    The ridge keeps Sigma positive-definite even when N >= T (which happens
    e.g. for TAMU N=2000 with T=2016: borderline) or when columns are nearly
    constant (e.g. some buses with very low load variability).
    """
    T = X.shape[0]
    Sigma = (X.T @ X) / max(T - 1, 1)
    Sigma = Sigma + ridge * np.eye(Sigma.shape[0])
    return Sigma


def entropy_greedy(
    X: np.ndarray,
    k: int,
    ridge: float = 1e-6,
    return_diagnostics: bool = False,
    progress: bool = False,
    desc: str | None = None,
):
    """Greedy maximisation of H(X_S) (Krause 2008 baseline).

    At step t the score for candidate v is the conditional variance
        sigma^2_{v|S_t} = Sigma[v,v] - Sigma[v,S_t] @ inv(Sigma[S_t,S_t]) @ Sigma[S_t,v]
    which is computed efficiently via a Cholesky downdate; we use the
    closed form here (O(k^3) per step, O(N k^3) total) which is fine for
    N <= 5000.

    Parameters
    ----------
    X : ndarray (T, N)
        Mean-centered signal matrix.
    k : int
        Number of sensors to select.
    ridge : float
        Small diagonal ridge for numerical stability.
    return_diagnostics : bool
        If True, also return the trajectory of conditional variances.

    Returns
    -------
    S : ndarray (k,)
        Selected sensor indices, in the order picked.
    (optional) variances : ndarray (k,)
        sigma^2_{v_t|S_{t-1}} at each greedy step.
    """
    Sigma = _build_covariance(X, ridge=ridge)
    N = Sigma.shape[0]
    if k > N:
        raise ValueError(f"k={k} exceeds N={N}")

    selected: list[int] = []
    available = np.ones(N, dtype=bool)
    cond_var = np.diag(Sigma).copy()    # at step 0, sigma^2_{v|empty} = Sigma[v,v]
    diags: list[float] = []

    for t in _progress(range(k), enabled=progress, total=k, desc=desc or "entropy_greedy", unit="step"):
        cv = cond_var.copy()
        cv[~available] = -np.inf
        v = int(np.argmax(cv))
        selected.append(v)
        diags.append(float(cv[v]))
        available[v] = False
        if t == k - 1:
            break

        # Downdate cond_var for remaining nodes.
        # After selecting v with current cond_var sigma^2_{v|S_old},
        # new variances satisfy:
        #     sigma^2_{u | S_old U {v}} = sigma^2_{u | S_old}
        #         - (Sigma[u,v|S_old])^2 / sigma^2_{v|S_old}
        # We track the residual "Schur-complement" Sigma vs. selected.
        # Equivalent: maintain the residual matrix R where R[u,w] = Sigma[u,w|S_old]
        # and update R after each pick. We do this via a column update for memory.
        if t == 0:
            R = Sigma.copy()
        # column of v in current residual
        rv = R[:, v].copy()
        sv = R[v, v]
        if sv <= ridge * 10:           # near-zero pivot, skip update (degenerate)
            continue
        R = R - np.outer(rv, rv) / sv
        cond_var = np.diag(R).copy()
        cond_var[~available] = -np.inf

    S = np.array(selected, dtype=int)
    if return_diagnostics:
        return S, np.array(diags, dtype=float)
    return S


def mi_greedy(
    X: np.ndarray,
    k: int,
    ridge: float = 1e-6,
    return_diagnostics: bool = False,
    progress: bool = False,
    desc: str | None = None,
):
    """Greedy maximisation of I(X_S; X_{V\\S}) (Krause 2008 section 3.2).

    This is the same Gaussian MI-greedy objective as the reference
    implementation, but it maintains the inverse over the unselected set by
    exact Schur downdates after each selected sensor. That avoids recomputing a
    dense inverse at every greedy step and keeps checkpointed large-scale runs
    tractable.
    """
    Sigma = _build_covariance(X, ridge=ridge)
    N = Sigma.shape[0]
    if k > N - 1:
        raise ValueError(f"k={k} requires k <= N-1 = {N-1}")

    selected: list[int] = []
    available = np.ones(N, dtype=bool)
    avail_idx = np.arange(N)

    R_S = Sigma.copy()
    Inv_avail = np.linalg.inv(Sigma + ridge * np.eye(N))

    gains: list[float] = []
    for t in _progress(range(k), enabled=progress, total=k, desc=desc or "mi_greedy", unit="step"):
        var_given_S = np.diag(R_S)[avail_idx]
        var_given_complement = 1.0 / np.maximum(np.diag(Inv_avail), ridge)

        delta = 0.5 * (
            np.log(np.maximum(var_given_S, ridge))
            - np.log(np.maximum(var_given_complement, ridge))
        )
        v_local = int(np.argmax(delta))
        v = int(avail_idx[v_local])
        selected.append(v)
        gains.append(float(delta[v_local]))
        available[v] = False

        rv = R_S[:, v].copy()
        sv = R_S[v, v]
        if sv > ridge * 10:
            R_S = R_S - np.outer(rv, rv) / sv

        if t == k - 1:
            break

        keep = np.ones(len(avail_idx), dtype=bool)
        keep[v_local] = False
        alpha = Inv_avail[v_local, v_local]
        if abs(alpha) <= ridge:
            sub = Sigma[np.ix_(avail_idx[keep], avail_idx[keep])] + ridge * np.eye(int(keep.sum()))
            Inv_avail = np.linalg.pinv(sub)
        else:
            beta = Inv_avail[keep, v_local]
            gamma = Inv_avail[np.ix_(keep, keep)]
            Inv_avail = gamma - np.outer(beta, beta) / alpha
            Inv_avail = 0.5 * (Inv_avail + Inv_avail.T)
        avail_idx = avail_idx[keep]

    S = np.array(selected, dtype=int)
    if return_diagnostics:
        return S, np.array(gains, dtype=float)
    return S

