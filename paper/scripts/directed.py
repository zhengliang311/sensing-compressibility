"""Same-day reconstruction, paired contrasts and basin sensitivity."""
from ledger import read, RIVERS, US, MS, OH, CE
from visual import plt, panel, save, marker, RED, TEAL, PURPLE, SLATE, GREY, STONE
import numpy as np

STD = "equal_site_standardized"
DOWN = "downstream_directed"
COMMON = "common_mode_only"
NAMES = {DOWN: "Downstream directed", "symmetrized": "Symmetrized",
         "covariance_only": "Covariance only", "reversed_directed": "Reversed directed",
         "matched_rewired": "Matched rewired", COMMON: "Common mode",
         "installed_physical_mean": "Installed mean"}


def error_plot(fig, bounds, conus, service, limits, ticks, value_x, precision):
    ax = fig.add_axes(bounds)
    nrmse = conus["nrmse"]
    order = sorted(nrmse, key=lambda k: nrmse[k][service])
    ax.set(xscale="log", xlim=limits, ylim=(len(order) - .5, -.5), xlabel="NRMSE (log scale)")
    ax.set_xticks(ticks, [f"{t:,}" for t in ticks])
    ax.minorticks_off()
    ax.set_yticks(range(len(order)), [NAMES[k] for k in order], fontsize=9.4)
    ax.tick_params(axis="y", length=0)
    ax.grid(axis="x")
    for i, k in enumerate(order):
        x = nrmse[k][service]
        color = PURPLE if k == DOWN else TEAL if i == 0 else SLATE
        ax.hlines(i, limits[0], x, lw=1.0, color=color if color != SLATE else GREY)
        ax.scatter(x, i, c=color, s=38 if k == DOWN or i == 0 else 22,
                   marker="D" if k == DOWN else "o", ec="white", lw=.55, zorder=3)
        ax.text(value_x, i, f"{x:,.{precision}f}", ha="right", va="center",
                transform=ax.get_yaxis_transform(), color=color, fontsize=9.4)
        ax.get_yticklabels()[i].set_color(color)
    return ax, order


def physical(fig, conus, check, n):
    panel(fig, .012, .990, "a", f"Same-day physical reconstruction · US CONUS, N = {n:,}")
    left, order = error_plot(fig, [.198, .742, .242, .190], conus, "physical",
                             (.235, 3.1), (.25, .5, 1, 2, 3), 1.315, 4)
    left.text(1.315, 1.04, "NRMSE", transform=left.transAxes, ha="right", fontsize=9.5)
    right = fig.add_axes([.568, .742, .295, .190], sharey=left)
    right.set(xscale="log", xlim=(.00068, 3.6), xlabel="Control − downstream NRMSE (log)")
    right.set_xticks([.001, .01, .1, 1, 3], ["0.001", "0.01", "0.1", "1", "3"])
    right.xaxis.set_minor_locator(plt.NullLocator())
    right.tick_params(axis="y", length=0, labelleft=False)
    right.grid(axis="x")
    right.spines["left"].set_visible(False)
    right.text(.5, 1.04, "Paired bootstrap, 95% CI", ha="center", transform=right.transAxes, fontsize=9.5)
    right.text(1.39, 1.04, "Gain (%)", ha="right", transform=right.transAxes, fontsize=9.5)
    for i, k in enumerate(order):
        if k == DOWN:
            label = "Ref."
        else:
            lo, hi = conus["uncertainty_summary"][k]["bootstrap"]["physical"]["interval_95"]
            delta = conus["nrmse"][k]["physical"] - conus["nrmse"][DOWN]["physical"]
            right.hlines(i, -hi, -lo, lw=1.2, color=PURPLE)
            right.vlines([-hi, -lo], i - .10, i + .10, lw=.75, color=PURPLE)
            right.scatter(delta, i, c=PURPLE, s=25, ec="white", lw=.4, zorder=3)
            label = f"{100 * check[US]['relative_gains']['physical'][k]:+.2f}"
            print(f"Fig 4a | {NAMES[k]} gain {label}%, control minus downstream CI {-hi:.6f}, {-lo:.6f}")
        right.text(1.39, i, label, transform=right.get_yaxis_transform(), ha="right",
                   va="center", fontsize=9.4, color=PURPLE if k == DOWN else SLATE)


def standardized(fig, conus, check):
    gaps = check["CONUS_downstream_minus_common_by_deletion"]
    full = conus["nrmse"][DOWN][STD] - conus["nrmse"][COMMON][STD]
    panel(fig, .012, .646, "b", "Equal-site standardized reconstruction")
    std_ax, _ = error_plot(fig, [.198, .412, .218, .180], conus, STD,
                           (220, 25000), (300, 1000, 5000, 20000), 1.485, 2)
    std_ax.text(1.485, 1.04, "NRMSE", transform=std_ax.transAxes, ha="right", fontsize=9.5)
    positive = sum(v > 0 for v in gaps.values())
    fig.text(.604, .644, f"Basin deletions · {positive}/{len(gaps)} positive", va="top", fontsize=9.8)
    ax = fig.add_axes([.624, .412, .358, .180])
    ax.set(xlim=(.25, len(gaps) + .75), ylim=(44, 98), yticks=range(50, 100, 10),
           xlabel="Omitted basin (HUC-2)", ylabel="Downstream − common")
    ticks = [int(k) for k in gaps if int(k) == 1 or int(k) % 3 == 0]
    ax.set_xticks(ticks, [f"{k:02d}" for k in ticks])
    ax.grid(axis="y")
    ax.axhline(full, color=SLATE, ls="--", lw=.85)
    for k, v in gaps.items():
        color = RED if v == min(gaps.values()) else PURPLE
        ax.vlines(int(k), full, v, color=STONE, lw=.85)
        ax.scatter(int(k), v, s=22, zorder=3, c=color, ec="white", lw=.45)
    ax.text(.97, .895, f"Full CONUS {full:+.2f}", transform=ax.transAxes, ha="right",
            color=SLATE, fontsize=9.3)
    for select, offset in [(min, (-6, 0)), (max, (0, 7))]:
        key = select(gaps, key=gaps.get)
        ax.annotate(f"{gaps[key]:+.2f}", (int(key), gaps[key]), xytext=offset,
                    textcoords="offset points", va="center", ha="right" if select == min else "center",
                    fontsize=9.3, color=RED if select == min else PURPLE)
    print(f"Fig 4b | full difference {full:+.2f}, positive {positive}/{len(gaps)}, "
          f"min {min(gaps.values()):+.2f}, max {max(gaps.values()):+.2f}")


def compare(fig, panels, check):
    rivers = (US, MS, OH, CE)
    nref, = {panels[k]["matched_rewired_count"] for k in rivers}
    panel(fig, .012, .322, "c", "Topology alignment did not predict directional gain")
    left = fig.add_axes([.142, .080, .328, .156])
    right = fig.add_axes([.602, .080, .378, .156], sharey=left)
    left.set(xlim=(-.005, .615), xticks=np.arange(0, .61, .2), xlabel=r"Spatial retention, $Q_1$")
    right.set(xlim=(-22.5, 18.0), xticks=[-20, -10, 0, 10], xlabel="Physical error drop vs. covariance only (%)")
    left.set_ylim(len(rivers) - .5, -.5)
    left.set_yticks(range(len(rivers)), [RIVERS[k] for k in rivers], fontsize=9.5)
    for ax in (left, right):
        ax.tick_params(axis="y", length=0, labelleft=ax is left)
        ax.grid(axis="x")
    right.spines["left"].set_visible(False)
    right.axvline(0, lw=.7, color=SLATE)
    left.legend(handles=[marker("Observed", PURPLE, "D", 4.8), marker(f"{nref} rewires", STONE, size=3.8)],
                ncol=2, loc="lower center", bbox_to_anchor=(.48, 1.02), handlelength=1, columnspacing=1.0)
    left.text(1.19, 1.09, "Rank", transform=left.transAxes, ha="center", fontsize=9.5)
    right.set_title("Same-day downstream prediction", pad=6, fontsize=9.9)
    for i, k in enumerate(rivers):
        row = check[k]
        refs = panels[k]["matched_rewired_Q1_spatial_nontrivial"]
        offsets = (np.arange(len(refs)) % 5 - 2) * .087
        left.scatter(refs, i + offsets, s=9, color=SLATE, alpha=.46, lw=0, clip_on=False)
        left.scatter(row["Q1"], i, marker="D", c=PURPLE, s=34, ec="white", lw=.55, zorder=4)
        rank = round(row["rank"] * (nref + 1))
        left.text(1.19, i, f"{rank}/{nref+1}", ha="center", va="center",
                  transform=left.get_yaxis_transform(), color=PURPLE, fontsize=9.4)
        gain = row["relative_gains"]["physical"]["covariance_only"] * 100
        right.barh(i, gain, height=.44, color=TEAL if gain > 0 else RED)
        right.annotate(f"{gain:+.2f}".replace("-", "−"), (gain, i),
                       xytext=(4 if gain > 0 else -4, 0), textcoords="offset points",
                       va="center", ha="left" if gain > 0 else "right", fontsize=9.4)
        print(f"Fig 4c | {RIVERS[k]} rank {rank}/{nref+1}, physical gain {gain:+.2f}%")


def generate():
    scores = read(17, "stage2_eval/tier2b_evaluation_summary.json")
    panels = scores["directed_mechanism"]["panels"]
    check = read(17, "../web_attachments/Round17_Verified_Metrics.json")["directed"]
    fig = plt.figure(figsize=(7.2, 6.9))
    physical(fig, panels[US], check, scores["usgs_nested_overlap"]["unique_gauges"])
    standardized(fig, panels[US], check)
    compare(fig, panels, check)
    save(fig, "fig4_directed_hydrology")
