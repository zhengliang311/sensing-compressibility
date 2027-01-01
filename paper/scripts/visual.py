"""Shared double-column typography and vector output."""
import atexit
import os
from shutil import rmtree

from ledger import FIGURES

# Inherit the project directory's write permissions for the font cache.
_cache = FIGURES / f".mpl-{os.getpid()}"
_cache.mkdir(parents=True)
atexit.register(rmtree, _cache)
os.environ["MPLCONFIGDIR"] = str(_cache)
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

NAVY, RED, TEAL, AMBER = "#1F4E79", "#D55E00", "#009E73", "#E69F00"
PURPLE, SKY, SLATE, GREY = "#7A5195", "#56B4E9", "#4A5568", "#CBD5E1"
INK = "#172D42"
mpl.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9.5, "text.color": INK,
    "mathtext.fontset": "dejavusans", "axes.labelsize": 9.6,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.labelcolor": INK,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.linewidth": .6, "axes.edgecolor": SLATE, "axes.axisbelow": True,
    "axes.grid": True, "grid.linestyle": "--", "grid.color": SLATE,
    "grid.linewidth": .5, "grid.alpha": .25, "legend.frameon": False,
    "legend.fontsize": 9.4, "legend.title_fontsize": 9.6,
    "xtick.labelsize": 9.4, "ytick.labelsize": 9.4,
    "xtick.color": SLATE, "ytick.color": SLATE,
    "xtick.major.size": 2.5, "ytick.major.size": 2.5,
    "xtick.major.width": .6, "ytick.major.width": .6,
    "pdf.fonttype": 42, "svg.fonttype": "none", "svg.hashsalt": "sensing",
    "figure.dpi": 150, "savefig.dpi": 150, "figure.facecolor": "white",
})


def panel(fig, x, y, letter, title):
    fig.text(x, y, letter, va="top", weight="bold", fontsize=11)
    fig.text(x + .036, y - .004, title, va="top", weight="bold", fontsize=10)


def save(fig, stem):
    fig.savefig(FIGURES / f"{stem}.pdf", metadata={"CreationDate": None})
    fig.savefig(FIGURES / f"{stem}.png", dpi=150)
    plt.close(fig)
