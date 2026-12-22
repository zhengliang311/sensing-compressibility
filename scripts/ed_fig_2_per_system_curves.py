"""Extended Data Figure 2 — Per-system reconstruction curves (9 systems × 3 algos).

Complements main Figure 3 panel a (which shows only a representative subset)
by displaying every system's full R²(k/N) curve for the three principal
selection algorithms (mi_greedy, gsp_qr_pivot, random ±2σ band) and a Stage 1
ceiling indicator at ε ∈ {0.05, 0.10, 0.20}.

Layout: 3×3 grid (180 × 180 mm, double column).
"""
from __future__ import annotations
import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import gridspec

REPO_ROOT = Path(__file__).resolve().parents[1]
STAGE2     = REPO_ROOT / "figures" / "stage2"
STAGE2_L1  = REPO_ROOT / "figures" / "stage2_pems_l1" / "stage2"
STAGE2_L2  = REPO_ROOT / "figures" / "stage2_pems_l2"
STAGE2_10K = REPO_ROOT / "figures" / "stage2_tamu_N10000" / "stage2"
OUT_DIR    = REPO_ROOT / "manuscript" / "extended_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 7.5, "axes.titlesize": 8,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
    "legend.fontsize": 6, "axes.linewidth": 0.6, "lines.linewidth": 1.0,
})

# (label, greedy_pkl, gsp_pkl, N, multilayer_rho_at_eps_0.20)
SYSTEMS = [
    ("EPA CA",       STAGE2     / "epa_ca_2024_N103_greedy_curve.pkl",
                     STAGE2     / "epa_ca_2024_N103_gsp_curve.pkl",
                     103,   0.67),
    ("EPA US 2024",  STAGE2     / "epa_us_2024_N807_greedy_curve.pkl",
                     STAGE2     / "epa_us_2024_N807_gsp_curve.pkl",
                     807,   0.68),
    ("EPA US 18-24", STAGE2     / "epa_us_multiyear_N689_greedy_curve.pkl",
                     STAGE2     / "epa_us_multiyear_N689_gsp_curve.pkl",
                     689,   0.81),
    ("PeMS L0",      STAGE2     / "pems_fwy101_N673_greedy_curve.pkl",
                     STAGE2     / "pems_fwy101_N673_gsp_curve.pkl",
                     673,   0.999),
    ("PeMS D4 L1",   STAGE2_L1  / "pems_d4_L1_N2291_greedy_curve.pkl",
                     STAGE2_L1  / "pems_d4_L1_N2291_gsp_curve.pkl",
                     2291,  1.000),
    ("PeMS L2",      STAGE2_L2  / "pems_l2_d4567_N5295_greedy_curve.pkl",
                     STAGE2_L2  / "pems_l2_d4567_N5295_gsp_curve.pkl",
                     5295,  1.000),
    ("TAMU load",    STAGE2     / "tamu_2016_N1125_greedy_curve.pkl",
                     STAGE2     / "tamu_2016_N1125_gsp_curve.pkl",
                     1125,  0.71),
    ("TAMU V 2k",    STAGE2     / "tamu_voltage_2016_N2000_greedy_curve.pkl",
                     STAGE2     / "tamu_voltage_2016_N2000_gsp_curve.pkl",
                     2000,  0.93),
    ("TAMU V 10k",   STAGE2_10K / "tamu_voltage_2016_N10000_greedy_curve.pkl",
                     STAGE2_10K / "tamu_voltage_2016_N10000_gsp_curve.pkl",
                     10000, 0.995),
]


def _read(pkl):
    if not pkl.exists():
        print(f"  missing: {pkl}")
        return None
    with open(pkl, "rb") as f: return pickle.load(f)


def _curve(d, algo):
    """Handle two schemas: nested results dict (greedy pkls) or flat (gsp pkls)."""
    if d is None: return None, None, None
    if "results" in d:
        inner = d["results"].get(algo)
        if inner is None: return None, None, None
        k = np.asarray(inner["k"]); r = np.asarray(inner["r2_unsel"])
        s = inner.get("r2_unsel_std", None)
        return k, r, (np.asarray(s) if s is not None else None)
    # Flat schema (gsp_curve): assume the algo matches and use top-level keys
    k = np.asarray(d.get("k_grid", []))
    r = np.asarray(d.get("r2_unsel", []))
    if k.size == 0 or r.size == 0: return None, None, None
    return k, r, None


def plot_one(ax, label, greedy_pkl, gsp_pkl, N, rho_eps20):
    d_g = _read(greedy_pkl); d_b = _read(gsp_pkl)
    ks_mi, rs_mi, _    = _curve(d_g, "mi_greedy")
    ks_rd, rs_rd, sd_rd = _curve(d_g, "random")
    ks_b,  rs_b,  _    = _curve(d_b, "gsp_qr_pivot")

    if ks_rd is not None and sd_rd is not None:
        ax.fill_between(ks_rd / N, rs_rd - 2*sd_rd, rs_rd + 2*sd_rd,
                         color="#888888", alpha=0.20, edgecolor="none")
    if ks_rd is not None:
        ax.plot(ks_rd / N, rs_rd, "--", color="#888888", lw=0.8, label="random")
    if ks_b is not None:
        ax.plot(ks_b / N, rs_b, "-s", color="#D55E00", ms=2.8, lw=0.9,
                label="gsp_qr_pivot")
    if ks_mi is not None:
        ax.plot(ks_mi / N, rs_mi, "-o", color="#0072B2", ms=3.0, lw=1.0,
                label="mi_greedy")

    # Stage 1 ceilings
    ax.axhline(0.95, ls=":", color="black", lw=0.4, alpha=0.45)
    ax.axhline(0.80, ls=":", color="black", lw=0.4, alpha=0.35)

    ax.set_xlim(0, 0.75); ax.set_ylim(-0.05, 1.06)
    ax.grid(alpha=0.22)
    ax.set_title(f"{label}   N={N}", fontsize=7.5, pad=1)


def main():
    fig = plt.figure(figsize=(7.08, 7.08), dpi=300)
    gs = gridspec.GridSpec(3, 3, figure=fig, hspace=0.35, wspace=0.18,
                            left=0.07, right=0.98, top=0.96, bottom=0.06)
    axes = [fig.add_subplot(gs[i // 3, i % 3]) for i in range(9)]
    for ax, sys_args in zip(axes, SYSTEMS):
        plot_one(ax, *sys_args)
    # Y labels on left column, x labels on bottom row
    for i, ax in enumerate(axes):
        if i % 3 == 0:
            ax.set_ylabel(r"$R^2_{\rm unsel}$", labelpad=1, fontsize=7.5)
        if i >= 6:
            ax.set_xlabel(r"retained fraction $k/N$", labelpad=1, fontsize=7.5)
    # Single legend at fig level
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, fontsize=7,
               bbox_to_anchor=(0.5, 1.00), frameon=False)

    pdf = OUT_DIR / "ED_Figure_2_per_system_curves.pdf"
    png = OUT_DIR / "ED_Figure_2_per_system_curves.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
