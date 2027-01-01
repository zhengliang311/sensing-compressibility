"""Same-day reconstruction, leave-one-basin-out sensitivity and spatial retention."""
from ledger import read
from visual import plt, panel, save, NAVY, RED, TEAL, SLATE, GREY, INK
from density import RIVERS, US, MS, CE, OH, STD
import numpy as np

DOWN = "downstream_directed"
COMMON = "common_mode_only"
NAMES = {DOWN: "Downstream directed", "symmetrized": "Symmetrized",
         "covariance_only": "Covariance only", "reversed_directed": "Reversed directed",
         "matched_rewired": "Matched rewired", COMMON: "Common mode",
         "installed_physical_mean": "Installed mean"}


def error_bars(fig, bounds, panel_data, service, ticks, limits, decimals, value_x):
    ax = fig.add_axes(bounds)
    nrmse = panel_data["nrmse"]
    methods = sorted(nrmse, key=lambda k: nrmse[k][service])
    ax.set_xscale("log")
    ax.set(xlim=limits, ylim=(len(methods)-.5, -.5))
    ax.set_xticks(ticks, [f"{x:,}" for x in ticks])
    ax.minorticks_off()
    ax.set_yticks(range(len(methods)), [NAMES[k] for k in methods])
    ax.tick_params(axis="y", length=0)
    ax.yaxis.grid(False)
    ax.set_xlabel("NRMSE (log scale)", labelpad=2)
    for i, key in enumerate(methods):
        val = nrmse[key][service]
        color = NAVY if key == DOWN else (TEAL if i == 0 else SLATE)
        ax.barh(i, val-limits[0], left=limits[0], height=.55, color=color, alpha=.9)
        ax.text(value_x, i, f"{val:,.{decimals}f}", ha="right", va="center",
                transform=ax.get_yaxis_transform(), weight="bold" if key == DOWN or i == 0 else "normal",
                color=color)
    return ax, methods


def physical(fig, conus, check, n):
    panel(fig, .014, .99, "a", "Same-day physical reconstruction (causal propagation not identified)")
    fig.text(.982, .969, f"US CONUS   N = {n:,}", ha="right", weight="bold", color=NAVY)
    ax, methods = error_bars(fig, [.192, .744, .372, .18], conus, "physical",
                             [.25, .5, 1, 2, 3], (.235, 3.1), 4, 1.205)
    columns = [(1.205, "NRMSE"), (1.524, "Gain (%)"), (2.083, "Lower-error draws")]
    for x, name in columns:
        ax.text(x, 1.04, name, ha="right", va="bottom", transform=ax.transAxes,
                weight="bold", fontsize=9.4)
    for i, key in enumerate(methods):
        if key == DOWN:
            gain, wins = "Reference", "—"
        else:
            gain = f"{100*check[US]['relative_gains']['physical'][key]:+.2f}"
            sample = conus["uncertainty_summary"][key]["bootstrap"]["physical"]
            wins = f"{check['CONUS_physical_lower_counts'][key]:,}/{sample['total']:,}"
        for (x, _), label in zip(columns[1:], [gain, wins]):
            ax.text(x, i, label, transform=ax.get_yaxis_transform(), ha="right",
                    va="center", color=NAVY if key == DOWN else INK)
        print("Fig 4a,b", NAMES[key], "physical and standardized", conus["nrmse"][key],
              "physical gain (%)", gain, "lower-error draws", wins)


def standardized(fig, conus, check):
    gaps = check["CONUS_downstream_minus_common_by_deletion"]
    full = conus["nrmse"][DOWN][STD] - conus["nrmse"][COMMON][STD]
    panel(fig, .014, .671, "b", "US CONUS equal-site standardized reconstruction")
    error_bars(fig, [.192, .424, .281, .186], conus, STD,
               [300, 1000, 5000, 20000], (215, 23500), 2, 1.30)
    positive = sum(v > 0 for v in gaps.values())
    fig.text(.982, .65, f"Positive gap in {positive}/{len(gaps)} deletions", ha="right",
             weight="bold", color=NAVY)
    ax = fig.add_axes([.646, .424, .336, .186])
    ax.set_title("Downstream − common mode", fontsize=9.5, pad=4)
    ax.set(xlim=(.25, len(gaps) + .75), ylim=(44, 94))
    ax.set_yticks([50, 60, 70, 80, 90])
    ax.set_xticks([1, 3, 6, 9, 12, 15, 18], ["01", "03", "06", "09", "12", "15", "18"])
    ax.set_xlabel("Omitted basin (HUC-2)", labelpad=2)
    ax.xaxis.grid(False)
    ax.axhline(full, color=SLATE, ls="--", lw=.8)
    for k, v in gaps.items():
        ax.vlines(int(k), full, v, color=GREY, lw=1.15)
        ax.scatter(int(k), v, s=15, zorder=3, c=RED if v == min(gaps.values()) else NAVY)
    ax.text(.03, .49, f"Full   {full:+.2f}", transform=ax.transAxes, fontsize=9.4, weight="bold")
    ax.text(.03, .32, f"Max   {max(gaps.values()):+.2f}", transform=ax.transAxes, fontsize=9.4)
    left_out = min(gaps, key=gaps.get)
    ax.annotate(f"{gaps[left_out]:+.2f}", (int(left_out), gaps[left_out]),
                xytext=(-6, 0), textcoords="offset points", va="center", ha="right",
                color=RED, weight="bold", fontsize=9.4)
    print("Fig 4b downstream minus common mode", full, "by omitted basin", gaps)


def compare(fig, panels, check):
    rivers = [US, MS, OH, CE]
    nref, = {panels[k]["matched_rewired_count"] for k in rivers}
    region = rivers[1:]
    topo = sum(panels[k]["topology_retention_passed"] for k in region)
    pred = sum(panels[k]["predictive_advantage_passed"] for k in region)
    panel(fig, .014, .35, "c", "Spatial retention and predictive gain across river networks")
    fig.text(.05, .294, f"Regional results    Topology {topo}/{len(region)}"
             f"   ·   Prediction {pred}/{len(region)}", color=SLATE)
    for x, label, color in [(.64, "Topology passed", TEAL), (.837, "Topology failed", RED)]:
        fig.text(x, .294, "◆", color=color, family="DejaVu Sans")
        fig.text(x+.021, .294, label, fontsize=9.4)
    left = fig.add_axes([.14, .08, .326, .151])
    right = fig.add_axes([.692, .08, .286, .151])
    left.set(xlim=(0, .615), xticks=[0, .1, .2, .3, .4, .5, .6],
             xlabel=r"Spatial retention, $Q_1$")
    right.set(xlim=(-20, 18), xticks=[-15, -10, -5, 0, 5, 10, 15],
              xlabel="Gain vs. covariance only (%)")
    for ax in (left, right):
        ax.set_ylim(3.5, -.5)
        ax.set_yticks(range(len(rivers)), [RIVERS[k] for k in rivers])
        ax.tick_params(axis="y", length=0, labelleft=ax == left)
        ax.yaxis.grid(False)
    right.axvline(0, lw=.75, color=SLATE)
    left.set_title(f"{nref} matched rewires (grey)", fontsize=9.5, pad=5)
    right.set_title("Physical error reduction", fontsize=9.5, pad=5)
    left.text(1.31, 1.07, "Observed / mean     Rank", transform=left.transAxes,
              ha="center", weight="bold", fontsize=9.4)
    for i, k in enumerate(rivers):
        row = check[k]
        refs = panels[k]["matched_rewired_Q1_spatial_nontrivial"]
        # Stack coincident null marks vertically. No horizontal jitter.
        offsets = (np.arange(len(refs)) % 5 - 2) * .07
        left.scatter(refs, i + offsets, s=7, color=SLATE, alpha=.5, lw=0, clip_on=False)
        left.scatter(row["reference_mean"], i, marker="|", s=90, linewidth=1.25,
                     color=INK, zorder=3)
        passed = panels[k]["topology_retention_passed"]
        color = TEAL if passed else RED
        left.scatter(row["Q1"], i, marker="D", c=color, s=32, edgecolor="white", lw=.5, zorder=4)
        rank = round(row["rank"] * (nref+1))
        left.text(1.015, i, f"{row['Q1']:.3f} / {row['reference_mean']:.3f}",
                  va="center", transform=left.get_yaxis_transform(), fontsize=9.4)
        left.text(1.61, i, f"{rank}/{nref+1}", ha="right", va="center", weight="bold",
                  transform=left.get_yaxis_transform(), fontsize=9.4, color=color)
        gain = row["relative_gains"]["physical"]["covariance_only"] * 100
        right.barh(i, gain, height=.47, color=NAVY if gain > 0 else RED)
        right.text(-1 if gain > 0 else 1, i, f"{gain:+.2f}".replace("-", "−"),
                   va="center", ha="right" if gain > 0 else "left", fontsize=9.4, weight="bold")
        print("Fig 4c", RIVERS[k], "Q1, mean, rank, pass", row["Q1"], row["reference_mean"],
              rank, nref+1, passed, "physical % vs covariance", gain, "predictive", row["predictive"])


def generate():
    scores = read(17, "stage2_eval/tier2b_evaluation_summary.json")
    panels = scores["directed_mechanism"]["panels"]
    check = read(17, "../web_attachments/Round17_Verified_Metrics.json")["directed"]
    fig = plt.figure(figsize=(7.08, 6.85))
    physical(fig, panels[US], check, scores["usgs_nested_overlap"]["unique_gauges"])
    standardized(fig, panels[US], check)
    compare(fig, panels, check)
    save(fig, "fig4_directed_hydrology")
