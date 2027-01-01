"""First-hit forecasts. The common layout compares the same three models."""
from statistics import fmean
from math import isclose
from ledger import read, australian_losses
from visual import plt, NAVY, RED, TEAL, SLATE, INK, panel, save
from matplotlib.patches import Patch
from matplotlib.colors import to_rgb

MODELS = {
    "path_a": ("Structural forecaster", NAVY),
    "null_const_frac": ("Constant fraction", RED),
    "null_size_only_hazard_matched_reg": ("Size-only hazard", TEAL),
}
FIELDS = {"sea_level_pressure": "Sea-level pressure", "air_temperature": "Air temperature",
          "sustained_wind_speed": "Sustained wind"}
US, MS, OH, CE, FR = ("usgs_conus_L2_q", "usgs_mississippi_L1_q", "usgs_huc05_L0_q",
                      "lamah_ce_L0_q", "hubeau_L1_q")
RIVERS = {US: "US CONUS", MS: "Mississippi", OH: "Ohio HUC-05", CE: "LamaH-CE", FR: "Hub’Eau"}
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
    for key, name in [("all_5_primary", "Primary mean"),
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
    ax.xaxis.grid(False)
    ax.set_xticks(range(n), list(rows))
    ax.tick_params(axis="x", length=0, pad=4)
    for j in highlight:
        ax.axvspan(j - .48, j + .48, color="#EFF4F8", zorder=-2)
    if split is not None:
        ax.axvline(split - .5, color=SLATE, lw=.7, ls=":")
    for j, (name, row) in enumerate(rows.items()):
        print(f"Fig 3{letter} {name} (JLL, ELL, CBC)",
              {MODELS[k][0]: tuple(round(row[k][l], 9) for l in (JLL, ELL, CBC))
               for k in MODELS})
        for i, (model, (_, color)) in enumerate(MODELS.items()):
            x = j + (i - 1) * .247
            loss = row[model]
            pale = tuple(.37 * c + .63 for c in to_rgb(color))
            ax.bar(x, loss[ELL], .208, color=color)
            if model == "path_a" and event_shares and name in event_shares:
                ax.bar(x, loss[ELL] * event_shares[name], .208, color="none",
                       edgecolor="white", linewidth=0, hatch="////")
            ax.bar(x, loss[CBC], .208, bottom=loss[ELL], color=pale,
                   edgecolor=color, lw=.5)
        ax.annotate(f"{row['path_a'][JLL]:.3f}", xy=(j, 0), xytext=(0, -15),
                    textcoords="offset points", ha="center", va="top", fontsize=9.5,
                    color=NAVY, weight="bold", annotation_clip=False)
    return ax


def generate():
    side = read(10, "stage3c_reporting_sidecar.json")
    au = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    hydro = read(17, "stage2_eval/tier2b_evaluation_summary.json")["level1"]
    verified = read(17, "../web_attachments/Round17_Verified_Metrics.json")["level1"]
    roster = read(8, "stage3b_roster_summary.json")["prior_use_crosswalk_summary"]
    sizes = [x["eligible_site_count"] for x in roster.values()]
    fig = plt.figure(figsize=(7.08, 7.05))
    panel(fig, .014, .989, "a", f"Scale-out to {min(sizes):,}–{max(sizes):,} eligible sites")
    wins = side["strata_summary"]["all_5_primary"]["joint_wins_vs_all6_nulls"]["path_a"]
    fig.text(.982, .969, f"{wins}/{side['scoring']['slices']} slices won on JLL and Brier score",
             ha="right", color=NAVY, weight="bold")
    handles = [Patch(fc=c, label=name) for name, c in MODELS.values()]
    handles.extend([Patch(fc=SLATE, label="Event loss"),
                    Patch(fc="#D7DEE5", ec=SLATE, lw=.5, label="Conditional budget")])
    fig.legend(handles=handles, loc="center", bbox_to_anchor=(.51, .935), ncol=5,
               handlelength=1.3, handletextpad=.45, columnspacing=1.55)
    scale = scale_out(side)
    grouped(fig, [.075, .734, .91, .167], scale, "a", [0], len(scale)-1)
    loss = scale["Primary mean"]["path_a"]
    fig.text(.022, .656, "Bold values give structural JLL", color=NAVY, weight="bold")
    fig.text(.982, .656, f"Primary mean   {loss[JLL]:.3f} = {loss[ELL]:.3f} event + "
             f"{loss[CBC]:.3f} conditional", ha="right", color=SLATE)

    n = au["native_availability_summary"][next(iter(FIELDS))]["n_sites"]
    panel(fig, .014, .621, "b", f"Blind transfer to Australian meteorology ({n} stations)")
    fields = australian_losses()
    grouped(fig, [.075, .398, .509, .168], {name: fields[k] for k, name in FIELDS.items()}, "b")
    directions = au["directions"]["anomalies"]
    predictions = directions["predictions"]
    held = [v for k, v in predictions.items() if not k.startswith("d_eff")]
    training = [v for k, v in predictions.items() if k.startswith("d_eff")]
    ratios = f"{sum(held)}/{len(held)} held-out + {sum(training)}/{len(training)} training ranks"
    def order(key, precision):
        return " < ".join(f"{directions['variables'][k][key]:.{precision}f}" for k in FIELDS)

    fig.text(.617, .552, ratios, weight="bold", color=NAVY)
    fig.text(.617, .517, "Pressure, temperature, wind", color=SLATE)
    fig.text(.617, .477, r"Effective rank  $d_{\rm eff}$    " + order("d_eff_std", 1))
    fig.text(.617, .443, "Fixed-budget NRMSE", color=SLATE)
    fig.text(.617, .412, order("fixed_nrmse", 3), weight="bold")
    preds_au = read(13, "tier1a_freeze_diagnostics_compact.json")["level1_predictions_compact"]
    curves_au = {(r["variable"], r["rotation"], r["placement"], r["service"]): r
                 for r in read(14, "stage2_eval/tier1c_eval_curves_compact.json")}
    strict_p = [r for r in preds_au if r["variable"] == "sea_level_pressure" and r["eps_ratio"] == 0.25]
    p_below = 0
    for p in strict_p:
        c = curves_au[(p["variable"], p["rotation"], p["placement"], p["metric"])]
        if c["errors"][0] <= p["eps_abs"]:
            raise ValueError("Unexpected zero-sensor hit in strict pressure set")
        hit = next((b for b, e in zip(c["budgets"], c["errors"]) if b > 0 and e <= p["eps_abs"]), None)
        lo = p["models"]["path_a"]["central_90_interval"]["lower"]
        if hit is not None and hit < lo:
            p_below += 1
    fig.text(.617, .37, f"{p_below}/{len(strict_p)} strict pressure hits below 90% CIs.", color=INK)
    fig.text(.617, .34, "Lower JLL on temperature and wind.")
    print("Fig 3b anomaly contrasts", ratios, order("d_eff_std", 6), order("fixed_nrmse", 6))

    rivers = {**hydro["primary"], **hydro["nested_sensitivity"], **hydro["conditional_secondary"]}
    fr = rivers[FR]
    n_short = sum(t["lead_gap_years_from_train_end"] == 1 and t["passed"] for t in rivers.values())
    dels = verified[US]["deletion_pass_usable_total"]
    panel(fig, .014, .313, "c", "Frozen river forecasts on historical holdouts")
    fig.text(.982, .293, f"US CONUS passed {dels[0]}/{dels[-1]} basin deletions",
             ha="right", color=NAVY, weight="bold")
    rows = {"Parent mean": hydro["equal_parent"]["losses"]}
    rows.update({name: rivers[k]["losses"] for k, name in RIVERS.items()})
    desc = verified["descriptive_French_subset"]
    ax = grouped(fig, [.075, .125, .91, .13], rows, "c", [0], len(rows)-1,
                 {RIVERS[FR]: desc["event_share"]})
    ax.text(1/(2*len(rows)), 1.06, "Joint pass" if hydro["passed"] else "Joint failure",
            transform=ax.transAxes, ha="center", fontsize=9.4, color=RED, weight="bold")
    ax.text(.5, 1.06, f"{n_short}/{len(rivers)-1} passed with one intervening year",
            transform=ax.transAxes, ha="center", fontsize=9.4, color=TEAL, weight="bold")
    ax.text(1-1/(2*len(rows)), 1.06, f"{fr['lead_gap_years_from_train_end']} years",
            transform=ax.transAxes, ha="center", fontsize=9.4, color=RED, weight="bold")
    std = verified["primary"]["standardized_no_hits"]
    total = sum(t["services"][STD]["scored"] for t in hydro["primary"].values())
    tol = max(t["eps_ratio"] for t in fr["targets"])
    sub = [t for t in fr["targets"] if t["status"] == "no_hit"
           and t["service"] == STD and t["eps_ratio"] == tol]
    fig.text(.022, .045, f"Primary standardized targets right-censored   {std}/{total}"
             f"      Hub’Eau   {fr['censored']}/{fr['scored']} no-hits, {fr['unscorable']} unsupported", fontsize=9.5)
    fig.text(.022, .014, f"France (post hoc)   {len(sub)} standardized no-hits (ε = {tol:.2f}) · "
             f"{desc['event_share']:.2%} of event loss · {desc['fraction_net_JLL_excess_vs_const']:.2%} "
             "of excess JLL vs. constant fraction", color=NAVY, fontsize=9.0)
    print("Fig 3c primary censored", std, total, "CONUS deletions", dels,
          "France", fr["censored"], fr["scored"], fr["unscorable"], "post hoc", len(sub), tol, desc)
    save(fig, "fig3_density_forecasting")
