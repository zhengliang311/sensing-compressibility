"""Offline E1 design and scoring. No data readers, downloads or scaling-law fitting."""

from datetime import datetime, timedelta, timezone
from itertools import product
import json
from math import ceil, isfinite
from pathlib import Path

import numpy as np

from . import scaling_protocol as sc
from .phase2d_adapter import discrete_central_interval

SPEC_PATH = Path(__file__).resolve().parents[2] / "configs/phase2d_e1_australia_spec.json"
SPEC = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
VARIABLES = ("sea_level_pressure", "air_temperature", "sustained_wind_speed")
GHCNH = SPEC["raw_to_normalized"]
GHCNH_REPORTS = {code: report for report, group in GHCNH["report_types"].items()
                 for code in group["codes"]}
L1 = SPEC["level1"]
G1, G2, G3, G4 = (SPEC[f"g{i}"] for i in range(1, 5))
DAY = timedelta(days=1)
CADENCE = timedelta(hours=SPEC["cadence_hours_utc"])
PER_DAY = DAY // CADENCE
ATOL = 1e-12  # floating-point comparisons of effect margins


def _utc(text):
    if isinstance(text, str) and text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    stamp = datetime.fromisoformat(text)
    if stamp.utcoffset() != timedelta(0):
        raise ValueError("Expected an explicit UTC report timestamp")
    return stamp.astimezone(timezone.utc)


TRAIN_START, TRAIN_END = map(_utc, SPEC["train"])
EVAL_START, EVAL_END = map(_utc, SPEC["eval"])
TRAIN_TICKS = 1 + (TRAIN_END - TRAIN_START) // CADENCE
EVAL_TICKS = 1 + (EVAL_END - EVAL_START) // CADENCE


def _array(values, shape, *, bound=None):
    a = np.asarray(values, dtype=float)
    if (a.shape != shape or not np.isfinite(a).all() or (a < 0).any()
            or (bound is not None and (a > bound).any())):
        raise ValueError(f"Expected finite nonnegative measurements of shape {shape}")
    return a


def _inside(x, y, polygon):
    inside = False
    for (x1, y1), (x2, y2) in zip(polygon, polygon[1:]):
        if (min(x1, x2) <= x <= max(x1, x2) and min(y1, y2) <= y <= max(y1, y2)
                and abs((x-x1)*(y2-y1) - (y-y1)*(x2-x1)) <= ATOL):
            return True
        if (y1 > y) != (y2 > y) and x < (x2-x1)*(y-y1)/(y2-y1) + x1:
            inside = not inside
    return inside


def in_geography(station):
    geo = SPEC["geography"]
    if (station.get("country") != geo["country"] or station.get("offshore") is not False
            or station.get("mobile") is not False or station.get("platform") != "land"):
        return False
    x, y = float(station["longitude"]), float(station["latitude"])
    return any(_inside(x, y, geo[region]) for region in ("mainland", "tasmania"))


def _station_index(catalog):
    """One station key per fixed-location epoch, potentially many keys per physical site."""
    aliases, locations = {}, {}
    for station in catalog:
        if not in_geography(station):
            continue
        key, site = station["station_id"], station["physical_site_id"]
        xy = float(station["longitude"]), float(station["latitude"])
        if not key or not site or key in aliases or locations.setdefault(site, xy) != xy:
            raise ValueError("Duplicate or relocated station without a distinct physical epoch")
        aliases[key] = site
    if len(set(locations.values())) != len(locations):
        raise ValueError("Co-located aliases need a common physical site ID")
    return aliases, locations


def _measurement(row, name):
    rule = SPEC["variables"][name]
    if row["units"].get(name) != rule["unit"]:
        raise ValueError(f"Wrong unit for {name}")
    value = row[name]
    if row["qc"].get(name) not in SPEC["accepted_qc"] or value is None:
        return np.nan
    if isinstance(value, bool):
        raise ValueError(f"Invalid {name}")
    value = float(value)
    if np.isnan(value) or value == 99999:
        return np.nan
    if not isfinite(value) or (rule["nonnegative"] and value < 0):
        raise ValueError(f"Invalid {name}")
    return value


def normalize_ghcnh_v110_row(raw_row):
    """Map one GHCNh station-time record to the E1 input for align_reports."""
    geo = SPEC["geography"]
    ids = [raw_row[k] for k in GHCNH["station_id_columns"] if k in raw_row]
    if (not ids or not isinstance(ids[0], str) or len(ids[0]) != GHCNH["station_id_length"]
            or ids[0][:2] != geo["fips_country_code"] or any(key != ids[0] for key in ids)):
        raise ValueError("Expected one 11-character Australian Station_ID (FIPS AS)")
    stamp = raw_row.get(GHCNH["time"]["column"])
    if not isinstance(stamp, str):
        raise ValueError("Expected an explicit UTC DATE")
    _utc(stamp)
    row = dict(station_id=ids[0], country=geo["country"], time=stamp, units={}, qc={},
               raw_attributes={})
    for name, columns in GHCNH["station_metadata"].items():
        for column in columns:
            if column in raw_row:
                row[name] = raw_row[column]
                break

    # A prohibited platform anywhere on the record disqualifies the entire row.
    for key, code in raw_row.items():
        if key.endswith("_Report_Type") and str(code).strip() in GHCNH["prohibited_report_types"]:
            raise ValueError(f"Prohibited GHCNh report type {code}")

    reports = set()
    quality = GHCNH["quality_codes"]
    for name, rule in GHCNH["variables"].items():
        column = rule["column"]
        if column not in raw_row:
            raise ValueError(f"Missing {column} column, substitutions prohibited")
        value = raw_row[column]
        if isinstance(value, str) and not value.strip():
            value = None
        attrs = {k: raw_row[f"{column}_{k}"] for k in GHCNH["attributes"]
                 if f"{column}_{k}" in raw_row}
        if "Quality_Code" not in attrs or "Report_Type" not in attrs:
            raise ValueError(f"Missing quality or report type column for {column}")
        row["raw_attributes"][name] = attrs
        code = attrs["Report_Type"]
        code = "" if code is None else str(code).strip()
        if code:
            if code not in GHCNH_REPORTS:
                raise ValueError(f"Unregistered GHCNh report type for {column}: {code!r}")
            reports.add(GHCNH_REPORTS[code])
        elif value is not None:
            number = float(value)
            if not np.isnan(number) and number != 99999:
                raise ValueError(f"Missing GHCNh report type for {column}")

        qc = attrs["Quality_Code"]
        qc = None if qc is None else str(qc).strip()
        row["qc"][name] = "passed" if qc in quality["passed"] else quality["default"]
        row["units"][name] = rule["unit"]
        row[name] = value
        row[name] = _measurement(row, name)

    if not reports:
        raise ValueError("Expected a registered GHCNh report type")
    report = min(reports, key=SPEC["report_type_priority"].index)
    row["report_type"] = report
    row["source"] = GHCNH["report_types"][report]["source"]
    calm = GHCNH["calm_wind"]
    wind = row["sustained_wind_speed"]
    measurement = row["raw_attributes"]["sustained_wind_speed"].get("Measurement_Code")
    if (str(measurement).strip() == calm["measurement_code"]
            and isfinite(wind) and wind != calm["value"]):
        raise ValueError("Calm wind requires a reported speed of zero")
    return row


def align_reports(catalog, rows, *, role="train"):
    """Normalize an already isolated extract. Rows outside the role interval are errors."""
    if role not in ("train", "eval"):
        raise ValueError("Unknown process role")
    start, end = map(_utc, SPEC[role])
    aliases, locations = _station_index(catalog)
    tol = SPEC["geography"]["coordinate_tolerance_deg"]
    selected, seen = {}, {}
    for row in rows:
        try:
            stamp = _utc(row["time"])
            if not start <= stamp <= end:
                raise ValueError("Mixed or out-of-window extract")
            station = row["station_id"]
            site = aliases[station]
            if "longitude" in row or "latitude" in row:
                lon, lat = float(row["longitude"]), float(row["latitude"])
                lon0, lat0 = locations[site]
                if not (isfinite(lon) and isfinite(lat)
                        and abs(lon - lon0) <= tol + ATOL and abs(lat - lat0) <= tol + ATOL):
                    raise ValueError("Report coordinates disagree with registered physical epoch; "
                                     "relocation reconciliation required")
            if any(name not in row for name in VARIABLES):
                raise ValueError("Missing required reported variable; substitutions prohibited")
            priority = (SPEC["source_priority"].index(row["source"]),
                        SPEC["report_type_priority"].index(row["report_type"]))
            values = tuple(_measurement(row, name) for name in VARIABLES)
        except (TypeError, KeyError, AttributeError) as exc:
            raise ValueError("Malformed or unregistered station report") from exc
        identity = station, stamp, priority
        if not np.array_equal(seen.setdefault(identity, values), values, equal_nan=True):
            raise ValueError("Conflicting duplicate report")
        index, remainder = divmod(stamp-start, CADENCE)
        index += int(bool(remainder))
        age = start + index*CADENCE - stamp
        if age > timedelta(minutes=SPEC["max_age_minutes"]):
            continue
        key = site, index
        rank = (*priority, age, station)
        if key not in selected or rank < selected[key][0]:
            selected[key] = rank, values
    ticks = TRAIN_TICKS if role == "train" else EVAL_TICKS
    result = {}
    for (site, i), (_, values) in selected.items():
        if site not in result:
            result[site] = np.full((ticks, 3), np.nan)
        result[site][i] = values
    return result


def _unit_vectors(lon_lat):
    lon, lat = np.radians(np.asarray(lon_lat, float)).T
    return np.column_stack((np.cos(lat)*np.cos(lon), np.cos(lat)*np.sin(lon), np.sin(lat)))


def _spatial_order(locations):
    """Greedy maximin spherical separation, starting and breaking ties by site ID."""
    ids = sorted(locations)
    xyz = _unit_vectors([locations[s] for s in ids])
    nearest = np.full(len(ids), np.inf)
    order = []
    for _ in ids:
        i = int(np.argmax(nearest))
        order.append(ids[i])
        nearest = np.minimum(nearest, np.square(xyz - xyz[i]).sum(axis=1))
        nearest[i] = -1.
    return order


def level2_prior(capacity, eps_ratio):
    """Design-only discrete law shared by all three fields, retaining the survival tail."""
    grid = sc.canonical_budget_grid(capacity)["effective_budgets"]
    median = SPEC["level2_prior"]["median_fraction"][str(eps_ratio)] * capacity
    survival = 1 / (1 + np.asarray(grid) / median)
    logs = np.log(np.r_[-np.diff(np.r_[1, survival]), survival[-1]])
    return dict(effective_budgets=grid, log_probabilities=logs.tolist(),
                central_90_interval=discrete_central_interval(logs, grid))


def training_design(catalog, training):
    """Input is exclusively the aligned train extract indexed by physical site."""
    _, coords = _station_index(catalog)
    rule = SPEC["eligibility"]
    cuts = [(_utc(f"{y}-01-01T00:00:00Z")-TRAIN_START)//CADENCE for y in range(2018, 2023)]
    sites, scales, counts = {}, {}, {}
    for site, values in training.items():
        if site not in coords or values.shape != (TRAIN_TICKS, 3):
            raise ValueError("Expected registered physical sites and exactly the training ticks")
        joint = np.isfinite(values).all(axis=1)
        if (joint.mean() < rule["joint_overall"] or
                any(joint[i:j].mean() < rule["joint_each_year"] for i, j in zip(cuts, cuts[1:]))):
            continue
        if np.any(np.ptp(values[joint], axis=0) <= 0):
            continue
        sites[site] = coords[site]
        scales[site] = np.nanstd(values, axis=0)
        counts[site] = np.isfinite(values).sum(axis=0)
    n = len(sites)
    if n < rule["minimum_sites"]:
        return dict(status="infeasible_insufficient_common_sites", eligible_count=n)
    order = _spatial_order(sites)
    h = ceil(n * L1["held_fraction"])
    rotations = []
    for r in L1["rotations"]:
        held = order[r:3*h:3]
        omitted = set(held)
        candidates = [s for s in order if s not in omitted]
        rms = np.sqrt(np.average(np.square([scales[s] for s in held]), axis=0,
                                 weights=[counts[s] for s in held]))
        rotations.append(dict(rotation=r, held_site_ids=held, geometry_order=candidates,
                              training_scales=dict(zip(VARIABLES, rms.tolist())),
                              thresholds={v: [ratio * s for ratio in G3["ratios"]]
                                          for v, s in zip(VARIABLES, rms.tolist())}))
    return dict(status="eligible", eligible_count=n, physical_sites=order,
                site_sd=np.asarray([scales[s] for s in order]).T.tolist(),
                missing_rate=(1 - np.sum([counts[s] for s in order], axis=0)/(TRAIN_TICKS*n)).tolist(),
                density_checks={str(k): order[:k] for k in rule["density_checks"] if k <= n},
                rotations=rotations, level2={str(e): level2_prior(n-h, e) for e in L1["eps_ratios"]})


def _variables(rows):
    if set(rows) != set(VARIABLES):
        raise ValueError("Require all three fields on the shared design")
    return [rows[v] for v in VARIABLES]


def freeze_level1_predictions(adapter, design, training_fits):
    """Expand the training design to 108 targets using the development placement objectives.

    Each training fit supplies the standardized placement covariance and the
    representation's effective rank on the roster in physical_sites order.
    """
    from . import phase2c_controls as pc
    from .placement import mi_greedy

    if design["status"] != "eligible" or adapter.source_freeze_sha256 != L1["freeze_sha256"]:
        raise ValueError("Require feasible training design and registered Stage 3B coefficients")
    sites = design["physical_sites"]
    n = len(sites)
    position = {site: i for i, site in enumerate(sites)}
    descriptors = []
    for j, (v, fit) in enumerate(zip(VARIABLES, _variables(training_fits))):
        covariance = np.asarray(fit["placement"], float)
        if (list(fit["site_ids"]) != sites or covariance.shape != (n, n)
                or fit["train_end"] != SPEC["train"][1] or fit["train_ticks"] != TRAIN_TICKS):
            raise ValueError("Training fit roster or calendar differs from design")
        sd = np.asarray(design["site_sd"][j])
        for r in design["rotations"]:
            candidates = np.array([position[s] for s in r["geometry_order"]])
            grid = sc.canonical_budget_grid(len(candidates), n_supported=n)
            cap = grid["max_budget_cap"]
            p2 = pc.alpha_objective_sweep(covariance, sd, np.ones(n, bool), candidates, cap,
                                          alphas=(0., 1.))
            orders = dict(P2_phys=p2[1.], P2_std=p2[0.], MI=mi_greedy(covariance, candidates, cap))
            descriptors.append(dict(
                grid, panel_id=SPEC["source"]["panel_id"], parent_group="noaa", provider="noaa",
                variable=v, unit=SPEC["variables"][v]["unit"], rotation=r["rotation"],
                window_start=SPEC["eval"][0], window_end=SPEC["eval"][1],
                d_eff=fit["d_eff"], c_sigma=pc.variance_concentration(sd),
                missing_rate=design["missing_rate"][j], baseline_scale=r["training_scales"][v],
                standardized_baseline_scale=1., supported_site_ids=sites,
                held_site_ids=r["held_site_ids"], candidate_site_ids=r["geometry_order"],
                installation_order={k: [sites[i] for i in order] for k, order in orders.items()}))
    return adapter.predict_level1_transfer(sc.expand_descriptor_targets(descriptors))


def paired_field_views(design, training, evaluation):
    """Yield each fixed site's simultaneous scoring mask, raw series and signed anomalies.

    Operate one site at a time. Evaluation-only sites never enter the cohort.
    A missing training month/slot leaves that anomaly cell unresolved.
    """
    if design["status"] != "eligible":
        raise ValueError("Insufficient eligible sites for a physical contrast")

    def slots(start, ticks):
        return np.fromiter(((start + i*CADENCE).month*PER_DAY + i % PER_DAY
                            for i in range(ticks)), dtype=int)

    train_slot = slots(TRAIN_START, TRAIN_TICKS)
    eval_slot = slots(EVAL_START, EVAL_TICKS)
    for site in design["physical_sites"]:
        train = np.asarray(training[site], dtype=float)
        obs = evaluation.get(site)
        if obs is None:
            obs = np.full((EVAL_TICKS, 3), np.nan)
        if train.shape != (TRAIN_TICKS, 3) or obs.shape != (EVAL_TICKS, 3):
            raise ValueError("Physical comparison requires the two complete scheduled calendars")
        valid = np.isfinite(train).all(axis=1)
        sums = np.zeros((13*PER_DAY, 3))
        np.add.at(sums, train_slot[valid], train[valid])
        counts = np.bincount(train_slot[valid], minlength=len(sums))[:, None]
        climatology = np.divide(sums, counts, out=np.full_like(sums, np.nan), where=counts > 0)
        mask = np.isfinite(obs).all(axis=1)
        raw = np.where(mask[:, None], obs, np.nan)
        yield site, dict(mask=mask, raw=raw, anomalies=raw-climatology[eval_slot])


def evaluate_directions(rows):
    """Paired estimates on the same geometry, input experiment and target intersection."""
    fields = _variables(rows)
    checks = {}
    for metric in ("d_eff_std", "fixed_nrmse", "coupling_excess"):
        if metric == "coupling_excess":
            values = (_array([r["physical"] for r in fields], (3,), bound=1)
                      - _array([r["rewired"] for r in fields], (3,), bound=1))
            sign = -1
        else:
            values = _array([r[metric] for r in fields], (3,))
            sign = 1
        for i, name in enumerate(VARIABLES[:2]):
            checks[f"{metric}_wind_vs_{name}"] = bool(sign * (values[2] - values[i]) > 0)
    return dict(passed=all(checks.values()), predictions=checks,
                failed=[name for name, success in checks.items() if not success])


def tied_retention(eigenvalues, energies, k):
    """Energy fractions by mode in ascending graph eigenvalue order."""
    w = np.asarray(eigenvalues, float)
    energy = _array(energies, w.shape, bound=1)
    if not 1 <= k <= len(w) or np.any(np.diff(w) < 0) or not np.isfinite(w).all():
        raise ValueError("Invalid spectrum or dimension")
    tied = np.isclose(w, w[k-1], rtol=1e-10, atol=ATOL)
    left = (w < w[k-1]) & ~tied
    return float(energy[left].sum() + energy[tied].sum() * (k-left.sum()) / tied.sum())


def evaluate_g1_representation(rows, n_supported):
    k = ceil(G1["dimension_fraction"] * n_supported)
    report = {}
    for variable, row in zip(VARIABLES, _variables(rows)):
        single, inner = row["future_single"], row["inner_single"]
        if row["k"] != k or not inner or set(inner) != set(single):
            raise ValueError("Unmatched single-layer comparison or dimension")
        _array(list(inner.values()) + list(single.values()), (2*len(inner),), bound=1)
        selected = max(sorted(inner), key=inner.get)
        candidate, pca, rewired, physical, inner_fusion = _array(
            [row[key] for key in ("fusion", "pca", "rewired", "physical", "inner_fusion")],
            (5,), bound=1)
        weights = _array(row["layer_weights"], (len(inner),), bound=1)
        if not np.isclose(weights.sum(), 1):
            raise ValueError("Invalid layer weights")
        fusion = np.count_nonzero(weights) > 1 and inner_fusion > inner[selected]
        realized = float(candidate if fusion else single[selected])
        report[variable] = dict(single=selected, fusion_selected=bool(fusion),
                                gain=realized-single[selected], pca_gap=realized-float(pca),
                                rewired_gap=realized-float(rewired), physical_gap=realized-float(physical),
                                pca=float(pca), rewired=float(rewired), physical=float(physical))
    gains = [r["gain"] for r in report.values()]
    return dict(k=k, variables=report, mean_gain=float(np.mean(gains)),
                passed=bool(np.mean(gains) >= G1["mean_gain"]-ATOL
                            and sum(g > 0 for g in gains) >= G1["min_positive"]))


def random_orders(candidates):
    return [np.random.default_rng(G2["random_seed_start"] + i).permutation(candidates).tolist()
            for i in range(G2["random_count"])]


def evaluate_g2_placement(services):
    """Each matched D1 curve is variables × fractions. Random has a leading seed axis."""
    results = {}
    for service, primary in zip(L1["services"], ("P2_phys", "P2_std")):
        row = services[service]
        if row["decoder"] != "D1" or row["matched_targets"] is not True or list(row["fractions"]) != G2["fractions"]:
            raise ValueError("Require fixed D1, matched targets and all six fractions")
        scales = _array(row["training_scales"], (3,))
        if np.any(scales == 0):
            raise ValueError("Nonpositive training service scale")
        losses = {}
        for name in (primary, *G2["comparators"]):
            shape = (3, len(G2["fractions"]))
            if name == "random":
                curve = _array(row[name], (G2["random_count"], *shape)).mean(axis=0)
            else:
                curve = _array(row[name], shape)
            losses[name] = curve.mean(axis=1) / scales
        best = min(G2["comparators"], key=lambda name: losses[name].mean())
        base, chosen = losses[best], losses[primary]
        passed = (chosen.mean() <= (1-G2["min_reduction"])*base.mean()+ATOL
                  and np.sum(chosen < base) >= G2["min_improved"]
                  and np.all(chosen <= (1+G2["max_degradation"])*base+ATOL))
        results[service] = dict(passed=bool(passed), strongest=best,
                                losses={k: v.tolist() for k, v in losses.items()})
    return dict(passed=all(r["passed"] for r in results.values()), services=results)


def service_calendar():
    """Return half-open UTC dates, separating the partial block and shift stress."""
    width = G3["block_days"] * DAY
    first, end = EVAL_START.date(), EVAL_END.date() + DAY
    calibration = [(first-i*width, first-(i-1)*width) for i in range(G3["origins"], 0, -1)]
    evaluation = [(first+i*width, first+(i+1)*width) for i in range((end-first)//width)]
    return dict(calibration=calibration, evaluation=evaluation,
                partial=(evaluation[-1][1], end), shift=(first, end))


def _g3_budgets(budgets, n_candidates):
    if (isinstance(n_candidates, bool) or not isinstance(n_candidates, (int, np.integer))
            or n_candidates < 1):
        raise ValueError("G3 requires a positive integer candidate count")
    grid = sc.canonical_budget_grid(n_candidates)["effective_budgets"]
    if G3["budget_grid"] != "canonical_capacity_capped" or list(sc._budgets(budgets)) != grid:
        raise ValueError("G3 requires the canonical capacity-capped budget grid")
    return grid


def freeze_g3_policies(origins, raw, budgets, training_scale, activity, graph_weight, *, n_candidates):
    """Apply the development calibration to six training records and a single cutoff forecast."""
    from . import phase2c_controls as pc
    calendar = service_calendar()
    if ([(r["start"], r["end"]) for r in origins] != calendar["calibration"]
            or any(not r["cells"] for r in origins) or set(raw) != set(G3["layouts"])
            or tuple(G3["ratios"]) != pc.a.THRESHOLDS or not 0 <= graph_weight <= 1
            or not 0 < training_scale < np.inf):
        raise ValueError("Invalid calibration origins, layouts, scale or decision rule")
    budgets = _g3_budgets(budgets, n_candidates)
    for origin in origins:
        if _g3_budgets(origin.get("budgets"), n_candidates) != budgets:
            raise ValueError("Every calibration origin must use the canonical capacity-capped budget grid")
    fit = pc._fit_policies(origins, raw, budgets, training_scale, activity, 2., .10, max(budgets))
    if "policies" not in fit:
        raise ValueError(fit["status"])
    index = {(p["method"], p["predictor"]): p["decisions"] for p in fit["policies"]}
    predictor, method = G3["predictor"], G3["method"]
    policies = {m: index[m, predictor] for m in (method, "option_a_partial_pool", "latest_three_max",
                                                "all_six_max", "pooled_legacy")}
    policies["calibrated_lw"] = index[method, pc.pf.LW]
    policies["historical_d1_replay"] = index[pc.pf.REPLAY, pc.pf.REPLAY]
    deleted = []
    for i in range(len(origins)):
        remaining = np.delete(np.arange(len(origins)), i)
        matches, _ = pc._budget_alignment(origins, remaining, budgets, predictor)
        if not all(matches.values()):
            raise ValueError("Incomplete delete-one calibration support")
        policy, _ = pc._envelope_policy(method, origins, matches, raw, predictor, budgets,
                                        training_scale, activity)
        deleted.append(policy["decisions"])
    return dict(policies=policies, deleted=deleted, budgets=budgets, n_candidates=int(n_candidates),
                training_scale=training_scale, graph_weight=graph_weight, predictor=predictor)


def _risk_summary(counts):
    ff, fa = counts["false_feasible"], counts["false_abstain"]
    dec, ach = counts["declarations"], counts["achievable"]
    bq, bd = counts["boundary_queries"], counts["boundary_declarations"]
    ff_rate = ff/dec if dec else None
    fa_rate = fa/ach if ach else None
    coverage = bd/bq if bq else None
    feasible = (ff_rate is not None and ff_rate <= G3["max_ff"]
                and fa_rate is not None and fa_rate <= G3["max_fa"])
    supported = (dec >= G3["min_declarations"] and ach >= G3["min_achievable"]
                 and (coverage is None or coverage >= G3["min_boundary_coverage"]))
    return dict(**counts, ff_rate=ff_rate, fa_rate=fa_rate, boundary_coverage=coverage,
                success_coverage=counts["successes"]/ach if ach else None,
                feasible=feasible, passed=feasible and supported)


def _decision_scores(calls, frozen, blocks):
    from .phase2c_controls import _sufficiency
    expected = set(product(G3["layouts"], G3["ratios"]))
    budgets = frozen["budgets"]
    if (len(calls) != len(expected) or {(c["placement"], c["ratio"]) for c in calls} != expected
            or any(c["epsilon"] != c["ratio"] * frozen["training_scale"] for c in calls)):
        raise ValueError("Unmatched physical queries or altered threshold")
    counts = dict.fromkeys(("queries", "declarations", "achievable", "successes", "false_feasible",
                            "false_abstain", "boundary_queries", "boundary_declarations"), 0)
    for truth in blocks:
        result = _sufficiency(calls, budgets, truth)
        for k in counts:
            counts[k] += int(result[k])
    return _risk_summary(counts)


def evaluate_g3_decision_sufficiency(forecasts, observations, *, rotation=0):
    """Replay frozen decisions unchanged on all 36 full blocks and two descriptive curves."""
    calendar = service_calendar()
    method = G3["method"]
    controls = ("calibrated_lw", "historical_d1_replay")
    methods = (method, "option_a_partial_pool", "latest_three_max", "all_six_max", "pooled_legacy", *controls)
    rates = ("ff_rate", "fa_rate", "success_coverage")
    point_keys = (*rates, "declarations", "achievable", "boundary_coverage", "feasible", "passed")
    report = {}
    for v, frozen, curves in zip(VARIABLES, _variables(forecasts), _variables(observations)):
        _g3_budgets(frozen["budgets"], frozen.get("n_candidates"))
        if frozen["n_candidates"] != forecasts[VARIABLES[0]]["n_candidates"]:
            raise ValueError("G3 fields must share the rotation's candidate pool size")
        if frozen["predictor"] != G3["predictor"] or len(frozen["deleted"]) != G3["origins"]:
            raise ValueError("Missing registered predictor or calibration sensitivity")
        dates = calendar["evaluation"]
        if set(curves) != {*dates, calendar["partial"], calendar["shift"]}:
            raise ValueError("Require every evaluation, partial and stress block")
        for truth in curves.values():
            for layout in G3["layouts"]:
                _array(truth[layout], (len(frozen["budgets"]),))
        blocks = [curves[d] for d in dates]
        policies = frozen["policies"]
        full = {k: _decision_scores(policies[k], frozen, blocks) for k in methods}
        frontier = [dict(method=k, **{key: full[k][key] for key in point_keys}) for k in methods]
        calls = policies[method]
        deleted = [_decision_scores(c, frozen, blocks)["ff_rate"] for c in frozen["deleted"]]
        stable = all(x is not None and x <= G3["max_ff"] for x in deleted)
        by_year = {year: _decision_scores(calls, frozen, [curves[d] for d in dates if d[0].year == year])
                   for year in (2022, 2023, 2024)}
        report[v] = dict(full=full, risk_coverage_frontier=frontier, by_lead_year=by_year,
                         delete_one_ff=deleted, stable=stable,
                         graph_credit=frozen["graph_weight"] > 0,
                         partial=_decision_scores(calls, frozen, [curves[calendar["partial"]]]),
                         shift=_decision_scores(calls, frozen, [curves[calendar["shift"]]]))
    macro = []
    for name in methods:
        points = [r["full"][name] for r in report.values()]
        means = {}
        for key in rates:
            values = [p[key] for p in points]
            means[key] = None if None in values else sum(values) / len(values)
        macro.append(dict(method=name, **means, declarations=sum(p["declarations"] for p in points),
                          achievable=sum(p["achievable"] for p in points),
                          all_variables_feasible=all(p["feasible"] for p in points)))
    increments = {}
    for control in controls:
        pairs = [(r["full"][method], r["full"][control]) for r in report.values()]
        feasible = all(a["feasible"] and b["feasible"] for a, b in pairs)
        increments[control] = (float(np.mean([a["success_coverage"] - b["success_coverage"]
                                             for a, b in pairs])) if feasible else None)
    passed = (all(r["full"][method]["passed"] and r["stable"] for r in report.values())
              and all(x is not None and x >= G3["min_success_gain"]-ATOL for x in increments.values()))
    return dict(rotation=rotation, primary=rotation == 0, variables=report, risk_coverage_frontier=macro,
                success_gains=increments, passed=passed)


def outage_scenarios(candidates, coordinates, training_basis):
    """A common candidate-space hazard for paired layouts. Starts are UTC day offsets."""
    n = len(candidates)
    xyz = _unit_vectors(coordinates)
    leverage = np.square(np.asarray(training_basis, float)).sum(axis=1)
    if len(set(candidates)) != n or len(xyz) != n or len(leverage) != n or not leverage.sum() > 0:
        raise ValueError("Expected a unique candidate population with coordinates and leverage")
    for seed in range(G4["seed_start"], G4["seed_start"] + G4["seed_count"]):
        rng = np.random.default_rng(seed)
        start = int(rng.integers(EVAL_TICKS//PER_DAY - G4["persistent_days"] + 1))
        center = xyz[rng.integers(n)]
        # Exponential races give sampling without replacement proportional to leverage.
        # Uninformative sites follow in seeded random order if support runs out.
        random = rng.permutation(n)
        times = np.divide(rng.exponential(size=n), leverage, out=np.full(n, np.inf), where=leverage > 0)
        orders = dict(random=random, leverage=random[np.argsort(times[random], kind="stable")],
                      geographic=np.argsort(np.square(xyz-center).sum(axis=1), kind="stable"))
        for family, severity in product(G4["families"], G4["severities"]):
            failed = orders[family][:ceil(n*severity)]
            yield dict(seed=seed, family=family, severity=severity, start_day=start,
                       end_day=start + G4["persistent_days"], failed=[candidates[i] for i in failed])


def evaluate_g4_resilience(rows):
    """Per variable, paired columns are P2, P4. Stress axes are hazard, severity, seed, layout."""
    results = {}
    for v, row in zip(VARIABLES, _variables(rows)):
        candidates = row["candidates"]
        capacity = int(len(candidates) * G4["capacity"])
        layouts = [set(row[key]) for key in ("P2", "P4")]
        if (not capacity or len(set(candidates)) != len(candidates)
                or any(len(s) != capacity or not s.issubset(candidates) for s in layouts)
                or any(len(row[key]) != capacity for key in ("P2", "P4"))
                or row["matched_targets_decoder_masks"] is not True):
            raise ValueError("Require equal 20% capacity, matched targets, decoder and operating masks")
        risks = _array(row["training_risks"], (len(G4["redundancy_candidates"]),))
        redundancy = G4["redundancy_candidates"][int(np.argmin(risks))]
        if redundancy != row["redundancy"]:
            raise ValueError("P4 differs from training selection")
        shape = (len(G4["families"]), len(G4["severities"]), G4["seed_count"], 2)
        stress = _array(row["outage_nrmse"], shape)
        normal = _array(row["normal_nrmse"], (2,))
        loss = _array(row["installed_losses"], shape, bound=capacity)
        penalty = float(normal[1]-normal[0])
        gains = (stress[..., 0]-stress[..., 1]).mean(axis=(1, 2))
        results[v] = dict(distinct_positive=redundancy > 0 and layouts[0] != layouts[1],
                          normal_penalty=penalty, gains=gains.tolist(),
                          mean_installed_losses=loss.mean(axis=2).tolist())
    family = np.mean([r["gains"] for r in results.values()], axis=0)
    penalty = float(np.mean([r["normal_penalty"] for r in results.values()]))
    passed = (all(r["distinct_positive"] for r in results.values())
              and penalty <= G4["max_normal_penalty"]+ATOL
              and family.mean() >= G4["min_mixed_gain"]-ATOL
              and family.min() >= -G4["max_family_penalty"]-ATOL)
    return dict(passed=bool(passed), variables=results, normal_penalty=penalty,
                mixed_gain=float(family.mean()), family_gains=dict(zip(G4["families"], family.tolist())))


def evaluate_level1_scaling_transfer(frozen, outcomes):
    """Score one observed curve per (field, service, placement, rotation) at both tolerances.

    Each outcome carries the exact zero-inclusive budgets, errors (None if
    unscorable), and valid tick counts keyed by *every* held site.
    """
    sc._verify_freeze_digest(frozen, None)
    if (frozen["provenance_tag"] != "level1_train_informed_transfer"
            or frozen["source_freeze_sha256"] != L1["freeze_sha256"]):
        raise ValueError("Wrong prediction provenance")
    sizes = {p["n_supported"] for p in frozen["predictions"]}
    if len(sizes) != 1 or min(sizes) < SPEC["eligibility"]["minimum_sites"]:
        raise ValueError("A common eligible cohort of at least 300 sites is required")
    primary, nulls = L1["primary"], L1["nulls"]
    models = (primary, *nulls)
    cells = list(product(L1["services"], L1["placements"], L1["eps_ratios"]))
    expected = set(product(VARIABLES, L1["services"], L1["placements"], L1["rotations"]))
    if set(outcomes) != expected:
        raise ValueError("Keep all nominal curves, including unscorable curves")
    predictions = {}
    held_sets, adequacy, grids = {}, {}, {}
    for p in frozen["predictions"]:
        key = (p["variable"], p["metric"], p["placement"], p["rotation"])
        target = (*key, p["eps_ratio"])
        if key not in expected or target in predictions or p["eps_ratio"] not in L1["eps_ratios"]:
            raise ValueError("Duplicate or unregistered transfer target")
        predictions[target] = p
        obs = outcomes[key]
        held = frozenset(p["held_site_ids"])
        capacity = p["n_candidates"]
        if (not held or len(held) != len(p["held_site_ids"])
                or len(held) != ceil(p["n_supported"] * L1["held_fraction"])
                or capacity + len(held) != p["n_supported"]
                or held_sets.setdefault(p["rotation"], held) != held
                or set(obs["valid_ticks"]) != held):
            raise ValueError("Mismatched held-site identity or nominal denominator")
        grid = sc.canonical_budget_grid(capacity)["effective_budgets"]
        if (p["effective_budgets"] != grid or p["budgets"] != [0, *grid]
                or list(obs["budgets"]) != p["budgets"] or p["eps_abs"] != p["baseline_scale"]*p["eps_ratio"]):
            raise ValueError("Changed canonical budgets or threshold")
        validity = _array([obs["valid_ticks"][i] for i in sorted(held)], (len(held),), bound=EVAL_TICKS)
        resolved = int(np.count_nonzero(validity >= L1["min_valid_ticks"]*EVAL_TICKS))
        support_key = p["variable"], p["rotation"]
        if grids.setdefault(support_key, validity.tolist()) != validity.tolist():
            raise ValueError("Changed availability on identical held sites")
        adequacy[support_key] = dict(resolved=resolved, nominal=len(held),
                                     adequate=resolved >= L1["min_resolved"] * len(held))
    if (len(predictions) != len(expected)*len(L1["eps_ratios"])
            or sum(map(len, held_sets.values())) != len(set().union(*held_sets.values()))):
        raise ValueError("Incomplete prediction set or overlapping held rotations")

    results = {}
    for v in VARIABLES:
        scores = {m: [] for m in models}
        support = [adequacy[v, r] for r in L1["rotations"]]
        counts, intervals = [], []
        hits = zeros = missing = 0
        for service, placement, eps in cells:
            count = 0
            for r in L1["rotations"]:
                key = v, service, placement, r
                p, obs = predictions[(*key, eps)], outcomes[key]
                if obs["errors"] is None:
                    missing += 1
                    continue
                errors = _array(obs["errors"], (len(p["budgets"]),))
                result = sc.extract_first_hit_outcome(p["budgets"], errors, eps, p["baseline_scale"])
                if result["climatology_passed"]:
                    zeros += 1
                    continue
                count += 1
                hit = not result["no_hit"]
                hits += hit
                index = result["positive_hit_index"] if hit else -1
                for m in models:
                    pred = p["models"][m]
                    scores[m].append((-pred["log_probabilities"][index], (pred["achievability"]-hit)**2))
                interval = p["models"][primary]["central_90_interval"]
                lo, hi = interval["lower"], interval["upper"]
                observed = result["first_hit_budget"]
                covered = (hi is None if observed is None else
                           lo is not None and lo <= observed and (hi is None or observed <= hi))
                intervals.append(dict(covered=covered, width=None if hi is None else hi-lo))
            counts.append(count)
        evaluated = sum(counts)
        widths = [i["width"] for i in intervals if i["width"] is not None]
        results[v] = dict(nominal=36, scored=evaluated, zero_anchor_hits=zeros, unscorable=missing,
                          positive_hits=hits, censored=evaluated-hits, one_class=hits in (0, evaluated),
                          adequate=all(a["adequate"] for a in support)
                          and min(counts) >= L1["min_scored_rotations"],
                          support=support, scored_per_cell=counts,
                          interval_coverage=sum(i["covered"] for i in intervals)/evaluated if evaluated else None,
                          open_intervals=evaluated-len(widths),
                          mean_finite_width=float(np.mean(widths)) if widths else None,
                          losses={m: np.mean(scores[m], axis=0).tolist() if evaluated else None for m in models})
    adequate = all(r["adequate"] for r in results.values())
    losses, wins = {}, {}
    if all(r["scored"] for r in results.values()):
        for m in models:
            losses[m] = np.mean([r["losses"][m] for r in results.values()], axis=0).tolist()
        for null in nulls:
            wins[null] = sum(r["losses"][primary][0] < r["losses"][null][0] for r in results.values())
    passed = adequate and all(losses[primary][0] < losses[m][0] and losses[primary][1] <= losses[m][1]
                              and wins[m] >= L1["min_improved_variables"] for m in nulls)
    return dict(passed=passed, adequate=adequate, nominal=108, cells=cells, variables=results,
                loss_order=["first_hit_log_loss", "achievability_brier"], macro=losses, wins=wins)


def stratified_block_bootstrap(recompute, *, replicates=SPEC["inference"]["replicates"]):
    """Pass one shared UTC tick draw to a scorer rebuilding errors, first hits and censoring."""
    rng = np.random.default_rng(SPEC["inference"]["seed"])
    width = SPEC["inference"]["block_days"] * PER_DAY
    edges = [(_utc(f"{y}-01-01T00:00:00Z")-EVAL_START)//CADENCE for y in range(2022, 2026)]
    draws = []
    for _ in range(replicates):
        sample = []
        for a, b in zip(edges, edges[1:]):
            # Moving blocks stay within year. Truncate the last sampled block to the year length.
            starts = rng.integers(a, b-width+1, size=ceil((b-a)/width))
            sample.append((starts[:, None] + np.arange(width)).ravel()[:b-a])
        draws.append(recompute(np.concatenate(sample)))
    return draws


def spatial_deletions(coordinates):
    bins = np.floor(np.asarray(coordinates)/5).astype(int)
    for cell in np.unique(bins, axis=0):
        yield tuple(cell.tolist()), np.flatnonzero(np.any(bins != cell, axis=1))
