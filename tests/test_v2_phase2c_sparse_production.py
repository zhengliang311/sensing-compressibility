"""Offline dense references and process-level checks for the five-layer L2 path."""

import os

import numpy as np
import pytest
from scipy import sparse

from scripts.v2 import benchmark_phase2c_d4_and_l2 as bench
from sensingcompress.v2 import phase2a, placement, receipts, representation as rep


@pytest.fixture
def panel():
    rng = np.random.default_rng(42)
    n = 91  # More sites than the correlation screen and a partial final block.
    edges = sparse.diags(rng.uniform(.1, 1., n - 1), 1, shape=(n, n), format="csr")
    signal = rng.normal(size=(430, n))
    signal[:, 1] = signal[:, 0] ** 2
    signal[1:, 2] += 2 * signal[:-1, 0]
    signal *= rng.uniform(.5, 3., n)
    return signal[:353], signal[353:], edges + edges.T


def test_sparse_layers_and_blends_match_dense(panel):
    train, _, graph = panel
    z = rep.standardize_window(train)
    dense = rep.layers(z, graph)
    laps = rep.sparse_layers(z, graph, block_size=17)
    assert len(laps) == 5
    for actual, expected in zip(laps, dense, strict=True):
        assert isinstance(actual, sparse.csr_matrix)
        assert np.max(np.abs(actual.toarray() - expected)) < 1e-12
    for w in (np.full(5, .2), np.array([.35, .25, .2, .15, .05])):
        combined = rep.combine_sparse(laps, w)
        assert isinstance(combined, sparse.csr_matrix)
        assert np.max(np.abs(combined.toarray() - rep.combine(dense, w))) < 1e-12


def test_dense_and_block_neighbors_break_boundary_ties_by_site():
    scores = np.eye(100)
    scores[99, :7] = .75
    scores[99, [62, 95]] = [.2581988897471611, .2581988897471612]
    expected = [*range(7), 62]
    assert np.flatnonzero(rep._neighbors(scores, 8)[99]).tolist() == expected
    block = rep._neighbor_block(scores[99:], 99, 8)
    np.testing.assert_array_equal(block.indices, expected)


@pytest.mark.parametrize("repeated", [False, True])
def test_poisson_count_layer_order_and_service_parity(repeated):
    y = np.random.default_rng(123).poisson(.2, (152, 100)).astype(float)
    if repeated:
        y[:, 2::10] = y[:, 1::10]
        y[:, 0] = 0.
    _check_count_parity(y, 120, 100 - repeated, nonnegative=False)


def test_paired_poisson_count_layer_order_and_service_parity():
    y = np.random.default_rng(123).poisson(.02, (608, 100)).astype(float)
    y[:, 1::2] = y[:, ::2]
    _check_count_parity(y, 576, 100, nonnegative=True)


def test_schur_numerical_ties_use_site_index_without_hiding_larger_gains():
    cov = np.diag([1., 1. + 2e-13, 1. + 2e-11])
    np.testing.assert_array_equal(placement.a_optimal(cov, [1, 0, 2]), [2, 0, 1])


def _check_count_parity(y, rows, supported, *, nonnegative):
    train, val = bench._panel(100, rows)
    train.nonnegative = nonnegative
    train.y, val.y = y[:rows], y[rows:]
    train.mask, val.mask = np.isfinite(train.y), np.isfinite(val.y)
    fit = phase2a._prefix(train, rows)
    assert fit.support.sum() == supported
    pool, held, _ = bench._layout(fit, .7)
    budgets = [5, 10, 20, 30, 50, 70]

    def evaluate(lap):
        fit.decoder = placement.fit_covariance(fit.z, lap, bench.FUSION).std
        for target in (fit.target_var, fit.support.astype(float)):
            order = placement.a_optimal(fit.decoder, pool, max_budget=70, target_weights=target)
            scores = phase2a._curve(fit, val.y, val.mask, held, order, budgets)
            yield order, np.array([s["rmse"] for s in scores])

    with bench.threadpool_limits(1):
        dense = rep.layers(fit.z, train.W_phys)
        ref = list(evaluate(rep.combine(dense, np.full(5, .2))))
        for size in (17, 512):
            csr = rep.sparse_layers(fit.z, train.W_phys, block_size=size)
            for d, s in zip(dense, csr, strict=True):
                assert np.max(np.abs(d - s.toarray())) < 1e-12
            actual = list(evaluate(rep.combine_sparse(csr, np.full(5, .2))))
            for (order, rmse), (other, score) in zip(ref, actual, strict=True):
                np.testing.assert_array_equal(order, other)
                assert np.max(np.abs(rmse - score)) < 1e-12


def test_fit_covariance_consumes_csr_representation_for_every_fusion(panel):
    train, _, graph = panel
    z = rep.standardize_window(train)
    fitted = rep.fit_representation(train, graph, np.full(5, .2), 0, sparse_graph_layers=True)
    assert sparse.isspmatrix_csr(fitted.L)
    for mode in ("lw", "covariance", "precision_raw", "precision_corr", "precision"):
        params = dict(bench.FUSION, fusion=mode)
        expected = placement.fit_covariance(z, fitted.L.toarray(), params).std
        for lap in (fitted.L, sparse.csr_array(fitted.L)):
            actual = placement.fit_covariance(z, lap, params).std
            assert isinstance(actual, np.ndarray)
            assert np.max(np.abs(actual - expected)) < 1e-12


def test_poisson_end_to_end_q3_parity(monkeypatch):
    train, val = bench._panel(100, 120)
    y = np.random.default_rng(123).poisson(.2, (152, 100)).astype(float)
    train.y, val.y = y[:120], y[120:]
    train.mask, val.mask = np.isfinite(train.y), np.isfinite(val.y)
    monkeypatch.setattr(bench, "_panel", lambda n, rows: (train, val))
    row = dict(n=100, train_rows=120, max_budget_frac=.7, stages={})
    progress = bench._Progress(None, row)
    monkeypatch.setattr(progress, "flush", lambda: None)
    with bench.threadpool_limits(1):
        bench._parity(progress)
    assert row["discrepancies"] == 0, row["retention"]
    for name in ("P2_phys", "P2_std"):
        result = row["placements"][name]
        assert result["order_exact_match"] and result["rmse_max_abs_diff"] < 1e-12
        assert all(result["q3"][key]["decision_exact_match"] for key in ("option_a", "option_b"))


def test_sparse_rewire_preserves_degrees_and_weights(panel, monkeypatch):
    _, _, graph = panel

    def reject_dense(*args, **kwargs):
        pytest.fail("Rewiring densified the graph")

    monkeypatch.setattr(sparse.csr_matrix, "toarray", reject_dense)
    monkeypatch.setattr(sparse.csr_matrix, "todense", reject_dense)
    rewired = rep.rewire_degree_preserving_sparse(graph, np.random.default_rng(7))
    assert isinstance(rewired, sparse.csr_matrix)
    assert (rewired != graph).nnz > 0
    assert not (rewired != rewired.T).nnz and not rewired.diagonal().any()
    np.testing.assert_array_equal(rewired.getnnz(axis=1), graph.getnnz(axis=1))
    np.testing.assert_array_equal(np.sort(rewired.data), np.sort(graph.data))


def test_adaptive_bandwidth_grows_and_reports_a_binding_cap():
    graph = sparse.diags([1., 1.], [-1, 1], shape=(120, 120), format="csr")
    lap = rep.sparse_laplacian(graph)
    basis = np.linalg.eigh(lap.toarray())[1]
    # Equal energy in 26 consecutive modes implies K95 = ceil(.95 * 26).
    z = np.vstack((basis[:, :26].T, -basis[:, :26].T))
    dense_energy = np.sum((z @ basis) ** 2, axis=0) / np.sum(z ** 2)
    dense_k = np.searchsorted(dense_energy.cumsum(), .95) + 1
    u, energy, info = rep.sparse_basis_and_bandwidth(lap, z, k_init=10, k_step=10)
    assert info["used_sparse"] and info["k_requested"] >= dense_k
    assert info["k_resolved"] == dense_k == 25
    assert info["energy_captured"] >= .95 and not info["truncated_below_target"]
    assert u.shape == (120, len(energy))
    np.testing.assert_allclose(energy, dense_energy[:len(energy)], atol=1e-12, rtol=0)
    _, _, limited = rep.sparse_basis_and_bandwidth(lap, z, k_init=10, k_step=10, k_max=18)
    assert limited["k_resolved"] == 18 and limited["truncated_below_target"]
    assert limited["energy_captured"] == pytest.approx(18 / 26)


def test_partial_target_hit_at_last_mode_requests_rest_of_tied_block():
    edge = np.ones(59)
    edge[29] = 1e-7
    graph = sparse.diags([edge, edge], [-1, 1], format="csr")
    train = np.sqrt(np.asarray(graph.sum(1)).T)  # Exactly the first mode.
    _, _, info = rep.sparse_basis_and_bandwidth(rep.sparse_laplacian(graph), train,
                                                k_init=1, k_step=4)
    assert info["requests"] == [1, 5] and info["used_sparse"]
    assert info["k_raw_before_tie"] == 1 and info["expanded_for_tie"]
    assert info["k_resolved"] == info["boundary_multiplicity"] == 2
    assert info["boundary_gap"] > 1e-8
    with pytest.raises(ValueError, match="k_max cuts"):
        rep.sparse_basis_and_bandwidth(rep.sparse_laplacian(graph), train, k_max=1)
    capped, _, info = rep.sparse_basis_and_bandwidth(rep.sparse_laplacian(graph), train,
                                                     k_max=2)
    assert capped.shape[1] == info["k_resolved"] == 2
    assert info["boundary_gap"] > 1e-8
    for csr in (False, True):
        fitted = rep.fit_representation(np.outer(np.tile([-1., 1.], 10), train),
                                        graph, np.eye(5)[0], 0, sparse_graph_layers=csr)
        opt = fitted.spectral["K_optw"]
        assert opt["k_raw_before_tie"] == 1 and opt["expanded_for_tie"]
        assert opt["k_resolved"] == fitted.metrics["K_optw"] == 2
        assert fitted.spectral["K_std"]["k_resolved"] == fitted.metrics["K_std"]


@pytest.fixture
def four_cycles():
    m = 400
    cycle = sparse.diags([1.] * 4, [1 - m, -1, 1, m - 1], shape=(m, m), format="csr")
    graph = sparse.kron(sparse.eye(4), cycle)
    train = np.outer([-1., 1.], np.repeat([1., -1., -1., 1.], m))
    val = np.outer([-1., 1.], np.ones(4 * m))
    return graph, train, val


@pytest.mark.parametrize("weak_bridges", [False, True])
def test_four_cycle_k95_projector_dense_and_partial(four_cycles, weak_bridges):
    graph, train, val = four_cycles
    if weak_bridges:
        # The four lowest eigenvalues split, but remain in the same tolerance block.
        j = 400 * np.arange(3)
        bridges = sparse.csr_matrix((np.full(3, 1e-6), (j, j + 400)), shape=graph.shape)
        graph = graph + bridges + bridges.T
        train, val = val, train
    lap = rep.sparse_laplacian(graph)
    dense = rep._laplacian(graph.toarray())
    np.testing.assert_array_equal(dense, lap.toarray())
    with bench.threadpool_limits(1):
        evals, ud = rep._eigh(dense)
        kd = rep._k95(rep._energy(train.T @ train, ud), evals)
        us, _, info = rep.sparse_basis_and_bandwidth(lap, train)
        assert info["used_sparse"] and info["k_requested"] == 512
        assert kd == info["k_resolved"] == info["boundary_multiplicity"] == 4
        assert info["boundary_gap"] > 1e-8 and info["boundary_residual"] < 1e-12
        pd, ps = ud[:, :kd], us[:, :info["k_resolved"]]
        assert np.max(np.abs(pd @ pd.T - ps @ ps.T)) < 1e-12
        rd, rs = (rep._projected_energy(val, basis).sum() for basis in (pd, ps))
        assert abs(rd - rs) < 1e-12
        if weak_bridges:
            assert 1e-10 < evals[3] - evals[0] < 1e-8
            assert info["k_raw_before_tie"] == 1 and info["expanded_for_tie"]
        else:
            assert abs(rd - 1.) < 1e-12 and abs(rs - 1.) < 1e-12


def test_nullspace_basis_order_does_not_change_k95_or_retention(four_cycles):
    graph, train, val = four_cycles
    u = train[1] / np.linalg.norm(train[1])
    v = val[1] / np.linalg.norm(val[1])
    lap = rep.sparse_laplacian(graph)
    assert np.linalg.norm(lap @ u) + np.linalg.norm(lap @ v) < 1e-12
    for raw, basis in enumerate((np.column_stack((u, v)), np.column_stack((v, u))), 1):
        energy = rep._projected_energy(train, basis)
        assert rep._k95(energy) == raw
        k = rep._k95_with_ties(energy, np.zeros(2))
        assert k == 2
        assert abs(rep._projected_energy(val, basis[:, :k]).sum() - 1.) < 1e-12


def test_sparse_fit_and_validation_retention(panel):
    train, val, graph = panel
    weights = np.array([.15, .4, .25, .1, .1])
    dense = rep.fit_representation(train, graph, weights, 1)
    fitted = rep.fit_representation(train, graph, weights, 1, sparse_graph_layers=True)
    assert isinstance(fitted.L, sparse.csr_matrix)
    for name in ("K_raw", "K_std", "K_optw", "d95"):
        assert fitted.metrics[name] == dense.metrics[name]
    assert fitted.metrics["d_eff"] == pytest.approx(dense.metrics["d_eff"], abs=1e-12)
    z_val = rep.standardize_window(val, train.mean(0), train.std(0))
    assert rep.retention(fitted, z_val) == pytest.approx(rep.retention(dense, z_val), abs=1e-12)


def test_production_l2_restart_and_stage_progress(tmp_path):
    bench.main(["--mode", "production-l2", "--out-dir", str(tmp_path), "--sizes", "80,160",
                "--train-rows", "240", "--max-budget-frac", ".70", "--sparse-layers",
                "--threads", "1", "--require-all-ok"])
    rows = receipts.load(tmp_path / "production_l2_benchmark.json")["rows"]
    assert [r["n"] for r in rows] == [80, 160]
    for row in rows:
        assert row["status"] == "ok" and row["restart_exact_match"] is True
        assert row["spectral"]["energy_captured"] >= .95
        assert not row["spectral"]["truncated_below_target"]
        assert row["schur_steps"] == row["n"] * 7 // 10
        assert len(row["layer_nnz"]) == 5 and min(row["layer_nnz"]) > 0
        assert {"layers", "combine", "spectral", "ledoit_wolf", "fusion", "schur_placement",
                "save_state", "cold_restart"} <= row["stages"].keys()
        for stage in row["stages"].values():
            assert stage["wall_seconds"] > 0 and stage["stage_rss_mb"] > 0
            assert stage["cumulative_peak_rss_mb"] > 0
    progress = receipts.load(tmp_path / "stage_progress.json")
    assert progress["n"] == 160 and progress["status"] == "ok"
    assert progress["active_stage"] is None


def test_production_requires_all_sizes_and_exact_restarts(tmp_path, monkeypatch):
    args = ["--mode", "production-l2", "--out-dir", str(tmp_path), "--sizes", "10458",
            "--train-rows", "35136", "--require-all-ok"]
    with pytest.raises(SystemExit, match="Incomplete qualification"):
        bench.main(args)
    row, = receipts.load(tmp_path / "production_l2_benchmark.json")["rows"]
    assert row["status"] == "skipped" and row["reason"] == "max_ram_gb"
    assert row["workspace_bytes"] / 2**30 == pytest.approx(13.6887, abs=.0001)

    # Check the higher allowance and a missing/failed replay without allocating the panel.
    monkeypatch.setattr(bench, "_available_bytes", lambda: 64 * 2**30)
    for replay in ({}, {"restart_exact_match": False}):
        def incomplete(row, *args):
            row.update(status="ok", **replay)
        monkeypatch.setattr(bench, "_run_case", incomplete)
        with pytest.raises(SystemExit, match="Incomplete qualification"):
            bench.main([*args, "--max-ram-gb", "48"])
        row, = receipts.load(tmp_path / "production_l2_benchmark.json")["rows"]
        assert row["status"] == "ok"


def test_sparse_parity_includes_placements_and_validation(tmp_path):
    bench.main(["--mode", "sparse-parity", "--out-dir", str(tmp_path), "--sizes", "80",
                "--train-rows", "240", "--threads", "1"])
    row, = receipts.load(tmp_path / "sparse_parity_benchmark.json")["rows"]
    assert row["status"] == "ok" and row["discrepancies"] == 0
    assert row["budget_convention"] == "round5_legacy_ceil_total"
    assert row["q3_stops"][-1] == row["train_rows"] and len(row["q3_stops"]) > 2
    assert {"physical_only", "degree_rewired", "train_pca", "best_train_single_layer",
            "R1_std_eq", "R2_std_optw"} <= row["retention"].keys()
    assert row["max_abs_laplacian_diff"] < 1e-12 and row["retention_max_abs_diff"] < 1e-12
    assert row["max_abs_covariance_diff"] < 1e-12
    for name in ("K_std", "K_optw"):
        assert row[name]["dense"] == row[name]["sparse"]
    for name in ("R1_std_eq", "R2_std_optw"):
        assert row["retention"][name]["curve_modes"] == row["K_optw"]["dense"]
        assert row["retention"][name]["curve_max_abs_diff"] < 1e-12
    labels = ["placements"]
    if row["weights"] != [.2] * 5:
        labels.append("equal_weight_placements")
    for label in labels:
        for name in ("P2_phys", "P2_std"):
            result = row[label][name]
            assert result["order_exact_match"] and result["jaccard"] == 1.
            assert result["rmse_max_abs_diff"] < 1e-12
            for key in ("option_a", "option_b"):
                q3 = result["q3"][key]
                assert q3["decision_exact_match"] and q3["queries"] == len(phase2a.THRESHOLDS)
                assert q3["dense"] == q3["sparse"]
                assert None in q3["dense"] and any(b in row["budgets"] for b in q3["dense"])
    progress = receipts.load(tmp_path / "stage_progress.json")
    assert progress["n"] == 80 and progress["status"] == "ok"


def _interrupt_worker(path, row, mode, threads, state):
    with bench._Progress(path, row).stage("spectral"):
        os._exit(17)


def test_abrupt_worker_exit_preserves_last_stage(tmp_path, monkeypatch):
    monkeypatch.setattr(bench, "_worker", _interrupt_worker)
    row = dict(n=80)
    bench._run_case(row, "production-l2", 1, tmp_path)
    assert row == receipts.load(tmp_path / "stage_progress.json")
    assert row["status"] == "failed" and row["failure_category"] == "worker_exit"
    assert row["n"] == 80 and row["active_stage"] == "spectral"
    assert row["exit_code"] == 17 and row["stage_rss_mb"] > 0


def test_chunked_training_statistics_and_standardization_match_full_window(monkeypatch):
    from sensingcompress.v2 import data_loading as dl

    rng = np.random.default_rng(807)
    y = rng.normal(size=(1024, 1025))
    y[:, 0], y[:, 512] = np.nan, 2.
    y[::7, -1] = np.inf
    mask = rng.random(y.shape) > .2
    valid = mask & np.isfinite(y)
    counts = valid.sum(0).clip(min=1)
    mean = np.sum(y, axis=0, where=valid) / counts
    diff = np.where(valid, y - mean, 0.)
    sd = np.sqrt(np.einsum("ij,ij->j", diff, diff) / counts)
    scale = np.where(sd > 0, sd, 1.)

    # A full-width deviation array at this stage would restore the RAM spike.
    widths = []
    subtract = np.subtract

    def record_width(x, *args, **kwargs):
        if x.ndim == 2 and len(x) == len(y):
            widths.append(x.shape[1])
        return subtract(x, *args, **kwargs)

    with monkeypatch.context() as m:
        m.setattr(np, "subtract", record_width)
        filled, mu, fitted_sd = dl.fit_window(y, mask, observed_scale=True, max_gap_steps=4)
        assert sum(widths) == y.shape[1] and max(widths) <= 512
        widths.clear()
        standardized = rep.standardize_window(filled, mu, fitted_sd)
        assert sum(widths) == y.shape[1] and max(widths) <= 512
    assert np.max(np.abs(mu - mean)) < 1e-14
    assert np.max(np.abs(fitted_sd - scale)) < 1e-14
    np.testing.assert_array_equal(dl.supported_inputs(y, mask), sd > 0)
    assert np.max(np.abs(standardized - (filled - mean) / scale)) < 1e-14
    center, std = filled.mean(0), filled.std(0)
    std[std == 0] = 1.
    assert np.max(np.abs(np.array(dl.window_stats(filled)) - [center, std])) < 1e-14
    expected = (filled - center) / std
    assert rep.standardize_window(filled, out=filled) is filled
    assert np.max(np.abs(filled - expected)) < 1e-14
