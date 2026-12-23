"""Offline dense references and process-level checks for the five-layer L2 path."""

import os

import numpy as np
import pytest
from scipy import sparse

from scripts.v2 import benchmark_phase2c_d4_and_l2 as bench
from sensingcompress.v2 import receipts, representation as rep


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
                "--threads", "1"])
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


def test_sparse_parity_includes_placements_and_validation(tmp_path):
    bench.main(["--mode", "sparse-parity", "--out-dir", str(tmp_path), "--sizes", "80",
                "--train-rows", "240", "--threads", "1"])
    row, = receipts.load(tmp_path / "sparse_parity_benchmark.json")["rows"]
    assert row["status"] == "ok" and row["discrepancies"] == 0
    assert row["max_abs_laplacian_diff"] < 1e-12 and row["retention_max_abs_diff"] < 1e-12
    assert row["max_abs_covariance_diff"] < 1e-12
    for name in ("K_std", "K_optw"):
        assert row[name]["dense"] == row[name]["sparse"]
    labels = ["placements"]
    if row["weights"] != [.2] * 5:
        labels.append("equal_weight_placements")
    for label in labels:
        for name in ("P2_phys", "P2_std"):
            result = row[label][name]
            assert result["order_exact_match"] and result["jaccard"] == 1.
            assert result["rmse_max_abs_diff"] < 1e-12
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
