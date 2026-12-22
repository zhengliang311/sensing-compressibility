"""Paired views of the same 77 deployments, in the original measurement units."""
import csv
from math import isfinite

from scripts.revision.render_sensing_mechanism_panels_20261213_r1 import (
    BLUE, RED, GREY, GRID, INK, PAPER, ROOT, Line2D, mpl, plt,
)

SOURCE = ROOT / "manuscript/working/source_data/observed_sites_and_reconstruction.csv"
OUT = ROOT / "figures/revision/observed_curves_20261214_r1"
AIR = r"PM$_{2.5}$ RMSE (µg m$^{-3}$)"
# No change of scale within any panel. Tick values are in the displayed units.
PANELS = (
    ("Western_US_PM2.5", "Western US", AIR, 11, None),
    ("Nationwide_US_PM2.5", "US-wide", AIR, 11, None),
    ("German_air_monitoring", "Germany", AIR, 12, None),
    ("M25_motorway", "M25 motorway", "Flow RMSE (vehicles per 15 min)", 16,
     [(30, "30"), (100, "100"), (1000, "1,000"), (10000, "10,000")]),
    ("Synthetic_Texas_load", "Texas · synthetic", "Load RMSE (MW)", 11,
     [(.1, "0.1"), (.3, "0.3"), (1, "1"), (3, "3"), (10, "10")]),
    ("Synthetic_German_voltage", "SimBench · synthetic", "Voltage RMSE (p.u.)", 16,
     [(3e-6, r"$3 \times 10^{-6}$"), (1e-5, r"$10^{-5}$"), (3e-5, r"$3 \times 10^{-5}$"),
      (1e-4, r"$10^{-4}$"), (2e-4, r"$2 \times 10^{-4}$")]),
)


def plot(rows):
    fig, axes = plt.subplots(3, 2, figsize=(7.45, 7.3))
    fig.subplots_adjust(left=.102, right=.983, bottom=.087, top=.889, wspace=.33, hspace=.52)
    for j, (axis, (name, title, ylabel, count, ticks)) in enumerate(zip(axes.flat, PANELS, strict=True)):
        series = [r for r in rows if r["network"] == name]
        n, k = int(series[0]["N"]), int(series[0]["K"])
        b = [int(r["retained_sites"]) for r in series]
        if (len(b) != count or sorted(set(b)) != b or k not in b
                or any((int(r["N"]), int(r["K"])) != (n, k) for r in series)):
            raise ValueError("unexpected grid for " + name)
        x = [100 * size / n for size in b]
        axis.set_axisbelow(True)
        axis.grid(axis="y", color=GRID, lw=.55)
        axis.axvline(100*k/n, color=GREY, ls=(0, (3, 2)), lw=1.1, zorder=1)
        for key, colour, marker in (("rmse_network", BLUE, "o"), ("rmse_fixed", RED, "s")):
            y = [float(r[key]) for r in series]
            if not all(isfinite(v) and v > 0 for v in y):
                raise ValueError("all measured values must be plotted")
            axis.plot(x, y, color=colour, marker=marker, ms=3.55, lw=1.25,
                      markeredgewidth=.5, markeredgecolor="white")
        if ticks:
            axis.set_yscale("log")
            axis.set_yticks([v for v, _ in ticks], [t for _, t in ticks])
            axis.yaxis.set_minor_locator(mpl.ticker.NullLocator())
            axis.set_ylim([(18, 41000), (.085, 12), (2.2e-6, 2.8e-4)][j-3])
        else:
            axis.set_ylim(0, [10.3, 10.3, 6.5][j])
            axis.set_yticks(range(0, 11 if j < 2 else 7, 2))
        axis.set_xlim(0, 90)
        axis.set_xticks(range(0, 91, 15))
        axis.tick_params(axis="x", length=2.5)
        axis.tick_params(axis="y", length=0, pad=4, labelsize=7.4)
        axis.set_ylabel(ylabel, labelpad=5)
        axis.set_title("abcdef"[j] + "   " + title, loc="left", fontsize=9.2, weight="bold", pad=8)
        axis.text(1, 1.064, f"K = {k:,} of {n:,}", transform=axis.transAxes,
                  ha="right", va="bottom", fontsize=7.9, color=GREY)
    fig.legend(handles=[Line2D([], [], color=BLUE, marker="o", ms=4, lw=1.3, label="Whole network"),
                        Line2D([], [], color=RED, marker="s", ms=4, lw=1.3, label="Fixed evaluation sites"),
                        Line2D([], [], color=GREY, ls=(0, (3, 2)), lw=1.1, label="Sites retained = modes fitted")],
               loc="upper center", bbox_to_anchor=(.53, .995), frameon=False, ncol=3, columnspacing=2.8)
    fig.text(.54, .02, "Sites retained (% of network)", ha="center", color=INK, size=9)
    return fig


if __name__ == "__main__":
    with SOURCE.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    with mpl.rc_context(PAPER):
        figure = plot(rows)
        OUT.mkdir(exist_ok=False)
        for fmt in ("svg", "png"):
            with (OUT / ("observed_curves." + fmt)).open("xb") as stream:
                figure.savefig(stream, format=fmt, dpi=200, facecolor="white")
        plt.close(figure)
