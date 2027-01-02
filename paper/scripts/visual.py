"""Print styles and output shared by the five main figures."""
import atexit
import os
from shutil import rmtree

from ledger import FIGURES

_cache = FIGURES / f".mpl-{os.getpid()}"
_cache.mkdir(parents=True)
atexit.register(rmtree, _cache)
os.environ["MPLCONFIGDIR"] = str(_cache)
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

NAVY, TEAL, RED, PURPLE, AMBER = "#0072B2", "#009E73", "#D55E00", "#5E4FA2", "#CC8900"
INK, SLATE, STONE, GREY = "#1A202C", "#4A5568", "#94A3B8", "#CBD5E1"
DOMAINS = {
    "Traffic": (NAVY, ("webtris", "pems")),
    "Air quality": (TEAL, ("eea", "epa")),
    "Power grids": (RED, ("tamu", "simbench", "feederbw")),
    "River hydrology": (PURPLE, ("lamah", "hubeau", "usgs")),
    "Meteorology": (AMBER, ("air_temperature", "sea_level_pressure", "sustained_wind_speed")),
}
mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Helvetica", "DejaVu Sans"],
    "font.size": 9.7, "text.color": INK, "mathtext.fontset": "dejavusans",
    "axes.labelsize": 10.0, "axes.titlesize": 10.4, "axes.titleweight": "normal",
    "axes.labelcolor": INK, "axes.titlecolor": INK, "axes.labelpad": 2.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .65,
    "axes.edgecolor": "#2D3748", "axes.axisbelow": True, "axes.grid": False,
    "grid.color": "#E2E8F0", "grid.linewidth": .45, "grid.alpha": .65,
    "legend.frameon": False, "legend.fontsize": 9.4, "legend.title_fontsize": 9.4,
    "legend.columnspacing": 1.15, "legend.handletextpad": .4, "legend.borderpad": .1,
    "xtick.labelsize": 9.5, "ytick.labelsize": 9.5, "xtick.color": SLATE, "ytick.color": SLATE,
    "xtick.major.size": 2.6, "ytick.major.size": 2.6, "xtick.major.pad": 2.5,
    "ytick.major.pad": 2.5, "xtick.major.width": .6, "ytick.major.width": .6,
    "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "sensing",
    "figure.dpi": 180, "savefig.dpi": 180, "figure.facecolor": "white",
})


def domain_color(key):
    return next(c for c, prefixes in DOMAINS.values() if key.startswith(prefixes))


def marker(label, color, shape="o", size=5.2, **kwargs):
    return Line2D([], [], label=label, marker=shape, ms=size, color=color,
                  ls="none", mew=.75, **kwargs)


def panel(fig, x, y, letter, title):
    fig.text(x, y, letter, va="top", weight="bold", fontsize=11.8)
    fig.text(x + .031, y - .002, title, va="top", fontsize=10.2)


def save(fig, stem):
    fig.savefig(FIGURES / f"{stem}.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / f"{stem}.png", dpi=180)
    if stem == "fig1_framework":
        fig.savefig(FIGURES / f"{stem}.svg", metadata={"Date": None})
    print(f"{stem} | {fig.get_figwidth():g} x {fig.get_figheight():g} in | PDF, 180 dpi PNG"
          + (", SVG" if stem == "fig1_framework" else ""))
    plt.close(fig)
