"""Main Figure 5 (NCOMMS) — Cross-city + cross-grid transferability.

3 panels (compact 180 × 90 mm):
  a  4-district Stage 1 ρ (universality) + Stage 2 R²(k) (algorithm consistency)
  b  Transfer 4-fold LOO + cold-start + TAMU cross-grid (degradation %)
  c  Jaccard overlap heatmap (4 districts × 4 methods)
"""

from __future__ import annotations
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import gridspec

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
CC_DIR  = REPO_ROOT / "figures" / "cross_city"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.1,
})

DIST_LABEL = {
    "d04": "D4 Bay Area",
    "d05": "D5 Cent. Coast",
    "d06": "D6 Cent. Valley",
    "d07": "D7 Los Angeles",
}
DIST_COLOR = {"d04": "#0072B2", "d05": "#009E73", "d06": "#E69F00", "d07": "#D55E00"}


def panel_a_stage1_rho(ax):
    df = pd.read_csv(CC_DIR / "cross_city_stage1.csv")
    eps_list = [0.05, 0.10, 0.20, 0.50]
    x = np.arange(len(eps_list))
    w = 0.18
    for i, dist in enumerate(["d04", "d05", "d06", "d07"]):
        sub = df[df.district == dist]
        if sub.empty: continue
        rho_multi = []
        for eps in eps_list:
            col = f"comp@{eps}"
            best = sub[sub["size"] >= 2][col].max()
            rho_multi.append(best if pd.notna(best) else 0.0)
        ax.bar(x + (i - 1.5) * w, rho_multi, w,
               color=DIST_COLOR[dist], edgecolor="black", linewidth=0.4,
               label=DIST_LABEL[dist])
    ax.set_xticks(x); ax.set_xticklabels([f"ε={e}" for e in eps_list], fontsize=6.5)
    ax.set_ylabel(r"multilayer $\rho$", fontsize=7, labelpad=1)
    ax.set_ylim(0, 1.18)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="upper left", fontsize=5.5, frameon=True, framealpha=0.9, ncol=2,
              handlelength=1.2, columnspacing=0.6)
    ax.set_title("Stage 1 ρ across 4 PeMS districts", fontsize=7.5, pad=2)


def panel_b_transfer(ax):
    df_full = pd.read_csv(CC_DIR / "transfer_summary.csv")
    df_cold = pd.read_csv(CC_DIR / "transfer_coldstart_summary.csv")
    df_tamu = pd.read_csv(CC_DIR / "tamu_cross_grid_summary.csv")

    districts = ["d04", "d05", "d06", "d07"]
    short = {"d04": "D4", "d05": "D5", "d06": "D6", "d07": "D7"}
    full_vals = [float(df_full[df_full.held_out_district == d].iloc[0]["rel_degradation_pct"]) for d in districts]
    cold_vals = [float(df_cold[df_cold.held_out_district == d].iloc[0]["degradation_coldstart_pct"]) for d in districts]
    tamu_full = float(df_tamu[df_tamu.feat_set == "full"].iloc[0]["rel_degradation_vs_mi_pct"])
    tamu_cold = float(df_tamu[df_tamu.feat_set == "coldstart"].iloc[0]["rel_degradation_vs_mi_pct"])

    # x positions: 4 PeMS districts as paired bars, then a gap, then 2 TAMU bars
    x_pems = np.arange(4)
    x_tamu = np.array([5.0, 5.9])
    w = 0.36

    ax.bar(x_pems - w/2, full_vals, w, color="#0072B2", edgecolor="black",
            linewidth=0.4, label="PeMS LOO (23 feat)")
    ax.bar(x_pems + w/2, cold_vals, w, color="#74add1", edgecolor="black",
            linewidth=0.4, label="PeMS cold-start (19 feat)")
    ax.bar(x_tamu[0], tamu_full, w, color="#D55E00", edgecolor="black",
            linewidth=0.4, label="TAMU Tx→WECC (10 feat)")
    ax.bar(x_tamu[1], tamu_cold, w, color="#f0a070", edgecolor="black",
            linewidth=0.4, label="TAMU cold-start (7 feat)")

    # Value annotations (bigger, readable)
    for xi, v in zip(x_pems - w/2, full_vals):
        ax.text(xi, v + 0.6, f"{v:.1f}", ha="center", fontsize=5.8,
                 color="#0a5", fontweight="bold")
    for xi, v in zip(x_pems + w/2, cold_vals):
        ax.text(xi, v + 0.6, f"{v:.1f}", ha="center", fontsize=5.8,
                 color="#0a5", fontweight="bold")
    ax.text(x_tamu[0], tamu_full + 0.6, f"{tamu_full:.1f}", ha="center",
             fontsize=5.8, color="#0a5", fontweight="bold")
    ax.text(x_tamu[1], tamu_cold + 0.6, f"{tamu_cold:.1f}", ha="center",
             fontsize=5.8, color="#0a5", fontweight="bold")

    # Proposal threshold
    ax.axhline(40, color="red", lw=0.7, ls="--", alpha=0.6)
    ax.text(0.05, 41, "proposal target  < 40%", fontsize=5.8, color="red")

    # Group separators
    ax.axvline(4.5, color="grey", lw=0.4, ls=":", alpha=0.5)

    ax.set_xticks(list(x_pems) + list(x_tamu))
    ax.set_xticklabels([short[d] for d in districts] + ["full", "cold"], fontsize=6.2)

    # Sub-headers
    ax.text(1.5, -7, "within PeMS California\n(4-fold LOO)", ha="center",
             fontsize=6, color="#333")
    ax.text(5.45, -7, "Texas→WECC\ncross-grid", ha="center",
             fontsize=6, color="#333")

    ax.set_ylabel("R² degradation vs native (%)", fontsize=7, labelpad=1)
    ax.set_ylim(-1, 45)
    ax.set_xlim(-0.6, 6.5)
    ax.legend(loc="upper right", fontsize=5.5, frameon=True, framealpha=0.9,
              handlelength=1.2, labelspacing=0.25)
    ax.grid(alpha=0.25, axis="y")
    ax.set_title("Cross-city + cross-grid transfer (logistic-rule)",
                  fontsize=7.5, pad=2)


def panel_c_jaccard(ax):
    df = pd.read_csv(CC_DIR / "jaccard_overlap_matrix.csv")
    methods = ["mi_greedy", "gsp_qr_pivot", "LR_23feat", "LR_19feat"]
    method_labels = ["Plan C\n(MI greedy)", "Plan B\n(GSP D-opt)", "LR full\n(23 feat)",
                     "LR cold\n(19 feat)"]
    districts = ["d04", "d05", "d06", "d07"]

    # 4 districts → average Jaccard matrix
    M = np.eye(len(methods))
    for i, m1 in enumerate(methods):
        for j, m2 in enumerate(methods):
            if i < j:
                vals = []
                for dist in districts:
                    r = df[(df.district == dist) & (df.method_a == m1) & (df.method_b == m2)]
                    if not r.empty:
                        vals.append(float(r.iloc[0]["jaccard"]))
                if vals:
                    avg = float(np.mean(vals))
                    M[i, j] = M[j, i] = avg

    im = ax.imshow(M, cmap="RdYlGn", vmin=0, vmax=1, aspect="equal")
    ax.set_xticks(range(len(methods))); ax.set_yticks(range(len(methods)))
    ax.set_xticklabels(method_labels, rotation=20, ha="right", fontsize=5.5)
    ax.set_yticklabels(method_labels, fontsize=5.5)
    for r in range(len(methods)):
        for c in range(len(methods)):
            col = "black" if M[r, c] > 0.5 else "white"
            ax.text(c, r, f"{M[r, c]:.2f}", ha="center", va="center",
                    color=col, fontsize=7, fontweight="bold")
    ax.set_title("Pairwise Jaccard overlap  (mean of 4 districts, k/N=0.20)",
                  fontsize=7, pad=2)


def main():
    fig = plt.figure(figsize=(7.08, 3.4), dpi=300)
    gs = gridspec.GridSpec(1, 3, figure=fig, wspace=0.30, width_ratios=[1.1, 1.4, 1.0],
                            left=0.06, right=0.98, top=0.91, bottom=0.20)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[0, 2])

    panel_a_stage1_rho(ax_a)
    panel_b_transfer(ax_b)
    panel_c_jaccard(ax_c)

    for ax, ltr in [(ax_a, "a"), (ax_b, "b"), (ax_c, "c")]:
        ax.text(-0.12, 1.07, ltr, transform=ax.transAxes,
                fontsize=10, fontweight="bold")

    pdf = OUT_DIR / "Figure_5_cross_city.pdf"
    png = OUT_DIR / "Figure_5_cross_city.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
