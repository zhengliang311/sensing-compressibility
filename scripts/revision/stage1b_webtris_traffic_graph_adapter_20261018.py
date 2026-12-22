"""Frozen train-only WebTRIS traffic relations and physical-node structure."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import scipy.sparse as sp

from sensingcompress.graphs import correlation_pearson, freeway_topology, physical_distance_knn
from scripts.revision import webtris_12week_cache as estimators
from scripts.revision import stage2_actionable_node_bandwidth as node_math

SCHEMA = "stage1b_webtris_traffic_training_graph_20261018_r1"
POLICY = {
    "sampling_minutes": 15,
    "L1": {"meaning": "same_route_direction_linear_marker_neighborhood_proxy",
           "neighbors_per_side": 8, "marker_bandwidth": 10.0,
           "marker_physical_unit_observed": False, "surveyed_road_connectivity_claimed": False,
           "ring_closure_added": False, "missing_marker": "road_layer_isolated_node_no_cohort_change"},
    "geographic_candidate_graph": {"k": 8, "sigma_km": 10.0,
        "role": "MI_and_Granger_candidate_union_only_not_a_sixth_operator_layer"},
    "L2": {"meaning": "positive_pearson", "k": 8, "keep_negative": False, "symmetrize": "maximum"},
    "L3": {"meaning": "screened_mutual_information", "pearson_screen_k": 100,
           "neighbors": 5, "k": 8, "random_state": 0, "rows": "all_fitting_rows",
           "candidates": "road_and_geographic_1hop_2hop_union_pearson_top100"},
    "L4": {"meaning": "screened_lagged_predictive_association", "pearson_screen_k": 100,
           "lag_samples": 3, "lag_minutes": 45, "alpha": 0.05,
           "rows": "all_continuous_15minute_fitting_rows", "symmetrize": "maximum",
           "multiple_testing": "original_pairwise_alpha"},
    "L5": {"meaning": "weekly_positive_pearson_slices", "k": 8, "rows_per_week": 672,
           "node_reducer": "mean_adjacency_times_edge_persistence"},
    "node_operator": {"components": ["W_road", "W_corr", "W_mi", "W_gran", "W_layer5"],
                      "normalization": "each_logical_layer_symmetric_normalized_laplacian",
                      "weights": "existing_equal_unique_laplacian_replication_safe_default"},
    "node_structure": {"solver": "complete_dense_eigh", "epsilon": 0.05,
                       "signal": "filled_training_centered_log1p_input_recentered_on_this_fitting_block_only"},
}


@dataclass(frozen=True)
class TrainingGraphResult:
    layers: dict
    operator: sp.csr_matrix
    node_arrays: dict
    summary: dict


def validate_training_axes(signal, ticks, metadata):
    n = signal.shape[1] if signal.ndim == 2 else 0
    ids, coordinates = metadata["node_ids.npy"], metadata["coordinates_lat_lon.npy"]
    if (signal.dtype != np.float64 or signal.ndim != 2 or n < 2 or not np.isfinite(signal).all()
            or ticks.dtype != np.int64 or ticks.shape != (len(signal),)
            or len(signal) not in (1344, 2688, 4032)
            or ids.dtype.kind != "U" or ids.shape != (n,) or len(set(map(str, ids))) != n
            or coordinates.dtype != np.float64 or coordinates.shape != (n, 2)
            or not np.isfinite(coordinates).all()
            or any(metadata[name].dtype.kind != "U" or metadata[name].shape != (n,)
                   for name in ("route.npy", "direction.npy"))
            or metadata["chain_pos.npy"].dtype != np.float64 or metadata["chain_pos.npy"].shape != (n,)
            or np.isinf(metadata["chain_pos.npy"]).any()):
        raise ValueError("WebTRIS fitting signal/physical metadata axes differ")
    if (ticks[0] != np.datetime64("2024-01-01T00:00", "us").astype(np.int64)
            or not np.all(np.diff(ticks) == 900000000)
            or ticks[-1] >= np.datetime64("2024-02-12T00:00", "us").astype(np.int64)):
        raise ValueError("WebTRIS lagged association requires its original continuous training-only15min axis")


def road_marker_proxy(route, direction, chain):
    present = np.flatnonzero(np.isfinite(chain))
    n = len(chain)
    if len(present) < 2:
        return sp.csr_matrix((n, n), dtype=np.float64)
    original = freeway_topology(route[present], direction[present], chain[present], k=8, sigma_pm=10.0).tocoo()
    return sp.csr_matrix((original.data, (present[original.row], present[original.col])), shape=(n, n))


def weekly_slices(signal):
    if len(signal) % 672:
        raise ValueError("WebTRIS fitting view must consist of complete training weeks")
    return [correlation_pearson(signal[first:first + 672], k=8, keep_negative=False)
            for first in range(0, len(signal), 672)]


def construct_node_structure(layers, fitting_signal):
    n = fitting_signal.shape[1]
    temporal, temporal_record = node_math._collapse_layer5_adjacencies(
        layers["W_layer5"], mode="stable", symmetry_tolerance=1.0e-11)
    names = ("W_road", "W_corr", "W_mi", "W_gran", "W_layer5")
    adjacency = [layers[name] if name != "W_layer5" else temporal for name in names]
    laplacians = [node_math.normalized_laplacian(value, audit_dense_limit=n) for value in adjacency]
    collapsed = node_math.collapse_node_laplacians(laplacians, names=names, audit_dense_limit=n)
    basis = node_math.compute_low_frequency_basis(collapsed.operator, solver="dense", dense_limit=n)
    center = np.asarray(fitting_signal.mean(axis=0), dtype=np.float64)
    curve = node_math.spectral_energy_curve(fitting_signal - center[None, :], basis,
                                          epsilon=0.05, operator=collapsed.operator, audit_dense_limit=n)
    arrays = {"eigenvalues.npy": basis.eigenvalues, "node_basis.npy": basis.eigenvectors,
              "relative_residuals.npy": basis.relative_residuals,
              "analysis_center_model_input.npy": center, "training_modal_energy.npy": curve.modal_energy,
              "training_cumulative_energy.npy": curve.cumulative_energy,
              "training_tail_energy.npy": curve.tail_energy}
    summary = dict(physical_node_count=n, complete_spectrum=basis.spectrum_complete, solver=basis.solver,
        maximum_eigenpair_residual=basis.maximum_residual, basis_orthogonality_error=basis.orthogonality_error,
        training_energy_total=curve.energy_total, epsilon=0.05, K_op=curve.K_op, resolved=curve.resolved,
        certified_eigenspace_block_ends=list(curve.certified_block_ends), logical_layer_weights=list(collapsed.weights),
        operator_construction=collapsed.construction_record, weekly_layer_reduction=temporal_record,
        interpretation="fitting_model_input_structure_only_not_held_mechanism_or_sensor_quantity")
    return collapsed.operator, arrays, summary


def build_training_graph(signal, ticks, metadata, *, workspace: Path, jobs: int):
    validate_training_axes(signal, ticks, metadata)
    if type(jobs) is not int or jobs < 1 or not Path(workspace).is_dir():
        raise ValueError("explicit CPU jobs and caller-owned exclusive workspace required")
    coordinates = metadata["coordinates_lat_lon.npy"]
    layers = {"W_road": road_marker_proxy(metadata["route.npy"], metadata["direction.npy"], metadata["chain_pos.npy"]),
              "W_dist": physical_distance_knn(coordinates[:, 0], coordinates[:, 1], k=8, sigma_km=10.0),
              "W_corr": correlation_pearson(signal, k=8, keep_negative=False)}
    physical = [layers["W_road"], layers["W_dist"]]
    layers["W_mi"] = estimators.checkpointed_screened_mutual_information(
        signal, ckpt_dir=Path(workspace), physical_graphs=physical,
        pearson_screen_k=100, k_neighbors=5, k=8, n_jobs=jobs, batch_size=16)
    layers["W_gran"] = estimators.checkpointed_screened_granger(
        signal, ckpt_dir=Path(workspace), physical_graphs=physical,
        pearson_screen_k=100, max_lag=3, alpha=0.05, n_jobs=jobs, batch_size=8)
    layers["W_layer5"] = weekly_slices(signal)
    operator, arrays, summary = construct_node_structure(layers, signal)
    summary.update(fitting_rows=len(signal), first_fitting_timestamp_us=int(ticks[0]),
        last_fitting_timestamp_us=int(ticks[-1]), sampling_minutes=15, mi_rows=len(signal),
        granger_rows=len(signal), granger_lag_samples=3, granger_lag_minutes=45,
        weekly_slice_count=len(layers["W_layer5"]),
        weekly_slice_rows=[[first, first + 672] for first in range(0, len(signal), 672)],
        missing_marker_road_isolated_nodes=int(np.sum(~np.isfinite(metadata["chain_pos.npy"]))),
        graph_edge_counts={name: int(value.nnz // 2) for name, value in layers.items() if name != "W_layer5"},
        held_block_read=False, validation_or_future_read=False,
        raw_observation_mask_use="retained_boundary_truth_marker_not_filled_truth",
        model_input_scope="explicit_filled_training_centered_log1p_only")
    return TrainingGraphResult(layers, operator, arrays, summary)
