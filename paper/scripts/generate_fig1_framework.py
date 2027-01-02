"""Sensing theory, study scales and the geographic footprint of archived networks."""
from collections import Counter
from ledger import FIGURES, FIELDS, US, footprint, read
from visual import plt, panel, save, marker, domain_color, DOMAINS, NAVY, TEAL, RED, PURPLE, AMBER
from visual import SLATE, STONE, GREY
import geopandas as gpd
import pandas as pd
import numpy as np
from matplotlib.patches import Polygon, Rectangle
from matplotlib.colors import to_rgba

SOURCE = FIGURES / "map_source"


def framework(fig):
    """Four decoupled stages matching the manuscript text (dimensionless sketches)."""
    panel(fig, .012, .990, "a", "Four decoupled sensing stages")
    ax = fig.add_axes([.010, .475, .534, .474], xlim=(0, 100), ylim=(0, 100))
    ax.set_axis_off()

    def label(x, y, text, **kw):
        ax.text(x, y, text, ha="center", va="center", **kw)

    def arrow(x, y, x1, y1):
        ax.annotate("", (x1, y1), (x, y), arrowprops=dict(arrowstyle="-|>", color=SLATE,
                    lw=.9, mutation_scale=8, shrinkA=0, shrinkB=0))

    # Stage headers match the four stages defined in Introduction & Methods.
    headers = (
        (25, 96.8, "1  Describe signals"),
        (76, 96.8, "2  Select sites"),
        (25, 46.8, "3  Reconstruct fields"),
        (76, 46.8, "4  Test reliability"),
    )
    for x, y, title in headers:
        label(x, y, title, fontsize=9.8, weight="bold")
    ax.plot([1, 99], [50.8, 50.8], color=GREY, lw=.55)
    ax.plot([51, 51], [1.5, 98.5], color=GREY, lw=.55)

    # Stage 1 (top-left): standardized 5-layer graph fusion -> N-node mode spectrum.
    angle = np.arange(6) * (2 * np.pi / 6)
    uv = np.vstack((np.c_[.50 + .38 * np.cos(angle), .50 + .36 * np.sin(angle)], (.52, .52)))
    plane = np.array(((0, 0), (1, 0), (1, 1), (0, 1)))
    transform = np.array(((14.5, 2.2), (4.0, 3.6)))
    layers = ("phys", "corr", "MI", "lag", "stab")
    for j, (name, (color, _)) in enumerate(zip(layers, DOMAINS.values())):
        origin = (10.5, 63.0 + j * 5.4)
        nodes = uv @ transform + origin
        ax.add_patch(Polygon(plane @ transform + origin, fc=to_rgba(color, .11), ec=color, lw=.55))
        ax.text(0.2, origin[1] + 2.7, f"L{j+1} {name}", va="center", fontsize=8.9)
        for k, point in enumerate(nodes[:-1]):
            target = nodes[6 if (k + j) % 3 == 0 else (k + 1 + j % 2) % 6]
            ax.plot(*zip(point, target), color=color, lw=.48, alpha=.85)
        ax.scatter(*nodes.T, s=5.5, fc=color, ec="white", lw=.28, zorder=4)
    arrow(29.8, 77.2, 34.0, 77.2)
    u = np.linspace(0, 1, 81)
    ax.plot([35.0, 35.0, 48.8], [89.8, 67.8, 67.8], c=SLATE, lw=.6)
    power = np.exp(-4.5 * u)
    ax.fill_between(35.4 + 13.0 * u, 67.8, 67.8 + 20.8 * power, color=NAVY, alpha=.11)
    ax.plot(35.4 + 13.0 * u, 67.8 + 20.8 * power, color=NAVY, lw=1.35)
    ax.vlines(40.9, 67.8, 79.5, lw=.75, color=RED, ls="--")
    label(40.0, 86.2, r"$d_{\mathrm{eff}}$", color=NAVY, fontsize=9.4)
    label(45.2, 76.4, r"$K_{\mathrm{optw}}$", color=RED, fontsize=9.2)
    label(25.2, 57.5, r"$\bar{L}_w$ in $N$-node space" + "\n" + r"No $1{-}1/L$ floor (Prop. 1)",
          color=SLATE, fontsize=8.7, linespacing=1.18)

    # Stage 2 (top-right): greedy service-aligned Bayesian A-optimal site selection.
    arrow(48.8, 77.2, 53.5, 77.2)
    points = []
    for j in range(3):
        for k in range(5):
            points.append((57.0 + k * 7.8 + 2.6 * (j % 2) + 0.8 * np.sin(j + 2 * k),
                           66.0 + j * 8.2 + 1.2 * np.sin(k + j)))
    points = np.asarray(points)
    keep = np.isin(np.arange(len(points)), [1, 4, 7, 10, 13])
    for i, point in enumerate(points):
        for other in points[:i]:
            if np.linalg.norm(point - other) < 10.6:
                ax.plot(*zip(point, other), lw=.62, color=STONE, zorder=0)
    ax.scatter(*points[~keep].T, fc="white", ec=NAVY, lw=.75, s=22, zorder=3)
    ax.scatter(*points[keep].T, c=NAVY, ec="white", lw=.55, s=44, zorder=4)
    label(76.2, 59.8, r"Greedy A-optimal $S \subset V$", fontsize=9.3)
    label(76.2, 54.4, r"Physical ($\mathrm{P2_{phys}}$) / std. ($\mathrm{P2_{std}}$)",
          color=SLATE, fontsize=8.8)

    # Stage 3 (bottom-left): causal spatio-temporal field reconstruction.
    arrow(56.0, 52.8, 46.5, 48.8)
    ax.plot([5.5, 5.5, 46.5], [40.5, 19.5, 19.5], c=SLATE, lw=.6)
    t = np.linspace(0, 1, 90)
    truth = 29.0 + 7.5 * np.sin(2.4 * np.pi * t) * np.exp(-0.4 * t)
    est = truth + 1.35 * np.cos(5.0 * np.pi * t)
    ax.plot(6.5 + 39.0 * t, truth, color=STONE, lw=1.0, ls="--")
    ax.plot(6.5 + 39.0 * t, est, color=NAVY, lw=1.35)
    obs_idx = np.array([6, 18, 30, 44, 58, 72, 84])
    ax.scatter(6.5 + 39.0 * t[obs_idx], truth[obs_idx], s=18, fc=TEAL, ec="white", lw=.4, zorder=4)
    label(26.0, 39.8, r"Live $S_t \longrightarrow \hat{X}_H$", fontsize=9.5)
    label(25.2, 13.2, "Spatial LMMSE (D1), ridge (D3)", color=SLATE, fontsize=9.0)
    label(25.2, 6.0, "Signed-readout attention (D4)", color=SLATE, fontsize=9.0)

    # Stage 4 (bottom-right): single-window first-hit vs recrossing (Prop. 2).
    arrow(48.5, 28.0, 53.5, 28.0)
    ax.plot([57.0, 57.0, 96.5], [40.5, 18.5, 18.5], c=SLATE, lw=.6)
    b = np.linspace(0, 1, 101)
    # Non-monotone raw error curve dipping below t at K, recrossing above t at b_k, and finishing above axis.
    err = 38.5 - 18.0 * b**0.55 + 4.8 * np.exp(-((b - 0.54) / 0.095) ** 2) - 4.4 * np.exp(-((b - 0.27) / 0.075) ** 2)
    thresh = 27.0
    bx = 58.0 + 37.0 * b
    ax.axhline(thresh, xmin=.57, xmax=.965, color=RED, lw=.85, ls="--")
    ax.plot(bx, err, color=PURPLE, lw=1.35)
    ax.fill_between(bx, thresh, err, where=(b > 0.36) & (err > thresh), color=RED, alpha=.18)
    k_hit = int(np.argmax(err <= thresh))
    ax.scatter(bx[k_hit], err[k_hit], s=26, fc=TEAL, ec="white", lw=.45, zorder=5)
    ax.text(bx[k_hit] - 1.0, err[k_hit] - 3.8, r"$K$", color=TEAL, fontsize=9.3, ha="center", weight="bold")
    ax.text(95.5, thresh + 2.1, r"$t$", color=RED, fontsize=9.3, ha="right")
    label(79.5, 35.5, r"Recrossing $E_k > t$", color=RED, fontsize=9.0)
    label(61.2, 38.4, r"$E_k$", color=SLATE, fontsize=9.2)
    label(77.0, 14.0, r"Budget $b_k$ (single window)", color=SLATE, fontsize=9.0)
    label(76.5, 7.6, r"First hit $K$ vs. $\Pr(E_k \leq t)$ (Prop. 2)", color=PURPLE, fontsize=9.0)
    label(76.5, 1.8, "30-day abstention (Option B)", color=SLATE, fontsize=9.0)


def scales(fig, points):
    panel(fig, .560, .990, "b", f"Network scales across {len(points)} panels")
    ax = fig.add_axes([.654, .556, .332, .326])
    ax.set(xscale="log", yscale="log", xlim=(37, 16500), ylim=(620, 72000),
           xlabel=r"Supported sites, $N$", ylabel=r"Time steps, $T$")
    ax.set_xticks([100, 1000, 10000], ["100", "1,000", "10,000"])
    ax.set_yticks([1000, 3000, 10000, 30000], ["1,000", "3,000", "10,000", "30,000"])
    ax.minorticks_off()
    ax.grid()
    shapes = {"N. America": "o", "Europe": "^", "Australia": "D"}
    fig.legend(handles=[marker(n, SLATE, m) for n, m in shapes.items()], ncol=3,
               loc="center", bbox_to_anchor=(.786, .922), handlelength=1, columnspacing=1.0)
    # Concentric symbols preserve coincident panels at their actual coordinates.
    sizes = Counter(points.values())
    for key, xy in points.items():
        area = "Australia" if key in FIELDS else (
            "N. America" if key.startswith(("pems", "epa", "usgs", "tamu")) else "Europe")
        ax.scatter(*xy, marker=shapes[area], s=32 * sizes[xy] ** 1.28, c=domain_color(key),
                   ec="white", lw=.6, alpha=.95, zorder=4)
        sizes[xy] -= 1
    labels = {
        "epa_us_L2": ("EPA L2", .25, .928),
        "eea_europe_L2": ("EEA L2", .62, .928),
        "simbench_L2": ("SimBench L2", .78, .635),
        "tamu_voltage_N10000": ("TAMU 10k", .81, .505),
        "webtris_all_active_L2": ("WebTRIS L2", .80, .355),
        "pems_d4_all_mainline_L1": ("PeMS L1", .43, .295),
        US: ("USGS CONUS", .76, .065),
        "sea_level_pressure": ("AU GHCNh*", .23, .420),
    }
    for key, (name, x, y) in labels.items():
        ax.annotate(name, points[key], (x, y), textcoords="axes fraction",
                    ha="center", va="center", fontsize=9.2,
                    arrowprops=dict(arrowstyle="-", color=SLATE, lw=.55, shrinkB=3))
    fig.text(.786, .476, "Concentric = ties · *GHCNh blind test T",
             color=SLATE, ha="center", fontsize=9.0)


def basemap(fig, region, box, lon, lat, xticks, yticks):
    ax = fig.add_axes(box, facecolor="#EAF2F7")
    land = gpd.read_file(SOURCE / f"{region}_land.geojson").geometry.union_all()
    gpd.GeoSeries([land]).plot(ax=ax, color="#F5F3EE", edgecolor="none", zorder=2)
    if region != "eu":
        states = gpd.read_file(SOURCE / f"{region}_states.geojson")
        states.boundary.plot(ax=ax, color="#CBD5E1", linewidth=.25, zorder=2.1)
    gpd.GeoSeries([land.boundary]).plot(ax=ax, color="#64748B", linewidth=.4, zorder=2.2)
    gpd.read_file(SOURCE / f"{region}_borders.geojson").plot(ax=ax, color=STONE, linewidth=.3, zorder=2.3)
    ax.set(xlim=lon, ylim=lat, aspect="auto")
    ax.set_xticks(xticks, [f"{abs(v)}°" + ("W" if v < 0 else "E" if v else "") for v in xticks])
    ax.set_yticks(yticks, [f"{abs(v)}°" + ("S" if v < 0 else "N") for v in yticks])
    ax.tick_params(length=1.8, width=.45, pad=2, labelsize=9.3)
    for edge in ax.spines.values():
        edge.set_visible(False)
    return ax


def sites(ax, key, symbol, size, alpha, z=3.0):
    data = pd.read_csv(SOURCE / f"{key}_coords.csv", usecols=lambda c: c in
                       ("lon", "lat", "longitude", "latitude"))
    data = data.rename(columns={"lon": "longitude", "lat": "latitude"})
    ax.scatter(data.longitude, data.latitude, marker=symbol, s=size, color=domain_color(key),
               lw=0, alpha=alpha, rasterized=key == "tamu_10k", zorder=z)
    print(f"Fig 1 map | {key}: {len(data)} archived coordinates")


def maps(fig, points):
    au = read(13, "tier1a_freeze_diagnostics_compact.json")
    series = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")["monthly_availability_2022_2024"]
    panel(fig, .012, .432, "c", "North America")
    panel(fig, .441, .432, "d", "Europe")
    panel(fig, .727, .432, "e", "Australia · blind transfer")
    fig.text(.044, .393, "Plotted: PeMS, EPA, TAMU*", color=SLATE, fontsize=9.0, va="top")
    fig.text(.044, .367, f"Unplotted: USGS rivers ({points[US][0]:,})", color=SLATE, fontsize=9.0, va="top")
    fig.text(.472, .393, "Plotted: WebTRIS, EEA, SimB.*", color=SLATE, fontsize=9.0, va="top")
    fig.text(.472, .367, "Unplotted: rivers, FeederBW", color=SLATE, fontsize=9.0, va="top")
    fig.text(.748, .393, f"{au['eligible_count']} sites · {len(FIELDS)} fields · 2022–24",
             color=SLATE, fontsize=8.9, va="top")
    fig.text(.748, .367, "Bounding extent only", color=SLATE, fontsize=8.9, va="top")
    na = basemap(fig, "na", [.055, .106, .372, .225], (-127, -65), (23, 51),
                 range(-120, -60, 15), range(25, 51, 10))
    sites(na, "tamu_10k", "s", 1.25, .18, z=3.0)
    sites(na, "pems_d4d7", "o", 3.6, .82, z=3.2)
    sites(na, "epa_hourly_pm25_us_L2", "o", 4.0, .86, z=3.4)
    eu = basemap(fig, "eu", [.492, .088, .216, .243], (-12, 30), (35, 70),
                 range(-10, 30, 10), range(40, 70, 10))
    sites(eu, "eea_hourly_pm25_europe_L2", "o", 3.1, .78, z=3.2)
    sites(eu, "webtris_uk", "o", 2.4, .62, z=3.1)
    sites(eu, "simbench_power_L2", "s", 14, .34, z=3.0)
    oz = basemap(fig, "au", [.768, .122, .218, .209], (112, 155), (-44, -10),
                 range(120, 155, 15), range(-40, -10, 10))
    x0, x1 = au["lon_min_max"]
    y0, y1 = au["lat_min_max"]
    oz.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fc=to_rgba(AMBER, .11),
                           ec=AMBER, lw=.8, ls="--", zorder=3))
    oz.text(.10, .10, "Extent only", transform=oz.transAxes,
            ha="left", va="bottom", fontsize=9.1, color="#8A5A00")
    legend_labels = {
        "Traffic": ("Traffic", "o"),
        "Air quality": ("Air quality", "o"),
        "Power grids": ("*Power (synth. □)", "s"),
        "River hydrology": ("Rivers", "o"),
        "Meteorology": ("Weather (extent)", "o"),
    }
    fig.legend(handles=[marker(legend_labels[name][0], c, legend_labels[name][1], 5.2)
                        for name, (c, _) in DOMAINS.items()],
               ncol=len(DOMAINS), loc="center", bbox_to_anchor=(.505, .026), columnspacing=1.05,
               handlelength=.9, fontsize=9.3)


def generate():
    fig = plt.figure(figsize=(7.2, 7.2))
    points = footprint()
    framework(fig)
    scales(fig, points)
    maps(fig, points)
    save(fig, "fig1_framework")


if __name__ == "__main__":
    generate()
