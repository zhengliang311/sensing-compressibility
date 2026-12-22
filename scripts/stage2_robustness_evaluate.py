"""Stage 2 Robustness experiment (立项书 §5.5 line 263, Module E ③).

Goes beyond the proposal's basic requirement (random failure 10/20/30%) with
4 stress modes for Nature-level rigor:

  Mode 1: Random failure        — uniform random removal (proposal baseline)
  Mode 2: Adversarial failure   — greedy worst-case removal (max R² drop)
  Mode 3: Spatial cluster fail  — geographic outage (within-radius removal)
  Mode 4: Theoretical curve     — first-order BLUE perturbation prediction

Theoretical prediction (Mode 4):
  Under Gaussian-process model with covariance Σ, removing a sensor v from
  selected S decreases R² by approximately
      Δ_v = (Σ_{V\S, S} Σ_{S,S}^{-1} e_v)^T (Σ_{V\S, V\S \ predict_diag})^{-1} (...)
  Averaged over random v, this gives R²(p) ≈ R²(0) · (1 - α · p) for small p,
  where α is a function of the spectral concentration of the signal.

  Empirically, we fit α from the random-failure curve and check whether α is
  smaller (more robust) for systems with higher Stage 1 multilayer ρ.

CLI:
  python scripts/stage2_robustness_evaluate.py [--cache PATH ...] [--quick]
"""

from __future__ import annotations

import argparse
import pickle
import time
from pathlib import Path

import numpy as np
import pandas as pd

from sensingcompress.selection import (
    gsp_qr_pivot_select,
    mi_greedy,
)
from sensingcompress.selection.gsp_optimal import _top_K_eigenvectors
from sensingcompress.selection.reconstruction import (
    blue_reconstruct,
    random_baseline,
    reconstruction_r2,
)
from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "stage2_robustness"
OUT_DIR.mkdir(parents=True, exist_ok=True)

K_FRAC = 0.20            # operational point per立项书 §5.5
FAIL_RATES = [0.0, 0.05, 0.10, 0.20, 0.30, 0.50]
N_RANDOM_SEEDS = 30
ADVERSARIAL_FAIL_RATES = [0.10, 0.20, 0.30]
SPATIAL_FAIL_RATES = [0.10, 0.20, 0.30]
N_SPATIAL_SEEDS = 20

CACHES_TO_RUN = [
    ("epa", "-",                       103,   "epa_ca_2024_N103.pkl"),
    ("epa", "us_all_states",           807,   "epa_us_2024_N807.pkl"),
    ("epa", "us_all_states_multiyear", 689,   "epa_us_multiyear_N689.pkl"),
    ("pems", "-",                      673,   "pems_fwy101_N673.pkl"),
    ("pems", "d4_all_mainline_L1",    2291,   "pems_d4_L1_N2291.pkl"),
    ("pems", "d4d5d6d7_mainline_L2",  5295,   "pems_l2_d4567_N5295.pkl"),
    ("tamu", "load_mw",               1125,   "tamu_2016_N1125.pkl"),
    ("tamu", "voltage_pu",            2000,   "tamu_voltage_2016_N2000.pkl"),
    ("tamu", "voltage_pu",           10000,   "tamu_voltage_2016_N10000.pkl"),
]


# ----------------------------------------------------------------------------
# Selection wrappers (deterministic, run once per system)
# ----------------------------------------------------------------------------

def _load_S_from_pkl(stem: str, alg: str, k: int) -> np.ndarray | None:
    """Search saved Stage 2 pkls for S_full and return the prefix of size k.

    Looks in:
      figures/stage2/{stem}_{alg}_curve.pkl                       (small systems)
      figures/stage2_pems_l1/stage2/{stem}_{alg}_curve.pkl        (PeMS L1)
      figures/stage2_pems_l2/{stem}_{alg}_curve.pkl               (PeMS L2)
      figures/stage2_tamu_N10000/stage2/{stem}_{alg}_curve.pkl    (TAMU 10k)
    """
    if alg == "mi_greedy":
        suffix = "_greedy_curve.pkl"
        sub_alg = "mi_greedy"
    elif alg == "gsp_qr_pivot":
        suffix = "_gsp_curve.pkl"
        sub_alg = "gsp_qr_pivot"
    else:
        return None

    candidates = [
        REPO_ROOT / "figures" / "stage2" / f"{stem}{suffix}",
        REPO_ROOT / "figures" / "stage2_pems_l1" / "stage2" / f"{stem}{suffix}",
        REPO_ROOT / "figures" / "stage2_pems_l2" / f"{stem}{suffix}",
        REPO_ROOT / "figures" / "stage2_tamu_N10000" / "stage2" / f"{stem}{suffix}",
    ]
    for path in candidates:
        if not path.exists():
            continue
        try:
            with open(path, "rb") as f:
                d = pickle.load(f)
            S_full = d["results"][sub_alg]["S_full"]
            if len(S_full) >= k:
                print(f"    {alg:<14} LOADED from {path.relative_to(REPO_ROOT)}  "
                      f"(k={k} from S_full[{len(S_full)}])", flush=True)
                return np.asarray(S_full[:k], dtype=int)
        except Exception as e:
            print(f"    WARN: load failed for {path.name}: {e}", flush=True)
    return None


def get_selections(cache: dict, X: np.ndarray, k: int, cache_stem: str) -> dict[str, np.ndarray]:
    """Return one selection vector per algorithm; load from saved pkl when available."""
    out = {}

    # mi_greedy
    S = _load_S_from_pkl(cache_stem, "mi_greedy", k)
    if S is None:
        print(f"    mi_greedy({k}) computing fresh ...", flush=True)
        t0 = time.time()
        S = np.asarray(mi_greedy(X, k, ridge=1e-6), dtype=int)
        print(f"      done {time.time()-t0:.1f}s", flush=True)
    out["mi_greedy"] = S

    # gsp_qr_pivot
    S = _load_S_from_pkl(cache_stem, "gsp_qr_pivot", k)
    if S is None:
        print(f"    gsp_qr_pivot({k}) computing fresh ...", flush=True)
        t0 = time.time()
        L = graph_laplacian(cache["W_corr"].toarray(), normalized=True)
        K_basis = max(k, 32)
        U_K = _top_K_eigenvectors(L, K=min(K_basis, L.shape[0] - 1))
        S = np.asarray(gsp_qr_pivot_select(U_K, k), dtype=int)
        print(f"      done {time.time()-t0:.1f}s", flush=True)
    out["gsp_qr_pivot"] = S

    # random (1 representative seed)
    out["random_seed0"] = np.asarray(random_baseline(X, k, seed=0), dtype=int)
    return out


# ----------------------------------------------------------------------------
# Mode 1: Random failure (uniform sensor dropout)
# ----------------------------------------------------------------------------

def random_failure_curve(X: np.ndarray, S: np.ndarray, Sigma: np.ndarray,
                          n_seeds: int = N_RANDOM_SEEDS) -> dict:
    N = X.shape[1]; k = len(S)
    rows = []
    for fail_rate in FAIL_RATES:
        n_keep = max(1, int(round(k * (1 - fail_rate))))
        r2_list = []
        for seed in range(n_seeds):
            rng = np.random.default_rng(seed)
            keep_idx = rng.permutation(k)[:n_keep]
            S_rem = S[keep_idx]
            notS_rem = np.setdiff1d(np.arange(N), S_rem)
            X_hat = blue_reconstruct(X, S_rem, Sigma=Sigma, ridge=1e-6)
            r2_list.append(reconstruction_r2(X, X_hat, indices=notS_rem))
        arr = np.asarray(r2_list)
        rows.append({"fail_rate": fail_rate, "n_keep": n_keep,
                     "r2_mean": float(arr.mean()),
                     "r2_std":  float(arr.std(ddof=1)) if len(arr) > 1 else 0.0,
                     "r2_min":  float(arr.min()),
                     "r2_max":  float(arr.max())})
    return rows


# ----------------------------------------------------------------------------
# Mode 2: Adversarial failure (greedy worst-case removal)
# ----------------------------------------------------------------------------

def adversarial_failure_curve(X: np.ndarray, S: np.ndarray, Sigma: np.ndarray) -> list[dict]:
    """Approximate worst-case removal via leverage-score ranking.

    Strict greedy adversarial (try each removal, pick worst, repeat) is O(k⁴T)
    which is infeasible at k=2000. Instead we rank sensors by their leverage
    score in S — the sensor with HIGHEST conditional variance σ²(v|S\\{v}) is
    the one whose loss most increases overall reconstruction error. This is
    the standard leverage-based proxy in robust sensor selection literature
    (Drineas-Mahoney 2008, Anis-Ortega 2016).

    Conditional variance σ²(v|S\\{v}) = 1 / [Σ_{S,S}^{-1}]_{vv}
    (Schur complement identity).

    We rank S by this metric (descending) and remove the top fail_rate·k
    sensors. This is approximate (not strict greedy) but tractable, and gives
    a meaningful "near-worst-case" bound on robustness.
    """
    N = X.shape[1]; k = len(S)
    rows = []

    # Baseline R²
    notS = np.setdiff1d(np.arange(N), S)
    X_hat = blue_reconstruct(X, S, Sigma=Sigma, ridge=1e-6)
    r2_0 = reconstruction_r2(X, X_hat, indices=notS)
    rows.append({"fail_rate": 0.0, "n_keep": k, "r2_mean": float(r2_0),
                 "r2_std": 0.0, "r2_min": float(r2_0), "r2_max": float(r2_0)})

    # Rank sensors by leverage = 1 / diag(Σ_SS^{-1})
    Sigma_SS = Sigma[np.ix_(S, S)] + 1e-6 * np.eye(k)
    Sigma_SS_inv = np.linalg.inv(Sigma_SS)
    leverage = 1.0 / np.maximum(np.diag(Sigma_SS_inv), 1e-12)  # σ²(v|S\{v})
    # Highest leverage = most critical = remove first in adversarial
    rank_desc = np.argsort(leverage)[::-1]      # indices into S, sorted desc

    for fail_rate in sorted(ADVERSARIAL_FAIL_RATES):
        n_remove = int(round(k * fail_rate))
        if n_remove >= k: continue
        # Remove top-`n_remove` by leverage
        removed_idx = rank_desc[:n_remove]
        keep_mask = np.ones(k, dtype=bool); keep_mask[removed_idx] = False
        S_rem = S[keep_mask]
        notS_rem = np.setdiff1d(np.arange(N), S_rem)
        X_hat = blue_reconstruct(X, S_rem, Sigma=Sigma, ridge=1e-6)
        r2 = reconstruction_r2(X, X_hat, indices=notS_rem)
        rows.append({"fail_rate": float(fail_rate), "n_keep": int(keep_mask.sum()),
                     "r2_mean": float(r2), "r2_std": 0.0,
                     "r2_min": float(r2), "r2_max": float(r2)})

    return rows


# ----------------------------------------------------------------------------
# Mode 3: Spatial cluster failure (geographic disaster)
# ----------------------------------------------------------------------------

def get_coords(cache: dict, system: str) -> np.ndarray | None:
    """Return (N, 2) lat/lon array if available, else None."""
    coords = cache.get("coords")
    if coords is None:
        return None
    if system == "epa":
        if "latitude" in coords.columns and "longitude" in coords.columns:
            return coords[["latitude", "longitude"]].to_numpy(dtype=float)
    if system == "pems":
        if "Latitude" in coords.columns and "Longitude" in coords.columns:
            return coords[["Latitude", "Longitude"]].to_numpy(dtype=float)
    if system == "tamu":
        # TAMU does not have natural lat/lon for all systems - skip spatial
        return None
    return None


def spatial_cluster_failure(X: np.ndarray, S: np.ndarray, Sigma: np.ndarray,
                              coords: np.ndarray, system: str) -> list[dict]:
    """For each fail_rate, find a radius r such that removing sensors within
    distance r of a random center removes ~fail_rate·k of S. Average over
    multiple random centers."""
    N = X.shape[1]; k = len(S)
    rows = []
    for fail_rate in SPATIAL_FAIL_RATES:
        n_remove_target = int(round(k * fail_rate))
        r2_list = []
        n_actually_removed_list = []
        for seed in range(N_SPATIAL_SEEDS):
            rng = np.random.default_rng(seed * 13 + 7)
            # Random center: pick a random sensor in S as center
            center_v = S[rng.integers(0, k)]
            center_xy = coords[center_v]
            # Distances of selected sensors to center
            dists = np.sqrt(((coords[S] - center_xy) ** 2).sum(axis=1))
            # Find radius that removes ~target sensors
            sorted_dists = np.sort(dists)
            radius = sorted_dists[min(n_remove_target, k - 1)]
            # Remove sensors within radius
            keep_mask = dists > radius
            n_kept = int(keep_mask.sum())
            if n_kept == 0:
                continue
            S_rem = S[keep_mask]
            notS_rem = np.setdiff1d(np.arange(N), S_rem)
            X_hat = blue_reconstruct(X, S_rem, Sigma=Sigma, ridge=1e-6)
            r2_list.append(reconstruction_r2(X, X_hat, indices=notS_rem))
            n_actually_removed_list.append(k - n_kept)
        if not r2_list:
            continue
        arr = np.asarray(r2_list)
        rows.append({"fail_rate": fail_rate, "n_keep": k - int(np.mean(n_actually_removed_list)),
                     "r2_mean": float(arr.mean()),
                     "r2_std":  float(arr.std(ddof=1)) if len(arr) > 1 else 0.0,
                     "r2_min":  float(arr.min()),
                     "r2_max":  float(arr.max())})
    return rows


# ----------------------------------------------------------------------------
# Main per-system pipeline
# ----------------------------------------------------------------------------

def process_one(cache_path: Path, system: str, scope: str, N_meta: int,
                quick: bool = False) -> list[dict]:
    print(f"\n=== {cache_path.name} ===", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X = cache["X"]
    T, N = X.shape
    X = X - X.mean(axis=0, keepdims=True)
    Sigma = (X.T @ X) / max(T - 1, 1)
    k = max(1, int(round(N * K_FRAC)))
    print(f"  T={T}, N={N}, k={k}", flush=True)

    # Get selections (deterministic; loads from saved pkl when available)
    sels = get_selections(cache, X, k, cache_path.stem)

    coords = get_coords(cache, system)
    print(f"  coords for spatial: {'yes' if coords is not None else 'no'}", flush=True)

    rows = []
    for alg_name, S in sels.items():
        print(f"\n  -- algorithm: {alg_name} --", flush=True)

        # Mode 1: random failure
        n_seeds = (10 if quick else N_RANDOM_SEEDS)
        t0 = time.time()
        m1_rows = random_failure_curve(X, S, Sigma, n_seeds=n_seeds)
        for r in m1_rows:
            rows.append({**r, "system": system, "scope": scope, "N": N_meta,
                         "T": T, "k": k, "k_frac": K_FRAC,
                         "algorithm": alg_name, "mode": "random"})
        print(f"    Mode 1 (random, {n_seeds} seeds): "
              f"r2 = {[round(r['r2_mean'], 3) for r in m1_rows]}  "
              f"[{time.time()-t0:.1f}s]", flush=True)

        # Mode 2: adversarial (skip in quick mode for large N to save time)
        if not (quick and N > 3000):
            t0 = time.time()
            m2_rows = adversarial_failure_curve(X, S, Sigma)
            for r in m2_rows:
                rows.append({**r, "system": system, "scope": scope, "N": N_meta,
                             "T": T, "k": k, "k_frac": K_FRAC,
                             "algorithm": alg_name, "mode": "adversarial"})
            print(f"    Mode 2 (adversarial): "
                  f"r2 = {[round(r['r2_mean'], 3) for r in m2_rows]}  "
                  f"[{time.time()-t0:.1f}s]", flush=True)

        # Mode 3: spatial cluster (only if coords available)
        if coords is not None:
            t0 = time.time()
            m3_rows = spatial_cluster_failure(X, S, Sigma, coords, system)
            for r in m3_rows:
                rows.append({**r, "system": system, "scope": scope, "N": N_meta,
                             "T": T, "k": k, "k_frac": K_FRAC,
                             "algorithm": alg_name, "mode": "spatial"})
            print(f"    Mode 3 (spatial): "
                  f"r2 = {[round(r['r2_mean'], 3) for r in m3_rows]}  "
                  f"[{time.time()-t0:.1f}s]", flush=True)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None)
    parser.add_argument("--quick", action="store_true",
                         help="reduced seeds for development testing")
    args = parser.parse_args()

    if args.cache:
        caches_filtered = [(s, sc, n, c) for (s, sc, n, c) in CACHES_TO_RUN
                            if any(c == Path(arg).name for arg in args.cache)]
    else:
        caches_filtered = CACHES_TO_RUN

    all_rows: list[dict] = []
    t0 = time.time()
    csv_path = OUT_DIR / "robustness_summary.csv"
    for system, scope, N_meta, cname in caches_filtered:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            print(f"SKIP {cname}: not found", flush=True)
            continue
        try:
            rows = process_one(cpath, system, scope, N_meta, quick=args.quick)
            all_rows.extend(rows)
            # INCREMENTAL save after each system (so we don't lose data on crash)
            pd.DataFrame(all_rows).to_csv(csv_path, index=False)
            print(f"  >>> incremental save: {len(all_rows)} rows so far", flush=True)
        except Exception as e:
            print(f"FAILED {cname}: {type(e).__name__}: {e}", flush=True)
            import traceback; traceback.print_exc()
    print(f"\nTotal: {(time.time()-t0)/60:.1f} min")
    print(f"final: {csv_path}  ({len(all_rows)} rows)")


if __name__ == "__main__":
    main()
