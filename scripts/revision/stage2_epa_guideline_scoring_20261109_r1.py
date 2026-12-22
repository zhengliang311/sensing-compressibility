"""EPA-specific matched-information and secondary daily reference scores.

Pure array functions: no file loading, fitting, dispatch or count selection.
The production caller binds the fixed 2022 GMT calendar; complete-day synthetic
windows are also accepted here. Only site scalars and view summaries are returned.
"""
from __future__ import annotations

import numpy as np

NAME = "stage2_epa_guideline_scoring_20261109_r1"
MET = "meets_reference"
NOT_MET = "does_not_meet_reference"
UNKNOWN = "unassessable"
DAILY_METRICS = ("rmse_original", "nrmse_percent", "regression_slope",
                 "regression_intercept_original", "regression_R2")


def _paired_arrays(truth, model, reference, raw_mask):
    if (truth.ndim != 2 or min(truth.shape) < 1 or model.shape != truth.shape
            or reference.shape != truth.shape or raw_mask.shape != truth.shape
            or raw_mask.dtype != np.bool_):
        raise ValueError("EPA truth, predictions and boolean raw mask must share a nonempty time/site shape")
    if not np.isfinite(truth[raw_mask]).all():
        raise ValueError("raw-valid EPA truth contains a nonfinite value")
    if not (np.isfinite(model[raw_mask]).all() and np.isfinite(reference[raw_mask]).all()):
        raise ValueError("prediction coverage is incomplete on raw-valid truth; coordinates cannot be dropped")


def matched_information_arrays(truth, prediction, raw_mask, training_mean, retained_rows):
    """Give both reconstructions the same actual retained observations."""
    if training_mean.shape != (truth.shape[1],) or not np.isfinite(training_mean).all():
        raise ValueError("the frozen training mean must contain one finite value per EPA site")
    reference = np.broadcast_to(training_mean, truth.shape).copy()
    _paired_arrays(truth, prediction, reference, raw_mask)
    model = prediction.copy()
    observed = raw_mask[:, retained_rows]
    model[:, retained_rows] = np.where(observed, truth[:, retained_rows], model[:, retained_rows])
    reference[:, retained_rows] = np.where(observed, truth[:, retained_rows], reference[:, retained_rows])
    return model, reference


def _skill(sse, reference_sse, count):
    if not count:
        return None, "no_observed_truth"
    if reference_sse == 0.:
        return None, "zero_matched_reference_SSE"
    return float(1. - sse / reference_sse), None


def hourly_matched_score(truth, model, matched_reference, raw_mask, nodes):
    """Pooled hourly gain uses exact matched SSE, without an epsilon denominator."""
    _paired_arrays(truth, model, matched_reference, raw_mask)
    mask = raw_mask[:, nodes]
    n = int(mask.sum())
    residual = (model[:, nodes] - truth[:, nodes])[mask]
    reference_residual = (matched_reference[:, nodes] - truth[:, nodes])[mask]
    sse = float(np.dot(residual, residual))
    reference_sse = float(np.dot(reference_residual, reference_residual))
    skill, reason = _skill(sse, reference_sse, n)
    return dict(target_observation_count=n, prediction_on_observed_count=n,
        prediction_coverage_given_observed_truth=1. if n else None,
        sum_squared_error=sse if n else None,
        matched_reference_sum_squared_error=reference_sse if n else None,
        matched_reference_rmse_original=float(np.sqrt(reference_sse / n)) if n else None,
        skill=skill, skill_undefined_reason=reason)


def _comparison(value, lower=None, upper=None):
    if value is None:
        return UNKNOWN
    return MET if ((lower is None or value >= lower) and (upper is None or value <= upper)) else NOT_MET


def _daily_metrics(x, y, reference):
    count = len(x)
    values = {key: None for key in DAILY_METRICS}
    reasons = {key: "no_eligible_day" for key in DAILY_METRICS}
    result = dict(eligible_day_count=count, daily_truth_mean_original=None,
        sum_squared_error=None, sum_absolute_error=None,
        matched_reference_sum_squared_error=None, matched_reference_rmse_original=None,
        matched_information_skill=None, skill_undefined_reason="no_eligible_day")
    if count:
        residual = y - x
        reference_residual = reference - x
        sse = float(np.dot(residual, residual))
        reference_sse = float(np.dot(reference_residual, reference_residual))
        mean_x, mean_y = float(np.mean(x)), float(np.mean(y))
        rmse = float(np.sqrt(sse / count))
        values["rmse_original"] = rmse
        reasons["rmse_original"] = None
        values["nrmse_percent"] = 100. * rmse / mean_x if mean_x > 0. else None
        reasons["nrmse_percent"] = None if mean_x > 0. else "nonpositive_daily_truth_mean"
        skill, skill_reason = _skill(sse, reference_sse, count)
        result.update(daily_truth_mean_original=mean_x, sum_squared_error=sse,
            sum_absolute_error=float(np.sum(np.abs(residual))),
            matched_reference_sum_squared_error=reference_sse,
            matched_reference_rmse_original=float(np.sqrt(reference_sse / count)),
            matched_information_skill=skill, skill_undefined_reason=skill_reason)
        dx, dy = x - mean_x, y - mean_y
        ssx, ssy = float(np.dot(dx, dx)), float(np.dot(dy, dy))
        regression_reason = "fewer_than_two_eligible_days" if count < 2 else "constant_daily_truth" if ssx == 0. else None
        for key in DAILY_METRICS[2:]:
            reasons[key] = regression_reason
        if regression_reason is None:
            cross = float(np.dot(dx, dy))
            slope = cross / ssx
            values["regression_slope"] = slope
            values["regression_intercept_original"] = mean_y - slope * mean_x
            if ssy > 0.:
                values["regression_R2"] = float(np.clip(cross * cross / (ssx * ssy), 0., 1.))
            else:
                reasons["regression_R2"] = "constant_daily_prediction"
    comparisons = dict(rmse_original=_comparison(values["rmse_original"], upper=7.),
        nrmse_percent=_comparison(values["nrmse_percent"], upper=30.),
        regression_slope=_comparison(values["regression_slope"], lower=.65, upper=1.35),
        regression_intercept_original=_comparison(values["regression_intercept_original"], lower=-5., upper=5.),
        regression_R2=_comparison(values["regression_R2"], lower=.70))
    errors = [comparisons["rmse_original"], comparisons["nrmse_percent"]]
    comparisons["rmse_or_nrmse"] = MET if MET in errors else NOT_MET if errors == [NOT_MET, NOT_MET] else UNKNOWN
    return dict(result, metrics=values, undefined_reasons=reasons, reference_comparisons=comparisons)


def _view_summary(site_records, nodes):
    records = [site_records[int(i)] for i in nodes]
    n = len(records)
    comparisons = {}
    for metric in (*DAILY_METRICS, "rmse_or_nrmse"):
        states = [r["reference_comparisons"][metric] for r in records]
        comparisons[metric] = dict(meets_reference_count=states.count(MET),
            does_not_meet_reference_count=states.count(NOT_MET),
            unassessable_count=states.count(UNKNOWN), total_site_denominator=n,
            assessable_site_denominator=n - states.count(UNKNOWN))
    distributions = {}
    for metric in DAILY_METRICS:
        values = [r["metrics"][metric] for r in records if r["metrics"][metric] is not None]
        distributions[metric] = dict(defined_site_count=len(values),
            minimum=float(min(values)) if values else None,
            median=float(np.median(values)) if values else None,
            maximum=float(max(values)) if values else None)
    count = sum(r["eligible_day_count"] for r in records)
    sse = sum(r["sum_squared_error"] or 0. for r in records)
    reference_sse = sum(r["matched_reference_sum_squared_error"] or 0. for r in records)
    skill, reason = _skill(sse, reference_sse, count)
    return dict(site_count=n, zero_observation_site_count=sum(r["valid_hour_count"] == 0 for r in records),
        zero_eligible_day_site_count=sum(r["eligible_day_count"] == 0 for r in records),
        valid_hour_count=sum(r["valid_hour_count"] for r in records),
        eligible_site_day_count=count, reference_counts=comparisons,
        site_metric_distributions=distributions,
        pooled_site_day=dict(sum_squared_error=sse if count else None,
            rmse_original=float(np.sqrt(sse / count)) if count else None,
            mae_original=sum(r["sum_absolute_error"] or 0. for r in records) / count if count else None,
            matched_reference_sum_squared_error=reference_sse if count else None,
            matched_information_skill=skill, skill_undefined_reason=reason))


def daily_reference_score(truth, model, matched_reference, raw_mask, physical_ids, views):
    """Equal-weight daily means per site, using exactly the same raw-valid hours.

    Eligibility is independent of method/budget; missing predictions on any
    observed hour fail before aggregation, even on days with fewer than18 hours.
    """
    _paired_arrays(truth, model, matched_reference, raw_mask)
    rows, sites = truth.shape
    if rows % 24 or len(physical_ids) != sites:
        raise ValueError("EPA daily scoring requires whole GMT24-hour days and one physical ID per site")
    days = rows // 24
    counts = raw_mask.reshape(days, 24, sites).sum(axis=1, dtype=np.int64)
    eligible = counts >= 18
    denominator = np.maximum(counts, 1)
    # Placeholders outside raw-valid truth never enter means; no imputed truth.
    x = np.where(raw_mask, truth, 0.).reshape(days, 24, sites).sum(axis=1) / denominator
    y = np.where(raw_mask, model, 0.).reshape(days, 24, sites).sum(axis=1) / denominator
    reference = np.where(raw_mask, matched_reference, 0.).reshape(days, 24, sites).sum(axis=1) / denominator
    records = []
    for i in range(sites):
        valid_days = eligible[:, i]
        records.append(dict(physical_id=str(physical_ids[i]), site_row=i,
            valid_hour_count=int(counts[:, i].sum()),
            prediction_on_observed_count=int(counts[:, i].sum()),
            eligible_hour_count=int(counts[valid_days, i].sum()),
            **_daily_metrics(x[valid_days, i], y[valid_days, i], reference[valid_days, i])))
    return dict(schema=NAME, role="secondary_EPA_informed_point_reference_not_selection",
        calendar="consecutive_GMT_00_to_23_label_days", calendar_day_count=days,
        minimum_raw_valid_hours_per_day=18, daily_weighting="equal_within_site",
        per_site=records, views={name: _view_summary(records, nodes) for name, nodes in views.items()},
        deployment_count_selected=False, formal_inference_performed=False)
