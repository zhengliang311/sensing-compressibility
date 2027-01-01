"""Figure 2. Representation, sensor placement and nonlinear decoding."""
from ledger import read
from visual import plt, panel, save, NAVY, RED, TEAL, AMBER, PURPLE, SLATE
import numpy as np
from matplotlib.colors import to_rgb
from matplotlib.patches import Rectangle


DOMAINS = {
    "Traffic": (NAVY, ("webtris", "pems")),
    "Air quality": (PURPLE, ("eea", "epa")),
    "Synthetic grids": (RED, ("tamu", "simbench")),
    "German LV feeders": (AMBER, ("feederbw",)),
    "River hydrology": (TEAL, ("lamah", "hubeau", "usgs")),
}

# Label anchors in axes fractions. Lines point to the original, unjittered data.
CALLOUTS = [
    ("SimBench L1", .087, .31, "simbench_L1"),
    ("WebTRIS L1", .227, .70, "webtris_major_motorways_L1"),
    ("WebTRIS L0", .327, .39, "webtris_m25"),
    ("PeMS L1", .25, .22, "pems_d4_all_mainline_L1"),
    ("TAMU load", .552, .098, "tamu_load"),
    ("France (Hub’Eau)", .37, .54, "hubeau"),
    ("LamaH-CE", .50, .67, "lamah"),
    ("Mississippi", .647, .775, "usgs_mississippi"),
    ("US HUC-05", .783, .416, "usgs_huc05"),
    ("TAMU voltage", .545, .872, "tamu_voltage"),
    ("German LV (P, S)", .774, .948, "feederbw"),
    ("EEA", .858, .627, "eea"),
    ("EPA", .967, .770, "epa"),
]


def landscape(fig):
    rows = read(8, "l0_l1_20panel_compact_summary.json")
    panel(fig, .011, .987, "a", f"Signal compressibility and graph bandwidth across {len(rows)} development entries")
    ax = fig.add_axes([.08, .718, .69, .229])
    ax.set_xscale("log")
    ax.set(xlim=(.00023, .52), ylim=(-.04, 1.035), yticks=np.arange(0, 1.1, .2),
           xlabel=r"Effective rank fraction, $d_{\mathrm{eff}}/N$",
           ylabel=r"Bandwidth fraction, $K_{\mathrm{optw}}/N$")
    ticks = [.0005, .001, .003, .01, .03, .1, .3]
    ax.set_xticks(ticks, [f"{tick:g}" for tick in ticks])
    ax.minorticks_off()
    area = 250
    points = {}
    for key, row in rows.items():
        n = row["n_supported"]
        xy = row["d_eff"] / n, row["K_optw"] / n
        color = next(color for color, prefixes in DOMAINS.values() if key.startswith(prefixes))
        cs = row["c_sigma"]
        points[key] = xy
        ax.scatter(*xy, s=area * cs, color=color, edgecolor="white", linewidth=.25,
                   alpha=.81, zorder=3)
    for label, x, y, prefix in CALLOUTS:
        matches = [xy for key, xy in points.items() if key.startswith(prefix)]
        if prefix in ("webtris_m25", "lamah"):
            label += f" ({len(matches)})"
        for xy in matches:
            ax.annotate("", xy, (x, y), textcoords="axes fraction",
                        arrowprops=dict(arrowstyle="-", shrinkB=1.5, color=SLATE, lw=.52))
        ax.text(x, y, label, transform=ax.transAxes, ha="center", va="center",
                fontsize=9.4, zorder=4, bbox=dict(facecolor="white", edgecolor="none", pad=.4))
    key = fig.add_axes([.785, .718, .21, .229], xlim=(0, 1), ylim=(0, 1))
    key.set_axis_off()
    for i, (domain, (color, _)) in enumerate(DOMAINS.items()):
        y = .941 - i * .119
        key.scatter(.084, y, s=35, color=color)
        key.text(.176, y, domain, va="center", fontsize=9.4)
    key.text(.015, .288, r"Variance conc., $c_\sigma$", fontsize=9.4)
    for x, cs in zip([.13, .47, .81], [.05, .25, .6]):
        key.scatter(x, .163, s=area * cs, color=SLATE, edgecolor="white", linewidth=.25)
        key.text(x, .056, f"{cs:.2f}", va="top", ha="center", fontsize=9.4)
    print("Fig 2a | N, d_eff, K_optw, c_sigma")
    for k, r in rows.items():
        print(f"  {k} {r['n_supported']} {r['d_eff']} {r['K_optw']} {r['c_sigma']}")


METHODS = {
    "P2_phys": ("Physical A-optimal", NAVY, "o", "-"),
    "P2_std": ("Standardized A-optimal", RED, "s", "-"),
    "MI": ("MI greedy", TEAL, "^", "-"),
    "legacy_qr": ("Unweighted QR", PURPLE, "D", "--"),
    "random": ("Random", SLATE, "v", "--"),
}


def placement(fig):
    panel(fig, .011, .634, "b", "Sensor placement and physical error")
    ohio = read(4, "usgs_huc05_L0_q/phase2b_results.json")["usgs_huc05_L0_q"]
    lamah = read(4, "lamah_ce_L0_q/phase2b_results.json")["lamah_ce_L0_q"]
    grid = read(4, "feederbw_L0/phase2b_results.json")["feederbw_L0_p"]
    rotations, = {r["scored_rotations"] for data in (ohio, lamah, grid)
                  for r in data["rotation_summary"]}
    first = min(r["rotation"] for r in grid["rotations"])
    fig.text(.988, .618, f"Mean of {rotations} rotations except for export (rotation {first})",
             ha="right", va="center", fontsize=9.4, color=SLATE)
    facets = [("Ohio Basin (HUC-05)", ohio, False, .08), ("LamaH-CE", lamah, False, .303),
              ("FeederBW P · overall", grid, False, .557), ("FeederBW P · export", grid, True, .78)]
    for idx, (title, data, export, left) in enumerate(facets):
        if export:
            # Only the first rotation was scored separately for reverse power.
            rows = [r for r in data["domain_diagnostics"]["signed_flow_regimes"]
                    if r["regime"] == "reverse_export_lt_0"]
            field = "rmse"
        else:
            rows, field = data["rotation_summary"], "equal_weight_rmse"
        budgets = sorted({r["requested_b"] for r in rows})
        assert not any(r["capacity_capped"] for r in rows)
        x = 100 * np.array(budgets) / data["parameters"]["n_supported"]
        raw = np.array([[next(r[field] for r in rows if r["placement"] == m
                              and r["requested_b"] == b) for b in budgets] for m in METHODS])
        # A fixed denominator for each facet preserves the shapes and rankings.
        denominator = raw[list(METHODS).index("random"), 0]
        ax = fig.add_axes([left, .365, .20, .156])
        ax.set_title(title, fontsize=9.5, pad=4)
        ax.set(xlim=(2, 73), xticks=[5, 20, 30, 50, 70])
        ax.tick_params(axis="x", pad=2, labelrotation=0)
        if idx < 2:
            ax.set(ylim=(.30, 1.62), yticks=[.4, .8, 1.2, 1.6])
        else:
            ax.set(ylim=(.55, 1.08), yticks=[.6, .8, 1.0])
        if idx % 2:
            ax.tick_params(labelleft=False)
        if idx == 0:
            ax.set_ylabel("Physical RMSE ratio")
        for j, (label, color, marker, style) in enumerate(METHODS.values()):
            ax.plot(x, raw[j] / denominator, label=label, color=color, marker=marker,
                    markersize=3.2, markeredgewidth=.34, markeredgecolor="white",
                    lw=1.35 if j == 0 else 1., ls=style, zorder=7 - j)
        if idx == 0:
            fig.legend(*ax.get_legend_handles_labels(), ncol=len(METHODS),
                       loc="center", bbox_to_anchor=(.512, .579), columnspacing=1.6,
                       handlelength=1.85, handletextpad=.45)
        wins = np.sum(raw[0] < raw[1:].min(axis=0))
        print(f"Fig 2b | {title} b={budgets} physical wins={wins}/{len(budgets)} "
              f"random reference={denominator} RMSE {raw[0].tolist()}")
    fig.text(.53, .308, r"Sensors retained, $100b/N$ (%)     ·     RMSE relative to random placement at the smallest budget",
             va="center", ha="center", fontsize=9.6)


def attention(fig):
    sweep = read(9, "stage3c2_option_a_d4_compact_summary.json")
    audit = read(10, "stage3c_reporting_sidecar.json")["D4_signed_readout"]
    panel(fig, .011, .279, "c", "RMSE change (%) relative to the better linear decoder (D1 or D3)")
    fig.text(.985, .264, f"{sweep['total_d4_fits']} attention fits", ha="right",
             va="center", color=SLATE)
    names = {"lamah_ce_L0_q_aspub": "LamaH-CE", "pems_d4_fwy101_L0": "California PeMS",
             "epa_ca_L0": "US EPA (CA)", "feederbw_4ch_p_mean": "FeederBW P"}
    variants = {"D4_signed_readout": "Signed-readout attention", "D4_full": "Softmax attention",
                "D4_temporal_only": "Temporal-only", "D4_topology_constrained": "Topology-constrained"}
    cells = []
    signed = {}
    d3_wins = 0
    for key, name in names.items():
        budgets = sweep["panels"][key]["budgets"]
        wins = 0
        for b in sorted(budgets, key=int):
            row = budgets[b]
            linear, d4 = row["best_linear"], row["natural_d4_mean_rmse"]
            change = [100 * (d4[k] / linear["rmse"] - 1) for k in variants]
            wins += change[0] < 0
            if key.startswith(("epa", "feederbw")):
                d3_wins += linear["model"].startswith("D3") and linear["rmse"] < min(d4.values())
            cells.append((b, change))
            print(f"Fig 2c | {name} b={b} linear={linear} changes (%) {dict(zip(variants, change))}")
        signed[name] = f"{wins}/{len(budgets)}"
    assert d3_wins == audit["d3_wins_epa_feederbw"]
    nwin = sum(delta[0] < 0 for _, delta in cells)
    assert nwin == audit["wins_vs_best_linear"]["D4_signed_readout"]
    print(f"Fig 2c | {sweep['total_d4_fits']} fits, signed wins {nwin}/{len(cells)} {signed}, "
          f"D3 air/power {d3_wins}/{audit['d3_epa_feederbw_cells']}")
    fig.text(.048, .231,
             f"Signed readout improves {nwin}/{len(cells)} cells (LamaH-CE {signed['LamaH-CE']}, "
             f"PeMS {signed['California PeMS']}). D3 wins {d3_wins}/{audit['d3_epa_feederbw_cells']} "
             "on air quality and power.", color=SLATE, va="center")
    ax = fig.add_axes([.24, .051, .747, .133], xlim=(0, len(cells)), ylim=(len(variants), 0))
    ax.set_axis_off()
    for j, (b, delta) in enumerate(cells):
        for i, value in enumerate(delta):
            # A smooth saturation keeps small changes visible over a broad range.
            hue = np.array(to_rgb(TEAL if value < 0 else RED))
            fade = .08 + .53 * (1 - np.exp(-abs(value) / 12))
            shade = (1 - fade) + fade * hue
            ax.add_patch(Rectangle((j, i), 1, 1, facecolor=shade, edgecolor="white", lw=.9))
            ax.text(j + .5, i + .5, f"{value:+.1f}".replace("-", "−"), ha="center",
                    va="center", weight="bold" if i == 0 else "normal", fontsize=9.4)
        ax.text(j + .5, len(variants) + .57, b, va="center", ha="center", fontsize=9.4)
    for i, variant in enumerate(variants.values()):
        ax.text(-.17, i + .5, variant, ha="right", va="center",
                weight="bold" if i == 0 else "normal", fontsize=9.4)
    ax.text(-.17, len(variants) + .57, r"Sensors, $b$", ha="right", va="center", fontsize=9.6)
    group = len(cells) // len(names)
    for j, name in enumerate(names.values()):
        if j:
            ax.axvline(j * group, color="white", lw=3)
        ax.text((j + .5) * group, -.52, name, ha="center", va="center", weight="bold", fontsize=9.5)


def generate():
    fig = plt.figure(figsize=(7.08, 6.65))
    landscape(fig)
    placement(fig)
    attention(fig)
    save(fig, "fig2_representation_placement_d4")
