"""Main Figure 6 (NCOMMS) — Economic and environmental impact.

Repurposes figure4_economics.py with NCOMMS-style polish. 4 panels:
  a  Annual O&M savings (USD M/yr) US vs Global per sensor class
  b  One-time capex avoidance
  c  Annual CO₂ reduction (kt/yr)
  d  Comparison: our central estimate vs proposal headline
"""

from __future__ import annotations
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np

from sensingcompress.economics import DEFAULT_UNIT_COSTS, aggregate_global_total

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = REPO_ROOT / "manuscript" / "main_figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 7, "ytick.labelsize": 7,
    "legend.fontsize": 6, "axes.linewidth": 0.7, "lines.linewidth": 1.1,
})

# Server-validated multilayer ρ at ε=0.20 (M19+M20+M21 values)
MEASURED_RHO = {
    "pmu":  0.995,
    "loop": 1.000,
    "aqs":  0.81,
}

PROPOSAL_USD = 47e9
PROPOSAL_CO2 = 12e6


def fmt_usd(x):
    if abs(x) >= 1e9: return f"${x/1e9:.1f}B"
    if abs(x) >= 1e6: return f"${x/1e6:.0f}M"
    if abs(x) >= 1e3: return f"${x/1e3:.0f}k"
    return f"${x:.0f}"


def fmt_co2(x):
    if abs(x) >= 1e6: return f"{x/1e6:.2f}Mt"
    if abs(x) >= 1e3: return f"{x/1e3:.1f}kt"
    return f"{x:.0f}t"


def panel_a_opex(ax, rollup):
    """US-only annual O&M savings.  Global figures intentionally omitted
    because global deployment inventories at the level of detail needed are
    not publicly available (see Methods)."""
    classes = list(MEASURED_RHO.keys())
    us = [e.annual_opex_savings_us for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    ax.bar(x, np.array(us)/1e6, w, color="#4575b4",
           edgecolor="black", linewidth=0.4)
    ax.set_xticks(x); ax.set_xticklabels(
        [DEFAULT_UNIT_COSTS[c].name for c in classes], fontsize=6.5, rotation=10)
    ax.set_ylabel("annual O&M savings\n(USD M / yr)", fontsize=7, labelpad=1)
    ax.grid(alpha=0.25, axis="y")
    for i, u in enumerate(us):
        ax.text(i, u/1e6, fmt_usd(u), ha="center", va="bottom", fontsize=6)


def panel_b_capex(ax, rollup):
    """US-only one-time capex avoidance."""
    classes = list(MEASURED_RHO.keys())
    us = [e.capex_savings_us_one_time for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    ax.bar(x, np.array(us)/1e6, w, color="#4575b4",
           edgecolor="black", linewidth=0.4)
    ax.set_xticks(x); ax.set_xticklabels(
        [DEFAULT_UNIT_COSTS[c].name for c in classes], fontsize=6.5, rotation=10)
    ax.set_ylabel("one-time capex avoided\n(USD M)", fontsize=7, labelpad=1)
    ax.grid(alpha=0.25, axis="y")
    for i, u in enumerate(us):
        ax.text(i, u/1e6, fmt_usd(u), ha="center", va="bottom", fontsize=6)


def panel_c_co2(ax, rollup):
    """US-only annual CO2-equivalent savings."""
    classes = list(MEASURED_RHO.keys())
    us = [e.co2_savings_us_per_year for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    ax.bar(x, us, w, color="#4575b4", edgecolor="black", linewidth=0.4)
    ax.set_xticks(x); ax.set_xticklabels(
        [DEFAULT_UNIT_COSTS[c].name for c in classes], fontsize=6.5, rotation=10)
    ax.set_ylabel(r"annual CO$_2$ reduction" "\n" r"(t / yr)", fontsize=7, labelpad=1)
    ax.grid(alpha=0.25, axis="y")
    for i, u in enumerate(us):
        ax.text(i, u, fmt_co2(u), ha="center", va="bottom", fontsize=6)


def panel_d_reduction(ax, rollup):
    """US-scale per-class compressibility-aware sensor reduction at eps=0.20."""
    classes = list(MEASURED_RHO.keys())
    # MEASURED_RHO holds the multilayer rho at eps=0.20 for each class
    pct = [100 * MEASURED_RHO[c] for c in classes]
    x = np.arange(len(classes))
    w = 0.55
    bars = ax.bar(x, pct, w, color="#4575b4", edgecolor="black", linewidth=0.4)
    for i, p in enumerate(pct):
        ax.text(i, p, f"{p:.0f}%", ha="center", va="bottom", fontsize=7, fontweight="bold")
    ax.set_xticks(x); ax.set_xticklabels(
        [DEFAULT_UNIT_COSTS[c].name for c in classes], fontsize=6.5, rotation=10)
    ax.set_ylabel(r"sensors removable at $\varepsilon = 0.20$" "\n" "(%)",
                  fontsize=7, labelpad=1)
    ax.set_ylim(0, 110)
    ax.grid(alpha=0.25, axis="y")


def main():
    rollup = aggregate_global_total(MEASURED_RHO)

    fig = plt.figure(figsize=(7.08, 4.6), dpi=300)
    from matplotlib import gridspec
    gs = gridspec.GridSpec(2, 2, figure=fig, hspace=0.40, wspace=0.30,
                            left=0.10, right=0.97, top=0.94, bottom=0.10)
    axes = [fig.add_subplot(gs[i // 2, i % 2]) for i in range(4)]
    panel_a_opex(axes[0], rollup)
    panel_b_capex(axes[1], rollup)
    panel_c_co2(axes[2], rollup)
    panel_d_reduction(axes[3], rollup)
    for ax, ltr in zip(axes, "abcd"):
        ax.text(-0.13, 1.05, ltr, transform=ax.transAxes,
                fontsize=10, fontweight="bold")

    pdf = OUT_DIR / "Figure_7_impact.pdf"
    png = OUT_DIR / "Figure_7_impact.png"
    fig.savefig(pdf, dpi=300, bbox_inches="tight")
    fig.savefig(png, dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
