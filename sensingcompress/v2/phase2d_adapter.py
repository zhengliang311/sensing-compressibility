"""Prediction from Stage 3B coefficients without constructing a trainable model."""

from copy import deepcopy
from hashlib import sha256
from itertools import product
import json
import re

import numpy as np

from . import scaling_protocol as sp


STAGE3B_FREEZE_SHA256 = "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde"
_HAZARDS = {
    "path_a", "path_a_common_size_prior", "null_size_only_hazard",
    "null_size_only_hazard_matched_reg", "null_size_only_common_size_prior",
}
_MODELS = _HAZARDS | {
    "path_b", "path_b_capacity_size", "null_const_frac", "null_const_count", "null_size_only",
}
_FIELDS = ("log_probabilities", "probabilities", "no_hit_probability",
           "achievability", "expected_log_budget")


def discrete_central_interval(log_probabilities, effective_budgets, alpha=0.10):
    """Equal-tail discrete quantiles. None denotes the category beyond the final budget."""
    grid = sp._budgets(effective_budgets)
    lp = np.asarray(log_probabilities, float)
    if not 0 < alpha < 1 or lp.shape != (len(grid) + 1,):
        raise ValueError("Expected alpha in (0,1) and one log mass per budget plus no_hit")
    p = np.exp(lp)
    total = p.sum()
    if not np.isclose(total, 1., atol=1e-12, rtol=0):
        raise ValueError("First-hit probabilities must sum to one")
    p = p / total
    categories = [*grid.tolist(), None]
    cdf = np.cumsum(p)
    lo = np.searchsorted(cdf[:-1], alpha / 2 - 1e-12, side="left")
    # Sum from no_hit back toward the first budget to preserve right-tail ties.
    tail_after = np.cumsum(p[:0:-1])[::-1]
    hi = np.count_nonzero(tail_after > alpha / 2 + 1e-12)
    return dict(lower=categories[lo], upper=categories[hi], open_tail=bool(hi == len(grid)))


def _slice_key(row):
    return tuple(row[k] for k in sp._SLICE_KEYS)


def _target(row):
    # Filter before service projection or alias resolution so that hidden validation
    # responses (including malformed dual-service curves) cannot influence any branch.
    clean = {k: row[k] for k in row if k != "models" and not sp._is_outcome(k)}
    x = sp.project_service_curve(sp._normalize_evaluation(clean))
    grid = sp._budgets(sp._row_grid(x), allow_zero=True)
    if grid[0] == 0:
        if "effective_budgets" in x or "positive_budgets" in x or len(grid) == 1:
            raise ValueError("Expected positive effective_budgets")
        grid = grid[1:]
    budgets = list(x.get("budgets", sp._row_grid(x)))
    if "budgets" not in x and x.get("zero_anchor") == 0:
        budgets.insert(0, 0)
    if budgets != grid.tolist() and budgets != [0, *grid]:
        raise ValueError("Target budgets disagree with effective_budgets")
    target = {k: x[k] for k in (*sp._IDENTITY_FIELDS, "eps_ratio", "baseline_scale", "eps_abs")
              if k in x}
    if "baseline_scale" in x:
        threshold = float(x["eps_ratio"] * x["baseline_scale"])
        if not np.isclose(target.setdefault("eps_abs", threshold), threshold, atol=1e-12, rtol=1e-12):
            raise ValueError("Inconsistent target eps_abs")
    target.update(budgets=budgets, effective_budgets=grid.tolist(), models={})
    return x, grid, target


def _forward(name, record, rows, grids):
    """Use the archived size coordinate, standardization and group contrasts verbatim."""
    values = np.asarray([[sp._feature(row, f, record["size_field"]) for f in record["features"]]
                         for row in rows], float)
    if not np.isfinite(values).all():
        raise ValueError("Nonfinite scaling descriptor")
    design = (values - record["mean"]) / record["scale"]
    if record["groups"]:
        groups = [[row[k] == level for k, level in record["groups"]] for row in rows]
        design = np.column_stack((design, groups))
    slope = record["fixed_size_slope"]
    if slope is None:
        location = record["intercept"] + design @ record["beta"]
    else:
        # The fixed-slope nulls act on log size, not its standardized coordinate.
        log_size = design[:, 0] * record["scale"][0] + record["mean"][0]
        location = record["intercept"] + slope * log_size

    # Reuse just the frozen, stateless interval kernels. Never instantiate or fit
    # either estimator. The last interval extends to infinity even on extrapolation.
    if name in _HAZARDS:
        interval = sp.DiscreteFirstHitHazardModel._interval
        low, high = record["supported_count_range"]
        risk = record["risk_budgets"]
        if low != risk[0] or high not in risk:
            raise ValueError("Hazard support differs from the archived risk budgets")
    else:
        interval = sp.CensoredAFTScalingModel._interval
    masses = []
    for mu, grid in zip(location, grids, strict=True):
        z = (np.log(grid) - mu) / record["sigma"]
        masses.append(interval(np.r_[-np.inf, z], np.r_[z, np.inf]))
    summary = sp._summaries(masses, grids)
    for i, (lp, grid) in enumerate(zip(masses, grids, strict=True)):
        forecast = dict(log_probabilities=lp.tolist(), probabilities=np.exp(lp[:-1]).tolist(),
                        no_hit_probability=float(np.exp(lp[-1])),
                        achievability=float(summary["achievability"][i]),
                        expected_log_budget=float(summary["expected_log_budget"][i]),
                        central_90_interval=discrete_central_interval(lp, grid))
        if name in _HAZARDS:
            forecast["unseen_hazard_steps"] = int(np.count_nonzero((grid < low) | (grid > high)))
        yield forecast


class FrozenStage3BAdapter:
    """Only fitted records are retained. Prediction order follows the input rows."""

    @classmethod
    def from_frozen_suite(cls, payload, *, expected_freeze_sha256=STAGE3B_FREEZE_SHA256):
        sp.verify_frozen_predictions(payload, expected_freeze_sha256=expected_freeze_sha256)
        if payload.get("slice_keys") != list(sp._SLICE_KEYS):
            raise ValueError("Expected Stage 3B metric, placement and eps_ratio slices")
        adapter = cls()
        adapter.source_freeze_sha256 = payload["freeze_sha256"]
        adapter._records = {}
        for part in payload["slices"]:
            keys = {_slice_key(p) for p in part["predictions"]}
            if len(keys) != 1 or part["endpoint"] != "first_hit":
                raise ValueError("Expected one first-hit design per slice")
            key = keys.pop()
            if key in adapter._records or set(part["models"]) != _MODELS:
                raise ValueError("Duplicate slice or incomplete Stage 3B model set")
            for record in part["models"].values():
                sp._validate_predictors(record["features"], record["group_effects"])
            adapter._records[key] = deepcopy(part["models"])
        return adapter

    def fit(self, *args, **kwargs):
        raise RuntimeError("FrozenStage3BAdapter is strictly prediction-only; fitting is disabled.")

    fit_models = refit = fit

    def _predict(self, descriptors):
        groups, predictions = {}, []
        for descriptor in descriptors:
            x, grid, target = _target(descriptor)
            key = _slice_key(x)
            if key not in self._records:
                raise ValueError(f"No frozen model slice for {key}")
            groups.setdefault(key, []).append((x, grid, target))
            predictions.append(target)
        if not groups:
            raise ValueError("Empty target descriptor batch")
        for key, batch in groups.items():
            rows, grids, targets = zip(*batch)
            sp._check_target_identities(rows, rows[0].get("split", "l0l1_to_l2"), "first_hit")
            for name, record in self._records[key].items():
                for target, forecast in zip(targets, _forward(name, record, rows, grids), strict=True):
                    target["models"][name] = forecast
                    if name == "path_a":
                        target["unseen_hazard_steps"] = forecast["unseen_hazard_steps"]
        return predictions

    def predict_level1_transfer(self, target_descriptor_rows, *,
                                provenance_tag="level1_train_informed_transfer"):
        payload = dict(source_freeze_sha256=self.source_freeze_sha256, provenance_tag=provenance_tag,
                       predictions=self._predict(target_descriptor_rows))
        encoded = sp._canonical_json(payload)
        return dict(json.loads(encoded), freeze_sha256=sha256(encoded).hexdigest())


def _check_projections(parts):
    """Each Stage 3B panel and rotation has one descriptor expanded to all 12 slices."""
    fields = ("panel_id", "rotation", "variable", "descriptor_sha256", "held_site_ids",
              "supported_site_ids", "candidate_site_ids", "n_supported", "n_candidates",
              "effective_budgets", "window_start", "window_end", "evaluation_labels")
    reference = None
    orders = {}
    for part in parts:
        projections = {}
        for target in part["predictions"]:
            if not target.get("descriptor_sha256"):
                continue
            key = tuple(target.get(k) for k in ("panel_id", "rotation", "variable"))
            if key in projections:
                raise ValueError("Duplicate panel, rotation and variable in frozen slice")
            projections[key] = tuple(target.get(k) for k in fields)
            order = target.get("installation_order")
            if orders.setdefault((*key, target["placement"]), order) != order:
                raise ValueError("Inconsistent installation order across frozen slices")
        if reference is not None and projections != reference:
            raise ValueError("Inconsistent target identity or effective_budgets across frozen slices")
        reference = projections


def verify_frozen_suite_parity(frozen_suite_payload, *, expected_freeze_sha256=STAGE3B_FREEZE_SHA256,
                               tol=1e-10):
    """Replay the complete 180-target suite from descriptors and serialized coefficients."""
    if not isinstance(expected_freeze_sha256, str) or not re.fullmatch("[0-9a-fA-F]{64}", expected_freeze_sha256):
        raise ValueError("expected_freeze_sha256 must be a 64-hex string")
    if not 0 <= tol <= 1e-10:
        raise ValueError("Parity tolerance must be in [0, 1e-10]")
    adapter = FrozenStage3BAdapter.from_frozen_suite(
        frozen_suite_payload, expected_freeze_sha256=expected_freeze_sha256)
    parts = frozen_suite_payload["slices"]
    design = set(product(sp._SERVICES, sp._PLACEMENTS, sp._EPS_RATIOS))
    if set(adapter._records) != design or any(len(p["predictions"]) != 15 for p in parts):
        raise ValueError("Expected 180 targets across the 12 Stage 3B slices")
    _check_projections(parts)
    archived = [p for part in parts for p in part["predictions"]]
    predictions = adapter._predict(archived)
    maxima = dict.fromkeys(_FIELDS, 0.)
    for index, (target, replay) in enumerate(zip(archived, predictions, strict=True)):
        # Evaluation labels are response metadata, never predictors. The design
        # identity includes the physical sites, window, order and descriptor ID.
        identity = {k: v for k, v in target.items() if k not in ("models", "evaluation_labels")}
        rebuilt = {k: v for k, v in replay.items() if k not in ("models", "unseen_hazard_steps")}
        if identity != rebuilt or set(target["models"]) != _MODELS:
            raise ValueError(f"Target {index}: identity, effective_budgets or models mismatch")
        for name, original in target["models"].items():
            for field in _FIELDS:
                a = np.asarray(original[field], float)
                b = np.asarray(replay["models"][name][field], float)
                finite = np.isfinite(a)
                if a.shape != b.shape or not np.array_equal(finite, np.isfinite(b)):
                    raise ValueError(f"Target {index}, {name}: {field} shape or finite mask mismatch")
                error = float(np.max(np.abs(a[finite] - b[finite]), initial=0.))
                if error > tol:
                    raise ValueError(f"Target {index}, {name}: {field} error {error} exceeds {tol}")
                maxima[field] = max(maxima[field], error)
    return dict(status="passed", freeze_sha256=adapter.source_freeze_sha256,
                n_slices=len(parts), n_targets=len(archived), n_models=len(_MODELS),
                n_model_target_pairs=len(archived) * len(_MODELS), tolerance=tol,
                max_abs_error=max(maxima.values()), max_abs_error_by_field=maxima)
