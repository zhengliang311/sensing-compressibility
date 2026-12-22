"""PeMS Theorem 1 / Theorem 1' evaluation — strict parallel of EPA pipeline.

Maps to proposal sections (same structure as scripts/epa_theorem1prime.py):
  §5.1 line 196-204  -- 5-layer construction (Layer 1-4 static + Layer 5 temporal)
  §10.1 line 421-435 -- PeMS data acquisition + preprocessing
  §4.2 line 146-156  -- Theorem 1' super-Laplacian
  §5.5 line 261     -- evaluation epsilons {0.05, 0.10, 0.20, 0.50}

PeMS-specific Layer-1 reading (vs EPA §10.4):
  PeMS HAS physical infrastructure — the freeway itself. Layer 1 is therefore
  the actual K-NN distance graph between mainline detectors along their shared
  freeway, NOT a "functional network" substitute. (For our linear-freeway test
  this is equivalent to "neighbours along the road".)

Subset choice (stated in user-visible output):
  Mainline detectors on US-101 only -- 673 stations after Type=='ML' filter.
  This isolates the canonical "near-1D linear topology" that the GSP-PeMS
  literature claims is highly compressible (90%+ at strict precision).
  If 101-only achieves 90%+, the next experiment will scale up to full D04.

Layer 5 (动态时变层) realisation:
  7 daily Pearson correlation snapshots over the 2026-04-13 .. 2026-04-19 week.
  Each snapshot uses 288 timesteps (5-min over 24h). This matches the EPA
  configuration (12 monthly snapshots over 366 days) in *spirit*: equally-sized
  contiguous time windows applied to the dominant time-varying layer (Pearson).
"""

from __future__ import annotations

import time
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.data.loaders import (
    load_pems_5min_range,
    load_pems_metadata,
    pems_mainline_stations,
)
from sensingcompress.graphs import (
    correlation_pearson,
    freeway_topology,
    granger_causality,
    mutual_information,
    physical_distance_knn,
)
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
PEMS_DIR = REPO_ROOT / "data" / "pems"
META_PATH = PEMS_DIR / "d04_text_meta_2026_04_08.txt"
OUT_DIR = REPO_ROOT / "figures" / "pems_theorem1prime"
OUT_DIR.mkdir(parents=True, exist_ok=True)

EPSILONS = (0.05, 0.10, 0.20, 0.50)
INTER_LAYER_OMEGA = 1.0
TARGET_FREEWAYS = (101,)            # one freeway only for first PeMS test
MIN_PCT_OBSERVED = 50               # quality threshold for raw 5-min data

# Stratified subsample along Abs_PM: keeping every k-th station preserves the
# 1D linear topology while keeping MI/Granger tractable. Set to None to
# disable. EPA was N=103; we match that order of magnitude here for direct
# apples-to-apples comparison.
SUBSAMPLE_N = 300


def load_pems_signal_matrix(target_freeways: tuple[int, ...]) -> tuple[
    np.ndarray, pd.DatetimeIndex, pd.DataFrame
]:
    """Load 7 days of D04 5-min flow, restricted to mainline detectors on the
    target freeways. Returns (X, dates, coords)."""
    meta = load_pems_metadata(META_PATH)
    ml = pems_mainline_stations(meta)
    sub = ml[ml["Fwy"].isin(list(target_freeways))]
    print(f"  metadata: {len(meta)} all, {len(ml)} ML, {len(sub)} on Fwy{target_freeways}")

    # Stratified subsample: sort by Abs_PM (post-mile) and take every k-th
    # station so we cover the full freeway extent uniformly. This preserves
    # the 1D linear topology that gives PeMS its high compressibility.
    if SUBSAMPLE_N is not None and len(sub) > SUBSAMPLE_N:
        sub_sorted = sub.sort_values("Abs_PM")
        step = len(sub_sorted) / SUBSAMPLE_N
        idx = np.round(np.arange(SUBSAMPLE_N) * step).astype(int)
        sub = sub_sorted.iloc[idx]
        print(f"  subsampled to N={len(sub)} along Abs_PM "
              f"(every {step:.1f}-th station)")

    daily_files = sorted(PEMS_DIR.glob("d04_text_station_5min_2026_04_*.txt.gz"))
    print(f"  loading {len(daily_files)} daily 5-min files ...")
    t0 = time.time()
    pm = load_pems_5min_range(
        [str(p) for p in daily_files],
        metric="total_flow",
        station_filter=[int(s) for s in sub.index.astype("Int64").dropna().tolist()],
    )
    print(f"  loaded ({time.time() - t0:.1f}s); raw matrix {pm.shape}")

    # Coverage filter: drop stations with too many missing 5-min samples
    pm = pm.dropna(axis=1, thresh=int(0.7 * pm.shape[0]))
    pm = pm.interpolate(axis=0, limit_direction="both").bfill().ffill()
    # Keep enriched metadata columns (Lat/Lon + Fwy + Dir + Abs_PM) for both
    # the geographic-K-NN baseline and the freeway-topology Layer 1.
    coords = sub.loc[pm.columns, ["Latitude", "Longitude", "Fwy", "Dir", "Abs_PM"]].copy()
    coords["Latitude"] = coords["Latitude"].astype(float)
    coords["Longitude"] = coords["Longitude"].astype(float)
    coords["Abs_PM"] = coords["Abs_PM"].astype(float)
    coords["Fwy"] = coords["Fwy"].astype("Int64").astype(int)
    coords["Dir"] = coords["Dir"].astype(str)
    print(f"  after coverage filter: {pm.shape}")

    # log(1 + flow) transform; PeMS flow is heavy-tailed (zero up to thousands)
    X = np.log1p(pm.to_numpy(dtype=np.float64))
    X = X - X.mean(axis=0, keepdims=True)
    return X, pd.DatetimeIndex(pm.index), coords


def daily_pearson_slices(
    X: np.ndarray, dates: pd.DatetimeIndex, k: int = 8,
) -> tuple[list[sp.csr_matrix], list[str]]:
    """Layer 5 -- 7 daily Pearson correlation snapshots."""
    snapshots = []
    labels = []
    by_day = pd.Series(dates.date).reset_index(drop=True)
    unique_days = sorted(by_day.unique())
    for d in unique_days:
        mask = by_day == d
        chunk = X[mask.to_numpy()]
        if chunk.shape[0] < 50:
            continue
        W = correlation_pearson(chunk, k=k)
        snapshots.append(W)
        labels.append(str(d))
    return snapshots, labels


def evaluate_super(
    name: str,
    layer_laplacians: list[np.ndarray],
    X: np.ndarray,
    n_modes_max: int = 800,
) -> dict:
    n_layers = len(layer_laplacians)
    L_super = super_laplacian(
        layer_laplacians,
        layer_grid_shape=(n_layers, 1),
        inter_layer_omega=INTER_LAYER_OMEGA,
        inter_time_tau=0.0,
        normalized=False,
    )
    n_super = L_super.shape[0]
    n_modes = min(n_super - 1, n_modes_max)
    print(f"  [{name}] L={n_layers}  super-size={n_super}  "
          f"requesting {n_modes} smallest eigenpairs ...")
    t0 = time.time()
    _, U = super_eigendecompose(L_super, n_modes=n_modes)
    print(f"    eigendecomp {time.time() - t0:.1f}s")
    X_super = np.array([
        lift_node_signal_to_super(X[t], L_count=n_layers, T_count=1)
        for t in range(X.shape[0])
    ]).T
    cum = spectral_energy_distribution(X_super, U)
    rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
    return {"name": name, "n_layers": n_layers, "rs": rs, "cum": cum, "n_super": n_super}


def evaluate_single_layer(name: str, W: sp.spmatrix, X: np.ndarray) -> dict:
    L = graph_laplacian(W.toarray(), normalized=True)
    evals, U = laplacian_spectrum(L, k=None)
    cum = spectral_energy_distribution(X.T, U)
    rs = {eps: effective_bandwidth(cum, eps) for eps in EPSILONS}
    print(f"  [{name}] N={W.shape[0]}: r* = {rs}")
    return {"name": name, "n_layers": 1, "rs": rs, "cum": cum, "n_super": W.shape[0]}


def main() -> None:
    set_nature_style()
    t0 = time.time()
    print(f"=== PeMS Theorem 1' eval (Fwy {TARGET_FREEWAYS}, 1 week) ===\n")
    print("Step 1: load + filter")
    X, dates, coords = load_pems_signal_matrix(TARGET_FREEWAYS)
    T, N = X.shape
    print(f"  signal matrix: T={T} 5-min steps, N={N} stations\n")

    print("Step 2: build static layers (full week)")
    # Layer 1: along-freeway road topology per 立项书 §5.1 line 198 + 执行方案
    # §10.1 line 434. Stations are connected only to upstream/downstream
    # neighbours on the SAME (Fwy, Dir) by Abs_PM order. This is the strict
    # implementation of "道路连接" (road connections) as opposed to a
    # geographic-distance K-NN.
    W_road = freeway_topology(
        fwy=coords["Fwy"].to_numpy(),
        direction=coords["Dir"].to_numpy(),
        abs_pm=coords["Abs_PM"].to_numpy(),
        k=4, sigma_pm=1.0,
    )
    deg_road = (W_road > 0).sum(axis=1).A1
    print(f"  road topology: avg degree = {deg_road.mean():.2f}, "
          f"min = {deg_road.min()}, max = {deg_road.max()}")
    W_corr = correlation_pearson(X, k=8)
    print(f"  dist + corr built ({time.time() - t0:.1f}s elapsed)")
    W_mi = mutual_information(X, k_neighbors=5, k=8)
    print(f"  MI built ({time.time() - t0:.1f}s elapsed)")
    W_gran_dir = granger_causality(X, max_lag=3, alpha=0.05)
    W_gran = W_gran_dir.maximum(W_gran_dir.T)
    print(f"  Granger built ({time.time() - t0:.1f}s elapsed)")

    print("\nStep 3: build Layer 5 (7 daily Pearson snapshots)")
    monthly_W, day_labels = daily_pearson_slices(X, dates, k=8)
    monthly_L = [graph_laplacian(W.toarray(), normalized=True) for W in monthly_W]
    print(f"  Layer 5: {len(monthly_W)} daily slices: {day_labels}")

    L_road = graph_laplacian(W_road.toarray(), normalized=True)
    L_corr = graph_laplacian(W_corr.toarray(), normalized=True)
    L_mi   = graph_laplacian(W_mi.toarray(), normalized=True)
    L_gran = graph_laplacian(W_gran.toarray(), normalized=True)

    results: list[dict] = []
    print("\nStep 4: single-layer baselines (Theorem 1, Chen 2015)")
    results.append(evaluate_single_layer("L1 road topology", W_road, X))
    results.append(evaluate_single_layer("L2 Pearson",       W_corr, X))
    results.append(evaluate_single_layer("L3 MI",            W_mi, X))
    results.append(evaluate_single_layer("L4 Granger",       W_gran, X))

    print("\nStep 5: multilayer Theorem 1' configurations")
    results.append(evaluate_super(
        "A: 4 static (no Layer 5)",
        [L_road, L_corr, L_mi, L_gran], X,
    ))
    results.append(evaluate_super(
        f"A_full: 4 static + Layer 5 ({len(monthly_L)} daily Pearson)",
        [L_road, L_corr, L_mi, L_gran] + monthly_L, X,
    ))
    results.append(evaluate_super(
        f"Layer 5 alone ({len(monthly_L)} daily Pearson)",
        monthly_L, X,
    ))

    # Summary
    print(f"\n=== Per-N compression at each epsilon (N={N}, T={T}) ===")
    rows = []
    for r in results:
        row = {"config": r["name"], "L": r["n_layers"], "supra": r["n_super"]}
        for eps in EPSILONS:
            r_star = r["rs"][eps]
            row[f"eps={eps}"] = f"{(N - r_star) / N:.0%} (r={r_star})"
        rows.append(row)
    summary = pd.DataFrame(rows)
    print(summary.to_string(index=False))

    # Plot
    fig, ax = plt.subplots(figsize=(7.2, 3.4), constrained_layout=True)
    palette = OKABE_ITO + ["#888888", "#444444"]
    for i, r in enumerate(results):
        cum = r["cum"]
        ax.plot(np.arange(1, len(cum) + 1) / N, cum,
                color=palette[i % len(palette)], lw=1.4, label=r["name"][:55])
    ax.axhline(0.90, color="k", lw=0.5, ls=":")
    ax.axhline(0.80, color="k", lw=0.4, ls=":")
    ax.set_xlabel("super-graph eigenvalue index / N")
    ax.set_ylabel("cumulative spectral energy")
    ax.set_title(
        f"PeMS US-101 mainline (N={N}, T={T} 5-min steps, ω={INTER_LAYER_OMEGA})"
    )
    ax.set_ylim(0, 1.05)
    ax.set_xlim(0, 4)
    ax.legend(fontsize=5, loc="lower right")
    out_pdf = OUT_DIR / "pems_theorem1prime.pdf"
    out_png = OUT_DIR / "pems_theorem1prime.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=300)
    print(f"\nSaved: {out_pdf}\nSaved: {out_png}")
    print(f"\nTotal wall time: {time.time() - t0:.1f}s")


if __name__ == "__main__":
    main()
