"""Main Figure 1 (NCOMMS) — Multilayer framework + universal compressibility.

Polished version of figure1_universality.py merged with a schematic panel.
4 panels, double-column layout (180 mm wide × 130 mm tall).

Panels:
  a  Schematic of the multilayer super-Laplacian framework
  b  Stage 1 compressibility ρ vs ε for 9 systems
  c  Scaling law k*(ε=0.05) vs N, log-log, α=0.79 fit ± bootstrap 95% CI
  d  Multilayer gain Δρ = ρ_multi - ρ_single at ε=0.05 vs N

Style: NCOMMS — Arial 7-8pt axes, Arial 10pt bold panel labels,
       color-blind safe palette, lay each plot at high information density.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from matplotlib import gridspec
from matplotlib.lines import Line2D

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# NCOMMS-style RC params
plt.rcParams.update({
    "font.family": "Arial",
    "font.size":   7,
    "axes.labelsize": 8,
    "axes.titlesize": 9,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
    "legend.fontsize": 6,
    "axes.linewidth": 0.7,
    "lines.linewidth": 1.2,
    "patch.linewidth": 0.5,
})

# ====================================================================
# Data — STAGE1 (9 systems): (label, N, T, single-best ρ at 4 ε, multi-best ρ at 4 ε)
# ====================================================================
STAGE1 = [
    ("EPA CA",            103,   365,  (0.21, 0.38, 0.68, 0.96),  (0.27, 0.44, 0.67, 0.96)),
    ("EPA US 2024",       807,   366,  (0.17, 0.36, 0.61, 0.96),  (0.27, 0.45, 0.68, 0.96)),
    ("EPA US 18-24",      689,   2557, (0.21, 0.45, 0.80, 0.98),  (0.27, 0.56, 0.81, 0.98)),
    ("PeMS US-101 (L0)",  673,   2016, (0.62, 0.89, 0.999, 0.999),(0.73, 0.93, 0.999, 0.999)),
    ("PeMS D4 (L1)",      2291,  2016, (0.546,0.902,0.997, 1.000),(0.921,0.988, 1.000, 1.000)),
    ("PeMS D4-D7 (L2)",   5295,  2016, (0.537,0.838,0.999, 1.000),(0.973,0.996, 1.000, 1.000)),
    ("TAMU load",         1125,  2016, (0.14, 0.26, 0.52, 0.96),  (0.41, 0.52, 0.71, 0.98)),
    ("TAMU V 2k",         2000,  2016, (0.12, 0.23, 0.46, 1.00),  (0.69, 0.78, 0.93, 1.00)),
    ("TAMU V 10k",        10000, 2016, (0.064,0.128,0.258,0.65),  (0.939,0.958,0.995,1.000)),
]
EPS_GRID = (0.05, 0.10, 0.20, 0.50)

COLORS = {
    "EPA CA":            "#fdae61",
    "EPA US 2024":       "#f46d43",
    "EPA US 18-24":      "#a50026",
    "PeMS US-101 (L0)":  "#74add1",
    "PeMS D4 (L1)":      "#4575b4",
    "PeMS D4-D7 (L2)":   "#313695",
    "TAMU load":         "#abd9e9",
    "TAMU V 2k":         "#5b78c2",
    "TAMU V 10k":        "#1a3a8c",
}
MARKERS = {
    "EPA CA":            "o",
    "EPA US 2024":       "s",
    "EPA US 18-24":      "D",
    "PeMS US-101 (L0)":  "^",
    "PeMS D4 (L1)":      "p",
    "PeMS D4-D7 (L2)":   "h",
    "TAMU load":         "v",
    "TAMU V 2k":         "*",
    "TAMU V 10k":        "X",
}


def panel_a_schematic(ax):
    """Schematic of the multilayer super-Laplacian framework."""
    ax.set_xlim(0, 10); ax.set_ylim(0, 7)
    ax.axis("off")

    # Stack of 5 layers (left side) — use plain L1, L2 etc (Arial has no subscripts)
    layer_y = [5.5, 4.4, 3.3, 2.2, 1.1]
    layer_labels = ["L5  Temporal slices",
                    "L4  Granger causality",
                    "L3  Mutual information",
                    "L2  Pearson correlation",
                    "L1  Physical topology"]
    layer_colors = ["#abd9e9", "#74add1", "#4575b4", "#313695", "#1a3a8c"]
    for y, lbl, c in zip(layer_y, layer_labels, layer_colors):
        rect = mpatches.FancyBboxPatch((0.15, y - 0.32), 3.5, 0.64,
                                          boxstyle="round,pad=0.04",
                                          linewidth=0.5,
                                          facecolor=c, edgecolor="black", alpha=0.85)
        ax.add_patch(rect)
        ax.text(1.9, y, lbl, ha="center", va="center", fontsize=6.5,
                color="white" if c in ("#313695", "#1a3a8c", "#4575b4") else "black",
                fontweight="bold")

    # "couple via ω" arrow
    ax.annotate("", xy=(5.0, 3.3), xytext=(3.75, 3.3),
                arrowprops=dict(arrowstyle="->", lw=1.0, color="black"))
    ax.text(4.4, 3.55, "couple\nvia ω", ha="center", va="bottom", fontsize=6.0)

    # Super-Laplacian matrix block (right side) — make narrower to fit
    rect_super = mpatches.FancyBboxPatch((5.15, 0.85), 4.7, 5.3,
                                          boxstyle="round,pad=0.08",
                                          linewidth=0.7,
                                          facecolor="#fdfdfd", edgecolor="black")
    ax.add_patch(rect_super)
    ax.text(7.5, 5.65,
            "$\\mathcal{L}$ = block-diag\n($L_1$, ..., $L_5$) + ωC",
            ha="center", va="center", fontsize=7.5, fontweight="bold")
    # spectral decomposition arrow
    ax.annotate("", xy=(7.5, 2.05), xytext=(7.5, 4.6),
                arrowprops=dict(arrowstyle="->", lw=0.8, color="grey"))
    ax.text(7.95, 3.35, "spectral\ndecomp.", fontsize=6.0, ha="left", color="grey")
    # ρ output
    rect_rho = mpatches.FancyBboxPatch((5.55, 1.2), 3.9, 0.7,
                                        boxstyle="round,pad=0.04",
                                        linewidth=0.5,
                                        facecolor="#fff7c0", edgecolor="black")
    ax.add_patch(rect_rho)
    ax.text(7.5, 1.55,
            "ρ(ε) = $(N - r^*(\\varepsilon))/N$",
            ha="center", va="center", fontsize=6.8, fontweight="bold")

    # Title of panel
    ax.text(0.0, 6.7, "Multilayer graph framework",
            fontsize=8.5, fontweight="bold", va="top")


def panel_b_compressibility(ax):
    """ρ vs ε per system, solid=multi, dashed=single."""
    for label, N, T, sing, mult in STAGE1:
        c = COLORS[label]; m = MARKERS[label]
        ax.plot(EPS_GRID, mult, "-", color=c, marker=m, ms=4, lw=1.2,
                label=f"{label}\n(N={N})")
        ax.plot(EPS_GRID, sing, color=c, marker=m, ms=2.5, lw=0.7, ls="--", alpha=0.5)
    ax.set_xscale("log")
    ax.set_xlabel(r"energy-loss tolerance $\varepsilon$", labelpad=1)
    ax.set_ylabel(r"compressibility $\rho$  $= (N-r^*)/N$", labelpad=1)
    ax.set_ylim(-0.02, 1.05)
    ax.set_xlim(0.04, 0.6)
    ax.grid(alpha=0.25, which="both")
    # Custom legend at lower right (2 columns)
    handles = []
    labels = []
    for label, N, *_ in STAGE1:
        handles.append(Line2D([], [], color=COLORS[label], marker=MARKERS[label],
                               linestyle="-", lw=1.2, ms=4))
        labels.append(f"{label}")
    legend = ax.legend(handles, labels, loc="lower right", fontsize=5.5, ncol=2,
                       handlelength=1.5, columnspacing=0.7,
                       frameon=True, framealpha=0.9, edgecolor="grey")
    legend.get_frame().set_linewidth(0.4)
    # Inline note about solid/dashed
    ax.text(0.04, 0.97, "solid: multilayer\ndashed: best single-layer",
            transform=ax.transAxes, fontsize=5.5, va="top", ha="left",
            bbox=dict(facecolor="white", alpha=0.85, edgecolor="grey", linewidth=0.4, pad=2))


def panel_c_scaling(ax):
    """k* vs N log-log; report fitted slope + bootstrap CI honestly (no scaling law claim)."""
    eps_idx = 0  # ε=0.05
    Ns = []; k_multi = []; k_sing = []; labels = []
    for label, N, T, sing, mult in STAGE1:
        labels.append(label)
        Ns.append(N)
        k_multi.append(max(1, int(np.round(N * (1 - mult[eps_idx])))))
        k_sing.append(max(1, int(np.round(N * (1 - sing[eps_idx])))))
    Ns = np.array(Ns, float); k_multi = np.array(k_multi, float); k_sing = np.array(k_sing, float)

    # Log-log OLS:  log(k) = α log(N) + β
    def fit(N, k):
        A = np.vstack([np.log10(N), np.ones_like(N)]).T
        coef, *_ = np.linalg.lstsq(A, np.log10(k), rcond=None)
        return coef
    a_m, b_m = fit(Ns, k_multi)
    a_s, b_s = fit(Ns, k_sing)
    # Non-parametric bootstrap CI over 9 systems (2000 resamples)
    rng = np.random.default_rng(42)
    alphas_m, alphas_s = [], []
    for _ in range(2000):
        idx = rng.integers(0, len(Ns), len(Ns))
        if len(np.unique(Ns[idx])) < 2: continue
        a_bm, _ = fit(Ns[idx], k_multi[idx]); alphas_m.append(a_bm)
        a_bs, _ = fit(Ns[idx], k_sing[idx]);  alphas_s.append(a_bs)
    a_lo_m, a_hi_m = np.percentile(alphas_m, [2.5, 97.5])
    a_lo_s, a_hi_s = np.percentile(alphas_s, [2.5, 97.5])

    # Plot points (multilayer = filled, single = open)
    for label, N, km, ks in zip(labels, Ns, k_multi, k_sing):
        ax.scatter([N], [km], color=COLORS[label], marker=MARKERS[label],
                    s=55, zorder=3, edgecolor="black", linewidth=0.5, label=label)
        ax.scatter([N], [ks], color=COLORS[label], marker=MARKERS[label],
                    s=30, zorder=2, facecolors="none", edgecolors=COLORS[label], linewidth=1.0)

    # Fit lines (rendered with a sub-label that emphasises uncertainty)
    N_grid = np.logspace(np.log10(Ns.min()) - 0.1, np.log10(Ns.max()) + 0.2, 100)
    ax.plot(N_grid, 10**(a_m * np.log10(N_grid) + b_m), "-", color="black", lw=1.2,
            label=(rf"multilayer OLS:  $\hat\alpha = {a_m:.2f}$"
                   "\n"
                   rf"  bootstrap CI [{a_lo_m:.2f}, {a_hi_m:.2f}]"))
    ax.plot(N_grid, 10**(a_s * np.log10(N_grid) + b_s), "--", color="grey", lw=0.8,
            label=rf"single-layer:  $\hat\alpha = {a_s:.2f}$  CI [{a_lo_s:.2f}, {a_hi_s:.2f}]")
    # Reference line: N (no compression) only
    ax.plot(N_grid, N_grid, ":", color="red", lw=0.6, alpha=0.6, label=r"$k^* = N$ (no compression)")

    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel(r"network size $N$", labelpad=1)
    ax.set_ylabel(r"essential sensors $k^*$ at $\varepsilon=0.05$", labelpad=1)
    ax.set_xlim(80, 12000); ax.set_ylim(1, 12000)
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="lower right", fontsize=5.5, frameon=True, framealpha=0.9, edgecolor="grey",
              handlelength=1.5)
    ax.text(0.02, 0.97,
             "Solid markers: multilayer  $k^*$\nOpen markers: best single-layer  $k^*$\n"
             "Wide bootstrap CI indicates the\nfitted slope is not statistically resolved.",
             transform=ax.transAxes, fontsize=5.5, va="top", ha="left",
             bbox=dict(facecolor="white", alpha=0.85, edgecolor="grey", linewidth=0.4, pad=2))


def panel_d_gain(ax):
    """Δρ multilayer-vs-single at ε=0.05 versus N, with system markers."""
    eps_idx = 0
    Ns = []; gains = []; labels = []
    for label, N, T, sing, mult in STAGE1:
        Ns.append(N); labels.append(label)
        gains.append(100 * (mult[eps_idx] - sing[eps_idx]))
    Ns = np.array(Ns, float); gains = np.array(gains)

    for label, N, g in zip(labels, Ns, gains):
        ax.scatter([N], [g], color=COLORS[label], marker=MARKERS[label],
                    s=90, zorder=3, edgecolor="black", linewidth=0.5)

    # Trend line: log-linear fit
    A = np.vstack([np.log10(Ns), np.ones_like(Ns)]).T
    coef, *_ = np.linalg.lstsq(A, gains, rcond=None)
    N_grid = np.logspace(np.log10(Ns.min()) - 0.05, np.log10(Ns.max()) + 0.1, 100)
    ax.plot(N_grid, coef[0] * np.log10(N_grid) + coef[1], "--", color="black",
            lw=0.8, alpha=0.5,
            label=fr"trend: $\Delta\rho \approx {coef[0]:.1f} \log_{{10}}N {coef[1]:+.1f}$")

    # Annotate selected systems — use small leader notation
    label_offsets = {  # (dx_log, dy_pp) — dx in log10(N) units, dy in pp
        "EPA CA":            (1.05, 2),
        "EPA US 2024":       (1.10, 2),    # to right of point
        "EPA US 18-24":      (1.05, -5),   # to right & below
        "PeMS US-101 (L0)":  (1.05, 5),
        "PeMS D4 (L1)":      (1.08, 5),
        "PeMS D4-D7 (L2)":   (1.08, 2),
        "TAMU load":         (1.08, 4),
        "TAMU V 2k":         (1.08, -6),
        "TAMU V 10k":        (0.65, -3),
    }
    for label, N, g in zip(labels, Ns, gains):
        mult_x, dy = label_offsets.get(label, (1.05, 2))
        ax.annotate(label, (N, g), xytext=(N * mult_x, g + dy),
                    fontsize=5.5, color=COLORS[label],
                    arrowprops=dict(arrowstyle="-", lw=0.3, color=COLORS[label], alpha=0.4),
                    bbox=dict(facecolor="white", alpha=0.7, edgecolor="none", pad=0.5))

    ax.set_xscale("log")
    ax.set_xlabel(r"network size $N$", labelpad=1)
    ax.set_ylabel(r"multilayer gain $\Delta\rho$ at $\varepsilon=0.05$  (pp)", labelpad=1)
    ax.axhline(0, color="black", lw=0.6, alpha=0.6)
    ax.set_ylim(-3, 95)
    ax.set_xlim(80, 13000)
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="upper left", fontsize=6, frameon=True, framealpha=0.9, edgecolor="grey")


def main():
    fig = plt.figure(figsize=(7.08, 5.12), dpi=300)   # 180 × 130 mm
    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.34, wspace=0.27,
                            left=0.07, right=0.98, top=0.94, bottom=0.09)

    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[1, 0])
    ax_d = fig.add_subplot(gs[1, 1])

    panel_a_schematic(ax_a)
    panel_b_compressibility(ax_b)
    panel_c_scaling(ax_c)
    panel_d_gain(ax_d)

    # Panel labels in upper-left
    panel_labels = {
        ax_a: "a", ax_b: "b", ax_c: "c", ax_d: "d",
    }
    for ax, ltr in panel_labels.items():
        ax.text(-0.10, 1.05, ltr, transform=ax.transAxes,
                fontsize=10, fontweight="bold", va="top", ha="left")

    pdf = OUT_DIR / "Figure_1_universality.pdf"
    png = OUT_DIR / "Figure_1_universality.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
