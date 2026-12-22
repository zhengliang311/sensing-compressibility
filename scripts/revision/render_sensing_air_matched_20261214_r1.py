"""Plot the frozen air-monitoring contrasts; no fitting or resampling."""
import csv
from scripts.revision.render_sensing_mechanism_panels_20261213_r1 import (
    BLUE, RED, GREY, INK, GRID, PAPER, ROOT, VIEWS, BUDGETS, mpl, plt,
)

DATA = ROOT / "manuscript/working/source_data"
OUT = ROOT / "figures/revision/air_matched_comparisons_20261214_r1"
NETWORKS = {
    "Germany": ("Germany", (3, 7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129)),
    "US_western": ("Western US", BUDGETS["L1__full_training"]),
    "US_national": ("US-wide", BUDGETS["L2__full_training"]),
}
ARMS = ("estimator", "physical_degree", "spatial_coverage", "physical_only_QR", "uniform_random_mean")
W, H = 540, 424


def contrasts():
    data = {}
    for filename in ("air_matched_estimators", "germany_matched_placement", "us_matched_placement"):
        with (DATA / (filename + ".csv")).open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                network = row.get("network", "Germany")
                arm = row.get("comparator", "estimator")
                key = network, int(row["retained_sites"]), arm, row["evaluation_set"]
                if key in data:
                    raise ValueError(f"Two observations at {key}")
                status = row.get("status", "paired")
                if status == "unavailable":
                    data[key] = None
                    continue
                field = ("sample_lmmse_minus_tikhonov_mse" if arm == "estimator"
                         else "comparator_minus_multilayer_mse")
                upper = float(row["simultaneous_upper"]) if "simultaneous_upper" in row else None
                lower = float(row["simultaneous_lower"] if upper is not None else row["one_sided_simultaneous_lower"])
                data[key] = float(row[field]), lower, upper, status
    planned = {(n, k, a, v) for n, (_, grid) in NETWORKS.items()
               for k in grid for a in ARMS for v in VIEWS}
    if set(data) != planned:
        raise ValueError("Missing or extra network, count, comparison or evaluation set")
    return data


def symbols(arm, point):
    # The two original families used opposite subtraction orders.
    focal = point < 0 if arm == "estimator" else point > 0
    return ("o", BLUE) if focal else ("s", RED)


def plot(data):
    fig = plt.figure(figsize=(W / 72, H / 72))
    page = fig.add_axes([0, 0, 1, 1], xlim=(0, W), ylim=(H, 0))
    page.set_axis_off()

    def label(x, y, s, size=8, weight="normal", color=INK, align="left", **kwargs):
        page.text(x, y, s, fontsize=size, color=color, weight=weight,
                  ha=align, va="center", **kwargs)

    def mark(x, y, symbol, color, solid=True):
        page.plot(x, y, marker=symbol, mfc=color if solid else "white", mec=color,
                  mew=.85, ms=5.2 if symbol == "o" else 4.6, ls="none", zorder=4)

    for y, letter, title, focal, alternative in (
            (13, "a", "Same sites, different estimators", "Sample LMMSE", "Tikhonov"),
            (104, "b", "Same estimator, different sites", "Multilayer", "Alternative")):
        label(8, y, letter, 11, "bold")
        label(23, y, title, 9.2, "bold")
        label(251, y, "Lower MSE:", 8, color=GREY)
        mark(312, y, "o", BLUE)
        label(319, y, focal, 8)
        mark(411, y, "s", RED)
        label(419, y, alternative, 8)

    x = 112
    centers = {}
    for network, (name, grid) in NETWORKS.items():
        center = x + (len(grid) - 1) * 12 / 2
        label(center, 32, name, 8.5, "bold", align="center")
        for k in grid:
            centers[network, k] = x
            label(x, 46, str(k), 7.1, color=GREY, align="center", rotation=45)
            label(x, 120, str(k), 7.1, color=GREY, align="center", rotation=45)
            x += 12
        x += 7
    label(8, 45, "Sites retained", 7.5, color=GREY)
    label(8, 121, "Sites retained", 7.5, color=GREY)

    for arm, name, y in zip(ARMS, ("Estimator", "Degree", "Coverage", "QR", "Random"), (61, 136, 166, 196, 226)):
        label(8, y + 6, name, 7.8, "bold")
        for i, view in enumerate(VIEWS):
            line = y + 12 * i
            label(99, line, ("All", "Fixed")[i], 7.5, color=GREY, align="right")
            for network, (_, grid) in NETWORKS.items():
                if i == 0:
                    page.fill_between([centers[network, grid[0]] - 6, centers[network, grid[-1]] + 6],
                                      line - 6, line + 6, color="#F0F4F6", linewidth=0)
                for k in grid:
                    x = centers[network, k]
                    item = data[network, k, arm, view]
                    if item is None:
                        label(x, line, "×", 9, color=GREY, align="center")
                        continue
                    point, lower, upper, status = item
                    if status == "identical_retained_set":
                        label(x, line, "=", 9, color=GREY, align="center")
                        continue
                    solid = lower > 0 or (upper is not None and upper < 0)
                    mark(x, line, *symbols(arm, point), solid)
    for y in (88, 284):
        page.plot([8, W-8], [y, y], lw=.7, color=GRID)
    for x, solid, heading in ((12, True, "Direction supported"), (123, False, "Point estimate only")):
        mark(x, 259, "o", INK, solid)
        mark(x + 9, 259, "s", INK, solid)
        label(x + 17, 259, heading, 7.7)
    label(242, 259, "=   Identical sites", 7.7)
    label(336, 259, "×   Unavailable", 7.7)
    label(8, 273, "All: entire network     Fixed: sites excluded from all placements", 7.6, color=GREY)
    label(531, 273, "US placement bounds are one-sided", 7.6, color=GREY, align="right")

    # Selected intervals retain the native subtraction order and uncertainty family.
    for x, letter, title, subtitle, network, arm, pairs, limits, ticks in (
            (8, "c", "US-wide, 31 retained sites", "Sample LMMSE − Tikhonov",
             "US_national", "estimator", [(31, v) for v in VIEWS], (-2.6, 2.6), [-2, -1, 0, 1, 2]),
            (278, "d", "Germany, fixed evaluation sites", "Spatial coverage − multilayer",
             "Germany", "spatial_coverage", [(k, "fixed_sentinel") for k in (7, 22)], (-6, 6), [-6, -3, 0, 3, 6])):
        label(x, 300, letter, 11, "bold")
        label(x + 15, 300, title, 9.1, "bold")
        label(x + 15, 315, subtitle, 8, color=GREY)
        ax = fig.add_axes([(x + 56)/W, 46/H, 190/W, 52/H], xlim=limits, ylim=(-.52, 1.52))
        ax.axvline(0, lw=.8, color=GREY, ls=(0, (2, 2)))
        for y, (k, v) in zip((1, 0), pairs):
            point, lo, hi, _ = data[network, k, arm, v]
            symbol, color = symbols(arm, point)
            ax.errorbar(point, y, xerr=[[point-lo], [hi-point]], fmt=symbol, color=color,
                        ms=4.9, elinewidth=1.25, capsize=2.6)
        ax.set_xticks(ticks)
        ax.set_yticks([1, 0], ("All", "Fixed") if arm == "estimator" else ("7 sites", "22 sites"))
        ax.tick_params(axis="y", length=0)
        ax.tick_params(axis="x", length=2.6)
        ax.set_xlabel("Difference in MSE [(µg/m³)²]", labelpad=4.5)
    return fig


def render():
    data = contrasts()
    with mpl.rc_context(PAPER):
        fig = plot(data)
        OUT.mkdir(parents=True, exist_ok=False)
        for fmt in ("svg", "png"):
            with (OUT / ("air_matched." + fmt)).open("xb") as f:
                fig.savefig(f, format=fmt, dpi=240, facecolor="white")
        plt.close(fig)
    print("Air contrasts:", len(data))


if __name__ == "__main__":
    render()
