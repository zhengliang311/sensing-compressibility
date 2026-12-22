"""Figure 4 — economic and CO2 impact of sensing compressibility.

Per 立项书 §6.2 line 355 this is the impact-quantification panel.
We map measured multilayer compressibility ratios at epsilon=0.20 (which
in our Stage 2 analysis corresponds to R^2 ~ 0.96 reconstruction) to
USD / CO2 savings using documented per-sensor unit costs (see
sensingcompress.economics).

Scope choice (post-review): we report only the US-deployment scenario.
Global figures depend on infrastructure-count inventories that are not
publicly available at the level of detail needed, so we previously
showed global bars as a separate red track but those numbers were not
defensible.  This version is US-only.

Panels:
  (a) Annual O&M savings per class (USD M / yr)
  (b) One-time capex avoidance per class (USD M)
  (c) Annual CO2 reduction per class (t / yr)
  (d) Per-class percentage of sensors removable at epsilon=0.20
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from sensingcompress.economics import DEFAULT_UNIT_COSTS, aggregate_global_total

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR   = REPO_ROOT / "figures"

# Measured multilayer compressibility at eps=0.20 (research logs M7+M19+M20):
# We pair systems to sensor classes:
#   TAMU voltage N=10000 (PMU)      -> "pmu"     rho = 0.995  (M20 server-validated;
#                                                  N=2000 was 0.93, N=10000 jumped
#                                                  to 0.995 with full 4-layer subset)
#   PeMS D4 L1 (loop detector)      -> "loop"    rho = 1.000  (M19; L0 was 0.999)
#   EPA US 18-24 (PM2.5 monitor)    -> "aqs"     rho = 0.81
MEASURED_RHO = {
    "pmu":  0.995,
    "loop": 1.000,
    "aqs":  0.81,
}

# Proposal §1 line 43 reference numbers
PROPOSAL_USD_PER_YEAR = 47e9          # USD/yr
PROPOSAL_CO2_T_PER_YEAR = 12e6        # tonnes CO₂/yr


def fmt_usd(x: float) -> str:
    if abs(x) >= 1e9: return f"${x/1e9:.1f} B"
    if abs(x) >= 1e6: return f"${x/1e6:.1f} M"
    if abs(x) >= 1e3: return f"${x/1e3:.1f} k"
    return f"${x:.0f}"


def fmt_co2(x: float) -> str:
    if abs(x) >= 1e6: return f"{x/1e6:.2f} Mt"
    if abs(x) >= 1e3: return f"{x/1e3:.1f} kt"
    return f"{x:.0f} t"


def panel_a_opex(ax) -> None:
    """Annual US O&M savings (USD M / yr) per class."""
    rollup = aggregate_global_total(MEASURED_RHO)
    classes = list(MEASURED_RHO.keys())
    us  = [e.annual_opex_savings_us for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    bars = ax.bar(x, np.array(us)/1e6, w, color="#4575b4",
                  edgecolor="black", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels([DEFAULT_UNIT_COSTS[c].name for c in classes],
                       rotation=12, fontsize=8)
    ax.set_ylabel("annual O&M savings  (USD M / yr)")
    ax.set_title(r"(a) Annual O&M savings  (US scenario, $\varepsilon=0.20$)")
    for b, v in zip(bars, us):
        ax.text(b.get_x() + b.get_width()/2, v/1e6, fmt_usd(v),
                ha="center", va="bottom", fontsize=8)
    ax.grid(alpha=0.3, axis="y")


def panel_b_capex(ax) -> None:
    """One-time US capex avoidance per class."""
    rollup = aggregate_global_total(MEASURED_RHO)
    classes = list(MEASURED_RHO.keys())
    us  = [e.capex_savings_us_one_time for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    bars = ax.bar(x, np.array(us)/1e6, w, color="#4575b4",
                  edgecolor="black", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels([DEFAULT_UNIT_COSTS[c].name for c in classes],
                       rotation=12, fontsize=8)
    ax.set_ylabel("one-time capex avoided  (USD M)")
    ax.set_title("(b) One-time capex avoidance  (US scenario, next deployment cycle)")
    for b, v in zip(bars, us):
        ax.text(b.get_x() + b.get_width()/2, v/1e6, fmt_usd(v),
                ha="center", va="bottom", fontsize=8)
    ax.grid(alpha=0.3, axis="y")


def panel_c_co2(ax) -> None:
    """Annual US CO2 reduction (t / yr) per class."""
    rollup = aggregate_global_total(MEASURED_RHO)
    classes = list(MEASURED_RHO.keys())
    us  = [e.co2_savings_us_per_year for e in rollup["per_class"]]
    x = np.arange(len(classes))
    w = 0.55
    bars = ax.bar(x, us, w, color="#4575b4",
                  edgecolor="black", linewidth=0.5)
    ax.set_xticks(x)
    ax.set_xticklabels([DEFAULT_UNIT_COSTS[c].name for c in classes],
                       rotation=12, fontsize=8)
    ax.set_ylabel(r"annual CO$_2$ reduction  (t / yr)")
    ax.set_title(r"(c) CO$_2$ emissions avoided  (US, 10-yr deployment cycle)")
    for b, v in zip(bars, us):
        ax.text(b.get_x() + b.get_width()/2, v, fmt_co2(v),
                ha="center", va="bottom", fontsize=8)
    ax.grid(alpha=0.3, axis="y")


def panel_d_reduction(ax) -> None:
    """Per-class percentage of sensors removable at epsilon=0.20."""
    classes = list(MEASURED_RHO.keys())
    pct = [100 * MEASURED_RHO[c] for c in classes]
    x = np.arange(len(classes))
    w = 0.55
    bars = ax.bar(x, pct, w, color="#4575b4",
                  edgecolor="black", linewidth=0.5)
    for b, p in zip(bars, pct):
        ax.text(b.get_x() + b.get_width()/2, p,
                f"{p:.1f}%", ha="center", va="bottom",
                fontsize=9, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([DEFAULT_UNIT_COSTS[c].name for c in classes],
                       rotation=12, fontsize=8)
    ax.set_ylabel(r"sensors removable at $\varepsilon=0.20$  (%)")
    ax.set_title(r"(d) Compressibility ratio per class  (multilayer $\rho_\omega$)")
    ax.set_ylim(0, 110)
    ax.grid(alpha=0.3, axis="y")


def main() -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
    panel_a_opex(axes[0, 0])
    panel_b_capex(axes[0, 1])
    panel_c_co2(axes[1, 0])
    panel_d_reduction(axes[1, 1])
    fig.suptitle("Economic and CO$_2$ impact of sensing compressibility  (US scenario)",
                 fontsize=12, y=0.995, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])

    out_pdf = OUT_DIR / "figure4_economics.pdf"
    out_png = OUT_DIR / "figure4_economics.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    print(f"saved: {out_pdf}")
    print(f"saved: {out_png}")

    # Also dump a numeric summary table
    rollup = aggregate_global_total(MEASURED_RHO)
    print("\n=== per-class breakdown ===")
    for e in rollup["per_class"]:
        print(f"  {e.sensor_class:5s} (rho={e.rho:.3f}): "
              f"US opex {fmt_usd(e.annual_opex_savings_us):>10s}/yr  | "
              f"global opex {fmt_usd(e.annual_opex_savings_global):>10s}/yr  | "
              f"global CO2 {fmt_co2(e.co2_savings_global_per_year):>9s}/yr")
    t = rollup["totals"]
    print("\n=== aggregated totals ===")
    print(f"  US     annual O&M : {fmt_usd(t['opex_us']):>10s}")
    print(f"  Global annual O&M : {fmt_usd(t['opex_global']):>10s}")
    print(f"  US     one-capex  : {fmt_usd(t['capex_us']):>10s}")
    print(f"  Global one-capex  : {fmt_usd(t['capex_global']):>10s}")
    print(f"  US     CO2/yr     : {fmt_co2(t['co2_us']):>10s}")
    print(f"  Global CO2/yr     : {fmt_co2(t['co2_global']):>10s}")
    print(f"\n  vs proposal §1 line 43: USD {PROPOSAL_USD_PER_YEAR/1e9:.0f} B/yr, "
          f"{PROPOSAL_CO2_T_PER_YEAR/1e6:.0f} Mt CO2/yr")


if __name__ == "__main__":
    main()
