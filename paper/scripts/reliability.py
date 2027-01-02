"""Operational horizons, risk–coverage trade-offs and conditional avoidance."""
from datetime import date, timedelta
from ledger import FIELDS, US, MS, OH, CE, FR, REGIME, option_b, operating_records, read
from economics_table import BANDS, CLASSES, PLANNED, RETENTION, avoided
from visual import plt, panel, save, marker, NAVY, RED, TEAL, AMBER, PURPLE, SLATE, STONE
import numpy as np
import matplotlib.dates as mdates
from matplotlib.patches import Patch, Rectangle

MAX = "all_six_max"
POLICIES = {
    REGIME: ("Regime (B)", RED), "option_a_partial_pool": ("Partial pooling (A)", PURPLE),
    MAX: ("Maximum", NAVY), "latest_three_max": ("Latest-3 max", "#56B4E9"),
    "pooled_legacy": ("Pooled legacy", AMBER), "calibrated_lw": ("Calibrated LW", TEAL),
    "historical_d1_replay": ("D1 replay", SLATE),
}
FF_LIMIT, FA_LIMIT = 5, 20
MINT = "#DCF4EA"


def horizons(fig, days):
    panel(fig, .012, .991, "a", "Option B across operating timescales")
    pairs = option_b()
    ax = fig.add_axes([.13, .731, .36, .19])
    ax.set(xlim=(-3, 83), ylim=(len(pairs)-.5, -.5), xticks=range(0, 81, 20),
           xlabel="False-feasible rate (FF, %)")
    ax.set_yticks(range(len(pairs)), ["France (Hub’Eau)" if k == "Hub’Eau" else k for k in pairs])
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    ax.axvline(FF_LIMIT, c=RED, ls="--", lw=.8)
    fig.legend(handles=[marker("Single or pooled", SLATE, mfc="white"),
                        marker(f"Repeated {days}-day blocks", NAVY)],
               ncol=2, loc="center", bbox_to_anchor=(.263, .947), handlelength=1)
    ax.text(.13, .944, f"{FF_LIMIT}% ceiling", transform=ax.transAxes, color=RED, va="center")
    for i, (label, pair) in enumerate(pairs.items()):
        rates = [100*r["false_feasible"]/r["declarations"] for r in pair if r]
        if len(rates) == 2:
            ax.hlines(i, *rates, lw=1.1, color=STONE)
            ax.scatter(rates[1], i, fc=NAVY, ec="white", s=29, lw=.45, zorder=4)
        ax.scatter(rates[0], i, fc="white", ec=SLATE, lw=.85, s=21, zorder=4)
        print(f"Fig 5a | {label}", *(f"{r['false_feasible']}/{r['declarations']} = {v:.2f}%"
                                     for r,v in zip(pair, rates)))


def availability(fig, fields, start, step):
    series = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")[
        "monthly_availability_2022_2024"]
    months = sorted(series)
    dates = [date.fromisoformat(m+"-15") for m in months]
    wind = fields["sustained_wind_speed"]
    early = wind["by_lead_year"][min(wind["by_lead_year"])]
    total = wind["full"][REGIME]["declarations"]
    # Count all failures in blocks starting in year one by the last such block's end.
    cutoff = start + (early["queries"]//wind["partial"]["queries"])*step - timedelta(days=1)
    lower = early["false_feasible"]/total
    fig.text(.547, .989, "Australian station availability and early breach", fontsize=9, va="top")
    ax = fig.add_axes([.584, .731, .391, .19])
    ax.set(xlim=(start, dates[-1]+timedelta(days=20)), ylim=(0, 107),
           yticks=range(0, 101, 25), ylabel="Availability (%)")
    ax.grid(axis="y")
    ax.set_xticks([*dates[::12], dates[-1]])
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.get_xticklabels()[-1].set_ha("right")
    for j, ((field, name), color, symbol) in enumerate(zip(FIELDS.items(), (NAVY, AMBER, PURPLE), "os^")):
        ax.plot(dates, [series[m][field]*100 for m in months], color=color, lw=.9,
                marker=symbol, ms=3.2, markevery=(j, len(FIELDS)), label=name)
    fig.legend(*ax.get_legend_handles_labels(), loc="center", bbox_to_anchor=(.77, .947),
               ncol=3, handlelength=1.55)
    prior = [series[m][k] for m in months[:-3] for k in FIELDS]
    last = [series[months[-1]][k] for k in FIELDS]
    ax.axvline(cutoff, color=RED, lw=.9, ls="--")
    ax.text(.39, .67, f"{min(prior):.1%}–{max(prior):.1%} to {dates[-4]:%b %Y}",
            transform=ax.transAxes, color=SLATE)
    ax.text(.39, .47, f"By {cutoff:%d %b %Y}\nWind FF ≥ {lower:.2%}", color=RED, va="center",
            transform=ax.transAxes, linespacing=1.35)
    ax.text(.925, .105, f"{min(last):.1%}", ha="right", transform=ax.transAxes)
    print(f"Fig 5a | {len(months)} months, wind by {cutoff}: ≥ {early['false_feasible']}/{total}"
          f" = {lower:.2%}, prior {min(prior):.1%}–{max(prior):.1%}, December {min(last):.1%}–{max(last):.1%}")


def risk_plane(fig, rivers):
    panel(fig, .012, .658, "b", "Operational risk and coverage")
    handles = [marker(label, c, size=4.5) for label,c in POLICIES.values()]
    fig.legend(handles=handles, ncol=len(handles), loc="center", bbox_to_anchor=(.511, .611),
               handlelength=.8, columnspacing=1.36)
    fig.legend(handles=[Patch(fc=MINT, ec=TEAL, lw=.5,
               label=f"FF ≤ {FF_LIMIT}% and false abstention (FA) ≤ {FA_LIMIT}%")],
               loc="center right", bbox_to_anchor=(.991, .646), handlelength=1.2)
    shapes = {US: "o", MS: "s", OH: "^", FR: "o", CE: "o"}
    axes = []
    for j, (networks, ticks, xmax) in enumerate([((US, MS, OH), range(0, 21, 5), 21),
                                                 ((FR,), range(0, 81, 20), 90),
                                                 ((CE,), range(0, 31, 10), 31)]):
        ax = fig.add_axes([.075 + .314*j, .417, .279, .144], sharey=axes[0] if axes else None)
        axes.append(ax)
        ax.set(xlim=(-.06*xmax, xmax), ylim=(0, 66), xticks=ticks, yticks=range(0, 61, 20))
        ax.grid()
        if j:
            ax.tick_params(axis="y", labelleft=False, length=0)
        ax.add_patch(Rectangle((0, 0), FA_LIMIT, FF_LIMIT, fc=MINT, lw=.55, ec=TEAL))
        for k in networks:
            for method in ("latest_three_max", "calibrated_lw", MAX, "pooled_legacy",
                           "historical_d1_replay", "option_a_partial_pool", REGIME):
                val = rivers[k]["full"][method]
                x, y = val["fa_rate"]*100, val["ff_rate"]*100
                # Nested symbols preserve ties without moving the observed rates.
                size = 25
                if ((method == "calibrated_lw" and k != US) or (method == "latest_three_max" and k == FR)
                        or (method == MAX and k == US)):
                    size = 61
                if method == REGIME or (method == MAX and k == FR):
                    size = 16
                ax.scatter(x, y, s=size, marker=shapes[k], fc=POLICIES[method][1],
                           ec="white", lw=.4, zorder=3)
    us, france, europe = axes
    us.set_ylabel("FF (%)")
    us.legend(handles=[marker(name, SLATE, shapes[k], 4) for k,name in
               zip((US,MS,OH), ("CONUS", "Mississippi", "Ohio"))], ncol=3,
              loc="lower center", bbox_to_anchor=(.50, 1), handlelength=.7,
              columnspacing=.9, handletextpad=.35, borderaxespad=.24)
    france.set_title("France (Hub’Eau)", pad=3)
    europe.set_title("Central Europe (LamaH-CE)", pad=3)
    france.set_xlabel("False-abstention rate (%)")
    for ax, k, loc in [(france, FR, (.435, .46)), (europe, CE, (.626, .678))]:
        row = rivers[k]["full"][MAX]
        fa, ff = 100*row["fa_rate"], 100*row["ff_rate"]
        status = "within limits" if ff <= FF_LIMIT and fa <= FA_LIMIT else "above limits"
        ax.annotate(f"Maximum · {status}\n{ff:.2f}% FF · {fa:.2f}% FA", (fa, ff), loc,
                    textcoords="axes fraction", color=NAVY, ha="center", va="center",
                    linespacing=1.35, arrowprops=dict(arrowstyle="->", lw=.75, color=NAVY, shrinkB=4))
        print(f"Fig 5b | {k} maximum FF {ff:.2f}% FA {fa:.2f}% feasible={row['feasible']}")


def economics(fig):
    panel(fig, .012, .338, "c", f"Avoidance per {PLANNED:,} planned sensors")
    fig.text(.984, .323, "Conditioned on verified service & 30-day reliability", ha="right", fontsize=8.6)
    colors = {"loop": NAVY, "pmu": RED, "aqs": TEAL}
    handles = [marker(name, c, size=4.6) for name,c in
               zip(("Traffic loops", "Grid PMUs", r"PM$_{2.5}$ monitors"), colors.values())]
    handles.extend([Patch(fc=STONE, alpha=.45, label="Stylized cost ranges"),
                    Patch(fc="#E2E8F0", label="Illustrative coverage and reliability reserve")])
    fig.legend(handles=handles, ncol=len(handles), loc="center", bbox_to_anchor=(.50, .291),
               handlelength=1, columnspacing=1.18)
    left = fig.add_axes([.083, .075, .395, .177])
    right = fig.add_axes([.597, .075, .386, .177])
    q = np.linspace(.1, .9, 81)
    left.set(yscale="log", ylim=(.02, 38), xlim=(q.min(), q.max()),
             xticks=q[::20], ylabel="Annual O&M ($M/yr)", xlabel=r"Sustainable retained fraction, $q$")
    left.set_yticks([.03, .1, .3, 1, 3, 10, 30], ["0.03", "0.1", "0.3", "1", "3", "10", "30"])
    left.axvspan(.70, .80, fc="#E2E8F0", lw=0, zorder=0)
    cases = RETENTION[:-1]
    right.set(yscale="log", ylim=(.96, 120), xlim=(-.5, len(cases)-.36),
              xlabel=r"Sustainable retained fraction, $q$", ylabel="One-time capital ($M)")
    right.set_yticks([1, 2, 5, 10, 20, 50, 100], ["1", "2", "5", "10", "20", "50", "100"])
    right.set_xticks(range(len(cases)), [f"{s:.2f}" for s in cases])
    for ax in (left, right):
        ax.minorticks_off()
        ax.grid(axis="y")
    left.set_title("Stylized central costs and sensitivity ranges", pad=3)
    right.set_title(r"Labels give annualized CO$_2$ avoided (t/yr)", pad=3)
    for j, key in enumerate(CLASSES):
        color = colors[key]
        lo, hi = BANDS[key]["O&M"]
        scale = PLANNED*(1-q)/1e6
        left.fill_between(q, lo*scale, hi*scale, color=color, alpha=.20, lw=0)
        left.plot(q, avoided(key, q)[0], lw=1.25, c=color)
        for i, retention in enumerate(cases):
            x = i + (j-1)*.3
            low, high = (v*PLANNED*(1-retention)/1e6 for v in BANDS[key]["capex"])
            right.add_patch(Rectangle((x-.084, low), .168, high-low, fc=color, alpha=.25, lw=0))
            _, cap, carbon = avoided(key, retention)
            right.scatter(x, cap, c=color, ec="white", lw=.45, s=26, zorder=3)
            right.annotate(f"{carbon:.1f}", (x, cap), xytext=(0, 5), textcoords="offset points",
                           ha="center", va="bottom", fontsize=7.8)


def generate():
    fig = plt.figure(figsize=(7.2, 7.2))
    fields, rivers = operating_records()
    first = read(13, "tier1a_freeze_diagnostics_compact.json")["evaluation_blocks_first_last"][0]
    start, stop = map(date.fromisoformat, first)
    horizons(fig, (stop-start).days)
    availability(fig, fields, start, stop-start)
    risk_plane(fig, rivers)
    economics(fig)
    save(fig, "fig5_operational_reliability")
