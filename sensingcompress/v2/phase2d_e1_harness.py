"""Offline E1 design and scoring. No data readers, downloads or scaling-law fitting."""

from datetime import datetime, timedelta, timezone
from itertools import product
import json
from math import ceil, isfinite
from pathlib import Path
import re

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


def _parse_ghcnh_date(text):
    """Only GHCNh DATE strings imply UTC at exact whole-second precision."""
    if isinstance(text, str):
        if text.endswith(("Z", "+00:00")):
            return _utc(text)
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", text):
            return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)
    raise ValueError("Expected an explicit UTC report timestamp")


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


def _raw_token(value):
    # Keep empty, null and sentinel tokens distinct. JSON has no numeric NaN.
    if isinstance(value, (float, np.floating)) and np.isnan(value):
        return "NaN"
    return value


def normalize_ghcnh_v110_row(raw_row):
    """Map one GHCNh station-time record to the E1 input for align_reports."""
    # A prohibited platform anywhere on the record disqualifies the entire row.
    for key, code in raw_row.items():
        if key.endswith("_Report_Type") and str(code).strip() in GHCNH["prohibited_report_types"]:
            raise ValueError(f"Prohibited GHCNh report type {code}")

    geo = SPEC["geography"]
    ids = [raw_row[k] for k in GHCNH["station_id_columns"] if k in raw_row]
    if (not ids or not isinstance(ids[0], str) or not re.fullmatch(r"AS[A-Za-z0-9-]{9}", ids[0])
            or any(key != ids[0] for key in ids)):
        raise ValueError("Expected one 11-character Australian Station_ID (FIPS AS)")
    utc_stamp = _parse_ghcnh_date(raw_row.get(GHCNH["time"]["column"]))
    row = dict(station_id=ids[0], country=geo["country"], time=utc_stamp.isoformat(), units={}, qc={},
               raw_attributes={}, raw_values={})
    for name, columns in GHCNH["station_metadata"].items():
        values = [raw_row[k] for k in columns if k in raw_row]
        if not values:
            continue
        if name == "station_name":
            values = [None if x is None else str(x).strip() for x in values]
            conflict = len(set(values)) > 1
        else:
            try:
                values = [float(x) for x in values]
            except (TypeError, ValueError) as exc:
                raise ValueError("Invalid GHCNh coordinates or elevation") from exc
            if not all(map(isfinite, values)):
                raise ValueError("Nonfinite GHCNh coordinates or elevation")
            conflict = max(values) - min(values) > ATOL
        if conflict:
            raise ValueError("Conflicting co-present GHCNh metadata aliases")
        row[name] = values[0]

    reports = set()
    quality = GHCNH["quality_codes"]
    land_sources = GHCNH.get("blank_report_type_documented_land_source_codes", ())
    for name, rule in GHCNH["variables"].items():
        column = rule["column"]
        if column not in raw_row:
            raise ValueError(f"Missing {column} column, substitutions prohibited")
        value = raw_row[column]
        row["raw_values"][name] = _raw_token(value)
        if isinstance(value, str) and not value.strip():
            value = None
        try:
            attrs = {k: _raw_token(raw_row[f"{column}_{k}"]) for k in GHCNH["attributes"]}
        except KeyError as exc:
            raise ValueError(f"Missing GHCNh provenance column {exc}") from exc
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
                source_code = "" if attrs["Source_Code"] is None else str(attrs["Source_Code"]).strip()
                if not isfinite(number) or source_code not in land_sources:
                    raise ValueError(f"Missing GHCNh report type for {column}")
                reports.add("OTHER")

        qc = attrs["Quality_Code"]
        qc = None if qc is None else str(qc).strip()
        row["qc"][name] = "passed" if qc in quality["passed"] else quality["default"]
        row["units"][name] = rule["unit"]
        row[name] = value

    record = {k: row[k] for k in ("station_id", *GHCNH["station_metadata"],
                                  "raw_values", "raw_attributes") if k in row}
    row["raw_record_fingerprint"] = sc.canonical_sha256(dict(record, time=row["time"]))
    for name in VARIABLES:
        row[name] = _measurement(row, name)
    row["ancillary_only"] = not reports
    if not reports:
        row.update(report_type=None, source=None)
        return row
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


def validate_row_epoch_coordinates(row, aliases, locations):
    """Resolve the station epoch and reconcile any supplied report coordinates."""
    try:
        site = aliases[row["station_id"]]
        if "longitude" in row or "latitude" in row:
            lon, lat = float(row["longitude"]), float(row["latitude"])
            lon0, lat0 = locations[site]
            tol = SPEC["geography"]["coordinate_tolerance_deg"]
            if not (isfinite(lon) and isfinite(lat)
                    and abs(lon - lon0) <= tol + ATOL and abs(lat - lat0) <= tol + ATOL):
                raise ValueError("Report coordinates disagree with registered physical epoch; "
                                 "relocation reconciliation required")
    except (KeyError, TypeError) as exc:
        raise ValueError("Malformed or unregistered station report") from exc
    return site


def align_reports(catalog, rows, *, role="train", lineage=None):
    """Normalize an already isolated extract. Rows outside the role interval are errors."""
    if role not in ("train", "eval"):
        raise ValueError("Unknown process role")
    start, end = map(_utc, SPEC[role])
    aliases, locations = _station_index(catalog)
    selected, seen = {}, {}
    for row in rows:
        try:
            stamp = _utc(row["time"])
            if not start <= stamp <= end:
                raise ValueError("Mixed or out-of-window extract")
            station = row["station_id"]
            site = validate_row_epoch_coordinates(row, aliases, locations)
            if any(name not in row for name in VARIABLES):
                raise ValueError("Missing required reported variable; substitutions prohibited")
            if row.get("ancillary_only"):
                continue
            priority = (SPEC["source_priority"].index(row["source"]),
                        SPEC["report_type_priority"].index(row["report_type"]))
            identity = station, stamp, priority
            raw = row.get("raw_record_fingerprint")
            if raw is None:
                raw = (tuple(row.get(k) for k in GHCNH["station_metadata"]),
                       tuple(_raw_token(row[k]) for k in VARIABLES), row.get("raw_values"),
                       row.get("raw_attributes"), row["units"], row["qc"])
            if seen.setdefault(identity, raw) != raw:
                raise ValueError("Conflicting duplicate report")
            values = tuple(_measurement(row, name) for name in VARIABLES)
        except (TypeError, KeyError, AttributeError) as exc:
            raise ValueError("Malformed or unregistered station report") from exc
        index, remainder = divmod(stamp-start, CADENCE)
        index += int(bool(remainder))
        age = start + index*CADENCE - stamp
        if age > timedelta(minutes=SPEC["max_age_minutes"]):
            continue
        key = site, index
        rank = (*priority, age, station)
        if key not in selected or rank < selected[key][0]:
            selected[key] = rank, values
            if lineage is not None:
                lineage[key] = row["file_row"]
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


def freeze_level1_predictions(adapter, design, training_fits, *, rehearsal_freeze_sha256=None):
    """Expand the training design to 108 targets using the development placement objectives.

    Each training fit supplies the standardized placement covariance and the
    representation's effective rank on the roster in physical_sites order.
    """
    from . import phase2c_controls as pc
    from .placement import mi_greedy

    source = L1["freeze_sha256"] if rehearsal_freeze_sha256 is None else rehearsal_freeze_sha256
    if design["status"] != "eligible" or adapter.source_freeze_sha256 != source:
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


def _lon_lat(coordinates):
    points = np.asarray(coordinates, dtype=float)
    if (points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all()
            or np.any(np.abs(points) > (180, 90))):
        raise ValueError("Expected finite longitude, latitude pairs in degrees")
    return points


def haversine_km_matrix(coordinates):
    """Great-circle distances between sites in (longitude, latitude) order."""
    lon, lat = np.radians(_lon_lat(coordinates)).T
    h = (np.sin((lat[:, None]-lat)/2)**2
         + np.outer(np.cos(lat), np.cos(lat))*np.sin((lon[:, None]-lon)/2)**2)
    return 2 * SPEC["spatial_graph"]["earth_radius_km"] * np.arcsin(np.sqrt(np.clip(h, 0, 1)))


def _geodesic_neighbor_mask(site_ids, distances, k):
    names = np.asarray(site_ids, dtype=str)
    n = len(distances)
    if (names.shape != (n,) or len(set(names)) != n or not isinstance(k, (int, np.integer))
            or not 1 <= k < n):
        raise ValueError("Require unique physical site IDs and 0 < k < N")
    directed = np.zeros((n, n), dtype=bool)
    for i, row in enumerate(distances):
        order = np.lexsort((names, row))
        directed[i, order[order != i][:k]] = True
    return directed | directed.T


def build_8nn_geodesic_graph(site_ids, coordinates, *, k=8):
    """Undirected union of nearest-neighbour lists with a single physical bandwidth."""
    distances = haversine_km_matrix(coordinates)
    edges = np.triu(_geodesic_neighbor_mask(site_ids, distances, k), 1)
    lengths = distances[edges]
    if not np.any(lengths > 0):
        raise ValueError("No positive edge distance for the Gaussian bandwidth")
    weights = np.zeros_like(distances)
    weights[edges] = np.exp(-np.square(lengths / np.median(lengths[lengths > 0])))
    return weights + weights.T


def verify_graph_numerical_support(site_ids, lon_lat, adj, *, k=8):
    """Compare positive Gaussian weights with the intended undirected neighbour graph."""
    import networkx as nx

    intended_mask = _geodesic_neighbor_mask(site_ids, haversine_km_matrix(lon_lat), k)
    positive_mask = np.asarray(adj, float) > 0
    degrees = positive_mask.sum(axis=1)
    return dict(expected_edges=int(np.triu(intended_mask, 1).sum()),
                positive_edges=int(np.triu(positive_mask, 1).sum()),
                missing_numerical_edges=int(np.triu(intended_mask & ~positive_mask, 1).sum()),
                support_matches_intended_mask=bool(np.array_equal(positive_mask, intended_mask)),
                min_degree=int(degrees.min()),
                n_components=int(nx.number_connected_components(nx.from_numpy_array(positive_mask))),
                isolated_site_count=int((degrees == 0).sum()))


def distance_constrained_rewire(adj, distances, seed, *, n_bins=5, min_changed_fraction=.50,
                                max_attempts_factor=40):
    """Switch edge endpoints within components and exact empirical distance strata.

    Each slot stays in its original bin. The two replacement edges can enter
    those slots in either order. Ties at a quantile boundary use the node pair.
    """
    import networkx as nx

    weights, d = np.asarray(adj, float), np.asarray(distances, float)
    if (weights.ndim != 2 or weights.shape != d.shape
            or any(not np.array_equal(a, a.T) or np.any(a < 0)
                   or not np.isfinite(a).all() or np.any(np.diag(a)) for a in (weights, d))
            or not np.any(weights) or not 0 <= min_changed_fraction <= 1
            or n_bins < 1 or max_attempts_factor < 1):
        raise ValueError("Expected symmetric loop-free graph and distances with valid mixing rules")
    graph = nx.from_numpy_array(weights)
    component = {v: i for i, nodes in enumerate(nx.connected_components(graph)) for v in nodes}

    def key(edge):
        return (d[edge], *edge)

    edges = sorted(graph.edges(), key=key)
    original = edges.copy()
    m = len(edges)
    bins = [part.tolist() for part in np.array_split(np.arange(m), n_bins)]
    bounds = [(key(edges[b[0]]), key(edges[b[-1]])) for b in bins if b]
    slots = [i for i, b in enumerate(bins) for _ in b]

    def fits(edge, slot):
        low, high = bounds[slots[slot]]
        return low <= key(edge) <= high

    accepted, attempts = 0, m * max_attempts_factor
    rng = np.random.default_rng(seed)
    for i, j, flip in rng.integers((m, m, 2), size=(attempts, 3)).tolist():
        u, v = edges[i]
        x, y = edges[j]
        if component[u] != component[x] or len({u, v, x, y}) < 4:
            continue
        if flip:
            x, y = y, x
        if graph.has_edge(u, y) or graph.has_edge(x, v):
            continue
        a, b = tuple(sorted((u, y))), tuple(sorted((x, v)))
        if not (fits(a, i) and fits(b, j)):
            if not (fits(b, i) and fits(a, j)):
                continue
            a, b = b, a
        graph.remove_edges_from((edges[i], edges[j]))
        graph.add_edges_from((a, b))
        # The new links join all four endpoints iff u can still reach v.
        if not nx.has_path(graph, u, v):
            graph.remove_edges_from((a, b))
            graph.add_edges_from((edges[i], edges[j]))
            continue
        edges[i], edges[j] = a, b
        accepted += 1

    changed = len(set(original).difference(edges)) / m
    rewired = None
    if changed >= min_changed_fraction:
        rewired = np.zeros_like(weights)
        for b in bins:
            ranked = sorted((edges[i] for i in b), key=key)
            for i, (u, v) in zip(b, ranked):
                rewired[u, v] = rewired[v, u] = weights[original[i]]
    return dict(status="ok" if rewired is not None else "unresolved_insufficient_mixing",
                adjacency=rewired, accepted_swaps=accepted, attempted_swaps=attempts,
                changed_edge_fraction=changed, components_preserved=True,
                max_edge_distance_before=float(d[original[-1]]),
                max_edge_distance_after=float(max(d[e] for e in edges)),
                bin_counts_before=[len(b) for b in bins],
                bin_counts_after=[int(sum(fits(edges[i], i) for i in b)) for b in bins])


def component_degree_nonspatial_rewire(adj, distances, seed, *, min_changed_fraction=.80,
                                       max_attempts_factor=40):
    """Randomize neighbours within components, carrying each edge slot's original weight."""
    import networkx as nx

    weights, d = np.asarray(adj, float), np.asarray(distances, float)
    if (weights.ndim != 2 or weights.shape != d.shape
            or any(not np.array_equal(a, a.T) or np.any(a < 0)
                   or not np.isfinite(a).all() or np.any(np.diag(a)) for a in (weights, d))
            or not np.any(weights) or not 0 <= min_changed_fraction <= 1
            or max_attempts_factor < 1):
        raise ValueError("Expected symmetric loop-free graph and distances with valid mixing rules")
    graph = nx.from_numpy_array(weights)
    components = set(map(frozenset, nx.connected_components(graph)))
    component = {v: i for i, nodes in enumerate(components) for v in nodes}
    original = list(graph.edges())
    edges = original.copy()
    m = len(edges)
    accepted, attempts = 0, m * max_attempts_factor
    rng = np.random.default_rng(seed)
    for i, j, flip in rng.integers((m, m, 2), size=(attempts, 3)).tolist():
        u, v = edges[i]
        x, y = edges[j]
        if component[u] != component[x] or len({u, v, x, y}) < 4:
            continue
        if flip:
            x, y = y, x
        if graph.has_edge(u, y) or graph.has_edge(x, v):
            continue
        graph.remove_edge(u, v)
        graph.remove_edge(x, y)
        graph.add_edge(u, y)
        graph.add_edge(x, v)
        # With both new edges present, a path from u to v connects all four endpoints.
        if not nx.has_path(graph, u, v):
            graph.remove_edge(u, y)
            graph.remove_edge(x, v)
            graph.add_edge(u, v)
            graph.add_edge(x, y)
            continue
        edges[i], edges[j] = (u, y), (x, v)
        accepted += 1

    rewired = np.zeros_like(weights)
    for source, (u, v) in zip(original, edges):
        rewired[u, v] = rewired[v, u] = weights[source]
    before, after = np.triu(weights > 0, 1), np.triu(rewired > 0, 1)
    if (not np.array_equal(np.count_nonzero(weights, axis=1), np.count_nonzero(rewired, axis=1))
            or set(map(frozenset, nx.connected_components(nx.from_numpy_array(rewired)))) != components
            or not np.allclose(np.sort(weights[before]), np.sort(rewired[after]), rtol=0, atol=0)):
        raise RuntimeError("Non-spatial rewiring changed degrees, components or edge weights")
    changed = np.count_nonzero(before & ~after) / m
    mixed = changed >= min_changed_fraction
    return dict(status="ok" if mixed else "unresolved_insufficient_mixing",
                adjacency=rewired if mixed else None, accepted_swaps=accepted, attempted_swaps=attempts,
                changed_edge_fraction=changed, components_preserved=True, degree_preserved=True,
                weight_multiset_preserved=True, max_edge_distance_before=float(d[before].max()),
                max_edge_distance_after=float(d[after].max()))


def evaluate_directions(rows):
    """Paired estimates on the same geometry, input experiment and target intersection."""
    fields = _variables(rows)
    checks = {}
    for metric in ("d_eff_std", "fixed_nrmse", "spatial_coherence_excess"):
        if metric == "spatial_coherence_excess":
            physical = _array([r["physical"] for r in fields], (3,), bound=1)
            if any(r["rewired"] is None for r in fields):
                for name in VARIABLES[:2]:
                    checks[f"{metric}_wind_vs_{name}"] = None
                continue
            values = physical - _array([r["rewired"] for r in fields], (3,), bound=1)
            sign = -1
        else:
            values = _array([r[metric] for r in fields], (3,))
            sign = 1
        for i, name in enumerate(VARIABLES[:2]):
            checks[f"{metric}_wind_vs_{name}"] = bool(sign * (values[2] - values[i]) > 0)
    return dict(passed=all(checks.values()), predictions=checks,
                failed=[name for name, success in checks.items() if success is False],
                unresolved=[name for name, success in checks.items() if success is None])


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
        candidate, pca, physical, inner_fusion = _array(
            [row[key] for key in ("fusion", "pca", "physical", "inner_fusion")],
            (4,), bound=1)
        rewired = (None if row["rewired"] is None else
                   float(_array([row["rewired"]], (1,), bound=1)[0]))
        weights = _array(row["layer_weights"], (len(inner),), bound=1)
        if not np.isclose(weights.sum(), 1):
            raise ValueError("Invalid layer weights")
        fusion = np.count_nonzero(weights) > 1 and inner_fusion > inner[selected]
        realized = float(candidate if fusion else single[selected])
        report[variable] = dict(single=selected, fusion_selected=bool(fusion),
                                gain=realized-single[selected], pca_gap=realized-float(pca),
                                rewired_gap=None if rewired is None else realized-rewired,
                                physical_gap=realized-float(physical), pca=float(pca),
                                rewired=rewired, physical=float(physical))
    gains = [r["gain"] for r in report.values()]
    return dict(k=k, variables=report, mean_gain=float(np.mean(gains)),
                passed=bool(np.mean(gains) >= G1["mean_gain"]-ATOL
                            and sum(g > 0 for g in gains) >= G1["min_positive"]))


def random_orders(candidates):
    return [np.random.default_rng(G2["random_seed_start"] + i).permutation(candidates).tolist()
            for i in range(G2["random_count"])]


def _three_rotations(rotations):
    if len(rotations) != 3 or (isinstance(rotations, dict) and set(rotations) != set(L1["rotations"])):
        raise ValueError("Require all three registered rotations")
    return [rotations[r] for r in L1["rotations"]]


def _g2_losses(services):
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
        results[service] = losses
    return results


def _g2_summary(rotations):
    results = {}
    for service, primary in zip(L1["services"], ("P2_phys", "P2_std")):
        losses = {name: np.mean([r[service][name] for r in rotations], axis=0)
                  for name in (primary, *G2["comparators"])}
        best = min(G2["comparators"], key=lambda name: losses[name].mean())
        base, chosen = losses[best], losses[primary]
        passed = (chosen.mean() <= (1-G2["min_reduction"])*base.mean()+ATOL
                  and np.sum(chosen < base) >= G2["min_improved"]
                  and np.all(chosen <= (1+G2["max_degradation"])*base+ATOL))
        results[service] = dict(passed=bool(passed), strongest=best,
                                losses={k: v.tolist() for k, v in losses.items()})
    return dict(passed=all(r["passed"] for r in results.values()), services=results)


def evaluate_g2_placement(services):
    return _g2_summary([_g2_losses(services)])


def evaluate_g2_placement_rotations(rotations):
    """Select a single comparator per service after equally weighting rotations."""
    losses = [_g2_losses(r) for r in _three_rotations(rotations)]
    return dict(_g2_summary(losses), rotations=[_g2_summary([r]) for r in losses],
                rotation_weighting=G2["rotation_weighting"])


def service_calendar():
    """Return half-open UTC dates, separating the partial block and shift stress."""
    width = G3["block_days"] * DAY
    first, end = EVAL_START.date(), EVAL_END.date() + DAY
    calibration = [(first-i*width, first-(i-1)*width) for i in range(G3["origins"], 0, -1)]
    evaluation = [(first+i*width, first+(i+1)*width) for i in range((end-first)//width)]
    return dict(calibration=calibration, evaluation=evaluation,
                partial=(evaluation[-1][1], end), shift=(first, end))


def _require_digest(value, name):
    if not isinstance(value, str) or len(value) != 64 or any(c not in "0123456789abcdefABCDEF" for c in value):
        raise ValueError(f"{name} requires a 64-hex SHA-256")
    return value


def _integer_vector(values):
    return (isinstance(values, (list, tuple, np.ndarray)) and np.ndim(values) == 1
            and all(isinstance(x, (int, np.integer)) and not isinstance(x, bool) for x in values))


def _same_scale(value, expected):
    return (isinstance(value, (int, float, np.integer, np.floating)) and not isinstance(value, bool)
            and value > 0 and abs(value - expected) <= ATOL)


def _g3_budgets(budgets, n_candidates):
    if (isinstance(n_candidates, bool) or not isinstance(n_candidates, (int, np.integer))
            or n_candidates < 1):
        raise ValueError("G3 requires a positive integer candidate count")
    grid = sc.canonical_budget_grid(n_candidates)["effective_budgets"]
    if (G3["budget_grid"] != "canonical_capacity_capped" or not _integer_vector(budgets)
            or list(budgets) != grid):
        raise ValueError("G3 requires the canonical capacity-capped budget grid")
    return grid


def freeze_g3_policies(origins, raw, budgets, training_scale, activity, graph_weight, *,
                       n_candidates, variable=None, rotation=0, held_site_ids=None,
                       candidate_site_ids=None, installation_orders=None):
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
    if (variable not in VARIABLES or rotation not in L1["rotations"] or isinstance(rotation, bool)
            or held_site_ids is None or candidate_site_ids is None
            or not isinstance(installation_orders, dict) or set(installation_orders) != set(G3["layouts"])):
        raise ValueError("Missing or invalid G3 field, rotation, roster or layout orders")
    held, candidates = list(held_site_ids), list(candidate_site_ids)
    pool = set(candidates)
    if (not held or len(set(held)) != len(held) or len(pool) != len(candidates) or len(pool) != n_candidates
            or not pool.isdisjoint(held) or any(s is None or not str(s).strip() for s in held + candidates)):
        raise ValueError("G3 needs distinct held sites and a disjoint candidate roster of size C")
    prefixes = {}
    for layout, order in installation_orders.items():
        if (order is None or len(order) < max(budgets) or len(set(order)) != len(order)
                or not pool.issuperset(order)):
            raise ValueError("G3 installation orders must span the grid using distinct candidates")
        prefixes[layout] = sc.canonical_sha256(order[:max(budgets)])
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
    frozen = dict(policies=policies, deleted=deleted, budgets=budgets, n_candidates=int(n_candidates),
                  training_scale=training_scale, graph_weight=graph_weight, predictor=predictor,
                  variable=variable, rotation=rotation, held_site_ids_sha256=sc.canonical_sha256(held),
                  candidate_site_ids_sha256=sc.canonical_sha256(candidates),
                  installation_prefix_sha256=prefixes)
    return dict(frozen, forecast_sha256=sc.canonical_sha256(frozen))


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


def _realized_g3_curves(block, window, frozen):
    if not isinstance(block, dict):
        raise ValueError("Expected a structured G3 observation")
    _g3_budgets(block.get("budgets"), frozen["n_candidates"])
    _require_digest(block.get("target_mask_sha256"), "G3 target mask")
    dates = block.get("window")
    if (not isinstance(dates, (tuple, list)) or tuple(dates) not in (window, tuple(d.isoformat() for d in window))
            or not _same_scale(block.get("training_scale"), frozen["training_scale"])
            or isinstance(block.get("rotation"), bool)
            or any(block.get(k) != frozen[k] for k in ("variable", "rotation", "held_site_ids_sha256",
                                                       "candidate_site_ids_sha256", "installation_prefix_sha256"))):
        raise ValueError("Realized G3 window or design differs from the frozen manifest")
    curves = block.get("curves")
    if not isinstance(curves, dict) or set(curves) != set(G3["layouts"]):
        raise ValueError("Missing or unregistered G3 layout")
    return {layout: _array(curves[layout], (len(frozen["budgets"]),)) for layout in G3["layouts"]}


def evaluate_g3_decision_sufficiency(forecasts, observations, *, rotation=0, expected_forecast_sha256=None):
    """Replay frozen decisions unchanged on all 36 full blocks and two descriptive curves."""
    if _require_digest(expected_forecast_sha256, "G3 forecast") != sc.canonical_sha256(forecasts):
        raise ValueError("G3 forecast bundle digest mismatch")
    if rotation not in L1["rotations"] or isinstance(rotation, bool):
        raise ValueError("Invalid G3 rotation")
    calendar = service_calendar()
    method = G3["method"]
    controls = ("calibrated_lw", "historical_d1_replay")
    methods = (method, "option_a_partial_pool", "latest_three_max", "all_six_max", "pooled_legacy", *controls)
    rates = ("ff_rate", "fa_rate", "success_coverage")
    point_keys = (*rates, "declarations", "achievable", "boundary_coverage", "feasible", "passed")
    report = {}
    first = forecasts.get(VARIABLES[0])
    for v, frozen, observed in zip(VARIABLES, _variables(forecasts), _variables(observations)):
        if (frozen.get("variable") != v or frozen.get("rotation") != rotation
                or frozen.get("forecast_sha256") != sc.canonical_sha256(
                    {k: x for k, x in frozen.items() if k != "forecast_sha256"})):
            raise ValueError("G3 forecast, field or rotation mismatch")
        _g3_budgets(frozen["budgets"], frozen.get("n_candidates"))
        if any(frozen[k] != first[k] for k in ("n_candidates", "held_site_ids_sha256", "candidate_site_ids_sha256")):
            raise ValueError("G3 fields must share the rotation's held and candidate rosters")
        if frozen["predictor"] != G3["predictor"] or len(frozen["deleted"]) != G3["origins"]:
            raise ValueError("Missing registered predictor or calibration sensitivity")
        dates = calendar["evaluation"]
        if set(observed) != {*dates, calendar["partial"], calendar["shift"]}:
            raise ValueError("Require every evaluation, partial and stress block")
        curves = {d: _realized_g3_curves(block, d, frozen) for d, block in observed.items()}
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


def outage_scenarios(candidates, coordinates, training_basis, *, role="eval"):
    """A common candidate-space hazard for paired layouts. Starts are UTC day offsets."""
    n = len(candidates)
    xyz = _unit_vectors(_lon_lat(coordinates))
    basis = np.asarray(training_basis, dtype=float)
    if (len(set(candidates)) != n or len(xyz) != n or basis.ndim != 2
            or basis.shape[0] != n or not np.isfinite(basis).all()):
        raise ValueError("Expected a unique candidate population with coordinates and leverage")
    leverage = np.square(basis).sum(axis=1)
    if not np.isfinite(leverage.sum()) or leverage.sum() <= 0:
        raise ValueError("Training basis must have positive total leverage")
    if role == "train":
        first, count, ticks = G4["train_seed_start"], G4["train_seed_count"], TRAIN_TICKS
    elif role == "eval":
        first, count, ticks = G4["seed_start"], G4["seed_count"], EVAL_TICKS
    else:
        raise ValueError("Outage scenarios require train or eval role")
    for seed in range(first, first + count):
        rng = np.random.default_rng(seed)
        start = int(rng.integers(ticks//PER_DAY - G4["persistent_days"] + 1))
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


def installed_losses(candidates, P2, P4, scenarios):
    """Intersect each common evaluation footprint with the two installed populations."""
    layouts = (set(P2), set(P4))
    if any(not layout.issubset(candidates) for layout in layouts):
        raise ValueError("Installed sites must belong to the candidate population")
    shape = (len(G4["families"]), len(G4["severities"]), G4["seed_count"], 2)
    counts = np.full(shape, -1, dtype=int)
    for scenario in scenarios:
        i = G4["families"].index(scenario["family"])
        j = G4["severities"].index(scenario["severity"])
        k = scenario["seed"] - G4["seed_start"]
        failed = set(scenario["failed"])
        counts[i, j, k] = [len(installed & failed) for installed in layouts]
    if (counts < 0).any():
        raise ValueError("Incomplete evaluation outage scenarios")
    return counts


def _g4_effects(rows):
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
        if not {"coordinates", "training_basis", "scenarios_sha256"} <= row.keys():
            raise ValueError("Missing G4 geometry, training basis or scenario digest")
        basis = np.asarray(row["training_basis"], dtype=float)
        if "n_supported" in row:
            n = row["n_supported"]
            if (not isinstance(n, (int, np.integer)) or n < len(candidates)
                    or basis.shape != (len(candidates), ceil(G1["dimension_fraction"]*n))):
                raise ValueError("G4 basis must retain the registered dimension")
        trials = list(outage_scenarios(candidates, row["coordinates"], basis))
        if row["scenarios_sha256"] != sc.canonical_sha256(trials):
            raise ValueError("G4 scenario digest mismatch")
        loss = installed_losses(candidates, *layouts, trials)
        if not np.array_equal(row.get("installed_losses"), loss):
            raise ValueError("Reported installed_losses disagrees with scenario intersection")
        penalty = float(normal[1]-normal[0])
        gains = (stress[..., 0]-stress[..., 1]).mean(axis=(1, 2))
        results[v] = dict(distinct_positive=redundancy > 0 and layouts[0] != layouts[1],
                          normal_penalty=penalty, gains=gains.tolist(),
                          mean_installed_losses=loss.mean(axis=2).tolist())
    return results


def _g4_summary(results):
    family = np.mean([r["gains"] for r in results.values()], axis=0)
    penalty = float(np.mean([r["normal_penalty"] for r in results.values()]))
    passed = (all(r["distinct_positive"] for r in results.values())
              and penalty <= G4["max_normal_penalty"]+ATOL
              and family.mean() >= G4["min_mixed_gain"]-ATOL
              and family.min() >= -G4["max_family_penalty"]-ATOL)
    return dict(passed=bool(passed), variables=results, normal_penalty=penalty,
                mixed_gain=float(family.mean()), family_gains=dict(zip(G4["families"], family.tolist())))


def evaluate_g4_resilience(rows):
    return _g4_summary(_g4_effects(rows))


def evaluate_g4_resilience_rotations(rotations):
    """Average matched contrasts equally, requiring a distinct P4 in every design."""
    effects = [_g4_effects(r) for r in _three_rotations(rotations)]
    pooled = {}
    for v in VARIABLES:
        fields = [e[v] for e in effects]
        pooled[v] = dict(distinct_positive=all(r["distinct_positive"] for r in fields),
                         normal_penalty=float(np.mean([r["normal_penalty"] for r in fields])),
                         gains=np.mean([r["gains"] for r in fields], axis=0).tolist(),
                         mean_installed_losses=np.mean(
                             [r["mean_installed_losses"] for r in fields], axis=0).tolist())
    return dict(_g4_summary(pooled), rotations=[_g4_summary(r) for r in effects],
                rotation_weighting=G4["rotation_weighting"])


def _common_climatology(outcomes, predictions):
    """One D1 zero-sensor experiment per field, service and rotation."""
    passed = {}
    for v, service, r in product(VARIABLES, L1["services"], L1["rotations"]):
        keys = [(v, service, layout, r) for layout in L1["placements"]]
        rows = [outcomes[k] for k in keys]
        scales = [row["baseline_scale"] for row in rows]
        if (len({row["target_mask_sha256"] for row in rows}) != 1 or max(scales)-min(scales) > ATOL):
            raise ValueError("Inconsistent target mask or baseline scale across placements")
        anchors = []
        for row in rows:
            errors = row["errors"]
            if errors is None:
                if "zero_anchor_error" in row:
                    anchors.append(_array([row["zero_anchor_error"]], (1,))[0])
                continue
            anchor = _array(errors, (len(row["budgets"]),))[0]
            if "zero_anchor_error" in row and abs(_array([row["zero_anchor_error"]], (1,))[0]-anchor) > ATOL:
                raise ValueError("Contradictory zero-anchor error")
            anchors.append(anchor)
        if anchors and (len(anchors) != len(rows) or max(anchors)-min(anchors) > ATOL):
            raise ValueError("Inconsistent zero-anchor error across placements")
        for eps in L1["eps_ratios"]:
            cutoffs = [predictions[(*key, eps)]["eps_abs"] for key in keys]
            if max(cutoffs)-min(cutoffs) > ATOL:
                raise ValueError("Inconsistent frozen thresholds across placements")
            passed[v, service, r, eps] = bool(anchors and anchors[0] <= cutoffs[0])
    return passed


def _interval_score(interval, observed):
    lo, hi = interval["lower"], interval["upper"]
    covered = (hi is None if observed is None else
               lo is not None and lo <= observed and (hi is None or observed <= hi))
    return dict(covered=covered, width=None if hi is None else hi-lo)


def _interval_summary(intervals):
    widths = [i["width"] for i in intervals if i["width"] is not None]
    return dict(interval_coverage=sum(i["covered"] for i in intervals)/len(intervals) if intervals else None,
                open_intervals=len(intervals)-len(widths),
                mean_finite_width=float(np.mean(widths)) if widths else None)


def evaluate_level1_scaling_transfer(frozen, outcomes, *, expected_freeze_sha256=None,
                                     rehearsal_freeze_sha256=None):
    """Score one observed curve per (field, service, placement, rotation) at both tolerances.

    Each outcome carries the exact zero-inclusive budgets, errors (None if
    unscorable), and valid tick counts keyed by *every* held site.
    """
    _require_digest(expected_freeze_sha256, "Level 1 forecast")
    sc._verify_freeze_digest(frozen, expected_freeze_sha256)
    source = L1["freeze_sha256"] if rehearsal_freeze_sha256 is None else rehearsal_freeze_sha256
    if (frozen["provenance_tag"] != "level1_train_informed_transfer"
            or frozen["source_freeze_sha256"] != source):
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
        if (obs.get("decoder") != "D1" or not _same_scale(obs.get("baseline_scale"), p["baseline_scale"])
                or not {"errors", "valid_ticks", "budgets"} <= obs.keys()):
            raise ValueError("Missing Level 1 observations or inconsistent decoder or baseline scale")
        _require_digest(obs.get("target_mask_sha256"), "Level 1 target mask")
        if ("installation_order" in p
                and obs.get("installation_order_sha256") != sc.canonical_sha256(p["installation_order"])):
            raise ValueError("Level 1 installation order mismatch")
        held = frozenset(p["held_site_ids"])
        capacity = p["n_candidates"]
        if (not held or len(held) != len(p["held_site_ids"])
                or len(held) != ceil(p["n_supported"] * L1["held_fraction"])
                or capacity + len(held) != p["n_supported"]
                or held_sets.setdefault(p["rotation"], held) != held
                or not isinstance(obs["valid_ticks"], dict) or set(obs["valid_ticks"]) != held
                or not _integer_vector(list(obs["valid_ticks"].values()))):
            raise ValueError("Mismatched held-site identity or nominal denominator")
        grid = sc.canonical_budget_grid(capacity)["effective_budgets"]
        if (p["effective_budgets"] != grid or p["budgets"] != [0, *grid]
                or not _integer_vector(obs["budgets"]) or list(obs["budgets"]) != p["budgets"]
                or p["eps_abs"] != p["baseline_scale"]*p["eps_ratio"]):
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

    climatology = _common_climatology(outcomes, predictions)
    priors = {eps: level2_prior(capacity, eps) for eps in L1["eps_ratios"]}
    results, descriptive = {}, {}
    for v in VARIABLES:
        scores = {m: [] for m in models}
        prior_scores, prior_intervals = [], []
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
                if climatology[v, service, r, eps]:
                    zeros += 1
                    continue
                result = sc.extract_first_hit_outcome(p["effective_budgets"], obs["errors"][1:],
                                                      eps, p["baseline_scale"])
                count += 1
                hit = not result["no_hit"]
                hits += hit
                index = result["positive_hit_index"] if hit else -1
                for m in models:
                    pred = p["models"][m]
                    scores[m].append((-pred["log_probabilities"][index], (pred["achievability"]-hit)**2))
                observed = result["first_hit_budget"]
                intervals.append(_interval_score(p["models"][primary]["central_90_interval"], observed))
                prior = priors[eps]
                logs = prior["log_probabilities"]
                prior_scores.append((-logs[index], (1 - np.exp(logs[-1]) - hit)**2))
                prior_intervals.append(_interval_score(prior["central_90_interval"], observed))
            counts.append(count)
        evaluated = sum(counts)
        log_loss, brier = np.mean(prior_scores, axis=0).tolist() if evaluated else (None, None)
        descriptive[v] = dict(scored=evaluated, first_hit_log_loss=log_loss, achievability_brier=brier,
                              **_interval_summary(prior_intervals))
        results[v] = dict(nominal=36, scored=evaluated, zero_anchor_hits=zeros, unscorable=missing,
                          positive_hits=hits, censored=evaluated-hits, one_class=hits in (0, evaluated),
                          adequate=all(a["adequate"] for a in support)
                          and min(counts) >= L1["min_scored_rotations"],
                          support=support, scored_per_cell=counts,
                          **_interval_summary(intervals),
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
    macro = {}
    for key in descriptive[VARIABLES[0]]:
        values = [r[key] for r in descriptive.values()]
        macro[key] = float(np.mean(values)) if None not in values else None
    return dict(passed=passed, adequate=adequate, nominal=108, cells=cells, variables=results,
                level2_prior_descriptive=dict(variables=descriptive, macro=macro),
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


def _draw_totals():
    """Sum each column over shared draws via contiguous UTC runs of the sampled indices."""
    from scipy.sparse import csr_matrix

    def runs(indices):
        boundaries = np.flatnonzero(np.diff(indices) != 1) + 1
        return indices[np.r_[0, boundaries]], indices[np.r_[boundaries-1, -1]]+1

    draws = stratified_block_bootstrap(runs)
    # Repeated sampled blocks need only one SSE per site and budget.
    blocks, indices = np.unique(np.concatenate([np.column_stack(x) for x in draws]), axis=0, return_inverse=True)
    offsets = np.cumsum([0] + [len(s) for s, _ in draws])
    frequency = csr_matrix((np.ones(offsets[-1]), indices.ravel(), offsets), shape=(len(draws), len(blocks)))
    starts, ends = blocks.T

    def total(values):
        prefix = np.empty((len(values)+1, values.shape[1]), dtype=float)
        prefix[0] = 0
        np.cumsum(values, axis=0, dtype=float, out=prefix[1:])
        return frequency @ (prefix[ends]-prefix[starts])
    return total


def _resampled_transfer(predictions, errors, supported, cells, removed_by_cell, nominal_macro):
    """Recompute unsmoothed positive-grid outcomes and paired macro losses, including the no-hit tail."""
    models = [L1["primary"], *L1["nulls"]]
    n = len(supported)
    macro = np.zeros((n, len(models), 2))
    counts = {k: np.zeros(n, int) for k in ("zero_anchor_hits", "positive_hits", "censored", "unscorable")}
    for v in VARIABLES:
        scored = np.zeros(n, int)
        losses = np.zeros_like(macro)
        for service, eps in product(L1["services"], L1["eps_ratios"]):
            resolved = np.zeros(n, int)
            for r in L1["rotations"]:
                first = (v, service, L1["placements"][0], r)
                cutoff = predictions[(*first, eps)]["eps_abs"]
                zero = errors[first][:, 0] <= cutoff
                valid = np.isfinite(errors[first][:, 0]) & ~zero
                resolved += valid
                for layout in L1["placements"]:
                    key = v, service, layout, r
                    p = predictions[(*key, eps)]
                    passed = errors[key][:, 1:] <= cutoff
                    hit = passed.any(axis=1)
                    index = np.where(hit, passed.argmax(axis=1), -1)
                    counts["zero_anchor_hits"] += zero
                    counts["positive_hits"] += valid & hit
                    counts["censored"] += valid & ~hit
                    counts["unscorable"] += ~valid & ~zero
                    scored += valid
                    for j, name in enumerate(models):
                        model = p["models"][name]
                        losses[:, j, 0] -= np.where(valid, np.asarray(model["log_probabilities"])[index], 0.)
                        losses[:, j, 1] += valid * (model["achievability"]-hit)**2
            supported &= resolved >= L1["min_scored_rotations"]
        macro += losses / np.maximum(1, scored[:, None, None]) / len(VARIABLES)

    replicates = SPEC["inference"]["replicates"]
    usable = supported[:replicates]

    def interval(values):
        return np.percentile(values[:replicates][usable], [5, 95], axis=0).tolist() if usable.any() else None

    bootstrap = dict(replicates=replicates, usable=int(usable.sum()), unresolved=int((~usable).sum()),
                     percentiles=[5, 95], loss_order=["first_hit_log_loss", "achievability_brier"],
                     intervals={m: interval(macro[:, j]) for j, m in enumerate(models)},
                     path_a_minus_null={m: interval(macro[:, 0]-macro[:, j]) for j, m in enumerate(models) if j},
                     count_intervals={k: interval(x) for k, x in counts.items()})
    spatial = []
    for i, (cell, removed) in enumerate(zip(cells, removed_by_cell), start=replicates):
        # The Level 1 forecast check requires disjoint held sets across rotations.
        unique = sum(removed)
        losses = dict(zip(models, macro[i].tolist())) if supported[i] else None
        spatial.append(dict(cell=cell, usable=bool(supported[i]), counts={k: int(x[i]) for k, x in counts.items()},
                            macro=(losses if unique else (nominal_macro if supported[i] else None)),
                            removed_held_targets_by_rotation=removed,
                            removed_unique_held_sites=unique, effective_deletion=unique > 0))
    effective = sum(row["effective_deletion"] for row in spatial)
    summary = dict(total_cells=len(spatial), effective_deletion_cells=effective, unchanged_cells=len(spatial)-effective)
    return dict(bootstrap=bootstrap, spatial_deletions=spatial, spatial_deletion_summary=summary)


def level1_outcomes_and_uncertainty(frozen, squared_errors, design, coordinates, *,
                                    expected_freeze_sha256, rehearsal_freeze_sha256=None):
    """Physical squared D1 residuals, indexed by (variable, placement, rotation), budget, tick, held site.

    NaNs denote unavailable targets. Each bootstrap sample and deletion recomputes
    pooled physical RMSE and the equal-site standardized RMSE from site SSEs and counts.
    """
    _require_digest(expected_freeze_sha256, "Level 1 forecast")
    sc._verify_freeze_digest(frozen, expected_freeze_sha256)
    predictions = {(p["variable"], p["metric"], p["placement"], p["rotation"], p["eps_ratio"]): p
                   for p in frozen["predictions"]}
    sites = design["physical_sites"]
    if np.shape(coordinates) != (len(sites), 2) or not np.isfinite(coordinates).all():
        raise ValueError("Expected coordinates in the frozen physical site order")
    cells, kept = zip(*spatial_deletions(coordinates))
    positions = {s: i for i, s in enumerate(sites)}
    held_indices = {rot["rotation"]: [positions[s] for s in rot["held_site_ids"]] for rot in design["rotations"]}
    keep_by_rotation = {r: np.array([np.isin(indices, retained) for retained in kept])
                        for r, indices in held_indices.items()}
    removed_by_cell = np.column_stack([(~keep_by_rotation[r]).sum(axis=1) for r in L1["rotations"]]).tolist()
    draw_total = _draw_totals()
    supported = np.ones(SPEC["inference"]["replicates"] + len(cells), bool)
    outcomes, curves = {}, {}
    for j, v in enumerate(VARIABLES):
        for rotation in design["rotations"]:
            r = rotation["rotation"]
            held = rotation["held_site_ids"]
            sd2 = np.square(np.asarray(design["site_sd"][j])[held_indices[r]])
            keep = keep_by_rotation[r]
            nominal = np.r_[np.full(SPEC["inference"]["replicates"], len(held)), keep.sum(axis=1)]
            for layout in L1["placements"]:
                residuals = np.asarray(squared_errors[v, layout, r])
                target = predictions[v, "physical", layout, r, L1["eps_ratios"][0]]
                budgets = target["budgets"]
                if (target["held_site_ids"] != held or residuals.shape != (len(budgets), EVAL_TICKS, len(held))
                        or np.isinf(residuals).any() or (residuals < 0).any()):
                    raise ValueError("Invalid D1 squared residuals or held-site order")
                if layout == L1["placements"][0]:
                    zero = residuals[0]
                    mask = np.isfinite(zero)
                    mask_sha = sc.canonical_sha256(mask)
                    counts = mask.sum(axis=0)
                    sampled = np.vstack((draw_total(mask), keep*counts))
                    resolved = (sampled >= EVAL_TICKS*L1["min_valid_ticks"]).sum(axis=1)
                    supported &= (nominal > 0) & (resolved >= nominal*L1["min_resolved"])
                    all_counts = np.vstack((counts, sampled))
                    total = all_counts.sum(axis=1)
                    active = (all_counts > 0).sum(axis=1)
                if not np.array_equal(zero, residuals[0], equal_nan=True):
                    raise ValueError("Inconsistent zero-anchor error across placements")
                if np.any(np.isfinite(residuals) != mask):
                    raise ValueError("Target availability changed across installations")
                physical, standardized = np.full((2, len(total), len(budgets)), np.nan)
                for b, squared in enumerate(residuals):
                    values = np.where(mask, squared, 0.)
                    site_sse = values.sum(axis=0, dtype=float)
                    sse = np.vstack((site_sse, draw_total(values), keep*site_sse))
                    np.divide(sse.sum(axis=1), total, out=physical[:, b], where=total > 0)
                    mse = np.divide(sse, all_counts, out=np.zeros_like(sse), where=all_counts > 0)
                    np.divide((mse/sd2).sum(axis=1), active, out=standardized[:, b], where=active > 0)
                for service, errors in (("physical", np.sqrt(physical)), ("equal_site_standardized", np.sqrt(standardized))):
                    key = v, service, layout, r
                    scale = rotation["training_scales"][v] if service == "physical" else 1.
                    outcomes[key] = dict(decoder="D1", baseline_scale=scale, target_mask_sha256=mask_sha,
                                         installation_order_sha256=sc.canonical_sha256(target["installation_order"]),
                                         valid_ticks=dict(zip(held, counts.tolist())), budgets=budgets,
                                         errors=errors[0].tolist() if total[0] else None)
                    curves[key] = errors[1:]
    full = evaluate_level1_scaling_transfer(frozen, outcomes, expected_freeze_sha256=expected_freeze_sha256,
                                            rehearsal_freeze_sha256=rehearsal_freeze_sha256)
    return outcomes, _resampled_transfer(predictions, curves, supported, cells, removed_by_cell, full["macro"])
