"""Create the data-independent main Figure 1 for the US-Europe study design."""

from __future__ import annotations

import csv
import pickle
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
from matplotlib import gridspec, patches
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd

from sensingcompress.data.loaders import load_tamu_bus_coords
from scripts.revision.stage2_temporal_split import load_cache


ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "configs" / "fullscale_systems_registry.csv"
OUT_DIR = ROOT / "manuscript" / "main_figures"
SOURCE_DIR = ROOT / "figures" / "revision" / "map_source"
TAMU_AUX = ROOT / "data" / "tamu" / "ACTIVSg10k.aux"

COLORS = {"traffic": "#0072B2", "air": "#009E73", "power": "#D55E00"}
LIGHT = "#D9D9D9"
DARK = "#202020"
GRID = "#B8B8B8"
LAND = "#F4F3EF"
OCEAN = "#EAF2F6"


def registry_rows() -> list[dict[str, str]]:
    with REGISTRY.open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    final = [
        row for row in rows
        if not row["scale_id"].startswith(("epa_ca_2024", "epa_us_2024", "epa_us_multiyear"))
    ]
    if len(final) != 18:
        raise ValueError(f"expected 18 final scales, found {len(final)}")
    family_labels = {
        "tamu_": "TAMU", "pems_": "PeMS", "epa_hourly_": "EPA",
        "webtris_": "WebTRIS", "eea_hourly_": "EEA", "simbench_": "SimBench",
    }
    for row in final:
        scale_id = row["scale_id"]
        row["panel"] = "US" if scale_id.startswith(("tamu_", "pems_", "epa_")) else "Europe"
        if scale_id == "tamu_load_N1125":
            scale = "L0"
        elif scale_id == "tamu_voltage_N2000":
            scale = "L1"
        elif scale_id == "tamu_voltage_N10000":
            scale = "L2"
        else:
            scale = next((s for s in ("L0", "L1", "L2") if scale_id.endswith(s) or f"_{s}_" in scale_id), "")
        family = next(label for prefix, label in family_labels.items() if scale_id.startswith(prefix))
        row["scale"] = scale
        row["scale_label"] = f"{family} {scale}"
    return final


def panel_label(ax, label: str) -> None:
    ax.text(-0.04, 1.04, label, transform=ax.transAxes, fontsize=9,
            fontweight="bold", ha="left", va="bottom")


def draw_design(ax) -> None:
    ax.set_axis_off()
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)

    ax.text(0.01, 0.95, "Observations", fontsize=8, fontweight="bold", va="top")
    x0 = 0.02
    for row in range(3):
        for col in range(7):
            ax.plot(x0 + col * 0.022, 0.74 - row * 0.065, "o", ms=2.8,
                    color=LIGHT, mec="none")

    arrow = patches.FancyArrowPatch((0.19, 0.69), (0.29, 0.69), arrowstyle="-|>",
                                    mutation_scale=9, lw=0.8, color=DARK)
    ax.add_patch(arrow)

    ax.text(
        0.31,
        0.94,
        "Multilayer spectral analysis",
        fontsize=8,
        fontweight="bold",
        va="top",
    )
    ax.text(0.30, 0.84, "How many graph-spectral\ndegrees of freedom?", fontsize=7, va="top")
    layer_y = np.linspace(0.70, 0.38, 5)
    layer_labels = ["L1 physical", "L2 correlation", "L3 mutual information",
                    "L4 lagged dependence", "L5 temporal stability"]
    for y, label, color in zip(layer_y, layer_labels,
                               [COLORS["traffic"], COLORS["air"], COLORS["power"], "#CC79A7", "#6A6A6A"]):
        ax.plot([0.31, 0.43], [y, y], lw=2.2, color=color, solid_capstyle="round")
        ax.text(0.45, y, label, fontsize=6.3, va="center")
    ax.text(0.30, 0.27, r"$\rho(\varepsilon)=1-k^*(\varepsilon)/N$", fontsize=7.2)

    arrow = patches.FancyArrowPatch((0.62, 0.62), (0.70, 0.62), arrowstyle="-|>",
                                    mutation_scale=9, lw=0.8, color=DARK)
    ax.add_patch(arrow)

    ax.text(
        0.71,
        0.94,
        "Sensor placement and reconstruction",
        fontsize=8,
        fontweight="bold",
        va="top",
    )
    ax.text(0.71, 0.84, "Can retained sensors reconstruct\nfuture unobserved states?", fontsize=7, va="top")
    rng = np.random.default_rng(3)
    xy = rng.uniform([0.73, 0.34], [0.96, 0.68], size=(42, 2))
    selected = np.argsort(xy[:, 0] + 0.5 * xy[:, 1])[-9:]
    ax.scatter(xy[:, 0], xy[:, 1], s=8, color=LIGHT, edgecolors="none")
    ax.scatter(xy[selected, 0], xy[selected, 1], s=14, color=COLORS["traffic"],
               edgecolors="white", linewidths=0.3)
    ax.text(0.71, 0.25, "training-only graph  →  QR placement\n→ graph-temporal reconstruction",
            fontsize=6.6, va="top")
    ax.text(0.71, 0.08, "held-out future blocks", fontsize=6.3, color="#555555")


def draw_footprint(ax, rows: list[dict[str, str]]) -> None:
    for panel, marker in (("US", "o"), ("Europe", "^")):
        for system in ("traffic", "air", "power"):
            group = [r for r in rows if r["panel"] == panel and r["system"] == system]
            N = np.array([float(r["N"]) for r in group])
            T = np.array([float(r["T"]) for r in group])
            ax.scatter(N, T, s=28, marker=marker, color=COLORS[system],
                       edgecolor="white", linewidth=0.45, zorder=3)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Sensors, $N$")
    ax.set_ylabel("Time samples, $T$")
    ax.grid(True, which="major", color=GRID, lw=0.35, alpha=0.6)
    ax.spines[["top", "right"]].set_visible(False)
    offsets = {
        "TAMU L2": (-42, -11), "PeMS L2": (-40, -20), "EPA L2": (-38, 14),
        "WebTRIS L2": (-42, 10), "EEA L2": (4, 14), "SimBench L2": (-35, 8),
    }
    for row in rows:
        if row["scale"] != "L2":
            continue
        dx, dy = offsets[row["scale_label"]]
        ax.annotate(row["scale_label"], (float(row["N"]), float(row["T"])),
                    xytext=(dx, dy), textcoords="offset points", fontsize=5.3)
    continent_handles = [
        Line2D([0], [0], marker="o", color=DARK, lw=0, markersize=4, label="United States"),
        Line2D([0], [0], marker="^", color=DARK, lw=0, markersize=4, label="Europe"),
    ]
    ax.legend(handles=continent_handles, frameon=False, fontsize=5.3,
              loc="center left", handletextpad=0.3, borderaxespad=0.2)
    ax.set_title("Data footprint", loc="left", fontsize=7.2, pad=3)


def style_map(ax, extent: list[float], *, states: bool) -> None:
    ax.set_extent(extent, crs=ccrs.PlateCarree())
    ax.add_feature(cfeature.LAND.with_scale("50m"), facecolor=LAND, edgecolor="none", zorder=0)
    ax.add_feature(cfeature.OCEAN.with_scale("50m"), facecolor=OCEAN, edgecolor="none", zorder=0)
    ax.add_feature(cfeature.COASTLINE.with_scale("50m"), edgecolor="#707070", lw=0.35, zorder=1)
    ax.add_feature(cfeature.BORDERS.with_scale("50m"), edgecolor="#8A8A8A", lw=0.28, zorder=1)
    if states:
        ax.add_feature(cfeature.STATES.with_scale("50m"), edgecolor="#A0A0A0", lw=0.22, zorder=1)
    gl = ax.gridlines(draw_labels=True, linewidth=0.22, color=GRID, alpha=0.5)
    gl.top_labels = False
    gl.right_labels = False
    gl.xlabel_style = {"size": 5}
    gl.ylabel_style = {"size": 5}


def _latlon(frame: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    columns = {c.lower(): c for c in frame.columns}
    lat = pd.to_numeric(frame[columns.get("latitude", columns.get("lat"))], errors="coerce")
    lon = pd.to_numeric(frame[columns.get("longitude", columns.get("lon"))], errors="coerce")
    keep = np.isfinite(lat) & np.isfinite(lon)
    return lat[keep].to_numpy(), lon[keep].to_numpy()


def source_points() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    reg = {row["scale_id"]: row for row in registry_rows()}

    tamu = load_cache(ROOT / reg["tamu_voltage_N10000"]["cache_path"])
    bus_ids = list(tamu["coords"].index)
    aux = load_tamu_bus_coords(TAMU_AUX).reindex(bus_ids)
    tamu_lat, tamu_lon = _latlon(aux.reset_index(drop=True))

    pems = load_cache(ROOT / reg["pems_d4d7_mainline_L2"]["cache_path"])
    pems_lat, pems_lon = _latlon(pd.DataFrame(pems["coords"]))
    epa_lat, epa_lon = _latlon(pd.read_csv(SOURCE_DIR / "epa_hourly_pm25_us_L2_coords.csv"))

    webtris = load_cache(ROOT / reg["webtris_all_active_L2"]["cache_path"])
    web_lat, web_lon = _latlon(pd.DataFrame(webtris["coords"]))
    eea_lat, eea_lon = _latlon(pd.read_csv(SOURCE_DIR / "eea_hourly_pm25_europe_L2_coords.csv"))
    sim_lat, sim_lon = _latlon(pd.read_csv(SOURCE_DIR / "simbench_power_L2_coords.csv"))
    return {
        "US power": (tamu_lat, tamu_lon), "US traffic": (pems_lat, pems_lon),
        "US air": (epa_lat, epa_lon), "EU power": (sim_lat, sim_lon),
        "EU traffic": (web_lat, web_lon), "EU air": (eea_lat, eea_lon),
    }


def draw_map(ax, points: dict[str, tuple[np.ndarray, np.ndarray]], panel: str) -> None:
    if panel == "US":
        style_map(ax, [-127, -65, 23, 51], states=True)
        keys = [("US power", "power", 4.5, 0.25, "^"), ("US air", "air", 5.5, 0.62, "o"),
                ("US traffic", "traffic", 2.5, 0.72, ".")]
    else:
        style_map(ax, [-13, 31, 34, 72], states=False)
        keys = [("EU power", "power", 4.5, 0.25, "^"), ("EU air", "air", 7.0, 0.62, "o"),
                ("EU traffic", "traffic", 2.5, 0.72, ".")]
    for key, system, size, alpha, marker in keys:
        lat, lon = points[key]
        ax.scatter(lon, lat, s=size, color=COLORS[system], alpha=alpha,
                   marker=marker, transform=ccrs.PlateCarree(), edgecolors="none",
                   rasterized=True, zorder=3)
    ax.set_title("United States: largest spatial scales" if panel == "US"
                 else "Europe: largest spatial scales", loc="left", fontsize=7.2, pad=3)


def main() -> None:
    plt.rcParams.update({
        "font.family": "Arial", "font.size": 6.5, "axes.labelsize": 6.5,
        "axes.titlesize": 7.2, "xtick.labelsize": 5.5, "ytick.labelsize": 5.5,
        "axes.linewidth": 0.55, "pdf.fonttype": 42, "ps.fonttype": 42,
    })
    rows = registry_rows()
    points = source_points()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    fig = plt.figure(figsize=(7.2, 5.35), facecolor="white")
    gs = gridspec.GridSpec(2, 2, figure=fig, height_ratios=[0.68, 1.12],
                           width_ratios=[1.55, 1], hspace=0.08, wspace=0.22,
                           left=0.07, right=0.98, top=0.96, bottom=0.08)
    ax_design = fig.add_subplot(gs[0, 0])
    ax_foot = fig.add_subplot(gs[0, 1])
    ax_us = fig.add_subplot(gs[1, 0], projection=ccrs.PlateCarree())
    ax_eu = fig.add_subplot(gs[1, 1], projection=ccrs.PlateCarree())

    draw_design(ax_design)
    draw_footprint(ax_foot, rows)
    draw_map(ax_us, points, "US")
    draw_map(ax_eu, points, "Europe")
    for ax, label in ((ax_design, "a"), (ax_foot, "b"), (ax_us, "c"), (ax_eu, "d")):
        panel_label(ax, label)

    map_handles = [
        Line2D([0], [0], marker=m, color="none", markerfacecolor=COLORS[s],
               markersize=5, label=s.capitalize())
        for s, m in (("traffic", "."), ("air", "o"), ("power", "^"))
    ]
    fig.legend(handles=map_handles, loc="lower center", ncol=3, frameon=False,
               bbox_to_anchor=(0.56, 0.005), fontsize=6, handletextpad=0.4)

    png = OUT_DIR / "Figure_1_study_design_us_eu.png"
    pdf = OUT_DIR / "Figure_1_study_design_us_eu.pdf"
    fig.savefig(png, dpi=400, facecolor="white")
    fig.savefig(pdf, dpi=400, facecolor="white")
    plt.close(fig)
    print(png)
    print(pdf)


if __name__ == "__main__":
    main()
