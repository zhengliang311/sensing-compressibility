"""Study inventory and the Australian blind evaluation (Supplementary Tables 1 and 5)."""
from datetime import date, timedelta
from statistics import fmean

from ledger import TABLES, australian_losses, read


FIELDS = {
    "sea_level_pressure": "Pressure",
    "air_temperature": "Temperature",
    "sustained_wind_speed": "Wind",
}
OPTION_B = "option_b_regime_envelope"


def row(*cells):
    return " & ".join(map(str, cells)) + r" \\"


def begin(size=9, leading=11):
    return [r"\begingroup\centering",
            rf"\fontsize{{{size}}}{{{leading}}}\selectfont\setlength{{\tabcolsep}}{{2.5pt}}"]


def block(spec, header, rows):
    return [rf"\begin{{tabular*}}{{\linewidth}}{{@{{\extracolsep{{\fill}}}}{spec}@{{}}}}",
            r"\toprule", row(*header), r"\midrule", *rows, r"\bottomrule",
            r"\end{tabular*}\par"]


def finish(name, lines, note):
    lines.extend([r"\smallskip\begin{minipage}{\linewidth}\raggedright",
                  note, r"\end{minipage}\par", r"\endgroup"])
    (TABLES / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


# Display names, in the order of the scientific domains. Alternate measurement
# masks are distinguished even where the site set itself stays unchanged.
GROUPS = {
    "Traffic": {
        "pems_d4_fwy101_L0": "PeMS, US 101",
        "pems_d4_all_mainline_L1": "PeMS, District 4",
        "webtris_m25_L0": "WebTRIS, M25",
        "webtris_m25_L0_cutoff_w6": r"\quad M25, alternate cutoff",
        "webtris_major_motorways_L1": "UK major motorways",
        "webtris_all_active_L2": "WebTRIS, all active",
    },
    r"Air quality (PM$_{2.5}$)": {
        "epa_ca_L0": "EPA, California",
        "epa_west_us_L1": "EPA, western US",
        "epa_us_L2": "EPA, US",
        "eea_germany_L0": "EEA, Germany",
        "eea_west_central_eu_L1": "EEA, west-central EU",
        "eea_europe_L2": "EEA, Europe",
    },
    "Power grids (synthetic TAMU and SimBench networks, measured German feeders)": {
        "tamu_load_N1125": "TAMU load",
        "tamu_voltage_N2000": "TAMU voltage",
        "tamu_voltage_N10000": "TAMU voltage",
        "simbench_L0": "SimBench L0",
        "simbench_L1": "SimBench L1",
        "simbench_L2": "SimBench L2",
        "feederbw_4ch_p_mean": "FeederBW, active",
        "feederbw_4ch_s_mean": "FeederBW, apparent",
    },
    "River hydrology (daily discharge)": {
        "usgs_huc05_L0_q": "Ohio Basin (HUC-05)",
        "usgs_mississippi_L1_q": "Mississippi Basin",
        "usgs_conus_L2_q": "US CONUS",
        "hubeau_L1_q": "France (Hub'Eau)",
        "lamah_ce_L0_q_aspub": "LamaH-CE, published",
        "lamah_ce_L0_q_qc_strict": "LamaH-CE, strict",
    },
    "Surface meteorology (Australian GHCNh stations)": {
        "sea_level_pressure": "Sea-level pressure",
        "air_temperature": "Air temperature",
        "sustained_wind_speed": "Sustained wind",
    },
}


def date_ranges():
    """Return training and validation dates in inclusive calendar notation."""
    meta = {}
    for provider in ("pems", "epa", "eea", "tamu"):
        meta.update(read(7, f"rehearsals/data/stage3a_splits/{provider}/stage3a_hpc_manifest.json")["panels"])
    meta.update(read(7, "manifests/simbench_stage3a_manifest.json")["panels"])
    meta.update(read(8, "webtris_stage3a_manifest.json")["panels"])
    # The two M25 rosters use different eligibility rules on the same dates.
    alternative = "webtris_m25_L0_cutoff_w6"
    sources = read(9, "stage3b_historical_exposure_reconciliation.json")["panels"]["webtris_all_active_L2"]["sources"]
    window, = next(v["windows"] for k, v in sources.items() if k.startswith(alternative))
    meta[alternative] = dict(train_date_range=meta["webtris_m25_L0"]["train_date_range"],
                             val_date_range=window)
    for key in ("usgs_conus_L2_q", "usgs_mississippi_L1_q", "hubeau_L1_q"):
        meta[key] = read(8, key + "_manifest.json")
    for batch, provider in ((4, "usgs_huc05_L0_q"), (5, "lamah_qc"), (5, "feederbw_4ch")):
        for key, value in read(batch, f"{provider}/meta_provenance_summary.json").items():
            m = value["metadata"]
            train_end = date.fromisoformat(m["train_end"][:10])
            meta[key] = dict(train_date_range=[m["train_start"][:10], str(train_end)],
                             val_date_range=[str(train_end + timedelta(days=1)), m["val_end"][:10]])
    return meta


def portfolio():
    dev = read(8, "l0_l1_20panel_compact_summary.json")
    roster = read(8, "stage3b_roster_summary.json")
    freeze = read(8, "stage3b_freeze_summary.json")
    counts = {k: v for group in roster["sampling_frame"].values()
              for k, v in group["site_counts"].items()}
    hydro = read(16, "tier2a_freeze/tier2a_freeze_audit_summary.json")["panels"]
    holdout = read(17, "stage1_custodian/custodian_acquisition_receipt.json")["panels"]
    au = read(13, "tier1a_freeze_diagnostics_compact.json")
    native = {r["variable"]: r for r in au["level1_predictions_compact"]}
    years = read(13, "tier1a_2018_2021_census_summary.json")["authorized_years"]
    au_months = sorted(read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")
                       ["monthly_availability_2022_2024"])
    scales = read(13, "tier1a_401_phase_unit_parity.json")["mixed_stations_source_401"]["quantiles_5_50_95"]
    au_units = {key.rsplit("_", 1)[0]: key.rsplit("_", 1)[1] for key in scales}
    units = {"pu": "p.u.", "ug/m3": r"$\mu$g/m$^3$", "m^3/s": r"m$^3$/s",
             "hpa": "hPa", "degc": r"$^{\circ}$C", "ms": "m/s",
             "veh/15min": "veh/15 min", "veh/5min": "veh/5 min"}
    meta = date_ranges()
    variant = "webtris_m25_L0_cutoff_w6"
    panels = set(dev) | set(roster["prior_use_crosswalk_summary"]) | set(native)
    if panels != set().union(*GROUPS.values()):
        raise ValueError("Study inventory differs from archived panels")
    n = len(panels - {variant})
    lines = begin()
    windows, rows = {}, []
    for domain, labels in GROUPS.items():
        rows.append(rf"\multicolumn{{9}}{{@{{}}l}}{{\textbf{{{domain}}}}} \\")
        for key, label in labels.items():
            if key in native:
                source = native[key]
                area, role = "AU", "Blind"
                period = (f"{years[0]}--{years[-1]}", "---", f"{au_months[0][:4]}--{au_months[-1][:4]}")
                field = {"air_temperature": "temperature", "sustained_wind_speed": "wind_speed"}.get(key, key)
                unit, supported = au_units[field], source["n_supported"]
            else:
                area = "NA" if key.startswith(("pems", "epa", "tamu", "usgs")) else "EU"
                source = dev.get(key, {})
                unit = source["unit"] if source else meta[key]["unit"]
                supported = source["n_supported"] if source else counts[key]["n_supported"]
                if key in dev:
                    role = "Fit" if key in freeze["train_panels"] else "Sensitivity"
                    if key.endswith("_qc_strict"):
                        role = "QC"
                else:
                    role = "L2" if key in freeze["target_panels"] else "L2 retro."
                evaluation = "---"
                river = "lamah_ce_L0_q" if key.startswith("lamah") else key
                if river in hydro:
                    role += " / " + {"primary": "primary", "nested_sensitivity": "nested",
                                     "conditional_secondary": "paired"}[hydro[river]["analysis_role"]]
                    evaluation = "--".join(d[:4] for d in holdout[river]["dates"])
                period = (*(" to ".join(meta[key][x]) for x in ("train_date_range", "val_date_range")), evaluation)
            split = windows.setdefault(period, chr(ord("A") + len(windows)))
            values = [format(source[k], fmt) if k in source else "NR"
                      for k, fmt in (("d_eff", ".4f"), ("K_optw", ","), ("c_sigma", ".5f"))]
            rows.append(row(label, area, role, split, f"{supported:,}", *values, units.get(unit, unit)))
    lines += block("lllcrrrrr", ["Panel", "Area", "Role", "Split", "$N$",
                   r"$d_{\mathrm{eff}}$", r"$K_{\mathrm{optw}}$", r"$c_\sigma$", "Unit"], rows)
    lines += block("clll", ["Split", "Training", "Validation or L2 scoring", "Temporal test"],
                   [row(split, *window) for window, split in windows.items()])
    sim = counts["simbench_L2"]
    tamu = next(iter(read(9, "stage3c_q3_and_tamu_audit.json")["tamu_std_dip_audit"].values()))
    note = (
        f"NA, North America. EU, Europe. AU, Australia. Fit denotes the {len(freeze['train_panels'])} "
        "forecaster training panels. Both FeederBW channels are development only. "
        f"The {n} panels include M25 once (weeks 1--6 training coverage "
        rf"$\ge {int(round(100 * meta['webtris_m25_L0']['min_train_coverage']))}\%$, "
        f"{dev['webtris_m25_L0']['n_supported']:,} sites), with its alternate "
        rf"$\ge 70\%$ eligibility cutoff ({dev[variant]['n_supported']:,} sites) shown separately. "
        "LamaH-CE quality-control (QC) masks count separately and share one conditional secondary test. "
        "US nested basins share gauges with CONUS. "
        rf"$N$ counts supported sites ({sim['n_supported']:,} of {sim['eligible_site_count']:,} eligible for SimBench L2). "
        "NR indicates an unreported full-panel statistic. "
        "The first TAMU L2 rotation gives "
        rf"$d_{{\mathrm{{eff}}}}={tamu['tamu_r0_d_eff']:,.4f}$".replace(",", "{,}") +
        rf" and $c_\sigma={tamu['tamu_r0_raw_features']['c_sigma']:.5f}$."
    )
    finish("si_table_s1_panels.tex", lines, note)
    print(f"S1 | {n} panels, {len(dev)} development entries incl. M25 alternative, "
          f"{len(freeze['train_panels'])} fit, {len(freeze['target_panels'])} primary L2, "
          f"{len(native)} Australia fields, {len(hydro)} reused river networks. "
          f"SimBench L2 supported/eligible {sim['n_supported']}/{sim['eligible_site_count']}.")


def verdict(passed):
    return "Pass" if passed else "Fail"


def contrasts(result):
    """Pair each wind contrast with its specific reference on the common mask."""
    rows, totals = [], []
    for key, name in (("raw", "Raw"), ("anomalies", "Anomalies")):
        group = result["directions"][key]
        pred = group["predictions"]
        held = [v for k, v in pred.items() if not k.startswith("d_eff")]
        totals.append(f"{sum(pred.values())}/{len(pred)} ({sum(held)}/{len(held)} held out)")
        values = [group["variables"][field] for field in FIELDS]
        for metric, label in (("d_eff_std", r"Training $d_{\mathrm{eff}}$"),
                              ("fixed_nrmse", "Fixed NRMSE"),
                              ("spatial_coherence_excess", "Coherence excess")):
            estimates = [q[metric] if metric in q else q["physical"] - q["rewired"] for q in values]
            flags = [verdict(pred[f"{metric}_wind_vs_{field}"]) for field in list(FIELDS)[:-1]]
            rows.append(row(name, label, *(f"{z:.5f}" for z in estimates), *flags))
    return block("llrrrcc", ["Common mask", "Measure", *FIELDS.values(), "W vs P", "W vs T"], rows), totals


def losses_section(level, losses):
    rows = []
    for field, label in [*FIELDS.items(), (None, "Equal field")]:
        members = [level["variables"][field]] if field else level["variables"].values()
        hits = sum(x["positive_hits"] for x in members)
        scored = sum(x["scored"] for x in members)
        for model, name in (("path_a", "Structural"), ("null_const_frac", "Constant fraction"),
                            ("null_size_only_hazard_matched_reg", "Size-only hazard")):
            data = [losses[field][model]] if field else [x[model] for x in losses.values()]
            stats = [fmean(x[k] for x in data) for k in ("joint_log_loss", "event_log_loss",
                                                         "conditional_budget_contribution", "brier")]
            first = model == "path_a"
            rows.append(row(label if first else "", f"{hits}/{scored}" if first else "", name,
                            *(f"{z:.4f}" for z in stats)))
    return block("lllrrrr", ["Field", "Hits/scored", "Forecaster", "JLL", "ELL", "CBC", "Brier"], rows)


def engineering(result, rotation):
    g1, g2, g4 = (result[f"g{i}"] for i in (1, 2, 4))
    gaps = [g1["variables"][k]["physical"] - g1["variables"][k]["rewired"] for k in FIELDS]
    rows = [row("G1 representation (fusion)", verdict(g1["passed"]),
                rf"Fusion gain ${g1['mean_gain']:+.5f}$ vs best single layer (cutoff $+0.02$)"),
            row("G1 auxiliary (native masks)", "---",
                r"Physical $-$ rewired (P/T/W) " + " / ".join(f"{x:.6f}" for x in gaps))]
    for key, field, name in (("physical", "P2_phys", "physical"),
                             ("equal_site_standardized", "P2_std", "standardized")):
        group = g2["services"][key]
        selected = fmean(group["losses"][field])
        lw = fmean(group["losses"]["LW_only_P2"])
        rows.append(row("G2 " + name, verdict(group["passed"]),
                        rf"A-optimal {selected:.6f} vs LW {lw:.6f} (gain \({100*(1-selected/lw):+.3f}\%\))"))
    opt = next(policy for policy in rotation["risk_coverage_frontier"] if policy["method"] == OPTION_B)
    rows.append(row("G3 service", verdict(rotation["passed"]),
                    rf"FF {100*opt['ff_rate']:.2f}\%, FA {100*opt['fa_rate']:.2f}\%, "
                    rf"success coverage {100*opt['success_coverage']:.2f}\%"))
    rows.append(row("G4 resilience", verdict(g4["passed"]),
                    rf"Mixed gain {g4['mixed_gain']:.6f}, normal penalty \({g4['normal_penalty']:.6f}\)"))
    return block("lcl", ["Test", "Outcome", "Estimate"], rows)


PARTITION_NOTE = (
    "The conditional post hoc partition assumes a common budget grid and evaluation support. "
    "$D$, $F$, $A$, $U$ and $S$ count declarations, failures, achievable queries, false abstentions "
    "and successes. Alt. passed $= A-U-S$ counts failures with a passing alternative. "
    "No budget $= D-A+U$ counts failures with no passing budget. Alt. share divides the former by $F$."
)


def failure_partition(records):
    rows = []
    for label, x in records:
        D, F = x["declarations"], x["false_feasible"]
        A, U, S = x["achievable"], x["false_abstain"], x["successes"]
        alt = A - U - S
        no_budget = D - A + U
        assert S == D - F and alt + no_budget == F, label
        rows.append(row(label, F, alt, no_budget, rf"{100*alt/F:.2f}\%"))
        print("Option B", label, "failed, passing alternative, no passing budget", F, alt, no_budget)
    return block("lrrrr", ["Post hoc Option B failure partition", "Failed ($F$)", "Alt. passed",
                           "No budget", "Alt. share"], rows)


def service_section(rotation, availability, calendar):
    variables = [rotation["variables"][field] for field in FIELDS]
    years = sorted(variables[0]["by_lead_year"])
    (start, stop), (_, end) = calendar
    start, stop, end = map(date.fromisoformat, (start, stop, end))
    length = stop - start
    blocks = (end - start) // length
    partial = start + blocks * length
    windows = [(f"Starting in {year}", [x["by_lead_year"][year] for x in variables]) for year in years]
    windows.extend([(f"All {blocks} complete blocks", [x["full"][OPTION_B] for x in variables]),
                    (f"{partial.day}--{(end-timedelta(days=1)).day} {partial:%b %Y}", [x["partial"] for x in variables]),
                    ("Whole period pooled", [x["shift"] for x in variables])])
    rows = [row(label, *(rf"{x['false_feasible']}/{x['declarations']:,} ({100*x['ff_rate']:.2f}\%)"
                         for x in data)) for label, data in windows]
    months = sorted(availability)
    ranges = [[availability[m][k] for m in months[:-3]] for k in FIELDS]
    monthly = []
    for k, history in zip(FIELDS, ranges):
        monthly.append(row(f"{FIELDS[k]} ({min(history)*100:.2f}--{max(history)*100:.2f})",
                           *(f"{availability[m][k]*100:.2f}" for m in months[-3:])))
    first_wind = variables[-1]["by_lead_year"][years[0]]
    all_wind = variables[-1]["full"][OPTION_B]
    # Service blocks are half-open UTC intervals. Report the last included day.
    n_first = first_wind["queries"] // variables[-1]["partial"]["queries"]
    breach = start + n_first * length - timedelta(days=1)
    early = (rf"Rows labelled \emph{{Starting in}} group complete {length.days}-day blocks by start year. "
             rf"By {breach:%d %b %Y}, wind failures already implied at least "
             rf"{first_wind['false_feasible']}/{all_wind['declarations']} "
             rf"({100*first_wind['false_feasible']/all_wind['declarations']:.2f}\%) over complete blocks. "
             f"Availability ranges cover {months[0]} to {months[-4]}. ")
    service = block("lrrr", [f"Option B, {length.days}-day blocks", *FIELDS.values()], rows)
    service += [r"\smallskip"] + block("lrrr", [r"Monthly availability (\%)", *months[-3:]], monthly)
    return service, early


def australia():
    result = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    availability = read(14, "stage2_eval/tier1c_monthly_availability_diagnostic.json")["monthly_availability_2022_2024"]
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    level = result["level1"]
    rotation = next(x for x in result["g3"] if x["primary"])
    losses = australian_losses()
    lines = begin(8, 9.5)
    measurement, directions = contrasts(result)
    lines += measurement + losses_section(level, losses) + engineering(result, rotation)
    service, timing = service_section(rotation, availability, freeze["evaluation_blocks_first_last"])
    lines += service
    lines += failure_partition((name, rotation["variables"][k]["full"][OPTION_B]) for k, name in FIELDS.items())
    density, = read(13, "tier1a_production_train_summary.json")["freeze_summary"]["density_checks"]
    native = {r["variable"]: r["d_eff"] for r in freeze["level1_predictions_compact"]}
    ranks = ", ".join(f"{native[k]:.4f}" for k in FIELDS)
    unc = result["uncertainty"]
    boot = unc["bootstrap"]
    ci_cf = boot["path_a_minus_null"]["null_const_frac"]
    ci_sz = boot["path_a_minus_null"]["null_size_only_hazard_matched_reg"]
    sdel = unc["spatial_deletion_summary"]
    note = (
        "Compared with pressure (P) and temperature (T), wind (W) was expected to have higher rank "
        f"and error and lower coherence excess. Predictions held for {directions[0]} raw contrasts "
        f"and {directions[1]} anomaly contrasts. G1 uses native masks; multilayer fusion was selected "
        "only for air temperature (zero gain on pressure and wind), so the two-field G1 requirement "
        f"was already unattainable at freeze. Native effective ranks were {ranks} (P, T, W). "
        f"Level 1 transfer {verdict(level['passed']).lower()}ed "
        f"(90\\% block-bootstrap JLL difference intervals [{ci_cf[0][0]:+.4f}, {ci_cf[1][0]:+.4f}] vs constant fraction and "
        f"[{ci_sz[0][0]:+.4f}, {ci_sz[1][0]:+.4f}] vs size-only hazard; {boot['usable']:,} usable/{boot['unresolved']} unresolved draws; "
        f"{sdel['effective_deletion_cells']}/{sdel['total_cells']} effective 5-degree spatial deletion cells). "
        "Joint log loss (JLL) comprises event loss (ELL) and the conditional budget contribution (CBC). "
        "G2 reports NRMSE against Ledoit--Wolf (LW). G3 reports equal-field means for the regime "
        f"envelope (Option B, rotation {rotation['rotation']}); in G4, only wind selected distinct "
        "positive redundancy across rotations (pressure and temperature selected zero redundancy), "
        "so the all-field G4 prerequisite was already unattainable at freeze. "
        "Counts show false-feasible decisions per declaration. "
        + timing + PARTITION_NOTE + " The contribution of missing observations to errors is unresolved. "
        f"Altitude, coast, exposure, source, pressure reduction and {density}-site sensitivities were unreported."
    )
    finish("si_table_s5_australia.tex", lines, note)
    print(f"S5 | raw / anomaly contrasts {directions}. "
          f"Structural JLL, Brier {level['macro']['path_a']}. G1 fusion gain {result['g1']['mean_gain']:+.8f}. G1-G4 "
          f"{[result['g1']['passed'], result['g2']['passed'], rotation['passed'], result['g4']['passed']]}")
    for key, name in FIELDS.items():
        g1 = result["g1"]["variables"][key]
        g3 = rotation["variables"][key]
        print(f"  {name}: physical - rewired {g1['physical']-g1['rewired']:.9f}, "
              f"last-year/partial FF {g3['by_lead_year'][max(g3['by_lead_year'])]['ff_rate']:.8%} / "
              f"{g3['partial']['ff_rate']:.8%}, JLL decomposition {losses[key]['path_a']}")


def generate():
    portfolio()
    australia()


if __name__ == "__main__":
    generate()
