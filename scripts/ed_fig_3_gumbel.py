"""Extended Data Figure 3 — Plan A-Lite (Gumbel-Softmax) anti-optimisation.

Documents a preliminary Gumbel-Softmax differentiable selector built on the
same BLUE backbone as Plan B/C.  On most systems it matches mi_greedy within
2 pp, but on the BLUE-fragile TAMU voltage N=10 000 regime it produces
*anti-optimised* selections (50 pp below greedy at k/N=0.20).  This identifies
the same regime where Stage-1 multilayer rank and Stage-2 covariance rank
diverge as the one where end-to-end differentiable selection on a BLUE
backbone breaks down — motivating the MST-T companion paper's nonlinear
reconstruction backbone.

2 panels (double column, 180 x 105 mm):
  a  Bar comparison at k/N=0.20 across 9 systems: mi_greedy vs Gumbel vs random
  b  TAMU V 10k full R²(k/N) curve: highlight the 50 pp gap
"""
from __future__ import annotations
import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib import gridspec

REPO_ROOT = Path(__file__).resolve().parents[1]
PLAN_A      = REPO_ROOT / "figures" / "stage2_plan_a"
STAGE2      = REPO_ROOT / "figures" / "stage2"
STAGE2_L1   = REPO_ROOT / "figures" / "stage2_pems_l1" / "stage2"
STAGE2_L2   = REPO_ROOT / "figures" / "stage2_pems_l2"
STAGE2_10K  = REPO_ROOT / "figures" / "stage2_tamu_N10000" / "stage2"
OUT_DIR   = REPO_ROOT / "manuscript" / "extended_data"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.1,
})

# (label, baseline_pkl, gumbel_pkl, N)
SYSTEMS = [
    ("EPA CA",       STAGE2 / "epa_ca_2024_N103_greedy_curve.pkl",
                     PLAN_A / "epa_ca_2024_N103_gumbel_curve.pkl",          103),
    ("EPA US 2024",  STAGE2 / "epa_us_2024_N807_greedy_curve.pkl",
                     PLAN_A / "epa_us_2024_N807_gumbel_curve.pkl",          807),
    ("EPA US 18-24", STAGE2 / "epa_us_multiyear_N689_greedy_curve.pkl",
                     PLAN_A / "epa_us_multiyear_N689_gumbel_curve.pkl",     689),
    ("PeMS L0",      STAGE2 / "pems_fwy101_N673_greedy_curve.pkl",
                     PLAN_A / "pems_fwy101_N673_gumbel_curve.pkl",          673),
    ("PeMS D4 L1",   STAGE2_L1 / "pems_d4_L1_N2291_greedy_curve.pkl",
                     PLAN_A    / "pems_d4_L1_N2291_gumbel_curve.pkl",      2291),
    ("PeMS L2",      STAGE2_L2 / "pems_l2_d4567_N5295_greedy_curve.pkl",
                     PLAN_A    / "pems_l2_d4567_N5295_gumbel_curve.pkl",   5295),
    ("TAMU load",    STAGE2 / "tamu_2016_N1125_greedy_curve.pkl",
                     PLAN_A / "tamu_2016_N1125_gumbel_curve.pkl",          1125),
    ("TAMU V 2k",    STAGE2 / "tamu_voltage_2016_N2000_greedy_curve.pkl",
                     PLAN_A / "tamu_voltage_2016_N2000_gumbel_curve.pkl",  2000),
    ("TAMU V 10k",   STAGE2_10K / "tamu_voltage_2016_N10000_greedy_curve.pkl",
                     PLAN_A / "tamu_voltage_2016_N10000_gumbel_curve.pkl",10000),
]


def _read(pkl):
    with open(pkl, "rb") as f: return pickle.load(f)


def _curve(d, algo):
    inner = d["results"].get(algo)
    if inner is None: return None, None
    return np.asarray(inner["k"]), np.asarray(inner["r2_unsel"])


def panel_a_bars(ax):
    target = 0.20
    labels, mi_v, gu_v, rd_v = [], [], [], []
    for label, base_pkl, gum_pkl, N in SYSTEMS:
        if not base_pkl.exists() or not gum_pkl.exists():
            print(f"  missing: {label}")
            continue
        db = _read(base_pkl); dg = _read(gum_pkl)
        ks, rs = _curve(db, "mi_greedy")
        kr, rr = _curve(db, "random")
        kg, rg = _curve(dg, "gumbel")
        k_frac = ks / N
        idx_b = int(np.argmin(np.abs(k_frac - target)))
        kf_g  = kg / N
        idx_g = int(np.argmin(np.abs(kf_g - target)))
        labels.append(label)
        mi_v.append(float(rs[idx_b]))
        rd_v.append(float(rr[idx_b]))
        gu_v.append(float(rg[idx_g]))

    x = np.arange(len(labels))
    w = 0.26
    ax.bar(x - w, mi_v,  w, color="#0072B2", edgecolor="black", linewidth=0.4,
            label="mi_greedy (Plan C)")
    ax.bar(x,     gu_v,  w, color="#cc4c02", edgecolor="black", linewidth=0.4,
            label="Gumbel (Plan A-Lite)")
    ax.bar(x + w, rd_v,  w, color="#888888", edgecolor="black", linewidth=0.4,
            label="random")

    # Highlight anti-opt gap on TAMU V 10k
    idx_10k = labels.index("TAMU V 10k") if "TAMU V 10k" in labels else None
    if idx_10k is not None:
        gap = mi_v[idx_10k] - gu_v[idx_10k]
        y_top = max(mi_v[idx_10k], gu_v[idx_10k]) + 0.03
        ax.annotate(f"  −{gap*100:.0f} pp anti-opt", xy=(idx_10k, gu_v[idx_10k]),
                     xytext=(idx_10k - 0.2, mi_v[idx_10k] + 0.10),
                     arrowprops=dict(arrowstyle="->", lw=0.6, color="red"),
                     fontsize=6.5, color="red", fontweight="bold")

    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=18, ha="right", fontsize=6)
    ax.set_ylabel(r"$R^2_{\rm unsel}$ at $k/N=0.20$", labelpad=1)
    ax.set_ylim(0, 1.10)
    ax.axhline(0.95, ls=":", color="black", lw=0.5, alpha=0.5)
    ax.grid(alpha=0.25, axis="y")
    ax.legend(loc="lower right", fontsize=6, frameon=True, framealpha=0.9, ncol=3,
              handlelength=1.2, columnspacing=0.7)
    ax.set_title("a   Gumbel anti-optimisation isolated to TAMU V 10k",
                  fontsize=7.5, pad=2)


def panel_b_curve(ax):
    base_pkl = STAGE2_10K / "tamu_voltage_2016_N10000_greedy_curve.pkl"
    gum_pkl  = PLAN_A / "tamu_voltage_2016_N10000_gumbel_curve.pkl"
    db = _read(base_pkl); dg = _read(gum_pkl)
    ks, rs_mi = _curve(db, "mi_greedy")
    _, rs_en  = _curve(db, "entropy_greedy")
    _, rs_rd  = _curve(db, "random")
    kg, rg    = _curve(dg, "gumbel")
    N = 10000

    ax.plot(ks / N, rs_mi, "-o", color="#0072B2", lw=1.1, ms=3.5, label="mi_greedy")
    ax.plot(ks / N, rs_en, "-s", color="#56B4E9", lw=1.0, ms=3.0, label="entropy_greedy")
    ax.plot(kg / N, rg,    "-D", color="#cc4c02", lw=1.1, ms=3.5, label="Gumbel (Plan A-Lite)")
    ax.plot(ks / N, rs_rd, "--", color="#888888", lw=0.9, label="random")

    ax.axhline(0.95, ls=":", color="black", lw=0.5, alpha=0.5)
    ax.text(0.41, 0.96, "$R^2=0.95$", fontsize=5.5)

    # Annotate gap
    target = 0.20
    i_b = int(np.argmin(np.abs(ks/N - target)))
    i_g = int(np.argmin(np.abs(kg/N - target)))
    ax.annotate("", xy=(target, float(rg[i_g])), xytext=(target, float(rs_mi[i_b])),
                 arrowprops=dict(arrowstyle="<->", color="red", lw=0.8))
    ax.text(target + 0.012, (float(rg[i_g]) + float(rs_mi[i_b])) / 2,
             f"−{(float(rs_mi[i_b]) - float(rg[i_g]))*100:.0f} pp gap",
             fontsize=6.5, color="red", fontweight="bold", va="center")

    ax.set_xlim(0, 0.75); ax.set_ylim(0, 1.05)
    ax.set_xlabel(r"retained sensor fraction $k/N$", labelpad=1)
    ax.set_ylabel(r"$R^2_{\rm unsel}$", labelpad=1)
    ax.legend(loc="lower right", fontsize=6, frameon=True, framealpha=0.9)
    ax.grid(alpha=0.25)
    ax.set_title("b   TAMU V 10k: Gumbel under-performs random",
                  fontsize=7.5, pad=2)


def main():
    fig = plt.figure(figsize=(7.08, 3.3), dpi=300)
    gs = gridspec.GridSpec(1, 2, figure=fig, wspace=0.28, width_ratios=[1.4, 1.0],
                            left=0.06, right=0.98, top=0.92, bottom=0.18)
    ax_a = fig.add_subplot(gs[0, 0])
    ax_b = fig.add_subplot(gs[0, 1])
    panel_a_bars(ax_a)
    panel_b_curve(ax_b)

    pdf = OUT_DIR / "ED_Figure_3_gumbel_anti_opt.pdf"
    png = OUT_DIR / "ED_Figure_3_gumbel_anti_opt.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
