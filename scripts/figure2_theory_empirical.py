"""Figure 2 — theoretical analysis vs empirical observation.

Per 立项书 §6.2 line 351 "Figure 2（理论解释）：理论预测与实验观测的吻合".

Three panels:
  (a) Cumulative spectral energy of each system's Pearson Laplacian — shows
      the low-rank structure that makes compressibility possible. The "elbow"
      at the eps thresholds (0.05, 0.10, 0.20) tells us the effective
      bandwidth r*(eps).
  (b) Theoretical effective bandwidth r*(eps) (from spectral cumulant) vs
      empirical "k needed for R^2 >= 1-eps" (from Stage 2 BLUE reconstruction).
      Diagonal: theory == empirical.
  (c) Multilayer vs single-layer compressibility ratio (rho) at eps=0.05,
      stacked side-by-side per system, with error bars from k_grid spacing.

Inputs:
  data/path_b_cache/*.pkl  (Stage 1 caches)
  figures/stage2/stage2_summary.csv  (Stage 2 R² vs k results)
"""

from __future__ import annotations

import pickle
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sensingcompress.theory.gsp import graph_laplacian
from sensingcompress.theory import spectral_energy_distribution

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
OUT_DIR   = REPO_ROOT / "figures"

# Systems to include + their colour key (matches Figure 1 STAGE1 ordering)
SYSTEMS = [
    ("EPA CA",            "epa_ca_2024_N103.pkl",         "#fdae61", "o"),
    ("EPA US 2024",       "epa_us_2024_N807.pkl",         "#f46d43", "s"),
    ("EPA US 18-24",      "epa_us_multiyear_N689.pkl",    "#a50026", "D"),
    ("PeMS US-101 (L0)",  "pems_fwy101_N673.pkl",         "#74add1", "^"),
    ("PeMS D4 (L1)",      "pems_d4_L1_N2291.pkl",         "#4575b4", "p"),
    ("PeMS D4-D7 (L2)",   "pems_l2_d4567_N5295.pkl",      "#313695", "h"),
    ("TAMU load",         "tamu_2016_N1125.pkl",          "#abd9e9", "v"),
    ("TAMU voltage 2k",   "tamu_voltage_2016_N2000.pkl",  "#5b78c2", "*"),
    ("TAMU voltage 10k",  "tamu_voltage_2016_N10000.pkl", "#1a3a8c", "X"),
]
EPS_TARGETS = (0.05, 0.10, 0.20)


def panel_a_spectrum(ax) -> None:
    """Cumulative spectral energy of single-layer (Pearson) Laplacian per system."""
    for label, fname, color, marker in SYSTEMS:
        cache_path = CACHE_DIR / fname
        if not cache_path.exists():
            continue
        with open(cache_path, "rb") as f:
            cache = pickle.load(f)
        X = cache["X"]
        N = X.shape[1]
        W = cache.get("W_corr")
        if W is None:
            continue
        L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W,
                            normalized=True)
        if N <= 2000:
            evals, U = np.linalg.eigh(L)
            order    = np.argsort(evals)
            U        = U[:, order]
        else:
            from scipy.sparse.linalg import eigsh
            import scipy.sparse as sp
            kreq = min(N - 1, 1500)
            evals, U = eigsh(sp.csr_matrix(L), k=kreq, which="SM")
            order    = np.argsort(evals)
            U        = U[:, order]
        # cumulative spectral energy of X projected onto U
        cum = spectral_energy_distribution(X.T, U)
        # cum[r] = fraction of energy captured by first r modes
        x = np.arange(len(cum)) / N           # k/N
        ax.plot(x, cum, "-", color=color, lw=1.4, label=f"{label} (N={N})")
    ax.axhline(1 - 0.05, color="grey", ls=":", lw=0.7, alpha=0.6)
    ax.axhline(1 - 0.10, color="grey", ls=":", lw=0.7, alpha=0.6)
    ax.axhline(1 - 0.20, color="grey", ls=":", lw=0.7, alpha=0.6)
    ax.text(0.02, 0.951, "ε=0.05", fontsize=7, color="grey")
    ax.text(0.02, 0.901, "ε=0.10", fontsize=7, color="grey")
    ax.text(0.02, 0.801, "ε=0.20", fontsize=7, color="grey")
    ax.set_xlabel("$r/N$ (eigenmode fraction)")
    ax.set_ylabel("cumulative spectral energy of $X$")
    ax.set_title("(a) low-rank structure of the signal spectrum")
    ax.set_xlim(0, 0.6)
    ax.set_ylim(0, 1.02)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=7)


def panel_b_theory_vs_empirical(ax) -> None:
    """Effective bandwidth r*(eps) (theory) vs empirical k for R^2>=1-eps (BLUE)."""
    summary = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"
    df = pd.read_csv(summary) if summary.exists() else None

    points = []   # (label, color, marker, k_theory, k_empirical, eps)
    for label, fname, color, marker in SYSTEMS:
        cache_path = CACHE_DIR / fname
        if not cache_path.exists():
            continue
        with open(cache_path, "rb") as f:
            cache = pickle.load(f)
        X = cache["X"]; N = X.shape[1]
        W = cache.get("W_corr")
        if W is None:
            continue
        L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W,
                            normalized=True)
        if N <= 2000:
            evals, U = np.linalg.eigh(L); order = np.argsort(evals); U = U[:, order]
        else:
            from scipy.sparse.linalg import eigsh
            import scipy.sparse as sp
            kreq = min(N - 1, 1500)
            evals, U = eigsh(sp.csr_matrix(L), k=kreq, which="SM")
            order = np.argsort(evals); U = U[:, order]
        cum = spectral_energy_distribution(X.T, U)

        # System scope mapping for stage2 lookup (now keyed on (system,scope,N)
        # to disambiguate PeMS L0 vs L1)
        sys_key = {
            "EPA CA":            ("epa",  "-",                       103),
            "EPA US 2024":       ("epa",  "us_all_states",           807),
            "EPA US 18-24":      ("epa",  "us_all_states_multiyear", 689),
            "PeMS US-101 (L0)":  ("pems", "-",                       673),
            "PeMS D4 (L1)":      ("pems", "d4_all_mainline_L1",     2291),
            "PeMS D4-D7 (L2)":   ("pems", "d4d5d6d7_mainline_L2",   5295),
            "TAMU load":         ("tamu", "load_mw",                1125),
            "TAMU voltage 2k":   ("tamu", "voltage_pu",             2000),
            "TAMU voltage 10k":  ("tamu", "voltage_pu",            10000),
        }.get(label)

        for eps in EPS_TARGETS:
            # theory: smallest r with cum[r] >= 1 - eps
            r_th = int(np.searchsorted(cum, 1 - eps) + 1)
            # empirical: smallest k in stage2_summary with mi_greedy R^2 >= 1 - eps
            if df is None or sys_key is None:
                continue
            sub = df[(df.system == sys_key[0]) & (df.scope == sys_key[1])
                     & (df.algorithm == "mi_greedy") & (df.N == sys_key[2])]
            if sub.empty:
                continue
            sub = sub.sort_values("k")
            ok = sub[sub.r2_unsel >= 1 - eps]
            k_emp = int(ok.iloc[0].k) if not ok.empty else int(sub.iloc[-1].k)
            points.append((label, color, marker, r_th, k_emp, eps))

    eps_to_alpha = {0.05: 1.0, 0.10: 0.65, 0.20: 0.35}
    for label, color, marker, kth, kem, eps in points:
        ax.scatter([kth], [kem], color=color, marker=marker, s=70,
                   edgecolor="black", linewidth=0.4,
                   alpha=eps_to_alpha[eps])
    # Diagonal
    if points:
        all_k = [p[3] for p in points] + [p[4] for p in points]
        m_min = max(1, min(all_k))
        m_max = max(all_k) * 1.1
        ax.plot([m_min, m_max], [m_min, m_max], "k--", lw=0.8, alpha=0.5,
                label="theory = empirical")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("theoretical $r^*(\\varepsilon)$  (spectral cumulant)")
    ax.set_ylabel("empirical $k$ achieving $R^2 \\geq 1-\\varepsilon$  (Plan C)")
    ax.set_title("(b) theory vs empirical: when do bounds match?")
    ax.grid(alpha=0.3, which="both")
    # legends: ε opacity + system markers
    legend_eps = [plt.scatter([], [], c="grey", marker="o", s=60,
                              alpha=eps_to_alpha[e], label=f"ε={e}")
                  for e in EPS_TARGETS]
    legend_sys = [plt.scatter([], [], color=c, marker=m, s=60,
                              edgecolor="black", linewidth=0.4, label=l)
                  for l, _, c, m in SYSTEMS]
    leg1 = ax.legend(handles=legend_eps, loc="upper left", fontsize=7,
                     title="precision")
    ax.add_artist(leg1)
    ax.legend(handles=legend_sys, loc="lower right", fontsize=6, ncol=2)


def panel_c_multilayer_gain(ax) -> None:
    """Multilayer ρ vs single-layer ρ at ε=0.05 (research log M7 numbers)."""
    # Hard-coded from research_log/2026-04-28_phase3_milestone7
    rows = [
        ("EPA CA",            103,   0.21, 0.27),
        ("EPA US 2024",       807,   0.17, 0.27),
        ("EPA US 18-24",      689,   0.21, 0.27),
        ("PeMS US-101 (L0)",  673,   0.62, 0.73),
        ("PeMS D4 (L1)",      2291,  0.546,0.921),
        ("PeMS D4-D7 (L2)",   5295,  0.537,0.973),
        ("TAMU load",         1125,  0.14, 0.41),
        ("TAMU voltage 2k",   2000,  0.12, 0.69),
        ("TAMU voltage 10k",  10000, 0.064,0.939),
    ]
    labels = [r[0] for r in rows]
    Ns     = [r[1] for r in rows]
    sing   = [r[2] for r in rows]
    mult   = [r[3] for r in rows]
    x = np.arange(len(rows))
    w = 0.4
    sys_colors = {l: c for l, _, c, _ in SYSTEMS}
    cs = [sys_colors[l] for l in labels]
    bs = ax.bar(x - w/2, sing, w, color=cs, alpha=0.45, label="single-layer best",
                edgecolor="black", linewidth=0.4)
    bm = ax.bar(x + w/2, mult, w, color=cs, alpha=0.95, label="multilayer Theorem 1'",
                edgecolor="black", linewidth=0.4)
    for xi, s, m in zip(x, sing, mult):
        ax.text(xi - w/2, s + 0.02, f"{int(s*100)}%", ha="center",
                fontsize=7, color="black")
        ax.text(xi + w/2, m + 0.02, f"{int(m*100)}%", ha="center",
                fontsize=7, color="black", fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{l}\nN={n}" for l, n in zip(labels, Ns)],
                       fontsize=7, rotation=10)
    ax.set_ylabel(r"compressibility $\rho$ at $\varepsilon=0.05$")
    ax.set_title("(c) multilayer Theorem 1' vs single-layer best")
    ax.set_ylim(0, 0.85)
    ax.grid(alpha=0.3, axis="y")
    ax.legend(loc="upper left", fontsize=8)


def main() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(15, 4.5))
    panel_a_spectrum(axes[0])
    panel_b_theory_vs_empirical(axes[1])
    panel_c_multilayer_gain(axes[2])
    fig.suptitle(
        "Spectral compressibility:  theoretical prediction vs empirical reconstruction",
        fontsize=12, y=0.995, fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    pdf = OUT_DIR / "figure2_theory_empirical.pdf"
    png = OUT_DIR / "figure2_theory_empirical.png"
    fig.savefig(pdf); fig.savefig(png, dpi=200)
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
