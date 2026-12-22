"""Figure 1 — multilayer compressibility across infrastructure systems.

Originally framed as "Universal compressibility" per 立项书 §6.2 line 349.
The proposal hypothesised that all systems would follow a common scaling
law k* ~ N^alpha with alpha ~ 0.6.  Our 9-system measurement gave a
multilayer slope estimate alpha-hat = 0.25 with 95% bootstrap CI
[-0.61, 0.64] (cf. main text and Methods), too wide to claim a universal
scaling exponent.  We accordingly retreat from "universal" framing and
instead document the part the data DO support: a multilayer-versus-best-
single-layer gain that is strictly positive on all nine systems at
epsilon=0.05 (range +6 to +87.5 percentage points).

4-panel composite:
  (a) rho vs epsilon   — single-layer baseline + multilayer Theorem 1
                         winner per (system, N).
  (b) R^2 vs k/N       — Stage 2 covariance-MMSE reconstruction under
                         GSP-QR and MI-greedy.
  (c) k* vs N          — log-log of essential-sensor count from
                         multilayer r*(epsilon=0.05).  The proposal
                         expectation alpha ~ 0.6 is shown for comparison,
                         labelled as not replicated.
  (d) Delta-rho vs N   — multilayer-minus-single-layer gain at
                         epsilon=0.05; all nine points lie above zero.

All numerical inputs come from on-disk run logs and Stage-2 summary CSV.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
OUT_DIR   = REPO_ROOT / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# --- Stage 1 results: single-layer best vs multilayer best per (system, N, ε) ---
# Sourced from research_log/2026-04-28_phase3_milestone7_voltage_and_multiyear.md
# columns: name, N, T, single@(0.05,0.10,0.20,0.50), multi@(0.05,0.10,0.20,0.50)
STAGE1 = [
    # (label,            N,     T,    single ratios at eps,              multi ratios at eps)
    ("EPA CA",            103,   365,  (0.21, 0.38, 0.68, 0.96),   (0.27, 0.44, 0.67, 0.96)),
    ("EPA US 2024",       807,   366,  (0.17, 0.36, 0.61, 0.96),   (0.27, 0.45, 0.68, 0.96)),
    ("EPA US 18-24",      689,   2557, (0.21, 0.45, 0.80, 0.98),   (0.27, 0.56, 0.81, 0.98)),
    ("PeMS US-101 (L0)",  673,   2016, (0.62, 0.89, 0.999, 0.999), (0.73, 0.93, 0.999, 0.999)),
    ("PeMS D4 (L1)",      2291,  2016, (0.546,0.902,0.997, 1.000), (0.921,0.988, 1.000, 1.000)),
    ("PeMS D4-D7 (L2)",   5295,  2016, (0.537,0.838,0.999, 1.000), (0.973,0.996, 1.000, 1.000)),
    ("TAMU load",         1125,  2016, (0.14, 0.26, 0.52, 0.96),   (0.41, 0.52, 0.71, 0.98)),
    ("TAMU voltage 2k",   2000,  2016, (0.12, 0.23, 0.46, 1.00),   (0.69, 0.78, 0.93, 1.00)),
    ("TAMU voltage 10k",  10000, 2016, (0.064,0.128,0.258,0.65),   (0.939,0.958,0.995,1.000)),
]
EPS = (0.05, 0.10, 0.20, 0.50)

# Fixed colour per system family (shared across panels)
COLORS = {
    "EPA CA":            "#fdae61",
    "EPA US 2024":       "#f46d43",
    "EPA US 18-24":      "#a50026",
    "PeMS US-101 (L0)":  "#74add1",
    "PeMS D4 (L1)":      "#4575b4",
    "PeMS D4-D7 (L2)":   "#313695",
    "TAMU load":         "#abd9e9",
    "TAMU voltage 2k":   "#5b78c2",
    "TAMU voltage 10k":  "#1a3a8c",
}
MARKERS = {
    "EPA CA":            "o",
    "EPA US 2024":       "s",
    "EPA US 18-24":      "D",
    "PeMS US-101 (L0)":  "^",
    "PeMS D4 (L1)":      "p",
    "PeMS D4-D7 (L2)":   "h",
    "TAMU load":         "v",
    "TAMU voltage 2k":   "*",
    "TAMU voltage 10k":  "X",
}


def panel_a_compressibility(ax) -> None:
    """ρ vs ε; solid = multilayer, dashed = single-layer."""
    for label, N, T, sing, mult in STAGE1:
        c = COLORS[label]; m = MARKERS[label]
        ax.plot(EPS, mult, c + "" if False else "-", color=c, marker=m,
                ms=7, lw=1.6, label=f"{label} (N={N})")
        ax.plot(EPS, sing, color=c, marker=m, ms=4, lw=0.8, ls="--",
                alpha=0.55)
    ax.set_xscale("log")
    ax.set_xlabel(r"$\varepsilon$ (1 − R$^2$ tolerance)")
    ax.set_ylabel(r"compressibility $\rho = (N - r^*)/N$")
    ax.set_title("(a) compressibility curves")
    ax.set_ylim(-0.02, 1.05)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=7, ncol=2)
    ax.text(0.04, 0.97, "solid: multilayer Theorem 1'\ndashed: single-layer best",
            transform=ax.transAxes, fontsize=7, va="top",
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="grey"))


def panel_b_reconstruction(ax) -> None:
    """R² vs k/N, Plan B (GSP) and Plan C (MI greedy) for each system."""
    summary_csv = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"
    if not summary_csv.exists():
        ax.text(0.5, 0.5, "stage2_summary.csv missing", ha="center", va="center",
                transform=ax.transAxes)
        return
    df = pd.read_csv(summary_csv)
    name_map = {
        ("epa",  "-",                       103):    "EPA CA",
        ("epa",  "us_all_states",           807):    "EPA US 2024",
        ("epa",  "us_all_states_multiyear", 689):    "EPA US 18-24",
        ("pems", "-",                       673):    "PeMS US-101 (L0)",
        ("pems", "d4_all_mainline_L1",     2291):    "PeMS D4 (L1)",
        ("pems", "d4d5d6d7_mainline_L2",   5295):    "PeMS D4-D7 (L2)",
        ("tamu", "load_mw",                1125):    "TAMU load",
        ("tamu", "voltage_pu",             2000):    "TAMU voltage 2k",
        ("tamu", "voltage_pu",            10000):    "TAMU voltage 10k",
    }

    for (sys, scope, N), g in df.groupby(["system", "scope", "N"]):
        label = name_map.get((sys, scope, N))
        if label is None:
            continue
        c = COLORS[label]; m = MARKERS[label]
        # Plan C MI greedy (solid)
        gc = g[g.algorithm == "mi_greedy"].sort_values("k")
        ax.plot(gc.k_frac, gc.r2_unsel, "-", color=c, marker=m, ms=6, lw=1.2,
                label=f"{label} (N={N})")
        # Plan B GSP (dashed)
        gb = g[g.algorithm == "gsp_qr_pivot"].sort_values("k")
        if not gb.empty:
            ax.plot(gb.k_frac, gb.r2_unsel, "--", color=c, marker=m, ms=4,
                    lw=0.8, alpha=0.55)
    ax.axhline(0.95, color="k", ls=":", lw=0.7, alpha=0.5)
    ax.text(0.02, 0.95, r"$R^2$=0.95", transform=ax.transAxes, fontsize=7,
            va="bottom")
    ax.set_xlabel(r"sensor retention $k/N$")
    ax.set_ylabel(r"reconstruction $R^2$ on unselected nodes")
    ax.set_title("(b) reconstruction quality")
    ax.set_ylim(0.0, 1.05)
    ax.set_xlim(0.0, 0.55)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=7, ncol=2)
    ax.text(0.04, 0.05,
            "solid: Plan C (MI greedy)\ndashed: Plan B (GSP QR-pivot)",
            transform=ax.transAxes, fontsize=7, va="bottom",
            bbox=dict(facecolor="white", alpha=0.8, edgecolor="grey"))


def _power_fit(N_arr: np.ndarray, k_arr: np.ndarray) -> tuple[float, float]:
    """Fit log10 k = α log10 N + β; return (alpha, intercept_log10)."""
    log_N = np.log10(N_arr)
    log_k = np.log10(k_arr)
    A = np.vstack([log_N, np.ones_like(log_N)]).T
    coef, *_ = np.linalg.lstsq(A, log_k, rcond=None)
    return float(coef[0]), float(coef[1])


def panel_c_scaling(ax) -> None:
    """k* (essential sensors at ε=0.05) vs N, log-log with linear fit."""
    eps_idx = 0  # ε=0.05
    pts_multi = []
    pts_sing  = []
    for label, N, T, sing, mult in STAGE1:
        k_sing = N * (1 - sing[eps_idx])
        k_mult = N * (1 - mult[eps_idx])
        pts_sing.append((label, N, k_sing))
        pts_multi.append((label, N, k_mult))

    Ns = np.array([p[1] for p in pts_multi], dtype=float)
    ks_m = np.array([p[2] for p in pts_multi], dtype=float)
    ks_s = np.array([p[2] for p in pts_sing],  dtype=float)
    a_m, b_m = _power_fit(Ns, ks_m)
    a_s, b_s = _power_fit(Ns, ks_s)

    # data points
    for (label, N, k_m), (_, _, k_s) in zip(pts_multi, pts_sing):
        c = COLORS[label]; m = MARKERS[label]
        ax.scatter([N], [k_m], color=c, marker=m, s=80, zorder=3,
                   edgecolor="black", linewidth=0.5, label=label)
        ax.scatter([N], [k_s], color=c, marker=m, s=40, zorder=2,
                   facecolors="none", edgecolors=c, linewidth=1.2)
    # bootstrap CI on multilayer slope (n=9 systems, 5000 resamples)
    rng = np.random.default_rng(20260512)
    n_boot = 5000
    boot_alphas = np.empty(n_boot)
    log_N_all = np.log10(Ns)
    log_k_all = np.log10(ks_m)
    for b in range(n_boot):
        idx = rng.integers(0, len(Ns), size=len(Ns))
        if len(np.unique(idx)) < 2:
            boot_alphas[b] = np.nan
            continue
        A = np.vstack([log_N_all[idx], np.ones(len(idx))]).T
        coef, *_ = np.linalg.lstsq(A, log_k_all[idx], rcond=None)
        boot_alphas[b] = coef[0]
    ci_lo, ci_hi = np.nanpercentile(boot_alphas, [2.5, 97.5])

    # fit lines
    Ngrid = np.logspace(np.log10(Ns.min()) - 0.1, np.log10(Ns.max()) + 0.2, 100)
    ax.plot(Ngrid, 10**(a_m * np.log10(Ngrid) + b_m), "-", color="black",
            lw=1.4,
            label=fr"multilayer fit: $\hat\alpha = {a_m:.2f}$  CI $[{ci_lo:.2f},\,{ci_hi:.2f}]$")
    ax.plot(Ngrid, 10**(a_s * np.log10(Ngrid) + b_s), "--", color="grey",
            lw=1.0, label=fr"single-layer fit: $\hat\alpha = {a_s:.2f}$")
    # reference lines
    ax.plot(Ngrid, Ngrid, ":", color="red", lw=0.8, alpha=0.5,
            label=r"$k^* = N$ (no compression)")
    ax.plot(Ngrid, 10**(0.6 * np.log10(Ngrid) + 0.4), ":",
            color="green", lw=0.8, alpha=0.5,
            label=r"$N^{0.6}$ (proposal §4.2;  not replicated)")

    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel(r"network size $N$")
    ax.set_ylabel(r"essential sensors $k^*(\varepsilon=0.05)$")
    ax.set_title(r"(c) $k^* \sim N^{\hat\alpha}$  (CI brackets zero)")
    ax.grid(alpha=0.3, which="both")
    ax.legend(loc="lower right", fontsize=6, ncol=1)


def panel_d_gain(ax) -> None:
    """Multilayer-minus-single-layer gain at ε=0.05 vs N (semilog x)."""
    eps_idx = 0
    Ns, gains, labels = [], [], []
    for label, N, T, sing, mult in STAGE1:
        gain_pp = 100 * (mult[eps_idx] - sing[eps_idx])
        Ns.append(N); gains.append(gain_pp); labels.append(label)
    for label, N, gain in zip(labels, Ns, gains):
        c = COLORS[label]; m = MARKERS[label]
        ax.scatter([N], [gain], color=c, marker=m, s=120, zorder=3,
                   edgecolor="black", linewidth=0.5, label=label)
    ax.set_xscale("log")
    ax.set_xlabel(r"network size $N$")
    ax.set_ylabel(r"multilayer gain $\Delta\rho$ at $\varepsilon=0.05$  (pp)")
    ax.set_title("(d) Theorem 1' multilayer contribution")
    ax.grid(alpha=0.3)
    ax.axhline(0, color="black", lw=0.6, alpha=0.5)
    ax.legend(loc="upper left", fontsize=7)


def main() -> None:
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
    panel_a_compressibility(axes[0, 0])
    panel_b_reconstruction(axes[0, 1])
    panel_c_scaling(axes[1, 0])
    panel_d_gain(axes[1, 1])

    fig.suptitle(
        "Multilayer sensing compressibility across nine infrastructure systems",
        fontsize=12, y=0.995, fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    out_pdf = OUT_DIR / "figure1_universality.pdf"
    out_png = OUT_DIR / "figure1_universality.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    print(f"saved: {out_pdf}")
    print(f"saved: {out_png}")


if __name__ == "__main__":
    main()
