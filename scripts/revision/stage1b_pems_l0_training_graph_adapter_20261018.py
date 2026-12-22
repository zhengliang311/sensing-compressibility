"""PeMS L0 fitting-view composition using the original PeMS mathematics."""
from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp

from scripts.revision import stage2_train_only_multilayer_v2 as pems
from scripts.revision import stage2_train_only_multilayer_cpu_parallel as parallel
import stage2_actionable_node_bandwidth as node_math

SCHEMA = "stage1b_pems_l0_training_graph_20261018_r1"
ENERGY_SIGNAL = "fitting_observed_median_filled_log1p_minus_fitting_analysis_mean_scale_ones"
VIEWS = {"full_training": (4032, 303), "train1w_hold1w": (2016, 320)}
METADATA = ("detector_ids.npy", "detector_freeway.npy", "detector_direction.npy",
            "detector_absolute_postmile.npy", "detector_latitude.npy", "detector_longitude.npy",
            "detector_district.npy")
POLICY = dict(sampling_minutes=5, road_neighbors_per_side=8, road_sigma_postmile=1.0,
    geographic_candidate_k=8, geographic_candidate_sigma_km=2.0,
    geographic_layer_role="candidate_screen_only_not_weighted_operator_component",
    pearson="absolute_correlation_top8_numeric_detector_id_tie_order", pearson_screen_k=100,
    mi_neighbors=5, mi_random_state=0, granger_lag_samples=2, granger_lag_minutes=10,
    granger_multiple_testing="one_global_BH_alpha_0.05_after_exact_all_target_shard_merge",
    weekly_rows=2016, full_primary_layers=5, early_primary_layers=4,
    early_single_week_L5="diagnostic_only_not_temporal_persistence_evidence",
    logical_weights="equal_unique_laplacian_replication_safe_default", epsilon=0.05,
    energy_signal=ENERGY_SIGNAL, node_solver="complete_dense_eigh")


@dataclass(frozen=True)
class TrainingGraphResult:
    layers: dict
    operator: sp.csr_matrix
    node_arrays: dict
    summary: dict


def primary_layer_names(view):
    if view not in VIEWS:
        raise ValueError("unknown fixed PeMS L0 fitting view")
    names = ("W_road", "W_corr", "W_mi", "W_gran")
    return names + (("W_layer5",) if view == "full_training" else ())


def validate_fitting_axes(target, mask, ticks, metadata, view):
    rows, nodes = VIEWS[view]
    ids = metadata["detector_ids.npy"]
    if (target.dtype != np.float64 or target.shape != (rows, nodes)
            or mask.dtype != np.bool_ or mask.shape != target.shape
            or ticks.dtype != np.int64 or ticks.shape != (rows,)
            or ids.dtype != np.int64 or ids.shape != (nodes,) or not np.all(np.diff(ids) > 0)
            or any(metadata[name].shape != (nodes,) for name in METADATA)
            or not np.isfinite(target[mask]).all() or np.any(target[mask] < 0)
            or np.any(np.isfinite(target[~mask]))
            or not np.all(metadata["detector_freeway.npy"] == 101)
            or not np.all(metadata["detector_district.npy"] == 4)
            or any(not np.isfinite(metadata[name]).all() for name in
                   ("detector_absolute_postmile.npy", "detector_latitude.npy", "detector_longitude.npy"))):
        raise ValueError("PeMS fitting target/raw-mask/own physical cohort axes differ")
    start = np.datetime64("2026-04-13T00:00", "us").astype(np.int64)
    if ticks[0] != start or not np.all(np.diff(ticks) == 300000000):
        raise ValueError("PeMS fitting time axis must be its original continuous five-minute training prefix")


def construct_node_structure(layers, fitting_signal, impute, view):
    n = fitting_signal.shape[1]
    names = primary_layer_names(view)
    temporal_record = dict(role="single_fitting_week_diagnostic_only", slice_count=1)
    temporal = None
    if "W_layer5" in names:
        temporal, temporal_record = node_math._collapse_layer5_adjacencies(
            layers["W_layer5"], mode="stable", symmetry_tolerance=1.0e-11)
    adjacencies = [temporal if name == "W_layer5" else layers[name] for name in names]
    laplacians = [node_math.normalized_laplacian(value, audit_dense_limit=n) for value in adjacencies]
    collapsed = node_math.collapse_node_laplacians(laplacians, names=names, audit_dense_limit=n)
    basis = node_math.compute_low_frequency_basis(collapsed.operator, solver="dense", dense_limit=n)
    center = np.asarray(fitting_signal.mean(axis=0), dtype=np.float64)
    curve = node_math.spectral_energy_curve(fitting_signal - center[None, :], basis,
        epsilon=0.05, operator=collapsed.operator, audit_dense_limit=n)
    arrays = {"eigenvalues.npy": basis.eigenvalues, "node_basis.npy": basis.eigenvectors,
        "relative_residuals.npy": basis.relative_residuals, "analysis_center_log1p.npy": center,
        "analysis_scale_log1p.npy": np.ones(n, dtype=np.float64), "fitting_impute_log1p.npy": impute,
        "training_modal_energy.npy": curve.modal_energy, "training_cumulative_energy.npy": curve.cumulative_energy,
        "training_tail_energy.npy": curve.tail_energy}
    summary = dict(physical_node_count=n, complete_spectrum=basis.spectrum_complete, solver=basis.solver,
        maximum_eigenpair_residual=basis.maximum_residual, basis_orthogonality_error=basis.orthogonality_error,
        training_energy_total=curve.energy_total, epsilon=0.05, K_op=curve.K_op, resolved=curve.resolved,
        certified_eigenspace_block_ends=list(curve.certified_block_ends), primary_layer_names=list(names),
        logical_layer_weights=list(collapsed.weights), operator_construction=collapsed.construction_record,
        weekly_layer_reduction=temporal_record, energy_signal=ENERGY_SIGNAL,
        analysis_normalization="none", analysis_scale="ones",
        interpretation="fitting_node_structure_only_not_held_mechanism_or_sensor_quantity")
    return collapsed.operator, arrays, summary


def build_training_graph(target, mask, ticks, metadata, *, view, jobs):
    validate_fitting_axes(target, mask, ticks, metadata, view)
    if jobs != 4:
        raise ValueError("fixed four-process PeMS dependence execution required")
    ids = metadata["detector_ids.npy"]
    rows = np.arange(len(target), dtype=np.int64)
    signal, impute = pems._filled_log_signal(target, mask, rows, rows)
    gp, pp = pems.GraphPolicy(), pems.PhysicalPolicy()
    road, spatial = pems.build_physical_layers(ids, metadata["detector_freeway.npy"],
        metadata["detector_direction.npy"], metadata["detector_absolute_postmile.npy"],
        metadata["detector_latitude.npy"], metadata["detector_longitude.npy"], policy=pp)
    corr, _ = pems.topk_adjacency_by_detector_id(pems.pearson_scores(signal), ids, k=gp.layer_k)
    candidates, _ = pems.candidate_sets(signal, ids, (road, spatial), pearson_screen_k=gp.pearson_screen_k)
    upstream, plans = {}, {}
    for layer in parallel.LAYERS:
        upstream[layer] = pems.dependence_upstream_identity(signal, ids, candidates, layer=layer,
            algorithm_policy=parallel._algorithm_policy(layer, gp))
        plans[layer] = pems.make_target_shards(ids, layer=layer, shard_count=parallel.SHARD_COUNT,
            upstream_identity_sha256=upstream[layer])
    context = parallel.DependenceContext(view, ids, signal, candidates, upstream, plans, gp)
    mi, granger, granger_audit = parallel.compute_parallel_dependence(context, max_workers=jobs)
    weekly = [pems.topk_adjacency_by_detector_id(pems.pearson_scores(signal[first:first + 2016]), ids,
              k=gp.layer_k)[0] for first in range(0, len(signal), 2016)]
    layers = dict(W_road=road, W_dist=spatial, W_corr=corr, W_mi=mi, W_gran=granger, W_layer5=weekly)
    operator, arrays, summary = construct_node_structure(layers, signal, impute, view)
    summary.update(fitting_rows=len(signal), first_fitting_timestamp_us=int(ticks[0]),
        last_fitting_timestamp_us=int(ticks[-1]), sampling_minutes=5, mi_rows=len(signal),
        granger_rows=len(signal), granger_lag_samples=2, granger_lag_minutes=10,
        dependence_process_count=jobs, target_shards_per_dependence_layer=parallel.SHARD_COUNT,
        granger_global_merge_audit=dict(granger_audit), weekly_slice_count=len(weekly),
        weekly_slice_rows=[[first, first + 2016] for first in range(0, len(signal), 2016)],
        graph_edge_counts={name: int(value.nnz // 2) for name, value in layers.items() if name != "W_layer5"},
        raw_observation_mask_use="fitting_observed_truth_marker_not_filled_truth",
        boundary_z_used_as_spectral_signal=False, held_block_read=False, validation_or_future_read=False)
    return TrainingGraphResult(layers, operator, arrays, summary)
