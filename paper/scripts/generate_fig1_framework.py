"""Render the conceptual overview in points, retaining editable text in SVG."""
import json
from datetime import date, timedelta
import sys
sys.dont_write_bytecode = True

from ledger import FIGURES, read
from visual import plt, INK, SLATE, GREY, save
from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Circle, Rectangle


def icon(ax, kind, x, y, color):
    # Schematic glyphs, with positions in printer's points.
    def line(nodes, **kwargs):
        ax.plot([x + i for i, _ in nodes], [y + j for _, j in nodes],
                color=color, lw=1.35, solid_capstyle="round", **kwargs)

    if kind == "spectrum":
        for i in range(8):
            h = 28 * .67 ** i
            ax.add_patch(Rectangle((x - 25 + i * 6.5, y + 13 - h), 4.8, h,
                                   fc=color, alpha=1 - i * .075))
    elif kind == "network":
        nodes = [(-27, -4), (-6, -13), (-9, 11), (10, 2), (28, -9), (29, 12)]
        for i, j in [(0, 1), (0, 2), (1, 3), (2, 3), (3, 4), (3, 5)]:
            p, q = [(x + nodes[k][0], y + nodes[k][1]) for k in (i, j)]
            ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=7,
                                         color=color, shrinkA=3, shrinkB=3, lw=1))
        for i, j in nodes:
            ax.add_patch(Circle((x + i, y + j), 2.6, fc=color))
    elif kind == "traces":
        samples = [(-29, 9), (-17, 2), (-6, 6), (6, -13), (17, -3), (29, -8)]
        line(samples, marker="o", ms=3.6)
        line([(i, j + (4 if k % 2 else -4)) for k, (i, j) in enumerate(samples)],
             ls="--", alpha=.65)
    elif kind == "coverage":
        ax.add_patch(Rectangle((x - 26, y + 2), 23, 12, fc=color, alpha=.19))
        line([(-26, -14), (-26, 14), (28, 14)], alpha=.45)
        line([(-20, -12), (-14, -4), (-5, 4), (7, 8), (24, 10)], marker="o", ms=3.6)


def generate():
    spec = json.loads((FIGURES / "specs/fig1_spec.json").read_text(encoding="utf-8"))
    dev = read(8, "l0_l1_20panel_compact_summary.json")
    roster = read(8, "stage3b_roster_summary.json")
    scale = roster["prior_use_crosswalk_summary"]
    counts = [x["n_supported"] for group in roster["sampling_frame"].values()
              for k, x in group["site_counts"].items() if k in scale]
    extra = sum(k.startswith("webtris_m25_L0_cutoff") for k in dev)
    au = read(13, "tier1a_freeze_diagnostics_compact.json")
    years = read(13, "tier1a_2018_2021_census_summary.json")["authorized_years"]
    first, pooled = au["evaluation_blocks_first_last"]
    start, end = map(date.fromisoformat, pooled)
    block_days = (date.fromisoformat(first[1]) - start).days
    rivers = read(17, "stage1_custodian/custodian_acquisition_receipt.json")["panels"]
    spans = [tuple(map(date.fromisoformat, r["dates"])) for r in rivers.values()]
    data = dict(distinct=len(dev)-extra, extra=extra, scale=len(scale), supported=max(counts),
                stations=au["eligible_count"], fields=len({r["variable"] for r in au["level1_predictions_compact"]}),
                train_start=years[0], train_end=years[-1], eval_start=start.year,
                eval_end=(end-timedelta(days=1)).year, rivers=len(rivers),
                gauges=max(r["station_count"] for r in rivers.values()),
                days=max((b-a).days+1 for a, b in spans))
    for row in spec["studies"]:
        row["lines"] = [line.format(**data) for line in row["lines"]]
    risk = spec["quantities"][-1]
    risk["lines"] = [line.format(block_days=block_days) for line in risk["lines"]]
    fig = plt.figure(figsize=spec["size_inches"])
    w, h = 72 * fig.get_size_inches()
    ax = fig.add_axes([0, 0, 1, 1], xlim=(0, w), ylim=(h, 0))
    ax.set_axis_off()
    layout = spec["layout"]
    m, gap = layout["margin"], layout["gap"]

    def label(x, y, s, size=9.2, color=INK, bold=False, align="center"):
        ax.text(x, y, s, ha=align, va="center", size=size, color=color,
                weight="bold" if bold else "normal", linespacing=1.18)

    def box(x, y, width, height, card):
        ax.add_patch(FancyBboxPatch((x, y), width, height, boxstyle="round,pad=0,rounding_size=5",
                                    fc=card["fill"], ec=card["color"], lw=.85))

    for (letter, text), y in zip(spec["panels"], (m + 7, layout["design_top"] + 7)):
        label(m, y, letter, 11, bold=True, align="left")
        label(m + 18, y, text, 9.5, bold=True, align="left")

    weights = layout["card_weights"]
    unit = (w - 2 * m - (len(weights) - 1) * gap) / sum(weights)
    x = m
    y, height = layout["card_top"], layout["card_height"]
    for i, card in enumerate(spec["quantities"]):
        width = unit * weights[i]
        cx = x + width / 2
        box(x, y, width, height, card)
        label(cx, y + 20, "\n".join(card["title"]), 10, bold=True)
        icon(ax, card["icon"], cx, y + 55, card["color"])
        for j, line in enumerate(card["lines"]):
            label(cx, y + 84 + 14 * j, line)
        if i:
            ax.add_patch(FancyArrowPatch((x - gap + 1, y + 55), (x - 1, y + 55),
                                         color=SLATE, arrowstyle="-|>", lw=1.05,
                                         mutation_scale=8, shrinkA=0, shrinkB=0))
        x += width + gap
    label(w / 2, y + height + 13, spec["link_note"], 9.2, SLATE)
    ax.plot([m, w - m], [layout["design_top"] - 6] * 2, color=GREY, lw=.7)
    rh = layout["row_height"]
    for i, row in enumerate(spec["studies"]):
        top = layout["row_top"] + (rh + layout["row_gap"]) * i
        cy = top + rh / 2
        box(m, top, w - 2 * m, rh, row)
        ax.add_patch(Circle((m + 19, cy), 10, color=row["color"]))
        label(m + 19, cy, row["label"], 9.2, "white", True)
        label(m + 37, cy, "\n".join(row["region"]), 9.5, bold=True, align="left")
        ax.plot([m + 119] * 2, [top + 8, top + rh - 8], color=row["color"], lw=.65)
        label(m + 132, top + 12, row["title"], 9.7, bold=True, align="left")
        for j, line in enumerate(row["lines"]):
            label(m + 132, top + 27 + j * 12, line, align="left")
    fig.savefig(FIGURES / "fig1_framework.svg", metadata={"Date": None})
    save(fig, "fig1_framework")
    print("Fig 1a", [c["title"] for c in spec["quantities"]])
    print("Fig 1b", [r["lines"] for r in spec["studies"]])


if __name__ == "__main__":
    generate()
