"""First-hit forecasts. The common layout compares the same three models."""
from statistics import fmean
from math import isclose
from ledger import read, australian_losses, FIELDS, RIVERS, US, FR, strict_pressure
from visual import plt, NAVY, RED, TEAL, SLATE, AMBER, PURPLE, marker, panel, save
from matplotlib.patches import Patch
from matplotlib.colors import to_rgb

MODELS = {
    "path_a": ("Structural", NAVY),
    "null_const_frac": ("Constant fraction", RED),
    "null_size_only_hazard_matched_reg": ("Size-only hazard", TEAL),
}
STD = "equal_site_standardized"
JLL, ELL, CBC = "joint_log_loss", "event_log_loss", "conditional_budget_contribution"


def scale_out(side):
    primary = read(9, "stage3c_primary_5l2_scored_report.json")
    retro = read(9, "stage3c_retro_epa_scored_report.json")
    analysis = read(9, "stage3c_path1_path2_analysis.json")["strata_summary"]
    groups = side["strata_summary"]
    roster = read(8, "stage3b_roster_summary.json")["prior_use_crosswalk_summary"]
    names = {"eea_europe_L2": "EEA EU", "webtris_all_active_L2": "UK WebTRIS",
             US: "US CONUS", "tamu_voltage_N10000": "TAMU", "simbench_L2": "SimBench"}
    for k in ("tamu_voltage_N10000", "simbench_L2"):
        names[k] += f" {roster[k]['eligible_site_count']/1000:.0f}k"
    parents = groups["all_5_primary"]["families"]
    rows = {}
    for key, name in [("all_5_primary", f"Primary {len(parents)}-L2 mean"),
                      *[("panel_" + k, name) for k, name in names.items()],
                      ("retro_epa_l2", "US EPA (retro.)")]:
        group = groups[key]
        family = group["families"][0] if key.startswith("panel_") else None
        slices = (retro if key == "retro_epa_l2" else primary)["slices"]
        row = {}
        for model in MODELS:
            # The influence stored per slice is the reduced mean minus the full mean.
            # Invert this difference to recover each full-precision parent score.
            total = fmean(x["metrics"][model]["proper_log_score"] for x in slices)
            if family:
                total -= (len(parents) - 1) * fmean(
                    x["leave_one_family_influence"][family][model]["proper_log_score"]
                    for x in slices)
            if not group["positive_hit"]:
                event = total
            elif key == "all_5_primary" and model == "path_a":
                event = side["path_a_decomposition"]["hit_nohit_log_loss"]
            else:
                # The auxiliary breakdown records event losses to four places.
                event = analysis[key]["models"][model]["hit_nohit_log_loss"]
            row[model] = {JLL: total, ELL: event, CBC: total - event}
        if not isclose(row["path_a"][JLL], group["path_a_log_loss"], abs_tol=5.1e-9):
            raise ValueError(f"Unmatched scale-out family for {name}")
        rows[name] = row
    return rows


def grouped(fig, bounds, rows, letter, highlight=(), split=None, event_shares=None):
    ax = fig.add_axes(bounds)
    n = len(rows)
    top = 1 + int(max(row[model][JLL] for row in rows.values() for model in MODELS))
    ax.set(xlim=(-.5, n - .5), ylim=(0, top), ylabel="Joint log loss (nats)")
    ax.set_yticks(range(top + 1))
    ax.grid(axis="y")
    ax.set_xticks(range(n), list(rows))
    ax.tick_params(axis="x", length=0, pad=4)
    for j in highlight:
        ax.axvspan(j - .48, j + .48, color="#F2F6F9", zorder=-2)
    if split is not None:
        ax.axvline(split - .5, color=SLATE, lw=.6, ls=":")
    for j, (name, row) in enumerate(rows.items()):
        print(f"Fig 3{letter} {name} (JLL, ELL, CBC)",
              {MODELS[k][0]: tuple(round(row[k][l], 9) for l in (JLL, ELL, CBC)) for k in MODELS})
        for i, (model, (_, color)) in enumerate(MODELS.items()):
            x = j + (i - 1) * .242
            loss = row[model]
            pale = tuple(.35 * c + .65 for c in to_rgb(color))
            ax.bar(x, loss[ELL], .208, color=color)
            if model == "path_a" and event_shares and name in event_shares:
                ax.bar(x, loss[ELL] * event_shares[name], .208, color="none",
                       edgecolor="white", linewidth=0, hatch="////")
            ax.bar(x, loss[CBC], .208, bottom=loss[ELL], color=pale, edgecolor=color, lw=.45)
            if model == "path_a":
                ax.annotate(f"{loss[JLL]:.3f}", (x, loss[JLL]), (-3, 3), ha="center",
                            textcoords="offset points", color=NAVY, fontsize=7.8)
    return ax


def weather(fig, au):
    panel(fig, .012, .669, "b", "Blind forecasting in Australia")
    scores = australian_losses()
    grouped(fig, [.068, .419, .437, .184], {v: scores[k] for k, v in FIELDS.items()}, "b")
    below, n = strict_pressure()
    fig.text(.288, .362, f"Strict pressure · {below}/{n} hits below the 90% prediction interval",
             ha="center", color=SLATE)
    a = au["directions"]["anomalies"]
    tests = a["predictions"]
    fields = [a["variables"][k] for k in FIELDS]
    ax = fig.add_axes([.558, .419, .43, .184])
    ax.set(xlim=(-.55, 2.55), ylim=(0, 1.23))
    ax.spines["left"].set_visible(False)
    ax.set_yticks([])
    ax.tick_params(axis="x", length=0, pad=4)
    ax.set_xticks(range(3), [r"Rank, $d_{\mathrm{eff}}$", "Fixed-budget\nNRMSE", "Coherence\nexcess"])
    fig.text(.555, .667, f"Anomaly contrasts · {sum(tests.values())}/{len(tests)} confirmed",
             va="top", fontsize=9)
    colors = (NAVY, AMBER, PURPLE)
    fig.legend(handles=[marker(label, c, "s", 4.5) for label, c in zip(FIELDS.values(), colors)],
               loc="center", bbox_to_anchor=(.773, .624), ncol=3, handlelength=1)
    for i, values in enumerate(([r["d_eff_std"] for r in fields], [r["fixed_nrmse"] for r in fields],
                                 [r["physical"]-r["rewired"] for r in fields])):
        for j, (v, color) in enumerate(zip(values, colors)):
            x, h = i+(j-1)*.307, v/max(values)
            ax.bar(x, h, .168, color=color, alpha=.91)
            ax.annotate(f"{v:.{1 if i == 0 else 3}f}", (x, h), (0, 3), ha="center",
                        textcoords="offset points", fontsize=7.8)
        print(f"Fig 3b | anomaly descriptor {i+1} (pressure, temperature, wind)", values)
    fig.text(.77, .349, "Heights scaled to each descriptor’s maximum", color=SLATE, ha="center")
    print(f"Fig 3b | strict pressure {below}/{n} below interval, contrasts {sum(tests.values())}/{len(tests)}")


def river_holdout(fig):
    hydro = read(17, "stage2_eval/tier2b_evaluation_summary.json")["level1"]
    verified = read(17, "../web_attachments/Round17_Verified_Metrics.json")["level1"]
    rivers = {**hydro["primary"], **hydro["nested_sensitivity"], **hydro["conditional_secondary"]}
    fr = rivers[FR]
    panel(fig, .012, .324, "c", "Frozen river forecasts on temporal holdouts")
    rows = {"Parent mean": hydro["equal_parent"]["losses"]}
    rows.update({name: rivers[k]["losses"] for k, name in RIVERS.items()})
    desc = verified["descriptive_French_subset"]
    ax = grouped(fig, [.068, .088, .918, .166], rows, "c", [0], len(rows)-1, {RIVERS[FR]: desc["event_share"]})
    for gap in sorted({r["lead_gap_years_from_train_end"] for r in rivers.values()}):
        indices = [i for i,k in enumerate(RIVERS, 1) if rivers[k]["lead_gap_years_from_train_end"] == gap]
        passed = sum(r["passed"] for r in rivers.values() if r["lead_gap_years_from_train_end"] == gap)
        label = f"{gap}-yr gap" + (f" · {passed}/{len(indices)} passed" if len(indices) > 1 else "")
        x0, x1 = min(indices)-.40, max(indices)+.40
        ax.plot([x0,x0,x1,x1], [1.02,1.055,1.055,1.02], transform=ax.get_xaxis_transform(),
                clip_on=False, color=SLATE, lw=.55)
        ax.text((x0+x1)/2, 1.085, label, ha="center", transform=ax.get_xaxis_transform())
    tol = max(t["eps_ratio"] for t in fr["targets"])
    sub = [t for t in fr["targets"] if t["status"] == "no_hit" and t["service"] == STD and t["eps_ratio"] == tol]
    label = (f"Hub’Eau (post hoc) · {len(sub)} standardized no-hits at ε = {tol:.2f} "
             f"account for {desc['event_share']:.2%} of structural event loss")
    fig.legend(handles=[Patch(fc=NAVY, ec="white", hatch="////", lw=0, label=label)],
               loc="center", bbox_to_anchor=(.52, .021), handlelength=1.6)
    print("Fig 3c | joint pass", hydro["passed"], "France post hoc", len(sub), tol, desc["event_share"])


def generate():
    side = read(10, "stage3c_reporting_sidecar.json")
    au = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    roster = read(8, "stage3b_roster_summary.json")["prior_use_crosswalk_summary"]
    sizes = [x["eligible_site_count"] for x in roster.values()]
    fig = plt.figure(figsize=(7.2, 6.9))
    panel(fig, .012, .99, "a", f"Cross-scale sensor-budget forecasts · {min(sizes):,}–{max(sizes):,} eligible sites")
    handles = [Patch(fc=c, label=name) for name, c in MODELS.values()]
    handles.extend([Patch(fc=SLATE, label="Event loss"),
                    Patch(fc="#D7DEE5", ec=SLATE, lw=.5, label="Conditional budget")])
    fig.legend(handles=handles, loc="center", bbox_to_anchor=(.516, .937), ncol=len(handles),
               handlelength=1.3, columnspacing=1.8)
    scale = scale_out(side)
    grouped(fig, [.068, .727, .918, .18], scale, "a", [0], len(scale)-1)
    weather(fig, au)
    river_holdout(fig)
    save(fig, "fig3_density_forecasting")
