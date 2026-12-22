"""Stage 2 evaluation: Plan A — Gumbel-Softmax differentiable selection.

Per 立项书 §5.4 Plan A is the proposal's *主线 (main-line)* selector.
Mirrors the layout of stage2_greedy_evaluate.py / stage2_gsp_evaluate.py
so that the resulting CSV rows slot directly into the project-wide
figures/stage2/stage2_summary.csv.

Algorithm at each k value:
  1. Train a Gumbel-TopK selector with soft-BLUE surrogate for ``n_steps``
     iterations, using the standard temperature-annealed Plackett-Luce
     relaxation (sensingcompress.selection.gumbel).
  2. Run ``n_seeds`` (default 3) independent inits; pick the seed whose
     learned hard top-k attains the highest R^2_unsel under the standard
     BLUE-from-Sigma evaluator (same metric as Plan B/C).
  3. Re-run BLUE reconstruction with that hard top-k → r2_unsel, r2_all.
  4. Append a CSV row with algorithm='gumbel'.

Device: auto-detects CUDA via torch.cuda.is_available(); pass --device cpu
to force CPU (useful for debugging or memory-constrained boxes).

CLI:
  python scripts/stage2_gumbel_evaluate.py --cache <pkl> [--device cpu|cuda]
                                            [--seeds N] [--steps N]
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
    GumbelTrainConfig,
    gumbel_topk_select_multiseed,
)
from sensingcompress.selection.reconstruction import (
    blue_reconstruct,
    reconstruction_r2,
)

REPO_ROOT  = Path(__file__).resolve().parents[1]
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR    = REPO_ROOT / "figures" / "stage2"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Same fractional grid as Plan C / Plan B
K_FRAC = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]


def evaluate_one(cache_path: Path, device: str, n_seeds: int,
                  n_steps: int, lr: float) -> dict:
    print(f"\n=== {cache_path.name} ===  device={device}", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X    = cache["X"]
    meta = cache.get("meta", {})
    T, N = X.shape
    print(f"  shape: T={T}, N={N}, system={meta.get('system','?')}, "
          f"signal={meta.get('signal','-')}", flush=True)

    X = X - X.mean(axis=0, keepdims=True)
    Sigma = (X.T @ X) / max(T - 1, 1)
    print(f"  Sigma trace = {np.trace(Sigma):.2e}", flush=True)

    k_grid = sorted(set(max(1, int(round(N * f))) for f in K_FRAC))
    print(f"  k_grid: {k_grid}", flush=True)

    # Per-k sweep
    rows: dict[str, list] = {"k": [], "S": [], "r2_unsel": [], "r2_all": [],
                              "all_seed_r2_unsel": []}
    total_t0 = time.time()
    for ki, k in enumerate(k_grid):
        t0 = time.time()
        cfg = GumbelTrainConfig(n_steps=n_steps, lr=lr,
                                tau_start=1.0, tau_end=0.05,
                                cardinality_lambda=0.5,
                                soft_basis_dim=0,                  # 0 = use r=k
                                ridge=1e-4,
                                log_every=max(n_steps // 4, 1))
        print(f"\n  -- k={k} ({k/N*100:.1f}% of N)  "
              f"[k {ki+1}/{len(k_grid)}] --", flush=True)
        S, all_r2 = gumbel_topk_select_multiseed(
            X, k=k, Sigma_np=Sigma, n_seeds=n_seeds, cfg=cfg,
            device=device, verbose=True,
        )
        # Hard eval (re-run BLUE for r2_unsel/r2_all)
        notS = np.setdiff1d(np.arange(N), S)
        X_hat = blue_reconstruct(X, S, Sigma=Sigma, ridge=1e-4)
        r2_unsel = reconstruction_r2(X, X_hat, indices=notS)
        r2_all   = reconstruction_r2(X, X_hat)
        rows["k"].append(int(k))
        rows["S"].append(S.tolist())
        rows["r2_unsel"].append(float(r2_unsel))
        rows["r2_all"].append(float(r2_all))
        rows["all_seed_r2_unsel"].append([float(x) for x in all_r2])
        print(f"    -> best-of-{n_seeds}: R^2_unsel={r2_unsel:.4f}, "
              f"R^2_all={r2_all:.4f}  (per-seed: {[round(x,4) for x in all_r2]})  "
              f"[{time.time()-t0:.1f}s]", flush=True)

    print(f"\n  total wall time: {(time.time()-total_t0)/60:.2f} min", flush=True)
    return {
        "k_grid": k_grid,
        "results": {
            "gumbel": {
                "k":        np.asarray(rows["k"]),
                "r2_unsel": np.asarray(rows["r2_unsel"]),
                "r2_all":   np.asarray(rows["r2_all"]),
                "S_per_k":  rows["S"],
                "all_seed_r2_unsel": rows["all_seed_r2_unsel"],
            }
        },
        "meta": {**meta, "N": N, "T": T},
    }


def plot_one(eval_data: dict, out_pdf: Path) -> None:
    k_grid  = eval_data["k_grid"]
    results = eval_data["results"]
    meta    = eval_data["meta"]
    N       = meta["N"]
    fig, ax = plt.subplots(figsize=(5.5, 3.5))
    fracs = np.array(k_grid) / N
    if "gumbel" in results:
        ax.plot(fracs, results["gumbel"]["r2_unsel"], "D-",
                label="Gumbel-TopK (Plan A, best-of-3)", color="C3")
        # Light envelope of all seeds
        seed_curves = np.array(results["gumbel"]["all_seed_r2_unsel"])
        ax.fill_between(fracs, seed_curves.min(axis=1), seed_curves.max(axis=1),
                        alpha=0.15, color="C3", label="seed envelope")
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


def detect_device(arg: str) -> str:
    if arg != "auto":
        return arg
    try:
        import torch
        if torch.cuda.is_available():
            return "cuda"
    except Exception:
        pass
    return "cpu"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", action="append", default=None,
                        help="specific cache pkl path; can pass multiple. "
                             "Defaults to all path_b_cache/*.pkl.")
    parser.add_argument("--device", default="auto",
                        help="auto | cpu | cuda | cuda:0 ...")
    parser.add_argument("--seeds", type=int, default=5)
    parser.add_argument("--steps", type=int, default=6000)
    parser.add_argument("--lr",    type=float, default=5e-2)
    args = parser.parse_args()

    device = detect_device(args.device)
    try:
        import torch
        print(f"torch={torch.__version__}  cuda_available={torch.cuda.is_available()}  "
              f"device={device}", flush=True)
        if device.startswith("cuda"):
            print(f"  GPU: {torch.cuda.get_device_name(0)}  "
                  f"mem={torch.cuda.get_device_properties(0).total_memory/1e9:.1f} GB",
                  flush=True)
    except Exception as e:
        print(f"torch import error: {e}", flush=True)
        raise

    if args.cache:
        caches = [Path(c) for c in args.cache]
    else:
        caches = sorted(CACHE_DIR.glob("*.pkl"))
    print(f"\ncaches: {[c.name for c in caches]}", flush=True)

    summary_rows = []
    for cache_path in caches:
        try:
            data = evaluate_one(cache_path, device=device,
                                n_seeds=args.seeds, n_steps=args.steps,
                                lr=args.lr)
        except Exception as e:
            print(f"  FAILED {cache_path.name}: {type(e).__name__}: {e}", flush=True)
            continue

        stem = cache_path.stem
        out_pkl = OUT_DIR / f"{stem}_gumbel_curve.pkl"
        with open(out_pkl, "wb") as f:
            pickle.dump(data, f)
        plot_one(data, OUT_DIR / f"{stem}_gumbel_curve.pdf")

        meta = data["meta"]
        r = data["results"]["gumbel"]
        for ki, k in enumerate(data["k_grid"]):
            summary_rows.append({
                "system":   meta.get("system","?"),
                "scope":    meta.get("scope", meta.get("signal", "-")),
                "N":        meta["N"],
                "T":        meta["T"],
                "algorithm": "gumbel",
                "k":        k,
                "k_frac":   k / meta["N"],
                "r2_unsel": float(r["r2_unsel"][ki]),
                "r2_all":   float(r["r2_all"][ki]),
            })

    df = pd.DataFrame(summary_rows)
    csv = OUT_DIR / "stage2_summary_gumbel.csv"
    df.to_csv(csv, index=False)
    print(f"\nsaved summary: {csv}  ({len(df)} rows)")
    print("To merge into project stage2_summary.csv:")
    print(f"  cat {csv} | tail -n +2 >> figures/stage2/stage2_summary.csv")


if __name__ == "__main__":
    main()
