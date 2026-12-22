"""EPA train-only air layers and physical-node structure; no deployment science.

Only a fitting block enters this API.  Source observation masks remain in the
accepted boundary; graphs describe its explicit finite, filled model input.
The original air estimators are reused, not the PeMS file/road contract.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import scipy.sparse as sp

from sensingcompress.graphs import correlation_pearson, physical_distance_knn
from scripts.revision import epa_pm25_hourly_cache as air
from scripts.revision import webtris_12week_cache as estimators
from scripts.revision import stage2_actionable_node_bandwidth as node_math


SCHEMA = "stage1b_epa_air_training_graph_20261017_r1"
POLICY = {
    "L1": {"meaning": "geographic_proximity_not_road_or_power_topology", "k": 8, "sigma_km": 300.0},
    "L2": {"meaning": "positive_pearson", "k": 8, "keep_negative": False, "symmetrize": "maximum"},
    "L3": {"meaning": "screened_mutual_information", "pearson_screen_k": 48,
           "neighbors": 5, "k": 8, "random_state": 0, "maximum_rows": 20000,
           "row_selection": "all_if_at_most_20000_else_linspace_integer_indices_MI_only",
           "symmetrize": "maximum"},
    "L4": {"meaning": "screened_lagged_predictive_association", "pearson_screen_k": 32,
           "lag_hours": 3, "alpha": 0.05, "multiple_testing": "original_pairwise_alpha",
           "rows": "all_continuous_hourly_fitting_rows_no_linspace", "symmetrize": "maximum"},
    "L5": {"meaning": "monthly_positive_pearson_slices", "k": 8,
           "minimum_hours": 336, "node_reducer": "mean_adjacency_times_edge_persistence"},
    "node_operator": {"normalization": "each_logical_layer_symmetric_normalized_laplacian",
                      "weights": "existing_equal_unique_operator_replication_safe_default",
                      "components": ["W_dist", "W_corr", "W_mi", "W_gran", "W_layer5"]},
    "node_structure": {"solver": "complete_dense_eigh", "epsilon": 0.05,
                       "signal": "fitting_model_z_centered_again_on_this_fitting_block_only"},
}


@dataclass(frozen=True)
class TrainingGraphResult:
    layers: dict[str, Any]
    operator: sp.csr_matrix
    node_arrays: dict[str, np.ndarray]
    summary: dict[str, Any]


def validate_training_axes(signal, timestamps_us, coordinates, node_ids):
    signal = np.asarray(signal)
    ticks = np.asarray(timestamps_us)
    coordinates = np.asarray(coordinates)
    ids = np.asarray(node_ids)
    if (signal.dtype != np.float64 or signal.ndim != 2
            or ticks.dtype != np.int64 or ticks.shape != (len(signal),)
            or coordinates.dtype != np.float64 or coordinates.shape != (signal.shape[1], 2)
            or ids.ndim != 1 or ids.shape != (signal.shape[1],)
            or ids.dtype.kind != "U" or len(set(map(str, ids))) != len(ids)
            or signal.shape[1] < 2 or len(signal) <= 10
            or not np.isfinite(signal).all() or not np.isfinite(coordinates).all()):
        raise ValueError("EPA fitting signal/node/coordinate axes differ")
    if not np.all(np.diff(ticks) == 3600000000):
        raise ValueError("Granger requires the original continuous hourly fitting axis")
    if ticks[-1] >= np.datetime64("2022-01-01T00", "us").astype(np.int64):
        raise ValueError("validation or future time cannot enter EPA Stage1B graph fit")


def mi_row_indices(row_count):
    return (np.arange(row_count, dtype=np.int64) if row_count <= 20000
            else np.linspace(0, row_count - 1, 20000, dtype=np.int64))


def monthly_slice_labels(timestamps_us):
    dates = np.asarray(timestamps_us).astype("datetime64[us]")
    months, counts = np.unique(dates.astype("datetime64[M]"), return_counts=True)
    return [str(month) for month, count in zip(months, counts) if count >= 336]


def construct_node_structure(layers, fitting_signal):
    n = fitting_signal.shape[1]
    temporal, temporal_record = node_math._collapse_layer5_adjacencies(
        layers["W_layer5"], mode="stable", symmetry_tolerance=1.0e-11)
    names = ("W_dist", "W_corr", "W_mi", "W_gran", "W_layer5")
    adjacency = [layers[name] if name != "W_layer5" else temporal for name in names]
    laplacians = [node_math.normalized_laplacian(value, audit_dense_limit=n) for value in adjacency]
    collapsed = node_math.collapse_node_laplacians(laplacians, names=names, audit_dense_limit=n)
    basis = node_math.compute_low_frequency_basis(collapsed.operator, solver="dense", dense_limit=n)
    analysis_center = np.asarray(fitting_signal.mean(axis=0), dtype=np.float64)
    curve = node_math.spectral_energy_curve(fitting_signal - analysis_center[None, :], basis,
                                          epsilon=0.05, operator=collapsed.operator, audit_dense_limit=n)
    arrays = {"eigenvalues.npy": basis.eigenvalues, "node_basis.npy": basis.eigenvectors,
              "relative_residuals.npy": basis.relative_residuals,
              "analysis_center_z.npy": analysis_center, "training_modal_energy.npy": curve.modal_energy,
              "training_cumulative_energy.npy": curve.cumulative_energy,
              "training_tail_energy.npy": curve.tail_energy}
    summary = {"physical_node_count": n, "complete_spectrum": basis.spectrum_complete,
               "solver": basis.solver, "maximum_eigenpair_residual": basis.maximum_residual,
               "basis_orthogonality_error": basis.orthogonality_error,
               "training_energy_total": curve.energy_total, "epsilon": 0.05,
               "K_op": curve.K_op, "resolved": curve.resolved,
               "certified_eigenspace_block_ends": list(curve.certified_block_ends),
               "logical_layer_weights": list(collapsed.weights),
               "operator_construction": collapsed.construction_record,
               "monthly_layer_reduction": temporal_record,
               "interpretation": "training_structure_only_not_out_of_sample_mechanism_or_sensor_quantity"}
    return collapsed.operator, arrays, summary


def build_training_graph(signal, timestamps_us, coordinates, node_ids, *, workspace: Path, jobs: int):
    validate_training_axes(signal, timestamps_us, coordinates, node_ids)
    if type(jobs) is not int or jobs < 1:
        raise ValueError("jobs must be a positive explicit scheduler CPU count")
    workspace = Path(workspace)
    if not workspace.is_dir():
        raise ValueError("caller must provide its exclusive new partial-output workspace")
    layers = {
        "W_dist": physical_distance_knn(coordinates[:, 0], coordinates[:, 1], k=8, sigma_km=300.0),
        "W_corr": correlation_pearson(signal, k=8, keep_negative=False),
    }
    selected = mi_row_indices(len(signal))
    layers["W_mi"] = estimators.checkpointed_screened_mutual_information(
        signal[selected], ckpt_dir=workspace, physical_graphs=[layers["W_dist"]],
        pearson_screen_k=48, k_neighbors=5, k=8, n_jobs=jobs, batch_size=32)
    # Unlike the legacy hourly builder, Granger never receives the MI row sample.
    layers["W_gran"] = estimators.checkpointed_screened_granger(
        signal, ckpt_dir=workspace, physical_graphs=[layers["W_dist"]],
        pearson_screen_k=32, max_lag=3, alpha=0.05, n_jobs=jobs, batch_size=16)
    labels = monthly_slice_labels(timestamps_us)
    layers["W_layer5"] = air.month_layer5(
        signal, pd.to_datetime(timestamps_us, unit="us"), k=8, min_hours=336)
    if not labels or len(layers["W_layer5"]) != len(labels):
        raise ValueError("monthly fitting slices are absent or disagree with their fixed hour policy")
    operator, node_arrays, summary = construct_node_structure(layers, signal)
    summary.update(fitting_rows=len(signal), first_fitting_timestamp_us=int(timestamps_us[0]),
                   last_fitting_timestamp_us=int(timestamps_us[-1]),
                   mi_rows=len(selected), mi_first_row=int(selected[0]), mi_last_row=int(selected[-1]),
                   granger_rows=len(signal), granger_lag_hours=3, monthly_slice_labels=labels,
                   graph_edge_counts={name: int(value.nnz // 2) for name, value in layers.items()
                                      if name != "W_layer5"},
                   held_block_read=False, validation_or_future_read=False,
                   raw_observation_mask_use="retained_boundary_truth_mask_not_filled_truth",
                   model_input_scope="explicit_filled_training_model_z_only")
    return TrainingGraphResult(layers, operator, node_arrays, summary)
