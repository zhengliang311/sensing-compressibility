"""Offline daily-flow stages. Training creates all forecasts. Evaluation only applies them."""
from contextlib import suppress
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import os
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from scipy import sparse
from scipy.special import logsumexp, xlogy

from . import phase2a as a, phase2c_controls as pc, placement as pl, scaling_protocol as sc
from . import phase2d_tier2_hydrology_spec as spec
from . import phase2d_tier2_hydrology_harness as hydro
from . import phase2d_tier2_hydrology_custody as custody
from .decoders import conditional_predict
from .phase2d_adapter import FrozenStage3BAdapter, STAGE3B_FREEZE_SHA256, discrete_central_interval
from .phase2d_e1_harness import _interval_score, _interval_summary
from .phase2d_registry import _moment
from .phase2d_tier2_hydrology_spec import STAGE3B_ARCHIVE_SHA256
from .receipts import digest as _digest, verify as _verify

ROOT = Path(__file__).resolve().parents[2]
SERVICES = sc._SERVICES
NULLS = ("null_const_frac", "null_size_only_hazard_matched_reg")
MODELS = ("path_a", *NULLS, "level2_prior")
METRICS = ("joint_log_loss", "event_log_loss", "conditional_budget_contribution", "brier")
REPLICATES = 1000


def level2_prior(capacity, eps_ratio):
    """Evaluate the registered descriptive prior on this panel's positive integer grid."""
    grid = sc.canonical_budget_grid(capacity)["effective_budgets"]
    median = capacity * spec.SPEC["level2_prior"]["median_fraction"][str(eps_ratio)]
    survival = 1 / (1 + np.asarray(grid) / median)
    logs = np.log(np.r_[-np.diff(np.r_[1, survival]), survival[-1]])
    return dict(log_probabilities=logs, central_90_interval=discrete_central_interval(logs, grid))


def synchronized_block_draws(panel_id):
    """A single RNG stream per calendar. Only the last sampled block in a year is truncated."""
    rng = np.random.default_rng(20261231)
    years = np.array([day[:4] for day in spec.calendar(panel_id)])
    draws = []
    for year in np.unique(years):
        days = np.flatnonzero(years == year)
        starts = rng.integers(len(days) - 29, size=(REPLICATES, (len(days) + 29) // 30))
        indices = (starts[..., None] + np.arange(30)).reshape(REPLICATES, -1)
        draws.append(days[indices[:, :len(days)]])
    return np.column_stack(draws)


def basin_groups(panel_id, train):
    if panel_id == "hubeau_L1_q":
        return [f"{lat},{lon}" for lat, lon in np.floor(train.coords / 2).astype(int)]
    if panel_id == "usgs_conus_L2_q":
        groups = train.metadata.get("huc2", [])
        if len(groups) != len(train.site_ids) or any(
                not isinstance(g, str) or len(g) != 2 or not "01" <= g <= "18" or not g.isdecimal()
                for g in groups):
            raise ValueError("CONUS requires aligned DEV HUC-2 codes")
        return groups
    huc = train.metadata.get("huc8")
    if huc and all(isinstance(g, str) and len(g) == 8 and g.isdecimal() for g in huc):
        return [g[:4] for g in huc]
    return sparse.csgraph.connected_components(train.W_phys, directed=False)[1].astype(str).tolist()


class PairedUncertainty:
    """Reweight fixed day-by-site squared errors. Row 0 is the unperturbed window."""

    def __init__(self, panel_id, groups, rotations):
        self.groups = np.asarray(groups)
        self.labels = sorted(set(self.groups[np.concatenate([h for _, h in rotations])].tolist()))
        self.keep = [np.not_equal.outer(self.labels, self.groups[h]) for _, h in rotations]
        indices = synchronized_block_draws(panel_id)
        # Two nonzeros per contiguous run, acting on cumulative sums of errors or masks.
        rows, cols = np.nonzero(np.diff(indices, axis=1) != 1)
        starts = np.r_[indices[:, 0], indices[rows, cols+1]]
        ends = np.r_[indices[:, -1], indices[rows, cols]] + 1
        row = np.r_[np.arange(REPLICATES), rows]
        self.sums = sparse.csr_matrix((np.repeat([1., -1.], len(row)),
                                      (np.tile(row, 2), np.r_[ends, starts])),
                                     shape=(REPLICATES, 732))

    def totals(self, rotation, values):
        prefix = np.zeros((732, values.shape[1]))
        np.cumsum(values, axis=0, dtype=float, out=prefix[1:])
        return np.vstack((prefix[-1], self.sums @ prefix, self.keep[rotation] * prefix[-1]))

    def support(self, rotation, mask):
        counts = self.totals(rotation, mask)
        nominal = np.r_[np.full(1 + REPLICATES, mask.shape[1]), self.keep[rotation].sum(1)]
        ok = (nominal > 0) & ((counts >= 366).sum(1) * 10 >= 9 * nominal)
        return counts, ok

    def rmse(self, rotation, squared, sd, support):
        counts, ok = support
        sse = self.totals(rotation, np.nan_to_num(squared, nan=0.))
        site_mse = np.divide(sse, counts, out=np.zeros_like(sse), where=counts > 0)
        result = np.full((len(ok), 2), np.nan)
        result[ok, 0] = sse[ok].sum(1) / counts[ok].sum(1)
        result[ok, 1] = (site_mse[ok] / np.square(sd)).sum(1) / (counts[ok] > 0).sum(1)
        return np.sqrt(np.maximum(result, 0.))

    def __call__(self, rotation, held, squared, sd, scale):
        support = self.support(rotation, np.isfinite(squared))
        losses = self.rmse(rotation, squared, sd, support) / [scale, 1.]
        return dict(bootstrap=losses[1:1+REPLICATES], deletion=losses[1+REPLICATES:])


def _comparisons(scores):
    """Scores end in (model, metric). The design prior has no vote."""
    delta = scores[..., :1, :] - scores[..., 1:3, :]
    return ((delta[..., 0] < 0) & (delta[..., 3] <= 1e-12)).all(axis=-1)


def _loss_table(scores):
    def record(values):
        return {k: float(v) if np.isfinite(v) else None for k, v in zip(METRICS, values)}
    return dict(losses={m: record(scores[i]) for i, m in enumerate(MODELS)},
                path_a_minus_null={m: record(scores[0] - scores[i]) for i, m in enumerate(NULLS, 1)})


def _bootstrap_summary(draws):
    valid = draws[np.isfinite(draws).all(axis=(1, 2))]
    def interval(values):
        return dict(zip(METRICS, np.percentile(values, [5, 95], axis=0).T.tolist())) if len(valid) else None
    return dict(replicates=REPLICATES, usable=len(valid), unresolved=REPLICATES-len(valid),
                percentiles=[5, 95], intervals={m: interval(valid[:, i]) for i, m in enumerate(MODELS)},
                path_a_minus_null={m: interval(valid[:, 0]-valid[:, i]) for i, m in enumerate(NULLS, 1)})


def _losses(prediction, index, hit):
    logs = np.asarray(prediction["log_probabilities"])
    # Work in log space even for an effectively certain no-hit or hit.
    joint = -logs[index]
    event = -np.where(hit, logsumexp(logs[:-1]), logs[-1])
    return np.stack((joint, event, joint-event, (-np.expm1(logs[-1])-hit)**2), axis=-1)


def _average(loss, n):
    return np.divide(loss, n[:, None, None], out=np.full_like(loss, np.nan), where=n[:, None, None] > 0)


def _level1_panel(panel_id, predictions, curves, labels):
    """curves[rotation, placement] has axes replicate, zero-inclusive budget, service."""
    expected = set(product(range(3), sc._PLACEMENTS, SERVICES, sc._EPS_RATIOS))
    n = 1 + REPLICATES + len(labels)
    count = np.zeros((2, n), int)
    loss = np.zeros((2, n, len(MODELS), len(METRICS)))
    by_cell = {key: np.zeros(n, int) for key in product(sc._PLACEMENTS, SERVICES, sc._EPS_RATIOS)}
    rows, intervals = [], {m: [] for m in MODELS}
    for p in predictions:
        r, placement, metric, ratio = (p[k] for k in ("rotation", "placement", "metric", "eps_ratio"))
        identity = (r, placement, metric, ratio)
        grid = sc.canonical_budget_grid(p["n_candidates"])["effective_budgets"]
        if (identity not in expected or p["panel_id"] != panel_id or p["budgets"] != [0, *grid]
                or p["effective_budgets"] != grid or p["eps_abs"] != p["baseline_scale"] * ratio):
            raise ValueError("Inconsistent Level-1 design")
        expected.remove(identity)
        service = SERVICES.index(metric)
        errors = curves[r, placement][:, :, service]
        valid = np.isfinite(errors).all(axis=1)
        zero = errors[:, 0] <= p["eps_abs"]
        scored = valid & ~zero
        passed = errors[:, 1:] <= p["eps_abs"]
        hit = passed.any(axis=1)
        index = np.where(hit, passed.argmax(axis=1), -1)
        by_cell[identity[1:]] += scored
        count[service] += scored
        forecasts = dict(p["models"], level2_prior=level2_prior(p["n_candidates"], ratio))
        observed = grid[index[0]] if scored[0] and hit[0] else None
        status = ("insufficient_support" if not valid[0] else "zero_anchor_hit" if zero[0] else
                  "positive_hit" if hit[0] else "no_hit")
        row = dict(rotation=r, placement=placement, service=metric, eps_ratio=ratio,
                   eps_abs=p["eps_abs"], status=status, first_hit_budget=0 if zero[0] else observed,
                   unseen_hazard_steps=p["unseen_hazard_steps"], forecasts={})
        for i, model in enumerate(MODELS):
            f = forecasts[model]
            losses = _losses(f, index, hit)
            loss[service, scored, i] += losses[scored]
            interval = f["central_90_interval"]
            if scored[0]:
                intervals[model].append(_interval_score(interval, observed))
            row["forecasts"][model] = dict(central_90_interval=interval,
                                           no_hit_probability=float(np.exp(f["log_probabilities"][-1])),
                                           losses=dict(zip(METRICS, losses[0].tolist())) if scored[0] else None)
        rows.append(row)
    if expected:
        raise ValueError("Incomplete 36-target design")
    adequate = np.minimum.reduce(list(by_cell.values())) >= 2
    means = _average(loss.sum(0), count.sum(0))
    service_means = [_average(loss[i], count[i])[0] for i in range(2)]
    passed = adequate & _comparisons(means)
    context = {k: spec.PANELS[panel_id][k] for k in
               ("entry_id", "parent_group", "analysis_role", "lead_gap_years_from_train_end", "stage3b_familiarity")}
    table = dict(**context, nominal=len(rows), scored=int(count[:, 0].sum()), adequate=bool(adequate[0]),
                 passed=bool(passed[0]), targets=rows,
                 services={s: dict(scored=int(count[i, 0]), **_loss_table(service_means[i]))
                           for i, s in enumerate(SERVICES)},
                 intervals={m: _interval_summary(x) for m, x in intervals.items()}, **_loss_table(means[0]))
    for status, key in (("zero_anchor_hit", "zero_anchor_hits"), ("positive_hit", "positive_hits"),
                        ("no_hit", "censored"), ("insufficient_support", "unscorable")):
        table[key] = sum(row["status"] == status for row in rows)
    means[~adequate] = np.nan
    table["bootstrap"] = _bootstrap_summary(means[1:1+REPLICATES])
    table["spatial_deletions"] = [
        dict(group=g, usable=bool(adequate[i]), passed=bool(passed[i]), **_loss_table(means[i]))
        for i, g in enumerate(labels, 1+REPLICATES)]
    table["persistent_across_effective_deletions"] = bool(labels and passed[1+REPLICATES:].all())
    return table, means, np.array(service_means)


def evaluate_level1_scaling_transfer(results):
    """Macro weights are exactly 1/2 on each primary parent even with unequal scorable counts."""
    us, fr = spec.PRIMARY
    primary = {pid: results[pid][0] for pid in (us, fr)}
    macro = (results[us][1][:1+REPLICATES] + results[fr][1][:1+REPLICATES]) / 2
    services = (results[us][2] + results[fr][2]) / 2
    nominal = sum(t["nominal"] for t in primary.values())
    adequate = all(t["adequate"] for t in primary.values())
    # Preserve descriptive losses even when a support gate fails.
    def point(pid):
        table = primary[pid]["losses"]
        return np.array([[table[m][k] for k in METRICS] for m in MODELS], float)
    point_macro = (point(us) + point(fr)) / 2
    spatial = []
    for pid, other in ((us, fr), (fr, us)):
        for i, row in enumerate(primary[pid]["spatial_deletions"], 1+REPLICATES):
            values = (results[pid][1][i] + results[other][1][0]) / 2
            spatial.append(dict(panel_id=pid, group=row["group"], usable=bool(np.isfinite(values).all()),
                                passed=bool(_comparisons(values)), **_loss_table(values)))
    equal = dict(nominal=nominal, scored=sum(t["scored"] for t in primary.values()),
                 services={s: _loss_table(services[i]) for i, s in enumerate(SERVICES)},
                 bootstrap=_bootstrap_summary(macro[1:]), spatial_deletions=spatial,
                 persistent_across_effective_deletions=bool(spatial and all(x["passed"] for x in spatial)),
                 **_loss_table(point_macro))
    return dict(nominal=nominal, primary=primary, adequate=adequate, equal_parent=equal,
                passed=adequate and bool(_comparisons(point_macro)),
                replicated_both_parents=all(t["passed"] for t in primary.values()),
                nested_sensitivity={p: t[0] for p, t in results.items()
                                    if spec.PANELS[p]["analysis_role"] == "nested_sensitivity"},
                conditional_secondary={p: t[0] for p, t in results.items() if p == spec.LAMAH})


def _archive_arrays(directory, panel_id, state):
    """Keep large decoder arrays binary. The external manifest commits their exact archive bytes."""
    arrays = {}

    def pack(node):
        if isinstance(node, np.ndarray):
            key = f"array_{len(arrays)}"
            arrays[key] = node
            return {"npz_array": key}
        if isinstance(node, dict):
            return {k: pack(v) for k, v in node.items()}
        if isinstance(node, (tuple, list)):
            return [pack(v) for v in node]
        return node

    record = pack(state)
    path = directory / f"{panel_id}.npz"
    with path.open("xb") as handle:
        np.savez(handle, allow_pickle=False, **arrays)
        handle.flush()
        os.fsync(handle.fileno())
    path.chmod(0o444)
    return dict(record, arrays_sha256=_digest(path))


def _restore_arrays(directory, panel_id, record):
    with np.load(directory / f"{panel_id}.npz", allow_pickle=False) as arrays:
        def unpack(node):
            if isinstance(node, dict):
                if set(node) == {"npz_array"}:
                    return arrays[node["npz_array"]]
                return {k: unpack(v) for k, v in node.items()}
            if isinstance(node, list):
                return [unpack(v) for v in node]
            return node
        return unpack(record)


def _training_input(directory, panel_id, entry, *, huc2_map, alias_pairs):
    """Load only the two registered DEV members. Check dates before reading the flow matrix."""
    with np.load(directory / panel_id / "meta.npz", allow_pickle=False) as meta, \
            np.load(directory / panel_id / "train.npz", allow_pickle=False) as data:
        spec.assert_no_degimpact_anywhere([meta.files, data.files])
        expected = np.asarray(spec.calendar(panel_id, role="freeze"), dtype="datetime64[ns]")
        if not np.array_equal(data["dates_train_ns"], expected.view(np.int64)):
            raise ValueError("Training dates differ from the authorized DEV calendar")
        for name in meta.files:
            spec.assert_no_degimpact_anywhere(meta[name])
        metadata = spec.loads_strict_json(meta["metadata_json"].item())
        ids = meta["site_ids"].astype(str)
        spec.assert_no_degimpact_anywhere([metadata, ids.tolist()])
        if (meta["domain"].item() != "hydrology" or meta["unit"].item() != "m^3/s"
                or not meta["nonnegative"].item() or len(set(ids)) != len(ids)
                or ids.tolist() != entry["station_ids"]):
            raise ValueError("DEV units, domain or roster mismatch")
        if panel_id == spec.LAMAH and len(ids) != 874:
            raise ValueError("LamaH roster differs from the 874 retained DEV gauges")
        if panel_id == spec.PRIMARY[0]:
            find = spec._physical_id("usgs", alias_pairs)
            metadata["huc2"] = [huc2_map[find(site)] for site in ids]
        if "regulation_class" in entry and panel_id != spec.LAMAH:
            metadata["regulation_class"] = entry["regulation_class"]

        def graph(prefix):
            return sparse.csr_matrix(tuple(meta[prefix + "_" + key] for key in ("data", "indices", "indptr")),
                                     shape=tuple(meta[prefix + "_shape"]))

        directed, sym = graph("W_phys_directed"), graph("W_phys_sym")
        if (directed.shape != (len(ids), len(ids)) or bool(directed.nnz) != spec.PANELS[panel_id]["routed"]
                or (sym != directed.maximum(directed.T)).nnz):
            raise ValueError("DEV routing mismatch")
        coords = meta["coords"]
        y, mask = data["Y_train_raw"], data["mask_train"]
        if (y.shape != (len(expected), len(ids)) or not np.array_equal(np.isfinite(y), mask)
                or (y[mask] < 0).any() or coords.shape != (len(ids), 2) or not np.isfinite(coords).all()):
            raise ValueError("Inconsistent training matrix, coordinates or mask")
        return SimpleNamespace(y=y, mask=mask, nonnegative=True, domain="hydrology", unit="m^3/s",
                               W_phys=sym, W_phys_directed=directed, coords=coords, metadata=metadata,
                               site_ids=ids)


def _freeze_panel(panel_id, train, adapter):
    panel = spec.PANELS[panel_id]
    spec.assert_no_degimpact_anywhere(train.metadata)
    pairs = pl.sentinel_rotations(train.site_ids, train.W_phys, train.coords, stratify_all=True)
    stops, _ = pc.calendar_plan(len(train.y))
    selection = a.select_models(train, pairs[0][0], stops, sparse_graph_layers=True)
    fit = a._prefix(train, len(train.y))
    if not fit.support.all():
        raise ValueError("DEV roster no longer matches training support")
    lap = a._selected_laplacian(fit.z, train.W_phys, selection)
    fit.cov = pl.fit_covariance(fit.z, lap, selection["decoder_covariance"])
    fit.decoder = fit.cov.std
    fit.placement = pl.fit_covariance(fit.z, lap, selection["placement_covariance"]).std
    # Nonzero eigenvalues agree on the smaller Gram matrix.
    gram = fit.z @ fit.z.T if len(fit.z) < fit.z.shape[1] else fit.z.T @ fit.z
    energy = np.linalg.eigvalsh(gram).clip(min=0) / np.trace(gram)
    fit.basis = SimpleNamespace(metrics=dict(d_eff=float(np.exp(-xlogy(energy, energy).sum()))))
    rotations = []
    for r, (pool, held) in enumerate(pairs):
        grid = sc.canonical_budget_grid(len(pool))
        cap = grid["max_budget_cap"]
        p2 = pc.alpha_objective_sweep(fit.placement, fit.sd, fit.support, pool, cap, alphas=(0., 1.))
        orders = dict(P2_phys=p2[1.], P2_std=p2[0.], MI=pl.mi_greedy(fit.placement, pool, cap),
                      random=np.random.default_rng(20261223 + r).permutation(pool)[:cap])
        rotations.append(dict(orders=orders, pool=pool, held=held, scaling_grid=grid))
    descriptors = pc.scaling_descriptors(
        train, fit, pairs, rotations, dict(panel_id=panel_id, provider=panel["provider"],
                                         parent_group=panel["parent_group"], domain="hydrology",
                                         variable="daily_mean_discharge", window_start=panel["eval"][0],
                                         window_end=panel["eval"][1]))
    spec.assert_no_degimpact_anywhere([selection, descriptors])
    forecasts = adapter.predict_level1_transfer(sc.expand_descriptor_targets(descriptors))
    orders = [r["orders"] for r in rotations]
    scales = [d["baseline_scale"] for d in descriptors]
    policies = hydro.calibrate_tier2_g3(panel_id, train, selection, fit, pairs, orders, scales)
    mechanism = hydro.freeze_directed_mechanism(panel_id, train, fit, pairs, orders, scales)
    state = dict(panel_id=panel_id, station_ids=train.site_ids.tolist(), mu=fit.mu, sd=fit.sd,
                 support=fit.support, decoder=fit.decoder, selection=selection, rotations=rotations,
                 scales=scales, level1=forecasts, g3=policies, directed=mechanism,
                 strata=None if panel["routed"] else hydro.freeze_hydrologic_strata(panel_id, train, fit),
                 basin_groups=basin_groups(panel_id, train))
    spec.assert_no_degimpact_anywhere(state)
    return state


def _squared(state, y, held, sites):
    data = y[:, sites]
    z = (data - state["mu"][sites]) / state["sd"][sites]
    prediction = conditional_predict(state["decoder"], sites, z, np.isfinite(data), targets=held)
    prediction *= state["sd"][held]
    prediction += state["mu"][held]
    np.maximum(prediction, 0., out=prediction)
    return np.square(prediction - y[:, held])


def _score_panel(state, y, paired):
    panel_id = state["panel_id"]
    rotations = [(row["pool"], row["held"]) for row in state["rotations"]]
    availability = spec.availability_report(panel_id, np.isfinite(y), rotations)
    frozen_strata = state["directed"].get("strata", state["strata"])
    curves, g3, strata = {}, [], []
    for r, (pool, held) in enumerate(rotations):
        support = paired.support(r, np.isfinite(y[:, held]))
        grid = sc.canonical_budget_grid(len(pool))["effective_budgets"]
        orders = state["rotations"][r]["orders"]
        sse = {}
        zero = _squared(state, y, held, pool[:0])
        baseline = paired.rmse(r, zero, state["sd"][held], support)
        for name, order in orders.items():
            # Shared G3 and transfer placements use the exact same realized curves.
            residuals = [_squared(state, y, held, order[:b]) for b in grid]
            if name in a.LAYOUTS:
                sse[name] = residuals
            if name in sc._PLACEMENTS:
                values = [baseline] + [paired.rmse(r, x, state["sd"][held], support) for x in residuals]
                curves[r, name] = np.stack(values, axis=1)
            if name == "P2_phys":
                b = len(pool) // 10
                view = hydro.hydrologic_strata(frozen_strata, held, y[:, held],
                                               residuals[grid.index(b)], state["scales"][r])
                strata.append(dict(rotation=r, placement=name, budget=b, estimates=view))
        g3.append(hydro.evaluate_tier2_g3_decision_sufficiency(state["g3"][r], sse))
        del sse, residuals
    transfer = _level1_panel(panel_id, state["level1"]["predictions"], curves, paired.labels)
    realized = []
    for (r, name), values in curves.items():
        grid = state["rotations"][r]["scaling_grid"]["effective_budgets"]
        realized.append(dict(rotation=r, placement=name, budgets=[0, *grid],
                             errors={s: values[0, :, i].tolist() if np.isfinite(values[0, :, i]).all() else None
                                     for i, s in enumerate(SERVICES)}))
    transfer[0].update(availability=availability, strata=strata, realized_curves=realized)
    return transfer, g3


def _verify_nested_observations(frozen, observations):
    if set(observations) != set(frozen["panels"]):
        raise ValueError("All frozen parents must be present before scoring")
    us = {pid: (panel["station_ids"], observations[pid])
          for pid, panel in frozen["panels"].items() if pid in spec.USGS}
    return spec.verify_usgs_nested_consistency(us, alias_pairs=frozen["alias_pairs"])


def _score(frozen, directory, observations):
    overlap = _verify_nested_observations(frozen, observations)
    transfers, decisions, directed, diagnostics, sensitivities = {}, {}, {}, {}, {}
    for pid, panel in frozen["panels"].items():
        state = _restore_arrays(directory, pid, panel)
        obs = observations[pid]
        diagnostics[pid] = obs["diagnostics"]
        rotations = [(row["pool"], row["held"]) for row in state["rotations"]]
        paired = PairedUncertainty(pid, state["basin_groups"], rotations)
        signals = {"operational": obs["y"]}
        if not np.array_equal(obs["mask"], obs["clean_mask"]):
            signals["clean"] = np.where(obs["clean_mask"], obs["y"], np.nan)
        scores = {name: _score_panel(state, y, paired) for name, y in signals.items()}
        reports = hydro.evaluate_directed_mechanism(state["directed"], y_list=signals, uncertainty=paired)
        for report in reports.values():
            if report["routed"]:
                report["deletion_groups"] = paired.labels
        transfers[pid], decisions[pid] = scores["operational"]
        directed[pid] = reports["operational"]
        qc = "clean" if "clean" in signals else "operational"
        provider = spec.PANELS[pid]["provider"]
        contract = spec.SPEC["input_contract"][provider]
        sensitivities[pid] = dict(mask=contract["clean_mask"], level1=scores[qc][0][0], g3=scores[qc][1],
                                  directed_mechanism=reports[qc])
        if pid == spec.LAMAH:
            sensitivities[pid].update(operational_variant="lamah_ce_L0_q_aspub",
                                      paired_variant="lamah_ce_L0_q_qc_strict")
        del state
    primary = [decisions[pid][0] for pid in spec.PRIMARY]
    supported = all(transfers[p][0]["availability"]["adequate"] and decisions[p][0]["adequate"]
                    for p in spec.PRIMARY)
    passed = supported and all(d["passed"] for d in primary)
    gains = {}
    for comparator in hydro.COMPARATORS:
        values = [d.get("success_gains", {}).get(comparator) for d in primary]
        gains[comparator] = None if None in values else sum(values) / 2
    status = ("infeasible_comparator" if any(d["status"] == "infeasible_comparator" for d in primary)
              else "insufficient_support" if not supported or any(d["status"] == "insufficient_support" for d in primary)
              else "passed" if passed else "failed")
    conus = directed[spec.PRIMARY[0]]
    verdict = {field: conus[field] for field in hydro._endpoint_fields()}
    return dict(level1=evaluate_level1_scaling_transfer(transfers),
                g3=dict(passed=passed, status=status, success_gains=gains, primary_rotation=0, panels=decisions),
                directed_mechanism=dict(verdict, status=conus["status"], panels=directed),
                conditional_exposure=dict(panel_id=spec.LAMAH, deciding_vote=False,
                                          status=frozen["excluded"].get(spec.LAMAH, "included")),
                paired_qc=sensitivities, diagnostics=diagnostics, usgs_nested_overlap=overlap,
                excluded=frozen["excluded"], all_frozen_parents_present=True)


def _stage(job, stage_dir, grant, frozen=None, acquisition=None):
    """Require one roster-only grant covering the entire branch before reading any payload."""
    freeze = job.role == "freeze"
    members = ("meta.npz", "train.npz") if freeze else ("observations.jsonl",)
    expected = [f"{pid}/{name}" for pid in grant["allowed_panels"] for name in members]
    if freeze:
        expected.append("stage3b.json")
    isolation = custody.verify_stage_isolation(stage_dir, expected, inputs_manifest=job.inputs_manifest)
    isolation.update(role=job.role, can_read_outcomes=not freeze)
    raw = job.inputs_manifest.read_bytes()
    if sha256(raw).hexdigest() != job.inputs_ref:
        raise ValueError("Changed stage input manifest")
    manifest = spec.loads_strict_json(raw)
    panels = manifest["panels"]
    if (manifest["role"] != job.role or manifest["release_id"] != spec.TIER2_RELEASE_ID
            or set(panels) != set(grant["allowed_panels"])):
        raise ValueError("Unregistered stage inputs")
    # Only the projection receipt can name the removed fields, never their values.
    if freeze and spec.LAMAH in panels:
        receipt = panels[spec.LAMAH].get("lamah_redaction_receipt")
        if not isinstance(receipt, dict) or "removed_keys" not in receipt:
            raise ValueError("Missing LamaH redaction receipt")
        removed = receipt.pop("removed_keys")
        spec.assert_no_degimpact_anywhere(manifest)
        receipt["removed_keys"] = removed
    else:
        spec.assert_no_degimpact_anywhere(manifest)
    if not freeze:
        snapshots = manifest.get("snapshot_utc_by_provider")
        spec.verify_provider_snapshots(snapshots, panels)
        custody._expect(acquisition, snapshot_utc_by_provider=snapshots)
    dev = spec.dev_commitments(ROOT) if freeze else None
    huc2_map = None
    for pid, entry in panels.items():
        contract = spec.PANELS[pid]
        roster = entry["station_ids"]
        if (entry["product_version"] != contract["product_version"]
                or entry["dates"] != contract["dev_train" if freeze else "eval"]
                or set(entry["sha256"]) != set(members)):
            raise ValueError("Source, date or member mismatch")
        if freeze:
            anchored = dict(entry["sha256"])
            if pid == spec.PRIMARY[0]:
                huc2_map = spec.huc2_crosswalk(entry, manifest.get("alias_pairs", []))
            if pid == spec.LAMAH:
                receipt = entry["lamah_redaction_receipt"]
                custody._expect(receipt, redacted_meta_sha256=anchored["meta.npz"])
                spec.verify_lamah_meta_projection(stage_dir / pid / "meta.npz", receipt, dev[pid]["meta.npz"])
                anchored["meta.npz"] = receipt["original_meta_sha256"]
            if anchored != dev[pid]:
                raise ValueError("DEV source differs from authorized receipts")
        else:
            if roster != frozen["panels"][pid]["station_ids"] or set(entry["site_status"]) != set(roster):
                raise ValueError("Evaluation must account for every frozen gauge and no others")
            if entry.get("snapshot_utc", snapshots[contract["provider"]]) != snapshots[contract["provider"]]:
                raise ValueError("Panel snapshot differs from provider snapshot")
            status = spec._site_outcomes(entry["site_status"], dict.fromkeys(roster))
            custody._expect(acquisition["panels"][pid], dates=entry["dates"],
                            observations_sha256=entry["sha256"]["observations.jsonl"],
                            transfer_failure_count=status["transfer_failure_count"],
                            genuine_absence_fraction=status["genuine_absence_fraction"])
        spec.authorize_panel(pid, job.role, roster, entry["sha256"][members[-1]],
                             allow_conditional=grant["allow_conditional_panels"])
    for pid, entry in panels.items():
        for name, expected_sha in entry["sha256"].items():
            if freeze and pid == spec.LAMAH and name == "meta.npz":
                continue  # Already checked against the projection receipt.
            if _digest(stage_dir / pid / name) != expected_sha:
                raise ValueError(f"transfer_failure: {pid}/{name} checksum error")
    return manifest, isolation, huc2_map


def _replay_attempt(journal, job):
    """Only a verified, current reservation can authorize cleanup after an exception."""
    attempts = journal.snapshot()["attempts"]
    if not attempts or attempts[-1]["attempt_id"] != job.attempt_id or attempts[-1]["role"] != job.role:
        raise ValueError("Ambiguous journal replay for current attempt")
    return attempts[-1]


def run_freeze_stage(job, *, stage_dir):
    commitments, grant, evidence = job.verify("freeze", stage_dir=stage_dir)
    journal = custody.Tier2ReleaseJournal(job.journal_path)
    job.reserve(journal, grant=grant, evidence=evidence)
    try:
        job.out_dir.mkdir(parents=True, exist_ok=False)
        source, isolation, huc2_map = _stage(job, stage_dir, grant)
        isolation_sha = custody.write_json(job.out_dir / "physical_isolation_receipt.json", isolation)
        suite_path = stage_dir / "stage3b.json"
        if not _digest(suite_path) == source["stage3b_archive_sha256"] == STAGE3B_ARCHIVE_SHA256:
            raise ValueError("Stage 3B archive changed")
        adapter = FrozenStage3BAdapter.from_frozen_suite(spec.loads_strict_json(suite_path.read_bytes()))
        entries = source["panels"]
        aliases = source.get("alias_pairs", [])
        overlap = spec.reconcile_usgs_nested_gauge_dates(
            {pid: (entries[pid]["station_ids"], None) for pid in spec.USGS}, aliases)
        panels = {}
        for pid, entry in entries.items():
            train = _training_input(stage_dir, pid, entry, huc2_map=huc2_map, alias_pairs=aliases)
            state = _freeze_panel(pid, train, adapter)
            if spec.PANELS[pid]["routed"] and state["directed"]["status"] != "ready":
                raise ValueError(f"R1 rewiring unresolved for {pid}, joint freeze withheld")
            panels[pid] = _archive_arrays(job.out_dir, pid, state)
            del state, train
        excluded = {} if spec.LAMAH in panels else {spec.LAMAH: "excluded_unresolved_exposure"}
        frozen = dict(release_id=spec.TIER2_RELEASE_ID, commitments=commitments, inputs=source,
                      panels=panels, alias_pairs=aliases, nested_roster=overlap, excluded=excluded)
        return job.commit_freeze(journal, frozen, isolation_sha)
    except BaseException as exc:
        current = _replay_attempt(journal, job)
        if current["status"] == "completed":
            for name in ("freeze_manifest", "freeze_receipt"):
                path = job.out_dir / f"{name}.json"
                _verify(path, current[name + "_sha256"])
                custody._readonly(path)
        elif current["status"] == "ready":
            job.failed(journal, exc)
        raise


def run_eval_stage(job, *, stage_dir, freeze_manifest, attestation_json, acquisition_receipt_json):
    metadata = dict(freeze_manifest=freeze_manifest, attestation_json=attestation_json,
                    acquisition_receipt_json=acquisition_receipt_json)
    commitments, grant, evidence = job.verify("eval", stage_dir=stage_dir, **metadata)
    journal = custody.Tier2ReleaseJournal(job.journal_path)
    frozen, links, acquisition = job.verify_frozen(journal, commitments, grant, **metadata)
    directory = freeze_manifest.parent
    # Verify the entire external bundle, including the last parent, before first outcome access.
    for pid, panel in frozen["panels"].items():
        archive = directory / f"{pid}.npz"
        custody._readonly(archive)
        if (panel["panel_id"] != pid or _digest(archive) != panel["arrays_sha256"]
                or panel["level1"]["source_freeze_sha256"] != STAGE3B_FREEZE_SHA256
                or panel["level1"]["provenance_tag"] != "level1_train_informed_transfer"
                or len(panel["level1"]["predictions"]) != 36 or len(panel["g3"]) != 3):
            raise ValueError("Uncommitted decoder, forecast or action ledger")
        sc._verify_freeze_digest(panel["level1"], None)
    job.reserve(journal, grant=grant, evidence=evidence, **links)
    pending = None
    try:
        job.out_dir.mkdir(parents=True, exist_ok=False)
        source, isolation, _ = _stage(job, stage_dir, grant, frozen, acquisition)
        observations = {}
        for pid, entry in source["panels"].items():
            with (stage_dir / pid / "observations.jsonl").open(encoding="utf-8") as stream:
                observations[pid] = spec.normalize_hydrology_observations(
                    pid, (spec.loads_strict_json(line) for line in stream), entry["station_ids"],
                    snapshot_utc=acquisition["snapshot_utc_by_provider"][spec.PANELS[pid]["provider"]],
                    site_status=entry["site_status"], alias_pairs=frozen["alias_pairs"] if pid in spec.USGS else ())
        _verify_nested_observations(frozen, observations)
        started = job.score_start(journal)
        result = _score(frozen, directory, observations)
        result.update(release_id=spec.TIER2_RELEASE_ID, commitments=commitments, inputs_ref=job.inputs_ref,
                      isolation=isolation, scoring_started_at=started, **links)
        expiry = _moment(grant, "expires_at")
        if datetime.now(timezone.utc) > expiry:
            raise ValueError("Stage grant expired before evaluation publication")
        pending = job.out_dir / "evaluation.json.tmp"
        digest = custody.write_json(pending, result)
        if datetime.now(timezone.utc) > expiry:
            raise ValueError("Stage grant expired before evaluation publication")
        job.finish(journal, evaluation_sha256=digest)
        custody.publish_committed_evaluation(job.out_dir, job.journal_path)
    except BaseException as exc:
        current = _replay_attempt(journal, job)
        if current["status"] == "completed":
            final = job.out_dir / "evaluation.json"
            path = final if final.exists() else pending
            _verify(path, current["evaluation_sha256"])
            custody._readonly(path)
        elif current["status"] == "ready":
            if pending is not None:
                with suppress(OSError):
                    pending.chmod(0o644)
                with suppress(OSError):
                    pending.unlink(missing_ok=True)
            try:
                job.failed(journal, exc)
            except (OSError, ValueError) as failure:
                # A retained lock or persistent sync error can also prevent failure recording.
                if isinstance(exc, OSError):
                    raise exc from failure
                raise
        raise
    return dict(status="completed", evaluation_sha256=digest,
                **{k: result[k]["passed"] for k in ("level1", "directed_mechanism", "g3")})
