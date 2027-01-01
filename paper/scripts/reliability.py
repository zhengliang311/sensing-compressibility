"""Availability, block-wise decisions and the operational risk–coverage plane."""
from datetime import date, timedelta
from ledger import read
from visual import plt, panel, save, NAVY, RED, TEAL, AMBER, PURPLE, SKY, SLATE
from density import FIELDS, RIVERS, US, MS, OH, CE, FR

from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import matplotlib.dates as mdates

REGIME, MAX = "option_b_regime_envelope", "all_six_max"
POLICIES = {
    REGIME: ("Regime envelope (B)", RED),
    "option_a_partial_pool": ("Partial pooling (A)", PURPLE),
    MAX: ("Maximum envelope", NAVY),
    "latest_three_max": ("Latest-3 max", SKY),
    "pooled_legacy": ("Pooled legacy", AMBER),
    "calibrated_lw": ("Calibrated LW", TEAL),
    "historical_d1_replay": ("Historical replay", SLATE),
}
# Registered operating limits, in percentage points.
FF_LIMIT, FA_LIMIT = 5, 20


def australia(fig):
    au = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    series = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")[
        "monthly_availability_2022_2024"]
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    months = sorted(series)
    dates = [date.fromisoformat(m + "-15") for m in months]
    first, pooled = freeze["evaluation_blocks_first_last"]
    start, end = map(date.fromisoformat, pooled)
    step = date.fromisoformat(first[1]) - start
    blocks = (end - start) // step
    partial = start + blocks * step
    groups = next(g for g in au["g3"] if g["primary"])["variables"]
    wind = groups["sustained_wind_speed"]
    years = sorted(wind["by_lead_year"])
    early = wind["by_lead_year"][years[0]]
    total = wind["full"][REGIME]["declarations"]
    # The years group blocks by start date. The bound is known at the end
    # of the last block in that group, without any within-block timing claim.
    first_count = early["queries"] // wind["partial"]["queries"]
    cutoff = start + first_count * step - timedelta(days=1)
    lower = early["false_feasible"] / total
    date_label = f"{cutoff.day} {cutoff:%b %Y}"
    panel(fig, .014, .988, "a", f"Australian meteorology   ·   {freeze['eligible_count']} stations, "
          f"{years[0]}–{years[-1]}")
    ax = fig.add_axes([.081, .767, .88, .165])
    ax.set(xlim=(start, end), ylim=(0, 105), yticks=[0, 25, 50, 75, 100],
           ylabel="Availability (%)")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.set_xticks([date(int(y), m, 1) for y in years for m in [1, 7]] + [dates[-1]])
    ax.xaxis.grid(False)
    styles = [(NAVY, "o", "-"), (TEAL, "s", "--"), (PURPLE, "^", ":")]
    for j, (field, (color, marker, style)) in enumerate(zip(FIELDS, styles)):
        values = [series[m][field] * 100 for m in months]
        ax.plot(dates, values, color=color, lw=1.15, ls=style, marker=marker, ms=3.4,
                markevery=(j, len(FIELDS)), label=["Pressure", "Temperature", "Wind"][j])
    ax.legend(loc="center right", bbox_to_anchor=(1.02, 1.275), ncol=3,
              columnspacing=1, handletextpad=.3, handlelength=1.5)
    prior = [series[m][k] for m in months[:-3] for k in FIELDS]
    last = [series[months[-1]][k] for k in FIELDS]
    ax.axvline(cutoff, color=RED, lw=1.1, ls="--")
    ax.text(.028, .63, f"By {date_label}", transform=ax.transAxes, color=RED, weight="bold")
    ax.text(.028, .415, f"Wind   {early['false_feasible']}/{early['declarations']} failures",
            transform=ax.transAxes)
    ax.text(.028, .19, f"FF ≥ {early['false_feasible']}/{total} = {lower:.2%} > {FF_LIMIT}%",
            transform=ax.transAxes, weight="bold", fontsize=9.4)
    ax.text(.423, .59, f"Through {dates[-4]:%b %Y}    {min(prior):.2%}–{max(prior):.2%}",
            transform=ax.transAxes, color=SLATE)
    ax.text(.423, .34, f"In {dates[-1]:%b %Y}              {min(last):.2%}–{max(last):.2%}",
            transform=ax.transAxes, color=SLATE)
    print("Fig 5a", months[0], months[-4], min(prior), max(prior), months[-1], min(last), max(last),
          "wind lower bound", date_label, early["false_feasible"], early["declarations"], total, lower)

    columns = [.37, .546, .715, .902]
    headings = [*years, f"{partial.day}–{(end-timedelta(days=1)).day} {partial:%b %Y}"]
    fig.text(.029, .689, "Option B   FF / declarations (%)", fontsize=9.5, weight="bold")
    for col, heading in zip(columns, headings):
        fig.text(col, .689, heading, fontsize=9.5, ha="center", weight="bold")
    for j, (field, name) in enumerate(FIELDS.items()):
        y = .659 - j*.028
        fig.text(.029, y, name, color=styles[j][0])
        counts = [*map(groups[field]["by_lead_year"].get, years), groups[field]["partial"]]
        for col, row in zip(columns, counts):
            fig.text(col, y, f"{row['false_feasible']}/{row['declarations']} ({row['ff_rate']:.2%})",
                     ha="center", fontsize=9.5)
        print("Fig 5a", name, dict(zip(headings, [(r["false_feasible"], r["declarations"]) for r in counts])))
    fig.text(.029, .571, f"Years group {blocks} complete {step.days}-day blocks by start date. "
             "The final partial block is separate.", color=SLATE, fontsize=9.4)


def risk_plane(fig):
    hydro = read(17, "stage2_eval/tier2b_evaluation_summary.json")["g3"]
    check = read(17, "../web_attachments/Round17_Verified_Metrics.json")["g3_rotation_zero"]
    chosen = {k: next(r for r in rs if r["rotation"] == hydro["primary_rotation"])
              for k, rs in hydro["panels"].items()}
    nblocks, = {len(r["calendar"]["evaluation"]) for r in chosen.values()}
    scores = {k: r["full"] for k, r in chosen.items()}
    ff = [check[k][REGIME]["ff_rate"] for k in [US, MS, OH, FR]]
    start, stop = map(date.fromisoformat, chosen[US]["calendar"]["evaluation"][0])
    panel(fig, .014, .54, "b", f"River decisions over {nblocks} complete {(stop-start).days}-day blocks")
    fig.text(.978, .52, f"US and France   Option B   {min(ff):.2%}–{max(ff):.2%} FF",
             color=RED, ha="right", weight="bold", fontsize=9.4)
    handles = [Line2D([], [], ls="", marker="o", color=c, ms=5, label=label)
               for label, c in POLICIES.values()]
    handles.append(Rectangle((0, 0), 1, 1, fc="#D9F1E5", ec=TEAL,
                             label=f"FF ≤ {FF_LIMIT}%, FA ≤ {FA_LIMIT}%"))
    fig.legend(handles=handles, ncol=4, loc="center", bbox_to_anchor=(.505, .466),
               handlelength=1, columnspacing=2.4, handletextpad=.45, labelspacing=.6)
    axes = [fig.add_axes([x, .156, w, .223]) for x, w in
            ((.077, .297), (.435, .254), (.746, .23))]
    shapes = {US: "o", MS: "s", OH: "^", FR: "o", CE: "o"}
    styles = [
        ([US, MS, OH], [0, 5, 10, 15, 20], [0, 20, 40, 60], (21, 66)),
        ([FR], [0, 20, 40, 60, 80], [0, 20, 40, 60], (90, 66)),
        ([CE], [0, 10, 20, 30], [0, 10, 20, 30], (31, 37)),
    ]
    for ax, (networks, ticks, yticks, (xmax, ymax)) in zip(axes, styles):
        ax.set(xlim=(-max(2, .055*xmax), xmax), ylim=(0, ymax), xticks=ticks, yticks=yticks)
        ax.add_patch(Rectangle((0, 0), FA_LIMIT, FF_LIMIT, facecolor="#D9F1E5",
                               lw=.7, edgecolor=TEAL, zorder=1))
        for k in networks:
            # Nested symbols keep identical and near-identical actions visible
            # without altering their observed coordinates.
            for method in ["latest_three_max", "calibrated_lw", MAX, "pooled_legacy",
                           "historical_d1_replay", "option_a_partial_pool", REGIME]:
                val = scores[k][method]
                x, y = val["fa_rate"] * 100, val["ff_rate"] * 100
                size = 32
                if ((method == "calibrated_lw" and k != US) or
                    (method == "latest_three_max" and k == FR) or (method == MAX and k == US)):
                    size = 77
                if method == REGIME or (method == MAX and k == FR):
                    size = 24
                ax.scatter(x, y, s=size, marker=shapes[k], fc=POLICIES[method][1],
                           ec="white", lw=.55, zorder=3)
                print(f"Fig 5b {RIVERS[k]} {POLICIES[method][0]} FA={x:.7f}% FF={y:.7f}% "
                      f"boundary={val['boundary_coverage']:.7%} feasible={val['feasible']}")
    us, france, europe = axes
    us.set_ylabel("False-feasible rate (%)")
    us.legend(handles=[Line2D([], [], marker=shapes[k], ms=4.3, color=SLATE, ls="",
                             label=label) for k, label in zip([US,MS,OH], ["CONUS", "Mississippi", "Ohio"])],
              ncol=3, loc="lower center", bbox_to_anchor=(.50, 1), handlelength=.75,
              columnspacing=.73, handletextpad=.3, borderaxespad=.2, borderpad=.1)
    france.set_title("France (Hub’Eau)", fontsize=9.5, pad=5)
    europe.set_title("Central Europe (LamaH-CE)", fontsize=9.5, pad=5)
    france.set_xlabel("False-abstention rate (%)")
    start, end = [check[FR][m] for m in (REGIME, MAX)]
    def point(row):
        return row["fa_rate"]*100, row["ff_rate"]*100
    france.annotate("", xy=point(end), xytext=point(start),
                    arrowprops=dict(arrowstyle="-|>", lw=1, color=SLATE, shrinkA=6, shrinkB=6))
    france.text(.064, .633, "B = calibrated LW", fontsize=9.4, transform=france.transAxes)
    france.text(.064, .442, f"FF {end['ff_rate']:.2%}", color=NAVY, weight="bold",
                transform=france.transAxes, fontsize=9.4)
    france.text(.064, .324, f"FA {end['fa_rate']:.2%}", color=NAVY, transform=france.transAxes, fontsize=9.4)
    ce = check[CE][MAX]
    europe.text(.39, .735, "Maximum", weight="bold", color=NAVY, transform=europe.transAxes)
    europe.text(.39, .65, f"FF {ce['ff_rate']:.2%}", transform=europe.transAxes)
    europe.text(.39, .555, f"FA {ce['fa_rate']:.2%}", transform=europe.transAxes)
    europe.annotate("", xy=point(ce), xytext=(.56, .48), textcoords="axes fraction",
                    arrowprops=dict(arrowstyle="->", color=NAVY, lw=.8, shrinkB=4))
    coverage = scores[FR][MAX]["boundary_coverage"]
    fig.text(.029, .05, f"Hub’Eau   Option B gave {start['ff_rate']:.2%} FF and {start['fa_rate']:.2%} FA. "
             f"The maximum envelope retained {coverage:.2%} boundary coverage.", fontsize=9.5)
    fig.text(.029, .017, "Nested markers show coincident or nearly coincident rates. "
             "In France, both maximum policies coincide.", fontsize=9.4, color=SLATE)


def generate():
    fig = plt.figure(figsize=(7.08, 6.9))
    australia(fig)
    risk_plane(fig)
    save(fig, "fig5_operational_reliability")
