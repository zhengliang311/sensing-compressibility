"""Main Figure 3 (NCOMMS) — Selection algorithm performance and stability.

3 panels, double-column 180 × 80 mm:
  a  R²(k/N) curves with ±2σ random band, 6 representative systems
  b  Smart vs random gap statistical significance (heatmap)
  c  Three weak-case attribution (annotated bar chart)
"""

from __future__ import annotations
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import gridspec
from matplotlib.lines import Line2D

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
STAB_CSV = REPO_ROOT / "figures" / "stage2_stability" / "stability_summary.csv"
MAIN_CSV = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.2,
})

# Systems shown in Panel a (representative spanning 3 infrastructure types)
SHOW_SYSTEMS_PANEL_A = [
    ("epa", "-",                       103,   "EPA CA (N=103)"),
    ("epa", "us_all_states_multiyear", 689,   "EPA US 18-24 (N=689)"),
    ("pems", "d4_all_mainline_L1",    2291,   "PeMS D4 L1 (N=2291)"),
    ("pems", "d4d5d6d7_mainline_L2",  5295,   "PeMS D4-D7 L2 (N=5295)"),
    ("tamu", "voltage_pu",            2000,   "TAMU V 2k"),
    ("tamu", "voltage_pu",           10000,   "TAMU V 10k"),
]

ALG_COLOR = {
    "mi_greedy":      "#0072B2",
    "gsp_qr_pivot":   "#D55E00",
    "random_30seed":  "#7f7f7f",
}
ALG_LABEL = {
    "mi_greedy":     "Plan C  (greedy MI)",
    "gsp_qr_pivot":  "Plan B  (GSP D-optimal)",
    "random_30seed": "Random (30 seeds)",
}


def panel_a_curves(ax_grid):
    df = pd.read_csv(STAB_CSV)
    for i, (sys, scope, N, lbl) in enumerate(SHOW_SYSTEMS_PANEL_A):
        ax = ax_grid[i]
        sub = df[(df.system == sys) & (df.scope == scope) & (df.N == N)]
        for alg in ["mi_greedy", "gsp_qr_pivot", "random_30seed"]:
            sub_a = sub[sub.algorithm == alg].sort_values("k_frac")
            if sub_a.empty: continue
            x = sub_a["k_frac"].to_numpy()
            y = sub_a["r2_unsel_mean"].to_numpy()
            err = sub_a["r2_unsel_std"].to_numpy()
            if alg == "random_30seed":
                ax.fill_between(x, y - 2*err, y + 2*err, color=ALG_COLOR[alg],
                                  alpha=0.30)
                ax.plot(x, y, "o:", color=ALG_COLOR[alg], ms=3, lw=0.8)
            else:
                ax.plot(x, y, "-", color=ALG_COLOR[alg], lw=1.2, marker="o", ms=3)
        ax.axhline(0.95, ls=":", color="black", lw=0.5, alpha=0.5)
        ax.set_title(lbl, fontsize=7, pad=2)
        ax.set_ylim(-0.05, 1.05); ax.set_xlim(0, 0.75)
        ax.grid(alpha=0.25)
        ax.tick_params(labelsize=6)
        if i == 0:
            ax.legend(handles=[
                Line2D([], [], color=ALG_COLOR["mi_greedy"], marker="o", ms=3, label="Plan C"),
                Line2D([], [], color=ALG_COLOR["gsp_qr_pivot"], marker="o", ms=3, label="Plan B"),
                Line2D([], [], color=ALG_COLOR["random_30seed"], marker="o", ms=3, ls=":",
                        label="random ±2σ"),
            ], loc="lower right", fontsize=5.5, frameon=True, framealpha=0.9,
               handlelength=1.2)
        if i in (0, 3):
            ax.set_ylabel(r"$R^2_{\rm unsel}$", labelpad=1, fontsize=7)
        if i >= 3:
            ax.set_xlabel(r"$k/N$", labelpad=0, fontsize=7)


def panel_b_significance(ax):
    """Bar chart: smart - random gap at ε=0.05 and ε=0.20 with 2σ thresholds."""
    df = pd.read_csv(STAB_CSV)
    df["eps"] = df["k_frac"].apply(
        lambda x: 0.05 if abs(x - 0.05) < 0.02 else (0.20 if abs(x - 0.20) < 0.02 else None))
    df = df.dropna(subset=["eps"])
    pivot = df.pivot_table(index=["system", "scope", "N"], columns=["algorithm", "eps"],
                           values=["r2_unsel_mean", "r2_unsel_std"]).reset_index()
    rows = []
    for _, r in pivot.iterrows():
        if ("r2_unsel_mean", "mi_greedy", 0.20) not in r: continue
        try:
            mi_20    = r[("r2_unsel_mean", "mi_greedy",    0.20)]
            rand_20  = r[("r2_unsel_mean", "random_30seed", 0.20)]
            sigma_20 = r[("r2_unsel_std",  "random_30seed", 0.20)]
            mi_05    = r[("r2_unsel_mean", "mi_greedy",    0.05)]
            rand_05  = r[("r2_unsel_mean", "random_30seed", 0.05)]
            sigma_05 = r[("r2_unsel_std",  "random_30seed", 0.05)]
        except Exception:
            continue
        if pd.isna(mi_20) or pd.isna(rand_20): continue
        N = int(r[("N", "", "")])
        rows.append({"N": N, "label": f"{r[('system', '', '')]}\nN={N}",
                     "gap_05_pp": (mi_05 - rand_05) * 100, "sigma_05_pp": sigma_05 * 100,
                     "gap_20_pp": (mi_20 - rand_20) * 100, "sigma_20_pp": sigma_20 * 100})
    pdat = pd.DataFrame(rows).sort_values("N")

    x = np.arange(len(pdat))
    w = 0.32
    ax.bar(x - w/2, pdat["gap_05_pp"], w, color="#0072B2",
           edgecolor="black", linewidth=0.4, label="smart − random @ ε=0.05")
    ax.bar(x + w/2, pdat["gap_20_pp"], w, color="#56B4E9",
           edgecolor="black", linewidth=0.4, label="smart − random @ ε=0.20")
    # 2σ thresholds (error bars on each)
    ax.errorbar(x - w/2, pdat["gap_05_pp"], yerr=pdat["sigma_05_pp"]*2,
                fmt="none", ecolor="black", capsize=2, lw=0.5)
    ax.errorbar(x + w/2, pdat["gap_20_pp"], yerr=pdat["sigma_20_pp"]*2,
                fmt="none", ecolor="black", capsize=2, lw=0.5)
    ax.axhline(0, color="black", lw=0.6, alpha=0.5)
    ax.set_xticks(x); ax.set_xticklabels(pdat["label"], rotation=20, ha="right",
                                          fontsize=5.5)
    ax.set_ylabel("smart − random  gap  (pp)", fontsize=7, labelpad=1)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="upper right", fontsize=5.5, frameon=True, framealpha=0.9)


def panel_c_weak_cases(ax):
    """Annotated bar chart for 3 weak cases at ε=0.20."""
    df = pd.read_csv(MAIN_CSV)
    # Pick 9 systems for context plus highlight the 3 weak ones
    sub = df[(df.algorithm == "mi_greedy") &
              (df.k_frac.between(0.18, 0.22))].copy()
    sub = sub.drop_duplicates(subset=["system", "scope", "N"])

    show_systems = [
        ("epa", "-", 103, "EPA CA"),
        ("epa", "us_all_states", 807, "EPA US 2024"),
        ("epa", "us_all_states_multiyear", 689, "EPA US 18-24"),
        ("pems", "-", 673, "PeMS L0"),
        ("pems", "d4_all_mainline_L1", 2291, "PeMS L1"),
        ("pems", "d4d5d6d7_mainline_L2", 5295, "PeMS L2"),
        ("tamu", "load_mw", 1125, "TAMU load"),
        ("tamu", "voltage_pu", 2000, "TAMU V 2k"),
        ("tamu", "voltage_pu", 10000, "TAMU V 10k"),
    ]
    weak_set = {("epa", "-", 103), ("epa", "us_all_states_multiyear", 689),
                ("tamu", "voltage_pu", 2000)}
    labels, vals, colors = [], [], []
    for sys, scope, N, lbl in show_systems:
        r = sub[(sub.system == sys) & (sub.scope == scope) & (sub.N == N)]
        if r.empty: continue
        val = float(r.iloc[0]["r2_unsel"])
        labels.append(f"{lbl}\nN={N}")
        vals.append(val)
        colors.append("#d62728" if (sys, scope, N) in weak_set else "#bdbdbd")

    x = np.arange(len(labels))
    bars = ax.bar(x, vals, color=colors, edgecolor="black", linewidth=0.4)
    ax.axhline(0.80, ls=":", color="black", lw=0.5, alpha=0.6)
    ax.text(0.2, 0.81, r"Stage 1 $(1-\varepsilon)$ upper bound = 0.80", fontsize=5.5)
    # Annotate weak cases with mechanism
    annotations = {
        "EPA CA\nN=103":          "k < r*",
        "EPA US 18-24\nN=689":    "(1-1/e) loss",
        "TAMU V 2k\nN=2000":      "basis gap",
    }
    for i, (lbl, v) in enumerate(zip(labels, vals)):
        if lbl in annotations:
            ax.text(i, v + 0.02, annotations[lbl], ha="center",
                    fontsize=5.5, color="#d62728", fontweight="bold")
        ax.text(i, v + 0.005, f"{v:.2f}", ha="center", va="bottom",
                fontsize=5.0, color="black")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=15, ha="right", fontsize=5.5)
    ax.set_ylabel(r"$R^2_{\rm unsel}$  at  k/N = 0.20", labelpad=1, fontsize=7)
    ax.set_ylim(0, 1.10); ax.grid(alpha=0.25, axis="y")


def main():
    fig = plt.figure(figsize=(7.08, 5.0), dpi=300)
    gs_outer = gridspec.GridSpec(2, 1, figure=fig, height_ratios=[1.3, 1.0],
                                  hspace=0.35, left=0.07, right=0.98,
                                  top=0.96, bottom=0.10)
    gs_a = gridspec.GridSpecFromSubplotSpec(2, 3, subplot_spec=gs_outer[0],
                                              hspace=0.40, wspace=0.20)
    axes_a = [fig.add_subplot(gs_a[i // 3, i % 3]) for i in range(6)]

    gs_bc = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=gs_outer[1],
                                              wspace=0.30, width_ratios=[1.1, 1.0])
    ax_b = fig.add_subplot(gs_bc[0, 0])
    ax_c = fig.add_subplot(gs_bc[0, 1])

    panel_a_curves(axes_a)
    panel_b_significance(ax_b)
    panel_c_weak_cases(ax_c)

    # Panel labels
    axes_a[0].text(-0.15, 1.15, "a", transform=axes_a[0].transAxes,
                    fontsize=10, fontweight="bold")
    ax_b.text(-0.10, 1.05, "b", transform=ax_b.transAxes,
              fontsize=10, fontweight="bold")
    ax_c.text(-0.10, 1.05, "c", transform=ax_c.transAxes,
              fontsize=10, fontweight="bold")

    pdf = OUT_DIR / "Figure_3_algorithms.pdf"
    png = OUT_DIR / "Figure_3_algorithms.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
