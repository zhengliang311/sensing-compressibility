"""Nature Communications figure style.

Enforces: Arial 5-7pt, 600 dpi, Okabe-Ito colour-blind palette, editable text
(pdf.fonttype=42) so Illustrator can ungroup fonts during post-production.
"""

from __future__ import annotations

import matplotlib.pyplot as plt

# Okabe-Ito palette (colour-blind safe)
OKABE_ITO = [
    "#0072B2",  # blue
    "#E69F00",  # orange
    "#009E73",  # green
    "#CC79A7",  # pink
    "#F0E442",  # yellow
    "#56B4E9",  # sky
    "#D55E00",  # vermilion
    "#000000",  # black
]


def mm_to_inch(mm: float) -> float:
    return mm / 25.4


WIDTH_SINGLE_COL = mm_to_inch(89)
WIDTH_DOUBLE_COL = mm_to_inch(183)


def set_nature_style() -> None:
    """Apply Nature-Communications figure rcparams globally."""
    plt.rcParams.update(
        {
            "font.family": "Arial",
            "font.size": 7,
            "axes.labelsize": 7,
            "axes.titlesize": 8,
            "xtick.labelsize": 6,
            "ytick.labelsize": 6,
            "legend.fontsize": 6,
            "legend.frameon": False,
            "lines.linewidth": 1.0,
            "lines.markersize": 3.0,
            "axes.linewidth": 0.5,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "xtick.major.width": 0.5,
            "ytick.major.width": 0.5,
            "xtick.major.size": 2.5,
            "ytick.major.size": 2.5,
            "savefig.dpi": 600,
            "savefig.bbox": "tight",
            "savefig.transparent": False,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
            "axes.prop_cycle": plt.cycler(color=OKABE_ITO),
        }
    )
