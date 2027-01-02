"""Read only the archived diagnostic products used by the manuscript."""
from functools import lru_cache
import json
import math
from pathlib import Path
from statistics import fmean

ROOT = Path(__file__).resolve().parents[2]
DIAG = ROOT / "workflow" / "03_diagnosis"
FIGURES = ROOT / "paper" / "figures"
TABLES = ROOT / "paper" / "tables"


@lru_cache(None)
def read(batch_num, relative_to_results):
    """Load a JSON ledger once. Callers treat the returned data as read-only."""
    batch, = DIAG.glob(f"batch_{batch_num:03d}_*")
    path = batch / "results" / relative_to_results
    # The monthly availability diagnostic is UTF-16. json detects the BOM.
    with path.open("rb") as stream:
        return json.load(stream)


def australian_losses():
    """Split the recorded JLL using event probabilities from the training archive."""
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    scores = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    if scores["forecast_sha256"] != freeze["forecast_sha256"]:
        raise ValueError("Australian forecasts differ from the evaluated set")
    output = {}
    for field, row in scores["level1"]["variables"].items():
        # Each field has a single observed event class across all targets.
        preds = [x["models"] for x in freeze["level1_predictions_compact"]
                 if x["variable"] == field]
        hit = row["positive_hits"] == len(preds)
        if row["scored"] != len(preds) or not (hit or row["censored"] == len(preds)):
            raise ValueError(f"Mixed or unsupported targets for {field}")
        output[field] = {}
        for model, (joint, brier) in row["losses"].items():
            key = "achievability" if hit else "no_hit_probability"
            event = fmean(-math.log(p[model][key]) for p in preds)
            if not hit:
                if not math.isclose(event, joint, abs_tol=1e-10):
                    raise ValueError(f"Inconsistent all-censored loss for {field}")
                event = joint
            output[field][model] = dict(joint_log_loss=joint, event_log_loss=event,
                                        conditional_budget_contribution=joint - event,
                                        brier=brier)
    return output


FIELDS = {"sea_level_pressure": "Pressure", "air_temperature": "Temperature",
          "sustained_wind_speed": "Wind"}
US, MS, OH, CE, FR = ("usgs_conus_L2_q", "usgs_mississippi_L1_q", "usgs_huc05_L0_q",
                      "lamah_ce_L0_q", "hubeau_L1_q")
RIVERS = {US: "US CONUS", MS: "Mississippi", OH: "Ohio HUC-05", CE: "LamaH-CE", FR: "Hub’Eau"}
REGIME = "option_b_regime_envelope"


def footprint():
    """Training rows for North America and Europe, blind evaluation ticks for GHCNh."""
    dev = read(8, "l0_l1_20panel_compact_summary.json")
    roster = read(8, "stage3b_roster_summary.json")
    sizes = {k: r["n_supported"] for g in roster["sampling_frame"].values()
             for k, r in g["site_counts"].items()}
    points = {k: (r["n_supported"], r["train_rows"])
              for k, r in dev.items() if not k.endswith("_cutoff_w6")}
    # L2 uses the same sampling calendar as the lower scales of each provider.
    for key in roster["prior_use_crosswalk_summary"]:
        prefix = key.split("_")[0] + "_"
        times, = {t for k, (_, t) in points.items() if k.startswith(prefix)}
        points[key] = sizes[key], times
    rivers = read(16, "tier2a_freeze/tier2a_freeze_audit_summary.json")["panels"]
    test = read(17, "stage1_custodian/custodian_acquisition_receipt.json")["panels"]
    for key, (n, _) in points.items():
        basin = CE if key.startswith("lamah") else key
        if basin in rivers and not (n == rivers[basin]["n_sites"] == test[basin]["station_count"]):
            raise ValueError(f"Changed basin roster for {key}")
    ticks = read(13, "v11_verify_receipts/check_e1_spec_receipt.json")["evaluation_ticks"]
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    native = read(14, "stage2_eval/tier1c_eval_results_summary.json")["native_availability_summary"]
    for field, record in native.items():
        n = record["n_sites"]
        count = record["mean_frac"] * n * ticks
        if n != freeze["eligible_count"] or abs(count - round(count)) > 1e-6:
            raise ValueError(f"Evaluation dimensions disagree with native observations for {field}")
        points[field] = n, ticks
    return points


def strict_pressure():
    """Join each strict forecast to its own realized curve, then locate the first hit."""
    freeze = read(13, "tier1a_freeze_diagnostics_compact.json")
    realized = read(14, "stage2_eval/tier1c_eval_curves_compact.json")
    curves = {(c["variable"], c["rotation"], c["placement"], c["service"]): c for c in realized}
    if len(curves) != len(realized):
        raise ValueError("Ambiguous realized Australian curves")
    forecasts = [p for p in freeze["level1_predictions_compact"]
                 if p["variable"] == "sea_level_pressure" and p["eps_ratio"] == .25]
    keys = [(p["variable"], p["rotation"], p["placement"], p["metric"]) for p in forecasts]
    if len(set(keys)) != len(keys) or set(keys) != {k for k in curves if k[0] == "sea_level_pressure"}:
        raise ValueError("Incomplete strict-pressure prediction–curve join")
    # The compact ledgers serialize the same orders differently. Use the archived crosswalk.
    receipt = read(14, "stage1_custodian/receipts/tier1c_p2_01_order_reconciliation.json")
    orders = {(r["variable"], r["rotation"], r["placement"]): r for r in receipt["p2_01_pairs"]}
    below = 0
    for p, key in zip(forecasts, keys):
        curve = curves[key]
        order = orders[key[:3]]
        if (p["installation_order_sha256"] != order["json_dumps_sha256"] or
                curve["installation_order_sha256"] != order["canonical_sha256"]):
            raise ValueError(f"Installation order differs for {key}")
        hit = next((b for b, e in zip(curve["budgets"], curve["errors"], strict=True)
                    if e <= p["eps_abs"]), None)
        lo = p["models"]["path_a"]["central_90_interval"]["lower"]
        below += hit is not None and 0 < hit < lo
    return below, len(keys)


def operating_records():
    au = read(14, "stage2_eval/tier1c_eval_results_summary.json")
    hydro = read(17, "stage2_eval/tier2b_evaluation_summary.json")["g3"]
    fields = next(g for g in au["g3"] if g["primary"])["variables"]
    rivers = {k: next(r for r in rs if r["rotation"] == hydro["primary_rotation"])
              for k, rs in hydro["panels"].items()}
    return fields, rivers


def option_b():
    fields, rivers = operating_records()
    single = read(10, "stage3c_reporting_sidecar.json")["q3"]["primary"][REGIME]
    pairs = {"L2 development": (single, None)}
    for k, label in FIELDS.items():
        pairs["AU " + label.lower()] = fields[k]["shift"], fields[k]["full"][REGIME]
    for k in (CE, OH, US, MS, FR):
        pairs[RIVERS[k]] = rivers[k]["shift"][REGIME], rivers[k]["full"][REGIME]
    return pairs


def figure_metrics():
    points = footprint()
    print(f"Fig 1b | {len(points)} panels (supported N, training T or GHCNh evaluation T)", points)
    dev = read(8, "l0_l1_20panel_compact_summary.json")
    matched = [r["matched_rewiring"] for r in dev.values() if "delta_mean" in r["matched_rewiring"]]
    first = sum(round(r["empirical_p_value"] * (1 + r["n_seeds"])) == 1 for r in matched)
    print(f"Fig 2b | {first}/{len(matched)} rank first vs {matched[0]['n_seeds']} rewires")
    below, total = strict_pressure()
    print(f"Fig 3b | strict pressure, first hit below central 90% lower endpoint: {below}/{total}")
    for label, pair in option_b().items():
        print("Fig 5a |", label, *(f"{h} {r['false_feasible']}/{r['declarations']} "
              f"({r['false_feasible']/r['declarations']:.2%})"
              for h, r in zip(("shift" if pair[1] else "single", "full"), pair) if r))
