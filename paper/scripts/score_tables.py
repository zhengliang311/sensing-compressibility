"""Main scorecard, river holdouts and the acquisition record in booktabs format."""
from datetime import date, datetime
from statistics import fmean

from ledger import read, TABLES
import portfolio_tables


US, FR = "usgs_conus_L2_q", "hubeau_L1_q"
RIVERS = {
    US: "US CONUS", FR: "France (Hub'Eau)", "usgs_mississippi_L1_q": "Mississippi",
    "usgs_huc05_L0_q": "Ohio (HUC-05)", "lamah_ce_L0_q": "LamaH-CE",
}
STRUCT, CONST, SIZE = "path_a", "null_const_frac", "null_size_only_hazard_matched_reg"
MODELS = (STRUCT, CONST, SIZE)
DOWN, COMMON = "downstream_directed", "common_mode_only"
PHYS, STD = "physical", "equal_site_standardized"
CONTROLS = {
    DOWN: "Downstream directed", "symmetrized": "Symmetrized",
    "covariance_only": "Covariance only", "reversed_directed": "Reversed directed",
    "matched_rewired": "Matched rewired", COMMON: "Common mode",
    "installed_physical_mean": "Installed mean",
}
OPTION_B = portfolio_tables.OPTION_B
POLICIES = {
    OPTION_B: "Regime envelope (B)", "option_a_partial_pool": "Partial pooling (A)",
    "all_six_max": "Maximum envelope", "latest_three_max": "Latest-three maximum",
    "pooled_legacy": "Pooled legacy", "calibrated_lw": "Calibrated LW",
    "historical_d1_replay": "Historical replay",
}


def grid(spec, headers, rows, *, superheader=(), row_gap=None, subtotal=None):
    """Full-width alignment with optional space between networks."""
    lines = [r"\begin{tabular*}{\linewidth}{@{\extracolsep{\fill}}" + spec + r"@{}}",
             r"\toprule", *superheader, " & ".join(headers) + r" \\", r"\midrule"]
    for i, row in enumerate(rows):
        if i and row_gap:
            lines.append(rf"\addlinespace[{row_gap}]")
        if row is None:
            lines.append(r"\addlinespace[3pt]")
        else:
            lines.append(" & ".join(map(str, row)) + r" \\")
    if subtotal:
        lines.extend([r"\midrule", " & ".join(subtotal) + r" \\"])
    lines += [r"\bottomrule", r"\end{tabular*}\par"]
    return "\n".join(lines)


def write_table(name, parts, size=9, leading=11):
    """The manuscript supplies the float, placement, caption and cross-reference."""
    body = "\n\\smallskip\n".join(parts)
    source = rf"""\begingroup
\centering
\fontsize{{{size}}}{{{leading}}}\selectfont
\setlength{{\tabcolsep}}{{2.5pt}}
\renewcommand{{\arraystretch}}{{1}}
{body}
\endgroup
"""
    (TABLES / (name + ".tex")).write_text(source, encoding="utf-8")


def note(text):
    return r"\begin{minipage}{\linewidth}\raggedright " + text + r"\end{minipage}\par"


def verdict(flag):
    return "Pass" if flag else "Fail"


def delta(x):
    return f"$ {x:+.4f}$"


def pct(x):
    return rf"{100*x:.2f}\%"


def rank(panel):
    n = panel["matched_rewired_count"] + 1
    return f"{round(panel['Q1_topology_empirical_p']*n)}/{n}"


def gain_status(record):
    if record["status"] == "infeasible_comparator" and all(g is None for g in record["success_gains"].values()):
        return "Undefined (infeasible comparator)"
    raise ValueError("The recorded gain status requires updated reporting.")


def days(period):
    start, end = map(date.fromisoformat, period)
    return (end - start).days


def l2_operating_records():
    audit = read(9, "stage3c_q3_and_tamu_audit.json")
    predictor = read(10, "stage3c_reporting_sidecar.json")["q3"]["predictor"]
    primary = read(8, "stage3b_freeze_summary.json")["target_panels"]
    records = {}
    for panel in [*primary, "epa_us_L2"]:
        records[panel], = (r for r in audit["panels"][panel]["budget_sufficiency_rows"]
                           if r["method"] == OPTION_B and r["predictor"] == predictor)
    blocks, = {r["shift"]["calibration_block_count"] for r in records.values()}
    return primary, records, blocks


def scorecard(h, v, panels, actions):
    l2 = read(9, "stage3c_primary_5l2_scored_report.json")
    side = read(10, "stage3c_reporting_sidecar.json")
    au = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    development = side["strata_summary"]["all_5_primary"]
    slices = l2["slices"]
    au_level = au["level1"]
    parents = h["level1"]["equal_parent"]
    direction = h["directed_mechanism"]["panels"][US]
    err = direction["nrmse"]
    std_harm = 100 * (err[DOWN][STD] / err[COMMON][STD] - 1)
    n_won = sum(e[PHYS] > err[DOWN][PHYS] for e in err.values())
    comparison = f"all {n_won}" if n_won == len(err) - 1 else f"{n_won} of {len(err)-1}"
    short = [p for p in panels.values() if p["lead_gap_years_from_train_end"] == 1]
    physics = au["directions"]["anomalies"]["predictions"]
    held = [val for k, val in physics.items() if not k.startswith("d_eff")]
    training = [val for k, val in physics.items() if k.startswith("d_eff")]
    evidence = [
        ("Two-parent transfer (Level 1)", "level1",
         rf"JLL difference vs.\ constant fraction {delta(parents['path_a_minus_null'][CONST]['joint_log_loss'])}"),
        ("Directed reconstruction (M2)", "directed_mechanism",
         rf"Topology rank {rank(direction)}; std. error ${std_harm:+.2f}\%$ vs.\ common mode "
         rf"($>1\%$ cap), physical NRMSE ${err[DOWN][PHYS]:.4f}$, lower than {comparison} controls"),
        ("Operational reliability (G3)", "g3",
         f"Option B US and French false feasibility {pct(actions[US]['full'][OPTION_B]['ff_rate'])}"
         f" and {pct(actions[FR]['full'][OPTION_B]['ff_rate'])}"),
    ]
    decisions = grid(r"ll>{\raggedright\arraybackslash}p{0.58\linewidth}",
                     ["Hydrological test", "Verdict", "Primary evidence"],
                     [(test, r"\textbf{" + verdict(v["endpoints"][key]) + "}", obs)
                      for test, key, obs in evidence], row_gap="2pt")
    scores = [
        ("Hydrology", parents["scored"], parents["nominal"],
         [[parents["losses"][k][metric] for k in MODELS] for metric in ("joint_log_loss", "brier")]),
        ("L2 scale-out", l2["n_scored"], l2["n_targets"],
         [[fmean(cell["metrics"][k][metric] for cell in slices) for k in MODELS]
          for metric in ("proper_log_score", "achievability_brier")]),
        ("Australia", sum(f["scored"] for f in au_level["variables"].values()), au_level["nominal"],
         [[au_level["macro"][k][i] for k in MODELS] for i in range(len(au_level["loss_order"]))]),
    ]
    score_rows = []
    for cohort, scored, nominal, metrics in scores:
        for metric, values in zip(("JLL", "Brier"), metrics):
            score_rows.append([cohort if metric == "JLL" else "", f"{scored}/{nominal}" if metric == "JLL" else "",
                               metric, *(f"{n:.4f}" for n in values)])
        print(f"Table 1 {cohort} {scored}/{nominal} JLL, Brier [structural, constant, size] {metrics}")
    losses = grid("lrlrrr", ["Evaluation", "Scored", "Loss", "Structural", "Constant fraction",
                             "Size-only hazard"], score_rows)
    fields = portfolio_tables.FIELDS
    met = next(r for r in au["g3"] if r["primary"])
    primary, _, replay_count = l2_operating_records()
    risks = [(f"L2 scale-out ({len(primary)} primary)", side["q3"]["primary"][OPTION_B])]
    risks.extend((fields[k], met["variables"][k]["full"][OPTION_B]) for k in fields)
    risks.extend((RIVERS[k], actions[k]["full"][OPTION_B]) for k in RIVERS)
    risk_rows = []
    for label, x in risks:
        risk_rows.append([label, f"{x['queries']:,}", f"{x['false_feasible']:,}/{x['declarations']:,}",
                          pct(x["false_feasible"] / x["declarations"]),
                          f"{x['false_abstain']:,}/{x['achievable']:,}", pct(x["false_abstain"] / x["achievable"])])
    operating = grid("lrrrrr", ["Regime envelope (Option B)", "Queries", "Failed/decl.",
                                "FF rate", "Missed/achiev.", "FA rate"], risk_rows)
    print("Table 1 hydrological verdicts", v["endpoints"], "FF and FA", risk_rows)
    wins = development["joint_wins_vs_all6_nulls"][STRUCT]
    if any(test["passed"] for test in (au_level, au["g1"], au["g2"], met, au["g4"])):
        raise ValueError("Australian transfer verdicts have changed")
    text = (
        rf"The two primary river networks carry equal weight in the transfer test. In US CONUS, "
        rf"equal-site standardized NRMSE for same-day reconstruction was "
        rf"{err[DOWN][STD]:.2f} downstream and {err[COMMON][STD]:.2f} for common mode. "
        rf"Both G3 gains are \emph{{{gain_status(h['g3'])}}}."
    )
    transfer = (
        rf"Joint log loss (JLL, nats) and Brier score are lower for better forecasts. The structural forecaster "
        rf"beat all {len(side['scoring']['nulls'])} baselines on both scores in {wins}/{len(slices)} slices across "
        rf"{len(development['families'])} scale-out panels. In blind Australian transfer, {sum(held)}/{len(held)} "
        rf"held-out anomaly contrasts plus {sum(training)}/{len(training)} training ranks agreed with predictions; "
        rf"equal-field transfer and all four engineering gates failed. "
        rf"With one intervening year, {sum(p['passed'] for p in short)}/{len(short)} river panels "
        rf"met their individual point criteria."
    )
    calendar = actions[US]["calendar"]
    blocks = calendar["calibration"]
    length = days(blocks[0])
    warmup = days(calendar["warmup"])
    scope = (
        "FF counts failures among declarations and FA counts missed achievable queries. "
        f"L2 scale-out divided the second half of training into one warm-up and {replay_count} replay blocks "
        "on ceiling-of-total grids and evaluated each query once in a single validation window. "
        f"Australia and the rivers used {warmup + sum(map(days, blocks))}-day calendar calibration "
        f"and repeated {length}-day evaluation blocks on canonical capacity grids. "
        "The Mississippi and Ohio basins are nested within US CONUS. LamaH-CE is a conditional secondary analysis. "
        "Historical river holdouts were scored once after an acquisition deviation (Supplementary Table~S6)."
    )
    write_table("table1_master_scorecard",
                [decisions, note(text), losses, note(transfer), operating, note(scope)], 8, 9.6)


def level_one(h, v, panels):
    combined = h["level1"]["equal_parent"]
    cases = [(name, panels[key]) for key, name in RIVERS.items()] + [("Equal parents", combined)]
    results, baselines = [], []
    uncertainty = {"joint_log_loss": [], "brier": []}
    for label, case in cases:
        score = case["losses"][STRUCT]
        boot = case["bootstrap"]
        drops = case["spatial_deletions"]
        del_counts = [sum(d["passed"] is True for d in drops), sum(d["usable"] for d in drops), len(drops)]
        hits = (sum(p["positive_hits"] for p in h["level1"]["primary"].values())
                if case is combined else case["positive_hits"])
        no_hit = case["scored"] - hits
        unscored = case["nominal"] - case["scored"]
        passed = h["level1"]["passed"] if case is combined else case["passed"]
        results.append([label, case.get("lead_gap_years_from_train_end", "--"), f"{hits}/{case['scored']}",
                        no_hit, unscored, *(f"{score[k]:.4f}" for k in ("joint_log_loss", "event_log_loss",
                                               "conditional_budget_contribution", "brier")), verdict(passed)])
        baselines.append([label, *(f"{case['losses'][k][m]:.4f}" for k in (CONST, SIZE)
                                   for m in ("joint_log_loss", "brier")),
                          f"{boot['usable']:,}/{boot['replicates']:,}", "/".join(map(str, del_counts))])
        for metric, rows in uncertainty.items():
            contrasts = [label]
            for k in (CONST, SIZE):
                low, high = boot["path_a_minus_null"][k][metric]
                contrasts.extend([delta(case["path_a_minus_null"][k][metric]), f"$[{low:+.4f}, {high:+.4f}]$"])
            rows.append(contrasts)
        print("S2", label, f"hits/scored={hits}/{case['scored']}", score,
              "contrasts, intervals", boot["path_a_minus_null"],
              "usable, deletions", baselines[-1][-2:])
    summary = grid("lrrrrrrrrl", ["River network", "Gap", "Hits/scored", "NH", "IS", "JLL", "ELL", "CBC",
                                   "Brier", "Test"], results)
    controls = grid("lrrrrrr", ["River network", "JLL (C)", "Brier (C)", "JLL (S)", "Brier (S)", "Draws",
                               "Deletions"], baselines)
    ci = combined["bootstrap"]["percentiles"]
    interval = rf"{ci[1] - ci[0]}\% CI"
    contrasts = [grid("lrrrr", ["River network", r"$\Delta$" + name + " (C)", interval,
                                r"$\Delta$" + name + " (S)", interval], uncertainty[metric])
                 for name, metric in [("JLL", "joint_log_loss"), ("Brier", "brier")]]
    primary = h["level1"]["primary"]
    std_scored = sum(p["services"][STD]["scored"] for p in primary.values())
    french = primary[FR]
    subset = v["level1"]["descriptive_French_subset"]
    targets = [t for t in french["targets"] if t["service"] == STD and t["status"] == "no_hit"]
    tol = max(t["eps_ratio"] for t in targets)
    selected = [t for t in targets if abs(t["eps_ratio"] - tol) < 1e-9]
    structural, constant = (sum(t["forecasts"][model]["losses"]["event_log_loss"] for t in selected)
                            for model in (STRUCT, CONST))
    excess = structural - constant
    print("S2 French no-hits", len(selected), "Path A, constant fraction, net excess", structural, constant, excess)
    scope = (
        "Gap counts calendar years between training and evaluation. NH denotes right-censored no-hits, "
        "and IS denotes insufficient support. Joint log loss (JLL) is event log loss (ELL) plus the hit-weighted "
        "conditional budget contribution (CBC), in nats. The Brier score measures achievability error. "
        "Individual panel tests require strictly lower mean JLL and no higher Brier score than both reference "
        "baselines. The joint test weights US CONUS and France equally, "
        "with counts summed across parents. Mississippi and Ohio are nested US analyses. "
        "LamaH-CE is a conditional secondary analysis."
    )
    explanation = (
        "C denotes constant fraction and S denotes the size-only hazard. Draws count usable paired block-bootstrap "
        "replicates out of those scheduled. Deletions report passing, usable and scheduled spatial omissions, "
        "in that order. Each contrast subtracts the indicated baseline from the structural forecaster."
    )
    diagnostic = (
        rf"All {v['level1']['primary']['standardized_no_hits']}/{std_scored} scorable standardized primary targets "
        rf"were right-censored. In France, the held gauges resolved across rotations numbered "
        rf"{', '.join(str(r['held_resolved']) for r in french['availability']['rotations'])} "
        rf"out of {french['availability']['rotations'][0]['held_target']['sites']}. "
        rf"In a post hoc analysis of {len(selected)} standardized no-hits at $\varepsilon={tol:.2f}$, "
        rf"event loss summed to {structural:.2f} nats for Path A ({pct(subset['event_share'])} of French event loss) "
        rf"and {constant:.2f} for constant fraction. The net excess of {excess:.2f} nats accounts for "
        rf"{pct(subset['fraction_net_JLL_excess_vs_const'])} of the French JLL excess over constant fraction. "
        rf"Predicted no-hit probabilities "
        rf"ranged from {100*subset['no_hit_p_range'][0]:.4f}\% to {100*subset['no_hit_p_range'][1]:.4f}\%."
    )
    write_table("si_table_s2_level1_hydrology",
                [summary, note(scope), controls, note(explanation), *contrasts, note(diagnostic)])


def directed(h, v):
    routed = h["directed_mechanism"]["panels"]
    losses, topology, intervals = [], [], []
    for key, label in RIVERS.items():
        panel = routed[key]
        if not panel["routed"]:
            continue
        info = v["directed"][key]
        topology.append([label, f"{info['Q1']:.4f}", f"{info['reference_mean']:.4f}", rank(panel),
                         verdict(panel["topology_retention_passed"]), verdict(panel["predictive_advantage_passed"])])
        if losses:
            losses.append(None)
        print("S3", label, "topology", topology[-1][1:], "physical and standardized NRMSE, lower draws")
        for method, name in CONTROLS.items():
            err = panel["nrmse"][method]
            row = [label if method == DOWN else "", name]
            for service in (PHYS, STD):
                row.append(f"{err[service]:,.2f}" if err[service] >= 100 else f"{err[service]:,.4f}")
                if method == DOWN:
                    row += ["--", "--"]
                else:
                    draws = panel["uncertainty_summary"][method]["bootstrap"][service]
                    gain = info["relative_gains"][service][method]
                    row.extend([rf"$ {gain*100:+.2f}\%$", f"{draws['downstream_lower']:,}/{draws['usable']:,}"])
            losses.append(row)
            print(" ", name, err[PHYS], row[4], err[STD], row[-1])
    errors = grid("llrrrrrr", ["Network", "Predictor", "Phys.", "Gain", "Draws", "Std.", "Gain", "Draws"],
                  losses, superheader=[
                      r"& & \multicolumn{3}{c}{Physical NRMSE} & \multicolumn{3}{c}{Standardized NRMSE} \\",
                      r"\cmidrule(lr){3-5}\cmidrule(lr){6-8}"])
    us = routed[US]
    for method, name in CONTROLS.items():
        if method == DOWN:
            continue
        boot = us["uncertainty_summary"][method]["bootstrap"]
        row = [name]
        for service in (PHYS, STD):
            lo, hi = boot[service]["interval_95"]
            if service == PHYS:
                row.append(f"$[{lo:+.4f}, {hi:+.4f}]$")
            else:
                # Keep thousands separators tight in math mode.
                low, high = (f"{x:+,.2f}".replace(",", "{,}") for x in (lo, hi))
                row.append(f"$[{low}, {high}]$")
        intervals.append(row)
    conus = grid("lrr", ["CONUS control (downstream minus control)", r"Physical 95\% CI",
                         r"Standardized 95\% CI"], intervals)
    retention = grid("lrrrll", ["Network", r"$Q_1$", "Null mean", "Rank", "Topology", "Prediction"], topology)
    gaps = v["directed"]["CONUS_downstream_minus_common_by_deletion"]
    full = us["nrmse"][DOWN][STD] - us["nrmse"][COMMON][STD]
    smallest, largest = min(gaps, key=gaps.get), max(gaps, key=gaps.get)
    metric = (
        rf"Normalized root-mean-square errors use physical (Phys.) or equal-site standardized (Std.) service "
        rf"with the corresponding A-optimal layout. Gain measures the relative reduction in error for downstream "
        rf"versus each control. The Draws columns count paired bootstrap replicates favouring downstream out of usable draws. "
        rf"Confidence intervals (CIs) use the paired block bootstrap and report downstream minus control "
        rf"(opposite in sign to the control-minus-downstream intervals plotted in Fig.~4a). "
        rf"Matched rewiring averages {us['matched_rewired_count']} networks."
    )
    deletion = (
        rf"US CONUS alone determined the joint test. France lacked an eligible routing graph. The standardized "
        rf"downstream minus common-mode gap was {delta(full)}. It remained positive for "
        rf"{sum(x>0 for x in gaps.values())}/{len(gaps)} HUC-2 basin deletions, ranging from "
        rf"{delta(gaps[smallest])} without HUC-{smallest} to {delta(gaps[largest])} without HUC-{largest}."
    )
    print("S3 US gaps", full, smallest, gaps[smallest], largest, gaps[largest])
    write_table("si_table_s3_m2_hydrology",
                [errors, note(metric), conus, retention, note(deletion)], 8, 9.5)


def operations(actions):
    rows = []
    for k, name in RIVERS.items():
        if rows:
            rows.append(None)
        r = actions[k]
        gain_status(r)
        print("S4", name, "FF, FA and boundary coverage")
        for key, policy in POLICIES.items():
            x = r["full"][key]
            row = [name if key == OPTION_B else "", policy]
            for top, bottom, rate in (("false_feasible", "declarations", "ff_rate"),
                                      ("false_abstain", "achievable", "fa_rate"),
                                      ("boundary_declarations", "boundary_queries", "boundary_coverage")):
                row.append(rf"{x[top]}/{x[bottom]} ({100*x[rate]:.2f})")
            rows.append([*row, "Yes" if x["feasible"] else "No"])
            print(" ", policy, *row[2:], rows[-1][-1])
    table = grid("llrrrl", ["Network", "Policy", "Failed/decl.", "Missed/achiev.", "Boundary", "Abs. screen"], rows)
    us, fr = actions[US], actions[FR]
    query = us["action_counts"][OPTION_B]
    calendar = us["calendar"]
    n_blocks = len(calendar["evaluation"])
    queries = us["full"][OPTION_B]["queries"]
    policy = fr["action_vector_comparison"]["calibrated_lw"]
    details = (
        rf"Percentages follow counts in parentheses. FF denotes false feasibility among declarations, "
        rf"FA false abstention among achievable queries and boundary coverage the fraction of boundary queries "
        rf"with declarations. Rotation {us['rotation']} repeated {query['queries']} queries over {n_blocks} "
        rf"complete {days(calendar['evaluation'][0])}-day blocks ({queries} dependent query-block pairs per network). "
        rf"Abs. screen reports single-policy absolute eligibility ($\mathrm{{FF}}\leq5\%$, $\mathrm{{FA}}\leq20\%$, "
        rf"boundary coverage $\geq25\%$, at least 20 declarations and at least 20 achievable queries). "
        rf"Delete-one-origin robustness and comparative G3 gain are assessed separately."
    )
    comparison = (
        rf"Regime envelope success gains versus calibrated Ledoit--Wolf (LW) and historical replay were both "
        rf"\emph{{{gain_status(us)}}} in every network. In France the regime envelope and calibrated LW "
        rf"selected identical actions for {policy['n_queries']-policy['n_differing_queries']}/{policy['n_queries']} queries."
    )
    horizon_rows = []
    for k, name in RIVERS.items():
        r = actions[k]
        full_b, part_b, shift_b = r["full"][OPTION_B], r["partial"][OPTION_B], r["shift"][OPTION_B]
        horizon_rows.append([
            name,
            rf"{full_b['false_feasible']}/{full_b['declarations']} ({100*full_b['ff_rate']:.2f}\%)",
            rf"{part_b['false_feasible']}/{part_b['declarations']} ({100*part_b['ff_rate']:.2f}\%)",
            rf"{shift_b['false_feasible']}/{shift_b['declarations']} ({100*shift_b['ff_rate']:.2f}\%)",
        ])
    horizons = grid("lrrr", ["Option B horizon summary", f"{n_blocks} complete blocks FF",
                             f"{days(calendar['partial'])}-day remainder FF",
                             f"Pooled {days(calendar['shift'])}-day FF"], horizon_rows)
    partition = portfolio_tables.failure_partition((name, actions[k]["full"][OPTION_B]) for k, name in RIVERS.items())
    write_table("si_table_s4_g3_hydrology",
                [table, horizons, note(details), note(comparison), "\n".join(partition),
                 note(portfolio_tables.PARTITION_NOTE)], 8, 9)


def clock(utc):
    return datetime.fromisoformat(utc).time().isoformat()


def custody(v):
    pre = read(17, "pre_acquisition_external_rehash_receipt.json")
    receipt = read(17, "stage1_custodian/custodian_acquisition_receipt.json")
    ledger = read(17, "stage1_custodian/acquisition_ledger_summary.json")
    post = read(17, "stage2_eval/post_eval_custody_receipt.json")
    timing = post["chronology_utc"]
    us, fr, la = (ledger["providers"][k] for k in ("usgs", "hubeau", "lamah"))
    lamah = receipt["panels"]["lamah_ce_L0_q"]
    http = us["http_status_counts"]
    sentinel, = (k.split("_")[-1] for k in la["value_kind_counts"] if k.startswith("neg_"))
    product, = (k for k in receipt["provider_retrieval_semantics"]["hubeau"].split() if k.startswith("Qm"))
    prior = v["providers"]["USGS_prior_200_batches_by_subtraction"]
    timeline = [
        ("External verification", f"{pre['verifier_output']['source_files_checked']} source files checked"),
        ("First acquisition", "Stopped at a missing LamaH-CE quality flag"),
        ("Second acquisition", "Cancelled after a USGS timestamp parsing error"),
        ("Completed extraction", f"{us['canonical_union_gauges']:,} USGS gauges in {us['csv_batches_succeeded']} batches"),
        ("Offline evaluation", f"{v['custody']['recorded_scoring_attempts']} scoring attempt"),
    ]
    task_table = grid("lll", ["Task", "Activity", "Outcome"],
                      [(f"Stage {i}", *entry) for i, entry in enumerate(timeline, 1)])
    cutoffs = receipt["snapshot_utc_by_provider"]
    day = datetime.fromisoformat(cutoffs["usgs"])
    date = f"{day.day} {day:%B %Y}"
    retrieval = grid("lrrr", ["Provider", "Gauges", "Returned rows", "Retrieval cutoff (UTC)"], [
        ("LamaH-CE", f"{la['matched_members']:,}", f"{lamah['returned_site_days']:,}", clock(cutoffs["lamah"])),
        ("Hub'Eau", f"{fr['frozen_gauges']:,}", f"{fr['total_rows']:,}", clock(cutoffs["hubeau"])),
        ("USGS", f"{us['canonical_union_gauges']:,}", f"{us['total_canonical_rows']:,}", clock(cutoffs["usgs"])),
    ])
    milestones = grid("lr", ["Milestone", f"{date} (UTC)"], [
        ("External verification completed", clock(pre["finished_at_utc"])),
        ("First recorded custodian access", clock(receipt["first_custodian_eval_access_at"])),
        ("Extraction completed", clock(receipt["acquisition_completed_at"])),
        ("First scoring access", clock(timing["scorer_first_outcome_access_at"])),
        ("Scoring started", clock(timing["scorer_score_start"])),
        ("Scoring completed", clock(timing["scorer_ended_at"])),
    ])
    qc = grid("lr", ["LamaH-CE discharge observations", "Gauge-days"], [
        ("Returned", f"{lamah['returned_site_days']:,}"),
        (rf"Missing discharge ($ {sentinel}$) with blank qcol", f"{la['blank_flag_on_invalid_flow_counts']['qcol']:,}"),
        ("Valid discharge", f"{lamah['valid_site_days']:,}"),
        ("Additional exclusions under strict quality control",
         f"{lamah['valid_site_days'] - lamah['clean_site_days']:,}"),
        ("Retained under strict quality control", f"{lamah['clean_site_days']:,}"),
    ])
    bounds = (
        "Raw task identifiers remain in the archived custody receipts. "
        "Providers may have revised individual records between requests; timestamps bound retrieval "
        "rather than establishing atomic snapshots. "
        f"USGS returned {http['200']} HTTP 200 and {http['429']} HTTP 429 responses cumulatively. Of the successful "
        f"responses, {prior} preceded the final extraction. Hub'Eau discharge follows the {product} product "
        "convention of L/s applied by the custodian. The row records lacked a unit field."
    )
    review = (
        "The custodian restarted both times without the required intervening review. Equivalence of the earlier "
        "and final USGS responses could not be established. A post hoc review accepted the single offline result "
        "for reporting with these deviations disclosed. The review found no evidence of outcome-guided adaptation. "
        "The zero placeholder for missing qcol flags applied only to missing discharge. "
        "Both quality masks excluded these observations."
    )
    write_table("si_table_s6_custody_tasks",
                [task_table, milestones, retrieval, note(bounds), qc, note(review)])
    print("S6", [row[0] for row in timeline], "USGS HTTP", http, "retrieval", cutoffs,
          "LamaH-CE missing", sentinel, la["blank_flag_on_invalid_flow_counts"], product, "L/s")


def l2_slices_and_crosswalk():
    report = read(9, "stage3c_primary_5l2_scored_report.json")
    side = read(10, "stage3c_reporting_sidecar.json")
    nulls = side["scoring"]["nulls"]
    codes = {CONST: "CF", "null_const_count": "CC", "null_size_only": "SO",
             "null_size_only_hazard": "SH", SIZE: "SM", "null_size_only_common_size_prior": "SC"}
    if set(nulls) != set(codes):
        raise ValueError("L2 null models differ from the reporting key")
    services = {PHYS: "Physical", STD: "Standardized"}
    slices = []
    for cell in report["slices"]:
        spec, metrics = cell["slice"], cell["metrics"]
        row = [services[spec["metric"]], spec["placement"].replace("_", r"\_"), f"{spec['eps_ratio']:.2f}"]
        for metric in ("proper_log_score", "achievability_brier"):
            if metrics["null_size_only_hazard"][metric] != metrics["null_size_only_common_size_prior"][metric]:
                raise ValueError(f"SH and SC differ on {metric} in {spec}")
            value = metrics[STRUCT][metric]
            best, model = min((metrics[k][metric], k) for k in nulls)
            if not all(value < metrics[k][metric] for k in nulls):
                raise ValueError(f"Path A does not beat all nulls for {metric} in {spec}")
            row.extend([f"{value:.4f}", f"{best:.4f} ({codes[model]})"])
        slices.append(row)
    expected = side["scoring"]["slices"]
    if len(slices) != expected or side["strata_summary"]["all_5_primary"]["joint_wins_vs_all6_nulls"][STRUCT] != expected:
        raise ValueError("L2 slice wins disagree with the reporting sidecar")
    print(f"S7 Path A strictly beats all {len(nulls)} nulls on both metrics in {len(slices)}/{expected} slices")
    scores = grid("llrrrrr", ["Service", "Placement", r"$\varepsilon$", "Path A JLL", "Best null JLL",
                              "Path A Brier", "Best null Brier"], slices)
    key = ", ".join(code + r"~=~\texttt{" + model.replace("_", r"\_") + "}" for model, code in codes.items())
    dates = portfolio_tables.date_ranges()
    names = {k: name for group in portfolio_tables.GROUPS.values() for k, name in group.items()}
    primary, records, blocks = l2_operating_records()
    schedule = []
    for panel, record in records.items():
        shift = record["shift"]
        training = dates[panel]["train_date_range"]
        validation_days = days(dates[panel]["val_date_range"]) + 1
        # The second training half contains the warm-up and all replay blocks.
        width, remainder = divmod(days(training) + 1, 2 * (1 + shift["calibration_block_count"]))
        span = f"{width}--{width+1}" if remainder else str(width)
        schedule.append([names[panel], " to ".join(training), r"$\sim$" + span + "~d",
                         f"{validation_days}~d", "Yes" if shift["horizon_matched"] else "No",
                         f"{record['false_feasible']}/{record['declarations']}",
                         f"{record['false_abstain']}/{record['achievable']}"])
    totals = {field: sum(records[k][field] for k in primary)
              for field in ("false_feasible", "declarations", "false_abstain", "achievable")}
    if any(side["q3"]["primary"][OPTION_B][k] != v for k, v in totals.items()):
        raise ValueError("Primary panel subtotal differs from Table 1")
    subtotal = [rf"\multicolumn{{5}}{{@{{}}l}}{{Primary {len(primary)}-panel total}}",
                f"{totals['false_feasible']}/{totals['declarations']}",
                f"{totals['false_abstain']}/{totals['achievable']}"]
    calibration = grid("llrrcrr", ["Panel", "Training", "Replay block", "Val. horizon",
                                    "Matches warm-up?", "FF/decl.", "FA/achiev."], schedule, subtotal=subtotal)
    print("S7 Option B replay and validation", schedule, "primary FF and FA", *subtotal[1:])
    crosswalk = grid("ll", ["Plain-language manuscript term", "Archived protocol identifier"], [
        ("Structural forecast of the first passing sensor count", "Path A"),
        ("Activity-stratified regime envelope", "Option B"),
        ("Operational risk framework for recommendations and abstention", "Q3"),
        ("Preregistered external operational reliability test", "G3"),
        ("Physical / equal-site standardized A-optimal placement", r"P2\_phys / P2\_std"),
        ("Spatial linear prediction / causal graph ridge / signed-readout attention", r"D1 / D3 / D4\_signed"),
        ("Forecast transfer / directed reconstruction / engineering tests", "Level 1 / M2 / G1--G4"),
        ("Local / intermediate / large-scale panels", "L0 / L1 / L2"),
    ])
    write_table("si_table_s7_l2_slices_and_crosswalk", [
        note(rf"\textbf{{A. All {len(slices)} L2 development slices versus the best of {len(nulls)} nulls}}"),
        scores, note(f"Path A had lower joint log loss (JLL) and Brier score in {len(slices)}/{expected} slices. "
                     f"The best null minimizes each loss separately. {key}. "
                     f"SH and SC produced identical aggregate scores across all {len(slices)} slices."),
        r"\medskip" + note(r"\textbf{B. L2 operational calibration by panel (Option B)}"), calibration,
        note(f"Replay widths are estimated by dividing the second half of training into one warm-up and {blocks} "
             f"calibration blocks. Matches warm-up indicates whether all {blocks} calibration blocks equalled the "
             "warm-up block in time steps. This comparison excludes the single held-out validation window. "
             "FF counts failed declarations and FA counts missed achievable queries. A zero denominator means "
             "no recommendation was issued for FF or no tested count passed for FA; the corresponding rate "
             "is undefined. Retrospective EPA is excluded from panel A and the primary total."),
        r"\medskip" + note(r"\textbf{C. Protocol identifier crosswalk}"), crosswalk,
        note("G1--G4 assess representation fusion, sensor placement, operational reliability and fault resilience, respectively."),
    ], 8, 10)


def generate():
    h = read(17, "stage2_eval/tier2b_evaluation_summary.json")
    v = read(17, "../web_attachments/Round17_Verified_Metrics.json")
    level = h["level1"]
    panels = {**level["primary"], **level["nested_sensitivity"], **level["conditional_secondary"]}
    g3 = h["g3"]
    actions = {key: next(r for r in g3["panels"][key] if r["rotation"] == g3["primary_rotation"]) for key in RIVERS}
    scorecard(h, v, panels, actions)
    level_one(h, v, panels)
    directed(h, v)
    operations(actions)
    custody(v)
    l2_slices_and_crosswalk()
