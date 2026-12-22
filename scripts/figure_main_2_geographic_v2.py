"""Figure 2 (main, NCOMMS-style) — Geographic deployment before and after key-sensor selection.

3-row × 2-column layout: each row is one representative system, the left
column shows all deployed sensors (raw distribution) and the right column
shows only the top-k key sensors selected by GSP-QR at ε=0.20, coloured
by greedy rank.  Side-by-side gives a direct visual sense of how much the
network can be compressed.

Rows (using the LARGEST available configuration for each system class):
  1. TAMU ACTIVSg10k  — synthetic WECC western US grid (N=10 000 buses, k=2 000)
  2. PeMS L2 (D4–D7)  — all California mainline freeways (N=5 295, k=1 059)
  3. EPA AQS PM2.5    — continental US 2024 (N=807, k=161)

Output: manuscript/main_figures/Figure_2_geographic.{pdf,png}
"""
from __future__ import annotations

import pickle
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize

from sensingcompress.data.loaders import load_tamu_bus_coords
from sensingcompress.selection import gsp_qr_pivot_select
from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
TAMU_AUX  = REPO_ROOT / "data" / "tamu" / "ACTIVSg10k.aux"
OUT_DIR   = REPO_ROOT / "manuscript" / "main_figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

K_FRAC = 0.20
DOT_GREY  = "#9a9a9a"
DOT_DARK  = "#4a4a4a"
LAND      = "#f4f1e8"
OCEAN     = "#cfe1ee"
EDGE      = "#5a5a5a"

plt.rcParams.update({
    "font.family": "Arial", "font.size": 7.5,
    "axes.labelsize": 8, "axes.titlesize": 9,
    "xtick.labelsize": 6.5, "ytick.labelsize": 6.5,
})


def select_topk(cache_path, k_frac=K_FRAC):
    """Run GSP-QR pivot on Pearson Laplacian top-k eigenvectors."""
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X = cache["X"]; W = cache["W_corr"]
    N = X.shape[1]
    k = max(1, int(round(N * k_frac)))
    L = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W, normalized=True)
    if N <= 2000:
        evals, U = np.linalg.eigh(L); order = np.argsort(evals)
        U_full = U[:, order]
    else:
        import scipy.sparse as sp; from scipy.sparse.linalg import eigsh
        evals, U = eigsh(sp.csr_matrix(L), k=k, which="SM")
        order = np.argsort(evals); U_full = U[:, order]
    S = gsp_qr_pivot_select(U_full[:, :k], k)
    return S, cache, k


def style_ax(ax, extent):
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND.with_scale("50m"), color=LAND, zorder=0)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), color=OCEAN, zorder=0)
    ax.add_feature(cfeature.STATES.with_scale("50m"),
                   edgecolor=EDGE, linewidth=0.4, zorder=1)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"),
                   edgecolor=EDGE, linewidth=0.5, zorder=1)
    gl = ax.gridlines(draw_labels=True, linewidth=0.25, color="grey",
                       alpha=0.35, linestyle="--")
    gl.top_labels = gl.right_labels = False
    gl.xlabel_style = {"size": 6}; gl.ylabel_style = {"size": 6}


def load_tamu_coords(cache):
    bus_ids = list(cache["coords"].index)
    aux = load_tamu_bus_coords(TAMU_AUX).reindex(bus_ids).dropna()
    bus_to_localpos = {b: i for i, b in enumerate(aux.index)}
    lats = aux["Latitude"].to_numpy(); lons = aux["Longitude"].to_numpy()
    return lats, lons, bus_ids, bus_to_localpos


def map_tamu(ax_all, ax_sel, fig, sel_cb_ax):
    S, cache, k = select_topk(CACHE_DIR / "tamu_voltage_2016_N10000.pkl")
    lats, lons, bus_ids, bus_to_localpos = load_tamu_coords(cache)
    sel_local = []
    for r, sidx in enumerate(S):
        b = bus_ids[sidx]
        if b in bus_to_localpos:
            sel_local.append((bus_to_localpos[b], r))
    # WECC western US footprint (ACTIVSg10k buses span CA -> WA -> MT)
    extent = [-126, -100, 31, 50]

    # Panel: ALL sensors
    style_ax(ax_all, extent)
    ax_all.scatter(lons, lats, s=10, c=DOT_DARK, alpha=0.7,
                    transform=ccrs.PlateCarree(), zorder=3, edgecolor="none",
                    rasterized=True)
    ax_all.set_title(f"All deployed buses  ($N={len(bus_ids)}$)",
                      fontsize=8.5, pad=2)

    # Panel: SELECTED only
    style_ax(ax_sel, extent)
    sel_idx = np.array([a for a, _ in sel_local], dtype=int)
    sel_rank = np.array([r for _, r in sel_local], dtype=int)
    sc = ax_sel.scatter(lons[sel_idx], lats[sel_idx], s=28,
                         c=sel_rank, cmap="viridis", norm=Normalize(0, k),
                         transform=ccrs.PlateCarree(), zorder=4,
                         edgecolor="white", linewidth=0.4)
    ax_sel.set_title(rf"Top-$k$ key buses  ($k={k}$,  $k/N = 0.20$)",
                      fontsize=8.5, pad=2)
    cb = fig.colorbar(sc, cax=sel_cb_ax)
    cb.set_label("greedy rank", fontsize=7); cb.ax.tick_params(labelsize=6)


def map_pems(ax_all, ax_sel, fig, sel_cb_ax):
    S, cache, k = select_topk(CACHE_DIR / "pems_l2_d4567_N5295.pkl")
    coords = cache["coords"]
    lats = coords["Latitude"].astype(float).to_numpy()
    lons = coords["Longitude"].astype(float).to_numpy()
    sel_mask = np.zeros(len(lats), dtype=bool)
    sel_rank = np.full(len(lats), -1, dtype=int)
    for r, s in enumerate(S):
        sel_mask[s] = True; sel_rank[s] = r
    pad = 0.25
    extent = [lons.min() - pad, lons.max() + pad,
              lats.min() - pad, lats.max() + pad]

    # Panel: ALL
    style_ax(ax_all, extent)
    ax_all.scatter(lons, lats, s=10, c=DOT_DARK, alpha=0.65,
                    transform=ccrs.PlateCarree(), zorder=3, edgecolor="none")
    for city, (lat, lon) in [("San Francisco", (37.7749, -122.4194)),
                              ("Los Angeles",   (34.0522, -118.2437)),
                              ("San Diego",     (32.7157, -117.1611))]:
        ax_all.plot(lon, lat, marker="*", color="#b00", markersize=8,
                     transform=ccrs.PlateCarree(), zorder=5)
        ax_all.text(lon + 0.06, lat + 0.05, city, fontsize=6.5, color="#600",
                     transform=ccrs.PlateCarree(), zorder=5,
                     bbox=dict(facecolor="white", alpha=0.7, edgecolor="none",
                                boxstyle="round,pad=0.2"))
    ax_all.set_title(f"All deployed detectors  ($N={len(lats)}$)",
                      fontsize=8.5, pad=2)

    # Panel: SELECTED
    style_ax(ax_sel, extent)
    sc = ax_sel.scatter(lons[sel_mask], lats[sel_mask], s=40,
                         c=sel_rank[sel_mask], cmap="viridis",
                         norm=Normalize(0, k), transform=ccrs.PlateCarree(),
                         zorder=4, edgecolor="white", linewidth=0.5)
    for city, (lat, lon) in [("San Francisco", (37.7749, -122.4194)),
                              ("Los Angeles",   (34.0522, -118.2437)),
                              ("San Diego",     (32.7157, -117.1611))]:
        ax_sel.plot(lon, lat, marker="*", color="#b00", markersize=8,
                     transform=ccrs.PlateCarree(), zorder=5)
    ax_sel.set_title(rf"Top-$k$ key detectors  ($k={k}$,  $k/N = 0.20$)",
                      fontsize=8.5, pad=2)
    cb = fig.colorbar(sc, cax=sel_cb_ax)
    cb.set_label("greedy rank", fontsize=7); cb.ax.tick_params(labelsize=6)


def map_epa(ax_all, ax_sel, fig, sel_cb_ax):
    S, cache, k = select_topk(CACHE_DIR / "epa_us_2024_N807.pkl")
    coords = cache["coords"]
    lats = coords["latitude"].astype(float).to_numpy()
    lons = coords["longitude"].astype(float).to_numpy()
    sel_mask = np.zeros(len(lats), dtype=bool)
    sel_rank = np.full(len(lats), -1, dtype=int)
    for r, s in enumerate(S):
        sel_mask[s] = True; sel_rank[s] = r
    extent = [-126, -66, 24, 50]

    style_ax(ax_all, extent)
    ax_all.scatter(lons, lats, s=6, c=DOT_DARK, alpha=0.55,
                    transform=ccrs.PlateCarree(), zorder=3, edgecolor="none",
                    rasterized=True)
    ax_all.set_title(f"All deployed monitors  ($N={len(lats)}$)",
                      fontsize=8.5, pad=2)

    style_ax(ax_sel, extent)
    sc = ax_sel.scatter(lons[sel_mask], lats[sel_mask], s=22,
                         c=sel_rank[sel_mask], cmap="viridis",
                         norm=Normalize(0, k), transform=ccrs.PlateCarree(),
                         zorder=4, edgecolor="white", linewidth=0.35)
    ax_sel.set_title(rf"Top-$k$ key monitors  ($k={k}$,  $k/N = 0.20$)",
                      fontsize=8.5, pad=2)
    cb = fig.colorbar(sc, cax=sel_cb_ax)
    cb.set_label("greedy rank", fontsize=7); cb.ax.tick_params(labelsize=6)


def main():
    fig = plt.figure(figsize=(11, 11))
    from matplotlib import gridspec
    proj = ccrs.PlateCarree()
    # 3 rows × 2 cols + thin colorbar column for right panel of each row
    gs = gridspec.GridSpec(3, 3, figure=fig,
                            width_ratios=[1, 1, 0.03], hspace=0.25, wspace=0.08,
                            left=0.05, right=0.94, top=0.95, bottom=0.04)

    ax_a1 = fig.add_subplot(gs[0, 0], projection=proj)
    ax_a2 = fig.add_subplot(gs[0, 1], projection=proj)
    cb_a  = fig.add_subplot(gs[0, 2])
    ax_b1 = fig.add_subplot(gs[1, 0], projection=proj)
    ax_b2 = fig.add_subplot(gs[1, 1], projection=proj)
    cb_b  = fig.add_subplot(gs[1, 2])
    ax_c1 = fig.add_subplot(gs[2, 0], projection=proj)
    ax_c2 = fig.add_subplot(gs[2, 1], projection=proj)
    cb_c  = fig.add_subplot(gs[2, 2])

    print("rendering TAMU ..."); map_tamu(ax_a1, ax_a2, fig, cb_a)
    print("rendering PeMS ..."); map_pems(ax_b1, ax_b2, fig, cb_b)
    print("rendering EPA  ..."); map_epa (ax_c1, ax_c2, fig, cb_c)

    # Row-level labels (system names) at left margin
    for ax, label in [(ax_a1, "a   TAMU ACTIVSg10k  ·  synthetic WECC western US grid"),
                       (ax_b1, "b   PeMS  D4–D7  ·  all California mainline freeways"),
                       (ax_c1, "c   EPA AQS PM$_{2.5}$  ·  continental US, 2024")]:
        ax.text(-0.08, 1.05, label, transform=ax.transAxes,
                 fontsize=10.5, fontweight="bold", ha="left", va="bottom")

    pdf = OUT_DIR / "Figure_2_geographic.pdf"
    png = OUT_DIR / "Figure_2_geographic.png"
    fig.savefig(pdf, dpi=200, bbox_inches="tight")
    fig.savefig(png, dpi=180, bbox_inches="tight")
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
