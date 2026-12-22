"""Stage 2 stability analysis: random with 30 seeds vs deterministic smart.

OPTIMIZED: reuses existing smart-algorithm results from
figures/stage2/stage2_summary.csv (mi_greedy / gsp_qr_pivot / entropy_greedy
are deterministic, so re-running them would just reproduce the same numbers
— and mi_greedy on TAMU 10k takes hours).

Only NEW computation: random_baseline with 30 seeds per (system, k).

Output:
  figures/stage2_stability/stability_summary.csv      merged smart + random×30
  figures/stage2_stability/stability_per_system.pdf   panel grid
  figures/stage2_stability/stability_gap_vs_spread.pdf  headline figure

Run-time on a modern laptop: ~30-60 min (depends on N).
"""

from __future__ import annotations

import pickle
import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sensingcompress.selection.reconstruction import (
    blue_reconstruct,
    random_baseline,
    reconstruction_r2,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "stage2_stability"
OUT_DIR.mkdir(parents=True, exist_ok=True)
SUMMARY_CSV = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"

K_FRAC = [0.05, 0.10, 0.20, 0.30, 0.50, 0.70]
N_RANDOM_SEEDS = 30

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


def random_30seed_one(cache_path: Path, system: str, scope: str, N_meta: int):
    print(f"\n=== {cache_path.name} ===", flush=True)
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X = cache["X"]
    T, N = X.shape
    print(f"  T={T}, N={N}", flush=True)

    X = X - X.mean(axis=0, keepdims=True)
    Sigma = (X.T @ X) / max(T - 1, 1)
    k_grid = sorted(set(max(1, int(round(N * f))) for f in K_FRAC))

    t0 = time.time()
    rand_curves: dict[int, list[float]] = {k: [] for k in k_grid}
    rand_curves_all: dict[int, list[float]] = {k: [] for k in k_grid}
    for sd in range(N_RANDOM_SEEDS):
        S_full = np.asarray(random_baseline(X, max(k_grid), seed=sd), dtype=int)
        for k in k_grid:
            Sk = S_full[:k]
            notSk = np.setdiff1d(np.arange(N), Sk)
            X_hat = blue_reconstruct(X, Sk, Sigma=Sigma, ridge=1e-6)
            rand_curves[k].append(reconstruction_r2(X, X_hat, indices=notSk))
            rand_curves_all[k].append(reconstruction_r2(X, X_hat))
        if (sd + 1) % 5 == 0 or sd == 0:
            print(f"    seed {sd+1}/{N_RANDOM_SEEDS} done  "
                  f"[{time.time()-t0:.1f}s]", flush=True)

    rows = []
    for k in k_grid:
        arr_unsel = np.array(rand_curves[k])
        arr_all   = np.array(rand_curves_all[k])
        rows.append({
            "system": system, "scope": scope, "N": N_meta, "T": T,
            "algorithm": "random_30seed",
            "k": int(k), "k_frac": k / N,
            "r2_unsel_mean": float(arr_unsel.mean()),
            "r2_unsel_std":  float(arr_unsel.std(ddof=1)),
            "r2_unsel_min":  float(arr_unsel.min()),
            "r2_unsel_max":  float(arr_unsel.max()),
            "r2_all_mean":   float(arr_all.mean()),
            "r2_all_std":    float(arr_all.std(ddof=1)),
            "n_seeds":       N_RANDOM_SEEDS,
        })
    print(f"  random 30 seeds: means {[round(r['r2_unsel_mean'],4) for r in rows]}", flush=True)
    print(f"                   stds  {[round(r['r2_unsel_std'],4) for r in rows]}", flush=True)
    print(f"  total {time.time()-t0:.1f}s", flush=True)
    return rows


def merge_with_smart(rand_rows: list[dict]) -> pd.DataFrame:
    """Read existing smart algorithm rows from stage2_summary.csv and concat."""
    smart = pd.read_csv(SUMMARY_CSV)
    smart = smart[smart["algorithm"].isin(["mi_greedy", "entropy_greedy",
                                             "gsp_qr_pivot"])].copy()
    smart["r2_unsel_mean"] = smart["r2_unsel"]
    smart["r2_unsel_std"]  = 0.0
    smart["r2_unsel_min"]  = smart["r2_unsel"]
    smart["r2_unsel_max"]  = smart["r2_unsel"]
    smart["r2_all_mean"]   = smart["r2_all"]
    smart["r2_all_std"]    = 0.0
    smart["n_seeds"]       = 1
    smart = smart[["system","scope","N","T","algorithm","k","k_frac",
                   "r2_unsel_mean","r2_unsel_std","r2_unsel_min","r2_unsel_max",
                   "r2_all_mean","r2_all_std","n_seeds"]]

    rand = pd.DataFrame(rand_rows)
    full = pd.concat([smart, rand], ignore_index=True)
    return full


def plot_stability_per_system(df: pd.DataFrame, out_pdf: Path) -> None:
    """One panel per system: R² vs k/N with random ±std band, smart points."""
    sys_groups = df.groupby(["system", "scope", "N"])
    n = len(sys_groups)
    cols = 3
    rows = (n + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(13, 3.0 * rows))
    axes_flat = axes.flatten() if hasattr(axes, "flatten") else [axes]

    colour = {
        "mi_greedy":      "#0072B2",
        "gsp_qr_pivot":   "#D55E00",
        "entropy_greedy": "#009E73",
        "random_30seed":  "#777777",
    }
    last_i = -1
    for i, ((system, scope, N), g) in enumerate(sys_groups):
        ax = axes_flat[i]
        last_i = i
        g = g.sort_values("k_frac")
        rand = g[g["algorithm"] == "random_30seed"].copy()
        if not rand.empty:
            xr = rand["k_frac"].to_numpy()
            yr = rand["r2_unsel_mean"].to_numpy()
            er = rand["r2_unsel_std"].to_numpy()
            ax.fill_between(xr, yr - 2*er, yr + 2*er, color=colour["random_30seed"],
                            alpha=0.30, label=f"random ±2σ (n={N_RANDOM_SEEDS})")
            ax.plot(xr, yr, "o:", color=colour["random_30seed"], ms=4, lw=0.8,
                    label="random mean")
        for alg in ("mi_greedy", "entropy_greedy", "gsp_qr_pivot"):
            sub = g[g["algorithm"] == alg]
            if sub.empty: continue
            ax.plot(sub["k_frac"], sub["r2_unsel_mean"], "-o",
                    color=colour[alg], lw=1.6, ms=5, label=alg)
        ax.axhline(0.95, ls=":", color="black", lw=0.6, alpha=0.5)
        ax.set_title(f"{system} {scope} (N={N})", fontsize=10)
        ax.set_xlabel("k / N", fontsize=9)
        ax.set_ylabel(r"$R^2_{\text{unsel}}$", fontsize=9)
        ax.set_ylim(-0.05, 1.05)
        ax.set_xlim(0, 0.75)
        ax.grid(alpha=0.3)
        ax.tick_params(labelsize=8)
        if i == 0:
            ax.legend(loc="lower right", fontsize=7)

    for j in range(last_i + 1, len(axes_flat)):
        axes_flat[j].set_visible(False)

    fig.suptitle("Plan B/C deterministic vs random 30-seed band  "
                 "(narrow band → smart's value is stability, not mean)",
                 fontsize=12, y=0.995, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    fig.savefig(out_pdf)
    fig.savefig(out_pdf.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"\nsaved: {out_pdf} (+ .png)")


def plot_smart_vs_random_gap(df: pd.DataFrame, out_pdf: Path) -> None:
    pick_eps = 0.20
    sys_groups = df.groupby(["system", "scope", "N"])
    pdrows = []
    for (system, scope, N), g in sys_groups:
        row_smart = g[g["algorithm"] == "mi_greedy"]
        row_rand  = g[g["algorithm"] == "random_30seed"]
        if row_smart.empty or row_rand.empty: continue
        kf_diff = (row_smart["k_frac"] - pick_eps).abs()
        idx = kf_diff.idxmin()
        smart_r2 = float(row_smart.loc[idx, "r2_unsel_mean"])
        k_match = int(row_smart.loc[idx, "k"])
        rand_match = row_rand[row_rand["k"] == k_match]
        if rand_match.empty: continue
        rand_match = rand_match.iloc[0]
        pdrows.append({
            "label":       f"{system}\n{scope}\nN={N}",
            "smart_mean":  smart_r2,
            "random_mean": float(rand_match["r2_unsel_mean"]),
            "random_std":  float(rand_match["r2_unsel_std"]),
            "gap_pp":      (smart_r2 - rand_match["r2_unsel_mean"]) * 100,
            "spread_pp":   rand_match["r2_unsel_std"] * 100 * 2,
        })
    pdat = pd.DataFrame(pdrows).sort_values("gap_pp", ascending=False)

    fig, ax = plt.subplots(figsize=(11, 5))
    x = np.arange(len(pdat))
    w = 0.4
    ax.bar(x - w/2, pdat["gap_pp"], w,
           label=r"smart − random gap (pp)",
           color="#0072B2", edgecolor="black", linewidth=0.4)
    ax.bar(x + w/2, pdat["spread_pp"], w,
           label=r"random 2σ spread (pp)",
           color="#D55E00", edgecolor="black", linewidth=0.4)
    ax.axhline(0, color="black", lw=0.6, alpha=0.5)
    ax.set_xticks(x); ax.set_xticklabels(pdat["label"], fontsize=7, rotation=0)
    ax.set_ylabel("percentage points (pp)", fontsize=10)
    ax.set_title(f"Plan C (mi_greedy) vs random — gap vs spread @ k/N≈{pick_eps}\n"
                 "(when gap > spread: smart wins on mean. when gap < spread: smart wins on stability)",
                 fontsize=11, fontweight="bold")
    ax.legend(loc="upper right", fontsize=9)
    ax.grid(alpha=0.3, axis="y")
    fig.tight_layout()
    fig.savefig(out_pdf)
    fig.savefig(out_pdf.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out_pdf} (+ .png)")


def main() -> None:
    all_rand_rows: list[dict] = []
    t0 = time.time()
    for system, scope, N_meta, cname in CACHES_TO_RUN:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            print(f"SKIP {cname}: not found", flush=True)
            continue
        rows = random_30seed_one(cpath, system, scope, N_meta)
        all_rand_rows.extend(rows)
    print(f"\nRandom 30-seed total: {(time.time()-t0)/60:.1f} min")

    df = merge_with_smart(all_rand_rows)
    csv_path = OUT_DIR / "stability_summary.csv"
    df.to_csv(csv_path, index=False)
    print(f"saved: {csv_path}  ({len(df)} rows)")

    plot_stability_per_system(df, OUT_DIR / "stability_per_system.pdf")
    plot_smart_vs_random_gap(df,   OUT_DIR / "stability_gap_vs_spread.pdf")


if __name__ == "__main__":
    main()
