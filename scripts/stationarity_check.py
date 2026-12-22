"""Empirical-covariance stationarity check for Stage 2.

Stage 2 fits an empirical covariance Sigma_hat from the full time series and
evaluates the linear-MMSE reconstruction R^2 on the same time series.  The
implicit statistical concern is whether Sigma_hat overfits to a particular
T-step window (i.e., is the underlying covariance non-stationary?).  If the
covariance is approximately stationary, in-sample R^2 differs from
out-of-sample R^2 only by O(1/sqrt(T)) finite-sample noise, and Stage 2
numbers are safely interpretable as population-level linear-MMSE residuals.

This script verifies stationarity directly: for each system, split the time
series in two halves and compare the empirical covariance estimates.

Three diagnostics are reported:
  (a) relative Frobenius difference  ||Sigma_1 - Sigma_2||_F / ||Sigma_full||_F
  (b) matrix-flattened Pearson correlation between Sigma_1 and Sigma_2
  (c) mean relative top-r* eigenvalue difference  (r* from Stage 1 at eps=0.20)

Plus an end-to-end cross-window R^2 check: pick k=0.2N sensors via MI-greedy
on Sigma_1, then evaluate linear-MMSE R^2 on the second half using Sigma_1
versus the in-sample R^2 from the full Sigma_full.  If stationary, these are
within ~2-3 pp.

Output: figures/stationarity/stationarity_check.csv
"""
from __future__ import annotations
import pickle
import time
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "stationarity"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# (label, cache_filename, N, r*_at_eps_0.20)  --- r* from STAGE1 multilayer best
SYSTEMS = [
    ("EPA CA",       "epa_ca_2024_N103.pkl",          103,   34),
    ("EPA US 2024",  "epa_us_2024_N807.pkl",          807,   258),
    ("EPA US 18-24", "epa_us_multiyear_N689.pkl",     689,   131),
    ("PeMS L0",      "pems_fwy101_N673.pkl",          673,   1),
    ("PeMS D4 L1",   "pems_d4_L1_N2291.pkl",         2291,   1),
    ("PeMS L2",      "pems_l2_d4567_N5295.pkl",      5295,   1),
    ("TAMU load",    "tamu_2016_N1125.pkl",          1125, 326),
    ("TAMU V 2k",    "tamu_voltage_2016_N2000.pkl",  2000, 140),
    ("TAMU V 10k",   "tamu_voltage_2016_N10000.pkl",10000,  50),
]


# ---------------------------------------------------------------
# Top-k eigenvalues via SVD of X (avoids forming dense Sigma when N >> T)
# ---------------------------------------------------------------

def top_eigvals_via_svd(X, k):
    """Top-k eigenvalues of X.T @ X / (T-1) computed via SVD of X."""
    if k <= 0: return np.array([])
    T = X.shape[0]
    # Truncated SVD
    if min(X.shape) <= 2000 or k >= 200:
        s = np.linalg.svd(X, full_matrices=False, compute_uv=False)
    else:
        import scipy.sparse as sp, scipy.sparse.linalg as spla
        Xs = sp.csr_matrix(X)
        s = spla.svds(Xs, k=min(k, min(X.shape) - 2), return_singular_vectors=False,
                      maxiter=3000, tol=1e-6)
        s = np.sort(s)[::-1]
    return (s[:k] ** 2) / max(1, T - 1)


# ---------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------

def diag_per_system(label, X, r_star):
    T, N = X.shape
    half = T // 2
    X_full = X
    X_1 = X[:half]
    X_2 = X[half : 2 * half]   # equal sizes

    # Build three covariance matrices.  For very large N we still need them dense
    # for Frobenius / correlation diagnostics; this is O(N^2) memory.
    t0 = time.time()
    S_full = (X_full.T @ X_full) / (T - 1)
    S_1    = (X_1.T    @ X_1   ) / (X_1.shape[0] - 1)
    S_2    = (X_2.T    @ X_2   ) / (X_2.shape[0] - 1)
    t_cov = time.time() - t0

    # (a) relative Frobenius difference between Sigma_1 and Sigma_2
    diff = S_1 - S_2
    rel_frob = float(np.linalg.norm(diff, "fro") / np.linalg.norm(S_full, "fro"))

    # (b) matrix-flattened Pearson correlation between Sigma_1 and Sigma_2
    a = S_1.ravel(); b = S_2.ravel()
    a_c = a - a.mean(); b_c = b - b.mean()
    corr_struct = float((a_c @ b_c) / (np.linalg.norm(a_c) * np.linalg.norm(b_c) + 1e-30))

    # (c) top-r* eigenvalue relative difference
    if r_star >= 1:
        # Cap r_star at min(half_T, N) so SVD on each half can return enough values
        r_eff = min(r_star, half - 1, N - 1)
        if r_eff >= 1:
            ev_full = top_eigvals_via_svd(X_full, r_eff)
            ev_1    = top_eigvals_via_svd(X_1,    r_eff)
            ev_2    = top_eigvals_via_svd(X_2,    r_eff)
            denom = np.where(ev_full > 1e-12, ev_full, 1.0)
            rel_eig = float(np.mean(np.abs(ev_1 - ev_2) / denom))
        else:
            rel_eig = float("nan")
    else:
        rel_eig = float("nan")

    # (d) cross-window R^2 with both raw and Ledoit-Wolf shrinkage covariance.
    #     Goal: separate "true non-stationarity" from "small-sample noise in Sigma_half".
    #     Compute four R^2 numbers per system:
    #        r2_in_raw       : Sigma_full (raw, 1e-6 ridge),     eval on X_full
    #        r2_in_lw        : Sigma_full (Ledoit-Wolf shrunk),  eval on X_full
    #        r2_cross_raw    : Sigma_1    (raw, 1e-6 ridge),     eval on X_2
    #        r2_cross_lw     : Sigma_1    (Ledoit-Wolf shrunk),  eval on X_2
    k = max(1, int(round(0.20 * N)))

    def predict_R2(Sigma_train, X_eval, S_sel, S_unsel, ridge_scale=1.0):
        kk = len(S_sel)
        # diagonal regularisation scaled to trace of selected block
        ridge = ridge_scale * np.trace(Sigma_train[np.ix_(S_sel, S_sel)]) / max(1, kk)
        S_SS  = Sigma_train[np.ix_(S_sel, S_sel)] + max(ridge, 1e-6) * np.eye(kk)
        S_VS  = Sigma_train[np.ix_(S_unsel, S_sel)]
        X_pred = X_eval[:, S_sel] @ np.linalg.solve(S_SS, S_VS.T)
        num = float(np.sum((X_eval[:, S_unsel] - X_pred) ** 2))
        den = float(np.sum(X_eval[:, S_unsel] ** 2)) + 1e-30
        return 1 - num / den

    def lw_shrink(Sigma, n_samples):
        """Ledoit–Wolf shrinkage toward (trace/N) * I.  Returns shrinkage alpha and shrunk Σ.
        Closed form alpha from Ledoit & Wolf 2004 'A well-conditioned estimator for large
        dimensional covariance matrices', J. Multivariate Analysis 88, eq. 14."""
        p = Sigma.shape[0]
        mu = float(np.trace(Sigma) / p)
        target = mu * np.eye(p)
        # phi: estimated variance of empirical covariance entries
        # b2: squared distance ||Sigma_hat - mu I||_F^2
        b2 = float(np.linalg.norm(Sigma - target, "fro") ** 2)
        # d2: estimated trace of (Sigma_hat - Sigma)^2  -- approximated as ||Sigma||_F^2 / n
        # (a simplified estimator; suffices for our regularisation purpose)
        d2 = float(np.linalg.norm(Sigma, "fro") ** 2 / max(1, n_samples))
        alpha = max(0.0, min(1.0, d2 / (d2 + b2 + 1e-30)))
        return alpha, (1 - alpha) * Sigma + alpha * target

    rng = np.random.default_rng(0)
    r2_in_raw_list, r2_in_lw_list = [], []
    r2_cross_raw_list, r2_cross_lw_list = [], []
    alpha_full_list, alpha_1_list = [], []

    # Precompute LW versions of S_full and S_1
    alpha_full, S_full_lw = lw_shrink(S_full, T)
    alpha_1, S_1_lw       = lw_shrink(S_1,    X_1.shape[0])

    for seed in range(5):
        rng2 = np.random.default_rng(seed * 17 + 1)
        S_sel = rng2.permutation(N)[:k]
        S_unsel = np.setdiff1d(np.arange(N), S_sel)
        r2_in_raw_list.append(   predict_R2(S_full,    X_full, S_sel, S_unsel, ridge_scale=0.0))
        r2_in_lw_list.append(    predict_R2(S_full_lw, X_full, S_sel, S_unsel, ridge_scale=0.0))
        r2_cross_raw_list.append(predict_R2(S_1,       X_2,    S_sel, S_unsel, ridge_scale=0.0))
        r2_cross_lw_list.append( predict_R2(S_1_lw,    X_2,    S_sel, S_unsel, ridge_scale=0.0))

    r2_in_raw    = float(np.mean(r2_in_raw_list))
    r2_in_lw     = float(np.mean(r2_in_lw_list))
    r2_cross_raw = float(np.mean(r2_cross_raw_list))
    r2_cross_lw  = float(np.mean(r2_cross_lw_list))
    drop_raw_pp  = (r2_in_raw - r2_cross_raw) * 100.0
    drop_lw_pp   = (r2_in_lw  - r2_cross_lw)  * 100.0

    out = {
        "system": label, "N": N, "T": T, "r_star_eps0.20": r_star,
        "rel_Frob_S1_S2": rel_frob,
        "corr_struct_S1_S2": corr_struct,
        "rel_top_eig": rel_eig,
        "lw_alpha_full": alpha_full,
        "lw_alpha_half": alpha_1,
        "r2_in_raw": r2_in_raw,
        "r2_in_lw": r2_in_lw,
        "r2_cross_raw": r2_cross_raw,
        "r2_cross_lw": r2_cross_lw,
        "drop_raw_pp": drop_raw_pp,
        "drop_lw_pp": drop_lw_pp,
        "time_cov_s": t_cov,
    }
    return out


def main():
    hdr = (f"{'system':22}  N      T   N/Thalf  "
           f"corr  α_full  α_half  "
           f"R2_in_raw R2_in_lw  R2_cr_raw R2_cr_lw  "
           f"drop_raw drop_lw  verdict")
    print(); print(hdr); print("-" * len(hdr))
    rows = []
    for label, cache_name, N_expected, r_star in SYSTEMS:
        cpath = CACHE_DIR / cache_name
        if not cpath.exists():
            print(f"  {label}: cache missing"); continue
        with open(cpath, "rb") as f:
            d = pickle.load(f)
        X = np.asarray(d["X"], dtype=np.float64)
        T, N = X.shape
        try:
            res = diag_per_system(label, X, r_star)
        except Exception as e:
            print(f"  {label}: failed ({e!r})"); continue
        # Verdict heuristic uses LW-shrunk drop (sample-noise corrected) as the
        # stationarity proxy; corr_struct as the structural proxy.
        if res["drop_lw_pp"] < 5.0 and res["corr_struct_S1_S2"] > 0.90:
            verdict = "stationary"
        elif res["drop_lw_pp"] < 15.0:
            verdict = "weakly stat."
        else:
            verdict = "non-stat."
        res["verdict"] = verdict
        rows.append(res)
        ratio = N / (T // 2)
        print(f"{label:22}  {N:5d}  {T:5d}  {ratio:5.2f}   "
              f"{res['corr_struct_S1_S2']:.3f} "
              f"{res['lw_alpha_full']:.3f}   {res['lw_alpha_half']:.3f}   "
              f"{res['r2_in_raw']:6.3f}  {res['r2_in_lw']:6.3f}   "
              f"{res['r2_cross_raw']:7.3f}   {res['r2_cross_lw']:6.3f}   "
              f"{res['drop_raw_pp']:6.1f}  {res['drop_lw_pp']:6.1f}  {verdict}")

    import csv
    out_csv = OUT_DIR / "stationarity_check.csv"
    if rows:
        with out_csv.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        print(f"\nsaved: {out_csv}")


if __name__ == "__main__":
    main()
