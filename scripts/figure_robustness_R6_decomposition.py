"""Fig R6: disentangle the empirical fragility α into Stage 1 budget-threshold
component and BLUE-pathology residual.

Per the user's audit: the empirical α from R²(p) ≈ R²(0)·(1−αp) conflates
three mechanisms — (i) Stage 1 r* threshold effect when k_remaining drops
below the spectral budget, (ii) BLUE basis-mismatch (the M22 32pp gap
amplifying under failure), (iii) intrinsic signal redundancy.

This script disentangles by computing:

  α_ceiling(system) = slope of  R²_ceiling(k_remaining/N)  with k from p∈{0..0.5}
                       where R²_ceiling(frac) is Stage 1 multilayer prediction
                       interpolated from ρ(ε) at ε∈{0.05, 0.10, 0.20, 0.50}

  α_actual(system)  = slope from empirical R²(p) curve  (already in robustness_summary.csv)

  α_residual = α_actual − α_ceiling
    > 0 → BLUE fragility BEYOND Stage 1 prediction (e.g. TAMU V 10k)
    ≈ 0 → fully explained by budget threshold (e.g. EPA × 3)
    < 0 → BLUE OUTPERFORMS Stage 1 (e.g. TAMU load — Σ captures more than multilayer L)

Output:
  figures/stage2_robustness/figure_R6_decomposition.{pdf,png}
  figures/stage2_robustness/table_R_decomposition.csv
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
ROB_DIR   = REPO_ROOT / "figures" / "stage2_robustness"
SUMMARY   = ROB_DIR / "robustness_summary.csv"

# Stage 1 multilayer ρ at ε=[0.05, 0.10, 0.20, 0.50] per system
# Sourced from scripts/figure1_universality.py STAGE1 list
STAGE1_RHO = {
    ("epa", "-",                       103):    (0.27, 0.44, 0.67, 0.96),
    ("epa", "us_all_states",           807):    (0.27, 0.45, 0.68, 0.96),
    ("epa", "us_all_states_multiyear", 689):    (0.27, 0.56, 0.81, 0.98),
    ("pems", "-",                      673):    (0.73, 0.93, 0.999, 0.999),
    ("pems", "d4_all_mainline_L1",    2291):    (0.921, 0.988, 1.000, 1.000),
    ("pems", "d4d5d6d7_mainline_L2",  5295):    (0.973, 0.996, 1.000, 1.000),
    ("tamu", "load_mw",               1125):    (0.41, 0.52, 0.71, 0.98),
    ("tamu", "voltage_pu",            2000):    (0.69, 0.78, 0.93, 1.00),
    ("tamu", "voltage_pu",           10000):    (0.939, 0.958, 0.995, 1.000),
}
EPS_GRID = (0.05, 0.10, 0.20, 0.50)

SYSTEM_LABEL = {
    ("epa", "-",                       103):   "EPA CA (103)",
    ("epa", "us_all_states",           807):   "EPA US 2024 (807)",
    ("epa", "us_all_states_multiyear", 689):   "EPA US 18-24 (689)",
    ("pems", "-",                      673):   "PeMS L0 (673)",
    ("pems", "d4_all_mainline_L1",    2291):   "PeMS L1 (2291)",
    ("pems", "d4d5d6d7_mainline_L2",  5295):   "PeMS L2 (5295)",
    ("tamu", "load_mw",               1125):   "TAMU load (1125)",
    ("tamu", "voltage_pu",            2000):   "TAMU V 2k",
    ("tamu", "voltage_pu",           10000):   "TAMU V 10k",
}


def stage1_ceiling(frac_remaining: float, rho_tuple: tuple) -> float:
    """Stage 1 multilayer R² ceiling given remaining sensor fraction.

    rho_tuple = (ρ at ε=0.05, ρ at 0.10, ρ at 0.20, ρ at 0.50).

    Logic: at sensor budget frac, the smallest achievable ε is the smallest ε
    such that (1 − ρ(ε))·N ≤ frac·N, i.e. ρ(ε) ≥ 1 − frac (sensors needed
    fraction = 1 − ρ ≤ frac). So given frac, find smallest ε s.t. ρ(ε) ≥ 1−frac.
    R²_ceiling = 1 − ε.

    Linear interpolation between the 4 data points; clamped to range.
    """
    target_rho = 1.0 - frac_remaining
    eps = np.array(EPS_GRID)
    rho = np.array(rho_tuple)
    # Stage 1 ρ is non-decreasing in ε; if target_rho ≤ ρ_05, ceiling is high
    if target_rho <= rho[0]:
        # Smallest ε in our grid is 0.05; extrapolate upward (higher R²)
        # Conservatively cap at R²=0.99 (we don't trust below ε=0.01)
        return min(0.99, 1.0 - 0.05)
    if target_rho >= rho[-1]:
        # frac too small; ceiling lower than (1 − 0.50) = 0.50
        return max(0.0, 1.0 - 0.50 - 0.10 * (target_rho - rho[-1]))
    # Binary-search interval
    for i in range(len(eps) - 1):
        if rho[i] <= target_rho <= rho[i+1]:
            t = (target_rho - rho[i]) / (rho[i+1] - rho[i] + 1e-12)
            eps_interp = eps[i] + t * (eps[i+1] - eps[i])
            return 1.0 - eps_interp
    return 0.0


def fit_alpha_from_curve(fail_rates: np.ndarray, r2: np.ndarray) -> float:
    """Fit α from R²(p) ≈ R²(0)·(1 − α·p) using points with p ≤ 0.30.

    Same protocol as Fig R5.
    """
    mask = fail_rates <= 0.30
    ps = fail_rates[mask]; rs = r2[mask]
    if len(ps) < 2 or rs[0] < 1e-6:
        return float("nan")
    nz = ps > 0
    if not nz.any(): return float("nan")
    return float(np.mean((1.0 - rs[nz] / rs[0]) / ps[nz]))


def main() -> None:
    df = pd.read_csv(SUMMARY)
    df_random = df[(df["mode"] == "random") & (df["algorithm"] == "mi_greedy")]

    rows = []
    sys_keys = sorted(df_random[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    for sk in sys_keys:
        sub = df_random[(df_random.system == sk[0]) & (df_random.scope == sk[1]) &
                          (df_random.N == sk[2])].sort_values("fail_rate")
        if sub.empty or tuple(sk) not in STAGE1_RHO:
            continue
        rho_tuple = STAGE1_RHO[tuple(sk)]
        N = sk[2]
        k_base = int(round(0.20 * N))
        ps = sub["fail_rate"].to_numpy()
        r2 = sub["r2_mean"].to_numpy()

        # Stage 1 ceiling at each fail rate
        ceilings = np.array([stage1_ceiling(((1.0 - p) * k_base) / N, rho_tuple)
                              for p in ps])

        # Fit α_actual and α_ceiling using same protocol (slope at p ≤ 0.30)
        a_actual = fit_alpha_from_curve(ps, r2)
        a_ceiling = fit_alpha_from_curve(ps, ceilings)
        a_residual = a_actual - a_ceiling

        # baseline gap = R²_actual(0) − R²_ceiling(0)
        baseline_gap = r2[0] - ceilings[0]

        rows.append({
            "system_label": SYSTEM_LABEL.get(tuple(sk), str(sk)),
            "N": N,
            "rho_eps20": rho_tuple[2],
            "alpha_actual": a_actual,
            "alpha_ceiling": a_ceiling,
            "alpha_residual": a_residual,
            "r2_actual_at_0": float(r2[0]),
            "r2_ceiling_at_0": float(ceilings[0]),
            "baseline_gap": baseline_gap,
            "r2_actual_at_50pct_fail": float(r2[-1]),
            "r2_ceiling_at_50pct_fail": float(ceilings[-1]),
        })
    pdat = pd.DataFrame(rows).sort_values("alpha_residual")
    pdat.to_csv(ROB_DIR / "table_R_decomposition.csv", index=False)
    print(f"\n{pdat.to_string(index=False)}\n")
    print(f"saved: {ROB_DIR/'table_R_decomposition.csv'}")

    # ------------------------------------------------------------------------
    # Figure: 2-panel
    #   Left: α decomposition bar chart per system (α_ceiling + α_residual stacked = α_actual)
    #   Right: R²_actual vs R²_ceiling at p ∈ {0, 0.5} (interaction plot)
    # ------------------------------------------------------------------------
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15.5, 6.5),
                                    gridspec_kw={"width_ratios": [1.4, 1.0]})

    # ---- Panel 1: α decomposition stacked bars ----
    x = np.arange(len(pdat))
    w = 0.7
    # α_ceiling (yellow) on bottom; α_residual (blue/red depending on sign)
    bar_ceiling = ax1.bar(x, pdat["alpha_ceiling"], w,
                           color="#f0c75e", edgecolor="black", linewidth=0.5,
                           label=r"$\alpha_{\rm ceiling}$  (Stage 1 budget threshold)")
    # Color residual: red if positive (BLUE pathology), blue if negative (BLUE > Stage 1)
    res = pdat["alpha_residual"].to_numpy()
    cols = ["#d62728" if r > 0 else "#1f77b4" for r in res]
    bar_residual = ax1.bar(x, res, w, bottom=pdat["alpha_ceiling"],
                            color=cols, edgecolor="black", linewidth=0.5)
    # Total α_actual marker
    ax1.scatter(x, pdat["alpha_actual"], marker="D", s=80,
                edgecolor="black", facecolor="white", zorder=5,
                label=r"$\alpha_{\rm actual}$  (empirical)")

    ax1.axhline(0, color="black", lw=0.6, alpha=0.6)
    ax1.set_xticks(x)
    ax1.set_xticklabels(pdat["system_label"], rotation=25, ha="right", fontsize=8)
    ax1.set_ylabel(r"fragility slope $\alpha$ in  $R^2(p) \approx R^2(0)(1-\alpha p)$",
                   fontsize=10)
    ax1.set_title("(a)  α decomposition  =  Stage 1 ceiling slope  +  BLUE residual",
                  fontsize=11, fontweight="bold")
    ax1.grid(alpha=0.3, axis="y")
    # Custom legend with explicit colors
    from matplotlib.patches import Patch
    legend_handles = [
        Patch(facecolor="#f0c75e", edgecolor="black",
              label=r"$\alpha_{\rm ceiling}$  (Stage 1 budget threshold)"),
        Patch(facecolor="#d62728", edgecolor="black",
              label=r"$\alpha_{\rm residual} > 0$  (BLUE pathology)"),
        Patch(facecolor="#1f77b4", edgecolor="black",
              label=r"$\alpha_{\rm residual} < 0$  (BLUE exceeds Stage 1)"),
        plt.Line2D([0], [0], marker="D", color="white", markerfacecolor="white",
                    markeredgecolor="black", markersize=8,
                    label=r"$\alpha_{\rm actual}$  (= ceiling + residual)"),
    ]
    ax1.legend(handles=legend_handles, loc="upper left", fontsize=8)

    # ---- Panel 2: actual R² vs ceiling at p=0 and p=0.5 ----
    # 2D scatter showing how each system's BLUE compares to Stage 1 ceiling
    # before and after failure
    cmap = plt.colormaps.get_cmap("tab10")
    for i, row in pdat.iterrows():
        c = cmap(i % 10)
        ax2.plot([row["r2_ceiling_at_0"], row["r2_ceiling_at_50pct_fail"]],
                 [row["r2_actual_at_0"], row["r2_actual_at_50pct_fail"]],
                 "-o", color=c, lw=1.5, ms=6, alpha=0.8,
                 label=row["system_label"])
        # Annotate endpoints
        ax2.annotate("0%", (row["r2_ceiling_at_0"], row["r2_actual_at_0"]),
                     xytext=(5, 5), textcoords="offset points", fontsize=6, color=c)
        ax2.annotate("50%", (row["r2_ceiling_at_50pct_fail"],
                              row["r2_actual_at_50pct_fail"]),
                     xytext=(5, -8), textcoords="offset points", fontsize=6, color=c)

    # Diagonal: actual = ceiling
    lim = (0.0, 1.05)
    ax2.plot(lim, lim, "k--", lw=0.7, alpha=0.5, label="actual = ceiling")
    ax2.set_xlim(*lim); ax2.set_ylim(*lim)
    ax2.set_xlabel(r"Stage 1 multilayer ceiling  $R^2_{\rm ceiling}(k_{\rm remaining}/N)$",
                   fontsize=10)
    ax2.set_ylabel(r"empirical  $R^2_{\rm actual}$  (BLUE)", fontsize=10)
    ax2.set_title("(b)  actual vs ceiling  —  arrows go from  p=0  to  p=0.5",
                  fontsize=11, fontweight="bold")
    ax2.grid(alpha=0.3)
    ax2.legend(loc="lower right", fontsize=7, ncol=1)

    fig.suptitle("Fig R6.  Disentangling the empirical fragility α  "
                 "(yellow = Stage 1 threshold expected; red = BLUE pathology; "
                 "blue = BLUE exceeds Stage 1)",
                 fontsize=11.5, y=0.997, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.96])
    out = ROB_DIR / "figure_R6_decomposition.pdf"
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


if __name__ == "__main__":
    main()
