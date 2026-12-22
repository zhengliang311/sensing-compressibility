"""Cold-start cross-city transfer: identical to cross_city_transfer.py but
drops the 4 traffic-statistical features that require flow observations.

This simulates the "we have zero observations in the target city" scenario:
all the rule has to go on is geographic + topological + freeway-type metadata
that is available BEFORE any sensor is installed.

Sensor features used (19 of 23):
  Geographic        (2): lat_z, lon_z
  Topological       (2): abs_pm, lanes
  Direction one-hot (4): dir_{N,S,E,W}
  Major freeway     (11): fwy_{5,80,101,280,405,880,680,110,10,605} + is_interstate_or_us

DROPPED (4) — these require flow observation:
  flow_logstd
  flow_logmean
  daily_cycle_amp
  peak_off_amp

Output:
  figures/cross_city/transfer_coldstart_summary.csv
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

DISTRICTS = [
    ("d04", "pems_d4_L1_N2291.pkl"),
    ("d05", "pems_d05_mainline_N439.pkl"),
    ("d06", "pems_d06_mainline_N651.pkl"),
    ("d07", "pems_d07_mainline_N1914.pkl"),
]
K_FRAC = 0.20

# Reuse the feature extractor + label maker from the full-feature script
from cross_city_transfer import extract_features, get_selected_label, evaluate_predicted_selection

# Indices to KEEP (drop indices 19-22 which are traffic-statistical)
COLDSTART_KEEP_INDICES = list(range(0, 19))     # 0..18 inclusive
COLDSTART_KEEP_FEATURE_NAMES = [
    "lat_z", "lon_z", "abs_pm", "lanes",
    "dir_N", "dir_S", "dir_E", "dir_W",
    "fwy_5", "fwy_80", "fwy_101", "fwy_280", "fwy_405",
    "fwy_880", "fwy_680", "fwy_110", "fwy_10", "fwy_605",
    "is_interstate_or_us",
]


def main() -> None:
    d7_cands = list(CACHE_DIR.glob("pems_d07_mainline_N*.pkl"))
    if d7_cands:
        DISTRICTS[3] = ("d07", d7_cands[0].name)

    print("=== COLD-START transfer (19 features — no traffic data) ===\n", flush=True)

    with open(OUT_DIR / "selections_per_district.pkl", "rb") as f:
        sels_per = pickle.load(f)

    feats_per = {}
    for district, cname in DISTRICTS:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            continue
        with open(cpath, "rb") as f: cache = pickle.load(f)
        F_full, names = extract_features(cache)
        N = F_full.shape[0]
        F = F_full[:, COLDSTART_KEEP_INDICES]      # drop the 4 traffic features
        y = get_selected_label(sels_per[district], K_FRAC, N)
        feats_per[district] = (F, y, cache)
        print(f"  [{district}] N={N}, F.shape={F.shape}, "
              f"selected_pos={int(y.sum())} ({K_FRAC*100:.0f}%)", flush=True)

    # Read the full-feature results for comparison
    full_summary = pd.read_csv(OUT_DIR / "transfer_summary.csv")

    rows = []
    available = list(feats_per.keys())
    for held_out in available:
        train_districts = [d for d in available if d != held_out]
        F_train_list = []; y_train_list = []
        for d in train_districts:
            F_d, y_d, _ = feats_per[d]
            F_train_list.append(F_d); y_train_list.append(y_d)
        F_train = np.vstack(F_train_list)
        y_train = np.concatenate(y_train_list)
        scaler = StandardScaler().fit(F_train)
        F_train_s = scaler.transform(F_train)
        F_test, y_test, cache_test = feats_per[held_out]
        F_test_s = scaler.transform(F_test)
        N_test = F_test_s.shape[0]
        k_test = int(round(K_FRAC * N_test))

        clf = LogisticRegression(max_iter=2000, class_weight="balanced",
                                  C=1.0, random_state=0).fit(F_train_s, y_train)
        probs = clf.predict_proba(F_test_s)[:, 1]
        S_pred = np.argsort(probs)[::-1][:k_test]
        S_native = sels_per[held_out]["mi_greedy"][:k_test]
        r2_pred   = evaluate_predicted_selection(cache_test, S_pred)
        r2_native = evaluate_predicted_selection(cache_test, S_native)
        r2_rand_list = []
        for seed in range(3):
            S_r = np.asarray(random_baseline(cache_test["X"], k_test, seed=seed), dtype=int)
            r2_rand_list.append(evaluate_predicted_selection(cache_test, S_r))
        r2_rand = float(np.mean(r2_rand_list))
        overlap = len(set(S_pred.tolist()) & set(S_native.tolist())) / k_test
        rel_degradation = (r2_native - r2_pred) / max(r2_native, 1e-9) * 100

        # Compare to full-23-feature version
        full_row = full_summary[full_summary.held_out_district == held_out].iloc[0]
        r2_full = full_row["r2_transferred_rule"]
        deg_full = full_row["rel_degradation_pct"]
        cold_vs_full_delta = r2_full - r2_pred

        rows.append({
            "held_out_district": held_out,
            "N_test": N_test, "k_test": k_test,
            "r2_native_mi_greedy": float(r2_native),
            "r2_full_23feat_rule": float(r2_full),
            "r2_coldstart_19feat_rule": float(r2_pred),
            "r2_random_3seed": r2_rand,
            "degradation_coldstart_pct": float(rel_degradation),
            "degradation_full_pct": float(deg_full),
            "coldstart_loss_vs_full_pp": float(cold_vs_full_delta * 100),
            "jaccard_coldstart_vs_native": float(overlap),
            "passes_40pct_threshold": rel_degradation < 40.0,
        })
        print(f"\n=== {held_out} held-out (cold start, 19 features) ===", flush=True)
        print(f"  R² native mi_greedy        : {r2_native:.4f}")
        print(f"  R² full 23-feat rule       : {r2_full:.4f}  (deg {deg_full:+.2f}%)")
        print(f"  R² cold-start 19-feat rule : {r2_pred:.4f}  (deg {rel_degradation:+.2f}%)")
        print(f"  R² random 3-seed           : {r2_rand:.4f}")
        print(f"  cold-start LOSS vs full     : {(r2_full - r2_pred)*100:+.2f}pp")
        print(f"  Jaccard cold vs native     : {overlap*100:.1f}%")
        print(f"  立项书 < 40% 退化          : "
              f"{'✓ PASS' if rel_degradation < 40.0 else '✗ FAIL'}")

    pd.DataFrame(rows).to_csv(OUT_DIR / "transfer_coldstart_summary.csv", index=False)
    print(f"\nsaved: {OUT_DIR / 'transfer_coldstart_summary.csv'}")

    # Summary statistics
    print("\n" + "=" * 70)
    print("  Summary: cold-start (19 feat) vs full (23 feat)")
    print("=" * 70)
    df = pd.DataFrame(rows)
    print(f"  Mean degradation full     : {df['degradation_full_pct'].mean():.2f}%")
    print(f"  Mean degradation coldstart: {df['degradation_coldstart_pct'].mean():.2f}%")
    print(f"  Mean cold-start loss      : {df['coldstart_loss_vs_full_pp'].mean():.2f}pp")
    print(f"  All 4 pass < 40%          : "
          f"{'✓ YES' if df['passes_40pct_threshold'].all() else '✗ NO'}")


if __name__ == "__main__":
    main()
