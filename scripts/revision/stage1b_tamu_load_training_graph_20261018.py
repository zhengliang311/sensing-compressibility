"""Exact all-pair TAMU target rows and complete-coordinate graph assembly."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import scipy.sparse as sp
from sensingcompress.graphs import multilayer as original_graphs

SCHEMA = "stage1b_tamu_load_training_graph_target_rows_20261018_r1"
POLICY = {
    "physical": dict(topology="all_2000_buses_including_intermediate_nodes", distance="BR_X_shortest_path",
        parallel_branches="parallel_impedance", nonpositive_or_nonfinite_reactance=1e-3,
        k=4, sigma_pu=0.5, symmetrize="maximum"),
    "pearson": dict(keep_negative=False, k=4, symmetrize="maximum"),
    "mi": dict(candidates="all_other_nodes_in_original_feature_order", rows="all_fitting_hours",
        k_neighbors=5, random_state=0, merge="all_directed_rows_then_arithmetic_symmetry_then_top4_then_maximum_symmetry"),
    "granger": dict(candidates="all_other_nodes", rows="all_continuous_hourly_fitting_rows",
        max_lag=3, lag_hours=3, alpha=0.05, standardize=True,
        estimator="original_joint_OLS_F_test", multiple_testing="original_pairwise_alpha_no_BH",
        merge="all_directed_cause_by_target_rows_then_maximum_symmetry"),
    "monthly": dict(period="real_calendar_month", k=4, keep_negative=False,
        node_reducer="mean_adjacency_times_edge_persistence"),
    "node": dict(weights="equal_unique_laplacian", physical_alias_count=1,
        spectrum="complete_dense_eigh", epsilon=0.05,
        signal="filled_training_model_MW_minus_this_fitting_view_analysis_mean"),
}
ROW_LAYERS = ("mi", "granger")


@dataclass(frozen=True)
class TargetRowBlock:
    layer: str
    view: str
    node_ids: np.ndarray
    fitting_rows: int
    targets: np.ndarray
    target_major_weights: np.ndarray


def _input_coordinates(X, targets, node_ids):
    X = np.asarray(X)
    targets = np.asarray(targets)
    node_ids = np.asarray(node_ids)
    if (X.ndim != 2 or X.dtype != np.float64 or min(X.shape) < 2 or not np.isfinite(X).all()
            or node_ids.shape != (X.shape[1],) or node_ids.dtype.kind not in "iu"
            or len(np.unique(node_ids)) != len(node_ids)
            or targets.ndim != 1 or targets.dtype.kind not in "iu" or not len(targets)
            or len(np.unique(targets)) != len(targets) or np.any(targets < 0) or np.any(targets >= X.shape[1])):
        raise ValueError("TAMU target rows require finite float64 input and unique physical/target coordinates")
    return X, targets.astype(np.int64), node_ids.astype(np.int64)


def _mi_target_rows(X, targets):
    estimator = original_graphs._require_mutual_info_regression()
    weights = np.zeros((len(targets), X.shape[1]), dtype=np.float64)
    for row, i in enumerate(targets):
        # Preserve the original complete feature order and per-target random seed.
        Y = X[:, i]
        Xrest = np.delete(X, i, axis=1)
        mi = estimator(Xrest, Y, n_neighbors=5, random_state=0)
        weights[row, :i] = mi[:i]
        weights[row, i + 1:] = mi[i:]
    return weights


def _granger_target_rows(X, targets):
    """Original granger_causality body, restricted only in its target-j loop."""
    from scipy.stats import f as f_dist

    T, N = X.shape
    X = (X - X.mean(axis=0, keepdims=True)) / (X.std(axis=0, keepdims=True) + 1e-12)
    p = 3
    n = T - p
    if n <= 2 * p + 1:
        raise ValueError(f"T={T} too small for max_lag={p}")
    X_lag = np.empty((n, p, N), dtype=np.float64)
    for l in range(p):
        X_lag[:, l, :] = X[p - 1 - l:T - 1 - l, :]
    Y = X[p:, :]
    df1, df2 = p, n - 2 * p - 1
    log10_eps = 1e-300
    weights = np.zeros((len(targets), N), dtype=np.float64)
    for row, j in enumerate(targets):
        Z_r = X_lag[:, :, j]
        ZrT_Zr = Z_r.T @ Z_r
        try:
            ZrT_Zr_inv = np.linalg.inv(ZrT_Zr + 1e-12 * np.eye(p))
        except np.linalg.LinAlgError:
            continue
        beta_r = ZrT_Zr_inv @ (Z_r.T @ Y[:, j])
        e_r = Y[:, j] - Z_r @ beta_r
        rss_r = float(e_r @ e_r)
        if rss_r <= 0:
            continue
        ZrT_X = np.einsum("nl,nki->lki", Z_r, X_lag)
        proj = np.einsum("lki,jl->jki", ZrT_X, Z_r @ ZrT_Zr_inv)
        X_perp = X_lag - proj
        for i in range(N):
            if i == j:
                continue
            Zi_perp = X_perp[:, :, i]
            ZpT_Zp = Zi_perp.T @ Zi_perp
            try:
                ZpT_Zp_inv = np.linalg.inv(ZpT_Zp + 1e-12 * np.eye(p))
            except np.linalg.LinAlgError:
                continue
            beta_i = ZpT_Zp_inv @ (Zi_perp.T @ e_r)
            e_f = e_r - Zi_perp @ beta_i
            rss_f = float(e_f @ e_f)
            if rss_f <= 0:
                continue
            F = ((rss_r - rss_f) / df1) / (rss_f / df2)
            if F <= 0 or not np.isfinite(F):
                continue
            pval = 1.0 - f_dist.cdf(F, df1, df2)
            if pval < 0.05:
                # The persisted row indexes targets, columns index causes.
                weights[row, i] = -float(np.log10(pval + log10_eps))
    return weights


def compute_target_rows(X, targets, *, layer, view, node_ids):
    if layer not in ROW_LAYERS or not isinstance(view, str) or not view:
        raise ValueError("explicit TAMU layer and fitting view required")
    X, targets, node_ids = _input_coordinates(X, targets, node_ids)
    weights = _mi_target_rows(X, targets) if layer == "mi" else _granger_target_rows(X, targets)
    return TargetRowBlock(layer, view, node_ids.copy(), len(X), targets, weights)


def merge_directed_rows(blocks, *, layer, view, node_ids, fitting_rows):
    """Require each target exactly once before any global graph operation.

    MI returns the original target-by-feature matrix. Granger returns the
    original cause-by-target adjacency, not the persisted target-major layout.
    """
    if layer not in ROW_LAYERS:
        raise ValueError("unknown TAMU row layer")
    node_ids = np.asarray(node_ids)
    if node_ids.ndim != 1 or node_ids.dtype.kind not in "iu" or len(np.unique(node_ids)) != len(node_ids):
        raise ValueError("expected TAMU physical node axis differs")
    N = len(node_ids)
    seen = np.zeros(N, dtype=bool)
    merged = np.zeros((N, N), dtype=np.float64)
    for block in blocks:
        targets = np.asarray(block.targets)
        rows = np.asarray(block.target_major_weights)
        if (block.layer != layer or block.view != view or block.fitting_rows != fitting_rows
                or not np.array_equal(block.node_ids, node_ids)
                or targets.ndim != 1 or targets.dtype.kind not in "iu" or not len(targets)
                or np.any(targets < 0) or np.any(targets >= N) or len(np.unique(targets)) != len(targets)
                or rows.dtype != np.float64 or rows.shape != (len(targets), N)
                or not np.isfinite(rows).all() or np.any(rows < 0.0)):
            raise ValueError("TAMU row block layer/view/physical axis or weights differ")
        if np.any(seen[targets]):
            raise ValueError("duplicate TAMU target coordinates")
        if np.any(rows[np.arange(len(targets)), targets] != 0.0):
            raise ValueError("TAMU target self-edge differs from original estimator")
        merged[targets] = rows
        seen[targets] = True
    if not seen.all():
        raise ValueError("missing TAMU target coordinates; no partial graph publication")
    return merged if layer == "mi" else merged.T.copy()


def merge_and_finalize(blocks, *, layer, view, node_ids, fitting_rows):
    directed = merge_directed_rows(blocks, layer=layer, view=view, node_ids=node_ids, fitting_rows=fitting_rows)
    if layer == "mi":
        matrix = 0.5 * (directed + directed.T)
        np.fill_diagonal(matrix, 0.0)
        keep_mask = np.zeros_like(matrix, dtype=bool)
        for i in range(len(node_ids)):
            order = np.argsort(matrix[i])[::-1][:4]
            keep_mask[i, order] = True
        matrix = np.where(keep_mask, matrix, 0.0)
    else:
        matrix = directed
    graph = sp.csr_matrix(matrix)
    graph = graph.maximum(graph.T)
    graph.setdiag(0.0)
    graph.eliminate_zeros()
    return graph.tocsr()


def electrical_distance_knn(node_ids, all_bus_ids, branches):
    """Original TAMU electrical math without importing the cache-writing producer.

    ``branches`` is the original ordered F_BUS/T_BUS/BR_X sequence. Shortest
    paths retain the complete topology, not an induced load-bus graph.
    """
    import networkx as nx

    node_ids, all_bus_ids = np.asarray(node_ids), np.asarray(all_bus_ids)
    if (node_ids.ndim != 1 or all_bus_ids.ndim != 1 or node_ids.dtype.kind not in "iu"
            or all_bus_ids.dtype.kind not in "iu" or len(set(all_bus_ids.tolist())) != len(all_bus_ids)
            or not set(node_ids.tolist()).issubset(set(all_bus_ids.tolist()))):
        raise ValueError("TAMU electrical endpoint/full-topology bus axes differ")
    graph = nx.Graph()
    graph.add_nodes_from(map(int, all_bus_ids))
    for u, v, reactance in branches:
        u, v, z = int(u), int(v), float(reactance)
        if u not in graph or v not in graph:
            raise ValueError("branch endpoint absent from complete bus topology")
        if not np.isfinite(z) or z <= 0:
            z = 1e-3
        if graph.has_edge(u, v):
            z = 1.0 / (1.0 / graph[u][v]["weight"] + 1.0 / z)
        graph.add_edge(u, v, weight=z)
    n = len(node_ids)
    distances = np.full((n, n), np.inf)
    np.fill_diagonal(distances, 0.0)
    for i, source in enumerate(node_ids):
        lengths = nx.single_source_dijkstra_path_length(graph, int(source), weight="weight")
        for j, destination in enumerate(node_ids):
            if int(destination) in lengths:
                distances[i, j] = lengths[int(destination)]
    rows, columns, values = [], [], []
    for i in range(n):
        count = 0
        for j in np.argsort(distances[i]):
            if count >= 4:
                break
            if i == j or not np.isfinite(distances[i, j]):
                continue
            rows.append(i)
            columns.append(int(j))
            values.append(float(np.exp(-(distances[i, j] ** 2) / (2 * 0.5 ** 2))))
            count += 1
    result = sp.csr_matrix((values, (rows, columns)), shape=(n, n))
    result = result.maximum(result.T)
    result.setdiag(0.0)
    result.eliminate_zeros()
    return result.tocsr()


def fitting_calendar(signal, timestamps_us, node_ids, *, month_count):
    signal = np.asarray(signal)
    ticks = np.asarray(timestamps_us)
    ids = np.asarray(node_ids)
    hours = (744, 696, 744, 720, 744, 720)
    if month_count not in (2, 4, 6):
        raise ValueError("TAMU fitting calendar has only two, four or six months")
    if (signal.dtype != np.float64 or signal.shape != (sum(hours[:month_count]), len(ids))
            or ids.ndim != 1 or ids.dtype.kind not in "iu" or len(np.unique(ids)) != len(ids)
            or ticks.dtype != np.int64 or ticks.shape != (len(signal),)
            or not np.isfinite(signal).all()):
        raise ValueError("TAMU filled MW fitting axes differ")
    expected = np.datetime64("2016-01-01T00", "us").astype(np.int64) + np.arange(len(signal)) * 3600000000
    if not np.array_equal(ticks, expected):
        raise ValueError("TAMU Granger and monthly layers require the exact continuous hourly calendar")
    labels = [f"2016-{month:02d}" for month in range(1, month_count + 1)]
    edges = np.cumsum((0,) + hours[:month_count])
    return labels, [slice(int(edges[i]), int(edges[i + 1])) for i in range(month_count)]


def construct_node_structure(layers, fitting_signal):
    """Reuse the established physical-node collapse and full-spectrum science."""
    import stage2_actionable_node_bandwidth as node_math

    n = fitting_signal.shape[1]
    temporal, temporal_record = node_math._collapse_layer5_adjacencies(
        layers["W_layer5"], mode="stable", symmetry_tolerance=1e-11)
    names = ("W_dist", "W_corr", "W_mi", "W_gran", "W_layer5")
    adjacency = [layers[name] if name != "W_layer5" else temporal for name in names]
    laplacians = [node_math.normalized_laplacian(value, audit_dense_limit=n) for value in adjacency]
    collapsed = node_math.collapse_node_laplacians(laplacians, names=names, audit_dense_limit=n)
    basis = node_math.compute_low_frequency_basis(collapsed.operator, solver="dense", dense_limit=n)
    center = np.asarray(fitting_signal.mean(axis=0), dtype=np.float64)
    curve = node_math.spectral_energy_curve(fitting_signal - center[None, :], basis,
        epsilon=0.05, operator=collapsed.operator, audit_dense_limit=n)
    arrays = {"eigenvalues.npy": basis.eigenvalues, "node_basis.npy": basis.eigenvectors,
        "relative_residuals.npy": basis.relative_residuals, "analysis_center_mw.npy": center,
        "training_modal_energy.npy": curve.modal_energy,
        "training_cumulative_energy.npy": curve.cumulative_energy,
        "training_tail_energy.npy": curve.tail_energy}
    summary = dict(physical_node_count=n, complete_spectrum=basis.spectrum_complete, solver=basis.solver,
        maximum_eigenpair_residual=basis.maximum_residual, basis_orthogonality_error=basis.orthogonality_error,
        training_energy_total=curve.energy_total, epsilon=0.05, K_op=curve.K_op, resolved=curve.resolved,
        certified_eigenspace_block_ends=list(curve.certified_block_ends),
        logical_layer_weights=list(collapsed.weights), operator_construction=collapsed.construction_record,
        monthly_layer_reduction=temporal_record,
        interpretation="training_structure_only_not_out_of_sample_mechanism_or_sensor_quantity")
    return collapsed.operator, arrays, summary
