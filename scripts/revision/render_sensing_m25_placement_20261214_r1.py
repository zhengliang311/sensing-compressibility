"""M25 placement errors: display the 99 observed losses using published order statistics."""
import csv
from math import isclose

from scripts.revision.render_sensing_mechanism_panels_20261213_r1 import (
    BLUE, RED, GREY, INK, GRID, PAPER, ROOT, VIEWS, Line2D, mpl, plt,
)
from matplotlib.ticker import NullLocator

DATA = ROOT / "manuscript/working/source_data"
OUT = ROOT / "figures/revision/m25_placement_20261214_r1"
RANKS = (1, 25, 50, 75, 99)


def rows():
    primary = {}
    with (DATA / "m25_placement_window.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["comparator"] == "uniform_random_mean":
                primary[r["evaluation_set"], int(r["retained_sites"])] = r
    by_view = {v: {} for v in VIEWS}
    with (DATA / "m25_random_placements.csv").open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            view, k = r["evaluation_set"], int(r["retained_sites"])
            pair = primary.pop((view, k))
            ranks = [float(r[f"mse_rank_{i}"]) for i in RANKS]
            mean, fitted = float(r["mean_mse"]), float(pair["multilayer_mse"])
            # The source averages member losses and daily SSE in different orders.
            if (k in by_view[view] or not isclose(mean, float(pair["comparator_mse"]), rel_tol=1e-14)
                    or ranks != sorted(ranks) or min(ranks[0], fitted) <= 0):
                raise ValueError("M25 matched loss or rank mismatch")
            by_view[view][k] = ranks, mean, fitted, int(r["random_mse_lower"])
    if primary or len(by_view[VIEWS[0]]) != 16 or by_view[VIEWS[0]].keys() != by_view[VIEWS[1]].keys():
        raise ValueError("Expected the same 16 retained counts in both views")
    return by_view


def plot(data):
    fig = plt.figure(figsize=(7.4, 5.55))
    keys = [
        Line2D([], [], marker="o", color=BLUE, linestyle="none", ms=5.1, label="Multilayer"),
        Line2D([], [], marker="D", color=RED, linestyle="none", ms=4, label="Random mean"),
        Line2D([], [], marker="|", color=INK, linestyle="none", ms=9, mew=1.15, label="Median"),
        Line2D([], [], color="#AEC4CC", lw=5, label="Ranks 25–75"),
        Line2D([], [], color=GREY, lw=.65, label="Range"),
    ]
    fig.legend(handles=keys, ncol=5, loc="upper center", bbox_to_anchor=(.5, .999),
               frameon=False, columnspacing=1.85, handletextpad=.5, handlelength=1.5)
    for i, (view, title, limits, ticks) in enumerate((
            (VIEWS[0], "Entire network", (100, 1e15), (2, 4, 6, 8, 10, 12, 14)),
            (VIEWS[1], "Fixed evaluation sites", (500, 2e6), (3, 4, 5, 6)))):
        ax = fig.add_axes([.089 + i*.482, .129, .346, .731])
        ax.set_xscale("log")
        ax.set_xlim(limits)
        ax.set_xticks([10**power for power in ticks])
        ax.xaxis.set_minor_locator(NullLocator())
        ax.set_ylim(15.55, -.55)
        ax.grid(axis="x", which="major", lw=.45, color=GRID)
        ordered = sorted(data[view])
        ax.set_yticks(range(len(ordered)), [str(k) for k in ordered])
        ax.tick_params(axis="y", length=0, pad=5, labelsize=7.6)
        ax.tick_params(axis="x", length=3, pad=4)
        ax.set_xlabel("MSE [(vehicles per 15 min)²]", labelpad=5)
        ax.text(-.196, 1.087, "ab"[i], weight="bold", size=11, transform=ax.transAxes)
        ax.text(-.113, 1.087, title, weight="bold", size=9.2, transform=ax.transAxes)
        for x, label in ((-.079, "Sites"), (1.087, "Lower\nof 99")):
            ax.text(x, 1.017, label, weight="bold", size=7.3, color=GREY,
                    transform=ax.transAxes, ha="center", va="bottom")
        for y, k in enumerate(ordered):
            (low, q1, med, q3, high), mean, fitted, lower = data[view][k]
            if k in (492, 520):
                ax.axhspan(y - .5, y + .5, color="#ECF3F5", lw=0, zorder=-1)
            ax.hlines(y, low, high, color=GREY, lw=.7)
            ax.hlines(y, q1, q3, color="#AEC4CC", lw=5.2)
            ax.plot(med, y, "|", color=INK, mew=1.1, ms=8.6)
            ax.plot(mean, y - .13, "D", color=RED, mec="white", mew=.55, ms=4.65)
            ax.plot(fitted, y + .13, "o", color=BLUE, mec="white", mew=.55, ms=5.55)
            ax.text(1.087, y, str(lower), ha="center", va="center", size=7.6,
                    transform=ax.get_yaxis_transform(), weight="bold" if k in (492, 520) else "normal")
    return fig


def render():
    data = rows()
    with mpl.rc_context(PAPER):
        fig = plot(data)
        OUT.mkdir(parents=True, exist_ok=False)
        for fmt in ("png", "svg"):
            with (OUT / ("m25_placement." + fmt)).open("xb") as f:
                fig.savefig(f, format=fmt, dpi=240, facecolor="white")
        plt.close(fig)
    print("M25 deployment sizes by view:", *(len(data[v]) for v in VIEWS))


if __name__ == "__main__":
    render()
