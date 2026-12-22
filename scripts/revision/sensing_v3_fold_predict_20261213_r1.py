"""Pure, single-view V3 retrospective fold predictor. No target responses or file access."""
from __future__ import annotations

from typing import NamedTuple

import numpy as np


VIEWS = ("all_network", "fixed_sentinel")
FULL_MODELS = ("size", "B", "S")
COMMON_MODELS = ("global_median", "domain_median", *FULL_MODELS)
FEATURE_KEYS = ("case_id", "holdout_family", "network_type", "domain", "sentinel_policy",
                "N", "K", "s_tr", "unit", "raw_missing_fraction", "covariance_effective_rank_ratio")


class CaseGrid(NamedTuple):
    family: str
    network: str
    domain: str
    n: int
    capacity: int
    common: tuple[int, ...]
    full_grid_n: int


# Original physical prefixes, not newly rounded percentages. No K-derived extra points in fitting.
# docs/sensing_compressibility_v3_common_grid_20261213.csv; domains from the training-input plan.
GRID = {
    "epa_88101_L1": CaseGrid("EPA", "operational", "air", 76, 63, (2, 4, 8, 11, 15, 23, 38, 53), 11),
    "epa_88101_L2": CaseGrid("EPA", "operational", "air", 312, 272, (6, 16, 31, 47, 62, 94, 156, 218), 11),
    "eea_germany_L0": CaseGrid("EEA", "operational", "air", 146, 131, (3, 7, 15, 22, 29, 44, 73, 102), 12),
    "webtris_m25_L0": CaseGrid("WebTRIS", "operational", "traffic", 743, 668, (15, 37, 74, 111, 149, 223, 372, 520), 16),
    "tamu_load_N1125": CaseGrid("TAMU", "synthetic", "power", 1125, 1012, (23, 56, 113, 169, 225, 338, 563, 788), 11),
    "simbench_power_L0": CaseGrid("SimBench", "synthetic", "power", 1942, 1747, (39, 97, 194, 291, 388, 583, 971, 1359), 16),
}


def split_cases(holdout_family, panel):
    if panel not in ("operational", "with_synthetic"):
        raise ValueError("unknown V3 panel")
    cases = [k for k, g in GRID.items() if panel == "with_synthetic" or g.network == "operational"]
    target = [k for k in cases if GRID[k].family == holdout_family]
    if not target:
        raise ValueError("holdout family not in this panel")
    return [k for k in cases if k not in target], target


def _check_features(case, x):
    g = GRID[case]
    if set(x) != set(FEATURE_KEYS):
        raise ValueError("only training features are allowed for " + case)
    policy = "training_tail" if g.family == "EPA" else "fixed_random"
    if (x["case_id"], x["holdout_family"], x["network_type"], x["domain"], x["N"], x["sentinel_policy"]) != (
            case, g.family, g.network, g.domain, g.n, policy):
        raise ValueError("training identity differs for " + case)
    scale, missing, rank = x["s_tr"], x["raw_missing_fraction"], x["covariance_effective_rank_ratio"]
    if (scale is None or not np.isfinite(scale) or scale <= 0 or missing is None or not 0 <= missing < 1
            or rank is None or not 0 < rank <= 1 + 1e-12 or not 1 <= x["K"] <= g.n):
        raise ValueError("unavailable training feature or normalization for " + case)


def _design(x, budgets, model, domains):
    q = np.asarray(budgets, dtype=float) / x["N"]
    log_q = np.log(q)
    constant = lambda value: np.full_like(q, value)
    terms = {"log_q": log_q, "log_q_squared": log_q**2, "log_N": constant(np.log(x["N"]))}
    if model in ("B", "S"):
        terms["missing"] = constant(x["raw_missing_fraction"])
        terms["rank_ratio"] = constant(x["covariance_effective_rank_ratio"])
        for domain in domains:
            terms["domain:" + domain] = constant(domain == x["domain"])
    if model == "S":
        k = x["K"] / x["N"]
        terms["K_ratio"] = constant(k)
        terms["K_ratio_x_q"] = k * q
    return tuple(terms), np.column_stack(tuple(terms.values()))


def _fit_ridge(names, design, y, weights):
    # Detect constants before centering: weighted arithmetic can turn a constant into tiny noise.
    varying = np.ptp(design, axis=0) > 0
    continuous = np.array([not name.startswith("domain:") for name in names])
    means, scales = np.zeros(len(names)), np.ones(len(names))
    standardize = varying & continuous
    means[standardize] = weights @ design[:, standardize]
    scales[standardize] = np.sqrt(weights @ (design[:, standardize] - means[standardize])**2)
    x = np.column_stack((np.ones(len(y)), ((design - means) / scales)[:, varying]))
    penalty = np.eye(x.shape[1])
    penalty[0, 0] = 0.
    weighted = x.T * weights
    coefficients = np.linalg.solve(weighted @ x + penalty, weighted @ np.log1p(y))
    return dict(terms=list(names), active=varying.tolist(), means=means.tolist(),
                scales=scales.tolist(), coefficients=coefficients.tolist())


def _predict_ridge(fit, design):
    normalized = (design - fit["means"]) / fit["scales"]
    coef = np.asarray(fit["coefficients"])
    return np.maximum(0., np.expm1(coef[0] + normalized[:, fit["active"]] @ coef[1:]))


def nonincreasing(prediction):
    """Equal-weight least-squares projection of predictions on one ordered budget axis."""
    pools = []
    for y in prediction:
        total, count = float(y), 1
        while pools and pools[-1][0] / pools[-1][1] < total / count:
            other_sum, other_count = pools.pop()
            total += other_sum
            count += other_count
        pools.append((total, count))
    return np.array([total / count for total, count in pools for _ in range(count)])


def _query(features, budgets, fits, domains, medians):
    def units(y):
        return dict(y=y.tolist(), rmse=(features["s_tr"] * y).tolist())

    values = dict(medians)
    for model, fit in fits.items():
        _, design = _design(features, budgets, model, domains)
        values[model] = _predict_ridge(fit, design)
    b = np.asarray(budgets)
    return dict(budgets=b.tolist(), fractions=(b / features["N"]).tolist(),
                below_K=(b < features["K"]).tolist(),
                predictions={m: units(y) for m, y in values.items()},
                nonincreasing={m: units(nonincreasing(y)) for m, y in values.items()})


def predict_fold(*, holdout_family, view, panel, features, training_rmse, target_budgets):
    """Predict one view for every case of a held-out family.

    features: case_id -> FEATURE_KEYS for all and only this panel's cases.
    training_rmse: training case_id -> {view, budgets, rmse}, eight original-unit RMSEs.
    target_budgets: held-out case_id -> original full grid of increasing integer prefixes.
    Caller binds the full grids to the original plans. They are for querying only.
    """
    train, target = split_cases(holdout_family, panel)
    if (view not in VIEWS or set(features) != set(train + target)
            or set(training_rmse) != set(train) or set(target_budgets) != set(target)):
        raise ValueError("expected exactly one view and the complete family split")
    for case in train + target:
        _check_features(case, features[case])
    for case in target:
        grid, b = GRID[case], np.asarray(target_budgets[case])
        if (b.shape != (grid.full_grid_n,) or b.dtype.kind not in "iu" or b[0] < 1 or b[-1] > grid.capacity
                or np.any(b[1:] <= b[:-1]) or not set(grid.common).issubset(b)):
            raise ValueError("target grid missing common budgets or not in feasible prefix order")

    by_family = {}
    for case in train:
        row = training_rmse[case]
        raw = np.asarray(row["rmse"], dtype=float)
        if (set(row) != {"view", "budgets", "rmse"} or row["view"] != view
                or not np.array_equal(row["budgets"], GRID[case].common)
                or raw.shape != (8,) or not np.isfinite(raw).all() or np.any(raw < 0)):
            raise ValueError("wrong training view, grid or RMSE for " + case)
        by_family.setdefault(GRID[case].family, {})[case] = raw / features[case]["s_tr"]
    means = {family: np.mean(list(rows.values()), axis=0) for family, rows in by_family.items()}
    family_domain = {GRID[k].family: GRID[k].domain for k in train}
    domains = sorted(set(family_domain.values()))
    case_weights = {case: 1. / (len(by_family) * len(rows)) for rows in by_family.values() for case in rows}
    weights = np.repeat([case_weights[k] / 8 for k in train], 8)
    y = np.concatenate([by_family[GRID[k].family][k] for k in train])
    fits = {}
    for model in FULL_MODELS:
        blocks = [_design(features[k], GRID[k].common, model, domains) for k in train]
        fits[model] = _fit_ridge(blocks[0][0], np.vstack([d for _, d in blocks]), y, weights)

    cases = {}
    overall = np.median(list(means.values()), axis=0)
    for case in target:
        x = features[case]
        within = [curve for family, curve in means.items() if family_domain[family] == x["domain"]]
        medians = dict(global_median=overall, domain_median=np.median(within, axis=0) if within else overall)
        cases[case] = dict(**x, domain_fallback=not within,
                           common=_query(x, GRID[case].common, fits, domains, medians),
                           full=_query(x, target_budgets[case], fits, domains, {}))
    return dict(holdout_family=holdout_family, view=view, panel=panel, cases=cases,
                training_case_weights=case_weights, fits=fits)
