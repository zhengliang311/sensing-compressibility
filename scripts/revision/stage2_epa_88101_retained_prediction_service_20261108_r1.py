"""EPA retained-input prediction and downstream physical-unit scoring.

Local preparation only: no file reader, CLI, fit, calibration or dispatch entry.
The caller loads the already accepted assets on a compute node. EPA-informed
daily references supplement hourly scores; the production work order and formal
simultaneous inference remain separate from this array-only interface.
"""
from __future__ import annotations

from dataclasses import dataclass
import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1 as saved
from scripts.revision import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity
from scripts.revision import stage2_epa_l2_lazy_tikhonov_core_20261108_r1 as graph
from scripts.revision import stage2_train_only_sample_lmmse_validation as lmmse
from scripts.revision import stage2_retention_service_validation as service
from scripts.revision import stage1b_four_saved_sampling_stability_20261103_r1 as grid
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as epa_scores

NAME = "stage2_epa_88101_retained_prediction_service_20261108_r1"
SAMPLE_BLOCK_ROWS = 256  # Fixed before outcomes; the original kernel is time-row independent.
SELECTED_LAMBDAS = {
    "L1__full_training": {2: 10., **{k: 1e-4 for k in (4, 8, 11, 15, 23, 32, 38, 47, 53, 63)}},
    "L2__full_training": {6: 1., 16: 10., 31: 10.,
        **{k: 1e-4 for k in (47, 62, 94, 136, 156, 204, 218, 272)}},
}
CALIBRATION_ACCEPTANCES = {
    "L1__full_training": "logs/stage2_epa_88101_L1_train_only_tikhonov_calibration_independent_qualification_20261108_r1.json",
    "L2__full_training": "logs/stage2_epa_88101_L2_train_only_tikhonov_calibration_scientific_main_20261108_r1.json",
}
METHODS = ("sample_lmmse", "tikhonov", "strict_bandlimited")
HOUR_US = 3_600_000_000
START_US = int(np.datetime64("2022-01-01T00", "us").astype(np.int64))
END_US = int(np.datetime64("2023-01-01T00", "us").astype(np.int64))


def _readonly(value):
    result = np.array(value, copy=True)
    result.setflags(write=False)
    return result


@dataclass(frozen=True)
class EPAServiceBinding:
    """Only saved training fields required by the original numerical functions."""
    case: str
    axes: dict
    fit: lmmse.ShrinkageCovarianceFit
    training_center_transformed: np.ndarray
    training_scale_transformed: np.ndarray
    laplacian: sp.csr_matrix
    stage1_low_frequency_basis: np.ndarray
    K_op: int
    inverse_transform: str = "identity"

    @property
    def complete_ranking(self):
        return self.axes["complete_ranking_rows"]

    @property
    def node_ids(self):
        return self.axes["row_indices"]

    @property
    def physical_ids(self):
        return self.axes["physical_node_ids"]

    @property
    def sentinel_rows(self):
        return self.complete_ranking[self.K_op:]


def bind_training_assets(case, *, id_record, fit_complete, mean_z, covariance,
                         physical_ids, row_indices, graph_physical_ids,
                         center_pm25, scale_pm25, laplacian, low_frequency_basis):
    """Bind accepted physical prefixes and saved parameters; never fit again."""
    item = identity.CASES[case]
    n, k = item["N"], item["K"]
    ranking = identity.bind_IDs(case, id_record, physical_ids, np=np)
    fit, axes = saved.bind_saved_fit(case, fit_complete, mean_z=mean_z,
        covariance=covariance, physical_node_ids=physical_ids, row_indices=row_indices,
        guidance_physical_ids=graph_physical_ids, complete_ranking_rows=ranking)
    if (center_pm25.dtype != np.float64 or center_pm25.shape != (n,)
            or scale_pm25.dtype != np.float64 or scale_pm25.shape != (n,)
            or not np.isfinite(center_pm25).all() or not np.isfinite(scale_pm25).all()
            or np.any(scale_pm25 < 1e-6)
            or low_frequency_basis.dtype != np.float64 or low_frequency_basis.shape != (n, k)
            or not np.isfinite(low_frequency_basis).all()
            or not sp.isspmatrix_csr(laplacian) or laplacian.shape != (n, n)
            or laplacian.dtype != np.float64 or not np.isfinite(laplacian.data).all()):
        raise ValueError("saved EPA center/scale, operator or accepted K-prefix shape differs")
    # Original spectra, saved-fit numerical quality and graph provenance stay accepted;
    # these dimensional joins do not rerun an eigensolver or covariance calibration.
    return EPAServiceBinding(case, axes, fit, _readonly(center_pm25),
        _readonly(scale_pm25), laplacian.copy(), _readonly(low_frequency_basis), k)


def budget_design(case):
    item = identity.CASES[case]
    budgets, requests = grid.original_grid(item["N"], item["K"], item["candidate_capacity"])
    if budgets != sorted(SELECTED_LAMBDAS[case]):
        raise ValueError("accepted calibration and original feasible budget union differ")
    return budgets, requests


def _timestamps(values, rows, *, whole_year=False):
    if (values.dtype != np.int64 or values.shape != (rows,) or rows < 1
            or values[0] < START_US or values[-1] >= END_US
            or np.any(values % HOUR_US) or np.any(np.diff(values) != HOUR_US)):
        raise ValueError("only contiguous original GMT hourly coordinates within2022 are permitted")
    if whole_year and (rows != 8760 or values[0] != START_US or values[-1] != END_US - HOUR_US):
        raise ValueError("a service curve point requires the complete fixed8760-hour validation year")


@dataclass(frozen=True)
class RetainedInput:
    case: str
    budget: lmmse.ValidationBudgetInput
    physical_ids: np.ndarray
    timestamps_us: np.ndarray


def retain_inputs(binding, *, sensor_budget, model_input_z, raw_mask,
                  physical_ids, timestamps_us):
    """Slice before inspecting values; no unretained observation reaches a decoder."""
    if type(sensor_budget) is not int or sensor_budget not in SELECTED_LAMBDAS[binding.case]:
        raise ValueError("budget is not an original feasible accepted-calibration coordinate")
    _timestamps(timestamps_us, model_input_z.shape[0])
    budget, selected_ids = saved.retained_prefix_input(binding.axes,
        model_input_z=model_input_z, raw_observation_mask=raw_mask,
        input_physical_ids=physical_ids, sensor_budget=sensor_budget)
    return RetainedInput(binding.case, budget, selected_ids, _readonly(timestamps_us))


@dataclass(frozen=True)
class EPAPrediction:
    case: str
    method: str
    budget: int
    physical_ids: np.ndarray
    selected_physical_ids: np.ndarray
    selected_observation_mask: np.ndarray
    timestamps_us: np.ndarray
    prediction_original: np.ndarray | None
    diagnostics: dict


def predict_retained(binding, retained, *, method):
    """Target-free prediction: the input object contains only retained columns."""
    b = retained.budget
    prefix = binding.complete_ranking[:b.k]
    if (method not in METHODS or retained.case != binding.case
            or b.k not in SELECTED_LAMBDAS[binding.case]
            or not np.array_equal(retained.physical_ids, binding.physical_ids[prefix])):
        raise ValueError("prediction case, original budget or selected physical prefix differs")
    z, mask = b.selected_model_input_z, b.selected_observation_mask
    _timestamps(retained.timestamps_us, len(z))
    if method == "sample_lmmse":
        prediction = np.empty((len(z), len(binding.node_ids)), dtype=np.float64)
        block_diagnostics = []
        for start in range(0, len(z), SAMPLE_BLOCK_ROWS):
            stop = min(start + SAMPLE_BLOCK_ROWS, len(z))
            block = lmmse.ValidationBudgetInput(b.k, z[start:stop], mask[start:stop])
            result = lmmse._predict_budget(binding, binding.fit, block)
            prediction[start:stop] = result.prediction_original
            block_diagnostics.append(dict(row_slice=[start, stop], **result.diagnostics))
        diagnostics = dict(status="available", fixed_time_block_rows=SAMPLE_BLOCK_ROWS,
            maximum_normalized_backward_error=max(d["maximum_normalized_backward_error"] for d in block_diagnostics),
            maximum_conservative_forward_error_bound=max(d["maximum_conservative_forward_error_bound"] for d in block_diagnostics),
            blocks=block_diagnostics, saved_fit_task=identity.CASES[binding.case]["fit_task"])
    elif method == "tikhonov":
        lam = SELECTED_LAMBDAS[binding.case][b.k]
        centered, diagnostics = graph._tikhonov_z(binding, z, mask, lam=lam)
        prediction = graph._inverse_to_original(binding, centered)
        diagnostics = dict(diagnostics, status="available",
            calibration_acceptance=CALIBRATION_ACCEPTANCES[binding.case])
    else:
        available = mask.sum(axis=1, dtype=np.int64)
        if np.any(available < binding.K_op):
            prediction = None
            diagnostics = dict(status="unavailable", unavailable_reasons=["available_sensor_count_below_K_op"],
                hours_below_K_op=int(np.sum(available < binding.K_op)), whole_window_required=True,
                local_identifiable_hours_promoted_to_complete_service=False, pseudoinverse_used=False)
        else:
            # Capacity equals K for both cohorts: this branch has one all-True mask
            # pattern. The original strict solver still checks actual rank/conditioning.
            centered, diagnostics = graph._strict_graph_bandlimited_z(binding, z, mask)
            prediction = None if centered is None else graph._inverse_to_original(binding, centered)
    if prediction is not None and not np.isfinite(prediction).all():
        raise ValueError("physical-unit prediction is nonfinite")
    return EPAPrediction(binding.case, method, b.k, binding.physical_ids,
        retained.physical_ids, b.selected_observation_mask, retained.timestamps_us,
        None if prediction is None else _readonly(prediction), diagnostics)


def _score_view(truth, prediction, raw_mask, reference, nodes):
    selected_mask = raw_mask[:, nodes]
    observed = int(selected_mask.sum())
    possible = int(selected_mask.size)
    common = dict(requested_target_count=possible, target_observation_count=observed,
        target_observation_fraction=observed / possible,
        zero_observation_node_count=int(np.sum(selected_mask.sum(axis=0) == 0)))
    if not observed:
        return dict(common, status="unavailable_no_observed_truth", metrics=None,
            sum_squared_error=None, sum_absolute_error=None, training_reference_sum_squared_error=None)
    target = truth[:, nodes]
    residual = np.where(selected_mask, prediction[:, nodes] - target, 0.)
    centered = np.where(selected_mask, target - reference[nodes], 0.)
    return dict(common, status="scored_no_service_acceptance",
        sum_squared_error=float(np.sum(residual**2)), sum_absolute_error=float(np.sum(np.abs(residual))),
        training_reference_sum_squared_error=float(np.sum(centered**2)),
        metrics=service.service_metrics(truth, prediction, reference,
            node_indices=nodes, observation_mask=raw_mask))


def score_complete_validation(binding, prediction, *, raw_truth_pm25, raw_mask,
                              physical_ids, timestamps_us):
    """Full-year downstream scorer; raw truth is never passed back to prediction.

    The saved center is the observed training mean in original units. Missing
    target values (including filled placeholders) are excluded, while observed
    finite negative and zero concentrations are kept. Daily EPA-informed point
    comparisons are secondary and do not select a sensor count. Legacy r2_* and
    training_reference_sum_squared_error retain their original meanings; new
    matched_information scores supply the same-information comparator.
    """
    n = len(binding.node_ids)
    _timestamps(timestamps_us, raw_truth_pm25.shape[0], whole_year=True)
    prefix = binding.complete_ranking[:prediction.budget]
    if (prediction.case != binding.case or prediction.method not in METHODS
            or prediction.budget not in SELECTED_LAMBDAS[binding.case]
            or not np.array_equal(physical_ids, binding.physical_ids)
            or not np.array_equal(prediction.physical_ids, physical_ids)
            or not np.array_equal(prediction.selected_physical_ids, physical_ids[prefix])
            or not np.array_equal(prediction.timestamps_us, timestamps_us)
            or raw_truth_pm25.dtype != np.float64 or raw_truth_pm25.shape != (8760, n)
            or raw_mask.dtype != np.bool_ or raw_mask.shape != raw_truth_pm25.shape
            or not np.array_equal(prediction.selected_observation_mask, raw_mask[:, prefix])
            or not np.isfinite(raw_truth_pm25[raw_mask]).all()):
        raise ValueError("prediction/raw truth physical axis, calendar, retained mask or observed values differ")
    common = dict(schema=NAME, case=binding.case, method=prediction.method, budget=prediction.budget,
        selected_physical_ids=physical_ids[prefix].tolist(),
        fixed_sentinel_physical_ids=physical_ids[binding.sentinel_rows].tolist(),
        unit="Micrograms/cubic meter (LC)", validation_GMT=["2022-01-01T00:00:00", "2023-01-01T00:00:00"],
        primary_service_requirement=None, deployment_count_selected=False,
        status=prediction.diagnostics["status"], numerical_diagnostics=prediction.diagnostics)
    if prediction.prediction_original is None:
        return dict(common, scores=None, daily_epa_reference=None)
    values = prediction.prediction_original
    if values.shape != raw_truth_pm25.shape or not np.isfinite(values).all():
        raise ValueError("complete original-unit prediction differs from the fixed validation shape")
    unretained = np.setdiff1d(binding.node_ids, prefix)
    reference = binding.training_center_transformed
    all_network, matched_reference = epa_scores.matched_information_arrays(
        raw_truth_pm25, values, raw_mask, reference, prefix)
    views = dict(all_network=binding.node_ids,
        fixed_sentinel=binding.sentinel_rows, dynamic_unretained=unretained)
    scores = {}
    for name, nodes in views.items():
        scores[name] = _score_view(raw_truth_pm25, all_network, raw_mask, reference, nodes)
        scores[name]["matched_information"] = epa_scores.hourly_matched_score(
            raw_truth_pm25, all_network, matched_reference, raw_mask, nodes)
    return dict(common, status="scored_no_service_acceptance", scores=scores,
        daily_epa_reference=epa_scores.daily_reference_score(raw_truth_pm25, all_network,
            matched_reference, raw_mask, physical_ids, views))
