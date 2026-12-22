"""Main Figure 2 (NCOMMS) — Multilayer Theorem 1' mechanism.

3 panels, double-column 180 × 80 mm:
  a  Cumulative spectral energy of X projected on multilayer eigenbasis (9 systems)
  b  Effective bandwidth r*(ε) per system, log-log
  c  Multilayer ρ_multi vs single-layer ρ_single, scatter with diagonal
"""

from __future__ import annotations

import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D
from matplotlib import gridspec

from sensingcompress.theory.gsp import graph_laplacian
from sensingcompress.theory import spectral_energy_distribution

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6,
    "axes.linewidth": 0.7, "lines.linewidth": 1.2,
})

# Systems (label, cache_file, color, marker)
SYSTEMS = [
    ("EPA CA",            "epa_ca_2024_N103.pkl",          "#fdae61", "o"),
    ("EPA US 2024",       "epa_us_2024_N807.pkl",          "#f46d43", "s"),
    ("EPA US 18-24",      "epa_us_multiyear_N689.pkl",     "#a50026", "D"),
    ("PeMS US-101 (L0)",  "pems_fwy101_N673.pkl",          "#74add1", "^"),
    ("PeMS D4 (L1)",      "pems_d4_L1_N2291.pkl",          "#4575b4", "p"),
    ("PeMS D4-D7 (L2)",   "pems_l2_d4567_N5295.pkl",       "#313695", "h"),
    ("TAMU load",         "tamu_2016_N1125.pkl",           "#abd9e9", "v"),
    ("TAMU V 2k",         "tamu_voltage_2016_N2000.pkl",   "#5b78c2", "*"),
    ("TAMU V 10k",        "tamu_voltage_2016_N10000.pkl",  "#1a3a8c", "X"),
]
EPS_GRID = (0.05, 0.10, 0.20, 0.50)

# Stage 1 ρ values (single, multi) per system at 4 ε  -- mirrors figure_main_1
STAGE1 = {
    "EPA CA":           ((0.21, 0.38, 0.68, 0.96),  (0.27, 0.44, 0.67, 0.96)),
    "EPA US 2024":      ((0.17, 0.36, 0.61, 0.96),  (0.27, 0.45, 0.68, 0.96)),
    "EPA US 18-24":     ((0.21, 0.45, 0.80, 0.98),  (0.27, 0.56, 0.81, 0.98)),
    "PeMS US-101 (L0)": ((0.62, 0.89, 0.999, 0.999),(0.73, 0.93, 0.999, 0.999)),
    "PeMS D4 (L1)":     ((0.546,0.902,0.997, 1.000),(0.921,0.988, 1.000, 1.000)),
    "PeMS D4-D7 (L2)":  ((0.537,0.838,0.999, 1.000),(0.973,0.996, 1.000, 1.000)),
    "TAMU load":        ((0.14, 0.26, 0.52, 0.96),  (0.41, 0.52, 0.71, 0.98)),
    "TAMU V 2k":        ((0.12, 0.23, 0.46, 1.00),  (0.69, 0.78, 0.93, 1.00)),
    "TAMU V 10k":       ((0.064,0.128,0.258,0.65),  (0.939,0.958,0.995,1.000)),
}


def _topr_eigvecs(L, r):
    import scipy.sparse as sp, scipy.sparse.linalg as spla
    if L.shape[0] <= 2000:
        evals, U = np.linalg.eigh(L); order = np.argsort(evals)
        return U[:, order[:r]]
    evals, U = spla.eigsh(sp.csr_matrix(L), k=r, which="SM"); order = np.argsort(evals)
    return U[:, order]


def panel_a_spectrum(ax):
    """Cumulative spectral energy: each system's X projected on Pearson L
    (representative single layer) eigenbasis, plotted vs r/N."""
    for label, cname, color, marker in SYSTEMS:
        cpath = CACHE_DIR / cname
        if not cpath.exists():
            continue
        with open(cpath, "rb") as f: cache = pickle.load(f)
        X = cache["X"]; N = X.shape[1]
        W = cache.get("W_corr")
        L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W, normalized=True)
        # top r eigvecs (truncate to 1500 max)
        r_max = min(1500, N - 1, X.shape[0] - 1)
        U = _topr_eigvecs(L, r_max)
        cum = spectral_energy_distribution(X.T, U)
        x = np.arange(len(cum)) / N
        ax.plot(x, cum, "-", color=color, lw=1.1, label=label)

    # Reference dashed lines
    for eps, lab in [(0.05, "ε=0.05"), (0.10, "ε=0.10"), (0.20, "ε=0.20")]:
        ax.axhline(1 - eps, color="grey", ls=":", lw=0.5, alpha=0.6)
        ax.text(0.005, 1 - eps + 0.005, lab, fontsize=5.5, color="grey")

    ax.set_xlabel(r"eigenmode fraction  $r/N$", labelpad=1)
    ax.set_ylabel("cumulative spectral energy", labelpad=1)
    ax.set_xlim(0, 0.55); ax.set_ylim(0, 1.03)
    ax.grid(alpha=0.25)
    ax.legend(loc="lower right", fontsize=5.5, ncol=2, frameon=True,
              framealpha=0.9, handlelength=1.4, columnspacing=0.7)


def panel_b_bandwidth(ax):
    """Effective bandwidth r*(ε) versus N for each ε across 9 systems."""
    color_by_eps = {0.05: "#1a3a8c", 0.10: "#4575b4", 0.20: "#fdae61", 0.50: "#a50026"}
    marker_by_eps = {0.05: "o", 0.10: "s", 0.20: "D", 0.50: "^"}

    Ns_by_eps: dict[float, list[int]] = {e: [] for e in EPS_GRID}
    r_star_by_eps: dict[float, list[float]] = {e: [] for e in EPS_GRID}
    for label, *_ in SYSTEMS:
        if label not in STAGE1: continue
        N = [s[1] for s in SYSTEMS if s[0] == label][0] if False else None
        # use STAGE1 dict and the SYSTEMS N column from figure_main_1.STAGE1, but
        # I'll just look up from SYSTEMS via cache
    # Get N from SYSTEMS list
    N_lookup = {label: None for label, *_ in SYSTEMS}
    for label, cname, *_ in SYSTEMS:
        with open(CACHE_DIR / cname, "rb") as f: c = pickle.load(f)
        N_lookup[label] = c["X"].shape[1]

    for label, _cname, _c, _m in SYSTEMS:
        if label not in STAGE1: continue
        N = N_lookup[label]
        single, multi = STAGE1[label]
        for eps, rho in zip(EPS_GRID, multi):
            r_star = max(1, int(round(N * (1 - rho))))
            Ns_by_eps[eps].append(N); r_star_by_eps[eps].append(r_star)

    for eps in EPS_GRID:
        Ns = np.array(Ns_by_eps[eps]); rs = np.array(r_star_by_eps[eps])
        order = np.argsort(Ns); Ns = Ns[order]; rs = rs[order]
        ax.plot(Ns, rs, "-", color=color_by_eps[eps], marker=marker_by_eps[eps],
                ms=5, lw=1.0, label=f"ε = {eps:.2f}",
                markeredgecolor="black", markeredgewidth=0.5)

    # Reference: r* = N (no compression)
    Ngrid = np.array([80, 12000])
    ax.plot(Ngrid, Ngrid, "k:", lw=0.5, alpha=0.5)
    ax.text(10000, 10000 * 0.55, r"$r^*=N$", fontsize=6, color="grey", ha="right",
            rotation=33)

    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel(r"network size $N$", labelpad=1)
    ax.set_ylabel(r"effective bandwidth $r^*(\varepsilon)$", labelpad=1)
    ax.set_xlim(80, 12000); ax.set_ylim(1, 13000)
    ax.grid(alpha=0.25, which="both")
    ax.legend(loc="lower right", fontsize=6, frameon=True, framealpha=0.9)


def panel_c_multi_vs_single(ax):
    """Bar chart: multilayer vs single-layer ρ at ε=0.05 for 9 systems."""
    labels = [label for label, *_ in SYSTEMS]
    Ns = []
    for label, cname, *_ in SYSTEMS:
        with open(CACHE_DIR / cname, "rb") as f: c = pickle.load(f)
        Ns.append(c["X"].shape[1])
    rho_single = [STAGE1[lbl][0][0] for lbl in labels]   # ε=0.05 single
    rho_multi  = [STAGE1[lbl][1][0] for lbl in labels]   # ε=0.05 multi
    gains_pp   = [(m - s) * 100 for s, m in zip(rho_single, rho_multi)]

    # Sort by N
    order = np.argsort(Ns)
    labels_s = [labels[i] for i in order]
    rho_s_s = [rho_single[i] for i in order]
    rho_m_s = [rho_multi[i] for i in order]
    gains_s = [gains_pp[i] for i in order]

    x = np.arange(len(labels_s))
    w = 0.38
    colors_per_sys = {label: color for label, _, color, _ in SYSTEMS}
    cs = [colors_per_sys[l] for l in labels_s]
    b_sing = ax.bar(x - w/2, rho_s_s, w, color=cs, alpha=0.4,
                     edgecolor="black", linewidth=0.4, label="single-layer best")
    b_mult = ax.bar(x + w/2, rho_m_s, w, color=cs, alpha=0.95,
                     edgecolor="black", linewidth=0.4, label="multilayer best")
    # Annotate gain pp above the higher bar
    for i, (s, m, gp) in enumerate(zip(rho_s_s, rho_m_s, gains_s)):
        ax.text(i + w/2, m + 0.02, f"+{int(gp)}pp", ha="center",
                fontsize=5.5, color="#0a0", fontweight="bold")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{l}\nN={Ns[order[i]]}" for i, l in enumerate(labels_s)],
                       fontsize=5.5, rotation=10)
    ax.set_ylabel(r"compressibility $\rho$  at  $\varepsilon=0.05$", labelpad=1)
    ax.set_ylim(0, 1.10)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="upper left", fontsize=6, frameon=True, framealpha=0.9)


def main():
    fig = plt.figure(figsize=(7.08, 3.2), dpi=300)
    gs = gridspec.GridSpec(1, 3, figure=fig, wspace=0.28,
                            left=0.05, right=0.98, top=0.93, bottom=0.18)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    ax_c = fig.add_subplot(gs[0, 2])

    panel_a_spectrum(ax_a)
    panel_b_bandwidth(ax_b)
    panel_c_multi_vs_single(ax_c)

    for ax, ltr in [(ax_a, "a"), (ax_b, "b"), (ax_c, "c")]:
        ax.text(-0.13, 1.05, ltr, transform=ax.transAxes,
                fontsize=10, fontweight="bold", va="top", ha="left")

    pdf = OUT_DIR / "Figure_2_theory.pdf"
    png = OUT_DIR / "Figure_2_theory.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
