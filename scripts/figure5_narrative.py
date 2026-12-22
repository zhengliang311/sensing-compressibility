"""Figure 5 — Nature-style graphical abstract (v4 hero-map design).

Replaces the v1/v2/v3 "3-column flowchart" layout with a single hero
visual: a dominant continental-US map carrying all three systems' sensors
in distinct colours, surrounded by floating data panels (real time-series,
real compressibility curves, real reconstruction plots, real economic
numbers). No "Step 1 / Step 2 / Step 3" boxes — the layout itself conveys
the narrative through spatial composition, the way real Nature/Science
cover figures do.

Composition (17 × 10 inches landscape):

  ┌──── Title banner ────────────────────────────────────────┐
  │  TR: TAMU sample trace (sparkline)        TR: ρ vs ε     │
  │  ML: PeMS sample trace                    MR: R² vs k/N  │
  │  BL: EPA  sample trace                                   │
  │  ─────────── HERO MAP (US) ──────────                    │
  │              with all 3 systems coloured                 │
  │                                                          │
  │  BL-inset: 5-layer schematic       BR-inset: $/CO₂ block │
  └─── Bottom: scaling-law equation + universality claim ────┘

Where TR=top-right etc. relative to the hero map.
"""

from __future__ import annotations

import pickle
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.patches import FancyBboxPatch

from sensingcompress.data.loaders import load_tamu_bus_coords

REPO_ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = REPO_ROOT / "data" / "path_b_cache"
TAMU_AUX  = REPO_ROOT / "data" / "tamu" / "ACTIVSg2000.aux"
OUT_DIR   = REPO_ROOT / "figures"
SUMMARY   = REPO_ROOT / "figures" / "stage2" / "stage2_summary.csv"

TONE_BG     = "#0a1525"        # deep navy canvas
TONE_PAPER  = "#162840"        # card background
TONE_PAPER2 = "#1d3050"        # slightly lighter for hover/insets
TONE_TITLE  = "#f0f4ff"        # near-white title text
TONE_GREY   = "#9aa9c0"        # soft muted text
TONE_BANNER = "#f6c25a"        # warm accent for impact banner
C_PMU       = "#7aa6ff"        # cooler / brighter than v4 for dark bg
C_LOOP      = "#43d6c8"        # cyan-teal so it pops vs blue PMU
C_AQS       = "#ff9758"        # bright warm orange


def card(fig, rect, fc=TONE_PAPER, ec="#3a4a66", lw=0.8, shadow=True):
    """Floating dark panel with soft glow border."""
    if shadow:
        # outer halo (glow effect)
        for offs, alpha in [(0.012, 0.10), (0.008, 0.18), (0.004, 0.30)]:
            ax_sh = fig.add_axes([rect[0]-offs, rect[1]-offs,
                                  rect[2]+2*offs, rect[3]+2*offs], frameon=False)
            ax_sh.set_xticks([]); ax_sh.set_yticks([])
            ax_sh.patch.set_alpha(0)
            sh = FancyBboxPatch((0, 0), 1, 1,
                                boxstyle="round,pad=0,rounding_size=0.05",
                                transform=ax_sh.transAxes,
                                facecolor="none", edgecolor=ec, alpha=alpha,
                                linewidth=0.8)
            ax_sh.add_patch(sh)
    ax = fig.add_axes(rect, frameon=False)
    ax.set_xticks([]); ax.set_yticks([])
    ax.patch.set_alpha(0)
    box = FancyBboxPatch((0, 0), 1, 1,
                        boxstyle="round,pad=0,rounding_size=0.05",
                        transform=ax.transAxes,
                        facecolor=fc, edgecolor=ec, linewidth=lw)
    ax.add_patch(box)
    return ax


def glow_scatter(ax, x, y, color, base_size=8, layers=4, alpha_outer=0.12,
                 core_alpha=0.85, transform=None, zorder=4):
    """Draw points with halo glow: stack of larger transparent circles + core."""
    if transform is None:
        transform = ax.transData
    sizes = [base_size * (1 + 1.4 * k) ** 2 for k in range(layers)]
    alphas = np.linspace(alpha_outer, 0.4, layers)[::-1]
    for s, a in zip(sizes[::-1], alphas):
        ax.scatter(x, y, s=s, color=color, alpha=a, edgecolor="none",
                   transform=transform, zorder=zorder, rasterized=True)
    # bright core
    ax.scatter(x, y, s=base_size, color="white", alpha=core_alpha,
               edgecolor="none", transform=transform,
               zorder=zorder + 1, rasterized=True)


def hero_map(fig, rect):
    """Big dark US map with luminous scatter — Nature-cover styling."""
    proj = ccrs.LambertConformal(central_longitude=-98, central_latitude=38)
    ax = fig.add_axes(rect, projection=proj, frameon=False)
    ax.set_extent([-126, -66, 23, 50], crs=ccrs.PlateCarree())
    # dark land + slightly luminous ocean
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), color="#070f1c", zorder=0)
    ax.add_feature(cfeature.LAND.with_scale("50m"),  color="#13243d", zorder=0)
    ax.add_feature(cfeature.LAKES.with_scale("50m"), facecolor="#0a1525",
                   edgecolor="none", zorder=1)
    ax.add_feature(cfeature.STATES.with_scale("50m"),
                   edgecolor="#3a5378", linewidth=0.45, zorder=2)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"),
                   edgecolor="#506784", linewidth=0.55, zorder=2)

    # PMU (TAMU N=10000 WECC scale)
    try:
        with open(CACHE_DIR / "tamu_voltage_2016_N10000.pkl", "rb") as f:
            cache = pickle.load(f)
        bus_ids = list(cache["coords"].index)
        # AUX coords for N=10000 are in ACTIVSg10k.aux (WECC western US)
        aux10k = REPO_ROOT / "data" / "tamu" / "ACTIVSg10k.aux"
        if aux10k.exists():
            aux = load_tamu_bus_coords(aux10k).reindex(bus_ids).dropna()
        else:
            aux = load_tamu_bus_coords(TAMU_AUX).reindex(bus_ids).dropna()
        glow_scatter(ax, aux["Longitude"].to_numpy(), aux["Latitude"].to_numpy(),
                     C_PMU, base_size=3, layers=3, alpha_outer=0.06,
                     transform=ccrs.PlateCarree(), zorder=6)
    except Exception:
        pass

    # Loop (PeMS L2: D4+D5+D6+D7 all mainline N=5,295 — the largest PeMS
    # configuration we have, spanning Bay Area + Central Coast + Central Valley
    # + Los Angeles.  Earlier versions used the smaller D4-only L1 cache;
    # we now show the full California coverage for visual scale.)
    try:
        with open(CACHE_DIR / "pems_l2_d4567_N5295.pkl", "rb") as f:
            cache = pickle.load(f)
        co = cache["coords"]
        glow_scatter(ax, co["Longitude"].astype(float).to_numpy(),
                     co["Latitude"].astype(float).to_numpy(),
                     C_LOOP, base_size=4, layers=3, alpha_outer=0.06,
                     transform=ccrs.PlateCarree(), zorder=7)
    except Exception:
        pass

    # AQS (EPA) — all US; lower core opacity so it doesn't overpower map
    try:
        with open(CACHE_DIR / "epa_us_2024_N807.pkl", "rb") as f:
            cache = pickle.load(f)
        co = cache["coords"]
        glow_scatter(ax, co["longitude"].astype(float).to_numpy(),
                     co["latitude"].astype(float).to_numpy(),
                     C_AQS, base_size=4, layers=2, alpha_outer=0.04,
                     core_alpha=0.5, transform=ccrs.PlateCarree(), zorder=4)
    except Exception:
        pass

    # Region annotations: labels placed OFF the data clusters (off-coast or
    # off-state) with explicit leader arrows pointing to each cluster's
    # centroid, so the labels don't visually obscure the glow_scatter dots.
    def _anno_with_leader(label_xy, target_xy, text, color):
        # Label box (off-cluster)
        ax.annotate(text,
                    xy=target_xy, xycoords=ccrs.PlateCarree()._as_mpl_transform(ax),
                    xytext=label_xy, textcoords=ccrs.PlateCarree()._as_mpl_transform(ax),
                    fontsize=10.5, fontweight="bold", color=color,
                    ha="center", va="center",
                    bbox=dict(facecolor="#0a1525", alpha=0.85, edgecolor=color,
                              boxstyle="round,pad=0.4", linewidth=1.4),
                    arrowprops=dict(arrowstyle="-|>", color=color, lw=1.2,
                                    shrinkA=4, shrinkB=2,
                                    connectionstyle="arc3,rad=0.18"))

    # TAMU (Texas) — label placed in Gulf of Mexico, leader to Texas cluster
    _anno_with_leader(label_xy=(-117.0, 47.0), target_xy=(-110.0, 41.0),
                      text="TAMU  ACTIVSg10k\n(WECC scale)", color=C_PMU)
    # PeMS (California D4-D7) — label placed over Pacific, leader to cluster
    _anno_with_leader(label_xy=(-128.0, 39.5), target_xy=(-120.0, 36.5),
                      text="PeMS  D4–D7\n(Bay Area + Central Coast\n+ Central Valley + LA)",
                      color=C_LOOP)
    # EPA (continental US PM2.5) — label placed off Atlantic, leader to East-coast cluster
    _anno_with_leader(label_xy=(-71.0, 31.0), target_xy=(-78.0, 36.0),
                      text="EPA AQS  PM2.5", color=C_AQS)

    # Compact dark legend
    handles = [
        mpatches.Patch(color=C_PMU,  label="PMU (N=10,000)"),
        mpatches.Patch(color=C_LOOP, label="loop detector (N=5,295)"),
        mpatches.Patch(color=C_AQS,  label="PM2.5 monitor (N=807)"),
    ]
    leg = ax.legend(handles=handles, loc="lower left", fontsize=9,
                    frameon=True, facecolor="#162840", edgecolor="#3a4a66",
                    labelcolor=TONE_TITLE,
                    title="deployed sensors  (combined N = 16,102)")
    leg.get_title().set_fontsize(9)
    leg.get_title().set_fontweight("bold")
    leg.get_title().set_color(TONE_TITLE)


def trace_card(fig, rect, fname, color, label_left, label_right):
    """Mini sparkline card — dark theme with luminous trace."""
    ax = card(fig, rect, fc=TONE_PAPER, ec=color, lw=1.2)
    ax.text(0.04, 0.78, label_left, fontsize=11.5, fontweight="bold",
            color=color, transform=ax.transAxes)
    ax.text(0.96, 0.78, label_right, fontsize=9, color=TONE_GREY,
            transform=ax.transAxes, ha="right")
    try:
        with open(CACHE_DIR / fname, "rb") as f:
            cache = pickle.load(f)
        X = cache["X"]
        sigma = X.std(axis=0)
        i = int(np.argsort(sigma)[len(sigma)//2])
        T = X.shape[0]; stride = max(1, T // 220)
        y = X[::stride, i]; x = np.arange(len(y))
        spx = rect[0] + 0.012
        spy = rect[1] + 0.005
        spw = rect[2] - 0.024
        sph = rect[3] * 0.55
        ax2 = fig.add_axes([spx, spy, spw, sph], frameon=False)
        ax2.set_facecolor(TONE_PAPER2)
        # glow stroke (3 wider semi-transparent lines)
        for lw, a in [(4.0, 0.10), (2.5, 0.18), (1.6, 0.35)]:
            ax2.plot(x, y, color=color, lw=lw, alpha=a)
        ax2.plot(x, y, color="white", lw=0.8, alpha=0.9)
        ax2.fill_between(x, y, y.min(), color=color, alpha=0.18)
        ax2.set_xticks([]); ax2.set_yticks([])
        for s in ax2.spines.values(): s.set_visible(False)
    except Exception:
        pass


def _style_dark_inset(inset):
    inset.set_facecolor(TONE_PAPER2)
    for s in inset.spines.values():
        s.set_color("#3a4a66")
    inset.tick_params(colors=TONE_GREY)
    inset.xaxis.label.set_color(TONE_GREY)
    inset.yaxis.label.set_color(TONE_GREY)


def rho_curve_card(fig, rect):
    ax = card(fig, rect, fc=TONE_PAPER, ec="#3a4a66", lw=0.8)
    rho_data = [
        ("PMU N=10,000",    C_PMU,  [0.064,0.128, 0.258, 0.65], [0.939, 0.958, 0.995, 1.000]),
        ("Loop N=5,295",    C_LOOP, [0.537,0.838, 0.999, 1.000],[0.973, 0.996, 1.000, 1.000]),
        ("AQS N=807",       C_AQS,  [0.17, 0.36,  0.61,  0.96], [0.27,  0.45,  0.68,  0.96]),
    ]
    eps = [0.05, 0.10, 0.20, 0.50]
    ax.text(0.5, 0.93, "compressibility  $\\rho(\\varepsilon)$",
            fontsize=11.5, fontweight="bold", color=TONE_TITLE,
            ha="center", transform=ax.transAxes)
    ax.text(0.5, 0.85, "multilayer (solid) · single-layer (dashed)",
            fontsize=9, color=TONE_GREY, ha="center", transform=ax.transAxes,
            style="italic")
    inset = fig.add_axes([rect[0] + 0.022, rect[1] + 0.020,
                          rect[2] - 0.045, rect[3] * 0.69], frameon=True)
    _style_dark_inset(inset)
    for label, c, sing, mult in rho_data:
        inset.plot(eps, mult, "-",  color=c, marker="o", lw=1.5, ms=4, label=label)
        inset.plot(eps, sing, "--", color=c, lw=0.8, alpha=0.5)
    inset.set_xscale("log"); inset.set_ylim(0, 1.05)
    inset.set_xlabel(r"$\varepsilon$", fontsize=8)
    inset.set_ylabel(r"$\rho$", fontsize=9)
    inset.tick_params(labelsize=7)
    inset.grid(alpha=0.20, color="#3a4a66")
    leg = inset.legend(loc="lower right", fontsize=6.5, frameon=True,
                       facecolor=TONE_PAPER, edgecolor="#3a4a66",
                       labelcolor=TONE_TITLE)


def r2_curve_card(fig, rect):
    ax = card(fig, rect, fc=TONE_PAPER, ec="#3a4a66", lw=0.8)
    ax.text(0.5, 0.93, "reconstruction  $R^2$ vs  $k/N$",
            fontsize=11.5, fontweight="bold", color=TONE_TITLE,
            ha="center", transform=ax.transAxes)
    ax.text(0.5, 0.85, "Plan C MI-greedy  (BLUE on unselected)",
            fontsize=9, color=TONE_GREY, ha="center", transform=ax.transAxes,
            style="italic")
    inset = fig.add_axes([rect[0] + 0.022, rect[1] + 0.020,
                          rect[2] - 0.045, rect[3] * 0.69], frameon=True)
    _style_dark_inset(inset)
    if SUMMARY.exists():
        df = pd.read_csv(SUMMARY)
        cfg = [
            ("tamu","voltage_pu",         10000, "PMU N=10,000", C_PMU,  "X"),
            ("pems","d4d5d6d7_mainline_L2", 5295, "Loop N=5,295", C_LOOP, "^"),
            ("epa", "us_all_states",       807,  "AQS N=807",    C_AQS,  "s"),
        ]
        for sys, scope, N, label, color, marker in cfg:
            sub = df[(df.system==sys) & (df.scope==scope) & (df.N==N) &
                     (df.algorithm=="mi_greedy")].sort_values("k")
            if not sub.empty:
                inset.plot(sub.k_frac, sub.r2_unsel, "-", color=color,
                           marker=marker, lw=1.4, ms=4, label=label)
    inset.axhline(0.95, color="#9aa9c0", lw=0.6, ls=":")
    inset.set_xlim(0, 0.55); inset.set_ylim(0, 1.05)
    inset.set_xlabel("$k / N$", fontsize=8)
    inset.set_ylabel("$R^2$", fontsize=9)
    inset.tick_params(labelsize=7)
    inset.grid(alpha=0.20, color="#3a4a66")
    inset.legend(loc="lower right", fontsize=6.5, frameon=True,
                 facecolor=TONE_PAPER, edgecolor="#3a4a66",
                 labelcolor=TONE_TITLE)


def method_schematic_card(fig, rect):
    """Isometric multilayer stack — De Domenico-style.

    Three semi-transparent planes (one per system) tilted in 2.5D, with the
    actual sensor positions drawn on each plane and vertical 'coupling
    ribbons' linking same-region nodes across layers (the ω·C of Theorem 1').
    """
    ax = card(fig, rect, fc=TONE_PAPER, ec="#3a6f55", lw=1.0)
    ax.text(0.03, 0.93, "multilayer Laplacian  𝓛 = block-diag(L₁,…,L₅) + ω C",
            fontsize=12, fontweight="bold", color="#5fd6a0",
            transform=ax.transAxes)
    ax.text(0.03, 0.85,
            "isometric stack of 5 graph layers · spectral decomposition  U Λ Uᵀ → r*(ε)",
            fontsize=9, color=TONE_GREY, transform=ax.transAxes,
            style="italic")

    # ----- isometric 5-slab stack on the left half -----
    base_x = 0.04
    base_y = 0.10
    plane_w = 0.50
    plane_h = 0.10
    skew    = 0.16
    spacing = 0.115
    rng     = np.random.default_rng(11)

    # Use 5 layers (matching the proposal's prescription) with descriptive labels
    layer_specs = [
        ("L1 physical",   "#7aa6ff",  18),
        ("L2 Pearson",    "#43d6c8",  18),
        ("L3 MI",         "#ffd166",  18),
        ("L4 Granger",    "#ff9758",  18),
        ("L5 temporal",   "#ec5b8a",  18),
    ]
    # cache positions to draw cross-layer ribbons later
    layer_node_xy = []
    for k, (label, color, n_pts) in enumerate(layer_specs):
        xs = base_x
        ys = base_y + k * spacing
        verts = np.array([
            [xs,                  ys],
            [xs + plane_w,        ys + 0.012],
            [xs + plane_w + skew, ys + plane_h],
            [xs + skew,           ys + plane_h - 0.012],
        ])
        # plane (semi-transparent)
        plane = mpatches.Polygon(verts, facecolor=color, edgecolor="white",
                                 lw=0.4, alpha=0.18,
                                 transform=ax.transAxes, zorder=2)
        ax.add_patch(plane)
        plane_edge = mpatches.Polygon(verts, facecolor="none",
                                      edgecolor=color, lw=0.7, alpha=0.5,
                                      transform=ax.transAxes, zorder=3)
        ax.add_patch(plane_edge)
        # nodes: same set of (u,v) for all layers (so cross-layer ribbons line up)
        if k == 0:
            uv = rng.uniform(0.08, 0.92, (n_pts, 2))
        else:
            uv = layer_node_xy[0][1]      # reuse same UV positions across layers
        # to (x,y) in plane coords
        pts = []
        for u, v in uv:
            x = verts[0, 0] + (verts[1, 0] - verts[0, 0]) * u + (verts[3, 0] - verts[0, 0]) * v
            y = verts[0, 1] + (verts[1, 1] - verts[0, 1]) * u + (verts[3, 1] - verts[0, 1]) * v
            pts.append((x, y))
        pts = np.array(pts)
        layer_node_xy.append((pts, uv))
        # edges within layer
        for i in range(n_pts):
            for j in range(i + 1, n_pts):
                if rng.random() < 0.18:
                    ax.plot([pts[i, 0], pts[j, 0]], [pts[i, 1], pts[j, 1]],
                            color=color, lw=0.45, alpha=0.55,
                            transform=ax.transAxes, zorder=4)
        # nodes
        ax.scatter(pts[:, 0], pts[:, 1], s=8, c=color,
                   edgecolor="white", linewidth=0.3,
                   transform=ax.transAxes, zorder=5)
        # layer label on the left edge
        ax.text(verts[0, 0] - 0.005, verts[0, 1] + plane_h * 0.45,
                label, fontsize=9, color=color, fontweight="bold",
                ha="right", va="center", transform=ax.transAxes)

    # vertical coupling "ribbons" between adjacent layers for sample nodes
    # ribbons = thick semi-transparent vertical bands depicting ω C
    coupled_idx = [2, 6, 10, 14]                 # 4 sampled nodes
    for ni in coupled_idx:
        xs = [pts[0] for pts, _ in [(layer_node_xy[k][0][ni:ni+1, :].squeeze(), None)
                                    for k in range(len(layer_specs))]]
        # collect (x, y) at each layer for this node
        seq = [layer_node_xy[k][0][ni] for k in range(len(layer_specs))]
        for k in range(len(layer_specs) - 1):
            x0, y0 = seq[k]; x1, y1 = seq[k + 1]
            ax.plot([x0, x1], [y0, y1], color="#ffffff", lw=0.6,
                    alpha=0.30, transform=ax.transAxes, zorder=4)
            ax.plot([x0, x1], [y0, y1], color="#5fd6a0", lw=2.2,
                    alpha=0.18, transform=ax.transAxes, zorder=4)

    # vertical "ω C" label on the right of the stack
    ax.annotate("", xy=(base_x + plane_w + skew + 0.02, base_y + 4 * spacing),
                xytext=(base_x + plane_w + skew + 0.02, base_y + 0),
                arrowprops=dict(arrowstyle="<->", color="#5fd6a0", lw=1.3),
                xycoords=ax.transAxes, textcoords=ax.transAxes, zorder=6)
    ax.text(base_x + plane_w + skew + 0.045, base_y + 2 * spacing,
            "ω · C\ncross-layer\ncoupling",
            fontsize=9.5, color="#5fd6a0", fontweight="bold",
            transform=ax.transAxes, va="center")

    # ----- right side: super-Laplacian formula + cumulant inset -----
    ax.text(0.80, 0.78,
            r"$\mathcal{L}=U\Lambda U^{\!\top}$",
            fontsize=18, color="#5fd6a0", fontweight="bold",
            transform=ax.transAxes, ha="center")
    ax.text(0.80, 0.71,
            "Theorem 1$'$",
            fontsize=10, color=TONE_TITLE, transform=ax.transAxes,
            ha="center", fontweight="bold")
    ax.text(0.80, 0.64,
            r"effective bandwidth $r^*(\varepsilon)$",
            fontsize=9, color=TONE_GREY, transform=ax.transAxes, ha="center",
            style="italic")
    # Mini eigenvalue cumulant inset (moved up + given more horizontal margin)
    try:
        with open(CACHE_DIR / "tamu_voltage_2016_N2000.pkl", "rb") as f:
            cache = pickle.load(f)
        X = cache["X"]
        Sigma = (X.T @ X) / max(X.shape[0] - 1, 1)
        evals = np.linalg.eigvalsh(Sigma)
        evals = np.maximum(evals[::-1], 0)
        cum = np.cumsum(evals) / evals.sum()
        # Inset coordinates in figure space (account for label padding)
        ax_ei = fig.add_axes([rect[0] + rect[2] * 0.68,
                              rect[1] + rect[3] * 0.10,
                              rect[2] * 0.28, rect[3] * 0.40],
                             frameon=True)
        _style_dark_inset(ax_ei)
        x_grid = np.arange(len(cum)) / len(cum)
        ax_ei.plot(x_grid, cum, color="#5fd6a0", lw=1.8)
        ax_ei.fill_between(x_grid, cum, 0, color="#5fd6a0", alpha=0.22)
        ax_ei.axhline(0.95, color=TONE_GREY, lw=0.6, ls=":")
        ax_ei.axhline(0.80, color=TONE_GREY, lw=0.6, ls=":")
        ax_ei.set_xlim(0, 0.4); ax_ei.set_ylim(0, 1.05)
        ax_ei.set_xticks([0, 0.2, 0.4]); ax_ei.set_yticks([0, 0.5, 1])
        ax_ei.tick_params(labelsize=6.5, pad=2)
        ax_ei.set_xlabel("r / N", fontsize=7.5, color=TONE_GREY, labelpad=2)
        ax_ei.set_ylabel("cumulant", fontsize=7.5, color=TONE_GREY,
                         labelpad=2)
        ax_ei.set_title("spectral cumulant", fontsize=7.5, color=TONE_GREY,
                        pad=2)
    except Exception:
        pass


def economics_card(fig, rect):
    """Sankey-style compression cascade: deployed → essential → savings.

    Three stacked tiers with width proportional to magnitude, connected by
    funnel polygons (Stokes 2020 Cell antibiotic-discovery template).
    """
    ax = card(fig, rect, ec="#7a5a1a", lw=1.4, fc="#1d180b")
    ax.set_xlim(0, 1); ax.set_ylim(0, 1)
    ax.text(0.5, 0.95, "compression cascade  →  global savings",
            fontsize=12, fontweight="bold", color=TONE_BANNER,
            ha="center", transform=ax.transAxes)

    # tier values (PMU 10,000 + loop 5,295 (PeMS L2 D4-D7) + AQS 807 = 16,102)
    N_total = 16102
    k_essential = int(round(0.20 * N_total))
    save_m_usd = 24.0    # US-scenario annual O&M savings (Methods + Fig 7), in $M
    capex_m_usd = 308.0  # US-scenario one-time capex avoidance, in $M

    # tier dimensions — band_h enlarged so text fits comfortably after the
    # v5.3 card-height reduction (0.45 -> 0.295)
    band_h        = 0.13
    band_y_top    = 0.74
    band_y_mid    = 0.43
    band_y_bottom = 0.13
    full_w        = 0.84
    keep_frac     = 0.20
    save_w_full   = 0.92
    cx = 0.5

    # Tier 1: deployed (full width, blue)
    x0 = cx - full_w / 2; x1 = cx + full_w / 2
    rect1 = mpatches.Rectangle((x0, band_y_top), full_w, band_h,
                                facecolor="#4575b4", edgecolor="white",
                                lw=0.5, alpha=0.85, transform=ax.transAxes)
    ax.add_patch(rect1)
    ax.text(cx, band_y_top + band_h * 0.62, f"{N_total:,}  deployed sensors",
            fontsize=14, fontweight="bold", color="white", ha="center",
            va="center", transform=ax.transAxes)
    ax.text(cx, band_y_top + band_h * 0.18, "PMU + loop + AQS combined",
            fontsize=9.5, color="#dde7f5", ha="center",
            va="center", transform=ax.transAxes)

    # Tier 2: essential sensors (narrow band; visualizes 80% compression)
    keep_w = full_w * keep_frac
    x0_k = cx - keep_w / 2; x1_k = cx + keep_w / 2
    rect2 = mpatches.Rectangle((x0_k, band_y_mid), keep_w, band_h,
                                facecolor="#5fd6a0", edgecolor="white",
                                lw=0.5, alpha=0.92, transform=ax.transAxes)
    ax.add_patch(rect2)
    ax.text(cx, band_y_mid + band_h * 0.50,
            f"k = {k_essential}",
            fontsize=18, fontweight="bold", color="#0a1525", ha="center",
            va="center", transform=ax.transAxes)
    ax.text(x1_k + 0.025, band_y_mid + band_h * 0.55,
            "essential sensors", fontsize=10.5, color="#5fd6a0",
            ha="left", va="center", transform=ax.transAxes,
            fontweight="bold")
    ax.text(x1_k + 0.025, band_y_mid + band_h * 0.20,
            "after Theorem 1$'$  (k ≈ 20%·N)",
            fontsize=8.5, color="#9aa9c0", ha="left", va="center",
            transform=ax.transAxes, style="italic")

    # Funnel from tier 1 → tier 2 (Sankey-like trapezoid)
    funnel_top = mpatches.Polygon(
        [(x0, band_y_top), (x1, band_y_top),
         (x1_k, band_y_mid + band_h), (x0_k, band_y_mid + band_h)],
        facecolor="#3a78a8", alpha=0.45, edgecolor="none",
        transform=ax.transAxes)
    ax.add_patch(funnel_top)
    # 80% removed annotation
    ax.text(0.05, (band_y_top + band_y_mid) / 2 + band_h * 0.5,
            "80%\nremovable",
            fontsize=10.5, color="#dde7f5", fontweight="bold",
            ha="left", va="center", transform=ax.transAxes,
            bbox=dict(facecolor="#0a1525", alpha=0.78,
                      edgecolor="#9aa9c0", boxstyle="round,pad=0.35"))

    # Tier 3: savings (gold, widest emphasis)
    x0_s = cx - save_w_full / 2; x1_s = cx + save_w_full / 2
    rect3 = mpatches.Rectangle((x0_s, band_y_bottom), save_w_full, band_h,
                                facecolor="#f6c25a", edgecolor="white",
                                lw=0.6, alpha=0.95, transform=ax.transAxes)
    ax.add_patch(rect3)
    ax.text(cx, band_y_bottom + band_h * 0.62,
            f"$ {save_m_usd:.0f} M / yr   US O&M savings",
            fontsize=15, fontweight="bold", color="#1a1404", ha="center",
            va="center", transform=ax.transAxes)
    ax.text(cx, band_y_bottom + band_h * 0.18,
            f"+  $ {capex_m_usd:.0f} M capex avoided  (US scenario, Methods)",
            fontsize=10, color="#1a1404", ha="center",
            va="center", transform=ax.transAxes)

    # Funnel from tier 2 → tier 3
    funnel_bot = mpatches.Polygon(
        [(x0_k, band_y_mid), (x1_k, band_y_mid),
         (x1_s, band_y_bottom + band_h), (x0_s, band_y_bottom + band_h)],
        facecolor="#a08328", alpha=0.40, edgecolor="none",
        transform=ax.transAxes)
    ax.add_patch(funnel_bot)

    # bottom caveat
    ax.text(0.5, 0.04,
            "conservative central estimate;  proposal §1: $47 B / yr , 12 Mt",
            fontsize=8.5, color=TONE_GREY, transform=ax.transAxes,
            style="italic", ha="center")


def main() -> None:
    fig = plt.figure(figsize=(17, 10))
    fig.patch.set_facecolor(TONE_BG)

    # Title bar (light text on dark)
    ax_t = fig.add_axes([0.02, 0.93, 0.96, 0.06], frameon=False)
    ax_t.set_xticks([]); ax_t.set_yticks([])
    ax_t.set_facecolor(TONE_BG)
    ax_t.text(0.5, 0.65,
              "From over-sensing to smart-sensing:  multilayer compressibility of large-scale infrastructure sensor networks",
              fontsize=18, fontweight="bold", color=TONE_TITLE,
              ha="center", va="center")
    ax_t.text(0.5, 0.16,
              "9 sensor systems  ·  multilayer super-Laplacian "
              "(Theorem 1$'$)  ·  MI-greedy & GSP-QR selection  ·  "
              "US scenario  $\\$24$M/yr  O&M  +  $\\$308$M capex avoided",
              fontsize=10.5, style="italic", color=TONE_GREY,
              ha="center", va="center")

    # ======== HERO MAP =========
    hero_map(fig, [0.27, 0.37, 0.46, 0.55])

    # ======== Left column (3 compact trace cards stacked tightly) =========
    trace_w   = 0.225
    trace_h   = 0.115                       # compacter so all 3 fit above bottom row
    trace_gap = 0.012
    top_card_y = 0.555 + 2 * (trace_h + trace_gap)
    left_x   = 0.025
    trace_card(fig, [left_x, top_card_y - 0 * (trace_h + trace_gap), trace_w, trace_h],
               "tamu_voltage_2016_N10000.pkl", C_PMU,
               "PMU  N=10,000", "voltage @ 1-h")
    trace_card(fig, [left_x, top_card_y - 1 * (trace_h + trace_gap), trace_w, trace_h],
               "pems_l2_d4567_N5295.pkl", C_LOOP,
               "Loop  N=5,295", "flow @ 5-min")
    trace_card(fig, [left_x, top_card_y - 2 * (trace_h + trace_gap), trace_w, trace_h],
               "epa_us_2024_N807.pkl", C_AQS,
               "AQS  N=807", "PM2.5 daily")

    # ======== Right column (rho, R^2 small) =========
    right_w = 0.225
    right_x = 1 - 0.025 - right_w
    rho_curve_card(fig, [right_x, 0.74, right_w, 0.155])
    r2_curve_card (fig, [right_x, 0.55, right_w, 0.155])

    # ======== Bottom row (compacter — leave clear space below the hero map) =========
    bottom_y = 0.065
    bottom_h = 0.295
    method_schematic_card(fig, [left_x, bottom_y, 0.46, bottom_h])
    economics_card       (fig, [0.51,    bottom_y, 0.47, bottom_h])

    # ======== Bottom universality banner (gold on dark) =========
    ax_b = fig.add_axes([0.02, 0.005, 0.96, 0.05], frameon=False)
    ax_b.set_xticks([]); ax_b.set_yticks([])
    rect = FancyBboxPatch((0, 0), 1, 1,
        boxstyle="round,pad=0,rounding_size=0.04",
        transform=ax_b.transAxes,
        facecolor="#1f1c10", edgecolor=TONE_BANNER, linewidth=1.4)
    ax_b.add_patch(rect)
    ax_b.text(0.5, 0.55,
              "Cross-system finding:  multilayer compressibility exceeds the best single-layer baseline  "
              "on all nine systems at $\\varepsilon = 0.05$  (range  $+6$ to $+87.5$ pp)  ·  "
              "$\\hat\\alpha = 0.25$, bootstrap CI $[-0.61, 0.64]$",
              fontsize=10.5, fontweight="bold", color=TONE_BANNER,
              ha="center", va="center", transform=ax_b.transAxes)

    # Save to both the legacy figures/ location and the manuscript main-figure slot
    pdf = OUT_DIR / "figure5_narrative.pdf"
    png = OUT_DIR / "figure5_narrative.png"
    main_fig_dir = REPO_ROOT / "manuscript" / "main_figures"
    main_fig_dir.mkdir(parents=True, exist_ok=True)
    main_pdf = main_fig_dir / "Figure_1_overview.pdf"
    main_png = main_fig_dir / "Figure_1_overview.png"
    for out_pdf in (pdf, main_pdf):
        fig.savefig(out_pdf, facecolor=TONE_BG)
    for out_png in (png, main_png):
        fig.savefig(out_png, facecolor=TONE_BG, dpi=200)
    print(f"saved: {pdf}\nsaved: {main_pdf}")
    fig.savefig(png, dpi=200, facecolor=TONE_BG)
    plt.close(fig)
    print(f"saved: {pdf}\nsaved: {png}")


if __name__ == "__main__":
    main()
