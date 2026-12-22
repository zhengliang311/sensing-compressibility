"""Stage 2 Plan B: GSP-based optimal sampling (Chen 2015) on all caches.

Per 立项书 §5.4 line 246-248. Algorithm per cache:

  for each k in k_grid:
      L_norm = normalised graph Laplacian of layer L2 (Pearson) Wadj
      U_k = top k eigenvectors of L_norm (smallest k eigenvalues)
      S_k = greedy QR-pivot selection of k rows of U_k     (Plan B)
      r2_k = BLUE reconstruction R^2 of unselected nodes from X[S_k]

Outputs to figures/stage2/{stem}_gsp_curve.{pdf,png,pkl} and a per-system
summary appended to figures/stage2/stage2_summary.csv (under algorithm key
'gsp_qr_pivot').

We use Layer 2 (Pearson correlation) as the canonical single-layer choice
since it is the most universally meaningful base graph and matches what the
proposal §5.1 line 199 describes as "Pearson 相关层（线性相关）". Other layers
could be substituted by editing GRAPH_KEY below.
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
    blue_reconstruct,
    gsp_qr_pivot_select,
)
from sensingcompress.selection.reconstruction import reconstruction_r2
from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT  = Path(__file__).resolve().parents[1]
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR    = REPO_ROOT / "figures" / "stage2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

K_FRAC   = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]
GRAPH_KEY = "W_corr"             # Layer 2 (Pearson). Edit to W_mi / W_road etc.


def evaluate_one(cache_path: Path) -> dict:
    print(f"\n=== {cache_path.name} (Plan B GSP, layer={GRAPH_KEY}) ===", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X    = cache["X"]
    meta = cache.get("meta", {})
    T, N = X.shape
    W    = cache.get(GRAPH_KEY)
    if W is None:
        print(f"  cache lacks {GRAPH_KEY}; skipping", flush=True)
        return None
    print(f"  shape: T={T}, N={N}, system={meta.get('system','?')}, "
          f"signal={meta.get('signal','-')}", flush=True)

    X = X - X.mean(axis=0, keepdims=True)
    Sigma = (X.T @ X) / max(T - 1, 1)

    # Build normalised Laplacian once
    L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W, normalized=True)
    print(f"  built normalised Laplacian", flush=True)

    # Compute eigendecomposition once (we need up to k_max=70%)
    k_grid = sorted(set(max(1, int(round(N * f))) for f in K_FRAC))
    K_max  = k_grid[-1]
    t = time.time()
    if N <= 2000:
        evals, U_full = np.linalg.eigh(L)
        order = np.argsort(evals)
        U_full = U_full[:, order]
    else:
        from scipy.sparse.linalg import eigsh
        import scipy.sparse as sp
        evals, U_full = eigsh(sp.csr_matrix(L), k=K_max, which="SM")
        order = np.argsort(evals)
        U_full = U_full[:, order]
    print(f"  eigendecomp done ({time.time()-t:.1f}s), have {U_full.shape[1]} cols", flush=True)

    # For each k, take U_k = first k eigenvectors and greedy select k rows
    r2_unsel: list[float] = []
    r2_all:   list[float] = []
    S_dict: dict[int, np.ndarray] = {}
    t = time.time()
    for k in k_grid:
        if k > U_full.shape[1]:
            U_k = U_full
        else:
            U_k = U_full[:, :k]
        S_k = gsp_qr_pivot_select(U_k, k)
        S_dict[k] = S_k
        notSk = np.setdiff1d(np.arange(N), S_k)
        X_hat = blue_reconstruct(X, S_k, Sigma=Sigma, ridge=1e-6)
        r2_unsel.append(reconstruction_r2(X, X_hat, indices=notSk))
        r2_all.append(  reconstruction_r2(X, X_hat))
    r2_unsel_a = np.array(r2_unsel, dtype=float)
    r2_all_a   = np.array(r2_all,   dtype=float)
    print(f"  greedy + BLUE done ({time.time()-t:.1f}s)", flush=True)
    print(f"  R^2 unsel: {r2_unsel_a.round(3).tolist()}", flush=True)

    return {
        "k_grid": k_grid,
        "S": S_dict,
        "r2_unsel": r2_unsel_a,
        "r2_all":   r2_all_a,
        "meta": {**meta, "N": N, "T": T, "graph": GRAPH_KEY},
    }


def plot_one(eval_data: dict, out_pdf: Path) -> None:
    k_grid = eval_data["k_grid"]
    meta = eval_data["meta"]
    N = meta["N"]

    fig, ax = plt.subplots(figsize=(5.5, 3.5))
    fracs = np.array(k_grid) / N
    ax.plot(fracs, eval_data["r2_unsel"], "^-", label="Plan B GSP QR-pivot",
            color="C3")
    ax.axhline(0.9975, color="k", ls=":", lw=0.8, alpha=0.5)
    ax.axhline(0.99,   color="k", ls=":", lw=0.8, alpha=0.5)
    ax.axhline(0.96,   color="k", ls=":", lw=0.8, alpha=0.5)
    ax.set_xlabel("k / N")
    ax.set_ylabel(r"$R^2$ on unselected nodes (BLUE)")
    ax.set_title(f"Plan B GSP — {meta.get('system','?')} N={N} T={meta.get('T','?')}"
                 + (f" ({meta['signal']})" if meta.get('signal') else ""))
    ax.set_ylim(-0.05, 1.05)
    ax.set_xlim(0, max(fracs) * 1.05)
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(out_pdf)
    fig.savefig(out_pdf.with_suffix(".png"), dpi=150)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None)
    args = parser.parse_args()
    caches = ([Path(c) for c in args.cache] if args.cache
              else sorted(CACHE_DIR.glob("*.pkl")))

    rows = []
    for cp in caches:
        try:
            data = evaluate_one(cp)
        except Exception as e:
            print(f"  FAILED {cp.name}: {type(e).__name__}: {e}", flush=True)
            continue
        if data is None:
            continue
        with open(OUT_DIR / f"{cp.stem}_gsp_curve.pkl", "wb") as f:
            pickle.dump(data, f)
        plot_one(data, OUT_DIR / f"{cp.stem}_gsp_curve.pdf")

        meta = data["meta"]
        for ki, k in enumerate(data["k_grid"]):
            rows.append({
                "system":   meta.get("system","?"),
                "scope":    meta.get("scope", meta.get("signal", "-")),
                "N":        meta["N"],
                "T":        meta["T"],
                "algorithm":"gsp_qr_pivot",
                "k":        k,
                "k_frac":   k / meta["N"],
                "r2_unsel": float(data["r2_unsel"][ki]),
                "r2_all":   float(data["r2_all"][ki]),
            })

    df_new = pd.DataFrame(rows)
    summary_csv = OUT_DIR / "stage2_summary.csv"
    if summary_csv.exists():
        df_old = pd.read_csv(summary_csv)
        # remove any prior gsp_qr_pivot rows so re-runs don't accumulate dupes
        df_old = df_old[df_old["algorithm"] != "gsp_qr_pivot"]
        df_full = pd.concat([df_old, df_new], ignore_index=True)
    else:
        df_full = df_new
    df_full.to_csv(summary_csv, index=False)
    print(f"\nupdated summary: {summary_csv}  ({len(df_full)} rows total, "
          f"{len(df_new)} added by Plan B)")


if __name__ == "__main__":
    main()
