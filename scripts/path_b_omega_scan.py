"""Path B Experiment 1: ω (inter-layer coupling) scan.

Hypothesis: Theorem 1' multilayer might require a non-default coupling weight
to deliver compression gain over single-layer. The original ω = 1.0 was an
arbitrary choice in 立项书 §4.2 line 148-150 (the formula introduces C with
no prescribed magnitude). Here we scan ω ∈ {0, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0}
on the cached 4-layer-static configuration for both PeMS and EPA, and check
whether *any* ω makes A multilayer beat the best single-layer baseline at
either system.

Output: tables + plot of compression-vs-ω at each epsilon.
"""

from __future__ import annotations

import argparse
import pickle
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.theory import (
    effective_bandwidth,
    lift_node_signal_to_super,
    spectral_energy_distribution,
    super_eigendecompose,
    super_laplacian,
)
from sensingcompress.theory.gsp import graph_laplacian, laplacian_spectrum
from sensingcompress.viz.style import OKABE_ITO, set_nature_style

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR = REPO_ROOT / "figures" / "path_b_omega_scan"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
OMEGAS = (0.0, 0.1, 0.5, 1.0, 2.0, 5.0, 10.0)


def evaluate_super(layer_laplacians, X, omega, n_modes_max=800):
    n_layers = len(layer_laplacians)
    L_super = super_laplacian(
        layer_laplacians,
        layer_grid_shape=(n_layers, 1),
        inter_layer_omega=omega,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_modes = min(L_super.shape[0] - 1, n_modes_max)
    _, U = super_eigendecompose(L_super, n_modes=n_modes)
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    return {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}


def evaluate_single(W: sp.spmatrix, X: np.ndarray):
    L = graph_laplacian(W.toarray(), normalized=True)
    _, U = laplacian_spectrum(L, k=None)
    cum = spectral_energy_distribution(X.T, U)
    return {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}


def run(cache_path: Path, primary_layer1: str = "auto") -> dict:
    print(f"\n--- {cache_path.name} ---")
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X = cache["X"]; N = X.shape[1]; T = X.shape[0]
    print(f"  N={N}, T={T}, system={cache['meta']['system']}")

    # Pick Layer 1: prefer freeway road topology where present (PeMS),
    # otherwise distance K-NN (EPA). This matches the 2026-04-25 corrected setup.
    if primary_layer1 == "auto":
        layer1 = cache["W_road"] if cache["W_road"] is not None else cache["W_dist"]
        layer1_name = "road" if cache["W_road"] is not None else "distance"
    else:
        layer1 = cache[f"W_{primary_layer1}"]
        layer1_name = primary_layer1

    L1 = graph_laplacian(layer1.toarray(),       normalized=True)
    L2 = graph_laplacian(cache["W_corr"].toarray(), normalized=True)
    L3 = graph_laplacian(cache["W_mi"].toarray(),   normalized=True)
    L4 = graph_laplacian(cache["W_gran"].toarray(), normalized=True)
    base_layers = [L1, L2, L3, L4]
    print(f"  Layer 1 = {layer1_name}")

    # Single-layer baselines
    print("  single-layer baselines:")
    singles = {
        "L1": evaluate_single(layer1, X),
        "L2_corr": evaluate_single(cache["W_corr"], X),
        "L3_mi":   evaluate_single(cache["W_mi"], X),
        "L4_gran": evaluate_single(cache["W_gran"], X),
    }
    for k, rs in singles.items():
        s = "  ".join(
            f"{eps}:{(N-r)/N:.0%}({r})" for eps, r in rs.items()
        )
        print(f"    {k:<10}  {s}")

    # ω scan on 4-layer multilayer
    print("  ω scan (4-static-layer multilayer A):")
    omega_results = {}
    for omega in OMEGAS:
        t0 = time.time()
        rs = evaluate_super(base_layers, X, omega)
        omega_results[omega] = rs
        s = "  ".join(
            f"{eps}:{(N-r)/N:.0%}({r})" for eps, r in rs.items()
        )
        print(f"    ω={omega:5.2f} ({time.time()-t0:5.1f}s): {s}")

    return {
        "system": cache["meta"]["system"], "N": N, "T": T,
        "singles": singles, "omegas": omega_results, "layer1": layer1_name,
    }


def report(all_results: list[dict]) -> None:
    set_nature_style()
    print("\n" + "=" * 78)
    print("  Path B Experiment 1 summary: ω scan vs single-layer baselines")
    print("=" * 78)

    rows = []
    for res in all_results:
        N = res["N"]
        # Best single layer per ε
        best_single = {
            eps: max(res["singles"].values(), key=lambda d: -d[eps])[eps]
            for eps in EPSILONS
        }
        best_single_pct = {eps: (N - r) / N for eps, r in best_single.items()}
        # Best ω per ε
        best_omega = {
            eps: max(res["omegas"].items(), key=lambda kv: -kv[1][eps])
            for eps in EPSILONS
        }
        for eps in EPSILONS:
            o, rs = best_omega[eps]
            row = {
                "system": res["system"], "N": N, "ε": eps,
                "best single layer": f"{best_single_pct[eps]:.0%} (r={best_single[eps]})",
                "best A ω-scan": f"{(N - rs[eps]) / N:.0%} (r={rs[eps]} @ ω={o})",
                "Δ": f"{(best_single[eps] - rs[eps]) / N * 100:+.0f}pp"
                     if rs[eps] != best_single[eps] else "0pp",
            }
            rows.append(row)
    df = pd.DataFrame(rows)
    print(df.to_string(index=False))

    # Plot ω vs compression at ε=0.20 (the proposal's primary target)
    fig, ax = plt.subplots(figsize=(7.2, 3.4), constrained_layout=True)
    palette = OKABE_ITO
    for i, res in enumerate(all_results):
        N = res["N"]
        sys = res["system"]
        ws = list(res["omegas"].keys())
        # 4 epsilons -> 4 lines per system
        for j, eps in enumerate(EPSILONS):
            comps = [(N - res["omegas"][w][eps]) / N for w in ws]
            best_single = max(res["singles"].values(), key=lambda d: -d[eps])[eps]
            best_single_comp = (N - best_single) / N
            ax.plot(ws, comps, "o-", color=palette[(i * 4 + j) % len(palette)],
                    lw=1.0, ms=3,
                    label=f"{sys.upper()} A, ε={eps}")
            ax.axhline(best_single_comp, color=palette[(i * 4 + j) % len(palette)],
                       ls=":", lw=0.6)
    ax.set_xlabel("ω (inter-layer coupling)")
    ax.set_ylabel("per-N compression")
    ax.set_xscale("symlog", linthresh=0.1)
    ax.set_title("Path B Exp 1: ω scan, 4-static-layer A vs best single (dotted = single)")
    ax.legend(fontsize=5, loc="lower right", ncol=2)
    fig.savefig(OUT_DIR / "omega_scan.pdf")
    fig.savefig(OUT_DIR / "omega_scan.png", dpi=300)
    print(f"\nSaved: {OUT_DIR/'omega_scan.pdf'}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None,
                        help="cache pickle path; repeat to compare; default = both")
    args = parser.parse_args()

    if args.cache is None:
        caches = [
            CACHE_DIR / "epa_ca_2024_N103.pkl",
            CACHE_DIR / "pems_fwy101_N300.pkl",
        ]
        caches = [c for c in caches if c.exists()]
    else:
        caches = [Path(c) for c in args.cache]

    if not caches:
        raise SystemExit("No cache files; run path_b_layer_cache.py first.")

    results = [run(c) for c in caches]
    report(results)


if __name__ == "__main__":
    main()
