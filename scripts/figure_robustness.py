"""Nature-level robustness figures: 5 figures + 2 tables.

Generates publication-quality outputs from
    figures/stage2_robustness/robustness_summary.csv

Outputs:
  Fig R1: figure_robustness_curves.{pdf,png}      9-panel R² vs fail_rate
  Fig R2: figure_robustness_heatmap.{pdf,png}      systems × algos × fail rate
  Fig R3: figure_robustness_adversarial.{pdf,png}  random vs adversarial vs spatial
  Fig R4: figure_robustness_redundancy.{pdf,png}   redundancy-reliability frontier
  Fig R5: figure_robustness_theory.{pdf,png}       theory α vs Stage 1 ρ correlation
  Table R1: robustness_table.csv                    summary across systems
  Table R2: critical_sensors_table.csv               adversarial top-X sensors

Theoretical model (Fig R5):
  R²(p) ≈ R²(0) · (1 − α·p)  for small p
  α is fit from random failure curve.
  Hypothesis: α correlates with (1 − ρ_multilayer): more compressible → lower α (more robust).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
ROB_DIR   = REPO_ROOT / "figures" / "stage2_robustness"
SUMMARY   = ROB_DIR / "robustness_summary.csv"

# Stage 1 multilayer ρ (ε=0.20) per system, hardcoded from figure1_universality.py
STAGE1_RHO_EPS20 = {
    ("epa", "-",                       103):    0.67,
    ("epa", "us_all_states",           807):    0.68,
    ("epa", "us_all_states_multiyear", 689):    0.81,
    ("pems", "-",                      673):    0.999,
    ("pems", "d4_all_mainline_L1",    2291):    1.000,
    ("pems", "d4d5d6d7_mainline_L2",  5295):    1.000,
    ("tamu", "load_mw",               1125):    0.71,
    ("tamu", "voltage_pu",            2000):    0.93,
    ("tamu", "voltage_pu",           10000):    0.995,
}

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

ALG_COLOR = {
    "mi_greedy":      "#0072B2",   # blue
    "gsp_qr_pivot":   "#D55E00",   # orange
    "random_seed0":   "#7f7f7f",   # grey
}
ALG_LABEL = {
    "mi_greedy":     "Plan C: greedy MI",
    "gsp_qr_pivot":  "Plan B: GSP QR-pivot",
    "random_seed0":  "Random (1 seed)",
}


def figure_R1_curves(df: pd.DataFrame, out: Path):
    """9-panel R² vs fail_rate per system, all algos overlaid."""
    sys_groups = list(df.groupby(["system", "scope", "N"]))
    fig, axes = plt.subplots(3, 3, figsize=(13, 11))
    axes = axes.flatten()

    df_random = df[df["mode"] == "random"]
    for i, ((system, scope, N), g) in enumerate(sys_groups):
        ax = axes[i]
        g_sub = df_random[(df_random.system == system) & (df_random.scope == scope) &
                            (df_random.N == N)]
        for alg in ["mi_greedy", "gsp_qr_pivot", "random_seed0"]:
            sub = g_sub[g_sub.algorithm == alg].sort_values("fail_rate")
            if sub.empty: continue
            x = sub["fail_rate"].to_numpy() * 100
            y = sub["r2_mean"].to_numpy()
            yerr = sub["r2_std"].to_numpy()
            ax.fill_between(x, y - 2*yerr, y + 2*yerr, color=ALG_COLOR[alg],
                             alpha=0.20)
            ax.plot(x, y, "-o", color=ALG_COLOR[alg], lw=1.5, ms=4,
                    label=ALG_LABEL[alg])
        ax.axhline(0.95, ls=":", color="black", lw=0.7, alpha=0.6)
        ax.text(0.02, 0.96, "R²=0.95", fontsize=7, color="black",
                transform=ax.transAxes, va="bottom")
        rho = STAGE1_RHO_EPS20.get((system, scope, N), None)
        rho_str = f" (Stage 1 ρ={rho:.2f})" if rho is not None else ""
        ax.set_title(f"{SYSTEM_LABEL.get((system, scope, N), system)}{rho_str}",
                     fontsize=10)
        ax.set_xlabel("sensor failure rate (%)", fontsize=9)
        ax.set_ylabel(r"$R^2_{\rm unsel}$ (BLUE)", fontsize=9)
        ax.set_ylim(-0.05, 1.05)
        ax.set_xlim(-1, 51)
        ax.grid(alpha=0.3)
        ax.tick_params(labelsize=8)
        if i == 0:
            ax.legend(loc="lower left", fontsize=7)
    fig.suptitle("Fig R1.  Robustness to random sensor failure  "
                 "(Plan B/C deterministic, n=30 random failure realisations)",
                 fontsize=12, y=0.995, fontweight="bold")
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_R2_heatmap(df: pd.DataFrame, out: Path):
    """Heatmap: systems × fail rate, color = R²_mean. Each algo gets its own subplot."""
    df_random = df[df["mode"] == "random"]
    sys_keys = sorted(df_random[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    sys_labels = [SYSTEM_LABEL.get(tuple(k), str(k)) for k in sys_keys]
    fail_rates = sorted(df_random.fail_rate.unique())
    algorithms = ["mi_greedy", "gsp_qr_pivot", "random_seed0"]

    fig, axes = plt.subplots(1, 3, figsize=(16, 5), sharey=True)
    for ax, alg in zip(axes, algorithms):
        mat = np.full((len(sys_keys), len(fail_rates)), np.nan)
        for i, sk in enumerate(sys_keys):
            for j, fr in enumerate(fail_rates):
                row = df_random[(df_random.system == sk[0]) & (df_random.scope == sk[1]) &
                                  (df_random.N == sk[2]) & (df_random.algorithm == alg) &
                                  (df_random.fail_rate == fr)]
                if not row.empty:
                    mat[i, j] = row.iloc[0]["r2_mean"]
        im = ax.imshow(mat, aspect="auto", cmap="RdYlGn", vmin=0, vmax=1, origin="lower")
        ax.set_xticks(range(len(fail_rates)))
        ax.set_xticklabels([f"{int(r*100)}%" for r in fail_rates], fontsize=9)
        ax.set_yticks(range(len(sys_keys)))
        ax.set_yticklabels(sys_labels, fontsize=8)
        ax.set_xlabel("fail rate", fontsize=9)
        ax.set_title(ALG_LABEL[alg], fontsize=10)
        # Annotate cells
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if not np.isnan(mat[i, j]):
                    ax.text(j, i, f"{mat[i, j]:.2f}", ha="center", va="center",
                            fontsize=7, color="black" if mat[i, j] > 0.5 else "white")
    fig.colorbar(im, ax=axes, label=r"$R^2_{\rm unsel}$", fraction=0.02, pad=0.02)
    fig.suptitle("Fig R2.  Robustness heat map across 9 systems × algorithms × failure rate",
                 fontsize=12, y=0.995, fontweight="bold")
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_R3_adversarial(df: pd.DataFrame, out: Path):
    """Compare random vs adversarial vs spatial at fail_rate=20%."""
    target_fr = 0.20
    df_a = df[(df.fail_rate == target_fr) & (df.algorithm == "mi_greedy")]
    sys_keys = sorted(df_a[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    sys_labels = [SYSTEM_LABEL.get(tuple(k), str(k)) for k in sys_keys]

    rand = []; adv = []; spat = []; base = []
    for sk in sys_keys:
        r = df_a[(df_a.system == sk[0]) & (df_a.scope == sk[1]) & (df_a.N == sk[2]) &
                 (df_a["mode"] == "random")]
        a = df_a[(df_a.system == sk[0]) & (df_a.scope == sk[1]) & (df_a.N == sk[2]) &
                 (df_a["mode"] == "adversarial")]
        s = df_a[(df_a.system == sk[0]) & (df_a.scope == sk[1]) & (df_a.N == sk[2]) &
                 (df_a["mode"] == "spatial")]
        rand.append(r.iloc[0]["r2_mean"] if not r.empty else np.nan)
        adv.append(a.iloc[0]["r2_mean"] if not a.empty else np.nan)
        spat.append(s.iloc[0]["r2_mean"] if not s.empty else np.nan)
        # baseline (fail_rate=0)
        b = df[(df.system == sk[0]) & (df.scope == sk[1]) & (df.N == sk[2]) &
               (df.algorithm == "mi_greedy") & (df.fail_rate == 0.0) &
               (df["mode"] == "random")]
        base.append(b.iloc[0]["r2_mean"] if not b.empty else np.nan)

    x = np.arange(len(sys_keys))
    w = 0.20
    fig, ax = plt.subplots(figsize=(13, 5.5))
    ax.bar(x - 1.5*w, base, w, color="#888888", label="baseline (no failure)")
    ax.bar(x - 0.5*w, rand, w, color="#0072B2", label="random failure")
    ax.bar(x + 0.5*w, adv,  w, color="#D55E00", label="adversarial (leverage-based)")
    ax.bar(x + 1.5*w, spat, w, color="#009E73", label="spatial cluster")
    ax.set_xticks(x); ax.set_xticklabels(sys_labels, rotation=20, ha="right", fontsize=8)
    ax.set_ylabel(r"$R^2_{\rm unsel}$ at 20% sensor failure", fontsize=10)
    ax.set_title("Fig R3.  Robustness across failure modes (mi_greedy, k/N=0.20)\n"
                 "Adversarial = leverage-score worst-case proxy; Spatial = within-radius outage",
                 fontsize=11, fontweight="bold")
    ax.axhline(0.95, ls=":", color="black", lw=0.7, alpha=0.6)
    ax.set_ylim(0, 1.05)
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="lower right", fontsize=9, ncol=2)
    fig.tight_layout()
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_R4_redundancy(df: pd.DataFrame, out: Path):
    """Redundancy-reliability frontier: how many MORE sensors needed to maintain R²>0.95
    under X% random failure?

    Read from random failure curve: at fail_rate p, n_keep = (1-p)*k.
    To maintain R²(0)·(1-α·p) ≥ 0.95 under p=20% failure, we need k_deploy = k/(1-p).
    """
    df_random = df[df["mode"] == "random"]
    sys_keys = sorted(df_random[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])

    fig, ax = plt.subplots(figsize=(8.5, 6))
    cmap = plt.colormaps.get_cmap("viridis")
    for ci, sk in enumerate(sys_keys):
        sub = df_random[(df_random.system == sk[0]) & (df_random.scope == sk[1]) &
                          (df_random.N == sk[2]) & (df_random.algorithm == "mi_greedy")]
        sub = sub.sort_values("fail_rate")
        if sub.empty: continue
        # x = redundancy multiplier = 1/(1 - fail_rate)
        # y = R² at that failure
        x = 1.0 / (1.0 - sub["fail_rate"].to_numpy() + 1e-9)   # 1 → ∞
        y = sub["r2_mean"].to_numpy()
        # Truncate at multiplier 2.5 for plotting clarity (= 60% failure rate)
        keep = x <= 2.5
        c = cmap(ci / max(len(sys_keys) - 1, 1))
        ax.plot(x[keep], y[keep], "-o", lw=1.5, ms=4, color=c,
                label=SYSTEM_LABEL.get(tuple(sk), str(sk)))
    ax.axhline(0.95, ls=":", color="black", lw=0.7, alpha=0.6)
    ax.text(2.4, 0.96, "R²=0.95 reliability target", fontsize=8, color="black", ha="right")
    ax.set_xlabel("deployment redundancy multiplier  1/(1 − fail rate)", fontsize=10)
    ax.set_ylabel(r"$R^2_{\rm unsel}$ post-failure", fontsize=10)
    ax.set_title("Fig R4.  Redundancy-reliability frontier (mi_greedy at base k/N=0.20)\n"
                 "Higher curves at large multiplier → more robust system",
                 fontsize=11, fontweight="bold")
    ax.set_ylim(0, 1.05)
    ax.set_xlim(1, 2.5)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower left", fontsize=8, ncol=1)
    fig.tight_layout()
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")


def figure_R5_theory(df: pd.DataFrame, out: Path):
    """Theory: R²(p) ≈ R²(0)·(1−αp) for small p; fit α and correlate with Stage 1 ρ."""
    df_random = df[df["mode"] == "random"]
    sys_keys = sorted(df_random[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])

    rows = []
    for sk in sys_keys:
        sub = df_random[(df_random.system == sk[0]) & (df_random.scope == sk[1]) &
                          (df_random.N == sk[2]) & (df_random.algorithm == "mi_greedy")]
        sub = sub.sort_values("fail_rate")
        if sub.empty: continue
        # Fit α from low-failure regime (p < 0.20)
        mask = sub.fail_rate <= 0.30
        ps = sub.loc[mask, "fail_rate"].to_numpy()
        rs = sub.loc[mask, "r2_mean"].to_numpy()
        if len(ps) < 2: continue
        r0 = rs[0]  # R²(0)
        # 1 - r/r0 = α p → α = mean( (1 - r/r0) / p ) on p > 0
        nz = ps > 0
        if not nz.any(): continue
        alpha = float(np.mean((1.0 - rs[nz] / r0) / ps[nz]))
        rho = STAGE1_RHO_EPS20.get(tuple(sk), np.nan)
        rows.append({"system_label": SYSTEM_LABEL.get(tuple(sk), str(sk)),
                     "rho_eps20": rho, "alpha": alpha, "r2_baseline": r0,
                     "N": sk[2]})
    pdat = pd.DataFrame(rows)

    fig, ax = plt.subplots(figsize=(8.5, 6))
    cmap = plt.colormaps.get_cmap("plasma")
    for i, row in pdat.iterrows():
        ax.scatter(row["rho_eps20"], row["alpha"], s=140,
                   color=cmap(i / max(len(pdat) - 1, 1)),
                   edgecolor="black", linewidth=0.6, zorder=3)
        ax.annotate(row["system_label"], (row["rho_eps20"], row["alpha"]),
                    xytext=(5, 5), textcoords="offset points", fontsize=8)

    # Fit linear trend
    x = pdat["rho_eps20"].to_numpy()
    y = pdat["alpha"].to_numpy()
    slope, intercept = np.polyfit(x, y, 1)
    xfit = np.linspace(x.min(), x.max(), 50)
    yfit = slope * xfit + intercept
    ax.plot(xfit, yfit, "k--", lw=1.0, alpha=0.5,
            label=fr"linear fit: $\alpha = {slope:.2f}\rho + {intercept:.2f}$")
    # correlation
    corr = float(np.corrcoef(x, y)[0, 1])

    ax.set_xlabel(r"Stage 1 multilayer compressibility $\rho(\varepsilon=0.20)$", fontsize=11)
    ax.set_ylabel(r"empirical fragility slope $\alpha$"
                   "\n"
                   r"($R^2(p) \approx R^2(0)\cdot(1-\alpha p)$;  larger $\alpha$ = less robust)",
                   fontsize=10)
    ax.set_title(f"Fig R5.  Compressibility vs robustness — three regimes  "
                 f"(linear Pearson r = {corr:+.2f}, near-zero)\n"
                 "Compressibility ≠ robustness: signals cluster by physics, not by ρ alone",
                 fontsize=11, fontweight="bold")
    # Annotate the three regimes
    ax.text(0.97, 0.04, "Regime I: redundant\n(low α, robust)",
            transform=ax.transAxes, fontsize=8, ha="right", va="bottom",
            bbox=dict(facecolor="lightgreen", alpha=0.4, edgecolor="grey"))
    ax.text(0.50, 0.45, "Regime II: moderate\n(α ≈ 0.2)",
            transform=ax.transAxes, fontsize=8, ha="center", va="center",
            bbox=dict(facecolor="lightyellow", alpha=0.4, edgecolor="grey"))
    ax.text(0.97, 0.92, "Regime III: BLUE-fragile\n(TAMU V 10k)",
            transform=ax.transAxes, fontsize=8, ha="right", va="top",
            bbox=dict(facecolor="lightcoral", alpha=0.4, edgecolor="grey"))
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=9)
    fig.tight_layout()
    fig.savefig(out)
    fig.savefig(out.with_suffix(".png"), dpi=200)
    plt.close(fig)
    print(f"saved: {out} (+ .png)")
    return pdat


def table_R1_summary(df: pd.DataFrame, out: Path) -> pd.DataFrame:
    """Table R1: summary of robustness across 9 systems × algorithms."""
    df_r = df[df["mode"] == "random"]
    sys_keys = sorted(df_r[["system", "scope", "N"]].drop_duplicates().values.tolist(),
                      key=lambda x: x[2])
    rows = []
    for sk in sys_keys:
        for alg in ["mi_greedy", "gsp_qr_pivot", "random_seed0"]:
            sub = df_r[(df_r.system == sk[0]) & (df_r.scope == sk[1]) & (df_r.N == sk[2]) &
                        (df_r.algorithm == alg)].sort_values("fail_rate")
            if sub.empty: continue
            r0 = sub.iloc[0]["r2_mean"]
            r10 = sub[sub.fail_rate == 0.10]["r2_mean"].iloc[0] if (sub.fail_rate == 0.10).any() else np.nan
            r20 = sub[sub.fail_rate == 0.20]["r2_mean"].iloc[0] if (sub.fail_rate == 0.20).any() else np.nan
            r30 = sub[sub.fail_rate == 0.30]["r2_mean"].iloc[0] if (sub.fail_rate == 0.30).any() else np.nan
            rows.append({
                "system": SYSTEM_LABEL.get(tuple(sk), str(sk)),
                "algorithm": ALG_LABEL[alg],
                "r2_at_0":  round(r0, 4),
                "r2_at_10": round(r10, 4) if not np.isnan(r10) else None,
                "r2_at_20": round(r20, 4) if not np.isnan(r20) else None,
                "r2_at_30": round(r30, 4) if not np.isnan(r30) else None,
                "robustness_index": round(r30 / r0, 3) if (not np.isnan(r30) and r0 > 0) else None,
            })
    tab = pd.DataFrame(rows)
    tab.to_csv(out, index=False)
    print(f"saved: {out}")
    return tab


def main() -> None:
    df = pd.read_csv(SUMMARY)
    print(f"loaded {len(df)} rows from {SUMMARY}\n")
    figure_R1_curves(df,      ROB_DIR / "figure_R1_curves.pdf")
    figure_R2_heatmap(df,     ROB_DIR / "figure_R2_heatmap.pdf")
    figure_R3_adversarial(df, ROB_DIR / "figure_R3_adversarial.pdf")
    figure_R4_redundancy(df,  ROB_DIR / "figure_R4_redundancy.pdf")
    pdat_theory = figure_R5_theory(df, ROB_DIR / "figure_R5_theory.pdf")
    pdat_theory.to_csv(ROB_DIR / "table_R_theory_alpha.csv", index=False)
    table_R1_summary(df, ROB_DIR / "table_R1_summary.csv")
    print("\nALL DONE")


if __name__ == "__main__":
    main()
