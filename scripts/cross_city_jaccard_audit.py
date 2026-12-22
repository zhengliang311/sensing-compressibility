"""Cross-method selection overlap audit (cross-city paper completeness check).

For each of 4 PeMS districts, compute pairwise Jaccard overlap between
4 selection methods at the operational point k/N=0.20:

  S_mi   :  mi_greedy (Plan C)             — already saved
  S_gsp  :  gsp_qr_pivot (Plan B)           — already saved
  S_LR23 :  LR-transferred-rule (full 23-feat, M25)
  S_LR19 :  LR-transferred-rule (cold-start 19-feat, M25.1)

The LR selections are leave-one-out per district: for each held-out
district, the LR is trained on the OTHER three districts and applied
to predict held-out district's top-20%.

Output:
  figures/cross_city/jaccard_overlap_matrix.csv     (per-district 4×4 matrix)
  figures/cross_city/figure_X6_jaccard_heatmap.{pdf,png}
"""

from __future__ import annotations

import pickle
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures" / "cross_city"

sys.path.insert(0, str(REPO_ROOT / "scripts"))
from cross_city_transfer import extract_features, get_selected_label
from cross_city_transfer_coldstart import COLDSTART_KEEP_INDICES

from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

DISTRICTS = [
    ("d04", "pems_d4_L1_N2291.pkl"),
    ("d05", "pems_d05_mainline_N439.pkl"),
    ("d06", "pems_d06_mainline_N651.pkl"),
    ("d07", "pems_d07_mainline_N1914.pkl"),
]
K_FRAC = 0.20


def jaccard(A: set, B: set) -> float:
    return len(A & B) / len(A | B) if (A or B) else 1.0


def main() -> None:
    d7_cands = list(CACHE_DIR.glob("pems_d07_mainline_N*.pkl"))
    if d7_cands:
        DISTRICTS[3] = ("d07", d7_cands[0].name)

    with open(OUT_DIR / "selections_per_district.pkl", "rb") as f:
        sels_per = pickle.load(f)

    # Build per-district features (full 23) once
    feats_per = {}
    for district, cname in DISTRICTS:
        cpath = CACHE_DIR / cname
        if not cpath.exists(): continue
        with open(cpath, "rb") as f: cache = pickle.load(f)
        F_full, names = extract_features(cache)
        N = F_full.shape[0]
        y = get_selected_label(sels_per[district], K_FRAC, N)
        feats_per[district] = (F_full, y, N)

    # Compute LR selections per held-out district
    sels_LR23 = {}
    sels_LR19 = {}
    for held_out in feats_per:
        train_dists = [d for d in feats_per if d != held_out]
        F_tr = []; y_tr = []
        for d in train_dists:
            Fd, yd, _ = feats_per[d]
            F_tr.append(Fd); y_tr.append(yd)
        F_train = np.vstack(F_tr); y_train = np.concatenate(y_tr)

        F_test, _, N_test = feats_per[held_out]
        k_test = int(round(K_FRAC * N_test))

        # 23-feat
        scaler = StandardScaler().fit(F_train)
        clf = LogisticRegression(max_iter=2000, class_weight="balanced",
                                  C=1.0, random_state=0).fit(scaler.transform(F_train), y_train)
        probs = clf.predict_proba(scaler.transform(F_test))[:, 1]
        sels_LR23[held_out] = np.argsort(probs)[::-1][:k_test]

        # 19-feat (drop traffic stats)
        F_train_19 = F_train[:, COLDSTART_KEEP_INDICES]
        F_test_19 = F_test[:, COLDSTART_KEEP_INDICES]
        scaler19 = StandardScaler().fit(F_train_19)
        clf19 = LogisticRegression(max_iter=2000, class_weight="balanced",
                                    C=1.0, random_state=0).fit(scaler19.transform(F_train_19), y_train)
        probs19 = clf19.predict_proba(scaler19.transform(F_test_19))[:, 1]
        sels_LR19[held_out] = np.argsort(probs19)[::-1][:k_test]

    # Compute pairwise Jaccard per district
    rows = []
    matrix_per_district = {}
    methods = ["mi_greedy", "gsp_qr_pivot", "LR_23feat", "LR_19feat"]
    for district in feats_per:
        N = feats_per[district][2]
        k = int(round(K_FRAC * N))
        S = {
            "mi_greedy":    set(sels_per[district]["mi_greedy"][:k].tolist()),
            "gsp_qr_pivot": set(sels_per[district]["gsp_qr_pivot"][:k].tolist()),
            "LR_23feat":    set(sels_LR23[district].tolist()),
            "LR_19feat":    set(sels_LR19[district].tolist()),
        }
        M = np.eye(len(methods))
        for i, m1 in enumerate(methods):
            for j, m2 in enumerate(methods):
                if i < j:
                    j_val = jaccard(S[m1], S[m2])
                    M[i, j] = M[j, i] = j_val
                    rows.append({"district": district, "k": k,
                                 "method_a": m1, "method_b": m2,
                                 "jaccard": float(j_val),
                                 "overlap_count": len(S[m1] & S[m2]),
                                 "union_count": len(S[m1] | S[m2])})
        matrix_per_district[district] = M
        print(f"\n=== {district} (k={k}) ===")
        df_d = pd.DataFrame(M, index=methods, columns=methods)
        print(df_d.round(3).to_string())

    df_summary = pd.DataFrame(rows)
    df_summary.to_csv(OUT_DIR / "jaccard_overlap_matrix.csv", index=False)
    print(f"\nsaved: {OUT_DIR/'jaccard_overlap_matrix.csv'}")

    # Cross-district mean overlap per (method_a, method_b)
    print("\n=== Mean Jaccard across 4 districts ===")
    grouped = df_summary.groupby(["method_a", "method_b"])["jaccard"].mean().reset_index()
    print(grouped.round(3).to_string(index=False))

    # ----------------------------------------------------------------
    # Figure: 2x2 grid of heatmaps (one per district)
    # ----------------------------------------------------------------
    fig, axes = plt.subplots(2, 2, figsize=(11, 9))
    axes = axes.flatten()
    for i, district in enumerate(feats_per):
        ax = axes[i]
        M = matrix_per_district[district]
        im = ax.imshow(M, cmap="RdYlGn", vmin=0, vmax=1, aspect="equal")
        ax.set_xticks(range(len(methods))); ax.set_yticks(range(len(methods)))
        ax.set_xticklabels(methods, rotation=30, ha="right", fontsize=8)
        ax.set_yticklabels(methods, fontsize=8)
        N = feats_per[district][2]; k = int(round(K_FRAC * N))
        ax.set_title(f"{district}  (N={N}, k={k})", fontsize=10, fontweight="bold")
        for r in range(len(methods)):
            for c in range(len(methods)):
                col = "black" if M[r, c] > 0.5 else "white"
                ax.text(c, r, f"{M[r, c]:.2f}", ha="center", va="center",
                        color=col, fontsize=10)
    cbar = fig.colorbar(im, ax=axes, shrink=0.6, label="Jaccard overlap")
    fig.suptitle("Fig X6.  Cross-method selection overlap (Jaccard) at k/N=0.20  "
                 "—  4 PeMS districts × 4 methods\n"
                 "Plan B (gsp_qr_pivot) vs Plan C (mi_greedy) vs LR-transferred rules",
                 fontsize=11, fontweight="bold", y=0.995)
    out = OUT_DIR / "figure_X6_jaccard_heatmap.pdf"
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


if __name__ == "__main__":
    main()
