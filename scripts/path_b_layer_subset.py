"""Stage 1 layer-subset spectral-compressibility sweep.

Revision-grade Stage 1 output for the Nature Communications P0 pass.

The sweep is a structural diagnostic: it evaluates every non-empty subset of
{L1, L2, L3, L4} across a small omega grid and reports projector-energy
effective bandwidth. It is not a deployment-optimized sensor-selection result;
selection and reconstruction are evaluated separately by train/test Stage 2.
"""

from __future__ import annotations

import argparse
import glob
import itertools
import pickle
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import numpy as np
import pandas as pd

from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian, laplacian_spectrum

CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR = REPO_ROOT / "figures" / "revision" / "stage1_full"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
OMEGAS = (1.0, 5.0, 10.0)
LAYER_KEYS = ("L1", "L2", "L3", "L4")


def parse_float_list(spec: str) -> tuple[float, ...]:
    return tuple(float(x.strip()) for x in spec.split(",") if x.strip())


def resolve_cache_arg(arg: str) -> list[Path]:
    path = Path(arg)
    candidates: list[Path] = []
    if any(ch in arg for ch in "*?["):
        patterns = [arg]
        if not path.is_absolute():
            patterns.append(str(CACHE_DIR / arg))
        for pat in patterns:
            candidates.extend(Path(p) for p in glob.glob(pat))
    elif path.exists():
        candidates = [path]
    else:
        candidates = [CACHE_DIR / arg]
    out = sorted({p.resolve() for p in candidates if p.exists()})
    if not out:
        raise FileNotFoundError(f"no cache matched {arg!r}")
    return out


def as_dense_laplacian(W) -> np.ndarray:
    if W is None:
        raise ValueError("missing graph layer")
    arr = W.toarray() if hasattr(W, "toarray") else np.asarray(W)
    return graph_laplacian(arr, normalized=True)


def cache_label(cache_path: Path, cache: dict) -> tuple[str, str]:
    meta = cache.get("meta", {})
    system = str(meta.get("system", "?"))
    scope = str(meta.get("scope", meta.get("signal", cache_path.stem)))
    return system, scope


def layer_laplacians_from_cache(cache: dict) -> dict[str, np.ndarray]:
    layer1 = cache.get("W_road")
    if layer1 is None:
        layer1 = cache.get("W_dist")
    return {
        "L1": as_dense_laplacian(layer1),
        "L2": as_dense_laplacian(cache.get("W_corr")),
        "L3": as_dense_laplacian(cache.get("W_mi")),
        "L4": as_dense_laplacian(cache.get("W_gran")),
    }


def evaluate_super(layer_laplacians: list[np.ndarray], X: np.ndarray, omega: float, n_modes_max: int) -> dict[float, int]:
    if len(layer_laplacians) == 1:
        L = layer_laplacians[0]
        _, U = laplacian_spectrum(L, k=None)
        cum = spectral_energy_distribution(X.T, U)
        return {eps: int(effective_bandwidth(cum, eps)) for eps in EPSILONS}

    L_super = super_laplacian(
        layer_laplacians,
        layer_grid_shape=(len(layer_laplacians), 1),
        inter_layer_omega=omega,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_modes = min(L_super.shape[0] - 1, n_modes_max)
    _, U = super_eigendecompose(L_super, n_modes=n_modes)
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=len(layer_laplacians), T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    return {eps: int(effective_bandwidth(cum, eps)) for eps in EPSILONS}


def run(cache_path: Path, *, n_modes_max: int) -> pd.DataFrame:
    print(f"\n--- {cache_path.name} ---", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)

    X = np.asarray(cache["X"], dtype=np.float64)
    T, N = X.shape
    meta = cache.get("meta", {})
    system, scope = cache_label(cache_path, cache)
    print(f"  system={system}; scope={scope}; N={N}; T={T}", flush=True)

    layer_dict = layer_laplacians_from_cache(cache)
    rows: list[dict] = []
    configs_total = sum(1 for k in range(1, 5) for _ in itertools.combinations(LAYER_KEYS, k)) * len(OMEGAS)
    print(f"  evaluating up to {configs_total} subset/omega configs", flush=True)

    for subset_size in range(1, 5):
        for combo in itertools.combinations(LAYER_KEYS, subset_size):
            laps = [layer_dict[k] for k in combo]
            for omega in OMEGAS:
                if subset_size == 1 and omega != OMEGAS[0]:
                    continue
                t0 = time.time()
                ranks = evaluate_super(laps, X, omega, n_modes_max=n_modes_max)
                elapsed = time.time() - t0
                base = {
                    "cache": cache_path.name,
                    "system": system,
                    "scope": scope,
                    "N": int(N),
                    "T": int(T),
                    "signal_key": "X",
                    "time_window": meta.get("time_window", "unknown"),
                    "subset": "+".join(combo),
                    "subset_size": int(subset_size),
                    "omega": float(omega),
                    "time_s": float(elapsed),
                    "n_modes_max": int(n_modes_max),
                    "stage1_role": "structural_diagnostic_not_deployment_selection",
                }
                for eps in EPSILONS:
                    r_super = ranks[eps]
                    k_star = r_super / subset_size
                    rho = 1.0 - (r_super / (N * subset_size))
                    base[f"r_super@{eps}"] = int(r_super)
                    base[f"k_star@{eps}"] = float(k_star)
                    base[f"rho@{eps}"] = float(rho)
                rows.append(base)
                print(f"    {base['subset']:<11} omega={omega:<4g} done in {elapsed:.1f}s", flush=True)

    df = pd.DataFrame(rows)
    print(f"  done; {len(df)} rows", flush=True)
    return df


def add_best_single_and_deltas(full: pd.DataFrame) -> pd.DataFrame:
    out = full.copy()
    for eps in EPSILONS:
        rho_col = f"rho@{eps}"
        k_col = f"k_star@{eps}"
        r_col = f"r_super@{eps}"
        best_single = (
            out[out["subset_size"] == 1]
            .groupby("cache", as_index=True)[rho_col]
            .max()
            .rename(f"best_single_rho@{eps}")
        )
        best_single_subset = (
            out[out["subset_size"] == 1]
            .sort_values(["cache", rho_col], ascending=[True, False])
            .drop_duplicates("cache")
            .set_index("cache")["subset"]
            .rename(f"best_single_subset@{eps}")
        )
        out = out.join(best_single, on="cache")
        out = out.join(best_single_subset, on="cache")
        out[f"delta_rho@{eps}"] = out[rho_col] - out[f"best_single_rho@{eps}"]
        out[f"discardable_sensors_equiv@{eps}"] = out["N"] - out[k_col]
        out[f"retained_sensors_equiv@{eps}"] = out[k_col]
        out[f"r_super_fraction@{eps}"] = out[r_col] / (out["N"] * out["subset_size"])
    return out


def omega_stability(full: pd.DataFrame) -> pd.DataFrame:
    rows = []
    multi = full[full["subset_size"] >= 2]
    for (cache, subset), sub in multi.groupby(["cache", "subset"]):
        hi = sub[sub["omega"].isin([5.0, 10.0])]
        if hi.empty:
            continue
        row = {"cache": cache, "subset": subset}
        for eps in EPSILONS:
            vals = hi[f"rho@{eps}"].to_numpy(dtype=float)
            row[f"omega5_10_rho_range@{eps}"] = float(vals.max() - vals.min())
        rows.append(row)
    return pd.DataFrame(rows)


def best_summary(full: pd.DataFrame) -> pd.DataFrame:
    rows = []
    stability = omega_stability(full)
    for (cache, system, scope), sub in full.groupby(["cache", "system", "scope"]):
        for eps in EPSILONS:
            rho_col = f"rho@{eps}"
            best = sub.sort_values([rho_col, "subset_size"], ascending=[False, True]).iloc[0]
            row = {
                "cache": cache,
                "system": system,
                "scope": scope,
                "N": int(best["N"]),
                "T": int(best["T"]),
                "epsilon": eps,
                "best_subset": best["subset"],
                "best_subset_size": int(best["subset_size"]),
                "best_omega": float(best["omega"]),
                "best_rho": float(best[rho_col]),
                "best_k_star": float(best[f"k_star@{eps}"]),
                "best_r_super": int(best[f"r_super@{eps}"]),
                "best_single_rho": float(best[f"best_single_rho@{eps}"]),
                "best_single_subset": best[f"best_single_subset@{eps}"],
                "delta_rho": float(best[f"delta_rho@{eps}"]),
                "time_window": best.get("time_window", "unknown"),
                "stage1_role": best["stage1_role"],
            }
            if not stability.empty and best["subset_size"] >= 2:
                hit = stability[(stability["cache"] == cache) & (stability["subset"] == best["subset"])]
                if not hit.empty:
                    row["omega5_10_rho_range"] = float(hit.iloc[0][f"omega5_10_rho_range@{eps}"])
                else:
                    row["omega5_10_rho_range"] = np.nan
            else:
                row["omega5_10_rho_range"] = np.nan
            rows.append(row)
    return pd.DataFrame(rows).sort_values(["cache", "epsilon"])


def report(dfs: list[pd.DataFrame], *, out_dir: Path, out_prefix: str) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    full = add_best_single_and_deltas(pd.concat(dfs, ignore_index=True))
    summary = best_summary(full)
    stability = omega_stability(full)

    full_csv = out_dir / f"{out_prefix}_all_configs.csv"
    summary_csv = out_dir / f"{out_prefix}_best_summary.csv"
    stability_csv = out_dir / f"{out_prefix}_omega_stability.csv"
    full.to_csv(full_csv, index=False)
    summary.to_csv(summary_csv, index=False)
    stability.to_csv(stability_csv, index=False)

    print("\n" + "=" * 78)
    print("Stage 1 revision-grade outputs")
    print("=" * 78)
    print(f"All configs:   {full_csv}")
    print(f"Best summary:  {summary_csv}")
    print(f"Omega stability: {stability_csv}")

    for cache in summary["cache"].unique():
        print(f"\n[{cache}]")
        sub = summary[summary["cache"] == cache]
        for _, r in sub.iterrows():
            print(
                f"  eps={r['epsilon']:<4g} rho={r['best_rho']:.3f} "
                f"delta={r['delta_rho']:+.3f} k*={r['best_k_star']:.1f} "
                f"subset={r['best_subset']} omega={r['best_omega']:g}"
            )


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 1 full-coverage layer-subset spectral sweep.")
    parser.add_argument("--cache", action="append", default=None, help="cache pkl path/name/glob; can pass multiple")
    parser.add_argument("--out-dir", default=str(OUT_DIR), help="revision output directory")
    parser.add_argument("--out-prefix", default="stage1_full", help="output CSV prefix")
    parser.add_argument("--n-modes-max", type=int, default=800)
    args = parser.parse_args()

    if args.cache is None:
        caches = [
            CACHE_DIR / "epa_ca_2024_N103.pkl",
            CACHE_DIR / "pems_fwy101_N300.pkl",
        ]
        caches = [c for c in caches if c.exists()]
    else:
        caches = []
        for c in args.cache:
            caches.extend(resolve_cache_arg(c))
    if not caches:
        raise FileNotFoundError("no caches to run")

    dfs = [run(c, n_modes_max=args.n_modes_max) for c in caches]
    report(dfs, out_dir=Path(args.out_dir), out_prefix=args.out_prefix)


if __name__ == "__main__":
    main()
