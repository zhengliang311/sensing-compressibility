"""Figure 3 — geographic distribution of sensors and Plan B (GSP) selection.

Per 立项书 §6.2 line 353: "在地图上展示关键传感器的空间分布，揭示它们为何关键".

Three panels with native projections + Natural Earth basemap:
  (a) TAMU ACTIVSg2000 (Texas synthetic grid, N=2000 buses)
  (b) PeMS US-101 mainline detectors (San Francisco Bay Area, D4, N=673)
  (c) EPA AQS PM2.5 monitors (continental US 2024, N=807 sites)

Encoding:
  · pale-grey small dots — every deployed sensor (full N)
  · coloured larger circles — top-k selected by Plan B GSP at ε=0.20
    (k ≈ 0.20·N), colour = greedy rank (viridis: low rank = first picked).
  · system-specific basemap features (terrain shading, state outlines).
"""

from __future__ import annotations

import pickle
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import Normalize
from matplotlib.patches import Patch

from sensingcompress.data.loaders import load_tamu_bus_coords
from sensingcompress.selection import gsp_qr_pivot_select
from sensingcompress.theory.gsp import graph_laplacian

REPO_ROOT  = Path(__file__).resolve().parents[1]
CACHE_DIR  = REPO_ROOT / "data" / "path_b_cache"
TAMU_AUX   = REPO_ROOT / "data" / "tamu" / "ACTIVSg2000.aux"
# Figure 3 keeps the cleanest state-scale view (Texas N=2,000); the WECC-scale
# N=10,000 result is in figure_system_tamu_10k.{pdf,png} per-system passport.
OUT_DIR    = REPO_ROOT / "figures"
OUT_DIR.mkdir(parents=True, exist_ok=True)

K_FRAC_TARGET = 0.20

# Common cosmetic palette
DOT_GREY   = "#a8a8a8"
LAND_TONE  = "#f3f0e7"
OCEAN_TONE = "#cfe1ee"
EDGE_TONE  = "#5a5a5a"


def _select(cache_path: Path, k_frac: float = K_FRAC_TARGET):
    with open(cache_path, "rb") as f:
        cache = pickle.load(f)
    X    = cache["X"]
    W    = cache["W_corr"]
    N    = X.shape[1]
    k    = max(1, int(round(N * k_frac)))
    L    = graph_laplacian(W.toarray() if hasattr(W, "toarray") else W,
                           normalized=True)
    if N <= 2000:
        evals, U = np.linalg.eigh(L)
        order    = np.argsort(evals)
        U_full   = U[:, order]
    else:
        from scipy.sparse.linalg import eigsh
        import scipy.sparse as sp
        evals, U = eigsh(sp.csr_matrix(L), k=k, which="SM")
        order    = np.argsort(evals)
        U_full   = U[:, order]
    return gsp_qr_pivot_select(U_full[:, :k], k), cache, k


def _make_axes(ax, extent):
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND.with_scale("50m"), color=LAND_TONE, zorder=0)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), color=OCEAN_TONE, zorder=0)
    ax.add_feature(cfeature.STATES.with_scale("50m"),
                   edgecolor=EDGE_TONE, linewidth=0.5, zorder=1)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"),
                   edgecolor=EDGE_TONE, linewidth=0.6, zorder=1)
    ax.add_feature(cfeature.LAKES.with_scale("50m"),
                   facecolor=OCEAN_TONE, edgecolor="none", zorder=1)
    gl = ax.gridlines(draw_labels=True, linewidth=0.3, color="grey",
                      alpha=0.4, linestyle="--")
    gl.top_labels = gl.right_labels = False
    gl.xlabel_style = {"size": 7}
    gl.ylabel_style = {"size": 7}


def panel_tamu(ax, fig) -> None:
    cache_path = CACHE_DIR / "tamu_voltage_2016_N2000.pkl"
    S, cache, k = _select(cache_path)
    bus_ids = list(cache["coords"].index)
    aux     = load_tamu_bus_coords(TAMU_AUX).reindex(bus_ids).dropna()
    bus_to_localpos = {b: i for i, b in enumerate(aux.index)}
    lats = aux["Latitude"].to_numpy()
    lons = aux["Longitude"].to_numpy()
    sel_local: list[tuple[int, int]] = []
    for rank, sidx in enumerate(S):
        b = bus_ids[sidx]
        if b in bus_to_localpos:
            sel_local.append((bus_to_localpos[b], rank))

    _make_axes(ax, [-107, -93, 25.5, 36.7])
    ax.scatter(lons, lats, s=6, c=DOT_GREY, alpha=0.6,
               transform=ccrs.PlateCarree(), zorder=2,
               edgecolor="none", rasterized=True)
    sel_idx, sel_rank = zip(*sel_local) if sel_local else ([], [])
    sel_idx = np.array(sel_idx, dtype=int)
    sel_rank = np.array(sel_rank, dtype=int)
    sc = ax.scatter(lons[sel_idx], lats[sel_idx], s=22,
                    c=sel_rank, cmap="viridis",
                    norm=Normalize(0, k), transform=ccrs.PlateCarree(),
                    zorder=4, edgecolor="white", linewidth=0.4)
    cbar = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.04)
    cbar.set_label("greedy rank", fontsize=8)
    cbar.ax.tick_params(labelsize=7)
    ax.set_title(f"(a) TAMU ACTIVSg2000 — synthetic Texas grid\n"
                 f"N={len(bus_ids)} buses, k={k} selected (Plan B, ε=0.20)",
                 fontsize=9, pad=4)


def panel_pems(ax, fig) -> None:
    # Use L1 (D4 all 30 freeways' mainline N=2,291) — broader Bay Area
    # coverage than L0 US-101-only (N=673). For the L0 single-freeway view
    # see figure_system_pems_L0.{pdf,png}.
    cache_path = CACHE_DIR / "pems_d4_L1_N2291.pkl"
    S, cache, k = _select(cache_path)
    coords = cache["coords"]
    lats = coords["Latitude"].astype(float).to_numpy()
    lons = coords["Longitude"].astype(float).to_numpy()
    sel_mask = np.zeros(len(lats), dtype=bool)
    sel_rank = np.full(len(lats), -1, dtype=int)
    for r, s in enumerate(S):
        sel_mask[s] = True
        sel_rank[s] = r

    pad_lat, pad_lon = 0.25, 0.25
    extent = [lons.min() - pad_lon, lons.max() + pad_lon,
              lats.min() - pad_lat, lats.max() + pad_lat]
    _make_axes(ax, extent)
    ax.scatter(lons[~sel_mask], lats[~sel_mask], s=10, c=DOT_GREY, alpha=0.55,
               transform=ccrs.PlateCarree(), zorder=2, edgecolor="none")
    sc = ax.scatter(lons[sel_mask], lats[sel_mask], s=36,
                    c=sel_rank[sel_mask], cmap="viridis",
                    norm=Normalize(0, k), transform=ccrs.PlateCarree(),
                    zorder=4, edgecolor="white", linewidth=0.5)
    # annotate two anchor cities for context
    for city, (lat, lon) in [("San Francisco", (37.7749, -122.4194)),
                             ("San Jose",      (37.3382, -121.8863))]:
        ax.plot(lon, lat, marker="*", color="#b00", markersize=10,
                transform=ccrs.PlateCarree(), zorder=5)
        ax.text(lon + 0.05, lat + 0.05, city, fontsize=8, color="#600",
                transform=ccrs.PlateCarree(), zorder=5,
                bbox=dict(facecolor="white", alpha=0.7, edgecolor="none",
                          boxstyle="round,pad=0.2"))
    cbar = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.04)
    cbar.set_label("greedy rank", fontsize=8)
    cbar.ax.tick_params(labelsize=7)
    ax.set_title(f"(b) PeMS D4 (L1) — all Bay Area mainline freeways\n"
                 f"N={len(lats)} loop detectors over 30 fwys, k={k} selected (Plan B, ε=0.20)",
                 fontsize=9, pad=4)


def panel_epa(ax, fig) -> None:
    cache_path = CACHE_DIR / "epa_us_2024_N807.pkl"
    S, cache, k = _select(cache_path)
    coords = cache["coords"]
    lats = coords["latitude"].astype(float).to_numpy()
    lons = coords["longitude"].astype(float).to_numpy()
    sel_mask = np.zeros(len(lats), dtype=bool)
    sel_rank = np.full(len(lats), -1, dtype=int)
    for r, s in enumerate(S):
        sel_mask[s] = True
        sel_rank[s] = r

    _make_axes(ax, [-126, -66, 24, 50])
    ax.scatter(lons[~sel_mask], lats[~sel_mask], s=4, c=DOT_GREY, alpha=0.55,
               transform=ccrs.PlateCarree(), zorder=2, edgecolor="none",
               rasterized=True)
    sc = ax.scatter(lons[sel_mask], lats[sel_mask], s=18,
                    c=sel_rank[sel_mask], cmap="viridis",
                    norm=Normalize(0, k), transform=ccrs.PlateCarree(),
                    zorder=4, edgecolor="white", linewidth=0.3)
    cbar = fig.colorbar(sc, ax=ax, shrink=0.6, pad=0.04)
    cbar.set_label("greedy rank", fontsize=8)
    cbar.ax.tick_params(labelsize=7)
    ax.set_title(f"(c) EPA AQS PM2.5 — continental US 2024\n"
                 f"N={len(lats)} active sites, k={k} selected (Plan B, ε=0.20)",
                 fontsize=9, pad=4)


def main() -> None:
    fig = plt.figure(figsize=(15, 5.6))
    proj = ccrs.PlateCarree()
    ax_a = fig.add_subplot(1, 3, 1, projection=proj)
    ax_b = fig.add_subplot(1, 3, 2, projection=proj)
    ax_c = fig.add_subplot(1, 3, 3, projection=proj)
    panel_tamu(ax_a, fig)
    panel_pems(ax_b, fig)
    panel_epa (ax_c, fig)
    fig.suptitle(
        "Figure 3.  Geographic distribution of deployed sensors and Plan B (GSP) "
        "selected key sensors at $\\varepsilon=0.20$",
        fontsize=13, y=0.995, fontweight="bold",
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    pdf = OUT_DIR / "figure3_geographic.pdf"
    png = OUT_DIR / "figure3_geographic.png"
    fig.savefig(pdf)
    fig.savefig(png, dpi=220)
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
