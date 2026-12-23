"""Phase 2C scaling on the actual ordered budgets available to each network.

Models accept records with positive `budgets` (or the grid's `effective_budgets`)
and `hit_index` (None for no hit), or a numeric feature matrix and explicit hit
indices and grid. A grid can be shared or supplied per row. The zero-sensor
climatology is a separate diagnostic. By default log_n is log(n_supported).
"""

from collections.abc import Mapping
from decimal import Decimal
from math import ceil, floor, log

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit, log_expit, logsumexp
from scipy.stats import norm

PRIMARY_FEATURE_SETS = (("log_n",), ("log_n", "log_d_eff"), ("log_n", "log_d_eff", "c_sigma"))
STRUCTURAL_FEATURES = (*PRIMARY_FEATURE_SETS[-1], "missing_rate")
SENSITIVITY_FEATURES = (*STRUCTURAL_FEATURES, "effective_var_support_frac", "matched_horizon_flag")


def canonical_budget_grid(
    n_supported_candidates: int,
    fractions=(0.05, 0.10, 0.20, 0.30, 0.50, 0.70),
    abs_anchors=(0, 5, 10, 20, 40),
    rounding="floor",
    *,
    include_zero=True,
    n_nominal=None,
    n_supported=None,
):
    """Count duplicate positive caps after excluding anchors outside the candidate pool."""
    n = max(0, int(n_supported_candidates))
    supported = n if n_supported is None else int(n_supported)
    nominal = supported if n_nominal is None else int(n_nominal)
    if not n <= supported <= nominal:
        raise ValueError("Expected n_candidates <= n_supported <= n_nominal")
    if rounding not in ("floor", "ceil"):
        raise ValueError("rounding must be floor or ceil")
    round_cap = floor if rounding == "floor" else ceil
    # Decimal fractions avoid losing one sensor at exact boundaries such as 0.70 * 90.
    caps = [round_cap(Decimal(str(f)) * n) for f in fractions]
    caps.extend(abs_anchors)
    positive = [int(b) for b in caps if 0 < b <= n]
    budgets = sorted(set(positive))
    status = "ok" if budgets else "unestimable_no_positive_budget"
    return dict(
        status=status if n else "unestimable_zero_candidates",
        n_nominal=nominal, n_supported=supported, n_candidates=n,
        effective_budgets=budgets, zero_anchor=0 if include_zero else None,
        collapsed_duplicate_caps=len(positive) - len(budgets),
        max_budget_cap=max(budgets, default=0), rounding=rounding,
    )


def _budgets(values, *, allow_zero=False):
    b = np.asarray(values, dtype=float)
    if (b.ndim != 1 or not b.size or not np.isfinite(b).all()
            or b[0] < 0 or np.any(np.diff(b) <= 0)):
        raise ValueError("Expected distinct increasing nonnegative budgets")
    if not allow_zero and b[0] == 0:
        raise ValueError("Use positive budgets for scaling and keep climatology separate")
    return b


def extract_first_hit_outcome(budgets, errors, eps_ratio, baseline_scale):
    """First passage and the beginning of the final passing suffix, without smoothing."""
    b = _budgets(budgets, allow_zero=True)
    errors = np.asarray(errors, dtype=float)
    eps_abs = float(eps_ratio * baseline_scale)
    if errors.shape != b.shape or not np.isfinite(errors).all() or not np.isfinite(eps_abs):
        raise ValueError("Each budget needs a finite error and threshold")
    passed = errors <= eps_abs
    first = int(passed.argmax()) if passed.any() else None
    last_failure = int(np.flatnonzero(~passed)[-1]) if not passed.all() else -1
    return dict(
        eps_abs=eps_abs, hit_index=first, no_hit=first is None, floor_hit=first == 0,
        first_hit_budget=None if first is None else budgets[first],
        nonmonotone_after_hit=first is not None and last_failure > first,
        sustained_hit_budget=budgets[last_failure + 1] if passed[-1] else None,
    )


def _feature(row, name):
    if name == "effective_var_support_frac":
        return float(row["n_supported"]) ** -float(row["c_sigma"])
    if name in row:
        return row[name]
    if name == "log_n":
        return log(row["n_supported"])
    if name == "log_d_eff":
        return log(row["d_eff"])
    raise ValueError(f"Missing feature {name}")


def _row_grid(row):
    return row["effective_budgets"] if "effective_budgets" in row else row["budgets"]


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
        if j is not None and (not isinstance(j, (int, np.integer)) or not 0 <= j < len(g)):
            raise ValueError("hit_index must index an observed budget or be None")
        indices.append(len(g) if j is None else j)
    return np.asarray(indices)


def _optimize(objective, initial, *, jac=False, bounds=None):
    result = minimize(objective, initial, method="L-BFGS-B", jac=jac, bounds=bounds,
                      options={"maxiter": 1000, "maxls": 50})
    if not result.success or not np.isfinite(result.fun):
        raise RuntimeError(f"Scaling fit failed: {result.message}")
    return result.x


class _ScalingModel:
    """Learn normalization and optional ridge group intercepts inside the training fold."""

    def __init__(self, features=("log_n",), *, l2_reg=0.1, group_effects=()):
        if not np.isfinite(l2_reg) or l2_reg <= 0:
            raise ValueError("l2_reg must be positive")
        self.features = tuple(features)
        self.group_effects = tuple(group_effects)
        self.l2_reg = l2_reg

    def _design(self, X, *, fit=False):
        if isinstance(X[0], Mapping):
            values = np.asarray([[_feature(r, f) for f in self.features] for r in X], float)
        else:
            values = np.asarray(X, float)
            if values.ndim == 1:
                values = values[:, None]
            if values.shape != (len(X), len(self.features)) or self.group_effects:
                raise ValueError("Use one column per feature and supply group labels in records")
        if not np.isfinite(values).all():
            raise ValueError("Scaling features must be finite")
        if fit:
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
        grids = _grids(X, grid)
        events = _events(X, hit_indices, grids)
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
        grids = _grids(X, grid)
        events = _events(X, hit_indices, grids)
        log_p = self._log_probabilities(self._design(X), grids)
        return -float(np.mean([p[j] for p, j in zip(log_p, events, strict=True)]))


def _summaries(log_p, grids):
    achievable, expected = [], []
    for p, g in zip(log_p, grids, strict=True):
        achievable.append(-np.expm1(p[-1]))
        expected.append(np.exp(p[:-1] - logsumexp(p[:-1])) @ np.log(g))
    return dict(achievability=np.asarray(achievable), expected_log_budget=np.asarray(expected))


class DiscreteFirstHitHazardModel(_ScalingModel):
    """Path A. One intercept per ordered step and a shared covariate slope."""

    def _fit(self, x, events, grids):
        sizes = np.array([len(g) for g in grids])
        steps = np.arange(sizes.max())
        at_risk = (steps < sizes[:, None]) & (steps <= events[:, None])
        hit = steps == events[:, None]

        def objective(theta):
            a, beta = theta[:len(steps)], theta[len(steps):]
            z = a + (x @ beta)[:, None]
            loss = np.logaddexp(0, np.where(hit, -z, z))[at_risk].sum()
            residual = (expit(z) - hit) * at_risk
            grad = np.r_[residual.sum(axis=0), x.T @ residual.sum(axis=1)]
            return loss + 0.5 * self.l2_reg * (theta @ theta), grad + self.l2_reg * theta

        params = _optimize(objective, np.zeros(len(steps) + x.shape[1]), jac=True)
        self.alpha_, self.beta_ = params[:len(steps)], params[len(steps):]

    def _log_probabilities(self, x, grids):
        # A step absent from the entire fold has its ridge optimum at zero.
        extra = max(0, max(map(len, grids)) - len(self.alpha_))
        alpha = np.pad(self.alpha_, (0, extra))
        out = []
        for eta, g in zip(x @ self.beta_, grids, strict=True):
            z = alpha[:len(g)] + eta
            survival = np.r_[0., np.cumsum(log_expit(-z))]
            out.append(np.r_[log_expit(z) + survival[:-1], survival[-1]])
        return out


def _log_interval(lo, hi):
    """Log normal mass on (lo, hi], including either infinite endpoint."""
    # Subtract survival probabilities in the upper tail to avoid two CDFs near 1.
    upper_tail = lo >= 0
    large = np.where(upper_tail, norm.logsf(lo), norm.logcdf(hi))
    small = np.where(upper_tail, norm.logsf(hi), norm.logcdf(lo))
    return large + np.log(-np.expm1(np.minimum(small - large, -np.finfo(float).tiny)))


class CensoredAFTScalingModel(_ScalingModel):
    """Path B. Log-normal interval likelihood, with no separate achievability term.

    A fixed size slope constrains the location to intercept + slope * log_n.
    """

    def __init__(self, features=("log_n",), *, l2_reg=0.1, group_effects=(),
                 fixed_size_slope=None):
        super().__init__(features, l2_reg=l2_reg, group_effects=group_effects)
        if fixed_size_slope is not None and (self.features != ("log_n",) or group_effects):
            raise ValueError("A fixed size comparator requires log_n alone")
        self.fixed_size_slope = fixed_size_slope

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

        def objective(theta):
            mu = center + theta[0] + offset + x @ theta[1:-1]
            sigma = np.exp(theta[-1])
            lo, hi = (lower - mu) / sigma, (upper - mu) / sigma
            lp = _log_interval(lo, hi)
            # Boundary densities divided by interval mass, evaluated in log space.
            left, right = np.exp(norm.logpdf([lo, hi]) - lp)
            d_mu = (right - left) / sigma
            d_log_s = np.where(np.isfinite(hi), hi, 0.) @ right
            d_log_s -= np.where(np.isfinite(lo), lo, 0.) @ left
            grad = np.r_[d_mu.sum(), x.T @ d_mu, d_log_s]
            return -lp.sum() + 0.5 * self.l2_reg * (theta @ theta), grad + self.l2_reg * theta

        bounds = [(None, None)] * (x.shape[1] + 1) + [(-8., 6.)]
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
            out.append(_log_interval(np.r_[-np.inf, z], np.r_[z, np.inf]))
        return out


def fit_null_comparators(X, hit_indices=None, grid=None, *, l2_reg=0.1):
    """Fit three log-normal comparators to training records or a log_n column."""
    slopes = {"null_const_frac": 1., "null_const_count": 0., "null_size_only": None}
    return {
        name: CensoredAFTScalingModel(l2_reg=l2_reg, fixed_size_slope=slope).fit(
            X, hit_indices, grid
        )
        for name, slope in slopes.items()
    }


def _folds(rows, split):
    if split == "l0l1_to_l2":
        train = [i for i, r in enumerate(rows) if r["level"] in ("L0", "L1")]
        if any(rows[i].get("is_l2_derived_thinning", False) for i in train):
            raise ValueError("L2-derived thinning leakage detected")
        test = [i for i, r in enumerate(rows) if r["level"] == "L2"]
        if len(train) + len(test) != len(rows):
            raise ValueError("Expected L0, L1 or L2")
        yield "L2", train, test
        return
    keys = {"lopo": "parent_group", "loprovider": "provider", "lodo": "domain"}
    if split not in keys:
        raise ValueError(f"Unknown split {split}")
    labels = [r[keys[split]] for r in rows]
    for held in dict.fromkeys(labels):
        yield (held, [i for i, v in enumerate(labels) if v != held],
               [i for i, v in enumerate(labels) if v == held])


def _observation(row, endpoint):
    """Select the same operational endpoint for every model in a comparison."""
    g = _row_grid(row)
    outcome = row
    if "errors" in row:
        outcome = extract_first_hit_outcome(
            g, row["errors"], row["eps_ratio"], row["baseline_scale"]
        )
    if endpoint == "first_hit":
        hit = outcome["hit_index"]
    elif endpoint == "sustained_hit":
        b = outcome["sustained_hit_budget"]
        hit = None if b is None else list(g).index(b)
    else:
        raise ValueError("Use first_hit or sustained_hit")
    return dict(row, hit_index=hit)


def _fold_losses(model, test, grids, events):
    log_p = model._log_probabilities(model._design(test), grids)
    summary = _summaries(log_p, grids)
    losses = []
    for i, (g, j, p) in enumerate(zip(grids, events, log_p, strict=True)):
        hit = j < len(g)
        brier = (summary["achievability"][i] - float(hit)) ** 2
        error = summary["expected_log_budget"][i] - log(g[j]) if hit else np.nan
        losses.append((-p[j], brier, error))
    return losses


def _macro(rows, losses, indices):
    """Equal weight per parent. For log count, average within hit-bearing parents."""
    by_parent = {}
    for i in indices:
        by_parent.setdefault(rows[i]["parent_group"], []).append(i)
    parent_scores, parent_errors = [], []
    n_hits = 0
    for group in by_parent.values():
        values = losses[group]
        parent_scores.append(values[:, :2].mean(axis=0))
        hits = values[[rows[i]["hit_index"] is not None for i in group], 2]
        n_hits += len(hits)
        if len(hits):
            parent_errors.append((np.abs(hits).mean(), (hits ** 2).mean()))
    nll, brier = np.mean(parent_scores, axis=0)
    mae, mse = np.mean(parent_errors, axis=0) if n_hits else (None, None)
    return dict(proper_log_score=float(nll), achievability_brier=float(brier),
                log_budget_mae=None if not n_hits else float(mae),
                log_budget_rmse=None if not n_hits else float(np.sqrt(mse)),
                n_observations=len(indices), n_hits=n_hits, n_parents=len(by_parent))


_METRICS = ("proper_log_score", "achievability_brier", "log_budget_mae", "log_budget_rmse")


def _difference(a, b):
    return {k: a[k] - b[k] if a[k] is not None and b[k] is not None else None for k in _METRICS}


def evaluate_scaling_protocol(rows, split="l0l1_to_l2", *, features=("log_n",),
                              group_effects=(), l2_reg=0.1, endpoint="first_hit"):
    """Fit both paths and all nulls independently in each outer training fold.

    Each row supplies parent_group, positive budgets, features, and hit_index or
    errors, eps_ratio and baseline_scale. Use level (L0/L1/L2), provider or domain
    for the corresponding split. family defaults to parent_group. Deltas are model
    minus null. Influence is the change in held-out scores after omitting a family,
    keeping the original out-of-sample predictions fixed.
    """
    folds = list(_folds(rows, split))
    if not folds or any(not train or not test for _, train, test in folds):
        raise ValueError("Every split requires nonempty training and held-out observations")
    observations = [_observation(r, endpoint) for r in rows]
    losses, partitions, scored = {}, [], []
    for held, train_ids, test_ids in folds:
        train = [observations[i] for i in train_ids]
        test = [observations[i] for i in test_ids]
        opts = dict(features=features, group_effects=group_effects, l2_reg=l2_reg)
        nulls = fit_null_comparators(train, l2_reg=l2_reg)
        models = dict(path_a=DiscreteFirstHitHazardModel(**opts).fit(train),
                      path_b=CensoredAFTScalingModel(**opts).fit(train), **nulls)
        grids = _grids(test, None)
        events = _events(test, None, grids)
        for name, model in models.items():
            if name not in losses:
                losses[name] = np.full((len(rows), 3), np.nan)
            losses[name][test_ids] = _fold_losses(model, test, grids, events)
        partitions.append(dict(held_out=held, train_indices=train_ids, test_indices=test_ids))
        scored.extend(test_ids)

    def scores(indices):
        return {name: _macro(observations, values, indices) for name, values in losses.items()}

    def deltas(metrics):
        return {path: {n: _difference(metrics[path], metrics[n]) for n in nulls}
                for path in ("path_a", "path_b")}

    overall = scores(scored)
    families = {}
    for i in scored:
        families.setdefault(rows[i].get("family", rows[i]["parent_group"]), []).append(i)
    family_deltas, influence = {}, {}
    for family, ids in families.items():
        family_deltas[family] = deltas(scores(ids))
        remaining = sorted(set(scored).difference(ids))
        if remaining:
            reduced = scores(remaining)
            influence[family] = {k: _difference(reduced[k], overall[k]) for k in overall}
        else:
            influence[family] = None
    return dict(split=split, endpoint=endpoint, folds=partitions, metrics=overall,
                deltas=deltas(overall), family_deltas=family_deltas,
                leave_one_family_influence=influence)
