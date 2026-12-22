"""TAMU cross-grid transfer: ACTIVSg2000 (Texas) → ACTIVSg10k (WECC).

True cross-domain transfer — different physical grids, different scales,
different state coverage (single Texas vs multi-state WECC). Companion
to M25 PeMS 4-district transfer; expected to show that transferability
depends on signal-physics class.

Sensor features available in TAMU coords:
  BUS_AREA   (categorical, 1-8 in 2k, 1-16 in 10k)
  BASE_KV    (numeric, voltage class; 13.2-500 in 2k, 1-765 in 10k)
  ZONE       (categorical, 1-28 in 2k, degenerate=1 in 10k)

Plus derived from signal:
  V_logstd       (voltage log-std)
  daily_cycle_amp
  peak_off_amp

Two test conditions:
  ① Full features (static + signal-derived) — best-case
  ② Cold-start (static only)               — fresh-deployment

Output:
  figures/cross_city/tamu_cross_grid_summary.csv
"""

from __future__ import annotations

import pickle
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from sensingcompress.selection.reconstruction import (
    blue_reconstruct,
    random_baseline,
    reconstruction_r2,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "cross_city"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# Voltage-class binning (common transmission/distribution thresholds)
KV_BINS = [0, 50, 200, 400, 1000]    # < 50 kV (distrib), 50-200 (sub-trans), 200-400 (trans), > 400 (EHV)
KV_BIN_LABELS = ["KV_distrib", "KV_subtrans", "KV_trans", "KV_ehv"]


def extract_features_tamu(cache: dict) -> tuple[np.ndarray, list[str]]:
    X = cache["X"]
    coords = cache["coords"]
    N = X.shape[1]

    feats = []
    names = []

    # BASE_KV numeric (log-scale to compress range 1-765)
    base_kv = coords["BASE_KV"].to_numpy(float)
    feats.append(np.log10(np.maximum(base_kv, 1.0)))
    names.append("log10_base_kv")

    # Voltage-class one-hot (4 bins)
    bin_idx = np.clip(np.digitize(base_kv, KV_BINS) - 1, 0, len(KV_BIN_LABELS) - 1)
    for i, lbl in enumerate(KV_BIN_LABELS):
        feats.append((bin_idx == i).astype(float))
        names.append(lbl)

    # BUS_AREA rank-normalized (0-1) — translates Texas 1-8 → WECC 1-16 on common scale
    area = coords["BUS_AREA"].to_numpy(float)
    feats.append((area - area.min()) / max(area.max() - area.min(), 1.0))
    names.append("area_rank01")
    # Big-area indicator (top quartile of area count)
    area_counts = pd.Series(area).value_counts()
    big_areas = area_counts[area_counts > area_counts.quantile(0.75)].index.tolist()
    feats.append(np.isin(area, big_areas).astype(float))
    names.append("in_big_area")

    # Signal-derived features (require X)
    feats.append(X.std(axis=0))
    names.append("V_logstd")
    T = X.shape[0]
    samples_per_day = max(1, T // 7)
    daily_means = np.array([X[d*samples_per_day:(d+1)*samples_per_day, :].mean(axis=0)
                              for d in range(7)])
    feats.append(daily_means.std(axis=0))
    names.append("daily_cycle_amp")
    samples_per_hour = max(1, T // (7 * 24))
    hourly_means = np.array([X[h*samples_per_hour:(h+1)*samples_per_hour, :].mean(axis=0)
                              for h in range(min(7*24, T // samples_per_hour))])
    if hourly_means.size > 0:
        feats.append(hourly_means.max(axis=0) - hourly_means.min(axis=0))
    else:
        feats.append(np.zeros(N))
    names.append("peak_off_amp")

    F = np.stack(feats, axis=1)
    return F, names


# Indices of "static-only" (cold-start) features
COLDSTART_INDICES = list(range(0, 7))   # 0=log10_kv, 1-4=KV bins, 5=area_rank, 6=in_big_area


def load_selections(cache_path: Path, greedy_pkl: Path, gsp_pkl: Path,
                     k_target: int) -> tuple[np.ndarray, np.ndarray]:
    """Load mi_greedy + gsp_qr_pivot top-k selections from stage2 pkl files."""
    with open(greedy_pkl, "rb") as f: d_greedy = pickle.load(f)
    with open(gsp_pkl, "rb") as f: d_gsp = pickle.load(f)
    S_mi = np.asarray(d_greedy["results"]["mi_greedy"]["S_full"][:k_target], dtype=int)
    if isinstance(d_gsp["S"], dict):
        # find closest k in dict keys
        if k_target in d_gsp["S"]:
            S_gsp = np.asarray(d_gsp["S"][k_target], dtype=int)
        else:
            best_k = min(d_gsp["S"].keys(), key=lambda k: abs(k - k_target))
            S_gsp = np.asarray(d_gsp["S"][best_k][:k_target], dtype=int)
    else:
        S_gsp = np.asarray(d_gsp["S_full"][:k_target], dtype=int)
    return S_mi, S_gsp


def main() -> None:
    # Train: TAMU 2k
    with open(CACHE_DIR / "tamu_voltage_2016_N2000.pkl", "rb") as f: c_2k = pickle.load(f)
    # Test:  TAMU 10k
    with open(CACHE_DIR / "tamu_voltage_2016_N10000.pkl", "rb") as f: c_10k = pickle.load(f)

    print(f"=== Train: TAMU 2k (N={c_2k['X'].shape[1]})  →  Test: TAMU 10k (N={c_10k['X'].shape[1]}) ===\n")

    F_2k, names = extract_features_tamu(c_2k)
    F_10k, _   = extract_features_tamu(c_10k)
    print(f"feature names ({len(names)}): {names}")

    k_2k = int(round(0.20 * F_2k.shape[0]))    # 400
    k_10k = int(round(0.20 * F_10k.shape[0]))   # 2000
    print(f"  TAMU 2k k=0.20·N = {k_2k}")
    print(f"  TAMU 10k k=0.20·N = {k_10k}")

    # Labels: y_2k from TAMU 2k mi_greedy
    S_mi_2k, S_gsp_2k = load_selections(
        c_2k,
        Path("figures/stage2/tamu_voltage_2016_N2000_greedy_curve.pkl"),
        Path("figures/stage2/tamu_voltage_2016_N2000_gsp_curve.pkl"),
        k_2k,
    )
    y_2k = np.zeros(F_2k.shape[0], dtype=int); y_2k[S_mi_2k] = 1

    # Native mi_greedy + gsp_qr_pivot top-k on TAMU 10k
    S_mi_10k, S_gsp_10k = load_selections(
        c_10k,
        Path("figures/stage2_tamu_N10000/stage2/tamu_voltage_2016_N10000_greedy_curve.pkl"),
        Path("figures/stage2_tamu_N10000/stage2/tamu_voltage_2016_N10000_gsp_curve.pkl"),
        k_10k,
    )

    # BLUE eval helper
    Sigma_10k = (c_10k["X"].T @ c_10k["X"]) / max(c_10k["X"].shape[0] - 1, 1)
    def eval_R2(S, X=c_10k["X"], Sigma=Sigma_10k):
        notS = np.setdiff1d(np.arange(X.shape[1]), S)
        X_hat = blue_reconstruct(X, S, Sigma=Sigma, ridge=1e-6)
        return reconstruction_r2(X, X_hat, indices=notS)

    print("\n--- baseline R² on TAMU 10k ---")
    r2_native_mi = eval_R2(S_mi_10k)
    r2_native_gsp = eval_R2(S_gsp_10k)
    print(f"  native mi_greedy:    R² = {r2_native_mi:.4f}")
    print(f"  native gsp_qr_pivot: R² = {r2_native_gsp:.4f}")
    r2_rand_list = []
    for sd in range(3):
        S_r = np.asarray(random_baseline(c_10k["X"], k_10k, seed=sd), dtype=int)
        r2_rand_list.append(eval_R2(S_r))
    r2_random = float(np.mean(r2_rand_list))
    print(f"  random 3-seed:        R² = {r2_random:.4f}")

    # ----------------------------------------------------------------
    # Transfer experiments
    # ----------------------------------------------------------------
    rows = []
    for feat_set_name, kept_idx in [("full",      list(range(len(names)))),
                                      ("coldstart", COLDSTART_INDICES)]:
        F_train = F_2k[:, kept_idx]
        F_test  = F_10k[:, kept_idx]
        scaler = StandardScaler().fit(F_train)
        clf = LogisticRegression(max_iter=2000, class_weight="balanced",
                                  C=1.0, random_state=0).fit(scaler.transform(F_train), y_2k)
        probs = clf.predict_proba(scaler.transform(F_test))[:, 1]
        S_pred = np.argsort(probs)[::-1][:k_10k]
        r2_pred = eval_R2(S_pred)

        overlap_mi  = len(set(S_pred.tolist()) & set(S_mi_10k.tolist())) / k_10k
        overlap_gsp = len(set(S_pred.tolist()) & set(S_gsp_10k.tolist())) / k_10k
        rel_deg_vs_mi  = (r2_native_mi  - r2_pred) / max(r2_native_mi,  1e-9) * 100
        rel_deg_vs_gsp = (r2_native_gsp - r2_pred) / max(r2_native_gsp, 1e-9) * 100

        rows.append({
            "feat_set": feat_set_name,
            "n_features_used": len(kept_idx),
            "r2_transferred": float(r2_pred),
            "r2_native_mi_greedy": float(r2_native_mi),
            "r2_native_gsp_qr_pivot": float(r2_native_gsp),
            "r2_random_3seed": r2_random,
            "rel_degradation_vs_mi_pct": float(rel_deg_vs_mi),
            "rel_degradation_vs_gsp_pct": float(rel_deg_vs_gsp),
            "jaccard_vs_mi": float(overlap_mi),
            "jaccard_vs_gsp": float(overlap_gsp),
            "passes_40pct_threshold": rel_deg_vs_mi < 40.0,
        })

        print(f"\n--- transfer ({feat_set_name}, {len(kept_idx)} features) ---")
        print(f"  R² transferred:       {r2_pred:.4f}")
        print(f"  R² native mi_greedy:  {r2_native_mi:.4f}  →  退化 {rel_deg_vs_mi:+.2f}%")
        print(f"  R² native gsp:        {r2_native_gsp:.4f}  →  退化 {rel_deg_vs_gsp:+.2f}%")
        print(f"  Jaccard vs mi_greedy: {overlap_mi*100:.1f}%")
        print(f"  Jaccard vs gsp:       {overlap_gsp*100:.1f}%")
        print(f"  立项书 < 40%:         {'✓ PASS' if rel_deg_vs_mi < 40 else '✗ FAIL'}")

    pd.DataFrame(rows).to_csv(OUT_DIR / "tamu_cross_grid_summary.csv", index=False)
    print(f"\nsaved: {OUT_DIR / 'tamu_cross_grid_summary.csv'}")


if __name__ == "__main__":
    main()
