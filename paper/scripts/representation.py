"""Representation, graph alignment, placement and the causal decoder comparison."""
from ledger import read
from visual import (plt, panel, save, marker, domain_color, DOMAINS, NAVY, RED, TEAL,
                    PURPLE, SLATE, STONE, INK)
import numpy as np
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.patches import Rectangle


def landscape(fig, rows):
    panel(fig, .012, .992, "a", f"Compressibility across {len(rows)} US & EU entries")
    ax = fig.add_axes([.088, .636, .392, .304])
    ax.set(xscale="log", xlim=(.00022, .56), ylim=(-.115, 1.125), yticks=np.arange(0, 1.1, .2),
           xlabel=r"Effective rank fraction, $d_{\mathrm{eff}}/N$",
           ylabel=r"Bandwidth fraction, $K_{\mathrm{optw}}/N$")
    ax.set_xticks([.0005, .002, .01, .05, .2], ["0.0005", "0.002", "0.01", "0.05", "0.2"])
    ax.minorticks_off()
    ax.grid()
    points = {}
    area = 230
    for key, row in rows.items():
        xy = row["d_eff"] / row["n_supported"], row["K_optw"] / row["n_supported"]
        points[key] = xy
        # Draw the second near-coincident LamaH-CE QC mask as a subtle outer ring for visibility.
        if key == "lamah_ce_L0_q_qc_strict":
            ax.scatter(*xy, s=area * row["c_sigma"] * 1.55, facecolors="none",
                       edgecolors=domain_color(key), linewidth=.95, zorder=2.8)
        else:
            ax.scatter(*xy, s=area * row["c_sigma"], color=domain_color(key), edgecolor="white",
                       linewidth=.32, alpha=.84, zorder=3)
    for x, y, label in [(.76, .955, "High bandwidth fraction"),
                        (.76, .165, "Concentrated discharge\nvariance")]:
        ax.text(x, y, label, color="#6B778C", ha="center", va="center",
                transform=ax.transAxes, fontsize=9.0)
    # Label locations are in axes coordinates, independent of the unshifted measurements.
    for prefix, text, x, y in [
        ("simbench", "SimBench", .115, .25), ("webtris", "WebTRIS", .25, .042),
        ("pems", "PeMS", .28, .365), ("tamu_load", "TAMU load", .49, .078),
        ("tamu_voltage", "TAMU voltage", .535, .855), ("feederbw", "FeederBW", .53, .715),
        ("eea", "EEA", .845, .635), ("epa", "EPA", .925, .855),
        ("usgs_miss", "Mississippi", .455, .528), ("usgs_huc", "Ohio", .81, .465),
        ("hubeau", "Hub’Eau", .43, .418), ("lamah", "LamaH-CE (2)", .79, .305)]:
        for k, xy in points.items():
            if k.startswith(prefix):
                ax.annotate("", xy, (x, y), textcoords="axes fraction",
                            arrowprops=dict(arrowstyle="-", shrinkB=2, color=STONE, lw=.52))
        ax.text(x, y, text, transform=ax.transAxes, va="center", ha="center", fontsize=9.1,
                zorder=4, bbox=dict(fc="white", ec="none", pad=.22))
    for i, (name, (color, _)) in enumerate(list(DOMAINS.items())[:-1]):
        ax.scatter(.042, .954 - .070 * i, s=18, color=color, transform=ax.transAxes)
        ax.text(.084, .954 - .070 * i, name, va="center", transform=ax.transAxes, fontsize=9.1)
    ax.text(.014, .655, r"$c_\sigma$", va="center", transform=ax.transAxes, fontsize=9.2)
    for j, value in enumerate((.05, .3, .6)):
        x = .108 + .175 * j
        ax.scatter(x, .655, s=area * value, color=STONE, transform=ax.transAxes)
        ax.text(x + .052, .655, f"{value:g}", va="center", transform=ax.transAxes, fontsize=9.0)


NAMES = {
    "eea_germany_L0": "EEA Germany", "eea_west_central_eu_L1": "EEA W/C EU",
    "epa_ca_L0": "EPA CA", "epa_west_us_L1": "EPA West", "feederbw_4ch_p_mean": "FeederBW P",
    "feederbw_4ch_s_mean": "FeederBW S", "lamah_ce_L0_q_aspub": "LamaH-CE",
    "lamah_ce_L0_q_qc_strict": "LamaH-CE strict", "pems_d4_all_mainline_L1": "PeMS L1",
    "pems_d4_fwy101_L0": "PeMS US 101", "simbench_L0": "SimBench L0",
    "simbench_L1": "SimBench L1", "tamu_load_N1125": "TAMU load",
    "tamu_voltage_N2000": "TAMU voltage", "usgs_huc05_L0_q": "Ohio HUC-05",
    "usgs_mississippi_L1_q": "Mississippi", "webtris_m25_L0": "M25",
    "webtris_m25_L0_cutoff_w6": "M25 alt.", "webtris_major_motorways_L1": "WebTRIS L1",
}


def alignment(fig, rows):
    data = {k: r["matched_rewiring"] for k, r in rows.items() if "delta_mean" in r["matched_rewiring"]}
    seeds, = {r["n_seeds"] for r in data.values()}
    panels = sorted(data, key=lambda k: -data[k]["delta_mean"])
    panel(fig, .506, .992, "b", f"Physical alignment vs. {seeds} rewires")
    ax = fig.add_axes([.676, .622, .310, .322])
    ax.set(ylim=(len(panels) - .45, -.55), xlim=(-.75, 28.5), xticks=range(0, 30, 5),
           xlabel="Retention gain (pp)")
    ax.set_yticks(range(len(panels)), [NAMES[k] for k in panels], fontsize=8.8)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    nfirst = 0
    other_ranks = []
    for i, k in enumerate(panels):
        d = data[k]
        rk = round(d["empirical_p_value"] * (seeds + 1))
        top = rk == 1
        nfirst += top
        if not top:
            other_ranks.append(rk)
        color, value = domain_color(k), d["delta_mean"] * 100
        ax.hlines(i, 0, value, color=color, lw=.95, alpha=.78)
        ax.scatter(value, i, s=19, fc=color if top else "white", ec=color, lw=.85, zorder=3)
    ranks_str = ",".join(str(x) for x in sorted(other_ranks))
    ax.legend(handles=[marker(f"Rank 1/{seeds+1} ({nfirst}/{len(data)})", SLATE, size=4.8),
                       marker(f"Ranks {ranks_str}/{seeds+1} ({len(other_ranks)}/{len(data)})",
                              SLATE, size=4.8, mfc="white")],
              loc="lower right", handlelength=.9, borderaxespad=.45, fontsize=9.1)
    fig.text(.986, .947, f"Empirical rank 1/{seeds+1} (p = {1/(1+seeds):.4f})",
             ha="right", color=SLATE, fontsize=9.0)
    print(f"Fig 2b | first {nfirst}/{len(data)}, p={1/(seeds+1):.4f}, other ranks={sorted(other_ranks)}")


METHODS = {
    "P2_phys": ("Physical A-opt.", NAVY, "o", "-"),
    "P2_std": ("Std. A-opt.", RED, "s", "-"),
    "MI": ("MI greedy", TEAL, "^", "-"),
    "legacy_qr": ("Unweighted QR", PURPLE, "D", "--"),
    "random": ("Random", SLATE, "v", "--"),
}


def placement(fig):
    panel(fig, .012, .556, "c", "Service-aligned placement at sparse budgets")
    ohio = read(4, "usgs_huc05_L0_q/phase2b_results.json")["usgs_huc05_L0_q"]
    lamah = read(4, "lamah_ce_L0_q/phase2b_results.json")["lamah_ce_L0_q"]
    grid = read(4, "feederbw_L0/phase2b_results.json")["feederbw_L0_p"]
    rotations, = {r["scored_rotations"] for data in (ohio, lamah, grid) for r in data["rotation_summary"]}
    first = min(r["rotation"] for r in grid["rotations"])
    fig.text(.986, .542, f"{rotations} rotations · export uses rot. {first}",
             ha="right", color=SLATE, fontsize=9.2)
    facets = [("Ohio Basin", ohio, False), ("LamaH-CE", lamah, False),
              ("FeederBW P", grid, False), ("FeederBW P · export (r0)", grid, True)]
    axes = []
    for idx, (title, data, export) in enumerate(facets):
        if export:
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
        denominator = raw[list(METHODS).index("random"), 0]
        ax = fig.add_axes([.078 + .230 * idx, .312, .210, .142], sharey=axes[0] if axes else None)
        axes.append(ax)
        ax.set_title(title, fontsize=9.4, pad=4)
        ax.set(xlim=(1, 74), xticks=[5, 20, 50, 70], ylim=(.3, 1.62), yticks=np.arange(.4, 1.61, .4))
        ax.axvspan(5, 20, color="#F1F4F7", lw=0, zorder=-2)
        ax.grid(axis="y")
        if idx:
            ax.tick_params(labelleft=False, axis="y", length=0)
        else:
            ax.set_ylabel("Physical RMSE ratio")
        for j, (label, color, mk, style) in enumerate(METHODS.values()):
            ax.plot(x, raw[j] / denominator, label=label, color=color, marker=mk,
                    markersize=3.2, markeredgewidth=.34, markeredgecolor="white",
                    lw=1.2 if j == 0 else 1.0, ls=style, zorder=7 - j)
        if idx == 0:
            fig.legend(*ax.get_legend_handles_labels(), ncol=len(METHODS),
                       loc="center", bbox_to_anchor=(.508, .506), columnspacing=1.1,
                       handlelength=1.5, handletextpad=.38, fontsize=9.4)
        wins = np.sum(raw[0] < raw[1:].min(axis=0))
        print(f"Fig 2c | {title} b={budgets} physical wins={wins}/{len(budgets)} "
              f"random reference={denominator} RMSE {raw[0].tolist()}")
    fig.text(.525, .265, "Sites retained (%)  ·  RMSE relative to random placement at smallest budget",
             va="center", ha="center", fontsize=9.3)


def attention(fig):
    sweep = read(9, "stage3c2_option_a_d4_compact_summary.json")
    audit = read(10, "stage3c_reporting_sidecar.json")["D4_signed_readout"]
    panel(fig, .012, .240, "d", "Causal decoding (4 of 7 variants) · % vs. better linear (D1/D3)")
    fig.text(.986, .206, f"{sweep['total_d4_fits']} GPU fits (incl. 84 repeats) · colour clips at +25%",
             ha="right", color=SLATE, fontsize=9.0)
    names = {"lamah_ce_L0_q_aspub": "LamaH-CE", "pems_d4_fwy101_L0": "PeMS",
             "epa_ca_L0": "EPA CA", "feederbw_4ch_p_mean": "FeederBW P"}
    variants = {"D4_signed_readout": "Signed-readout", "D4_full": "Softmax attention",
                "D4_temporal_only": "Temporal-only", "D4_topology_constrained": "2-hop constrained"}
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
    ax = fig.add_axes([.224, .044, .762, .114], xlim=(0, len(cells)), ylim=(len(variants), 0))
    ax.set_axis_off()
    scale = TwoSlopeNorm(vmin=-15, vcenter=0, vmax=25)
    cmap = LinearSegmentedColormap.from_list("errors", ["#006F62", "#F9FBFC", "#AD4207"])
    for j, (b, delta) in enumerate(cells):
        for i, value in enumerate(delta):
            t = scale(np.clip(value, scale.vmin, scale.vmax))
            ax.add_patch(Rectangle((j, i), 1, 1, fc=cmap(t), ec="white", lw=.8))
            ax.text(j + .5, i + .5, f"{value:+.1f}".replace("-", "−"), ha="center", va="center",
                    fontsize=9.3, color="white" if value >= 20 or value <= -10 else INK)
        ax.text(j + .5, len(variants) + .58, b, va="center", ha="center", fontsize=9.4)
    for i, name in enumerate(variants.values()):
        ax.text(-.18, i + .5, name, ha="right", va="center", fontsize=9.4)
    ax.text(-.18, len(variants) + .58, r"Sensors, $b$", ha="right", va="center", fontsize=9.5)
    group = len(cells) // len(names)
    for j, name in enumerate(names.values()):
        if j:
            ax.axvline(j * group, color="white", lw=3)
        ax.text((j + .5) * group, -.58, name, ha="center", va="center", fontsize=9.7)


def generate():
    fig = plt.figure(figsize=(7.2, 7.45))
    rows = read(8, "l0_l1_20panel_compact_summary.json")
    landscape(fig, rows)
    alignment(fig, rows)
    placement(fig)
    attention(fig)
    save(fig, "fig2_representation_placement_d4")
