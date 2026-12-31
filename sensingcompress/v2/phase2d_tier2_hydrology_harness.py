"""Frozen daily-flow decisions and direction-informed same-day reconstruction."""

from datetime import date, timedelta
from itertools import combinations, product
import json
from math import asin, ceil, dist, isfinite

import networkx as nx
import numpy as np
from scipy import linalg, sparse

from . import phase2a as a, phase2c_controls as pc, phase2d_e1_harness as e1
from . import placement as pl, prior_forecast as pf, representation as spectral
from . import scaling_protocol as sc
from .decoders import conditional_predict
from .phase2d_tier2_hydrology_spec import LAMAH, PANELS, SPEC, assert_no_degimpact_anywhere


G3 = SPEC["g3"]
METHOD = "option_b_regime_envelope"
COMPARATORS = ("calibrated_lw", "historical_d1_replay")
METHODS = (METHOD, "option_a_partial_pool", "latest_three_max", "all_six_max",
           "pooled_legacy", *COMPARATORS)
SERVICES = ("physical", "equal_site_standardized")
SEEDS = range(20261231, 20261256)
FRACTIONS = (.05, .10, .20, .30)
NO_MIXING = "unresolved_insufficient_rewiring_mixing"


def _endpoint_fields(topology=False, predictive=False):
    passed = bool(topology and predictive)
    return dict(endpoint_name=SPEC["directed_mechanism"]["endpoint_name"],
                causal_propagation="not_identified", topology_retention_passed=bool(topology),
                predictive_advantage_passed=bool(predictive),
                directed_spatial_prior_predictive_advantage=passed, passed=passed)


NO_ROUTING = dict(status="unavailable_no_routing", routed=False, directed_controls_eligible=False,
                  **_endpoint_fields())


def tier2_service_calendar(panel_id):
    """ISO half-open windows. The final calibration day is the training cutoff."""
    panel = PANELS[panel_id]
    first, last = map(date.fromisoformat, panel["eval"])
    stop = date.fromisoformat(panel["dev_train"][1]) + timedelta(days=1)
    width = timedelta(days=30)

    def window(start, end):
        return start.isoformat(), end.isoformat()

    return dict(warmup=window(stop - 7*width, stop - 6*width),
                calibration=[window(stop - i*width, stop - (i-1)*width) for i in range(6, 0, -1)],
                evaluation=[window(first + i*width, first + (i+1)*width) for i in range(24)],
                partial=window(first + 24*width, last + timedelta(days=1)),
                shift=window(first, last + timedelta(days=1)),
                complete_day_weight=720/731, partial_day_weight=11/731)


def _action_counts(rows):
    total = sum(x["declared"] for x in rows)
    escalated = sum(x["declared"] and x["escalated"] for x in rows)
    ordinary = sum(x["declared"] and not x["escalated"] for x in rows)
    abstained = sum(x["abstained"] for x in rows)
    if total != escalated + ordinary or total + abstained != len(rows):
        raise ValueError("G3 action counts do not reconcile")
    return dict(queries=len(rows), non_escalated_declared=ordinary, escalated_declared=escalated,
                total_declared=total, abstained=abstained)


def _ledger(policy, method, raw, panel_id, rotation, budgets):
    rows = []
    for decision in policy["decisions"]:
        name, chosen = decision["placement"], decision["effective_b"]
        # Expose the full curves even when no budget works. The action-level
        # numbers describe the actual installation, including any escalation.
        i = budgets.index(chosen) if chosen is not None else None
        baseline = raw[name][policy["predictor"]]
        upper = policy["upper"][name]
        rows.append(dict(**decision, panel_id=panel_id, rotation=rotation, method=method,
                         declared=i is not None, abstained=i is None,
                         raw_predicted_rmse=baseline[i] if i is not None else None,
                         upper_bound_rmse=upper[i] if i is not None else None))
    return rows


def _compare_action_vectors(policies):
    queries = list(product(a.LAYOUTS, a.THRESHOLDS))

    def vector(method):
        actions = {(row["placement"], row["ratio"]): row["effective_b"] for row in policies[method]}
        if len(policies[method]) != len(queries) or set(actions) != set(queries):
            raise ValueError("G3 requires one action for every placement and ratio")
        return [(p, r, actions[p, r]) for p, r in queries]

    primary = vector(METHOD)
    comparisons = {}
    for comp in COMPARATORS:
        other = vector(comp)
        identical = primary == other
        comparisons[comp] = dict(identical_effective_budget_vector=identical,
                                 n_differing_queries=sum(x != y for x, y in zip(primary, other)),
                                 n_queries=len(primary), positive_success_gain_structurally_impossible=identical)
    return comparisons


def freeze_tier2_g3_policies(origins, raw, budgets, training_scale, activity, graph_weight, *,
                            panel_id, rotation, n_candidates, held_site_ids, candidate_site_ids,
                            installation_orders):
    """Calibrate seven policies once and retain their complete physical queries."""
    calendar = tier2_service_calendar(panel_id)
    grid = sc.canonical_budget_grid(n_candidates)["effective_budgets"]
    held, pool = set(held_site_ids), set(candidate_site_ids)
    if (not grid or list(budgets) != grid or not 0 < training_scale < np.inf
            or not 0 <= graph_weight <= 1 or rotation not in range(3)
            or [(o["start"], o["end"]) for o in origins] != calendar["calibration"]
            or any(not o["cells"] or list(o["budgets"]) != grid for o in origins)
            or set(raw) != set(a.LAYOUTS) or set(installation_orders) != set(raw)
            or not held or len(held) != len(held_site_ids) or not pool.isdisjoint(held)
            or len(pool) != len(candidate_site_ids) or len(pool) != n_candidates
            or any(len(order) < grid[-1] or len(set(order)) != len(order)
                   or not pool.issuperset(order) for order in installation_orders.values())):
        raise ValueError("G3 requires six aligned origins and a fixed disjoint design")
    fit = pc._fit_policies(origins, raw, grid, training_scale, activity, 2., .10, grid[-1])
    if "policies" not in fit:
        raise ValueError(fit["status"])
    index = {(row["method"], row["predictor"]): row for row in fit["policies"]}
    chosen = {name: index[name, pf.MASKED] for name in METHODS[:-2]}
    chosen.update(calibrated_lw=index[METHOD, pf.LW], historical_d1_replay=index[pf.REPLAY, pf.REPLAY])
    policies = {m: _ledger(p, m, raw, panel_id, rotation, grid) for m, p in chosen.items()}
    deleted = []
    for i in range(6):
        matches, _ = pc._budget_alignment(origins, np.delete(np.arange(6), i), grid, pf.MASKED)
        policy, _ = pc._envelope_policy(METHOD, origins, matches, raw, pf.MASKED, grid,
                                        training_scale, activity)
        deleted.append(_ledger(policy, METHOD, raw, panel_id, rotation, grid))
    curves = {name: dict(point=p["point"], upper=p["upper"], predictor=p["predictor"])
              for name, p in chosen.items()}
    frozen = dict(panel_id=panel_id, rotation=rotation, training_scale=training_scale,
                  predictor=pf.MASKED, graph_weight=graph_weight, budgets=grid, calendar=calendar,
                  held_site_ids=list(held_site_ids), candidate_site_ids=list(candidate_site_ids),
                  installation_orders=installation_orders, policies=policies, deleted=deleted,
                  action_vector_comparison=_compare_action_vectors(policies),
                  action_counts={m: _action_counts(c) for m, c in policies.items()},
                  curves=curves, raw=raw, activity=activity, origins=origins)
    return json.loads(sc._canonical_json(frozen))


def calibrate_tier2_g3(panel_id, train, selection, fit, rotations, orders, scales):
    """Expanding daily replay using only observations before each forecast."""
    cal = tier2_service_calendar(panel_id)
    warm = len(train.y) - 210
    if warm <= 0 or selection["selection_stops"][-1] > warm:
        raise ValueError("Model selection must precede the G3 replay warmup")
    grids = [sc.canonical_budget_grid(len(pool))["effective_budgets"] for pool, _ in rotations]
    history, records = [[] for _ in rotations], [[] for _ in rotations]

    def predict(model, stop, r, ranking):
        raw, draws = a._predict(model, train.mask[:stop], rotations[r][1], ranking, history[r])
        if any(np.ma.is_masked(raw[name][pf.REPLAY]) for name in a.LAYOUTS):
            raise ValueError("Missing achieved budget in historical D1 replay")
        return {name: {p: raw[name][p] for p in pc.PREDICTORS} for name in a.LAYOUTS}, draws

    for i, (begin, end) in enumerate([cal["warmup"], *cal["calibration"]]):
        start = warm + i*30
        model = a._refit(train, start, selection)
        model.decoder = model.cov.std
        activity = pc._activity(train, start, 30)
        for r, (pool, held) in enumerate(rotations):
            grid = grids[r]
            ranking = a._rank(model, pool, grid)
            eligible_pool = pl.eligible_candidates(pool, model.support)
            ranking["orders"]["random"] = np.random.default_rng(20261223 + r).permutation(eligible_pool)[:grid[-1]]
            if a._budgets(ranking) != grid:
                raise ValueError("G3 cannot realize the final budget grid before cutoff")
            record = dict(start=begin, end=end, budgets=grid, activity=activity,
                          orders=ranking["orders"])
            if i:
                raw, draws = predict(model, start, r, ranking)
                record.update(raw=raw, mask_draws=draws)
            scores = {name: a._curve(model, train.y[start:start+30], train.mask[start:start+30],
                                     held, ranking["orders"][name], grid) for name in a.LAYOUTS}
            cells = scores["P2_phys"][0]["cells"]
            if not cells:
                raise ValueError("No held observations in calibration block")
            actual = {m: np.array([row["rmse"] for row in scores[m]]) for m in a.LAYOUTS}
            record.update(cells=cells, actual=actual)
            if i:
                record["log_ratio"] = {m: {p: np.log((actual[m]+1e-12)/(raw[m][p]+1e-12))
                                           for p in pc.PREDICTORS} for m in a.LAYOUTS}
            records[r].append(record)
            history[r].append((grid, scores))
        del model
    frozen = []
    ids = np.asarray(train.site_ids)
    for r, (pool, held) in enumerate(rotations):
        installed = {m: np.asarray(orders[r][m], int) for m in a.LAYOUTS}
        ranking = dict(orders=installed, budgets=[pl.budget_record(b, len(pool)) for b in grids[r]])
        raw, draws = predict(fit, len(train.y), r, ranking)
        row = freeze_tier2_g3_policies(
            records[r][1:], raw, grids[r], scales[r], pc._activity(train, len(train.y), 30),
            selection["decoder_covariance"]["weight"], panel_id=panel_id, rotation=r,
            n_candidates=len(pool), held_site_ids=ids[held], candidate_site_ids=ids[pool],
            installation_orders={m: ids[v] for m, v in installed.items()})
        row.update(warmup=json.loads(sc._canonical_json(records[r][0])), mask_draws=draws.tolist())
        frozen.append(row)
    return frozen


def g3_risk_summary(counts):
    dec, ach = counts["declarations"], counts["achievable"]
    ff = counts["false_feasible"]/dec if dec else None
    fa = counts["false_abstain"]/ach if ach else None
    success = counts["successes"]/ach if ach else None
    boundary = (counts["boundary_declarations"]/counts["boundary_queries"]
                if counts["boundary_queries"] else None)
    feasible = (ff is not None and ff <= G3["max_ff"] and fa is not None and fa <= G3["max_fa"]
                and dec >= G3["min_declarations"] and ach >= G3["min_achievable"]
                and (boundary is None or boundary >= G3["min_boundary_coverage"]))
    return dict(**counts, ff_rate=ff, fa_rate=fa, success_coverage=success,
                boundary_coverage=boundary, feasible=feasible)


def _adequate(mask):
    resolved = np.count_nonzero(mask.sum(0) >= SPEC["level1"]["min_valid_days"])
    return bool(resolved >= SPEC["level1"]["min_resolved"] * mask.shape[1])


def _g3_score(calls, frozen, blocks):
    expected = set(product(a.LAYOUTS, a.THRESHOLDS))
    if (len(calls) != len(expected) or {(c["placement"], c["ratio"]) for c in calls} != expected
            or any(row["epsilon"] != row["ratio"] * frozen["training_scale"]
                   or row["declared"] != (row["effective_b"] is not None)
                   or row["abstained"] == row["declared"]
                   or row["escalated"] != bool(row["declared"] and row["nominal_b"] is not None
                                               and row["effective_b"] > row["nominal_b"])
                   for row in calls)):
        raise ValueError("G3 ledger is inconsistent with frozen queries")
    counts = dict.fromkeys(("queries", "declarations", "achievable", "successes", "false_feasible",
                            "false_abstain", "boundary_queries", "boundary_declarations"), 0)
    for truth in blocks:
        score = pc._sufficiency(calls, frozen["budgets"], truth)
        for k in counts:
            counts[k] += int(score[k])
    actions = {name: n * len(blocks) for name, n in _action_counts(calls).items()}
    if actions["total_declared"] != counts["declarations"] or actions["queries"] != counts["queries"]:
        raise ValueError("G3 realized declarations do not reconcile with ledger")
    return g3_risk_summary(dict(counts, **actions))


def evaluate_tier2_g3_decision_sufficiency(frozen, squared_errors):
    """Score all positive-grid actions on each daily block with the same held mask."""
    policy, cal = frozen["policies"], frozen["calendar"]
    if (set(policy) != set(METHODS) or len(frozen["deleted"]) != 6
            or any(_action_counts(policy[m]) != frozen["action_counts"][m] for m in METHODS)
            or frozen["budgets"] != sc.canonical_budget_grid(
                len(frozen["candidate_site_ids"]))["effective_budgets"]
            or cal != json.loads(sc._canonical_json(tier2_service_calendar(frozen["panel_id"])))):
        raise ValueError("G3 frozen design mismatch")
    windows = [slice(i, i+30) for i in range(0, 720, 30)] + [slice(720, 731), slice(731)]
    curves = [{m: [] for m in a.LAYOUTS} for _ in windows]
    mask = None
    for name in a.LAYOUTS:
        if len(squared_errors[name]) != len(frozen["budgets"]):
            raise ValueError("Realized G3 budget curve differs from frozen grid")
        for sse in squared_errors[name]:
            sse = np.asarray(sse, float)
            if sse.shape != (731, len(frozen["held_site_ids"])) or np.any(sse < 0) or np.isinf(sse).any():
                raise ValueError("Invalid daily held-target errors")
            if mask is None:
                mask = np.isfinite(sse)
            elif not np.array_equal(np.isfinite(sse), mask):
                raise ValueError("G3 needs one common held-target mask")
            for row, window in zip(curves, windows):
                if mask[window].any():
                    row[name].append(float(np.sqrt(np.nanmean(sse[window]))))
    complete, partial, shift = curves[:24], curves[24], curves[25]
    missing = [i for i, row in enumerate(curves) if not row["MI"]]
    common = dict(panel_id=frozen["panel_id"], rotation=frozen["rotation"],
                  primary=frozen["rotation"] == 0, calendar=cal, action_ledger=policy,
                  action_vector_comparison=frozen["action_vector_comparison"],
                  action_counts=frozen["action_counts"], realized_curves=curves,
                  adequate=_adequate(mask))
    if not common["adequate"] or any(i < 24 for i in missing):
        return dict(**common, status="insufficient_support", missing_blocks=missing, passed=False)

    def frontier(blocks):
        return {m: _g3_score(policy[m], frozen, blocks) for m in METHODS}

    full = frontier(complete)
    year = [start[:4] for start, _ in cal["evaluation"]]
    by_year = {yr: frontier([b for b, y in zip(complete, year) if y == yr]) for yr in sorted(set(year))}
    deleted = [_g3_score(calls, frozen, complete)["ff_rate"] for calls in frozen["deleted"]]
    stable = all(rate is not None and rate <= G3["max_ff"] for rate in deleted)
    gains = {m: (full[METHOD]["success_coverage"] - full[m]["success_coverage"]
                 if full[METHOD]["feasible"] and full[m]["feasible"] else None) for m in COMPARATORS}
    failed = [m for m in COMPARATORS if not full[m]["feasible"]]
    passed = stable and all(v is not None and v >= G3["min_success_gain"] - 1e-12 for v in gains.values())
    return dict(**common, full=full, by_year=by_year, delete_one_ff=deleted, stable=stable,
                partial=frontier([partial]) if 24 not in missing else None, shift=frontier([shift]),
                missing_blocks=missing, success_gains=gains, infeasible_comparators=failed,
                status="infeasible_comparator" if failed else "passed" if passed else "failed",
                passed=passed)


def _switch_slots(graph, edges, rng, attempts, *, component=None, fits=None):
    """Switch edge endpoints in place, keeping the original slot identities."""
    m, accepted = len(edges), 0
    for i, j, flip in rng.integers((m, m, 2), size=(attempts, 3)).tolist():
        u, v = edges[i]
        x, y = edges[j]
        if (component is not None and component[u] != component[x]) or len({u, v, x, y}) != 4:
            continue
        if flip:
            x, y = y, x
        if graph.has_edge(u, y) or graph.has_edge(x, v):
            continue
        left, right = (u, y), (x, v)
        if fits is not None:
            left, right = tuple(sorted(left)), tuple(sorted(right))
            if not (fits(left, i) and fits(right, j)):
                if not (fits(right, i) and fits(left, j)):
                    continue
                left, right = right, left
        graph.remove_edges_from((edges[i], edges[j]))
        graph.add_edges_from((left, right))
        if not nx.has_path(graph, u, v):
            graph.remove_edges_from((left, right))
            graph.add_edges_from((edges[i], edges[j]))
            continue
        edges[i], edges[j] = left, right
        accepted += 1
    return accepted


def _sparse_switch(adj, lon_lat, seed, n_bins, minimum, factor):
    """E1 slot switches. Store O(N + M) coordinates, edges and proposals."""
    points = e1._lon_lat(lon_lat)
    w = sparse.csr_matrix(adj, dtype=float)
    if (w.shape != (len(points),)*2 or (w != w.T).nnz or w.diagonal().any()
            or np.any(w.data < 0) or not np.isfinite(w.data).all() or not w.max()
            or not 0 <= minimum <= 1 or factor < 1 or n_bins is not None and n_bins < 1):
        raise ValueError("Require a positive, symmetric loop-free graph with aligned WGS84 positions")
    src, dst, weights = sparse.find(sparse.triu(w, 1))
    weight = dict(zip(zip(src.tolist(), dst.tolist()), weights))
    graph = nx.Graph()
    graph.add_nodes_from(range(w.shape[0]))
    graph.add_edges_from(sorted(weight))
    component = {v: i for i, nodes in enumerate(nx.connected_components(graph)) for v in nodes}
    xyz = e1._unit_vectors(points).tolist()
    radius = e1.SPEC["spatial_graph"]["earth_radius_km"]
    lon, lat = np.radians(points).T
    cos = np.cos(lat)

    def key(edge):
        # Resolve distance ties at empirical bin boundaries with the exact
        # E1 haversine expression and lexicographic vertex tie break.
        u, v = edge
        h = np.sin((lat[u]-lat[v])/2)**2 + cos[u]*cos[v]*np.sin((lon[u]-lon[v])/2)**2
        return (2 * radius * float(np.arcsin(np.sqrt(min(h, 1.)))), u, v)

    original = sorted(weight, key=key) if n_bins else list(graph.edges())
    edges = original.copy()
    m = len(edges)
    if n_bins:
        bins = [part.tolist() for part in np.array_split(np.arange(m), n_bins)]
        bounds = [(key(edges[b[0]]), key(edges[b[-1]])) for b in bins if b]
        slots = [i for i, b in enumerate(bins) for _ in b]

    def fits(edge, slot):
        lo, hi = bounds[slots[slot]]
        u, v = edge
        km = 2 * radius * asin(min(1., dist(xyz[u], xyz[v])/2))
        if abs(km-lo[0]) < 1e-7 or abs(km-hi[0]) < 1e-7:
            return lo <= key(edge) <= hi
        return lo[0] < km < hi[0]

    attempts = m * factor
    accepted = _switch_slots(graph, edges, np.random.default_rng(seed), attempts,
                             component=component, fits=fits if n_bins else None)
    changed = len(set(original).difference(tuple(sorted(e)) for e in edges)) / m
    ranked = ([e for b in bins for e in sorted((edges[i] for i in b), key=key)]
              if n_bins else edges)
    rows, cols = zip(*ranked)
    upper = sparse.csr_matrix(([weight[e] for e in original], (rows, cols)), shape=w.shape)
    rewired = upper + upper.T
    report = dict(status="ok" if changed >= minimum else "unresolved_insufficient_mixing",
                  adjacency=rewired if changed >= minimum else None,
                  accepted_swaps=accepted, attempted_swaps=attempts, changed_edge_fraction=changed,
                  components_preserved=np.array_equal(sparse.csgraph.connected_components(w)[1],
                                                      sparse.csgraph.connected_components(rewired)[1]),
                  degree_preserved=np.array_equal(np.diff(w.indptr), np.diff(rewired.indptr)),
                  weight_multiset_preserved=np.array_equal(np.sort(w.data), np.sort(rewired.data)),
                  max_edge_distance_before=max(map(key, original))[0],
                  max_edge_distance_after=max(map(key, edges))[0])
    if n_bins:
        report.update(bin_counts_before=list(map(len, bins)),
                      bin_counts_after=[sum(fits(edges[i], i) for i in b) for b in bins])
    return report


def sparse_distance_constrained_rewire(adj, lon_lat, seed, *, n_bins=5, min_changed_fraction=.50,
                                       max_attempts_factor=40):
    return _sparse_switch(adj, lon_lat, seed, n_bins, min_changed_fraction, max_attempts_factor)


def component_degree_nonspatial_rewire(adj, lon_lat, seed, *, min_changed_fraction=.80,
                                       max_attempts_factor=40):
    return _sparse_switch(adj, lon_lat, seed, None, min_changed_fraction, max_attempts_factor)


def _simple_r1_graph(w, n):
    return bool(w.shape == (n, n) and w.nnz and w.has_canonical_format
                and np.isfinite(w.data).all() and (w.data > 0).all()
                and not w.diagonal().any() and not (w != w.T).nnz)


def _r1_components(w):
    """Map ordered vertex tuples (including isolates) to sorted undirected slots."""
    count, labels = sparse.csgraph.connected_components(w, directed=False)
    nodes, slots = [[] for _ in range(count)], [[] for _ in range(count)]
    for vertex, label in enumerate(labels):
        nodes[label].append(vertex)
    i, j, weights = sparse.find(sparse.triu(w, 1))
    for u, v, weight in zip(i.tolist(), j.tolist(), weights.tolist()):
        slots[labels[u]].append((u, v, weight))
    order = sorted(range(count), key=lambda c: (nodes[c][0], len(nodes[c])))
    return {tuple(nodes[c]): sorted(slots[c]) for c in order}


def _r1_diagnostics(w, rewired, points):
    """Recompute invariants and turnover from the completed CSR, independently of the switches."""
    simple = _simple_r1_graph(rewired, w.shape[0])
    before = _r1_components(w)
    after = _r1_components(rewired) if simple else {}
    components = before.keys() == after.keys()
    degrees = np.array_equal(np.diff(w.indptr), np.diff(rewired.indptr))
    weights = components and all(np.array_equal(sorted(e[2] for e in slots),
                                                 sorted(e[2] for e in after[nodes]))
                                 for nodes, slots in before.items())
    verified = simple and components and degrees and weights
    if not verified:
        raise ValueError("R1 rewiring invariant violated")

    def pairs(slots):
        return {(u, v) for u, v, _ in slots}

    changed = tree_changed = tree_edges = 0
    for nodes, slots in before.items():
        lost = len(pairs(slots) - pairs(after[nodes]))
        changed += lost
        if len(slots) == len(nodes)-1:
            tree_edges += len(slots)
            tree_changed += lost
    total = w.nnz // 2
    immutable = sum(len(slots) == 1 for slots in before.values())
    strength = np.asarray(w.sum(axis=1)).ravel()
    delta = np.abs(np.asarray(rewired.sum(axis=1)).ravel() - strength)
    upper = sorted(edge for slots in after.values() for edge in slots)
    report = dict(invariants_verified=verified, components_preserved=components,
                  degree_preserved=degrees, simple_edges_preserved=simple,
                  weight_multiset_preserved=weights, adjacency_sha256=sc.canonical_sha256(upper),
                  total_edges=total, immutable_edges=immutable, multi_edge_component_edges=total-immutable,
                  changed_edge_fraction=changed/total,
                  tree_changed_edge_fraction=tree_changed/tree_edges if tree_edges else None,
                  max_abs_strength_change=float(delta.max()), mean_abs_strength_change=float(delta.mean()),
                  l1_strength_change_ratio=float(delta.sum()/strength.sum()))
    lon, lat = np.radians(points).T
    for suffix, graph in (("before", w), ("after", rewired)):
        i, j, _ = sparse.find(sparse.triu(graph, 1))
        h = (np.sin((lat[i]-lat[j])/2)**2
             + np.cos(lat[i])*np.cos(lat[j])*np.sin((lon[i]-lon[j])/2)**2)
        km = 2 * e1.SPEC["spatial_graph"]["earth_radius_km"] * np.arcsin(np.sqrt(np.clip(h, 0, 1)))
        for name, stat in (("max", np.max), ("mean", np.mean), ("median", np.median)):
            report[f"{name}_edge_distance_{suffix}"] = float(stat(km))
    return report


def per_component_degree_rewire(adj, lon_lat, seed, *, min_changed_fraction=.80):
    """R1 uses a single seeded stream advanced over components in vertex order."""
    points = e1._lon_lat(lon_lat)
    w = sparse.csr_matrix(adj, dtype=float, copy=True)
    w.sort_indices()
    if not _simple_r1_graph(w, len(points)) or not 0 <= min_changed_fraction <= 1:
        raise ValueError("Require a positive, symmetric loop-free graph with aligned WGS84 positions")
    rng = np.random.default_rng(seed)
    attempted = accepted = 0
    endpoints, weights = [], []
    for slots in _r1_components(w).values():
        edges = [(u, v) for u, v, _ in slots]
        if len(edges) >= 2:
            graph = nx.Graph()
            graph.add_edges_from(edges)
            attempts = SPEC["directed_mechanism"]["max_attempts_factor"] * len(edges)
            attempted += attempts
            accepted += _switch_slots(graph, edges, rng, attempts)
        endpoints.extend(edges)
        weights.extend(weight for _, _, weight in slots)
    rows, cols = zip(*endpoints)
    half = sparse.csr_matrix((weights, (rows, cols)), shape=w.shape)
    rewired = half + half.T
    report = _r1_diagnostics(w, rewired, points)
    mixed = report["changed_edge_fraction"] >= min_changed_fraction
    return dict(report, status="ok" if mixed else "unresolved_insufficient_mixing",
                adjacency=rewired if mixed else None, accepted_swaps=accepted, attempted_swaps=attempted)


def _rewiring_summary(w, rewires, diagnostic):
    overlap = None
    if len(rewires) == len(SEEDS):
        edge_sets = [{(u, v) for u, v in zip(row["i"], row["j"]) if u < v} for row in rewires]
        fractions = [len(a & b)/len(a) for a, b in combinations(edge_sets, 2)]
        overlap = dict(n_pairs=len(fractions), min=min(fractions), median=float(np.median(fractions)),
                       mean=float(np.mean(fractions)), max=max(fractions))

    # A cyclic component has no fixed-degree tree analogue. Compare like tree edges only.
    degree = np.diff(w.indptr)
    expected, tree_edges, forest = 0., 0, True
    for nodes, slots in _r1_components(w).items():
        n = len(nodes)
        if len(slots) != n-1:
            forest = False
            continue
        tree_edges += len(slots)
        if n == 2:
            expected += 1.
        elif n > 2:
            d = degree[list(nodes)]
            expected += float(d @ (d-1))/(n-2)
    fraction = 1 - expected/tree_edges if tree_edges else None
    empirical = (float(np.mean([r["matched"]["tree_changed_edge_fraction"] for r in diagnostic]))
                 if tree_edges else None)
    tree = dict(all_components_are_trees=forest, tree_edges=tree_edges, expected_retained_edges=expected,
                expected_changed_fraction=fraction, empirical_mean_changed_fraction=empirical,
                empirical_minus_expected_changed_fraction=empirical-fraction if tree_edges else None)
    return dict(between_seed_overlap=overlap, prufer_tree_benchmark=tree)


def freeze_hydrologic_strata(panel_id, train, fit):
    meta = train.metadata
    assert_no_degimpact_anywhere(meta)
    support = np.asarray(fit.support, bool)
    q10, q95 = np.nanquantile(np.where(train.mask, train.y, np.nan), [.10, .95], axis=0)
    area = np.asarray(meta.get("drainage_area_km2", np.full(len(support), np.nan)), float)
    known = np.isfinite(area) & (area > 0) & support
    area_groups = {}
    if known.any():
        lo, hi = np.quantile(area[known], [.25, .75])
        area_groups = dict(large_basin_q4_area=known & (area >= hi),
                           small_basin_q1_area=known & (area <= lo))
    labels = kind = None
    if panel_id != LAMAH:
        for name in ("regulation_class", "huc2", "huc4", "huc8"):
            if meta.get(name) is not None:
                labels = np.asarray([str(v) if v is not None else "" for v in meta[name]])
                if len(labels) != len(support):
                    raise ValueError("Misaligned regulation metadata")
                if name.startswith("huc"):
                    labels = np.asarray([v[:2] for v in labels])
                    kind = "geographic_huc2_grouping_no_regulation_class"
                else:
                    kind = "regulation_class"
                break
    return dict(panel_id=panel_id, sd=fit.sd, support=support, q10=q10, q95=q95,
                area_groups=area_groups, regulation=labels, regulation_kind=kind)


def _loss(sse, sd, scale, mask):
    valid = np.isfinite(sse) & mask
    n = valid.sum(0)
    total = np.where(valid, sse, 0.).sum(0)
    use = n > 0
    if not use.any():
        return dict(cells=0, sites=0, physical=None, equal_site_standardized=None)
    return dict(cells=int(n.sum()), sites=int(use.sum()),
                physical=float(np.sqrt(total.sum()/n.sum())/scale),
                equal_site_standardized=float(np.sqrt(np.mean(total[use]/n[use]/sd[use]**2))))


def hydrologic_strata(frozen_strata, held, y_held, squared, scale):
    f = frozen_strata
    held = np.asarray(held)
    sd = np.asarray(f["sd"])[held]
    supported = np.asarray(f["support"])[held]
    idx = np.flatnonzero(supported)
    ranked = idx[np.lexsort((held[idx], -sd[idx]))]
    main = np.zeros(len(held), bool)
    main[ranked[:ceil(len(idx)*.05)]] = True

    def loss(mask):
        return _loss(squared, sd, scale, supported & mask)

    result = dict(mainstem_top5_sd=loss(main),
                  flood_days_ge_q95=loss(y_held >= np.asarray(f["q95"])[held]),
                  low_flow_days_le_q10=loss(y_held <= np.asarray(f["q10"])[held]),
                  variance_concentration=pc.variance_concentration(sd, supported))
    for name in ("large_basin_q4_area", "small_basin_q1_area"):
        area = f["area_groups"].get(name)
        result[name] = loss(np.asarray(area)[held]) if area is not None else "unavailable_no_area"
    regulation = "not_applicable_degimpact_excluded" if f["panel_id"] == LAMAH else "unavailable"
    if f["regulation"] is not None:
        groups = np.asarray(f["regulation"])[held]
        regulation = dict(kind=f["regulation_kind"],
                          groups={str(g): loss(groups == g) for g in np.unique(groups) if g})
    result["regulation_stratum"] = regulation
    return result


def _edges(w):
    i, j, weights = sparse.find(w)
    return dict(i=i, j=j, weights=weights, n=w.shape[0])


def _adjacency(edges):
    return sparse.csr_matrix((edges["weights"], (edges["i"], edges["j"])),
                             shape=(edges["n"], edges["n"]))


def _standardized(y, mu, sd):
    return np.where(np.isfinite(y), (y - mu)/sd, 0.)


def _freeze_lags(z, target_mask, sites, held, w):
    """Impute missing features at zero and fit each target on its observed days."""
    observed = target_mask[1:, held]
    target = np.where(observed, z[1:, held], 0.)
    inputs = np.where(target_mask[:, sites], z[:, sites], 0.)
    design = np.column_stack((inputs[1:], inputs[:-1]))
    penalty = .01 * np.maximum(1, observed.sum(0))

    def ridge(x, y):
        gram = x.T @ x if x.shape[1] <= len(x) else x @ x.T
        gram.flat[::len(gram)+1] += .01 * len(x)
        if x.shape[1] <= len(x):
            return linalg.solve(gram, x.T @ y, assume_a="pos")
        return x.T @ linalg.solve(gram, y, assume_a="pos")

    if observed.all():
        gain = ridge(design, target)
    else:
        gain = np.zeros((design.shape[1], len(held)))
        complete = observed.all(0)
        if complete.any():
            gain[:, complete] = ridge(design, target[:, complete])
        groups = {}
        for j in np.flatnonzero(~complete & observed.any(0)):
            groups.setdefault(observed[:, j].tobytes(), []).append(j)
        for cols in groups.values():
            obs = observed[:, cols[0]]
            gain[:, cols] = ridge(design[obs], target[np.ix_(obs, cols)])
    result = dict(gain=gain)
    # Fit the directional increment over the same fixed installed-mean forecast.
    nuisance = _observed_mean(inputs[:-1], target_mask[:-1, sites])
    residual = np.where(observed, target - nuisance, 0.)
    for name, graph in (("upstream", w), ("reversed", w.T)):
        edges = graph.tocsr()[sites][:, held]
        mass = np.asarray(edges.sum(axis=0)).ravel()
        source = edges.multiply(1/np.where(mass > 0, mass, 1.))
        previous = np.where(observed, inputs[:-1] @ source, 0.)
        slope = (previous * residual).sum(0) / ((previous**2).sum(0) + penalty)
        # Preserve source reachability even for zero fitted slopes.
        i, j, weights = sparse.find(source)
        result[name] = dict(i=i, j=j, weights=weights*slope[j], reachable=mass > 0)
    return result


def freeze_directed_mechanism(panel_id, train, fit, rotations, orders, scales):
    """Freeze D1 operands, structural controls and descriptive lag regressions."""
    if not PANELS[panel_id]["routed"]:
        return NO_ROUTING.copy()
    w, sym = map(sparse.csr_matrix, (train.W_phys_directed, train.W_phys))
    n = train.y.shape[1]
    if (w.shape != (n, n) or not w.nnz or not np.isfinite(w.data).all() or (w.data <= 0).any()
            or (w.maximum(w.T) != sym).nnz or not nx.is_directed_acyclic_graph(
                nx.from_scipy_sparse_array(w, create_using=nx.DiGraph))
            or train.metadata.get("directed_controls_eligible") is False
            or train.metadata.get("is_dag") is False):
        raise ValueError("Verified routed DAG and corresponding symmetric graph required")
    if panel_id == LAMAH:
        hierarchy = SPEC["lamah_clearance"]["routing_source"] + " NEXTDOWNID"
        if hierarchy not in train.metadata.get("graph", "") or train.metadata.get("is_dag") is not True:
            raise ValueError("Require contracted LamaH NEXTDOWNID hierarchy")
    strata = freeze_hydrologic_strata(panel_id, train, fit)
    points = np.asarray(train.coords, float)[:, ::-1]
    rewires, companion_rewires, diagnostic = [], [], []
    for seed in SEEDS:
        matched = per_component_degree_rewire(
            sym, points, seed, min_changed_fraction=SPEC["directed_mechanism"]["min_changed_fraction"])
        companion = sparse_distance_constrained_rewire(sym, points, seed, n_bins=2, min_changed_fraction=.50)
        graph = matched.pop("adjacency")
        companion_graph = companion.pop("adjacency")
        if companion["status"] == "ok":
            companion_rewires.append(_edges(companion_graph))
        companion.update(role="descriptive_only", n_bins=2, min_changed_fraction=.50)
        diagnostic.append(dict(seed=seed, matched=matched, distance_2bin_sensitivity=companion))
        if graph is not None:
            rewires.append(_edges(graph))
    mixed = len(rewires) == len(SEEDS)
    if not mixed:
        rewires.clear()
    if len(companion_rewires) != len(SEEDS):
        companion_rewires.clear()
    rewiring_summary = _rewiring_summary(sym, rewires, diagnostic)
    if len(rotations) != 3:
        raise ValueError("Require all three directed control rotations")
    z = _standardized(np.where(train.mask, train.y, np.nan), fit.mu, fit.sd)
    cells = []
    for r, ((pool, held), installed, scale) in enumerate(zip(rotations, orders, scales, strict=True)):
        pool, held = np.asarray(pool, int), np.asarray(held, int)
        if np.intersect1d(held, pool).size or len(np.unique(pool)) != len(pool):
            raise ValueError("Directed target and input rosters must be disjoint")
        for layout in ("P2_phys", "P2_std"):
            for fraction in FRACTIONS:
                b = len(pool) * round(100*fraction) // 100
                sites = np.asarray(installed[layout], int)[:b]
                if np.intersect1d(sites, pool).size != b or len(sites) != b:
                    raise ValueError("Invalid directed installation prefix")
                cells.append(dict(rotation=r, layout=layout, fraction=fraction, budget=b,
                                  sites=sites, held=held, scale=scale,
                                  lag=_freeze_lags(z, train.mask, sites, held, w)))
    return dict(panel_id=panel_id, status="ready" if mixed else NO_MIXING,
                routed=True, directed_controls_eligible=True, is_dag=True,
                routing=_edges(w), symmetric=_edges(sym), matched=rewires,
                distance_2bin_matched=companion_rewires,
                rewiring=diagnostic, rewiring_summary=rewiring_summary, mu=fit.mu, strata=strata, cells=cells,
                lw=pl.ledoit_wolf(fit.z)[1])


def _lag_scores(cell, y, z, mu, sd):
    """Compare routed lags only on target-days with observed sources in both directions."""
    lag, sites, held = cell["lag"], cell["sites"], cell["held"]
    t = np.arange(1, len(y))
    previous = t - 1
    assert_time_of_issue(previous, t)
    past = z[np.ix_(previous, sites)]
    observed = np.isfinite(y[np.ix_(previous, sites)])
    nuisance = _observed_mean(past, observed)
    truth = y[1:, held]
    common = np.isfinite(truth)

    def errors(pred):
        return np.square(np.maximum(0., pred*sd[held] + mu[held]) - truth)

    def loss(squared, mask=True):
        return _loss(squared, sd[held], cell["scale"], mask)

    squared = {"nuisance": errors(nuisance)}
    for direction in ("upstream", "reversed"):
        coeff = lag[direction]
        gain = sparse.csr_matrix((coeff["weights"], (coeff["i"], coeff["j"])),
                                 shape=(len(sites), len(held)))
        squared[direction] = errors(nuisance + past @ gain)
        gain.data.fill(1.)
        common &= (observed @ gain) > 0
    upstream, reversed_ = lag["upstream"]["reachable"], lag["reversed"]["reachable"]
    ahead = dict(time_of_issue="<= t-1", max_input_day_index=int(previous[-1]),
                 nuisance_predictor="installed_lag1_mean",
                 upstream_reachable_targets=int(upstream.sum()),
                 reversed_reachable_targets=int(reversed_.sum()),
                 common_reachable_targets=int((upstream & reversed_).sum()),
                 common_target_days=int(common.sum()),
                 upstream_lag1=loss(squared["upstream"]), reversed_lag1=loss(squared["reversed"]),
                 lag1_nuisance_only=loss(squared["nuisance"]),
                 **{name+"_on_common": loss(sse, common) for name, sse in squared.items()})
    joint = np.column_stack((z[np.ix_(t, sites)], past))
    contemporaneous = dict(time_of_issue="<= t", max_input_day_index=int(t[-1]),
                           **loss(errors(joint @ lag["gain"])))
    return dict(contemporaneous_plus_lagged=contemporaneous, one_day_ahead=ahead)


def assert_time_of_issue(max_input_day_index, target_day_index):
    if np.any(np.asarray(max_input_day_index) >= np.asarray(target_day_index)):
        raise ValueError("Input later than one-day-ahead issue day")


def _retention(values, energies, z, k):
    """Merge all modes globally and apply the fractional tie rule to each mask."""
    order = np.argsort(values)
    values = values[order]
    totals = np.einsum("...ti,...ti->...", z, z)
    scores = [e1.tied_retention(values, np.minimum(row[order] / total, 1.), k)
              if total else None
              for row, total in zip(np.atleast_2d(energies), np.atleast_1d(totals), strict=True)]
    return scores[0] if z.ndim == 2 else scores


def _chung_retention(lap, z):
    """Forward and reversed Chung diagnostics share the original 10% band."""
    n = lap.shape[0]
    k = ceil(.10*n)
    values, vectors = linalg.eigh(lap, subset_by_index=(0, min(k, n-1)))
    # A repeated cutoff can continue beyond the requested band. Include the
    # whole cluster so that its arbitrary basis orientation has no influence.
    if k < n and np.isclose(values[k], values[k-1], rtol=1e-10, atol=1e-12):
        values, vectors = linalg.eigh(lap)
    return _retention(values, np.square(z @ vectors).sum(-2), z, k)


def _symmetric_blocks(w_sym):
    lap = spectral.sparse_laplacian(w_sym)
    _, labels = sparse.csgraph.connected_components(lap, directed=False)
    indices = np.split(np.argsort(labels, kind="stable"), np.cumsum(np.bincount(labels))[:-1])
    return [(idx, lap[idx][:, idx]) for idx in indices]


def _dimensions(n, blocks):
    n_zero = sum(len(idx) > 1 for idx, _ in blocks)
    n_pos = n - n_zero
    k_pos = ceil(.10 * n_pos)
    return dict(n_zero=n_zero, n_isolated=len(blocks)-n_zero, n_pos=n_pos,
                k_pos=k_pos, k_eff=n_zero + k_pos)


def _observed_mean(z, observed):
    """Daily standardized mean, zero on days with no observations in the given set."""
    return z.sum(axis=-1, where=observed, keepdims=True) / np.maximum(1, observed.sum(-1, keepdims=True))


def _component_retention(w_sym, z, *, blocks=None, z_perp=None):
    """Share component eigenvectors across raw and spatial scores and both QC masks."""
    if blocks is None:
        blocks = _symmetric_blocks(w_sym)
    n = w_sym.shape[0]
    dims = _dimensions(n, blocks)
    values = np.empty(n)
    energies = np.empty((*z.shape[:-2], n))
    if z_perp is not None:
        spatial = np.empty_like(energies)
    for idx, lap in blocks:
        if len(idx) == 1:
            values[idx] = 1.  # The isolated site's eigenvector is [1].
            energies[..., idx] = np.square(z[..., idx]).sum(-2)
            if z_perp is not None:
                spatial[..., idx] = np.square(z_perp[..., idx]).sum(-2)
        else:
            values[idx], vectors = linalg.eigh(lap.toarray())
            energies[..., idx] = np.square(z[..., idx] @ vectors).sum(-2)
            if z_perp is not None:
                # The positive eigenvectors already project away sqrt(degree).
                positive = values[idx] > 1e-10
                spatial[..., idx[positive]] = np.square(z_perp[..., idx] @ vectors[:, positive]).sum(-2)
    raw = _retention(values, energies, z, dims["k_eff"])
    if z_perp is None:
        return raw
    order = np.argsort(values)
    order = order[values[order] > 1e-10]
    residual = np.einsum("...ti,...ti->...", z_perp, z_perp)
    scores = []
    for row, norm in zip(np.atleast_2d(spatial), np.atleast_1d(residual), strict=True):
        energy = row[order]
        total = energy.sum()
        scores.append(None if norm <= 1e-12 or total <= 1e-12 else
                      e1.tied_retention(values[order], energy / total, dims["k_pos"]))
    return raw, scores[0] if z.ndim == 2 else scores


def _fused_sym_cov(lw, w_sym, weight=.25, beta=.01, *, blocks=None):
    """Add blockwise corr((L + beta I)^-1) to the full dense LW contribution."""
    if blocks is None:
        blocks = _symmetric_blocks(w_sym)
    cov = (1 - weight) * lw
    for idx, lap in blocks:
        if len(idx) == 1:
            cov[idx, idx] += weight  # Variance 1/(1+beta) normalizes to 1.
        else:
            prior = lap + beta * sparse.eye(len(idx), format="csr")
            cov[np.ix_(idx, idx)] += weight * pl._corr(pl._inverse(prior))
    return cov


def _operators(frozen, z, z_perp):
    """Build one covariance at a time and project all masks in the same basis."""
    lw = frozen["lw"]
    w = _adjacency(frozen["routing"])
    for name, graph in (("downstream_directed", w), ("reversed_directed", w.T)):
        lap = spectral.directed_routing_laplacian(graph)
        q1 = _chung_retention(lap, z)
        yield name, pl._fused(lw, None, lap, "covariance", .25, .01), q1, None, {}
        del lap
    yield "covariance_only", lw, [None] * len(z), None, {}
    yield "common_mode_only", None, [None] * len(z), None, {}
    yield "installed_physical_mean", None, [None] * len(z), None, {}
    for i, edges in enumerate([frozen["symmetric"], *frozen["matched"]]):
        name = "symmetrized" if i == 0 else "matched_rewired"
        sym = _adjacency(edges)
        blocks = _symmetric_blocks(sym)
        raw, spatial = _component_retention(sym, z, blocks=blocks, z_perp=z_perp)
        yield name, _fused_sym_cov(lw, sym, blocks=blocks), raw, spatial, _dimensions(len(lw), blocks)


def _installed_physical_mean(installed, held_mu):
    observed = np.isfinite(installed)
    daily = _observed_mean(installed, observed)
    return np.maximum(0., np.where(observed.any(axis=1, keepdims=True), daily, held_mu))


def _operator_scores(frozen, cov, y, z, uncertainty, *, name=None):
    sd, mu = frozen["strata"]["sd"], frozen["mu"]
    rows, resampled = [], []
    for cell in frozen["cells"]:
        held, s = cell["held"], cell["sites"]
        installed, observed = z[:, s], np.isfinite(y[:, s])
        if name == "installed_physical_mean":
            pred = _installed_physical_mean(y[:, s], mu[held])
        else:
            pred = (_observed_mean(installed, observed) if cov is None
                    else conditional_predict(cov, s, installed, observed, targets=held))
            pred = np.maximum(0, pred*sd[held] + mu[held])
        squared = np.square(pred-y[:, held])
        scale = cell["scale"]
        row = {k: cell[k] for k in ("rotation", "layout", "fraction", "budget")}
        row.update(**_loss(squared, sd[held], scale, True), adequate=_adequate(np.isfinite(squared)),
                   strata=hydrologic_strata(frozen["strata"], held, y[:, held], squared, scale))
        rows.append(row)
        if uncertainty is not None:
            resampled.append(uncertainty(cell["rotation"], held, squared, sd[held], scale))
    mean, draws = {}, {}
    for j, (layout, service) in enumerate(zip(("P2_phys", "P2_std"), SERVICES)):
        idx = [i for i, row in enumerate(rows) if row["layout"] == layout]
        values = [rows[i][service] for i in idx if rows[i]["adequate"]]
        minimum = len(FRACTIONS) * SPEC["level1"]["min_scored_rotations"]
        mean[service] = float(np.mean(values)) if len(values) >= minimum else None
        if resampled:
            for key in resampled[0]:
                sample = np.stack([resampled[i][key][:, j] for i in idx])
                n = np.isfinite(sample).sum(0)
                scores = np.divide(np.nansum(sample, axis=0), n,
                                   out=np.full(len(n), np.nan), where=n >= minimum)
                draws.setdefault(key, {})[service] = scores
    return dict(nrmse=mean, cells=rows), draws


def _relative_gain(a, b):
    if a is None or b is None or not isfinite(a) or not isfinite(b) or b <= 0:
        return None
    return (b-a)/b


def _empirical_p(symmetrized_q1, rewired_q1):
    if len(rewired_q1) != 25 or any(x is None or not isfinite(x) for x in (symmetrized_q1, *rewired_q1)):
        return None
    return (1 + sum(float(x) >= symmetrized_q1 - 1e-12 for x in rewired_q1)) / 26


def _predictive_advantage(scores):
    rule = SPEC["directed_mechanism"]
    primary = scores.get("downstream_directed", {})
    minima = []
    for service in SERVICES:
        gains = [_relative_gain(primary.get(service), scores.get(m, {}).get(service))
                 for m in rule["comparators"]]
        if None in gains:
            return False
        minima.append(min(gains))
    return bool(max(minima) >= rule["min_relative_improvement"] - 1e-12
                and min(minima) >= -rule["max_other_service_worsening"] - 1e-12)


def _topology_retention(p, symmetrized_q1, rewired_q1):
    return bool(p is not None and p <= SPEC["directed_mechanism"]["max_empirical_p"]
                and symmetrized_q1 > np.mean(rewired_q1))


def directed_mechanism_passed(scores, symmetrized_q1, rewired_q1):
    p = _empirical_p(symmetrized_q1, rewired_q1)
    return _topology_retention(p, symmetrized_q1, rewired_q1) and _predictive_advantage(scores)


def _paired_uncertainty(draws):
    if not draws:
        return {}
    report = {}
    downstream = draws["downstream_directed"][0]
    for m in SPEC["directed_mechanism"]["comparators"]:
        controls = draws.get(m, [])
        report[m] = {}
        for kind in downstream:
            summary = {}
            for service in SERVICES:
                primary = downstream[kind][service]
                control = (np.mean([item[kind][service] for item in controls], axis=0)
                           if controls else np.full_like(primary, np.nan))
                difference = primary - control
                valid = np.isfinite(difference)
                d = difference[valid]
                summary[service] = dict(total=len(valid), usable=len(d), unresolved=len(valid)-len(d),
                                        downstream_lower=int((d < 0).sum()),
                                        persistent=bool(len(d) and valid.all() and (d < 0).all()),
                                        interval_95=np.quantile(d, [.025, .975]).tolist() if len(d) else None)
                if kind == "deletion":
                    summary[service]["differences"] = [float(x) if np.isfinite(x) else None
                                                        for x in difference]
            report[m][kind] = summary
    return report


def evaluate_directed_mechanism(frozen, y_list, *, uncertainty=None):
    """Evaluate operational and paired QC masks while each shared graph is resident."""
    if not frozen["routed"]:
        return {key: NO_ROUTING.copy() for key in y_list}
    if not PANELS[frozen["panel_id"]]["routed"] or not frozen["is_dag"]:
        raise ValueError("Directed evaluation requires verified routing")
    sd, mu = frozen["strata"]["sd"], frozen["mu"]
    if any(y.shape != (731, len(mu)) for y in y_list.values()):
        raise ValueError("Expected aligned two-year daily observations")
    z = np.stack([_standardized(y, mu, sd) for y in y_list.values()])
    obs_sup = np.stack([np.isfinite(y) for y in y_list.values()]) & frozen["strata"]["support"]
    z[~obs_sup] = 0.
    # Only topology uses the full cross-section. Predictions use installed observations.
    z_perp = np.where(obs_sup, z - _observed_mean(z, obs_sup), 0.)
    reports = {key: dict(rows={}, matched=[], draws={}, q1_2bin=[]) for key in y_list}
    for name, cov, retention, spatial, dimensions in _operators(frozen, z, z_perp):
        for i, (key, y) in enumerate(y_list.items()):
            report = reports[key]
            result, draws = _operator_scores(frozen, cov, y, z[i], uncertainty, name=name)
            result.update(Q1=retention[i], **dimensions)
            if spatial is not None:
                result.update(Q1_raw=retention[i], Q1_spatial_nontrivial=spatial[i])
            if name == "matched_rewired":
                matched = report["matched"]
                matched.append(dict(seed=SEEDS[len(matched)], **result))
            else:
                report["rows"][name] = result
            if draws:
                report["draws"].setdefault(name, []).append(draws)
        del cov
    # Reuse each companion eigensystem across masks without fitting a predictive prior.
    companions = frozen.get("distance_2bin_matched", [])
    if len(companions) == len(SEEDS):
        for edges in companions:
            _, spatial = _component_retention(_adjacency(edges), z, z_perp=z_perp)
            for report, value in zip(reports.values(), spatial, strict=True):
                report["q1_2bin"].append(value)
    return {key: _directed_report(frozen, y, z[i], **reports[key])
            for i, (key, y) in enumerate(y_list.items())}


def _directed_report(frozen, y, z, rows, matched, draws, q1_2bin=()):
    sd, mu = frozen["strata"]["sd"], frozen["mu"]
    symmetric = rows["symmetrized"]
    q1 = symmetric["Q1_spatial_nontrivial"]
    null = [r["Q1_spatial_nontrivial"] for r in matched]
    scores = {m: row["nrmse"] for m, row in rows.items()}
    minimum = SPEC["directed_mechanism"]["min_changed_fraction"]
    mixed = (len(matched) == len(frozen["rewiring"]) == 25
             and [x["seed"] for x in frozen["rewiring"]] == list(SEEDS)
             and all(x["matched"].get("invariants_verified") is True
                     and x["matched"]["changed_edge_fraction"] >= minimum for x in frozen["rewiring"]))
    if mixed:
        means = {}
        for service in SERVICES:
            values = [row["nrmse"][service] for row in matched]
            means[service] = float(np.mean(values)) if None not in values else None
        scores["matched_rewired"] = means
    status = "scored" if mixed else NO_MIXING
    p = _empirical_p(q1, null) if mixed else None
    verdict = _endpoint_fields(_topology_retention(p, q1, null), _predictive_advantage(scores))
    if mixed and (p is None or any(None in m.values() for m in scores.values())):
        status = "insufficient_support"
    if len(q1_2bin) != len(SEEDS):
        q1_2bin = []
    sensitivity = dict(
        role="descriptive_only", status="scored" if q1_2bin else "unresolved_insufficient_mixing",
        Q1_spatial_nontrivial=list(q1_2bin),
        mean_Q1_spatial_nontrivial=float(np.mean(q1_2bin)) if q1_2bin and None not in q1_2bin else None,
        Q1_topology_empirical_p=_empirical_p(q1, q1_2bin))
    lags = [dict(rotation=cell["rotation"], layout=cell["layout"], fraction=cell["fraction"],
                 budget=cell["budget"], **_lag_scores(cell, y, z, mu, sd))
            for cell in frozen["cells"]]
    return dict(status=status, routed=True, directed_controls_eligible=True, is_dag=True,
                rewiring=frozen["rewiring"], rewiring_summary=frozen["rewiring_summary"],
                distance_2bin_sensitivity=sensitivity,
                nrmse=scores, controls=rows, matched_rewired=matched,
                Q1_topology_empirical_p=p, symmetrized_Q1=symmetric["Q1_raw"],
                symmetrized_Q1_spatial_nontrivial=q1, matched_rewired_Q1_spatial_nontrivial=null,
                n_pos=symmetric["n_pos"], k_pos=symmetric["k_pos"],
                n_zero=symmetric["n_zero"], n_isolated=symmetric["n_isolated"], k_eff=symmetric["k_eff"],
                Q1_downstream_chung=rows["downstream_directed"]["Q1"],
                Q1_reversed_chung=rows["reversed_directed"]["Q1"], instantaneous_lag_days=0,
                lag_analysis=dict(role="descriptive_only", causal_propagation="not_identified",
                                  historical_held_target_used=False, lag_days=1,
                                  first_target_day_index=1, last_target_day_index=730, cells=lags),
                uncertainty=_paired_uncertainty(draws), **verdict)
