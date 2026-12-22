"""Main Figure 4 (NCOMMS) — Robustness across 4 failure modes.

3 panels:
  a  9-panel R²(p) curves (3×3 grid) with random ±2σ bands
  b  4-mode comparison at p=20% (random / adversarial / spatial / baseline)
  c  Fig R6 Stage-1-aware α decomposition (this is the headline of M24)
"""

from __future__ import annotations
from pathlib import Path
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from matplotlib import gridspec

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
ROB_DIR = REPO_ROOT / "figures" / "stage2_robustness"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.0,
})

SYSTEM_LABEL = {
    ("epa", "-",                       103):   "EPA CA",
    ("epa", "us_all_states",           807):   "EPA US 2024",
    ("epa", "us_all_states_multiyear", 689):   "EPA US 18-24",
    ("pems", "-",                      673):   "PeMS L0",
    ("pems", "d4_all_mainline_L1",    2291):   "PeMS L1",
    ("pems", "d4d5d6d7_mainline_L2",  5295):   "PeMS L2",
    ("tamu", "load_mw",               1125):   "TAMU load",
    ("tamu", "voltage_pu",            2000):   "TAMU V 2k",
    ("tamu", "voltage_pu",           10000):   "TAMU V 10k",
}
ALG_COLOR = {"mi_greedy": "#0072B2", "gsp_qr_pivot": "#D55E00", "random_seed0": "#7f7f7f"}


def panel_a_curves(ax_grid, df):
    df_random = df[df["mode"] == "random"]
    sys_keys = sorted(df_random[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    for i, (sys, scope, N) in enumerate(sys_keys):
        ax = ax_grid[i]
        g_sub = df_random[(df_random.system == sys) & (df_random.scope == scope) & (df_random.N == N)]
        for alg in ["mi_greedy", "gsp_qr_pivot", "random_seed0"]:
            s = g_sub[g_sub.algorithm == alg].sort_values("fail_rate")
            if s.empty: continue
            x = s["fail_rate"].to_numpy() * 100
            y = s["r2_mean"].to_numpy()
            err = s["r2_std"].to_numpy()
            ax.fill_between(x, y - 2*err, y + 2*err, color=ALG_COLOR[alg], alpha=0.18)
            ax.plot(x, y, "-o", color=ALG_COLOR[alg], lw=0.9, ms=2.5)
        ax.axhline(0.95, ls=":", color="black", lw=0.5, alpha=0.5)
        ax.set_title(f"{SYSTEM_LABEL.get((sys, scope, N), sys)} (N={N})", fontsize=6.5, pad=1)
        ax.set_ylim(-0.05, 1.05); ax.set_xlim(-1, 51)
        ax.grid(alpha=0.25)
        ax.tick_params(labelsize=6)
        if i % 3 == 0:
            ax.set_ylabel(r"$R^2_{\rm unsel}$", fontsize=7, labelpad=1)
        if i >= 6:
            ax.set_xlabel("failure rate (%)", fontsize=7, labelpad=1)


def panel_b_4mode(ax, df):
    target_fr = 0.20
    df_a = df[(df.fail_rate == target_fr) & (df.algorithm == "mi_greedy")]
    sys_keys = sorted(df_a[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    rand_v, adv_v, spat_v, base_v = [], [], [], []
    labels = []
    for sk in sys_keys:
        labels.append(SYSTEM_LABEL.get(tuple(sk), str(sk)))
        for arr, mode in [(rand_v, "random"), (adv_v, "adversarial"), (spat_v, "spatial")]:
            r = df_a[(df_a.system == sk[0]) & (df_a.scope == sk[1]) & (df_a.N == sk[2]) &
                     (df_a["mode"] == mode)]
            arr.append(r.iloc[0]["r2_mean"] if not r.empty else np.nan)
        b = df[(df.system == sk[0]) & (df.scope == sk[1]) & (df.N == sk[2]) &
               (df.algorithm == "mi_greedy") & (df.fail_rate == 0.0) &
               (df["mode"] == "random")]
        base_v.append(b.iloc[0]["r2_mean"] if not b.empty else np.nan)

    x = np.arange(len(labels))
    w = 0.20
    ax.bar(x - 1.5*w, base_v, w, color="#888888", label="baseline (p=0)",
           edgecolor="black", linewidth=0.4)
    ax.bar(x - 0.5*w, rand_v, w, color="#0072B2", label="random",
           edgecolor="black", linewidth=0.4)
    ax.bar(x + 0.5*w, adv_v,  w, color="#D55E00", label="adversarial",
           edgecolor="black", linewidth=0.4)
    ax.bar(x + 1.5*w, spat_v, w, color="#009E73", label="spatial",
           edgecolor="black", linewidth=0.4)
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=20, ha="right", fontsize=5.5)
    ax.set_ylabel(r"$R^2_{\rm unsel}$ at  p=20%", fontsize=7, labelpad=1)
    ax.axhline(0.95, ls=":", color="black", lw=0.5, alpha=0.5)
    ax.set_ylim(0, 1.10)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="lower right", fontsize=5.5, ncol=2, frameon=True, framealpha=0.9)


def panel_c_decomposition(ax):
    pdat = pd.read_csv(ROB_DIR / "table_R_decomposition.csv").sort_values("alpha_residual")
    x = np.arange(len(pdat))
    w = 0.7
    ax.bar(x, pdat["alpha_ceiling"], w,
           color="#f0c75e", edgecolor="black", linewidth=0.4,
           label=r"$\alpha_{\rm ceiling}$ (Stage 1)")
    res = pdat["alpha_residual"].to_numpy()
    cols = ["#d62728" if r > 0 else "#1f77b4" for r in res]
    ax.bar(x, res, w, bottom=pdat["alpha_ceiling"],
           color=cols, edgecolor="black", linewidth=0.4)
    ax.scatter(x, pdat["alpha_actual"], marker="D", s=50,
                edgecolor="black", facecolor="white", zorder=5,
                label=r"$\alpha_{\rm actual}$")
    ax.axhline(0, color="black", lw=0.5, alpha=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels(pdat["system_label"], rotation=20, ha="right", fontsize=5.5)
    ax.set_ylabel(r"fragility slope  $\alpha$", fontsize=7, labelpad=1)
    ax.grid(alpha=0.25, axis="y")
    handles = [
        Patch(facecolor="#f0c75e", edgecolor="black", label=r"$\alpha_{\rm ceiling}$"),
        Patch(facecolor="#d62728", edgecolor="black", label=r"$\alpha_{\rm res} > 0$ (BLUE pathology)"),
        Patch(facecolor="#1f77b4", edgecolor="black", label=r"$\alpha_{\rm res} < 0$ (BLUE > Stage 1)"),
        Line2D([0], [0], marker="D", color="white", markerfacecolor="white",
                markeredgecolor="black", markersize=6, label=r"$\alpha_{\rm actual}$"),
    ]
    ax.legend(handles=handles, loc="upper left", fontsize=5.5, frameon=True, framealpha=0.9)


def main():
    df_rob = pd.read_csv(ROB_DIR / "robustness_summary.csv")

    fig = plt.figure(figsize=(7.08, 6.3), dpi=300)
    gs = gridspec.GridSpec(2, 1, figure=fig, height_ratios=[1.4, 1.0], hspace=0.35,
                            left=0.07, right=0.98, top=0.96, bottom=0.08)
    # Top half: 3x3 panel a curves
    gs_a = gridspec.GridSpecFromSubplotSpec(3, 3, subplot_spec=gs[0],
                                              hspace=0.45, wspace=0.20)
    axes_a = [fig.add_subplot(gs_a[i // 3, i % 3]) for i in range(9)]
    # Bottom: panels b & c
    gs_bc = gridspec.GridSpecFromSubplotSpec(1, 2, subplot_spec=gs[1], wspace=0.28)
    ax_b = fig.add_subplot(gs_bc[0, 0])
    ax_c = fig.add_subplot(gs_bc[0, 1])

    panel_a_curves(axes_a, df_rob)
    panel_b_4mode(ax_b, df_rob)
    panel_c_decomposition(ax_c)

    axes_a[0].text(-0.20, 1.20, "a", transform=axes_a[0].transAxes,
                    fontsize=10, fontweight="bold")
    ax_b.text(-0.10, 1.05, "b", transform=ax_b.transAxes,
              fontsize=10, fontweight="bold")
    ax_c.text(-0.10, 1.05, "c", transform=ax_c.transAxes,
              fontsize=10, fontweight="bold")

    pdf = OUT_DIR / "Figure_4_robustness.pdf"
    png = OUT_DIR / "Figure_4_robustness.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
