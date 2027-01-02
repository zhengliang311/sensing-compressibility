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
    """Dimensionless sketches. The nodes and curves here illustrate the operators."""
    panel(fig, .012, .989, "a", "From multilayer structure to reliable sensing")
    ax = fig.add_axes([.012, .462, .524, .482], xlim=(0, 100), ylim=(0, 100))
    ax.set_axis_off()

    def label(x, y, text, **kw):
        ax.text(x, y, text, ha="center", va="center", **kw)

    def arrow(x, y, x1, y1):
        ax.annotate("", (x1, y1), (x, y), arrowprops=dict(arrowstyle="-|>", color=SLATE,
                    lw=.85, mutation_scale=8, shrinkA=0, shrinkB=0))

    for i, name in enumerate(("Graph layers", "Mode spectrum", "A-optimal sensing", "Risk and coverage")):
        label(21 + (i % 2) * 54, 97 - (i // 2) * 51, f"{i+1}   {name}", fontsize=9)
    # Draw the shared vertex set in local plane coordinates, then project it.
    angle = np.arange(7) * (2*np.pi/7)
    uv = np.vstack((np.c_[.50 + .41*np.cos(angle), .5 + .39*np.sin(angle)], (.52, .54)))
    plane = np.array(((0, 0), (1, 0), (1, 1), (0, 1)))
    transform = np.array(((22, 2.8), (6, 4.7)))
    layers = ("physical", "Pearson", "MI", "lagged", "temporal")
    for j, (name, (color, _)) in enumerate(zip(layers, DOMAINS.values())):
        origin = (16, 54 + j*7.7)
        nodes = uv @ transform + origin
        ax.add_patch(Polygon(plane @ transform + origin, fc=to_rgba(color, .105), ec=color, lw=.55))
        ax.text(.2, origin[1]+3.8, f"L{j+1} {name}", va="center", fontsize=7.8)
        for k, point in enumerate(nodes[:-1]):
            target = nodes[7 if (k+j) % 3 == 0 else (k+1+j%2) % 7]
            ax.plot(*zip(point, target), color=color, lw=.5, alpha=.86)
        ax.scatter(*nodes.T, s=7, fc=color, ec="white", lw=.3, zorder=4)
    arrow(45, 73, 59, 73)
    label(51, 80, "Standardized", fontsize=7.8, color=SLATE)
    label(52, 68, r"$\bar{L}_w$", fontsize=10)
    label(74, 54, r"$1-1/L$ floor removed", color=SLATE)

    u = np.linspace(0, 1, 101)
    ax.plot([61, 61, 95], [91, 61, 61], c=SLATE, lw=.6)
    power = np.exp(-4.7*u)
    ax.fill_between(62+32*u, 61, 61+28*power, color=NAVY, alpha=.09)
    ax.plot(62+32*u, 61+28*power, color=NAVY, lw=1.35)
    ax.vlines(75, 61, 77, lw=.7, color=RED, ls="--")
    label(76, 84, r"$d_{\mathrm{eff}}$", color=NAVY, fontsize=9)
    label(84, 75, r"$K_{\mathrm{optw}}$", color=RED, fontsize=9)
    label(87, 65, "Mode", color=SLATE)
    ax.plot([1, 98], [50, 50], color=GREY, lw=.5)
    arrow(56, 54, 44, 46)

    # A staggered triangular lattice illustrates retained and inferred signals.
    points = []
    for j in range(4):
        for k in range(6):
            points.append((3 + k*6.8 + 3*(j % 2) + np.sin(j+2*k),
                           19 + j*6.1 + 1.6*np.sin(k+j)))
    points = np.asarray(points)
    keep = (np.arange(len(points))*7 % 23) < 4
    for i, point in enumerate(points):
        for other in points[:i]:
            if np.linalg.norm(point-other) < 8.9:
                ax.plot(*zip(point, other), lw=.62, color=STONE, zorder=0)
    ax.scatter(*points[~keep].T, fc="white", ec=NAVY, lw=.7, s=18)
    ax.scatter(*points[keep].T, c=NAVY, ec="white", lw=.55, s=38)
    label(20, 13, r"$S\subset V\ \longrightarrow\ \hat{X}_H$", fontsize=9)
    label(21, 7, "Ridge (D1, D3)", color=SLATE)
    label(21, 2, "Signed-readout attention (D4)", color=SLATE)
    arrow(45, 28, 58, 28)

    ax.plot([61, 61, 95], [40, 15, 15], c=SLATE, lw=.6)
    risk = 16.5 + 17*u**2.4
    ax.fill_between(62+32*u, risk, risk+5.5, color=PURPLE, alpha=.13)
    ax.plot(62+32*u, risk+5.5, color=PURPLE, lw=1.15)
    ax.plot(62+32*u, risk, color=TEAL, lw=1.05, ls="--")
    label(68, 36, "Risk", color=SLATE)
    label(78, 11, "Coverage", color=SLATE)
    label(75, 6, "First-hit forecast (Prop. 2)", color=TEAL)
    label(75, 1, "30-day abstention envelope", color=PURPLE)


def scales(fig, points):
    panel(fig, .56, .989, "b", f"Network scales across {len(points)} panels")
    ax = fig.add_axes([.65, .544, .335, .343])
    ax.set(xscale="log", yscale="log", xlim=(37, 16000), ylim=(640, 69000),
           xlabel=r"Supported sites, $N$", ylabel=r"Time samples, $T$")
    ax.set_xticks([100, 1000, 10000], ["100", "1,000", "10,000"])
    ax.set_yticks([1000, 3000, 10000, 30000], ["1,000", "3,000", "10,000", "30,000"])
    ax.minorticks_off()
    ax.grid()
    shapes = {"N. America": "o", "Europe": "^", "Australia": "D"}
    fig.legend(handles=[marker(n, SLATE, m) for n, m in shapes.items()], ncol=3,
               loc="center", bbox_to_anchor=(.786, .923), handlelength=1)
    # Concentric symbols preserve coincident panels at their actual coordinates.
    sizes = Counter(points.values())
    for key, xy in points.items():
        area = "Australia" if key in FIELDS else (
            "N. America" if key.startswith(("pems", "epa", "usgs", "tamu")) else "Europe")
        ax.scatter(*xy, marker=shapes[area], s=31*sizes[xy]**1.28, c=domain_color(key),
                   ec="white", lw=.6, alpha=.95, zorder=4)
        sizes[xy] -= 1
    labels = {
        "epa_us_L2": ("EPA L2", .26, .934),
        "eea_europe_L2": ("EEA L2", .61, .934),
        "simbench_L2": ("SimBench L2", .80, .622),
        "tamu_voltage_N10000": ("TAMU 10k", .83, .512),
        "webtris_all_active_L2": ("WebTRIS L2", .82, .305),
        "pems_d4_all_mainline_L1": ("PeMS L1", .58, .27),
        US: ("USGS CONUS", .78, .054),
        "sea_level_pressure": ("Australia GHCNh", .218, .414),
    }
    for key, (name, x, y) in labels.items():
        ax.annotate(name, points[key], (x, y), textcoords="axes fraction",
                    ha="center", va="center", fontsize=7.8,
                    arrowprops=dict(arrowstyle="-", color=SLATE, lw=.52, shrinkB=3))
    fig.text(.792, .462, "Training samples · GHCNh uses the blind test", color=SLATE, ha="center")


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
    ax.tick_params(length=1.6, width=.4, pad=2, labelsize=7.8)
    for edge in ax.spines.values():
        edge.set_visible(False)
    return ax


def sites(ax, key, symbol, size, alpha):
    data = pd.read_csv(SOURCE / f"{key}_coords.csv", usecols=lambda c: c in
                       ("lon", "lat", "longitude", "latitude"))
    data = data.rename(columns={"lon": "longitude", "lat": "latitude"})
    ax.scatter(data.longitude, data.latitude, marker=symbol, s=size, color=domain_color(key),
               lw=0, alpha=alpha, rasterized=key == "tamu_10k", zorder=3)
    print(f"Fig 1 map | {key}: {len(data)} archived coordinates")


def maps(fig, points):
    au = read(13, "tier1a_freeze_diagnostics_compact.json")
    series = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")["monthly_availability_2022_2024"]
    panel(fig, .012, .42, "c", "North America")
    panel(fig, .441, .42, "d", "Europe")
    panel(fig, .727, .42, "e", "Australia · blind transfer")
    fig.text(.042, .364, f"PeMS, EPA, TAMU · plus USGS CONUS ({points[US][0]:,})", color=SLATE, fontsize=7.6)
    fig.text(.466, .364, "WebTRIS, EEA, SimBench · rivers & feeders", color=SLATE, fontsize=7.6)
    fig.text(.757, .364, f"{au['eligible_count']} stations · {len(FIELDS)} fields · {min(series)[:4]}–{max(series)[:4]}", color=SLATE, fontsize=7.6)
    na = basemap(fig, "na", [.052, .105, .38, .233], (-127, -65), (23, 51),
                 range(-120, -60, 15), range(25, 51, 10))
    sites(na, "tamu_10k", "s", 1.45, .25)
    sites(na, "epa_hourly_pm25_us_L2", "o", 3.3, .81)
    sites(na, "pems_d4d7", ".", 2.5, .61)
    eu = basemap(fig, "eu", [.488, .086, .222, .252], (-12, 30), (35, 70),
                 range(-10, 30, 10), range(40, 70, 10))
    sites(eu, "eea_hourly_pm25_europe_L2", "o", 2.6, .76)
    sites(eu, "webtris_uk", ".", 2, .51)
    # The synthetic network spans less than one print pixel at continental scale.
    sites(eu, "simbench_power_L2", "s", 12, .26)
    oz = basemap(fig, "au", [.766, .124, .222, .214], (112, 155), (-44, -10),
                 range(120, 155, 15), range(-40, -10, 10))
    x0, x1 = au["lon_min_max"]
    y0, y1 = au["lat_min_max"]
    oz.add_patch(Rectangle((x0, y0), x1-x0, y1-y0, fc=to_rgba(AMBER, .09),
                           ec=AMBER, lw=.7, ls="--", zorder=3))
    oz.text(.14, .11, "Station extent", transform=oz.transAxes,
            ha="left", va="bottom", fontsize=7.2, color="#8A5A00")
    fig.legend(handles=[marker(name, c, "s" if c == RED else "o") for name, (c, _) in DOMAINS.items()],
               ncol=len(DOMAINS), loc="center", bbox_to_anchor=(.51, .029), columnspacing=2.35,
               handlelength=1)


def generate():
    fig = plt.figure(figsize=(7.2, 6.9))
    points = footprint()
    framework(fig)
    scales(fig, points)
    maps(fig, points)
    save(fig, "fig1_framework")


if __name__ == "__main__":
    generate()
