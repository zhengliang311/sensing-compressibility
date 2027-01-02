"""Representation, graph alignment, placement and the causal decoder comparison."""
from ledger import read
from visual import (plt, panel, save, marker, domain_color, DOMAINS, NAVY, RED, TEAL,
                    PURPLE, SLATE, STONE, INK)
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Rectangle


def landscape(fig, rows):
    panel(fig, .012, .993, "a", f"Compressibility across {len(rows)} US and European panels")
    ax = fig.add_axes([.084, .636, .398, .307])
    ax.set(xscale="log", xlim=(.00022, .56), ylim=(-.115, 1.125), yticks=np.arange(0, 1.1, .2),
           xlabel=r"Effective rank fraction, $d_{\mathrm{eff}}/N$",
           ylabel=r"Bandwidth fraction, $K_{\mathrm{optw}}/N$")
    ax.set_xticks([.0005, .002, .01, .05, .2], ["0.0005", "0.002", "0.01", "0.05", "0.2"])
    ax.minorticks_off()
    ax.grid()
    points = {}
    area = 225
    for key, row in rows.items():
        xy = row["d_eff"] / row["n_supported"], row["K_optw"] / row["n_supported"]
        points[key] = xy
        ax.scatter(*xy, s=area * row["c_sigma"], color=domain_color(key), edgecolor="white",
                   linewidth=.28, alpha=.82, zorder=3)
    for x, y, label in [(.20, .52, "Low-rank grids\nand highways"), (.787, .17, "Heavy-tailed rivers"),
                        (.774, .957, "Near-floor air quality")]:
        ax.text(x, y, label, color="#79869B", ha="center", va="center", transform=ax.transAxes)
    # Label locations are in axes coordinates, independent of the unshifted measurements.
    for prefix, text, x, y in [
        ("simbench", "SimBench", .104, .24), ("webtris", "WebTRIS", .25, .035),
        ("pems", "PeMS", .28, .358), ("tamu_load", "TAMU load", .493, .07),
        ("tamu_voltage", "TAMU voltage", .47, .825), ("feederbw", "FeederBW", .53, .714),
        ("eea", "EEA", .853, .632), ("epa", "EPA", .93, .86),
        ("usgs_miss", "Mississippi", .448, .56), ("usgs_huc", "Ohio", .808, .46),
        ("hubeau", "Hub’Eau", .44, .447), ("lamah", "LamaH-CE", .818, .31)]:
        for k, xy in points.items():
            if k.startswith(prefix):
                ax.annotate("", xy, (x, y), textcoords="axes fraction",
                            arrowprops=dict(arrowstyle="-", shrinkB=2, color=STONE, lw=.52))
        ax.text(x, y, text, transform=ax.transAxes, va="center", ha="center", fontsize=7.8,
                zorder=4, bbox=dict(fc="white", ec="none", pad=.28))
    for i, (name, (color, _)) in enumerate(list(DOMAINS.items())[:-1]):
        ax.scatter(.039, .955-.071*i, s=16, color=color, transform=ax.transAxes)
        ax.text(.078, .955-.071*i, name, va="center", transform=ax.transAxes)
    ax.text(.014, .642, r"$c_\sigma$", va="center", transform=ax.transAxes)
    for j, value in enumerate((.05, .3, .6)):
        x = .103 + .168*j
        ax.scatter(x, .642, s=area*value, color=STONE, transform=ax.transAxes)
        ax.text(x+.048, .642, f"{value:g}", va="center", transform=ax.transAxes, fontsize=7.8)


NAMES = {
    "eea_germany_L0": "EEA Germany", "eea_west_central_eu_L1": "EEA W/C Europe",
    "epa_ca_L0": "EPA CA", "epa_west_us_L1": "EPA West", "feederbw_4ch_p_mean": "FeederBW P",
    "feederbw_4ch_s_mean": "FeederBW S", "lamah_ce_L0_q_aspub": "LamaH-CE",
    "lamah_ce_L0_q_qc_strict": "LamaH-CE strict", "pems_d4_all_mainline_L1": "PeMS L1",
    "pems_d4_fwy101_L0": "PeMS US 101", "simbench_L0": "SimBench L0",
    "simbench_L1": "SimBench L1", "tamu_load_N1125": "TAMU load",
    "tamu_voltage_N2000": "TAMU voltage", "usgs_huc05_L0_q": "Ohio HUC-05",
    "usgs_mississippi_L1_q": "Mississippi", "webtris_m25_L0": "M25",
    "webtris_m25_L0_cutoff_w6": "M25 alt. cutoff", "webtris_major_motorways_L1": "WebTRIS L1",
}


def alignment(fig, rows):
    data = {k: r["matched_rewiring"] for k, r in rows.items() if "delta_mean" in r["matched_rewiring"]}
    seeds, = {r["n_seeds"] for r in data.values()}
    panels = sorted(data, key=lambda k: -data[k]["delta_mean"])
    panel(fig, .507, .993, "b", f"Physical alignment against {seeds} matched rewires")
    ax = fig.add_axes([.65, .636, .336, .304])
    ax.set(ylim=(len(panels)-.45, -.55), xlim=(-.75, 28), xticks=range(0, 30, 5),
           xlabel="Retention gain (percentage points)")
    ax.set_yticks(range(len(panels)), [NAMES[k] for k in panels], fontsize=7.8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    nfirst = 0
    for i, k in enumerate(panels):
        d = data[k]
        top = round(d["empirical_p_value"]*(seeds+1)) == 1
        nfirst += top
        color, value = domain_color(k), d["delta_mean"] * 100
        ax.hlines(i, 0, value, color=color, lw=.85, alpha=.75)
        ax.scatter(value, i, s=16, fc=color if top else "white", ec=color, lw=.8, zorder=3)
    ax.legend(handles=[marker(f"Rank 1/{seeds+1}   ({nfirst}/{len(data)})", SLATE, size=4.4),
                       marker(r"$p>0.05$", SLATE, size=4.4, mfc="white")],
              loc="lower right", handlelength=1, borderaxespad=.55)
    fig.text(.984, .948, f"Rank 1, p = {1/(1+seeds):.4f}", ha="right", color=SLATE, fontsize=7.8)
    print(f"Fig 2b | first {nfirst}/{len(data)}, p={1/(seeds+1):.4f}, other",
          [NAMES[k] for k in panels if data[k]["empirical_p_value"] > .05])


METHODS = {
    "P2_phys": ("Physical A-optimal", NAVY, "o", "-"),
    "P2_std": ("Standardized A-optimal", RED, "s", "-"),
    "MI": ("MI greedy", TEAL, "^", "-"),
    "legacy_qr": ("Unweighted QR", PURPLE, "D", "--"),
    "random": ("Random", SLATE, "v", "--"),
}


def placement(fig):
    panel(fig, .012, .554, "c", "Service-aligned placement at sparse budgets")
    ohio = read(4, "usgs_huc05_L0_q/phase2b_results.json")["usgs_huc05_L0_q"]
    lamah = read(4, "lamah_ce_L0_q/phase2b_results.json")["lamah_ce_L0_q"]
    grid = read(4, "feederbw_L0/phase2b_results.json")["feederbw_L0_p"]
    rotations, = {r["scored_rotations"] for data in (ohio, lamah, grid) for r in data["rotation_summary"]}
    first = min(r["rotation"] for r in grid["rotations"])
    fig.text(.985, .536, f"{rotations} rotations · reverse export uses rotation {first}",
             ha="right", color=SLATE)
    facets = [("Ohio Basin", ohio, False), ("LamaH-CE", lamah, False),
              ("FeederBW P", grid, False), ("FeederBW P · reverse export", grid, True)]
    axes = []
    for idx, (title, data, export) in enumerate(facets):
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
        ax = fig.add_axes([.073+.231*idx, .309, .213, .144], sharey=axes[0] if axes else None)
        axes.append(ax)
        ax.set_title(title, fontsize=8.8, pad=4)
        ax.set(xlim=(1, 74), xticks=[5, 20, 50, 70], ylim=(.3, 1.62), yticks=np.arange(.4, 1.61, .4))
        ax.axvspan(5, 20, color="#F1F4F7", lw=0, zorder=-2)
        ax.grid(axis="y")
        if idx:
            ax.tick_params(labelleft=False, axis="y", length=0)
        else:
            ax.set_ylabel("Physical RMSE ratio")
        for j, (label, color, marker, style) in enumerate(METHODS.values()):
            ax.plot(x, raw[j] / denominator, label=label, color=color, marker=marker,
                    markersize=3, markeredgewidth=.34, markeredgecolor="white",
                    lw=1.15 if j == 0 else 1., ls=style, zorder=7 - j)
        if idx == 0:
            fig.legend(*ax.get_legend_handles_labels(), ncol=len(METHODS),
                       loc="center", bbox_to_anchor=(.506, .508), columnspacing=1.6,
                       handlelength=1.85, handletextpad=.45)
        wins = np.sum(raw[0] < raw[1:].min(axis=0))
        print(f"Fig 2c | {title} b={budgets} physical wins={wins}/{len(budgets)} "
              f"random reference={denominator} RMSE {raw[0].tolist()}")
    fig.text(.525, .263, "Sites retained (%)     ·     RMSE relative to random placement at the smallest budget",
             va="center", ha="center", fontsize=8.5)


def attention(fig):
    sweep = read(9, "stage3c2_option_a_d4_compact_summary.json")
    audit = read(10, "stage3c_reporting_sidecar.json")["D4_signed_readout"]
    panel(fig, .012, .232, "d", "Causal decoding · RMSE change from the better linear decoder (D1 or D3), %")
    fig.text(.986, .214, f"{sweep['total_d4_fits']} GPU fits", ha="right", color=SLATE)
    names = {"lamah_ce_L0_q_aspub": "LamaH-CE", "pems_d4_fwy101_L0": "PeMS",
             "epa_ca_L0": "EPA CA", "feederbw_4ch_p_mean": "FeederBW P"}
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
            print(f"Fig 2d | {name} b={b} linear={linear} changes (%) {dict(zip(variants, change))}")
        signed[name] = f"{wins}/{len(budgets)}"
    assert d3_wins == audit["d3_wins_epa_feederbw"]
    nwin = sum(delta[0] < 0 for _, delta in cells)
    assert nwin == audit["wins_vs_best_linear"]["D4_signed_readout"]
    print(f"Fig 2d | {sweep['total_d4_fits']} fits, signed wins {nwin}/{len(cells)} {signed}, "
          f"D3 air/power {d3_wins}/{audit['d3_epa_feederbw_cells']}")
    ax = fig.add_axes([.217, .047, .769, .118], xlim=(0, len(cells)), ylim=(len(variants), 0))
    ax.set_axis_off()
    scale = TwoSlopeNorm(vmin=-15, vcenter=0, vmax=25)
    cmap = LinearSegmentedColormap.from_list("errors", ["#006F62", "#F9FBFC", "#AD4207"])
    for j, (b, delta) in enumerate(cells):
        for i, value in enumerate(delta):
            t = scale(np.clip(value, scale.vmin, scale.vmax))
            ax.add_patch(Rectangle((j, i), 1, 1, fc=cmap(t), ec="white", lw=.8))
            ax.text(j+.5, i+.5, f"{value:+.1f}".replace("-", "−"), ha="center", va="center",
                    color="white" if value >= 20 or value <= -10 else INK)
        ax.text(j+.5, len(variants)+.59, b, va="center", ha="center")
    for i, name in enumerate(variants.values()):
        ax.text(-.2, i+.5, name, ha="right", va="center")
    ax.text(-.2, len(variants)+.59, r"Sensors, $b$", ha="right", va="center", fontsize=8.5)
    group = len(cells) // len(names)
    for j, name in enumerate(names.values()):
        if j:
            ax.axvline(j*group, color="white", lw=3)
        ax.text((j+.5)*group, -.62, name, ha="center", va="center", fontsize=8.8)


def generate():
    fig = plt.figure(figsize=(7.2, 7.2))
    rows = read(8, "l0_l1_20panel_compact_summary.json")
    landscape(fig, rows)
    alignment(fig, rows)
    placement(fig)
    attention(fig)
    save(fig, "fig2_representation_placement_d4")
