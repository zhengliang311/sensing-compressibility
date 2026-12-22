"""Cross-city figures (Module E ④):

  Fig X1: Stage 1 ρ across 4 districts (universality of compressibility ratio)
  Fig X2: Stage 2 R²(k) curves overlaid for 4 districts (algorithm consistency)
  Fig X3: Robustness α decomposition across 4 districts (M24 framework)
  Fig X4: Transfer matrix — leave-one-district-out R² + degradation
  Fig X5: Geographic pattern of selected sensors per district (4 maps)
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR   = REPO_ROOT / "figures" / "cross_city"

DIST_LABEL = {
    "d04": "D4 Bay Area",
    "d05": "D5 Central Coast",
    "d06": "D6 Central Valley",
    "d07": "D7 Los Angeles",
}
DIST_COLOR = {
    "d04": "#0072B2",
    "d05": "#009E73",
    "d06": "#E69F00",
    "d07": "#D55E00",
}


def figure_X1_stage1_rho(out: Path):
    df = pd.read_csv(OUT_DIR / "cross_city_stage1.csv")
    eps_list = [0.05, 0.10, 0.20, 0.50]
    fig, ax = plt.subplots(figsize=(8, 5))
    width = 0.18
    x = np.arange(len(eps_list))

    for i, dist in enumerate(["d04", "d05", "d06", "d07"]):
        sub = df[df.district == dist]
        if sub.empty: continue
        # multi-best ρ at each ε (across all subsets/ω)
        rho_multi = []
        for eps in eps_list:
            col = f"comp@{eps}"
            best = sub[sub["size"] >= 2][col].max()
            rho_multi.append(best if pd.notna(best) else 0.0)
        ax.bar(x + (i - 1.5) * width, rho_multi, width,
               color=DIST_COLOR[dist], label=DIST_LABEL[dist],
               edgecolor="black", linewidth=0.4)

    ax.set_xticks(x); ax.set_xticklabels([f"ε={e}" for e in eps_list])
    ax.set_ylabel(r"multilayer compressibility $\rho$", fontsize=11)
    ax.set_title("Fig X1.  Stage 1 multilayer ρ across 4 PeMS districts\n"
                 "Universality: ρ values are similar despite very different cities",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0, 1.05)
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="lower right", fontsize=9)
    fig.tight_layout()
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_X2_stage2_curves(out: Path):
    df = pd.read_csv(OUT_DIR / "cross_city_stage2.csv")
    fig, axes = plt.subplots(1, 2, figsize=(13, 5))
    for ax, alg, alg_label in [(axes[0], "mi_greedy",    "Plan C: greedy MI"),
                                 (axes[1], "gsp_qr_pivot", "Plan B: GSP QR-pivot")]:
        for dist in ["d04", "d05", "d06", "d07"]:
            sub = df[(df.district == dist) & (df.algorithm == alg)].sort_values("k_frac")
            if sub.empty: continue
            ax.plot(sub["k_frac"], sub["r2_unsel"], "-o",
                    color=DIST_COLOR[dist], lw=1.6, ms=5,
                    label=DIST_LABEL[dist])
        ax.axhline(0.95, color="black", ls=":", lw=0.6, alpha=0.5)
        ax.set_xlabel("k / N", fontsize=10)
        ax.set_ylabel(r"$R^2_{\rm unsel}$ (BLUE)", fontsize=10)
        ax.set_title(f"Fig X2.  {alg_label}", fontsize=11, fontweight="bold")
        ax.set_ylim(0, 1.05); ax.set_xlim(0, 0.75)
        ax.grid(alpha=0.3)
        ax.legend(loc="lower right", fontsize=8)
    fig.suptitle("Fig X2.  Stage 2 reconstruction R²(k/N) across 4 PeMS districts",
                  fontsize=12, y=0.995, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.95])
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_X3_robustness(out: Path):
    df = pd.read_csv(OUT_DIR / "cross_city_robustness.csv")
    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    for dist in ["d04", "d05", "d06", "d07"]:
        sub = df[df.district == dist].sort_values("fail_rate")
        if sub.empty: continue
        x = sub["fail_rate"].to_numpy() * 100
        y = sub["r2_mean"].to_numpy()
        e = sub["r2_std"].to_numpy()
        ax.fill_between(x, y - 2 * e, y + 2 * e, color=DIST_COLOR[dist], alpha=0.20)
        ax.plot(x, y, "-o", color=DIST_COLOR[dist], lw=1.6, ms=5,
                label=DIST_LABEL[dist])
    ax.axhline(0.95, color="black", ls=":", lw=0.6, alpha=0.5)
    ax.set_xlabel("sensor failure rate (%)", fontsize=10)
    ax.set_ylabel(r"$R^2_{\rm unsel}$  (mi_greedy at k/N=0.20, BLUE)", fontsize=10)
    ax.set_title("Fig X3.  Robustness curves for 4 PeMS districts (random failure ±2σ)\n"
                 "All four districts exhibit nearly identical robustness profiles",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0, 1.05); ax.set_xlim(-1, 51)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left", fontsize=9)
    fig.tight_layout()
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_X4_transfer(out: Path):
    df = pd.read_csv(OUT_DIR / "transfer_summary.csv")
    fig, ax = plt.subplots(figsize=(9.5, 5))
    x = np.arange(len(df))
    w = 0.22
    bars_native = ax.bar(x - 1.5*w, df["r2_native_mi_greedy"], w,
                          color="#0072B2", label="native mi_greedy",
                          edgecolor="black", linewidth=0.4)
    bars_pred   = ax.bar(x - 0.5*w, df["r2_transferred_rule"], w,
                          color="#009E73", label="transferred rule (LR)",
                          edgecolor="black", linewidth=0.4)
    bars_rand   = ax.bar(x + 0.5*w, df["r2_random_3seed"], w,
                          color="#7f7f7f", label="random (3 seeds)",
                          edgecolor="black", linewidth=0.4)
    bars_overlap = ax.bar(x + 1.5*w, df["jaccard_pred_native"], w,
                           color="#D55E00", label="Jaccard overlap pred-vs-native",
                           edgecolor="black", linewidth=0.4)

    # Annotate degradation %
    for i, row in df.iterrows():
        pass_mark = "✓" if row["passes_40pct_threshold"] else "✗"
        ax.text(i, max(row["r2_native_mi_greedy"], row["r2_transferred_rule"]) + 0.04,
                f"{row['rel_degradation_pct']:+.1f}% {pass_mark}", ha="center",
                fontsize=9, fontweight="bold",
                color="#009E73" if row["passes_40pct_threshold"] else "#D55E00")
    ax.set_xticks(x); ax.set_xticklabels([DIST_LABEL[d] for d in df["held_out_district"]],
                                          fontsize=9)
    ax.set_ylabel(r"$R^2_{\rm unsel}$  /  Jaccard overlap", fontsize=10)
    ax.set_title("Fig X4.  Cross-city zero-shot transfer  "
                 "(leave-one-district-out logistic-regression rule)\n"
                 "立项书 §3.1 target: relative degradation < 40% (vs native mi_greedy)",
                 fontsize=11, fontweight="bold")
    ax.axhline(0.95, color="black", ls=":", lw=0.6, alpha=0.5)
    ax.set_ylim(0, 1.10)
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="lower right", fontsize=8, ncol=2)
    fig.tight_layout()
    fig.savefig(out); fig.savefig(out.with_suffix(".png"), dpi=180)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def main() -> None:
    figure_X1_stage1_rho(OUT_DIR / "figure_X1_stage1_rho.pdf")
    figure_X2_stage2_curves(OUT_DIR / "figure_X2_stage2_curves.pdf")
    figure_X3_robustness(OUT_DIR / "figure_X3_robustness.pdf")
    figure_X4_transfer(OUT_DIR / "figure_X4_transfer.pdf")
    print("\nALL DONE")


if __name__ == "__main__":
    main()
