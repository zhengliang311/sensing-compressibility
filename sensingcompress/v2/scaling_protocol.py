"""Phase 2C scaling on the actual ordered budgets available to each network.

Models accept records with positive `budgets` (or the grid's `effective_budgets`)
and `hit_index` (None for no hit), or a numeric feature matrix and explicit hit
indices and grid. A grid can be shared or supplied per row. The zero-sensor
climatology is a separate diagnostic. By default the hazard uses installation
capacity when available and AFT uses the supported count. An explicit log_n
must agree with the selected count.
"""

from collections.abc import Mapping
from decimal import Decimal
from hashlib import sha256
import json
from math import ceil, floor, log

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, log_expit, logsumexp
from scipy.stats import norm

from . import exposure_ledger

LEGACY_BUDGET_CONVENTION = "round5_legacy_ceil_total"
CANONICAL_BUDGET_CONVENTION = "canonical_supported_floor_with_anchors"

PRIMARY_FEATURE_SETS = (("log_n",), ("log_n", "log_d_eff"), ("log_n", "log_d_eff", "c_sigma"))
STRUCTURAL_FEATURES = (*PRIMARY_FEATURE_SETS[-1], "missing_rate")
SENSITIVITY_FEATURES = (*STRUCTURAL_FEATURES, "effective_var_support_frac", "matched_horizon_flag")

_OUTCOME_FIELDS = frozenset({
    "errors", "cells", "sse", "rmse", "standardized_sites", "physical_sites",
    "unique_missing_patterns", "validation", "outcome", "realized_mask",
    "hit_index", "first_hit_budget", "sustained_hit_budget",
    "positive_hit_index", "climatology_passed", "climatology_hit", "no_hit", "floor_hit",
    "nonmonotone_after_hit", "evaluation_labels", "observation_endpoint",
    "unestimable_service", "unestimable_reason",
    "Y_val_raw", "mask_val", "dates_val_ns", "returned_mask", "quality_flags",
    "approved_clean_mask", "calendar_audit", "pagination_audit",
})


def _is_outcome(name):
    return (name in _OUTCOME_FIELDS or "_val_" in name
            or name.endswith(("_errors", "_cells", "_sse", "_rmse", "_val"))
            or name.startswith(("val_", "validation_", "hit_", "first_hit_", "sustained_hit_",
                                "outcome_")))


def _validate_predictors(features, group_effects):
    for name in (*(features or ()), *group_effects):
        if _is_outcome(name):
            raise ValueError(f"Outcome field {name} cannot be a feature or group effect")


def canonical_budget_grid(
    n_candidates: int | None = None,
    fractions=(0.05, 0.10, 0.20, 0.30, 0.50, 0.70),
    abs_anchors=(0, 1, 2, 5, 10, 20, 40),
    rounding="floor",
    *,
    include_zero=True,
    n_nominal=None,
    n_supported=None,
    n_supported_candidates=None,
):
    """Apply the fractional operating ceiling to the entire positive grid."""
    if n_candidates is None:
        n_candidates = n_supported_candidates
    elif n_supported_candidates is not None:
        raise ValueError("Supply the candidate count only once")
    n = max(0, int(n_candidates))
    supported = n if n_supported is None else int(n_supported)
    nominal = supported if n_nominal is None else int(n_nominal)
    if not n <= supported <= nominal:
        raise ValueError("Expected n_candidates <= n_supported <= n_nominal")
    if rounding not in ("floor", "ceil"):
        raise ValueError("rounding must be floor or ceil")
    round_cap = floor if rounding == "floor" else ceil
    # Decimal fractions avoid losing one sensor at exact boundaries such as 0.70 * 90.
    raw = [Decimal(str(f)) * n for f in fractions]
    op_cap = min(n, floor(max(raw))) if raw else n
    caps = [round_cap(v) for v in raw] + list(abs_anchors)
    positive = [int(b) for b in caps if 1 <= b <= op_cap]
    budgets = sorted(set(positive))
    status = "ok" if budgets else "unestimable_no_positive_budget"
    return dict(
        status=status if n else "unestimable_zero_candidates",
        n_nominal=nominal, n_supported=supported, n_candidates=n,
        effective_budgets=budgets, zero_anchor=0 if include_zero else None,
        collapsed_duplicate_caps=len(positive) - len(budgets),
        max_budget_cap=max(budgets, default=0), op_cap=op_cap, rounding=rounding,
    )


def _budgets(values, *, allow_zero=False):
    b = np.asarray(values, dtype=float)
    if (b.ndim != 1 or not b.size or not np.isfinite(b).all()
            or b[0] < 0 or np.any(np.diff(b) <= 0)):
        raise ValueError("Expected distinct increasing nonnegative budgets")
    if not allow_zero and b[0] == 0:
        raise ValueError("Use positive budgets for scaling and keep climatology separate")
    return b


_SERVICES = ("physical", "equal_site_standardized")
_PLACEMENTS = ("P2_phys", "P2_std", "MI")
_EPS_RATIOS = (0.25, 0.50)
_SLICE_KEYS = ("metric", "placement", "eps_ratio")


def _canonical_metric(metric):
    if metric == "standardized":
        return "equal_site_standardized"
    if metric not in _SERVICES:
        raise ValueError(f"Unknown service metric {metric}")
    return metric


def _same_errors(left, right):
    """Match missing entries in place without treating None as a numeric error."""
    a, b = np.asarray(left, dtype=object), np.asarray(right, dtype=object)
    return a.shape == b.shape and all(
        x is y if x is None or y is None else np.isclose(x, y, rtol=1e-12, atol=1e-12, equal_nan=True)
        for x, y in zip(a.flat, b.flat, strict=True))


def project_service_curve(row, metric=None):
    """Select one service's errors and training scale without modifying the input.

    Unlabelled canonical curves use the producer's physical service. A generic
    errors column on a labelled curve must already represent the selected service.
    """
    existing_metric = _canonical_metric(row.get("metric", "physical"))
    labelled = metric is not None or "metric" in row
    metric = existing_metric if metric is None else _canonical_metric(metric)
    if "metric" in row and metric != existing_metric:
        raise ValueError(f"Cannot reproject labelled {existing_metric} record as {metric}")
    if ("metric" not in row and metric == "equal_site_standardized" and "errors" in row
            and "standardized_errors" not in row):
        raise ValueError("Cannot project unlabelled record with generic errors as "
                         "equal_site_standardized without standardized_errors")
    result = dict(row)
    if labelled:
        result["metric"] = metric

    key = "physical_errors" if metric == "physical" else "standardized_errors"
    if key in row:
        # Only the unlabelled producer's dual curve uses a physical alias
        # independently of which service is requested.
        alias = ("physical_errors" if "metric" not in row and "physical_errors" in row
                 and "standardized_errors" in row else key)
        if "errors" in row and not _same_errors(row["errors"], row[alias]):
            raise ValueError(f"Conflicting errors and {alias}")
        result["errors"] = row[key]
    elif "physical_errors" in row or "standardized_errors" in row:
        raise ValueError(f"Missing {key} for metric {metric}")
    if metric == "equal_site_standardized":
        if "standardized_baseline_scale" in row:
            result["baseline_scale"] = row["standardized_baseline_scale"]
        elif "physical_errors" in row and "standardized_errors" in row:
            raise ValueError("Dual curves require standardized_baseline_scale")
    for field in ("physical_errors", "standardized_errors", "standardized_baseline_scale"):
        result.pop(field, None)
    scale = result.get("baseline_scale")
    if "baseline_scale" in result or ("errors" in result and (labelled or key in row)):
        if scale is None or not np.isfinite(scale) or scale <= 0:
            raise ValueError("Expected a finite positive baseline_scale")
    count = "physical_cells" if metric == "physical" else "standardized_sites"
    if row.get(count) == 0:
        result.update(unestimable_service=True, unestimable_reason="no_observed_validation_targets")
    elif "errors" in result and not np.isfinite(np.asarray(result["errors"], dtype=float)).all():
        result.update(unestimable_service=True, unestimable_reason="incomplete_validation_curve")
    if result.get("unestimable_service"):
        result.pop("no_hit", None)
    return result


def extract_first_hit_outcome(budgets, errors, eps_ratio, baseline_scale):
    """First passage and the beginning of the final passing suffix, without smoothing.

    The legacy hit_index indexes the input curve. Only positive_hit_index indexes
    the scaling grid. A climatology hit ends first passage before that grid starts.
    """
    return _first_hit_at_threshold(budgets, errors, float(eps_ratio * baseline_scale))


def _first_hit_at_threshold(budgets, errors, eps_abs):
    b = _budgets(budgets, allow_zero=True)
    errors = np.asarray(errors, dtype=float)
    if errors.shape != b.shape or not np.isfinite(errors).all() or not np.isfinite(eps_abs):
        raise ValueError("Each budget needs a finite error and threshold")
    passed = errors <= eps_abs
    start = int(b[0] == 0)
    first = int(passed.argmax()) if passed.any() else None
    positive_hit_index = first - start if first is not None and first >= start else None
    last_failure = int(np.flatnonzero(~passed)[-1]) if not passed.all() else -1
    return dict(
        eps_abs=eps_abs, hit_index=first, hit_index_grid="input",
        positive_budgets=list(budgets)[start:],
        positive_hit_index=positive_hit_index,
        climatology_passed=bool(passed[0]) if start else None,
        no_hit=first is None, floor_hit=bool(positive_hit_index == 0),
        first_hit_budget=None if first is None else budgets[first],
        nonmonotone_after_hit=first is not None and last_failure > first,
        sustained_hit_budget=budgets[last_failure + 1] if passed[-1] else None,
    )


def _feature(row, name, size_field):
    capacity = row.get("installation_capacity", row.get("n_candidates"))
    if "n_candidates" in row and row["n_candidates"] != capacity:
        raise ValueError("Conflicting installation_capacity and n_candidates")
    if name == "log_n":
        size = capacity if size_field == "n_candidates" else row.get("n_supported")
        if size is None:
            if "log_n" in row and capacity is None and "n_supported" not in row:
                return row["log_n"]
            raise ValueError(f"Missing size field {size_field}")
        value = log(size)
        if "log_n" in row and not np.isclose(row["log_n"], value, rtol=1e-10, atol=1e-10):
            raise ValueError("Conflicting explicit log_n and size field")
        return value
    if name == "effective_var_support_frac":
        return float(row["n_supported"]) ** -float(row["c_sigma"])
    if name in row:
        return row[name]
    if name in ("log_d_eff", "log_deff"):
        if "log_deff" in row or "log_d_eff" in row:
            return row.get("log_d_eff", row.get("log_deff"))
        if "d_eff" in row:
            return log(row["d_eff"])
    raise ValueError(f"Missing feature {name}")


def _row_grid(row):
    if "effective_budgets" in row:
        return row["effective_budgets"]
    return row["positive_budgets"] if "positive_budgets" in row else row["budgets"]


def _grids(X, grid):
    if grid is None:
        grid = [_row_grid(row) for row in X]
    elif len(grid) and np.isscalar(grid[0]):
        return [_budgets(grid)] * len(X)
    if len(grid) != len(X):
        raise ValueError("Supply a shared grid or one grid per observation")
    return [_budgets(g) for g in grid]


def _events(X, hit_indices, grids):
    """The final category K encodes survival past all K budgets."""
    hits = [r["hit_index"] for r in X] if hit_indices is None else hit_indices
    if len(hits) != len(X):
        raise ValueError("Expected one outcome per observation")
    indices = []
    for j, g in zip(hits, grids, strict=True):
        if j is not None and (isinstance(j, bool) or not isinstance(j, (int, np.integer))
                              or not 0 <= j < len(g)):
            raise ValueError("hit_index must index an observed budget or be None")
        indices.append(len(g) if j is None else j)
    return np.asarray(indices)


def _observed_data(X, hit_indices, grid):
    """Condition both likelihoods on needing a positive number of sensors."""
    if hit_indices is None or isinstance(X[0], Mapping):
        if grid is not None:
            X = [dict(row, effective_budgets=g) for row, g in zip(X, _grids(X, grid), strict=True)]
        rows, hits = [], []
        supplied = hit_indices if hit_indices is not None else [None] * len(X)
        for row, j in zip(X, supplied, strict=True):
            if hit_indices is not None:
                # Supply an outcome for feature-only records while preserving any
                # recorded index, including the extractor's zero-inclusive index.
                row = {"positive_hit_index": j, **row}
            obs = _observation(row, row.get("observation_endpoint", "first_hit"))
            if hit_indices is None:
                j = obs["hit_index"]
            elif j != obs["hit_index"]:
                raise ValueError("Inconsistent explicit hit_index and recorded outcome")
            if not obs["climatology_hit"]:
                rows.append(obs)
                hits.append(j)
        if not rows:
            raise ValueError("No observations requiring positive budgets")
        X, hit_indices, grid = rows, hits, None
    grids = _grids(X, grid)
    return X, grids, _events(X, hit_indices, grids)


def _optimize(objective, initial, *, jac=False, bounds=None):
    result = minimize(objective, initial, method="L-BFGS-B", jac=jac, bounds=bounds,
                      options={"maxiter": 1000, "maxls": 50})
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError(f"Scaling fit failed: {result.message}")
    return result.x


class _ScalingModel:
    """Learn normalization and optional ridge group intercepts inside the training fold."""

    size_field = "n_supported"

    def __init__(self, features=None, *, l2_reg=0.1, group_effects=(), size_field=None):
        if not np.isfinite(l2_reg) or l2_reg <= 0:
            raise ValueError("l2_reg must be positive")
        if size_field not in (None, "n_candidates", "n_supported"):
            raise ValueError("size_field must be n_candidates or n_supported")
        self._size_override = size_field
        if size_field is not None:
            self.size_field = size_field
        self._requested_features = None if features is None else tuple(features)
        self.features = STRUCTURAL_FEATURES if features is None else self._requested_features
        self.group_effects = tuple(group_effects)
        _validate_predictors(self.features, self.group_effects)
        self.l2_reg = l2_reg

    def _design(self, X, *, fit=False):
        if fit:
            self.size_field_ = self.size_field
            # Legacy supported-only folds lack a separate installation pool.
            if (self._size_override is None and self.size_field == "n_candidates"
                    and isinstance(X[0], Mapping)
                    and all("n_candidates" not in r and "installation_capacity" not in r
                            and "n_supported" in r for r in X)):
                self.size_field_ = "n_supported"
        if fit and self._requested_features is None:
            # Freeze available columns on training data alone. Partial columns
            # must be supplied consistently, including at prediction time.
            if isinstance(X[0], Mapping):
                columns = set().union(*(r.keys() for r in X))
                if {"d_eff", "log_deff"} & columns:
                    columns.add("log_d_eff")
                self.features = tuple(f for f in STRUCTURAL_FEATURES if f == "log_n" or f in columns)
            else:
                self.features = (STRUCTURAL_FEATURES if np.shape(X)[1:] == (len(STRUCTURAL_FEATURES),)
                                 else ("log_n",))
        if isinstance(X[0], Mapping):
            values = np.asarray([[_feature(r, f, self.size_field_) for f in self.features]
                                 for r in X], float)
        else:
            values = np.asarray(X, float)
            if values.ndim == 1:
                values = values[:, None]
            if values.shape != (len(X), len(self.features)) or self.group_effects:
                raise ValueError("Use one column per feature and supply group labels in records")
        if not np.isfinite(values).all():
            raise ValueError("Scaling features must be finite")
        if fit:
            self.matches_size_only_null_ = (self.features == ("log_n",) and not self.group_effects
                                            and getattr(self, "fixed_size_slope", None) is None)
            self.mean_ = values.mean(axis=0)
            sd = values.std(axis=0)
            self.scale_ = np.where(sd > 1e-12, sd, 1.)
            self.groups_ = [(key, level) for key in self.group_effects
                            for level in dict.fromkeys(r[key] for r in X)]
        scaled = (values - self.mean_) / self.scale_
        # An unseen parent's or domain's entire indicator block is zero.
        if self.groups_:
            groups = [[r[key] == level for key, level in self.groups_] for r in X]
            scaled = np.column_stack((scaled, groups))
        return scaled

    def fit(self, X, hit_indices=None, grid=None):
        if not len(X):
            raise ValueError("Empty training fold")
        X, grids, events = _observed_data(X, hit_indices, grid)
        self._fit(self._design(X, fit=True), events, grids)
        return self

    def predict_distribution(self, X, grid=None):
        """Probabilities in grid order followed by no hit. Ragged grids give a list."""
        log_p = self._log_probabilities(self._design(X), _grids(X, grid))
        if len({len(p) for p in log_p}) == 1:
            return np.exp(log_p)
        return [np.exp(p) for p in log_p]

    def predict(self, X, grid=None):
        """Achievability and expected log count given a hit, including rare hits."""
        grids = _grids(X, grid)
        log_p = self._log_probabilities(self._design(X), grids)
        return _summaries(log_p, grids)

    def score(self, X, hit_indices=None, grid=None):
        """Mean negative log probability of the observed categories (lower is better)."""
        X, grids, events = _observed_data(X, hit_indices, grid)
        log_p = self._log_probabilities(self._design(X), grids)
        return -float(np.mean([p[j] for p, j in zip(log_p, events, strict=True)]))


def _summaries(log_p, grids):
    achievable, expected = [], []
    for p, g in zip(log_p, grids, strict=True):
        achievable.append(-np.expm1(p[-1]))
        expected.append(np.exp(p[:-1] - logsumexp(p[:-1])) @ np.log(g))
    return dict(achievability=np.asarray(achievable), expected_log_budget=np.asarray(expected))


class _IntervalModel(_ScalingModel):
    """Ridge fit of location and log scale using each observed first-hit interval."""

    fixed_size_slope = None
    prior_mode = "generic_ridge"

    def _ridge(self, x, lower, upper):
        n = x.shape[1] + 2
        return np.zeros(n), np.ones(n), [(None, None)] * (n - 1) + [(-8., 6.)]

    def _location_design(self, x):
        if self.fixed_size_slope is None:
            return x, np.zeros(len(x))
        log_n = x[:, 0] * self.scale_[0] + self.mean_[0]
        return x[:, :0], self.fixed_size_slope * log_n

    def _fit(self, x, events, grids):
        x, offset = self._location_design(x)
        # A floor hit has no lower bound. A no-hit has no upper bound.
        edges = [np.r_[-np.inf, np.log(g), np.inf] for g in grids]
        lower, upper = np.array([e[j:j + 2] for e, j in zip(edges, events, strict=True)]).T
        center = np.mean([e[1:-1].mean() for e in edges]) - offset.mean()
        prior, weights, bounds = self._ridge(x, lower, upper)

        def objective(theta):
            mu = center + theta[0] + offset + x @ theta[1:-1]
            sigma = np.exp(theta[-1])
            lo, hi = (lower - mu) / sigma, (upper - mu) / sigma
            lp, left, right = self._interval(lo, hi, gradient=True)
            d_mu = (right - left) / sigma
            d_log_s = np.where(np.isfinite(hi), hi, 0.) @ right
            d_log_s -= np.where(np.isfinite(lo), lo, 0.) @ left
            residual = theta - prior
            ridge = self.l2_reg * weights * residual
            grad = np.r_[d_mu.sum(), x.T @ d_mu, d_log_s]
            return -lp.sum() + 0.5 * (ridge @ residual), grad + ridge

        params = _optimize(objective, np.zeros(len(bounds)), jac=True, bounds=bounds)
        self.intercept_ = center + params[0]
        self.beta_ = params[1:-1]
        self.sigma_ = np.exp(params[-1])

    def _log_probabilities(self, x, grids):
        x, offset = self._location_design(x)
        mu = self.intercept_ + x @ self.beta_ + offset
        out = []
        for m, g in zip(mu, grids, strict=True):
            z = (np.log(g) - m) / self.sigma_
            out.append(self._interval(np.r_[-np.inf, z], np.r_[z, np.inf]))
        return out


class DiscreteFirstHitHazardModel(_IntervalModel):
    """Path A. Proportional odds of success by count, with a common log-count slope.

    For z_j = (log b_j - mu(x)) / sigma, the conditional first-hit hazard is
    expit(z_j) * (1 - (b_prev / b_j)**(1/sigma)), starting at b_prev = 0.
    Each observed hit contributes S(b_prev) - S(b_j), and a censored row
    contributes S(b_max). A continuous requirement passes at the first
    tested count >= the requirement. A floor-rounded law rounds the requirement
    before this comparison. Only the tested budgets are rounded by the grid.

    The default auto mode bounds size elasticity between zero and one when
    only log_n varies and the data are two-sided. generic_ridge uses the base
    interval ridge throughout. common_size_prior applies the same elasticity
    bounds and count-resolution prior with or without additional predictors,
    retaining zero-centered ridge on their coefficients.
    When the intervals admit a common count, ridge favors constant counts.
    Otherwise it favors constant fractions. Neither fixes the fitted elasticity.
    Outside training support the same regularized curve continues, with no
    additional step parameters. Risk counts include right-censored networks.
    """

    size_field = "n_candidates"

    def __init__(self, features=None, *, l2_reg=0.1, group_effects=(), prior_mode="auto",
                 size_field=None):
        super().__init__(features, l2_reg=l2_reg, group_effects=group_effects, size_field=size_field)
        if prior_mode not in ("auto", "generic_ridge", "common_size_prior"):
            raise ValueError("prior_mode must be auto, generic_ridge or common_size_prior")
        self.prior_mode = prior_mode

    def _ridge(self, x, lower, upper):
        prior, weights, bounds = super()._ridge(x, lower, upper)
        if self.prior_mode == "generic_ridge" or "log_n" not in self.features:
            return prior, weights, bounds
        one_sided = np.isneginf(lower).all() or np.isposinf(upper).all()
        j = self.features.index("log_n")
        if self.prior_mode == "auto":
            varying = np.flatnonzero(np.ptp(x, axis=0))
            # Keep structural fits on generic ridge, including censored folds.
            if np.any(varying != j):
                return prior, weights, bounds
            if one_sided or not len(varying):
                if one_sided:
                    weights[0] = .1
                return prior, weights, bounds
        # One-sided data need a finite location prior to keep the fit identified.
        weights[0] = .1 if one_sided else 0.
        # x is standardized, so unit elasticity corresponds to its original SD.
        bounds[j + 1] = (0., self.scale_[j])
        if lower.max() >= upper.min():
            prior[j + 1] = self.scale_[j]
        # Reference log-count resolution at the largest at-risk count.
        prior[-1] = -log(np.sqrt(12.) * self.supported_count_range_[1])
        weights[-1] = .1
        bounds[-1] = (-16., 6.)
        return prior, weights, bounds

    @staticmethod
    def _interval(lo, hi, gradient=False):
        width = -np.expm1(lo - hi)
        lp = log_expit(-lo) + log_expit(hi) + np.log(width)
        if not gradient:
            return lp
        # Derivatives of log mass at the two edges include the width term.
        correction = np.exp(lo - hi) / width
        return lp, expit(lo) + correction, expit(-hi) + correction

    def _fit(self, x, events, grids):
        last = sorted(g[min(j, len(g) - 1)] for g, j in zip(grids, events, strict=True))
        self.risk_budgets_ = np.unique(np.concatenate(grids))
        self.at_risk_counts_ = len(last) - np.searchsorted(last, self.risk_budgets_)
        self.supported_count_range_ = (self.risk_budgets_[0], last[-1])
        super()._fit(x, events, grids)
        # Diagnostic logits at mean covariates on the pooled numerical grid.
        z = (np.log(self.risk_budgets_) - self.intercept_) / self.sigma_
        self.alpha_ = self._interval(np.r_[-np.inf, z[:-1]], z) - log_expit(-z)

    def unseen_steps(self, grids):
        low, high = self.supported_count_range_
        return [int(np.count_nonzero((g < low) | (g > high))) for g in grids]

    def predict(self, X, grid=None):
        grids = _grids(X, grid)
        summary = _summaries(self._log_probabilities(self._design(X), grids), grids)
        summary["unseen_hazard_steps"] = np.asarray(self.unseen_steps(grids))
        return summary


class CensoredAFTScalingModel(_IntervalModel):
    """Path B. Log-normal interval likelihood on the available STRUCTURAL_FEATURES.

    The fitted matches_size_only_null_ flag identifies size-only primary fits.
    A fixed size slope constrains the location to intercept + slope * log_n.
    """

    def __init__(self, features=None, *, l2_reg=0.1, group_effects=(), fixed_size_slope=None,
                 size_field=None):
        if fixed_size_slope is not None and features is None:
            features = ("log_n",)
        super().__init__(features, l2_reg=l2_reg, group_effects=group_effects, size_field=size_field)
        if fixed_size_slope is not None and (self.features != ("log_n",) or group_effects):
            raise ValueError("A fixed size comparator requires log_n alone")
        self.fixed_size_slope = fixed_size_slope

    @staticmethod
    def _interval(lo, hi, gradient=False):
        # Subtract survival probabilities in the upper tail to avoid two CDFs near 1.
        upper_tail = lo >= 0
        large = np.where(upper_tail, norm.logsf(lo), norm.logcdf(hi))
        small = np.where(upper_tail, norm.logsf(hi), norm.logcdf(lo))
        lp = large + np.log(-np.expm1(np.minimum(small - large, -np.finfo(float).tiny)))
        if not gradient:
            return lp
        left, right = np.exp(norm.logpdf([lo, hi]) - lp)
        return lp, left, right


def fit_null_comparators(X, hit_indices=None, grid=None, *, l2_reg=0.1):
    """Fit three log-normal comparators and three size-only hazard priors."""
    slopes = {"null_const_frac": 1., "null_const_count": 0., "null_size_only": None}
    models = {
        name: CensoredAFTScalingModel(("log_n",), l2_reg=l2_reg, fixed_size_slope=slope).fit(
            X, hit_indices, grid
        )
        for name, slope in slopes.items()
    }
    models["null_size_only_hazard"] = DiscreteFirstHitHazardModel(
        ("log_n",), l2_reg=l2_reg
    ).fit(X, hit_indices, grid)
    models["null_size_only_hazard_matched_reg"] = DiscreteFirstHitHazardModel(
        ("log_n",), l2_reg=l2_reg, prior_mode="generic_ridge"
    ).fit(X, hit_indices, grid)
    models["null_size_only_common_size_prior"] = DiscreteFirstHitHazardModel(
        ("log_n",), l2_reg=l2_reg, prior_mode="common_size_prior"
    ).fit(X, hit_indices, grid)
    return models


_HELD_KEYS = {"lopo": "parent_group", "loprovider": "provider", "lodo": "domain",
              "lodomain": "domain"}


def _folds(rows, split):
    if split == "l0l1_to_l2":
        train = [i for i, r in enumerate(rows) if r["level"] in ("L0", "L1")]
        test = [i for i, r in enumerate(rows) if r["level"] == "L2"]
        if len(train) + len(test) != len(rows):
            raise ValueError("Expected L0, L1 or L2")
        yield "L2", train, test
        return
    if split not in _HELD_KEYS:
        raise ValueError(f"Unknown split {split}")
    labels = [r[_HELD_KEYS[split]] for r in rows]
    for held in dict.fromkeys(labels):
        yield (held, [i for i, v in enumerate(labels) if v != held],
               [i for i, v in enumerate(labels) if v == held])


def _check_split(train, test, split, mode, require_thinning_provenance, strict_confirmation,
                 allow_conditional_windows):
    if require_thinning_provenance and any(
        not isinstance(r.get("is_l2_derived_thinning"), (bool, np.bool_)) for r in train + test
    ):
        raise ValueError("Expected explicit boolean is_l2_derived_thinning")
    if any(r.get("is_l2_derived_thinning") for r in train):
        raise ValueError("L2-derived thinning leakage detected")
    if not train or not test:
        raise ValueError("Every split requires nonempty training and held-out observations")
    if split == "l0l1_to_l2":
        if (any(r.get("level") not in ("L0", "L1") for r in train)
                or any(r.get("level") != "L2" for r in test)):
            raise ValueError("Expected L0/L1 training rows and L2 targets")
    elif split not in _HELD_KEYS:
        raise ValueError(f"Unknown split {split}")
    if mode is None:
        mode = "within_parent_extrapolation" if split == "l0l1_to_l2" else "independent_transfer"
    exposure_ledger.validate_panel_harmonization(r for r in train + test if r.get("unit"))
    exposure_ledger.check_transfer_split_leakage(
        train, test, split=split, mode=mode, strict_confirmation=strict_confirmation,
        allow_conditional_windows=allow_conditional_windows,
    )
    return mode


def _fit_models(train, *, features=None, group_effects=(), l2_reg=0.1):
    opts = dict(features=features, group_effects=group_effects, l2_reg=l2_reg)
    hazard = DiscreteFirstHitHazardModel(**opts).fit(train)
    return dict(path_a=hazard,
                path_a_common_size_prior=DiscreteFirstHitHazardModel(
                    **opts, prior_mode="common_size_prior").fit(train),
                path_b=CensoredAFTScalingModel(**opts).fit(train),
                path_b_capacity_size=CensoredAFTScalingModel(
                    **opts, size_field=hazard.size_field_).fit(train),
                **fit_null_comparators(train, l2_reg=l2_reg))


def _curve_budgets(row):
    budgets = row.get("budgets", _row_grid(row))
    if (row.get("zero_anchor") == 0 and len(budgets) and budgets[0] != 0
            and ("metric" in row or len(row["errors"]) == len(budgets) + 1)):
        return [0, *budgets]
    return budgets


def _observation(row, endpoint, *, frozen_eps_abs=None):
    """Select the same operational endpoint for every model in a comparison."""
    if endpoint not in ("first_hit", "sustained_hit"):
        raise ValueError("Use first_hit or sustained_hit")
    row = project_service_curve(row)
    g = _row_grid(row)
    outcome = row
    if "errors" in row:
        budgets = _curve_budgets(row)
        if frozen_eps_abs is None and ("eps_ratio" not in row or "baseline_scale" not in row):
            raise ValueError("Scoring errors requires eps_ratio and baseline_scale")
        threshold = (float(row["eps_ratio"] * row["baseline_scale"])
                     if frozen_eps_abs is None else frozen_eps_abs)
        outcome = _first_hit_at_threshold(budgets, row["errors"], threshold)
        if ("positive_budgets" in row
                and list(row["positive_budgets"]) != outcome["positive_budgets"]):
            raise ValueError("Recorded and extracted positive budgets disagree")
        if (row.get("climatology_passed") is not None
                and row["climatology_passed"] != outcome["climatology_passed"]):
            raise ValueError("Inconsistent climatology and recorded errors")
        g = row.get("effective_budgets", outcome["positive_budgets"])
    g = list(g)
    if g and g[0] <= 0:
        raise ValueError("Use positive budgets for scaling and keep climatology separate")
    if "positive_budgets" in outcome and list(outcome["positive_budgets"]) != g:
        raise ValueError("Outcome and effective positive budgets disagree")
    climatology = outcome.get("climatology_passed")
    budget_key = endpoint + "_budget"
    if budget_key in outcome:
        b = outcome[budget_key]
        zero = bool(b == 0)
        hit = None if b is None or zero else g.index(b)
        if endpoint == "first_hit" and climatology is not None and zero != climatology:
            raise ValueError("Inconsistent climatology and first_hit_budget")
        if zero:
            climatology = True
    elif endpoint == "first_hit" and climatology:
        hit, zero = None, True
    elif endpoint == "first_hit" and ("positive_hit_index" in outcome or "hit_index" in outcome):
        hit, zero = outcome.get("positive_hit_index", outcome.get("hit_index")), False
    elif endpoint == "first_hit" and outcome.get("no_hit"):
        hit, zero = None, False
    else:
        raise ValueError(f"Missing outcome for {endpoint}")
    if endpoint == "first_hit":
        if "no_hit" in row and row["no_hit"] != (hit is None and not zero):
            raise ValueError("Inconsistent no_hit and first-hit outcome")
        # The extractor also reports the legacy position on its zero-inclusive input.
        expected = hit
        if row.get("hit_index_grid") == "input" and climatology is not None:
            expected = 0 if zero else (None if hit is None else hit + 1)
        if (row.get("positive_hit_index", hit) != hit
                or row.get("hit_index", expected) != expected
                or ("first_hit_budget" in row and row["first_hit_budget"] != outcome["first_hit_budget"])):
            raise ValueError("Inconsistent hit_index and first_hit_budget on the positive grid")
    return dict(row, effective_budgets=g, hit_index=hit, hit_index_grid="positive",
                positive_hit_index=hit, climatology_passed=climatology, climatology_hit=zero,
                observation_endpoint=endpoint)


def _loss(g, j, log_p, achievability, expected_log_budget):
    hit = j < len(g)
    gap = achievability - float(hit)
    error = expected_log_budget - log(g[j]) if hit else np.nan
    return -log_p[j], gap ** 2, error, gap


def _macro(rows, losses, indices):
    """Equal weight per parent. For log count, average within hit-bearing parents."""
    by_parent = {}
    for i in indices:
        by_parent.setdefault(rows[i]["parent_group"], []).append(i)
    parent_scores, parent_errors = [], []
    n_hits = 0
    for group in by_parent.values():
        values = losses[group]
        parent_scores.append(values[:, [0, 1, 3]].mean(axis=0))
        hits = values[[rows[i]["hit_index"] is not None for i in group], 2]
        n_hits += len(hits)
        if len(hits):
            parent_errors.append((np.abs(hits).mean(), (hits ** 2).mean()))
    nll, brier, gap = np.mean(parent_scores, axis=0)
    mae, mse = np.mean(parent_errors, axis=0) if n_hits else (None, None)
    return dict(proper_log_score=float(nll), achievability_brier=float(brier),
                mean_log_likelihood=-float(nll), calibration_gap=float(gap),
                log_budget_mae=None if not n_hits else float(mae),
                log_budget_rmse=None if not n_hits else float(np.sqrt(mse)),
                n_observations=len(indices), n_hits=n_hits, n_parents=len(by_parent))


_METRICS = ("proper_log_score", "achievability_brier", "mean_log_likelihood", "calibration_gap",
            "log_budget_mae", "log_budget_rmse")


def _difference(a, b):
    return {k: a[k] - b[k] if a[k] is not None and b[k] is not None else None for k in _METRICS}


def evaluate_scaling_protocol(rows, split="l0l1_to_l2", *, features=None, mode=None,
                              group_effects=(), l2_reg=0.1, endpoint="first_hit",
                              require_thinning_provenance=None, strict_confirmation=False,
                              allow_conditional_windows=frozenset()):
    """Fit both paths and all nulls independently in each outer training fold.

    Each row supplies parent_group, positive budgets, features, and hit_index or
    errors, eps_ratio and baseline_scale. Use level (L0/L1/L2), provider or domain
    for the corresponding split. family defaults to parent_group. Deltas are model
    minus null. Influence is the change in held-out scores after omitting a family,
    keeping the original out-of-sample predictions fixed.

    Extrapolation requires explicit boolean is_l2_derived_thinning by default.
    Strict confirmation checks the registered window and reported exposure statuses.
    Zero-sensor successes are reported separately from the positive-budget fits.
    """
    _validate_predictors(features, group_effects)
    if require_thinning_provenance is None:
        require_thinning_provenance = split == "l0l1_to_l2"
    rows = [_normalize_evaluation(r) for r in rows]
    folds = list(_folds(rows, split))
    if not folds:
        raise ValueError("Empty split")
    for _, train, test in folds:
        mode = _check_split([rows[i] for i in train], [rows[i] for i in test], split, mode,
                            require_thinning_provenance, strict_confirmation, allow_conditional_windows)
    observations = [_observation(r, endpoint) for r in rows]
    zero_hits = [i for i, r in enumerate(observations) if r["climatology_hit"]]
    losses, partitions, scored = {}, [], []
    for held, train_ids, test_ids in folds:
        train_ids = [i for i in train_ids if not observations[i]["climatology_hit"]]
        test_ids = [i for i in test_ids if not observations[i]["climatology_hit"]]
        partition = dict(held_out=held, train_indices=train_ids, test_indices=test_ids,
                         unseen_hazard_steps=[])
        partitions.append(partition)
        if not test_ids:
            continue
        train = [observations[i] for i in train_ids]
        test = [observations[i] for i in test_ids]
        models = _fit_models(train, features=features, group_effects=group_effects, l2_reg=l2_reg)
        grids = _grids(test, None)
        partition.update(unseen_hazard_steps=models["path_a"].unseen_steps(grids),
                         features=models["path_b"].features,
                         matches_size_only_null=models["path_b"].matches_size_only_null_)
        events = _events(test, None, grids)
        for name, model in models.items():
            if name not in losses:
                losses[name] = np.full((len(rows), 4), np.nan)
            log_p = model._log_probabilities(model._design(test), grids)
            summary = _summaries(log_p, grids)
            losses[name][test_ids] = [
                _loss(g, j, p, a, e) for g, j, p, a, e in zip(
                    grids, events, log_p, summary["achievability"], summary["expected_log_budget"],
                    strict=True)
            ]
        scored.extend(test_ids)

    return _report(observations, split, mode, endpoint, partitions, losses, scored, zero_hits)


def _report(observations, split, mode, endpoint, partitions, losses, scored, zero_hits):
    """Parent-macro scores. Calibration gap is predicted minus observed hit rate."""
    def scores(indices):
        return {name: _macro(observations, values, indices) for name, values in losses.items()}

    def deltas(metrics):
        nulls = [name for name in metrics if name.startswith("null_")]
        return {path: {n: _difference(metrics[path], metrics[n]) for n in nulls}
                for path in metrics if path.startswith("path_")}

    overall = scores(scored) if scored else {}
    families = {}
    for i in scored:
        row = observations[i]
        families.setdefault(row.get("family", row["parent_group"]), []).append(i)
    family_deltas, influence = {}, {}
    for family, ids in families.items():
        family_deltas[family] = deltas(scores(ids))
        remaining = sorted(set(scored).difference(ids))
        if remaining:
            reduced = scores(remaining)
            influence[family] = {k: _difference(reduced[k], overall[k]) for k in overall}
        else:
            influence[family] = None
    return dict(split=split, mode=mode, endpoint=endpoint, folds=partitions, metrics=overall,
                climatology_hit_indices=zero_hits,
                deltas=deltas(overall) if scored else {}, family_deltas=family_deltas,
                leave_one_family_influence=influence)


def _canonical_json(value):
    def native(obj):
        if isinstance(obj, (np.generic, np.ndarray)):
            return obj.tolist()
        raise TypeError(f"Cannot freeze {type(obj).__name__}")

    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False,
                      default=native).encode("utf-8")


def canonical_sha256(value):
    return sha256(_canonical_json(value)).hexdigest()


def _model_record(model):
    record = dict(features=model.features, group_effects=model.group_effects,
                  size_field=model.size_field_, prior_mode=model.prior_mode,
                  groups=model.groups_, mean=model.mean_, scale=model.scale_,
                  matches_size_only_null=model.matches_size_only_null_, l2_reg=model.l2_reg,
                  intercept=model.intercept_, beta=model.beta_, sigma=model.sigma_,
                  fixed_size_slope=model.fixed_size_slope)
    if isinstance(model, DiscreteFirstHitHazardModel):
        record.update(risk_budgets=model.risk_budgets_,
                      at_risk_counts=model.at_risk_counts_,
                      supported_count_range=model.supported_count_range_)
    return record


_IDENTITY_FIELDS = (
    "target_id", "row_id", "panel_id", "parent_group", "family", "provider", "domain",
    "dataset", "dataset_id", "fold_id", "fold", "split", "metric", "endpoint",
    "ladder_id", "unit", "variable", "level", "placement", "rotation", "n_candidates",
    "n_supported", "raw_roster_count", "installation_capacity", "held_site_ids",
    "supported_site_ids", "installation_order", "descriptor_sha256", "mask_rule_id",
    "partition_commitment_sha256", "window_id", "window_start", "window_end", "evaluation_labels",
    "exposure_status", "embargo_status", "status", "zero_anchor", "source", "station_id",
    "reach_id", "alias", "alias_component", "physical_alias_component",
    "physical_station_ids", "alias_components", "provider_ids", "reach_ids",
    "role", "candidate_site_ids", "original_embargo_status", "roster_sha256",
    "is_l2_derived_thinning", "d_eff", "c_sigma", "missing_rate",
)


def _check_target_identities(rows, split, endpoint):
    """Require one ordered forecast per target within this prospective fold."""
    ids, keys = set(), set()
    for row in rows:
        if ("metric" in row) != ("metric" in rows[0]):
            raise ValueError("Supply metric on all targets or none")
        if row.get("split", split) != split or row.get("endpoint", endpoint) != endpoint:
            raise ValueError("Target split or endpoint disagrees with frozen protocol")
        key = (split, endpoint) + tuple(row.get(k) for k in (
            "fold_id", "fold", "target_id", "row_id", "panel_id", "variable", "window_start",
            "window_end", "metric", "placement", "rotation", "eps_ratio"))
        if key in keys or ("target_id" in row and row["target_id"] in ids):
            raise ValueError("Duplicate target identity in frozen prediction export")
        keys.add(key)
        if "target_id" in row:
            ids.add(row["target_id"])


def _normalize_evaluation(row):
    """Resolve producer names before split checks, response filtering and scoring."""
    result = dict(row)
    if "metric" in row:
        result["metric"] = _canonical_metric(row["metric"])
    if "is_l2_derived_thinning" in row and not isinstance(row["is_l2_derived_thinning"], (bool, np.bool_)):
        raise ValueError("Expected explicit boolean is_l2_derived_thinning")

    def bind(key, value):
        if key in result and not np.array_equal(result[key], value):
            raise ValueError(f"Conflicting evaluation identity for {key}")
        result[key] = value

    if "val_date_range" in row:
        dates = row["val_date_range"]
        if np.shape(dates) != (2,):
            raise ValueError("Expected val_date_range with start and end")
        bind("window_start", dates[0])
        bind("window_end", dates[1])
    for native, key in (("val_start", "window_start"), ("val_end", "window_end"),
                        ("panel", "panel_id")):
        if native in row:
            bind(key, row[native])
    if row.get("station_id") is not None:
        result["station_id"] = exposure_ledger._station_key(row, row["station_id"])

    def stations(ids):
        return sorted(exposure_ledger._physical_station_key(row, sid) for sid in ids)

    if "physical_station_ids" in row:
        result["physical_station_ids"] = stations(row["physical_station_ids"])
    if "site_ids" in row:
        bind("physical_station_ids", stations(row["site_ids"]))
    elif "physical_station_ids" not in row and "held_site_ids" in row:
        result["physical_station_ids"] = stations(row["held_site_ids"])
    # A provider alias can identify a different registry. Keep its set separate
    # from resolved crosswalk components and from the river reach identifiers.
    for key in ("alias_components", "provider_ids", "reach_ids"):
        if key in row:
            result[key] = sorted(set(exposure_ledger._member_ids(row, key)))
    return result


def _service_thresholds(row, metrics, eps_ratios):
    """Use the same training scale for a projected curve and its blind forecast."""
    if eps_ratios is None:
        eps_ratios = (row["eps_ratio"],) if "eps_ratio" in row else _EPS_RATIOS
    for metric in metrics:
        service = project_service_curve(row, metric)
        for ratio in eps_ratios:
            yield dict(service, eps_ratio=ratio, eps_abs=float(ratio * service["baseline_scale"]))


def split_canonical_service_curves(curves, *, metrics=_SERVICES, eps_ratios=None, panel_meta=None):
    """Expand mechanistic curves by service and threshold, retaining placement and draw.

    A curve's own ratio is used when available, otherwise both registered ratios
    are emitted. Metadata can describe one panel or be keyed by panel ID.
    """
    panel_meta = panel_meta or {}
    rows = []
    for curve in curves:
        panel = curve.get("panel_id", curve.get("panel"))
        meta = panel_meta.get(panel, panel_meta)
        row = dict(curve)
        for key in ("panel_id", "level", "parent_group", "family", "dataset", "provider", "domain",
                    "unit", "variable", "window_start", "window_end", "window_id", "ladder_id",
                    "is_l2_derived_thinning", "exposure_status", "embargo_status",
                    "original_embargo_status", "raw_roster_count", "mask_rule_id"):
            if key in meta:
                row.setdefault(key, meta[key])
        if row.get("level") in ("L0", "L1") and "site_ids" in meta:
            row.setdefault("site_ids", meta["site_ids"])
        rows.extend(_service_thresholds(row, metrics, eps_ratios))
    return rows


def expand_descriptor_targets(exported, *, metrics=_SERVICES, placements=_PLACEMENTS,
                              eps_ratios=_EPS_RATIOS):
    """Expand a Stage 3B CLI export, panel export or rotation list in scoring order."""
    if isinstance(exported, Mapping):
        panels = exported["panels"].values() if "panels" in exported else [exported]
        exported = (rotation for panel in panels for rotation in panel["rotations"])
    metrics = tuple(map(_canonical_metric, metrics))
    rows = []
    for rotation in exported:
        row = {key: value for key, value in rotation.items() if not _is_outcome(key)}
        orders = row.pop("installation_order")
        if "equal_site_standardized" in metrics and "standardized_baseline_scale" not in row:
            raise ValueError("Dual curves require standardized_baseline_scale")
        for placement in placements:
            target = dict(row, placement=placement, installation_order=list(orders[placement]),
                          zero_anchor=0)
            rows.extend(_service_thresholds(target, metrics, eps_ratios))
    return rows


def build_outcome_records(mechanistic_result, panel_meta, *, metrics=_SERVICES,
                          placements=_PLACEMENTS, eps_ratios=_EPS_RATIOS, roster=None,
                          partition_commitment_sha256=None):
    """Select scored designs and prepare single-service outcomes for frozen scoring."""
    curves = [row for row in mechanistic_result["canonical_curves"] if row["placement"] in placements]
    rows = split_canonical_service_curves(curves, panel_meta=panel_meta,
                                         metrics=metrics, eps_ratios=eps_ratios)
    for row in rows:
        expected = {}
        if roster is not None:
            target = roster["prior_use_crosswalk"][row["panel_id"]]
            expected.update(role=target["role"], roster_sha256=roster["roster_sha256"])
        if partition_commitment_sha256 is not None:
            expected["partition_commitment_sha256"] = partition_commitment_sha256
        for key, value in expected.items():
            if row.setdefault(key, value) != value:
                raise ValueError(f"Mechanistic curve disagrees with committed {key}")
    return rows


def _check_threshold(row, frozen):
    if "eps_abs" in row and "eps_abs" in frozen and row["eps_abs"] != frozen["eps_abs"]:
        raise ValueError("Outcome disagrees with frozen eps_abs")
    if (("eps_ratio" in frozen or "metric" in frozen)
            and row.get("eps_ratio") != frozen.get("eps_ratio")):
        raise ValueError("Outcome disagrees with frozen eps_ratio")
    if "baseline_scale" in frozen and row.get("baseline_scale") != frozen["baseline_scale"]:
        raise ValueError("Outcome disagrees with frozen baseline_scale")
    if "eps_abs" not in frozen:
        if "errors" in row:
            raise ValueError("Scoring errors requires a frozen eps_abs")
        return
    if "eps_ratio" in row:
        if "baseline_scale" not in row or not np.isclose(
                row["eps_ratio"] * row["baseline_scale"], frozen["eps_abs"], rtol=1e-12, atol=1e-12):
            raise ValueError("eps_ratio and baseline_scale disagree with frozen eps_abs")


def export_frozen_predictions(train_rows, target_descriptor_rows, *, split="l0l1_to_l2",
                              model_spec=None, require_thinning_provenance=True,
                              strict_confirmation=False, allow_conditional_windows=frozenset(),
                              mode=None):
    """Fit a single prospective fold and freeze all conditional positive-grid forecasts.

    model_spec may supply features, group_effects, l2_reg and endpoint. Supply
    target descriptors in scoring order. Evaluation labels
    participate in split and identity checks only. Validation responses are
    discarded before constructing the prediction design.
    """
    train = [_normalize_evaluation(r) for r in train_rows]
    descriptors = [_normalize_evaluation(r) for r in target_descriptor_rows]
    for key in _SLICE_KEYS:
        targets = {r.get(key) for r in descriptors}
        training = {r.get(key) for r in train}
        if key != "metric":
            training.discard(None)
            if targets == {None}:
                targets.clear()
        if len(training | targets) > 1:
            raise ValueError(f"Training and targets must share one {key}. "
                             "Use export_frozen_predictions_suite for multiple slices")
    mode = _check_split(train, descriptors, split, mode, require_thinning_provenance,
                        strict_confirmation, allow_conditional_windows)
    # Project only the training scales. Hidden curves must never be compared or
    # used to choose a service, even if a producer supplied both curves.
    targets = [project_service_curve({k: v for k, v in row.items() if not _is_outcome(k)})
               for row in descriptors]
    spec = dict(model_spec or {})
    endpoint = spec.pop("endpoint", targets[0].get("endpoint", "first_hit"))
    _check_target_identities(targets, split, endpoint)
    # Keep the full panel for exposure checks above. Only observed services can
    # yield a climatology hit, a positive-grid hit or a censoring event.
    observations, train_ids, train_unestimable, train_zero_hits = [], [], [], []
    for i, row in enumerate(train):
        service = project_service_curve(row)
        if service.get("unestimable_service") is True:
            train_unestimable.append(i)
            continue
        observation = _observation(service, endpoint)
        if observation["climatology_hit"]:
            train_zero_hits.append(i)
        else:
            train_ids.append(i)
            observations.append(observation)
    if not train_ids:
        raise ValueError("No estimable positive-grid training observations remain after excluding "
                         "unestimable and zero-hit rows")
    grids = []
    predictions = []
    for row, descriptor in zip(targets, descriptors, strict=True):
        source_grid = _row_grid(row)
        grid = _budgets(source_grid, allow_zero=True)
        if grid[0] == 0:
            if "effective_budgets" in row or "positive_budgets" in row or len(grid) == 1:
                raise ValueError("Expected positive effective_budgets")
            grid = grid[1:]
        grids.append(grid)
        prediction = {key: row[key] for key in _IDENTITY_FIELDS if key in row}
        if "evaluation_labels" in descriptor:
            prediction["evaluation_labels"] = descriptor["evaluation_labels"]
        for key in ("eps_ratio", "baseline_scale", "eps_abs"):
            if key in row:
                prediction[key] = row[key]
        if "eps_ratio" in row and "baseline_scale" in row:
            threshold = float(row["eps_ratio"] * row["baseline_scale"])
            if not np.isclose(row.get("eps_abs", threshold), threshold, rtol=1e-12, atol=1e-12):
                raise ValueError("Inconsistent target eps_abs")
            prediction.setdefault("eps_abs", threshold)
        budgets = list(row.get("budgets", source_grid))
        if "budgets" not in row and row.get("zero_anchor") == 0:
            budgets.insert(0, 0)
        if budgets != grid.tolist() and budgets != [0, *grid]:
            raise ValueError("Target budgets disagree with effective_budgets")
        prediction.update(budgets=budgets, effective_budgets=grid.tolist(), models={})
        predictions.append(prediction)
    models = _fit_models(observations, **spec)
    hazard = models["path_a"]
    fold = dict(train_total_count=len(train), train_unestimable_indices=train_unestimable,
                train_unestimable_count=len(train_unestimable),
                train_estimable_count=len(train) - len(train_unestimable),
                train_zero_hit_indices=train_zero_hits, train_indices=train_ids,
                train_parents=[train[i]["parent_group"] for i in train_ids],
                test_indices=list(range(len(targets))), unseen_hazard_steps=hazard.unseen_steps(grids),
                features=hazard.features, matches_size_only_null=hazard.matches_size_only_null_)
    for name, model in models.items():
        log_p = model._log_probabilities(model._design(targets), grids)
        summary = _summaries(log_p, grids)
        for i, p in enumerate(log_p):
            # Retain log masses for exact scoring even when exp(p) underflows.
            predictions[i]["models"][name] = dict(
                probabilities=np.exp(p[:-1]), no_hit_probability=np.exp(p[-1]),
                log_probabilities=p, achievability=summary["achievability"][i],
                expected_log_budget=summary["expected_log_budget"][i],
            )
    payload = dict(split=split, mode=mode, endpoint=endpoint, fold=fold,
                   zero_action_policy="exclude_observed_zero_successes_from_positive_scores",
                   models={name: _model_record(model) for name, model in models.items()},
                   predictions=predictions)
    encoded = _canonical_json(payload)
    return dict(json.loads(encoded), freeze_sha256=sha256(encoded).hexdigest())


def _verify_freeze_digest(payload, expected_freeze_sha256):
    if not isinstance(payload, Mapping):
        raise ValueError("Expected frozen prediction payload")
    frozen = dict(payload)
    digest = frozen.pop("freeze_sha256", None)
    if expected_freeze_sha256 is not None and digest != expected_freeze_sha256:
        raise ValueError("freeze_sha256 does not match expected_freeze_sha256")
    if digest != canonical_sha256(frozen):
        raise ValueError("Invalid freeze_sha256")
    return digest


def verify_frozen_predictions(payload, *, expected_freeze_sha256=None):
    """Return the committed target records for validation access, without fitting or scoring."""
    _verify_freeze_digest(payload, expected_freeze_sha256)
    predictions = []
    for part in payload.get("slices", [payload]):
        if part is not payload:
            _verify_freeze_digest(part, None)
        if not part.get("predictions"):
            raise ValueError("Expected frozen predictions for each slice")
        predictions.extend(part["predictions"])
    if not predictions:
        raise ValueError("Empty frozen prediction suite")
    return predictions


def score_frozen_predictions(frozen_payload, observed_target_outcomes, *, expected_freeze_sha256=None):
    """Verify identity and grids before scoring, without refitting.

    Supply the independently retained digest to bind the expected forecast.
    Repeat the frozen identity fields on each outcome. Labelled services require
    raw errors including the zero-sensor observation. The frozen absolute
    threshold governs even when the ratio and scale reproduce it only to tolerance.
    """
    frozen = frozen_payload
    digest = _verify_freeze_digest(frozen, expected_freeze_sha256)
    predictions = frozen["predictions"]
    _check_target_identities(predictions, frozen["split"], frozen["endpoint"])
    outcomes = list(observed_target_outcomes)
    if len(outcomes) != len(predictions):
        raise ValueError("Expected one outcome per frozen target")
    observations, scored, zero_hits, unestimable = [], [], [], []
    for i, (pred, outcome) in enumerate(zip(predictions, outcomes, strict=True)):
        metadata = {k: v for k, v in pred.items() if k != "models"}
        outcome = _normalize_evaluation(outcome)
        # A labelled outcome may repeat the already projected service scale.
        # Only the frozen scale can resolve this alias when both curves are supplied.
        if (outcome.get("metric") == metadata.get("metric") == "equal_site_standardized"
                and "errors" in outcome and "standardized_errors" in outcome and "physical_errors" in outcome
                and "baseline_scale" in metadata and outcome.get("baseline_scale") == metadata["baseline_scale"]):
            outcome.setdefault("standardized_baseline_scale", metadata["baseline_scale"])
        outcome = project_service_curve(outcome)
        if outcome.get("metric") != metadata.get("metric"):
            raise ValueError("Outcome disagrees with frozen metric")
        _check_threshold(outcome, metadata)
        for key in _IDENTITY_FIELDS:
            if (key in metadata) != (key in outcome) or (
                    key in metadata and not np.array_equal(metadata[key], outcome[key])):
                raise ValueError(f"Outcome disagrees with frozen {key}")
        if "metric" in metadata:
            if "errors" not in outcome:
                raise ValueError("Scoring a frozen service requires raw errors")
            if metadata["budgets"][0] != 0 and metadata.get("zero_anchor") != 0:
                raise ValueError("Scoring a frozen service requires a zero-sensor observation")
        if not any(k in outcome for k in ("budgets", "positive_budgets", "effective_budgets")):
            raise ValueError("Missing outcome budgets")
        for key in ("budgets", "positive_budgets", "effective_budgets"):
            expected = metadata["budgets" if key == "budgets" else "effective_budgets"]
            if key in outcome and not np.array_equal(expected, outcome[key]):
                raise ValueError(f"Outcome disagrees with frozen {key}")
        row = {**outcome, **metadata}
        if row.get("unestimable_service"):
            if "errors" in row and np.shape(row["errors"]) != np.shape(_curve_budgets(row)):
                raise ValueError("Expected one error per frozen budget")
            unestimable.append(i)
        else:
            row = _observation(row, frozen["endpoint"], frozen_eps_abs=metadata.get("eps_abs"))
            if row["climatology_hit"]:
                zero_hits.append(i)
            else:
                scored.append(i)
        observations.append(row)

    losses = {name: np.full((len(predictions), 4), np.nan) for name in frozen["models"]}
    # Only observed positive-grid outcomes have a hit or a censoring event.
    grids = _grids(observations, None)
    events = _events([observations[i] for i in scored], None, [grids[i] for i in scored])
    for i, event in zip(scored, events, strict=True):
        for name, p in predictions[i]["models"].items():
            losses[name][i] = _loss(grids[i], event, p["log_probabilities"],
                                    p["achievability"], p["expected_log_budget"])
    fold = dict(frozen["fold"], test_indices=scored,
                unseen_hazard_steps=[frozen["fold"]["unseen_hazard_steps"][i] for i in scored])
    report = _report(observations, frozen["split"], frozen["mode"], frozen["endpoint"],
                     [fold], losses, scored, zero_hits)
    if unestimable and not scored:
        report["metrics"] = {name: dict(dict.fromkeys(_METRICS), n_observations=0, n_hits=0, n_parents=0)
                             for name in losses}
    return dict(report, freeze_sha256=digest, n_targets=len(predictions),
                n_estimable=len(scored) + len(zero_hits), n_unestimable=len(unestimable),
                unestimable_indices=unestimable, n_zero_hits=len(zero_hits), n_scored=len(scored))


def _group_slices(rows, keys):
    groups = {}
    for item in rows:
        row = dict(item)
        for key in keys:
            if row.get(key) is None:
                raise ValueError(f"Missing {key} for frozen prediction slice")
        row["metric"] = _canonical_metric(row["metric"])
        groups.setdefault(tuple(row[key] for key in keys), []).append(row)
    return groups


def export_frozen_predictions_suite(train_rows, target_descriptor_rows, *, slice_keys=_SLICE_KEYS,
                                    **options):
    """Fit each requested service, placement and threshold separately and bind their forecasts."""
    keys = tuple(slice_keys)
    if not set(_SLICE_KEYS).issubset(keys):
        raise ValueError("slice_keys must include metric, placement and eps_ratio")
    train = _group_slices(train_rows, keys)
    targets = _group_slices(target_descriptor_rows, keys)
    if not targets:
        raise ValueError("Empty target descriptor suite")
    if missing := targets.keys() - train.keys():
        raise ValueError(f"No matching training rows for target slices {missing}")
    slices = [export_frozen_predictions(train[key], rows, **options) for key, rows in targets.items()]
    suite = dict(slice_keys=list(keys), slices=slices)
    return dict(suite, freeze_sha256=canonical_sha256(suite))


def score_frozen_predictions_suite(frozen_suite, observed_target_outcomes, *,
                                   expected_freeze_sha256=None):
    """Score without refitting. Suite indices count targets in flattened frozen slice order."""
    digest = _verify_freeze_digest(frozen_suite, expected_freeze_sha256)
    keys = frozen_suite["slice_keys"]
    outcomes = _group_slices(observed_target_outcomes, keys)
    reports, unestimable = [], []
    totals = dict(n_targets=0, n_estimable=0, n_unestimable=0, n_zero_hits=0, n_scored=0)
    for part in frozen_suite["slices"]:
        key = tuple(part["predictions"][0][name] for name in keys)
        if key not in outcomes:
            raise ValueError(f"Missing outcomes for frozen slice {key}")
        report = score_frozen_predictions(part, outcomes.pop(key),
                                          expected_freeze_sha256=part["freeze_sha256"])
        unestimable.extend(totals["n_targets"] + i for i in report["unestimable_indices"])
        for field in totals:
            totals[field] += report[field]
        reports.append(dict(report, slice=dict(zip(keys, key, strict=True))))
    if outcomes:
        raise ValueError(f"Unexpected outcome slices {list(outcomes)}")
    return dict(slice_keys=keys, slices=reports, freeze_sha256=digest,
                unestimable_indices=unestimable, **totals)
