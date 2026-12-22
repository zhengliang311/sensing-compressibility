"""Pure EPA common-day inference; no file access, fitting or dispatch."""
from __future__ import annotations

import numpy as np

REPLICATES = 9999
SEED = 20261109
QUARTER_DAYS = (90, 91, 92, 92)
BLOCK_DAYS = (28, 21, 21, 35)
VIEWS = ("all_network", "fixed_sentinel")


def day_indices(replicate_id):
    """One common draw for every case, budget, method, station and view."""
    if not isinstance(replicate_id, (int, np.integer)) or not 0 <= replicate_id < REPLICATES:
        raise ValueError("global replicate ID must lie in 0..9998")
    rng = np.random.Generator(np.random.PCG64(np.random.SeedSequence([SEED, int(replicate_id)])))
    parts, offset = [], 0
    for duration, block in zip(QUARTER_DAYS, BLOCK_DAYS):
        starts = rng.integers(0, duration, size=(duration + block - 1) // block)
        within = ((starts[:, None] + np.arange(block)) % duration).ravel()[:duration]
        parts.append(within + offset)
        offset += duration
    return np.concatenate(parts)


def _daily_arrays(model_sse, reference_sse, count):
    arrays = tuple(np.asarray(a, dtype=np.float64) for a in (model_sse, reference_sse, count))
    if arrays[0].ndim != 2 or arrays[0].shape[0] != 365 or any(a.shape != arrays[0].shape for a in arrays):
        raise ValueError("three matching 365-day by coordinate arrays required")
    if any(np.any(~np.isfinite(a)) or np.any(a < 0) for a in arrays):
        raise ValueError("accepted daily statistics must be finite and nonnegative")
    if np.any(arrays[2] != np.floor(arrays[2])):
        raise ValueError("raw valid counts must be integers")
    return arrays


def paired_estimates(model_sse, reference_sse, count, replicate_ids):
    """Return pooled gain for an owned block of global IDs, never daily RMSE."""
    model, reference, count = _daily_arrays(model_sse, reference_sse, count)
    ids = list(replicate_ids)
    if len(set(ids)) != len(ids):
        raise ValueError("duplicate replicate IDs within a shard")
    result = np.empty((len(ids), model.shape[1]), dtype=np.float64)
    for row, replicate_id in enumerate(ids):
        indices = day_indices(replicate_id)
        denominator = count[indices].sum(axis=0)
        numerator = reference[indices].sum(axis=0) - model[indices].sum(axis=0)
        with np.errstate(divide="ignore", invalid="ignore"):
            result[row] = np.where(denominator > 0, numerator / denominator, np.nan)
    return np.asarray(ids, dtype=np.int64), result


def summarize(model_sse, reference_sse, count, shards):
    """Join all estimates before computing one scale and maximum family."""
    model, reference, count = _daily_arrays(model_sse, reference_sse, count)
    ids = np.concatenate([np.asarray(part[0]) for part in shards])
    estimates = np.concatenate([np.asarray(part[1], dtype=np.float64) for part in shards], axis=0)
    if (ids.shape != (REPLICATES,) or not np.issubdtype(ids.dtype, np.integer)
            or not np.array_equal(np.sort(ids), np.arange(REPLICATES))
            or estimates.shape != (REPLICATES, model.shape[1])):
        raise ValueError("complete unique replicate IDs and matching coordinates required")
    estimates = estimates[np.argsort(ids)]
    total_model, total_reference, total_count = (a.sum(axis=0) for a in (model, reference, count))
    observed_ok = (total_count > 0) & (total_reference > 0)
    with np.errstate(divide="ignore", invalid="ignore"):
        observed = (total_reference - total_model) / total_count
        skill = 1.0 - total_model / total_reference
    defined = observed_ok & np.isfinite(observed) & np.all(np.isfinite(estimates), axis=0)
    sd = np.full(model.shape[1], np.nan)
    sd[defined] = estimates[:, defined].std(axis=0, ddof=1)
    defined &= np.isfinite(sd) & (sd > 0)
    critical = None
    lower = np.full(model.shape[1], np.nan)
    if np.any(defined):
        maxima = ((estimates[:, defined] - observed[defined]) / sd[defined]).max(axis=1)
        critical = max(0.0, float(np.partition(maxima, 9499)[9499]))
        lower[defined] = observed[defined] - critical * sd[defined]
    coordinates = []
    for j in range(model.shape[1]):
        if not observed_ok[j]:
            reason = "nonpositive_observed_count_or_reference_sse"
        elif not np.isfinite(observed[j]) or not np.all(np.isfinite(estimates[:, j])):
            reason = "nonfinite_gain_or_undefined_replicate"
        elif not defined[j]:
            reason = "zero_or_nonfinite_bootstrap_sd"
        else:
            reason = None
        coordinates.append(dict(
            observed_gain=float(observed[j]) if np.isfinite(observed[j]) else None,
            skill=float(skill[j]) if np.isfinite(skill[j]) else None,
            bootstrap_sd=float(sd[j]) if defined[j] else None,
            simultaneous_lower=float(lower[j]) if defined[j] else None,
            positive_gain=bool(defined[j] and lower[j] > 0),
            undefined_reason=reason))
    return dict(replicates=REPLICATES, seed=SEED, block_days=list(BLOCK_DAYS),
                eligible_defined_coordinates=int(defined.sum()), critical_value=critical,
                interval_estimand="reference_minus_model_hourly_MSE", coordinates=coordinates)


def minimum_sustained_budget(budgets, outcomes):
    """Each outcome maps both fixed primary views to a simultaneous lower bound.

    Unavailable or undefined views are represented by None. The caller supplies
    the complete feasible grid, including such outcomes, never only successes.
    """
    if budgets != sorted(set(budgets)) or set(outcomes) != set(budgets):
        raise ValueError("complete increasing feasible budget grid required")
    suffix_pass, selected = True, None
    for budget in reversed(budgets):
        views = outcomes[budget]
        if set(views) != set(VIEWS):
            raise ValueError("both primary views must be present")
        passes = all(v is not None and np.isfinite(v) and v > 0 for v in views.values())
        suffix_pass = suffix_pass and passes
        if suffix_pass:
            selected = budget
    return dict(status="identified" if selected is not None else "not_identified", budget=selected)
