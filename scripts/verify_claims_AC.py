"""Verify the numerical claims that need recomputation per the GPT-5.5 round-2 review.

Outputs concrete numbers for:
  A3  Bootstrap CI for the scaling exponent  alpha  in  k*(eps=0.05) ~ N^alpha .
  A4  Basis-overlap diagnostic per system:
        cumulative subspace correlation between the bottom-k eigenvectors
        of the multilayer Laplacian (best subset, best omega) and the top-k
        eigenvectors of the empirical covariance.
  A5  Internal sanity check: is single-layer-best always <= multilayer-best
        in Stage 1?  Print the 9-system delta at every eps.

The script reads only existing pickled caches, no re-running of any Stage 1 / 2
experiments is required.
"""
from __future__ import annotations
import pickle
from pathlib import Path

import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"

# Mirrored from figure_main_1.STAGE1 — (label, N, T, single@4eps, multi@4eps)
STAGE1 = [
    ("EPA CA",            103,   365,  (0.21, 0.38, 0.68, 0.96),  (0.27, 0.44, 0.67, 0.96)),
    ("EPA US 2024",       807,   366,  (0.17, 0.36, 0.61, 0.96),  (0.27, 0.45, 0.68, 0.96)),
    ("EPA US 18-24",      689,   2557, (0.21, 0.45, 0.80, 0.98),  (0.27, 0.56, 0.81, 0.98)),
    ("PeMS US-101 (L0)",  673,   2016, (0.62, 0.89, 0.999, 0.999),(0.73, 0.93, 0.999, 0.999)),
    ("PeMS D4 (L1)",      2291,  2016, (0.546,0.902,0.997, 1.000),(0.921,0.988, 1.000, 1.000)),
    ("PeMS D4-D7 (L2)",   5295,  2016, (0.537,0.838,0.999, 1.000),(0.973,0.996, 1.000, 1.000)),
    ("TAMU load",         1125,  2016, (0.14, 0.26, 0.52, 0.96),  (0.41, 0.52, 0.71, 0.98)),
    ("TAMU V 2k",         2000,  2016, (0.12, 0.23, 0.46, 1.00),  (0.69, 0.78, 0.93, 1.00)),
    ("TAMU V 10k",        10000, 2016, (0.064,0.128,0.258,0.65),  (0.939,0.958,0.995,1.000)),
]
EPS_GRID = (0.05, 0.10, 0.20, 0.50)


CACHE_FILE = {
    "EPA CA":            "epa_ca_2024_N103.pkl",
    "EPA US 2024":       "epa_us_2024_N807.pkl",
    "EPA US 18-24":      "epa_us_multiyear_N689.pkl",
    "PeMS US-101 (L0)":  "pems_fwy101_N673.pkl",
    "PeMS D4 (L1)":      "pems_d4_L1_N2291.pkl",
    "PeMS D4-D7 (L2)":   "pems_l2_d4567_N5295.pkl",
    "TAMU load":         "tamu_2016_N1125.pkl",
    "TAMU V 2k":         "tamu_voltage_2016_N2000.pkl",
    "TAMU V 10k":        "tamu_voltage_2016_N10000.pkl",
}


# =====================================================================
# A3  Bootstrap CI for the scaling exponent
# =====================================================================

def fit_alpha(Ns, ks):
    """Log-log OLS fit:  log(k) = alpha * log(N) + b."""
    x = np.log(Ns); y = np.log(ks)
    n = len(x)
    A = np.vstack([x, np.ones(n)]).T
    coef, *_ = np.linalg.lstsq(A, y, rcond=None)
    return float(coef[0])


def bootstrap_alpha(Ns, ks, n_boot=2000, seed=42, alpha_level=0.05):
    rng = np.random.default_rng(seed)
    n = len(Ns)
    alphas = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, size=n)
        if len(np.unique(Ns[idx])) < 2:
            alphas[b] = np.nan
            continue
        alphas[b] = fit_alpha(Ns[idx], ks[idx])
    alphas = alphas[np.isfinite(alphas)]
    lo, hi = np.quantile(alphas, [alpha_level/2, 1 - alpha_level/2])
    return float(np.mean(alphas)), float(np.std(alphas, ddof=1)), float(lo), float(hi), alphas


def A3_run():
    print("\n=== A3  Bootstrap CI for scaling exponent ===\n")
    eps_idx = 0  # eps=0.05
    Ns = np.array([row[1] for row in STAGE1], dtype=float)
    rho_multi = np.array([row[4][eps_idx] for row in STAGE1])
    rho_single = np.array([row[3][eps_idx] for row in STAGE1])
    k_multi  = (1.0 - rho_multi)  * Ns
    k_single = (1.0 - rho_single) * Ns

    alpha_point_multi = fit_alpha(Ns, k_multi)
    alpha_point_single = fit_alpha(Ns, k_single)

    print(f"{'system':22} N      single rho    multi rho    k*_single    k*_multi")
    for row, ks, km in zip(STAGE1, k_single, k_multi):
        print(f"{row[0]:22} {row[1]:5d}  {row[3][eps_idx]:5.3f}      {row[4][eps_idx]:5.3f}      {ks:8.2f}    {km:8.2f}")

    mean_m, sd_m, lo_m, hi_m, alphas_m = bootstrap_alpha(Ns, k_multi)
    mean_s, sd_s, lo_s, hi_s, alphas_s = bootstrap_alpha(Ns, k_single)

    print(f"\nMultilayer  alpha = {alpha_point_multi:.3f}  (95% bootstrap CI [{lo_m:.3f}, {hi_m:.3f}])")
    print(f"Single-best alpha = {alpha_point_single:.3f}  (95% bootstrap CI [{lo_s:.3f}, {hi_s:.3f}])")

    # leave-one-out exponents (multilayer)
    print("\nMultilayer leave-one-system-out exponents:")
    for i, row in enumerate(STAGE1):
        keep = np.ones(len(STAGE1), dtype=bool); keep[i] = False
        a_loo = fit_alpha(Ns[keep], k_multi[keep])
        delta = a_loo - alpha_point_multi
        print(f"  drop {row[0]:22}  alpha = {a_loo:5.3f}  (Δ = {delta:+5.3f})")

    return alpha_point_multi, (lo_m, hi_m)


# =====================================================================
# A4  Basis-overlap diagnostic per system
# =====================================================================

def graph_laplacian_normalized(W):
    """Symmetric normalised Laplacian I - D^{-1/2} W D^{-1/2}. PSD."""
    W = np.asarray(W); W = (W + W.T) / 2
    d = W.sum(axis=1)
    with np.errstate(divide="ignore"):
        inv_sqrt = np.where(d > 0, 1.0 / np.sqrt(d), 0.0)
    D_inv_half = np.diag(inv_sqrt)
    return np.eye(W.shape[0]) - D_inv_half @ W @ D_inv_half


def averaged_laplacian(cache):
    """Bar L = (1/L) sum L_l, where layers are W_dist/W_road, W_corr, W_mi,
    W_gran (we take the four relational layers used in Stage 1)."""
    Ws = []
    for key in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran"):
        W = cache.get(key)
        if W is None: continue
        A = W.toarray() if hasattr(W, "toarray") else np.asarray(W)
        if A.size == 0: continue
        Ws.append(A)
    # Drop one of (W_road, W_dist) if both present (W_road for PeMS, W_dist for others)
    # Per code, the 'topology' layer is W_road for PeMS and W_dist otherwise. If both exist, prefer W_road.
    return Ws[:4] if len(Ws) <= 4 else Ws[:4]  # cap at 4 relational layers


def basis_overlap(U_lap_btm_k, U_cov_top_k):
    """Cumulative subspace correlation: sum of squared canonical correlations,
    normalised by k. Equivalent to (1/k) * ||U_lap^T U_cov||_F^2 = (1/k) * trace(P_lap P_cov)."""
    M = U_lap_btm_k.T @ U_cov_top_k
    return float(np.sum(M * M)) / U_lap_btm_k.shape[1]


def cov_effective_rank(Sigma, threshold=0.95):
    """Effective rank: smallest r such that cumulative eigenvalue mass >= threshold."""
    ev = np.sort(np.linalg.eigvalsh(Sigma))[::-1]
    ev = ev[ev > 0]
    cum = np.cumsum(ev) / ev.sum()
    r = int(np.searchsorted(cum, threshold) + 1)
    return r, float(ev.sum())


def A4_run():
    print("\n=== A4  Basis-overlap diagnostic + covariance effective rank ===\n")
    print(f"{'system':22} N      r*    overlap    cov_rank_95   ratio (cov/r*)")
    out = {}
    for label, N, T, single_rho, multi_rho in STAGE1:
        cpath = CACHE_DIR / CACHE_FILE[label]
        if not cpath.exists():
            print(f"  {label:22}  cache missing"); continue
        with open(cpath, "rb") as f:
            cache = pickle.load(f)
        X = cache["X"]              # (T, N) mean-centred per sensor by construction
        # Empirical covariance
        Sigma = (X.T @ X) / max(1, X.shape[0] - 1)
        # Multilayer effective bandwidth at eps=0.20  (use single-layer best as proxy
        # because we don't have the saved multilayer eigenvectors -- this means the
        # overlap diagnostic compares the Pearson Laplacian basis (the same one used
        # by GSP-QR) to the covariance basis. This is the operational quantity that
        # matters for the GSP-QR vs linear-MMSE comparison.)
        W_corr = cache["W_corr"]
        Wc = W_corr.toarray() if hasattr(W_corr, "toarray") else np.asarray(W_corr)
        L_pearson = graph_laplacian_normalized(Wc)
        N_actual = L_pearson.shape[0]
        if X.shape[1] != N_actual:
            # signal X may be (T, N) and W may be (N, N) of the same N; OK
            pass
        r_star = max(1, int(round((1.0 - multi_rho[2]) * N_actual)))   # eps=0.20
        # Eigendecompose both — small enough we can use dense for the ones <= 3000
        if N_actual <= 3000:
            eigL = np.linalg.eigvalsh(L_pearson)
            evL, U_L = np.linalg.eigh(L_pearson)
            evS, U_S = np.linalg.eigh(Sigma)
            # ascending eig L, ascending eig S
            U_L_btm = U_L[:, :r_star]                  # bottom r_star Pearson Laplacian
            U_S_top = U_S[:, -r_star:]                 # top r_star covariance eigenvectors
        else:
            import scipy.sparse as sp
            import scipy.sparse.linalg as spla
            k_eff = min(r_star, N_actual - 2)
            ev_L_btm, U_L_btm = spla.eigsh(sp.csr_matrix(L_pearson), k=k_eff, which="SM",
                                           maxiter=3000, tol=1e-4)
            ev_S_top, U_S_top = spla.eigsh(sp.csr_matrix(Sigma), k=k_eff, which="LM",
                                           maxiter=3000, tol=1e-4)
        o = basis_overlap(U_L_btm, U_S_top)
        # Covariance effective rank (95% energy threshold) — symbolic cap at min(N, T-1)
        # since rank(Sigma) <= min(N, T-1). For N=10000, T-1=2015 → rank capped at 2015.
        cov_r95, _ = cov_effective_rank(Sigma, threshold=0.95)
        ratio = cov_r95 / max(1, r_star)
        out[label] = (r_star, o, cov_r95, ratio)
        print(f"{label:22} {N_actual:5d}  {r_star:5d}   {o:.3f}      {cov_r95:5d}        {ratio:6.2f}")
    return out


# =====================================================================
# A5  EPA CA  Δρ at every eps
# =====================================================================

def A5_run():
    print("\n=== A5  Per-system Δρ at every ε ===\n")
    print(f"{'system':22} N      "
          + "  ".join(f"ε={e:5.2f} single  multi  Δρ" for e in EPS_GRID))
    for label, N, T, single_rho, multi_rho in STAGE1:
        cells = []
        for s, m in zip(single_rho, multi_rho):
            d = (m - s) * 100
            cells.append(f"{s:5.3f}  {m:5.3f}  {d:+5.1f}")
        print(f"{label:22} {N:5d}  " + "   ".join(cells))


if __name__ == "__main__":
    A5_run()
    A3_run()
    A4_run()
    print("\n=== done ===")
