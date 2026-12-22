"""Per-system 4-panel characterization figures (one per validated system).

Generates 3 publication-quality "system passport" figures:
  figure_system_tamu.{pdf,png}   — TAMU ACTIVSg2000 N=2000 voltage
  figure_system_pems.{pdf,png}   — PeMS US-101 N=673 (Bay Area)
  figure_system_epa.{pdf,png}    — EPA AQS PM2.5 N=807 (continental US 2024)

Each figure has 4 panels:
  (a) Geographic map with all deployed sensors + Plan B GSP top-k highlighted
      (k corresponds to ε=0.20 R²≈0.96 retention).
  (b) Sample time-series: 8 representative sensors overlaid plus the median-
      variance one in bold; reveals the temporal richness driving the GSP
      signal.
  (c) Spectral structure: cumulative spectral energy of the empirical Σ
      eigenvalues (signal low-rank story) + an ε=0.05/0.10/0.20 ruler.
  (d) Reconstruction quality: R²-vs-k/N for Plan C MI-greedy, Plan B GSP,
      random baseline. Markers from Stage 2 summary CSV.

Run:
  uv run python scripts/figures_per_system.py
"""

from __future__ import annotations

import pickle
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from sensingcompress.data.loaders import load_tamu_bus_coords
from sensingcompress.selection import gsp_qr_pivot_select
from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
TAMU_AUX  = REPO_ROOT / "data" / "tamu" / "ACTIVSg2000.aux"
OUT_DIR   = REPO_ROOT / "figures"
SUMMARY   = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"

# Per-system styling + metadata
SYSTEMS = {
    "tamu": {
        "label":     "TAMU ACTIVSg2000 — synthetic Texas grid",
        "subtitle":  "N = 2,000 buses · voltage |V| · 1-hour resolution · 2016",
        "color":     "#5b78c2",
        "color_dim": "#2c3a6d",
        "cache":     "tamu_voltage_2016_N2000.pkl",
        "extent":    [-107, -93, 25.5, 36.7],
        "map_proj":  "PlateCarree",
        "stage2_key":("tamu", "voltage_pu", 2000),
        "k_frac":    0.20,
        "trace_unit":"voltage  (p.u.)",
        "out":       "figure_system_tamu",
    },
    "tamu_10k": {
        "label":     "TAMU ACTIVSg10k — synthetic WECC (Western Interconnection)",
        "subtitle":  "N = 10,000 buses · voltage |V| · 1-hour · 2016 · server-validated 2026-05",
        "color":     "#1a3a8c",
        "color_dim": "#0a1a4a",
        "cache":     "tamu_voltage_2016_N10000.pkl",
        "extent":    [-126, -103, 30, 50],   # WECC western US
        "map_proj":  "PlateCarree",
        "stage2_key":("tamu", "voltage_pu", 10000),
        "k_frac":    0.20,
        "trace_unit":"voltage  (p.u.)",
        "out":       "figure_system_tamu_10k",
    },
    "pems": {
        "label":     "PeMS US-101 (L0) — California Bay Area mainline",
        "subtitle":  "N = 673 loop detectors · US-101 only · flow @ 5-min · 7-day window",
        "color":     "#43d6c8",
        "color_dim": "#1f7c77",
        "cache":     "pems_fwy101_N673.pkl",
        "extent":    None,                       # auto from coords
        "map_proj":  "PlateCarree",
        "stage2_key":("pems", "-", 673),
        "k_frac":    0.20,
        "trace_unit":"flow  (centred log·veh/5min)",
        "out":       "figure_system_pems_L0",
    },
    "pems_l1": {
        "label":     "PeMS D4 (L1) — all California Bay Area mainline freeways",
        "subtitle":  "N = 2,291 loop detectors · 30 freeways (incl. I-80, US-101, I-680, I-880, ...) · flow @ 5-min",
        "color":     "#3261a8",
        "color_dim": "#1d3866",
        "cache":     "pems_d4_L1_N2291.pkl",
        "extent":    None,
        "map_proj":  "PlateCarree",
        "stage2_key":("pems", "d4_all_mainline_L1", 2291),
        "k_frac":    0.20,
        "trace_unit":"flow  (centred log·veh/5min)",
        "out":       "figure_system_pems_L1",
    },
    "pems_l2": {
        "label":     "PeMS D4-D7 (L2) — California west-coast corridor",
        "subtitle":  "N = 5,295 loop detectors · 4 districts (Bay Area, Central Coast, Central Valley, LA) · flow @ 5-min · server-validated 2026-05",
        "color":     "#313695",
        "color_dim": "#0e1f6b",
        "cache":     "pems_l2_d4567_N5295.pkl",
        "extent":    [-124.5, -114.0, 32.0, 42.5],   # statewide CA corridor
        "map_proj":  "PlateCarree",
        "stage2_key":("pems", "d4d5d6d7_mainline_L2", 5295),
        "k_frac":    0.20,
        "trace_unit":"flow  (centred log·veh/5min)",
        "out":       "figure_system_pems_L2",
    },
    "epa":  {
        "label":     "EPA AQS PM2.5 — continental US 2024",
        "subtitle":  "N = 807 active sites · 50 states + DC · 88101+88502 merged · daily mean",
        "color":     "#ff9758",
        "color_dim": "#a04a1c",
        "cache":     "epa_us_2024_N807.pkl",
        "extent":    [-126, -66, 24, 50],
        "map_proj":  "LambertConformal",
        "stage2_key":("epa", "us_all_states", 807),
        "k_frac":    0.20,
        "trace_unit":"PM2.5 anomaly  (μg/m³, centred)",
        "out":       "figure_system_epa",
    },
}


def _select_top_k(cache, k_frac: float):
    """Plan B GSP QR-pivot on Pearson Laplacian top-k eigenvectors."""
    X = cache["X"]
    W = cache["W_corr"]
    N = X.shape[1]
    k = max(1, int(round(N * k_frac)))
    L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W,
                        normalized=True)
    if N <= 2000:
        evals, U = np.linalg.eigh(L)
        order    = np.argsort(evals)
        U_full   = U[:, order]
    else:
        from scipy.sparse.linalg import eigsh
        import scipy.sparse as sp
        evals, U = eigsh(sp.csr_matrix(L), k=k, which="SM")
        order = np.argsort(evals); U_full = U[:, order]
    return gsp_qr_pivot_select(U_full[:, :k], k), k


def panel_a_map(ax, cache, sys_name, sys_info):
    """Geographic map with all sensors + top-k selection."""
    color, color_dim = sys_info["color"], sys_info["color_dim"]
    S, k = _select_top_k(cache, sys_info["k_frac"])

    # gather lat/lon
    if sys_name in ("tamu", "tamu_10k"):
        bus_ids = list(cache["coords"].index)
        # Pick the correct AUX (ACTIVSg2000 vs ACTIVSg10k) based on the case
        aux_path = (REPO_ROOT / "data" / "tamu" / "ACTIVSg10k.aux"
                    if sys_name == "tamu_10k"
                    else TAMU_AUX)
        aux = load_tamu_bus_coords(aux_path).reindex(bus_ids).dropna()
        lats = aux["Latitude"].to_numpy()
        lons = aux["Longitude"].to_numpy()
        bus_to_row = {b: i for i, b in enumerate(aux.index)}
        sel_rows = np.array([bus_to_row[bus_ids[s]] for s in S
                             if bus_ids[s] in bus_to_row], dtype=int)
    elif sys_name in ("pems", "pems_l1", "pems_l2"):
        coords = cache["coords"]
        lats = coords["Latitude"].astype(float).to_numpy()
        lons = coords["Longitude"].astype(float).to_numpy()
        sel_rows = np.asarray(S, dtype=int)
    else:  # epa
        coords = cache["coords"]
        lats = coords["latitude"].astype(float).to_numpy()
        lons = coords["longitude"].astype(float).to_numpy()
        sel_rows = np.asarray(S, dtype=int)

    extent = sys_info["extent"]
    if extent is None:
        pad = 0.25
        extent = [lons.min() - pad, lons.max() + pad,
                  lats.min() - pad, lats.max() + pad]
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND.with_scale("50m"), color="#f3f0e7", zorder=0)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), color="#cfe1ee", zorder=0)
    ax.add_feature(cfeature.STATES.with_scale("50m"),
                   edgecolor="#888", linewidth=0.4, zorder=1)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"),
                   edgecolor="#444", linewidth=0.4, zorder=1)
    ax.add_feature(cfeature.LAKES.with_scale("50m"),
                   facecolor="#cfe1ee", edgecolor="none", zorder=1)

    # All sensors (small grey)
    sel_mask = np.zeros(len(lats), dtype=bool)
    sel_mask[sel_rows] = True
    ax.scatter(lons[~sel_mask], lats[~sel_mask], s=6, c="#9aa3b3",
               alpha=0.55, transform=ccrs.PlateCarree(), zorder=2,
               edgecolor="none", rasterized=True)
    # Selected (system color, larger)
    ax.scatter(lons[sel_mask], lats[sel_mask], s=18, c=color, alpha=0.95,
               transform=ccrs.PlateCarree(), zorder=4,
               edgecolor="white", linewidth=0.4)
    ax.set_title(f"(a) deployed sensors — N={len(lats):,}, "
                 f"top-k = {k} highlighted (Plan B, $\\varepsilon$=0.20)",
                 fontsize=10, pad=4)


def panel_b_traces(ax, cache, sys_info):
    """Overlay 8 sample sensors + bold the median-variance one."""
    X = cache["X"]
    sigma = X.std(axis=0)
    order = np.argsort(sigma)
    medi  = order[len(order) // 2]
    background = order[len(order) // 4 : len(order) // 4 + 8]
    T = X.shape[0]
    stride = max(1, T // 280)
    for i in background:
        ax.plot(np.arange(T)[::stride], X[::stride, i],
                color="#9aa3b3", alpha=0.45, lw=0.7)
    ax.plot(np.arange(T)[::stride], X[::stride, medi],
            color=sys_info["color"], lw=1.6, label="median-σ sensor")
    ax.set_xlabel("time step", fontsize=9)
    ax.set_ylabel(sys_info["trace_unit"], fontsize=9)
    ax.set_title("(b) sample sensor traces (8 grey + 1 highlighted)",
                 fontsize=10, pad=4)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.3)
    ax.legend(loc="upper right", fontsize=8)
    for s in ("top", "right"): ax.spines[s].set_visible(False)


def panel_c_spectrum(ax, cache, sys_info):
    """Cumulative spectral energy + eps rulers."""
    X = cache["X"]
    Sigma = (X.T @ X) / max(X.shape[0] - 1, 1)
    evals = np.linalg.eigvalsh(Sigma)
    evals = np.maximum(evals[::-1], 0)
    cum = np.cumsum(evals) / evals.sum()
    N = X.shape[1]
    x = np.arange(len(cum)) / N
    ax.plot(x, cum, color=sys_info["color"], lw=1.8)
    ax.fill_between(x, cum, 0, color=sys_info["color"], alpha=0.18)
    for eps_val, lbl in [(0.05, r"$\varepsilon=0.05$"),
                         (0.10, r"$\varepsilon=0.10$"),
                         (0.20, r"$\varepsilon=0.20$")]:
        ax.axhline(1 - eps_val, color="grey", ls=":", lw=0.7, alpha=0.7)
        ax.text(0.55, 1 - eps_val + 0.005, lbl,
                fontsize=8, color="grey", va="bottom")
    # Mark the empirical effective bandwidth at eps=0.05
    r05 = int(np.searchsorted(cum, 0.95)) + 1
    ax.axvline(r05 / N, color=sys_info["color_dim"], ls="--", lw=0.8)
    ax.text(r05 / N + 0.01, 0.05,
            f"$r^*(0.05)={r05}$\n${r05/N:.2f}\\,N$",
            fontsize=8, color=sys_info["color_dim"])
    ax.set_xlim(0, min(0.7, max(x.max(), 0.5)))
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("$r/N$  (eigenmode fraction)", fontsize=9)
    ax.set_ylabel("cumulative spectral energy", fontsize=9)
    ax.set_title(r"(c) low-rank spectrum of the signal covariance",
                 fontsize=10, pad=4)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.3)
    for s in ("top", "right"): ax.spines[s].set_visible(False)


def panel_d_reconstruction(ax, cache, sys_info):
    """R² vs k/N for the three Stage-2 algorithms."""
    if not SUMMARY.exists():
        ax.text(0.5, 0.5, "stage2_summary.csv missing", ha="center",
                va="center", transform=ax.transAxes)
        return
    df = pd.read_csv(SUMMARY)
    sys, scope, N = sys_info["stage2_key"]
    sub = df[(df.system == sys) & (df.scope == scope) & (df.N == N)]
    if sub.empty:
        ax.text(0.5, 0.5, "no rows in summary", ha="center", va="center",
                transform=ax.transAxes)
        return
    cfg = [
        ("mi_greedy",      "Plan C  MI greedy",   sys_info["color"],     "o", "-"),
        ("gsp_qr_pivot",   "Plan B  GSP",          sys_info["color_dim"], "^", "-"),
        ("entropy_greedy", "entropy greedy",       "#666",                "s", "--"),
        ("random",         "random",               "#aaa",                "x", ":"),
    ]
    for alg, label, color, marker, ls in cfg:
        g = sub[sub.algorithm == alg].sort_values("k")
        if g.empty: continue
        ax.plot(g.k_frac, g.r2_unsel, ls=ls, color=color, marker=marker,
                lw=1.4, ms=5, label=label)
    ax.axhline(0.95, color="grey", ls=":", lw=0.7)
    ax.text(0.02, 0.95, "$R^2$=0.95", fontsize=8, color="grey",
            transform=ax.get_yaxis_transform(), va="bottom")
    ax.set_xlim(0, 0.55)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("$k/N$  (sensor retention)", fontsize=9)
    ax.set_ylabel(r"reconstruction $R^2$ on unselected nodes", fontsize=9)
    ax.set_title("(d) Plan B / C / random  reconstruction quality",
                 fontsize=10, pad=4)
    ax.tick_params(labelsize=8)
    ax.grid(alpha=0.3)
    ax.legend(loc="lower right", fontsize=8, ncol=1, frameon=False)
    for s in ("top", "right"): ax.spines[s].set_visible(False)


def make_one(sys_name: str, sys_info: dict) -> None:
    cache_path = CACHE_DIR / sys_info["cache"]
    if not cache_path.exists():
        print(f"  skip {sys_name}: cache missing")
        return
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)

    fig = plt.figure(figsize=(13.5, 9))

    # Title bar
    ax_t = fig.add_axes([0.04, 0.93, 0.92, 0.06], frameon=False)
    ax_t.axis("off")
    ax_t.text(0.0, 0.65, sys_info["label"],
              fontsize=15, fontweight="bold", color="#1f3b73",
              ha="left", va="center")
    ax_t.text(0.0, 0.20, sys_info["subtitle"],
              fontsize=10, style="italic", color="#4d4d4d",
              ha="left", va="center")

    # 2x2 subplots
    proj_name = sys_info["map_proj"]
    if proj_name == "LambertConformal":
        proj = ccrs.LambertConformal(central_longitude=-98, central_latitude=38)
    else:
        proj = ccrs.PlateCarree()
    ax_a = fig.add_subplot(2, 2, 1, projection=proj)
    ax_b = fig.add_subplot(2, 2, 2)
    ax_c = fig.add_subplot(2, 2, 3)
    ax_d = fig.add_subplot(2, 2, 4)

    panel_a_map(ax_a, cache, sys_name, sys_info)
    panel_b_traces(ax_b, cache, sys_info)
    panel_c_spectrum(ax_c, cache, sys_info)
    panel_d_reconstruction(ax_d, cache, sys_info)

    fig.tight_layout(rect=[0.03, 0.02, 0.97, 0.92], h_pad=2.0, w_pad=3.0)
    out_pdf = OUT_DIR / f"{sys_info['out']}.pdf"
    out_png = OUT_DIR / f"{sys_info['out']}.png"
    fig.savefig(out_pdf)
    fig.savefig(out_png, dpi=200)
    plt.close(fig)
    print(f"  saved: {out_pdf.name} (+ .png)")


def main() -> None:
    print("=== per-system 4-panel characterization figures ===")
    for sys_name, sys_info in SYSTEMS.items():
        print(f"\n[{sys_name}]")
        make_one(sys_name, sys_info)
    print("\nall done")


if __name__ == "__main__":
    main()
