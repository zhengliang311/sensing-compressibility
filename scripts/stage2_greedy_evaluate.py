"""Stage 2 evaluation: Plan C submodular greedy on every cached system.

Per 立项书 §4.2 Theorem 2 + §5.4 Plan C, runs Krause-Singh-Guestrin (2008)
mutual-information greedy on each cached signal X, plus an entropy-greedy
variant and a random baseline. Outputs:

  * Selection trajectory (which sensors picked, in what order)
  * Reconstruction R^2 vs k curve (BLUE predictor on unselected sensors)
  * Comparison against epsilon-bandwidth upper bound (from Stage 1) at
    matching k = r*(eps) values

Reconstruction R^2 thresholds we report (mirrors Stage 1 epsilons):
  k(R^2 >= 0.9975)   ~ eps=0.05
  k(R^2 >= 0.99  )   ~ eps=0.10
  k(R^2 >= 0.96  )   ~ eps=0.20
  k(R^2 >= 0.75  )   ~ eps=0.50

Cache files expected at data/path_b_cache/*.pkl. We pickle the result tables
to figures/stage2/{system_name}_greedy_curve.pkl and a summary CSV.
"""

from __future__ import annotations

import argparse
import pickle
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sensingcompress.selection import (
    entropy_greedy,
    evaluate_selection_curve,
    mi_greedy,
)
from sensingcompress.selection.reconstruction import random_baseline

REPO_ROOT  = Path(__file__).resolve().parents[1]
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR    = REPO_ROOT / "figures" / "stage2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Selection grid as fractions of N (matches proposal §5.5 module E thresholds)
K_FRAC = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]


def evaluate_one(cache_path: Path) -> dict:
    print(f"\n=== {cache_path.name} ===", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X    = cache["X"]
    meta = cache.get("meta", {})
    T, N = X.shape
    print(f"  shape: T={T}, N={N}, system={meta.get('system','?')}, "
          f"signal={meta.get('signal','-')}", flush=True)

    # Centre defensively
    X = X - X.mean(axis=0, keepdims=True)
    Sigma = (X.T @ X) / max(T - 1, 1)
    print(f"  Sigma trace = {np.trace(Sigma):.2e}", flush=True)

    k_grid = sorted(set(max(1, int(round(N * f))) for f in K_FRAC))
    print(f"  k_grid: {k_grid}", flush=True)

    out: dict[str, dict] = {}

    # Plan C: MI greedy (recommended)
    t0 = time.time()
    print(f"  running MI greedy (Krause 2008) ...", flush=True)
    out["mi_greedy"]      = evaluate_selection_curve(X, mi_greedy,      k_grid, Sigma=Sigma)
    print(f"    done in {time.time()-t0:.1f}s; R^2 unsel = "
          f"{out['mi_greedy']['r2_unsel'].round(3).tolist()}", flush=True)

    # Plan C variant: entropy greedy (uncertainty sampling)
    t0 = time.time()
    print(f"  running entropy greedy ...", flush=True)
    out["entropy_greedy"] = evaluate_selection_curve(X, entropy_greedy, k_grid, Sigma=Sigma)
    print(f"    done in {time.time()-t0:.1f}s; R^2 unsel = "
          f"{out['entropy_greedy']['r2_unsel'].round(3).tolist()}", flush=True)

    # Random baseline (averaged over 3 seeds)
    t0 = time.time()
    rng_seeds = [0, 1, 2]
    rand_unsel = []
    rand_all   = []
    for sd in rng_seeds:
        rand_curve = evaluate_selection_curve(
            X,
            lambda Xi, k, sd=sd: random_baseline(Xi, k, seed=sd),
            k_grid, Sigma=Sigma,
        )
        rand_unsel.append(rand_curve["r2_unsel"])
        rand_all.append(rand_curve["r2_all"])
    out["random"] = {
        "k": k_grid,
        "r2_unsel": np.mean(np.stack(rand_unsel, axis=0), axis=0),
        "r2_unsel_std": np.std(np.stack(rand_unsel, axis=0), axis=0),
        "r2_all":   np.mean(np.stack(rand_all, axis=0), axis=0),
    }
    print(f"  random ({len(rng_seeds)} seeds, {time.time()-t0:.1f}s); "
          f"R^2 unsel = {out['random']['r2_unsel'].round(3).tolist()}", flush=True)

    return {"k_grid": k_grid, "results": out, "meta": {**meta, "N": N, "T": T}}


def plot_one(eval_data: dict, out_pdf: Path) -> None:
    k_grid  = eval_data["k_grid"]
    results = eval_data["results"]
    meta    = eval_data["meta"]
    N       = meta["N"]

    fig, ax = plt.subplots(figsize=(5.5, 3.5))
    fracs = np.array(k_grid) / N
    if "mi_greedy" in results:
        ax.plot(fracs, results["mi_greedy"]["r2_unsel"], "o-",
                label="MI greedy (Plan C)", color="C0")
    if "entropy_greedy" in results:
        ax.plot(fracs, results["entropy_greedy"]["r2_unsel"], "s--",
                label="entropy greedy", color="C1")
    if "random" in results:
        r = results["random"]
        ax.errorbar(fracs, r["r2_unsel"], yerr=r["r2_unsel_std"],
                    fmt="x:", label="random (3-seed mean)", color="C2")
    ax.axhline(0.9975, color="k", ls=":", lw=0.8, alpha=0.5)
    ax.axhline(0.99,   color="k", ls=":", lw=0.8, alpha=0.5)
    ax.axhline(0.96,   color="k", ls=":", lw=0.8, alpha=0.5)
    ax.set_xlabel("k / N (fraction of sensors retained)")
    ax.set_ylabel(r"$R^2$ on unselected nodes (BLUE)")
    ax.set_title(f"{meta.get('system','?')} N={N} T={meta.get('T','?')}"
                 + (f" ({meta['signal']})" if meta.get('signal') else ""))
    ax.set_ylim(-0.05, 1.05)
    ax.set_xlim(0, max(fracs) * 1.05)
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_pdf)
    fig.savefig(out_pdf.with_suffix(".png"), dpi=150)
    plt.close(fig)
    print(f"  saved plot: {out_pdf.name} (+ .png)", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None,
                        help="specific cache pkl path; can pass multiple. "
                             "Defaults to all path_b_cache/*.pkl.")
    args = parser.parse_args()

    if args.cache:
        caches = [Path(c) for c in args.cache]
    else:
        caches = sorted(CACHE_DIR.glob("*.pkl"))
    print(f"caches: {[c.name for c in caches]}", flush=True)

    summary_rows = []
    for cache_path in caches:
        try:
            data = evaluate_one(cache_path)
        except Exception as e:
            print(f"  FAILED {cache_path.name}: {type(e).__name__}: {e}", flush=True)
            continue

        stem = cache_path.stem
        out_pkl = OUT_DIR / f"{stem}_greedy_curve.pkl"
        with open(out_pkl, "wb") as f:
            pickle.dump(data, f)
        plot_one(data, OUT_DIR / f"{stem}_greedy_curve.pdf")

        meta = data["meta"]
        for alg in ("mi_greedy", "entropy_greedy", "random"):
            if alg not in data["results"]:
                continue
            r = data["results"][alg]
            for ki, k in enumerate(data["k_grid"]):
                summary_rows.append({
                    "system":   meta.get("system","?"),
                    "scope":    meta.get("scope", meta.get("signal", "-")),
                    "N":        meta["N"],
                    "T":        meta["T"],
                    "algorithm": alg,
                    "k":        k,
                    "k_frac":   k / meta["N"],
                    "r2_unsel": float(r["r2_unsel"][ki]),
                    "r2_all":   float(r["r2_all"][ki]),
                })

    df = pd.DataFrame(summary_rows)
    df.to_csv(OUT_DIR / "stage2_summary.csv", index=False)
    print(f"\nsaved summary: {OUT_DIR / 'stage2_summary.csv'}  ({len(df)} rows)")


if __name__ == "__main__":
    main()
