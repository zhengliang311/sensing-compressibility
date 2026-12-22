"""Cross-city transferability: learn a "selection rule" on training districts,
apply zero-shot to held-out district, measure 退化 (Module E ④, 立项书 §3.1).

For each held-out district, train a logistic regression to predict
"will this sensor be selected by mi_greedy at k_frac=0.20" from sensor
features (geographic + topological + functional + traffic-statistical).
Apply the trained rule to held-out district sensors, take top-20% by
predicted probability as S_predicted, evaluate R²_unsel(S_predicted) and
compare to R²_unsel(mi_greedy(held_out_district)).

This is the linear analog of立项书 §3.1's MST-T zero-shot transfer
(D4→NYC, "RMSE 退化 < 40%").

Sensor features (per detector):
  Geographic   : latitude, longitude
  Topological  : Abs_PM (along-freeway position), Fwy is one-hot of major routes,
                 Dir = N/S/E/W (one-hot)
  Functional   : Lanes (count)
  Network      : along-freeway neighbor degree (in L1 K-NN)
  Traffic      : 7-day mean flow, std flow, peak/off-peak ratio, daily-cycle amplitude

Output:
  figures/cross_city/transfer_results.csv      (4 leave-one-district-out cv folds)
  figures/cross_city/transfer_summary.csv       (R² of mi_greedy vs S_predicted vs random
                                                 per district + 退化 % vs立项书 < 40% target)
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
    ("d07", "pems_d07_mainline_N1916.pkl"),  # actual N filled at runtime
]
K_FRAC = 0.20


def extract_features(cache: dict) -> tuple[np.ndarray, list[str]]:
    """Build sensor-feature matrix (N, F) for a district."""
    X = cache["X"]
    coords = cache["coords"].copy()
    N = X.shape[1]

    feats = []
    names = []

    # Geographic (z-score per district)
    feats.append(coords["Latitude"].to_numpy(float))
    names.append("lat_z")
    feats.append(coords["Longitude"].to_numpy(float))
    names.append("lon_z")

    # Topological
    feats.append(coords["Abs_PM"].to_numpy(float))
    names.append("abs_pm")
    if "Lanes" in coords.columns:
        feats.append(coords["Lanes"].to_numpy(float))
    else:
        # D4 L1 cache pre-dates Lanes capture — fill with median lane count (4)
        feats.append(np.full(N, 4.0))
    names.append("lanes")

    # Direction one-hot
    dir_arr = coords["Dir"].astype(str).to_numpy()
    for d in ["N", "S", "E", "W"]:
        feats.append((dir_arr == d).astype(float))
        names.append(f"dir_{d}")

    # Major freeway indicator (US-101, I-5, I-80, I-280, I-405, I-880, I-680, SR-37 etc.)
    fwy_arr = coords["Fwy"].astype("Int64").astype(int).to_numpy()
    major_fwys = [5, 80, 101, 280, 405, 880, 680, 110, 10, 605]
    for f in major_fwys:
        feats.append((fwy_arr == f).astype(float))
        names.append(f"fwy_{f}")
    # generic interstate vs SR
    feats.append((fwy_arr < 100).astype(float))   # I-### or US-### are < 100; SR ≥ 100
    names.append("is_interstate_or_us")

    # Traffic-statistical (X is centered log1p flow)
    # Recover original-scale stats: X_centered → original via exp(X+col_mean) − 1
    # but col_mean=0 since centered already, so X back to log-scale residual.
    # Use centered log scale stats directly.
    feats.append(X.std(axis=0))
    names.append("flow_logstd")
    feats.append(X.mean(axis=0))   # ≈ 0 by construction; placeholder
    names.append("flow_logmean")
    # Daily-cycle amplitude: variance of daily-mean across 7 days
    T = X.shape[0]
    samples_per_day = T // 7
    daily_means = np.array([X[d*samples_per_day:(d+1)*samples_per_day, :].mean(axis=0)
                              for d in range(7)])  # (7, N)
    feats.append(daily_means.std(axis=0))
    names.append("daily_cycle_amp")
    # Peak-vs-off ratio: max-1h vs min-1h flow (in log scale)
    samples_per_hour = T // (7 * 24)
    hourly_means = np.array([X[h*samples_per_hour:(h+1)*samples_per_hour, :].mean(axis=0)
                              for h in range(7 * 24)])  # (7*24, N)
    feats.append(hourly_means.max(axis=0) - hourly_means.min(axis=0))
    names.append("peak_off_amp")

    F = np.stack(feats, axis=1)
    return F, names


def get_selected_label(selections: dict, k_frac: float, N: int) -> np.ndarray:
    """Binary labels: y[i]=1 if sensor i is in mi_greedy's top-(k_frac*N)."""
    k = int(round(k_frac * N))
    S = selections["mi_greedy"][:k]
    y = np.zeros(N, dtype=int)
    y[S] = 1
    return y


def evaluate_predicted_selection(cache: dict, S_pred: np.ndarray) -> float:
    X = cache["X"]
    Sigma = (X.T @ X) / max(X.shape[0] - 1, 1)
    notS = np.setdiff1d(np.arange(X.shape[1]), S_pred)
    X_hat = blue_reconstruct(X, S_pred, Sigma=Sigma, ridge=1e-6)
    return reconstruction_r2(X, X_hat, indices=notS)


def main() -> None:
    # Resolve D7 cache name dynamically
    d7_cands = list(CACHE_DIR.glob("pems_d07_mainline_N*.pkl"))
    if d7_cands:
        DISTRICTS[3] = ("d07", d7_cands[0].name)

    print("=== Loading caches + features ===", flush=True)
    with open(OUT_DIR / "selections_per_district.pkl", "rb") as f:
        sels_per = pickle.load(f)

    feats_per: dict[str, tuple[np.ndarray, list[str], dict]] = {}
    for district, cname in DISTRICTS:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            print(f"SKIP {district}: cache not found", flush=True)
            continue
        with open(cpath, "rb") as f: cache = pickle.load(f)
        F, names = extract_features(cache)
        N = F.shape[0]
        y = get_selected_label(sels_per[district], K_FRAC, N)
        feats_per[district] = (F, y, cache, names)
        print(f"  [{district}] N={N}, F.shape={F.shape}, "
              f"selected_pos={int(y.sum())} ({K_FRAC*100:.0f}%)", flush=True)

    # ----------------------------------------------------------------
    # Leave-one-district-out cross-validation
    # ----------------------------------------------------------------
    rows = []
    summary_rows = []
    available = list(feats_per.keys())
    for held_out in available:
        train_districts = [d for d in available if d != held_out]
        F_train_list = []; y_train_list = []
        for d in train_districts:
            F_d, y_d, _, _ = feats_per[d]
            F_train_list.append(F_d); y_train_list.append(y_d)
        F_train = np.vstack(F_train_list)
        y_train = np.concatenate(y_train_list)

        # Standardize features using training mean/std (avoid leakage from test)
        scaler = StandardScaler().fit(F_train)
        F_train_s = scaler.transform(F_train)
        F_test, y_test, cache_test, feat_names = feats_per[held_out]
        F_test_s = scaler.transform(F_test)
        N_test = F_test_s.shape[0]
        k_test = int(round(K_FRAC * N_test))

        # Fit logistic regression
        clf = LogisticRegression(max_iter=2000, class_weight="balanced",
                                  C=1.0, random_state=0).fit(F_train_s, y_train)
        # Top-k by predicted probability
        probs = clf.predict_proba(F_test_s)[:, 1]
        S_pred = np.argsort(probs)[::-1][:k_test]
        # Native mi_greedy at same k
        S_native = sels_per[held_out]["mi_greedy"][:k_test]

        r2_pred   = evaluate_predicted_selection(cache_test, S_pred)
        r2_native = evaluate_predicted_selection(cache_test, S_native)
        # Random baseline (3 seeds avg)
        r2_rand_list = []
        for seed in range(3):
            S_r = np.asarray(random_baseline(cache_test["X"], k_test, seed=seed),
                              dtype=int)
            r2_rand_list.append(evaluate_predicted_selection(cache_test, S_r))
        r2_rand = float(np.mean(r2_rand_list))

        # Jaccard overlap of S_pred and S_native
        overlap = len(set(S_pred.tolist()) & set(S_native.tolist())) / k_test
        # Degradation per立项书 (RMSE proxy via R²)
        rel_degradation = (r2_native - r2_pred) / max(r2_native, 1e-9) * 100

        summary_rows.append({
            "held_out_district": held_out,
            "N_test":     N_test,
            "k_test":     k_test,
            "r2_native_mi_greedy": float(r2_native),
            "r2_transferred_rule": float(r2_pred),
            "r2_random_3seed":     r2_rand,
            "jaccard_pred_native": float(overlap),
            "rel_degradation_pct": float(rel_degradation),
            "passes_40pct_threshold": rel_degradation < 40.0,
            "lr_coef_summary": ", ".join(
                [f"{n}={c:+.2f}" for n, c in zip(feat_names, clf.coef_[0])
                 if abs(c) > 0.5][:6]
            ),
        })
        print(f"\n=== {held_out} held-out ===", flush=True)
        print(f"  R² native mi_greedy:   {r2_native:.4f}")
        print(f"  R² transferred rule:   {r2_pred:.4f}  "
              f"(degradation = {rel_degradation:+.2f}%)")
        print(f"  R² random (3 seeds):   {r2_rand:.4f}")
        print(f"  Jaccard overlap pred vs native: {overlap*100:.1f}%")
        print(f"  立项书 < 40% 退化:    {'✓ PASS' if rel_degradation < 40.0 else '✗ FAIL'}")

    pd.DataFrame(summary_rows).to_csv(OUT_DIR / "transfer_summary.csv", index=False)
    print(f"\nsaved: {OUT_DIR / 'transfer_summary.csv'}")


if __name__ == "__main__":
    main()
