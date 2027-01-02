"""Operational horizons, failed/missed recommendations and illustrative scenarios."""
from datetime import date, timedelta
from ledger import FIELDS, US, MS, OH, CE, FR, REGIME, option_b, operating_records, read
from economics_table import BANDS, CLASSES, PLANNED, RETENTION, avoided
from visual import plt, panel, save, marker, NAVY, RED, TEAL, AMBER, PURPLE, SLATE, STONE
import numpy as np
import matplotlib.dates as mdates
from matplotlib.patches import Patch, Rectangle

MAX = "all_six_max"
POLICIES = {
    REGIME: ("Regime (B)", RED), "option_a_partial_pool": ("Partial pool (A)", PURPLE),
    MAX: ("Maximum", NAVY), "latest_three_max": ("Latest-3 max", "#56B4E9"),
    "pooled_legacy": ("Pooled legacy", AMBER), "calibrated_lw": ("Calibrated LW", TEAL),
    "historical_d1_replay": ("D1 replay", SLATE),
}
FF_LIMIT, FA_LIMIT = 5, 20
MINT = "#DCF4EA"


def horizons(fig, days):
    panel(fig, .012, .992, "a", "Option B across operating timescales")
    pairs = option_b()
    ax = fig.add_axes([.172, .766, .322, .162])
    ax.set(xlim=(-4, 84), ylim=(len(pairs) - .5, -.5), xticks=range(0, 81, 20),
           xlabel="False-feasible rate (FF, %)")
    ylabels = []
    for k in pairs:
        if k == "L2 development":
            ylabels.append("L2 dev. (single*)")
        elif k == "Hub’Eau":
            ylabels.append("France (Hub’Eau)")
        else:
            ylabels.append(k)
    ax.set_yticks(range(len(pairs)), ylabels, fontsize=9.2)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    ax.axvline(FF_LIMIT, c=RED, ls="--", lw=.85)
    fig.legend(handles=[marker("Single/pooled (○)", SLATE, mfc="white", size=5.0),
                        marker(f"→ Repeated {days}-day (●)", NAVY, size=5.2)],
               ncol=2, loc="center", bbox_to_anchor=(.268, .948), handlelength=.85,
               columnspacing=.8, fontsize=9.2)
    ax.text(.14, .93, f"{FF_LIMIT}% limit", transform=ax.transAxes, color=RED, va="center", fontsize=9.1)
    for i, (label, pair) in enumerate(pairs.items()):
        rates = [100 * r["false_feasible"] / r["declarations"] for r in pair if r]
        if len(rates) == 2:
            ax.annotate("", (rates[1], i), (rates[0], i),
                        arrowprops=dict(arrowstyle="-|>", color=STONE, lw=1.05,
                                        mutation_scale=7.5, shrinkA=3.0, shrinkB=3.8), zorder=3)
            ax.scatter(rates[1], i, fc=NAVY, ec="white", s=34, lw=.45, zorder=4)
        ax.scatter(rates[0], i, fc="white", ec=SLATE, lw=.9, s=24, zorder=4)
        print(f"Fig 5a | {label}", *(f"{r['false_feasible']}/{r['declarations']} = {v:.2f}%"
                                     for r, v in zip(pair, rates)))
    fig.text(.014, .685, "*Single validation window only (no paired 30-day blocks)",
             color=SLATE, fontsize=8.8)


def availability(fig, fields, start, step):
    series = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")[
        "monthly_availability_2022_2024"]
    months = sorted(series)
    dates = [date.fromisoformat(m + "-15") for m in months]
    wind = fields["sustained_wind_speed"]
    early = wind["by_lead_year"][min(wind["by_lead_year"])]
    total = wind["full"][REGIME]["declarations"]
    cutoff = start + (early["queries"] // wind["partial"]["queries"]) * step - timedelta(days=1)
    lower = early["false_feasible"] / total
    fig.text(.535, .990, "Australian availability & early breach", fontsize=10.0, va="top")
    ax = fig.add_axes([.594, .766, .386, .162])
    ax.set(xlim=(start, dates[-1] + timedelta(days=20)), ylim=(0, 107),
           yticks=range(0, 101, 25), ylabel="Availability (%)")
    ax.grid(axis="y")
    ax.set_xticks([*dates[::12], dates[-1]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b '%y"))
    ax.get_xticklabels()[-1].set_ha("right")
    for j, ((field, name), color, symbol) in enumerate(zip(FIELDS.items(), (NAVY, AMBER, PURPLE), "os^")):
        ax.plot(dates, [series[m][field] * 100 for m in months], color=color, lw=.95,
                marker=symbol, ms=3.4, markevery=(j, len(FIELDS)), label=name)
    fig.legend(*ax.get_legend_handles_labels(), loc="center", bbox_to_anchor=(.78, .948),
               ncol=3, handlelength=1.35, columnspacing=.9, fontsize=9.2)
    prior = [series[m][k] for m in months[:-3] for k in FIELDS]
    last = [series[months[-1]][k] for k in FIELDS]
    ax.axvline(cutoff, color=RED, lw=.95, ls="--")
    ax.text(.385, .71, f"{min(prior):.1%}–{max(prior):.1%} to Sep '24",
            transform=ax.transAxes, color=SLATE, fontsize=9.0)
    ax.text(.385, .41, f"By {cutoff:%d %b %Y}\nWind FF ≥ {lower:.2%}\n(lower bound)",
            color=RED, va="center", transform=ax.transAxes, linespacing=1.22, fontsize=9.0)
    ax.text(.91, .11, f"{min(last):.1%}", ha="right", transform=ax.transAxes, fontsize=9.1)
    print(f"Fig 5a | {len(months)} months, wind by {cutoff}: >= {early['false_feasible']}/{total}"
          f" = {lower:.2%}, prior {min(prior):.1%}–{max(prior):.1%}, December {min(last):.1%}–{max(last):.1%}")


def risk_plane(fig, rivers):
    panel(fig, .012, .658, "b", "Failed recommendations and missed opportunities")
    handles = [marker(label, c, size=5.0) for label, c in POLICIES.values()]
    handles.append(Patch(fc=MINT, ec=TEAL, lw=.55, label=f"Rate limits only (FF≤{FF_LIMIT}%, FA≤{FA_LIMIT}%)"))
    fig.legend(handles=handles[:4], ncol=4, loc="center", bbox_to_anchor=(.50, .616),
               handlelength=.8, columnspacing=1.35, fontsize=9.2)
    fig.legend(handles=handles[4:], ncol=4, loc="center", bbox_to_anchor=(.50, .586),
               handlelength=.85, columnspacing=1.0, fontsize=9.2)
    shapes = {US: "o", MS: "s", OH: "^", FR: "o", CE: "o"}
    axes = []
    for j, (networks, ticks, xmax) in enumerate([((US, MS, OH), range(0, 21, 5), 21),
                                                 ((FR,), range(0, 81, 20), 90),
                                                 ((CE,), range(0, 31, 10), 31)]):
        ax = fig.add_axes([.078 + .312 * j, .414, .278, .134], sharey=axes[0] if axes else None)
        axes.append(ax)
        ax.set(xlim=(-.06 * xmax, xmax), ylim=(0, 66), xticks=ticks, yticks=range(0, 61, 20))
        ax.grid()
        if j:
            ax.tick_params(axis="y", labelleft=False, length=0)
        ax.add_patch(Rectangle((0, 0), FA_LIMIT, FF_LIMIT, fc=MINT, lw=.55, ec=TEAL))
        for k in networks:
            for method in ("latest_three_max", "calibrated_lw", MAX, "pooled_legacy",
                           "historical_d1_replay", "option_a_partial_pool", REGIME):
                val = rivers[k]["full"][method]
                x, y = val["fa_rate"] * 100, val["ff_rate"] * 100
                size = 27
                if ((method == "calibrated_lw" and k != US) or (method == "latest_three_max" and k == FR)
                        or (method == MAX and k == US)):
                    size = 64
                if method == REGIME or (method == MAX and k == FR):
                    size = 18
                ax.scatter(x, y, s=size, marker=shapes[k], fc=POLICIES[method][1],
                           ec="white", lw=.4, zorder=3)
    us, france, europe = axes
    us.set_ylabel("FF (%)")
    us.legend(handles=[marker(name, SLATE, shapes[k], 4.4) for k, name in
               zip((US, MS, OH), ("CONUS", "Miss.", "Ohio"))], ncol=3,
              loc="lower center", bbox_to_anchor=(.50, 1.01), handlelength=.7,
              columnspacing=.8, handletextpad=.28, borderaxespad=.2, fontsize=9.1)
    france.set_title("France (Hub’Eau)", pad=3, fontsize=9.8)
    europe.set_title("LamaH-CE", pad=3, fontsize=9.8)
    france.set_xlabel("False-abstention rate (FA, %; note differing x-axes)")
    fig.text(.986, .354, "Concentric marks = coincident policies", ha="right", color=SLATE, fontsize=8.9)
    for ax, k, loc in [(france, FR, (.42, .49)), (europe, CE, (.63, .69))]:
        row = rivers[k]["full"][MAX]
        fa, ff = 100 * row["fa_rate"], 100 * row["ff_rate"]
        status = "within limits" if ff <= FF_LIMIT and fa <= FA_LIMIT else "above limits"
        ax.annotate(f"Max · {status}\n{ff:.2f}% FF, {fa:.2f}% FA", (fa, ff), loc,
                    textcoords="axes fraction", color=NAVY, ha="center", va="center",
                    linespacing=1.25, fontsize=9.0,
                    arrowprops=dict(arrowstyle="->", lw=.75, color=NAVY, shrinkB=4))
        print(f"Fig 5b | {k} maximum FF {ff:.2f}% FA {fa:.2f}% feasible={row['feasible']}")


def economics(fig):
    panel(fig, .012, .332, "c", f"Illustrative avoidance per {PLANNED:,} planned sensors")
    fig.text(.986, .317, "Assumed q (not estimated); linear in 1−q on log axes",
             ha="right", color=SLATE, fontsize=9.1)
    colors = {"loop": NAVY, "pmu": RED, "aqs": TEAL}
    handles = [marker(name, c, size=5.0) for name, c in
               zip(("Traffic loops", "Grid PMUs", r"PM$_{2.5}$ monitors"), colors.values())]
    handles.append(Patch(fc=STONE, alpha=.42, label="Illustrative sensitivity ranges"))
    fig.legend(handles=handles, ncol=4, loc="center", bbox_to_anchor=(.50, .288),
               handlelength=1.0, columnspacing=1.1, fontsize=9.3)
    left = fig.add_axes([.088, .076, .388, .166])
    right = fig.add_axes([.602, .076, .382, .166])
    q = np.linspace(.1, .9, 81)
    left.set(yscale="log", ylim=(.02, 42), xlim=(q.min(), q.max()),
             xticks=q[::20], ylabel="Annual O&M ($M/yr, log)",
             xlabel=r"Assumed retained fraction, $q$")
    left.set_yticks([.03, .1, .3, 1, 3, 10, 30], ["0.03", "0.1", "0.3", "1", "3", "10", "30"])
    cases = RETENTION[:-1]
    right.set(yscale="log", ylim=(.95, 190), xlim=(-.5, len(cases) - .36),
              xlabel=r"Assumed retained fraction, $q$", ylabel="One-time capex ($M, log)")
    right.set_yticks([1, 2, 5, 10, 20, 50, 100], ["1", "2", "5", "10", "20", "50", "100"])
    right.set_xticks(range(len(cases)), [f"{s:.2f}" for s in cases])
    for ax in (left, right):
        ax.minorticks_off()
        ax.grid(axis="y")
    left.set_title("Central assumptions & sensitivity bands", pad=3, fontsize=9.4)
    right.set_title(r"Labels: assumed CO$_2$ avoided (t/yr)", pad=3, fontsize=9.4)
    for j, key in enumerate(CLASSES):
        color = colors[key]
        lo, hi = BANDS[key]["O&M"]
        scale = PLANNED * (1 - q) / 1e6
        left.fill_between(q, lo * scale, hi * scale, color=color, alpha=.20, lw=0)
        left.plot(q, avoided(key, q)[0], lw=1.35, c=color)
        for i, retention in enumerate(cases):
            x = i + (j - 1) * .30
            low, high = (v * PLANNED * (1 - retention) / 1e6 for v in BANDS[key]["capex"])
            right.add_patch(Rectangle((x - .086, low), .172, high - low, fc=color, alpha=.24, lw=0))
            _, cap, carbon = avoided(key, retention)
            right.scatter(x, cap, c=color, ec="white", lw=.45, s=28, zorder=3)
            # Place CO2 label cleanly above both central dot and sensitivity rectangle.
            y_label = max(cap, high) if key == "aqs" else cap
            right.annotate(f"{carbon:.1f}", (x, y_label), xytext=(0, 4), textcoords="offset points",
                           ha="center", va="bottom", fontsize=9.0)


def generate():
    fig = plt.figure(figsize=(7.2, 7.55))
    fields, rivers = operating_records()
    first = read(13, "tier1a_freeze_diagnostics_compact.json")["evaluation_blocks_first_last"][0]
    start, stop = map(date.fromisoformat, first)
    horizons(fig, (stop - start).days)
    availability(fig, fields, start, stop - start)
    risk_plane(fig, rivers)
    economics(fig)
    save(fig, "fig5_operational_reliability")
