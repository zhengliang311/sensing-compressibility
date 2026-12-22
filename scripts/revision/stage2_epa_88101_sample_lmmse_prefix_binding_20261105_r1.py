"""Pure EPA saved-fit/physical-axis/prefix adapter; no prediction entry.

This consumes a persisted accepted covariance rather than fitting again.  It
constructs only the original numerical fit and selected-budget input objects,
not the PeMS-specific FormalWorkOrder or a service/deployment definition.
"""
from __future__ import annotations

from pathlib import PurePosixPath

import numpy as np

from scripts.revision import stage2_train_only_sample_lmmse_validation as math_core

NAME = "stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1"
ROOT = PurePosixPath("/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2")
FIT_NAME = "stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1"
CASES = {"L1__full_training": dict(N=76, fit_task="t28712", boundary_task="t26116"),
         "L2__full_training": dict(N=312, fit_task="t28713", boundary_task="t26120")}
FIT_SCALARS = ("shrinkage_alpha", "spherical_variance", "dimensionless_delta", "dimensionless_beta", "covariance_rcond_lower_bound")


def saved_fit_locations(case):
    """Existing accepted server assets only; no new output or candidate grid."""
    directory = ROOT / "data" / FIT_NAME / case
    if case not in CASES:
        raise ValueError("only the two accepted EPA full-training fits are defined")
    return {name: (directory / name).as_posix() for name in (
        "complete.json", "mean_z.npy", "covariance.npy", "physical_node_ids.npy", "row_indices.npy")}


def bind_saved_fit(case, complete, *, mean_z, covariance, physical_node_ids,
                   row_indices, guidance_physical_ids, complete_ranking_rows):
    """Join existing numerical fit objects to unchanged physical and row axes.

    ``complete`` is the actual small original accepted fit record; the caller
    owns its established acceptance reference.  No fit, source reread, hash,
    ranking, candidate/sentinel choice or observation is generated here.
    """
    item = CASES[case]; n = item["N"]
    target = complete.get("target", {})
    if ((complete.get("schema"), complete.get("scheduler_task_id"), complete.get("case"), complete.get("state")) !=
            (FIT_NAME, item["fit_task"], case, "TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE")
            or (complete.get("source_task"), complete.get("training_rows"), target.get("N"), target.get("boundary_task")) !=
                ("t24652", 35064, n, item["boundary_task"])
            or complete.get("shrinkage_policy") != math_core.SHRINKAGE_POLICY
            or complete.get("validation_or_future_read") is not False
            or complete.get("budget_or_ranking_or_basis_inputs_used") is not False
            or complete.get("graph_basis_K_ranking_or_preprocessing_refit") is not False):
        raise ValueError("accepted own EPA training-fit source binding differs")
    if (physical_node_ids.dtype != np.dtype("U11") or physical_node_ids.shape != (n,)
            or len(np.unique(physical_node_ids)) != n
            or guidance_physical_ids.dtype != physical_node_ids.dtype
            or not np.array_equal(guidance_physical_ids, physical_node_ids)
            or row_indices.dtype != np.dtype("<i8")
            or not np.array_equal(row_indices, np.arange(n, dtype="<i8"))
            or complete_ranking_rows.dtype != np.dtype("<i8")
            or complete_ranking_rows.shape != (n,)
            or not np.array_equal(np.sort(complete_ranking_rows), row_indices)):
        raise ValueError("saved U11 physical axis or explicit positional ranking differs")
    if (mean_z.dtype != np.float64 or mean_z.shape != (n,)
            or covariance.dtype != np.float64 or covariance.shape != (n, n)):
        raise ValueError("persisted mean/covariance dimensions differ")
    scalars = complete["fit_scalars"]
    fit = math_core.ShrinkageCovarianceFit(
        mean_z=mean_z, covariance=covariance, **{name: scalars[name] for name in FIT_SCALARS})
    axes = {"physical_node_ids": np.array(physical_node_ids, copy=True),
            "row_indices": np.array(row_indices, copy=True),
            "complete_ranking_rows": np.array(complete_ranking_rows, copy=True)}
    for value in axes.values(): value.setflags(write=False)
    return fit, axes


def retained_prefix_input(axes, *, model_input_z, raw_observation_mask,
                          input_physical_ids, sensor_budget):
    """Expose selected values/mask only; no target array is accepted or used.

    The full-node causal input is an intermediate.  Selection happens before
    copying values or checking the selected matrix.  Actual missing retained
    inputs retain their False mask; they are not observed truths.  The eventual
    accepted predictor must continue excluding them as in the original math.
    """
    ids = axes["physical_node_ids"]; n = len(ids)
    if (type(sensor_budget) is not int or not 0 < sensor_budget <= n
            or input_physical_ids.dtype != ids.dtype or not np.array_equal(input_physical_ids, ids)
            or model_input_z.ndim != 2 or model_input_z.shape[1] != n or model_input_z.dtype != np.float64
            or raw_observation_mask.shape != model_input_z.shape or raw_observation_mask.dtype != np.bool_):
        raise ValueError("own physical axis, raw mask or proposed prefix differs")
    prefix = axes["complete_ranking_rows"][:sensor_budget]
    selected = np.array(model_input_z[:, prefix], order="C", copy=True)
    observed = np.array(raw_observation_mask[:, prefix], order="C", copy=True)
    if not np.isfinite(selected).all():
        raise ValueError("selected saved causal model input is nonfinite")
    selected.setflags(write=False); observed.setflags(write=False)
    budget = math_core.ValidationBudgetInput(
        k=sensor_budget, selected_model_input_z=selected, selected_observation_mask=observed)
    selected_ids = np.array(ids[prefix], copy=True); selected_ids.setflags(write=False)
    return budget, selected_ids
