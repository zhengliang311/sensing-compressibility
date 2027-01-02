"""Synthetic comparisons with the frozen D4, Decoder and Phase 2C placement."""
import subprocess
import sys
from types import SimpleNamespace
import warnings

import numpy as np
import pandas as pd
import pytest
import torch
from scipy import sparse
from scipy.sparse.csgraph import laplacian
from threadpoolctl import threadpool_limits

from scripts.v2 import materialize_phase2b_canaries as materialize
from scripts.v2 import run_phase2c_prescale_diagnostics as phase2
from scripts.v2 import run_phase3_decoders_d4 as runner
from sensingcompress.v2 import decoders, phase2a, phase2c_controls, placement, receipts
from sensingcompress.v2 import phase3_d4_scalable as scalable
from sensingcompress.v2 import transformer_d4 as frozen


@pytest.fixture(scope="module", autouse=True)
def single_thread():
    threads = torch.get_num_threads()
    with threadpool_limits(1), torch.random.fork_rng(devices=[]):
        torch.set_num_threads(1)
        yield
    torch.set_num_threads(threads)


@pytest.fixture
def panel():
    # Three components, with no retained sensor in the last one.
    edges = np.linspace(.1, 1., 35)
    edges[[13, 26]] = 0
    graph = sparse.diags([edges, edges], [-1, 1], format="csr")
    rng = np.random.default_rng(329)
    y = rng.normal(size=(80 + 135, 36)) * np.geomspace(.2, 3., 36) + 1.
    y[rng.random(y.shape) < .17] = np.nan
    sites = np.array([17, 1, 20, 2, 11, 5, 22, 9])
    y[81, sites] = np.nan
    y[82:85, sites[sites < 14]] = np.nan
    y[80:, sites[-1]] = np.nan
    train = SimpleNamespace(y=y[:80], mask=np.isfinite(y[:80]), nonnegative=False)
    fit = phase2a._prefix(train, 80)
    return SimpleNamespace(graph=graph, L=laplacian(graph, normed=True).tocsr(),
                           train=train, fit=fit, S=sites, H=np.array([0, 8, 13, 16, 24, 31, 35]),
                           val=y[80:], mask=np.isfinite(y[80:]))


def _error(actual, expected, tol=1e-6):
    assert actual.shape == expected.shape
    if isinstance(actual, torch.Tensor):
        delta = (actual.detach().double() - expected.detach().double()).abs().max().item()
    else:
        delta = np.max(np.abs(actual - expected))
    assert delta <= tol
    return delta


@pytest.mark.parametrize("variant", frozen.D4_EXTENDED_NAMES)
@pytest.mark.parametrize("csr", [False, True], ids=["dense", "csr"])
def test_d4_parity(panel, variant, csr):
    p = panel
    lap = p.L if csr else p.L.toarray()
    args = lap, p.S, variant
    seed = frozen.SEED + 1
    torch.manual_seed(seed)
    reference = frozen.CausalGraphTemporalTransformer(*args, seed=seed)
    torch.manual_seed(seed)
    model = scalable.ScalableCausalGraphTemporalTransformer(*args, seed=seed)
    z = torch.as_tensor(p.train.y, dtype=torch.float32)
    mask = torch.as_tensor(p.train.mask)
    rows = torch.tensor([77, 0, 1, 24, 4, 79])
    windows = scalable.extract_windows_for_rows(
        z[:, p.S], mask[:, p.S], rows, 4, variant == frozen.SPATIAL_ONLY)
    assert torch.equal(windows, reference.windows(z, mask, rows))
    expected, result = reference(z, mask), model(z, mask)
    forward = _error(result, expected)
    expected.square().mean().backward()
    result.square().mean().backward()
    grads = max(_error(a.grad, b.grad) for a, b in zip(
        model.parameters(), reference.parameters(), strict=True))

    options = dict(epochs=3, max_train_rows=None, val_fraction=.15, patience=6,
                   batch_size=13, seed=seed, weight_decay=1e-4)
    data = p.train.y, p.train.mask, p.fit.mu, p.fit.sd, *args
    ref_state, ref_info = frozen.fit_d4(*data, **options)
    state, info = scalable.fit_d4_scalable(*data, **options)
    for key in ("epochs", "best_epoch", "training_rows", "es_rows", "parameters"):
        assert info[key] == ref_info[key]
    assert abs(info["best_es_loss"] - ref_info["best_es_loss"]) <= 1e-6
    assert state["weights"].keys() == ref_state["weights"].keys()
    weights = max(_error(w, ref_state["weights"][k]) for k, w in state["weights"].items())
    for key in ("tail", "tail_mask"):
        assert torch.equal(state[key], ref_state[key])

    validation = p.val, p.mask, p.fit.mu, p.fit.sd, *args
    pred, diag = frozen.score_d4(ref_state, *validation, sentinels=p.H)
    support = p.fit.support.copy()
    support[p.H[-1]] = False
    out, cost = scalable.score_d4_scalable(state, *validation, sentinels=p.H, support=support)
    score = _error(out, pred, 1e-5)
    live = p.mask[:, p.H]
    sq = np.where(live, (pred[:, p.H] - p.val[:, p.H])**2, 0.)
    site_mse = sq.sum(0) / live.sum(0) / p.fit.sd[p.H]**2
    rmse = abs(cost["rmse"] - np.sqrt(sq.sum() / live.sum()))
    assert rmse <= 1e-6 and cost["n_cells"] == live.sum()
    assert cost["standardized_sites"] == len(p.H) - 1
    assert abs(cost["equal_site_standardized_rmse"] - np.sqrt(site_mse[:-1].mean())) <= 1e-6
    for key in ("constrained_sites", "fallback_sites"):
        assert cost[key] == diag[key]
    print(f"forward={forward:.9g} gradients={grads:.9g} weights={weights:.9g} "
          f"predictions={score:.9g} rmse={rmse:.9g}")


def test_early_stop_on_constant_loss(panel):
    p = panel
    args = p.train.y, p.train.mask, p.fit.mu, p.fit.sd, p.L, p.S, "D4_full"
    opts = dict(lr=0., epochs=8, max_train_rows=None, val_fraction=.15, patience=2)
    _, expected = frozen.fit_d4(*args, **opts)
    _, actual = scalable.fit_d4_scalable(*args, **opts)
    assert actual["best_epoch"] == expected["best_epoch"] == 1
    assert actual["epochs"] == expected["epochs"] == 3


@pytest.mark.parametrize("hops", [0, 1, 2])
def test_topology_subsets_exclude_natural_full_support(panel, hops):
    # At one hop, site 1 can see both inputs and site 31 can see neither.
    sites = np.array([0, 2])
    held = np.array([1, 3, 31])
    model = frozen.CausalGraphTemporalTransformer(
        panel.L, sites, frozen.TOPOLOGY_CONSTRAINED, k_hops=hops)
    ref = model.sentinel_support(held)
    actual = scalable.topology_subsets(panel.L, sites, held, k_hops=hops)
    assert actual == (ref["constrained_sites"], ref["fallback_sites"])


LINEAR = {"D1": "D1_graph_reg_lmmse", "D2": "D2_tikhonov", "D3_inst": decoders.D3_INST,
          "D3_lag": decoders.D3_LAG, "D3_graph": decoders.D3_GRAPH}


@pytest.mark.parametrize(("name", "path"), [
    (name, path) for name in LINEAR
    for path in (("direct", "primal", "dual") if name.startswith("D3") else ("direct",))
])
def test_linear_parity(panel, name, path, monkeypatch):
    p = panel
    if path != "direct":
        monkeypatch.setattr(scalable, "DIRECT_LIMIT", 4)
    # The short training window gives t_eff < p even for instantaneous ridge.
    filled = p.fit.filled[:7] if path == "dual" else p.fit.filled
    cov = placement.ledoit_wolf(p.fit.z)[1]
    inputs = filled, p.fit.mu, p.fit.sd, cov
    param = {"D1": None, "D2": .01}.get(name, dict(alpha_rel=.25, gamma=.1))
    ref = decoders.Decoder(LINEAR[name], *inputs, p.L.toarray(), False, param)
    obs = p.S, p.val[:, p.S], p.mask[:, p.S]
    expected = ref.predict(*obs, preserve_measured=False)
    errors = []
    for targets in (None, p.H):
        model = scalable.ScalableDecoder(name, *inputs, p.L, False, param, targets=targets)
        pred = model.predict(*obs, preserve_measured=False)
        expected_cols = expected if targets is None else expected[:, targets]
        errors.append(_error(pred, expected_cols, 1e-8 if name == "D2" else 1e-6))
    if path == "direct":
        future = obs[1].copy()
        future[73:] += 100.
        changed = model.predict(p.S, future, obs[2], preserve_measured=False)
        np.testing.assert_array_equal(pred[:73], changed[:73])
    print(f"{name} {path} max_abs_diff={max(errors):.9g}")


@pytest.mark.parametrize("name", ["D3_inst", "D3_lag", "D3_graph"])
def test_cg_ridge_parity(panel, name, monkeypatch):
    p = panel
    args = (name, p.fit.filled, p.fit.mu, p.fit.sd, None, p.L, False,
            dict(alpha_rel=.25, gamma=.1))
    obs = p.S, p.val[:, p.S], p.mask[:, p.S]
    direct = scalable.ScalableDecoder(*args)
    expected = direct.predict(*obs, preserve_measured=False)

    def fail_gram(*args):
        pytest.fail("CG attempted to form a dense Gram matrix")

    monkeypatch.setattr(decoders, "_ridge_moments", fail_gram)
    monkeypatch.setattr(scalable, "_blocked_ridge", fail_gram)
    cg = scalable.ScalableDecoder(*args, solver="cg")
    actual = cg.predict(*obs, preserve_measured=False)
    print(f"{name} CG max_abs_diff={_error(actual, expected, 1e-6):.9g}")

    # Cross both automatic thresholds on the same small fixture.
    monkeypatch.setattr(scalable, "CG_LIMIT", len(p.S) - 1)
    auto = scalable.ScalableDecoder(*args, targets=p.H)
    _error(auto.predict(*obs), expected[:, p.H], 1e-6)


@pytest.mark.parametrize("name", ["D3_inst", "D3_lag", "D3_graph"])
def test_wide_dual_ridge(name):
    # Cross the actual 2,500-feature boundary with a small time-domain system.
    b = 2501 if name == "D3_inst" else 626
    n = b + 9
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    lap = laplacian(graph, normed=True).tocsr()
    rng = np.random.default_rng(7433)
    train = rng.normal(size=(17, n))
    data = train, train.mean(0), train.std(0), None
    sites, held = np.arange(b), np.arange(b, n)
    y = rng.normal(size=(9, b))
    y[1:5, [2, 5, 19]] = np.nan
    params = dict(alpha_rel=.25, gamma=.02)
    ref_lap = lap.toarray() if name == "D3_graph" else lap
    ref = decoders.Decoder(LINEAR[name], *data, ref_lap, False, params)
    model = scalable.ScalableDecoder(name, *data, lap, False, params, targets=held)
    expected = ref.predict(sites, y, np.isfinite(y))[:, held]
    actual = model.predict(sites, y, np.isfinite(y))
    print(f"{name} wide dual max_abs_diff={_error(actual, expected):.9g}")


def test_large_sparse_tikhonov(monkeypatch):
    """Compare the blocked sparse gain to independent per-time tridiagonal solves."""
    from scipy.linalg import solve_banded

    n = 2601
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    lap = laplacian(graph, normed=True).tocsr()
    sites, held = np.arange(0, n, 10), np.arange(4, n, 10)
    rng = np.random.default_rng(755)
    y = rng.normal(size=(6, len(sites)))
    live = rng.random(y.shape) > .08
    live[1] = False
    reg = .01

    def fail_dense(*args, **kwargs):
        pytest.fail("D2 converted a sparse matrix to dense")

    monkeypatch.setattr(sparse.csr_matrix, "toarray", fail_dense)
    model = scalable.ScalableDecoder("D2", None, np.zeros(n), np.ones(n), None, lap,
                                     False, reg, targets=held)
    actual = model.predict(sites, y, live)
    expected = np.zeros_like(actual)
    for i in np.flatnonzero(live.any(1)):
        cols = sites[live[i]]
        bands = np.zeros((3, n))
        bands[0, 1:] = reg * lap.diagonal(1)
        bands[1] = reg * lap.diagonal()
        bands[1, cols] += 1.
        bands[2, :-1] = reg * lap.diagonal(-1)
        rhs = np.zeros(n)
        rhs[cols] = y[i, live[i]]
        expected[i] = solve_banded((1, 1), bands, rhs)[held]
    print(f"D2 large max_abs_diff={_error(actual, expected, 1e-8):.9g}")


def test_cross_block_lags_and_smoothing(monkeypatch):
    """A missing run straddles the validation block boundary and needs the earlier reading."""
    monkeypatch.setattr(scalable, "DIRECT_LIMIT", 4)
    n = 144
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    lap = laplacian(graph, normed=True).tocsr()
    rng = np.random.default_rng(2183)
    train = rng.normal(size=(531, n))
    data = train, train.mean(0), train.std(0), None
    sites, held = np.arange(9), np.arange(9, n)
    y = rng.normal(size=(525, len(sites)))
    y[506:516, 1:5] = np.nan
    param = dict(alpha_rel=.25, gamma=.02)
    ref = decoders.Decoder(decoders.D3_GRAPH, *data, lap.toarray(), False, param)
    model = scalable.ScalableDecoder("D3_graph", *data, lap, False, param, targets=held)
    expected = ref.predict(sites, y, np.isfinite(y))[:, held]
    actual = model.predict(sites, y, np.isfinite(y))
    print(f"D3_graph blocked max_abs_diff={_error(actual, expected):.9g}")


def test_strict_causality(panel, tmp_path):
    p = panel
    args = p.fit.mu, p.fit.sd, p.L, p.S, "D4_full"
    state, _ = scalable.fit_d4_scalable(p.train.y, p.train.mask, *args, epochs=1)
    path = tmp_path / "val.npz"

    def predict(y):
        np.savez(path, Y_val_raw=y, mask_val=np.isfinite(y), dates_val_ns=np.arange(len(y)))
        val = phase2._validation(tmp_path.name, tmp_path.parent)
        return scalable.score_d4_scalable(state, val.y, val.mask, *args, nonnegative=False)[0]

    before = predict(p.val)
    changed = p.val.copy()
    changed[73:] = 1000.
    after = predict(changed)
    np.testing.assert_array_equal(before[:73], after[:73])
    assert np.any(before[73:, p.H] != after[73:, p.H])


def test_large_sparse_smoke(monkeypatch):
    n, b, t = 1200, 120, 60
    graph = sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")
    lap = laplacian(graph, normed=True).tocsr()
    toarray = sparse.csr_matrix.toarray

    def rectangular_only(self, *args, **kwargs):
        assert self.shape != (n, n), "densified the full sparse graph"
        return toarray(self, *args, **kwargs)

    monkeypatch.setattr(sparse.csr_matrix, "toarray", rectangular_only)
    extract = scalable.extract_windows_for_rows
    batches = []

    def record_windows(*args, **kwargs):
        windows = extract(*args, **kwargs)
        batches.append(len(windows))
        return windows

    monkeypatch.setattr(scalable, "extract_windows_for_rows", record_windows)
    y = np.random.default_rng(737).normal(size=(t, n))
    start = receipts.peak_rss_mb()
    state, info = scalable.fit_d4_scalable(
        y, np.isfinite(y), y.mean(0), y.std(0), lap, np.arange(0, n, 10),
        frozen.TOPOLOGY_CONSTRAINED, epochs=2, batch_size=11)
    peak = receipts.peak_rss_mb() - start
    assert info["epochs"] == 2 and info["training_rows"] + info["es_rows"] == t - 4
    assert max(batches) == 11 and sum(batches) == 2 * (t - 4)
    assert state["weights"]["bias"].shape == (n, b)
    assert peak < 384
    print(f"peak RSS increase={peak:.2f} MiB")


@pytest.fixture
def splits(panel, tmp_path):
    root = tmp_path / "splits"
    dates = pd.date_range("2020-01-01", periods=80 + len(panel.val), freq="h")
    panel.val[0] = np.nan_to_num(panel.val[0])
    materialize._write_panel(
        SimpleNamespace(splits_root=root, min_train_coverage=.05), "synthetic",
        np.arange(36), panel.graph, dates[:80], dates[80:], panel.train.y, panel.val, {},
        domain="synthetic", unit="kW", nonnegative=False, n_test_locked=-1)
    return root


def test_cli_default_portfolio(splits, tmp_path):
    out = tmp_path / "scores"
    subprocess.run([sys.executable, "-B", runner.__file__, "--splits-root", str(splits),
                    "--panels", "synthetic", "--device", "cpu", "--epochs", "1",
                    "--threads", "1", "--out-dir", str(out)], cwd=tmp_path, check=True)
    path = out / "phase3_d4_synthetic_r0.json"
    assert set(out.iterdir()) == {path, path.with_suffix(".sha256")}
    receipts.verify(path, receipts.read(path.with_suffix(".sha256")).strip())
    report = receipts.load(path)
    assert report["variants"] == list(frozen.D4_OPTION_A_7_NAMES)
    assert report["budgets"] == [4, 8, 18]
    assert report["seeds"] == [frozen.SEED + i for i in range(3)]
    assert len(report["per_seed"]) == report["n_fits"] == 63
    assert len(report["baselines"]) == 15
    assert len(report["summary"]) == 21
    assert all(row["n_seeds"] == 3 for row in report["summary"])


def test_runner_checkpoint_validation_and_resume(panel, splits, tmp_path, monkeypatch):
    """Interrupt after one budget, recover it, then skip both completed rotations."""
    root, out, checkpoints = splits, tmp_path / "out", tmp_path / "fit"
    train = phase2._training("synthetic", root)
    val = phase2._validation("synthetic", root)
    draws = phase2c_controls.selection_cohort(train, None)[1]
    variants = [frozen.TOPOLOGY_CONSTRAINED, "D4_full"]
    args = ["--splits-root", str(root), "--panels", "synthetic", "--rotations", "0,1",
            "--budget-fracs", ".1,.2", "--variants", ",".join(variants),
            "--seeds", "1", "--device", "cpu", "--threads", "1", "--epochs", "1",
            "--sparse-layers", "--out-dir", str(out), "--ckpt-dir", str(checkpoints)]
    fit_d4, load = runner.fit_d4_scalable, np.load
    events = []

    def interrupt_third_fit(*args, **kwargs):
        if len(events) == 2:
            events.append("interrupt")
            raise InterruptedError("synthetic interruption")
        result = fit_d4(*args, **kwargs)
        events.append("fit")
        return result

    def track_val(path, *args, **kwargs):
        if str(path).endswith("val.npz"):
            events.append("validation")
        return load(path, *args, **kwargs)

    monkeypatch.setattr(runner, "fit_d4_scalable", interrupt_third_fit)
    monkeypatch.setattr(np, "load", track_val)
    with pytest.raises(InterruptedError, match="synthetic interruption"):
        runner.main(args)
    assert events == ["fit", "fit", "interrupt"]
    runner.main(args)
    assert events[3:] == ["fit"] * 6 + ["validation"]
    events.clear()
    runner.main([*args, "--skip-existing"])
    assert not events

    fit = panel.fit
    params = dict(fusion="precision_raw", weight=.15, beta=.01)
    cov = placement.fit_covariance(fit.z, panel.L, params).std
    for rotation, (pool, held) in enumerate(draws[:2]):
        path = out / f"phase3_d4_synthetic_r{rotation}.json"
        receipts.verify(path, receipts.read(path.with_suffix(".sha256")).strip())
        report = receipts.load(path)
        assert report["panel"] == "synthetic" and report["rotation"] == rotation
        assert report["placement"] == "P2_phys" and report["budgets"] == [4, 8]
        sites = placement.a_optimal(cov, pool, max_budget=8, target_weights=fit.target_var)
        np.testing.assert_array_equal(report["retained"], sites)
        np.testing.assert_array_equal(report["sentinels"], held)
        assert report["seeds"] == [frozen.SEED]
        assert report["peak_rss_mb"] > 0 and report["wall_seconds"] > 0
        assert report["cuda_peak_mb"] == 0.
        for key, models in (("per_seed", variants), ("baselines", LINEAR)):
            rows = report[key]
            assert {(r["model"], r["b"]) for r in rows} == {
                (m, b) for m in models for b in [4, 8]}
            for row in rows:
                assert row["n_cells"] == val.mask[:, held].sum()
                assert np.isfinite([row["rmse"], row["equal_site_standardized_rmse"]]).all()

        comparisons = report["subset_aligned_comparison"]
        assert {c["b"] for c in comparisons} == {4, 8}
        for comparison in comparisons:
            b = comparison["b"]
            retained = sites[:b]
            topology = frozen.CausalGraphTemporalTransformer(
                panel.L, retained, frozen.TOPOLOGY_CONSTRAINED).sentinel_support(held)
            scores = comparison["scores"]
            assert {r["model"] for r in scores} == set(variants).union(LINEAR)
            for kind in ("constrained", "fallback"):
                subset = topology[kind + "_sites"]
                assert comparison[kind + "_sentinels"] == subset
                cells = int(val.mask[:, subset].sum())
                assert all(r[kind + "_only_n_cells"] == cells for r in scores)

            for row in report["baselines"]:
                if row["b"] != b:
                    continue
                model = decoders.Decoder(LINEAR[row["model"]], fit.filled, fit.mu, fit.sd,
                                         cov, panel.L.toarray(), False, row["params"])
                pred = model.predict(retained, val.y[:, retained], val.mask[:, retained])
                live = val.mask[:, held]
                sq = np.where(live, (pred[:, held] - val.y[:, held])**2, 0.)
                expected = np.sqrt((sq.sum(0) / live.sum(0) / fit.sd[held]**2).mean())
                assert abs(row["rmse"] - np.sqrt(sq[live].mean())) <= 1e-8
                assert abs(row["equal_site_standardized_rmse"] - expected) <= 1e-8


def test_tikhonov_underflow_bridge_fallback():
    """Subnormal k-NN bridges (< 1e-14 / reg) must not cause singular D2 Schur solves."""
    # Two 4-node chains connected only by a subnormal 1e-250 bridge edge.
    edges = np.array([1.0, 1.0, 1.0, 1e-250, 1.0, 1.0, 1.0])
    w_bridged = sparse.diags([edges, edges], [-1, 1], format="csr")
    edges_clean = np.array([1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0])
    w_clean = sparse.diags([edges_clean, edges_clean], [-1, 1], format="csr")
    lap_bridged = laplacian(w_bridged, normed=True).tocsr()
    lap_clean = laplacian(w_clean, normed=True).tocsr()

    sites = np.array([0, 2, 4, 6])
    held = np.array([1, 3, 5, 7])
    rng = np.random.default_rng(42)
    y = rng.normal(size=(8, len(sites)))
    mask = np.ones_like(y, dtype=bool)
    # Row 3 drops BOTH sensors on the second sub-island while keeping the first observed.
    mask[3, [2, 3]] = False
    y[~mask] = np.nan

    m_bridged = scalable.ScalableDecoder("D2", None, np.zeros(8), np.ones(8), None, lap_bridged,
                                         False, 0.01, targets=held)
    m_clean = scalable.ScalableDecoder("D2", None, np.zeros(8), np.ones(8), None, lap_clean,
                                       False, 0.01, targets=held)
    pred_bridged = m_bridged.predict(sites, y, mask, preserve_measured=False)
    pred_clean = m_clean.predict(sites, y, mask, preserve_measured=False)
    assert np.isfinite(pred_bridged).all()
    _error(pred_bridged, pred_clean, 1e-12)
    # Unobserved second sub-island targets [5, 7] return centered mean 0 at row 3.
    np.testing.assert_allclose(pred_bridged[3, [2, 3]], 0.0, atol=1e-12)

    # Also test when the second sub-island has ZERO retained sensors at all (singular system).
    sites_one_island = np.array([0, 2])
    y_one = rng.normal(size=(6, 2))
    mask_one = np.ones_like(y_one, dtype=bool)
    pred_b2 = m_bridged.predict(sites_one_island, y_one, mask_one, preserve_measured=False)
    pred_c2 = m_clean.predict(sites_one_island, y_one, mask_one, preserve_measured=False)
    assert np.isfinite(pred_b2).all()
    _error(pred_b2, pred_c2, 1e-12)
    np.testing.assert_allclose(pred_b2[:, [2, 3]], 0.0, atol=1e-12)


@pytest.mark.parametrize("edges", [[1e-10, 1e-12, 1.], [1., 1e-14, 1.]])
def test_tikhonov_round18_later_availability(edges):
    lap = laplacian(sparse.diags([edges, edges], [-1, 1]), normed=True)
    first = []
    with warnings.catch_warnings(record=True) as notes:
        warnings.simplefilter("always")
        for later in (False, True):
            mask = np.array([[True, False], [True, later]])
            z = np.where(mask, np.ones((2, 2)), 0.)
            pred = scalable._tikhonov(lap, .01, np.array([0, 3]), z, mask, np.array([1, 2]))
            assert np.isfinite(pred).all() and np.abs(pred).max() < 2.
            assert pred[0, 0] > .9 and abs(pred[0, 1]) < 1e-6
            first.append(pred[0])
    assert not notes
    _error(*first, tol=1e-10)


@pytest.mark.parametrize("normed", [False, True])
def test_tikhonov_random_mask_prefix(normed):
    edges = [1., 1e-10, 1., 1., 0., 1., 2., 1., 0., 1., 1e-250, 1.]
    lap = laplacian(sparse.diags([edges, edges], [-1, 1]), normed=normed)
    sites, targets = np.array([0, 2, 4, 5, 8, 9, 12]), np.array([1, 3, 6, 7, 10, 11])
    rng = np.random.default_rng(1812)
    mask = rng.random((63, len(sites))) < .55
    mask[:19, [2, 4, 6]] = False
    mask[0], mask[-1] = False, True
    z = np.where(mask, rng.normal(size=mask.shape), np.nan)
    prefix = scalable._tikhonov(lap, .01, sites, z[:19], mask[:19], targets)
    full = scalable._tikhonov(lap, .01, sites, z, mask, targets)
    _error(prefix, full[:19], tol=1e-12)
    assert np.isfinite(full).all() and np.any(prefix[:, 0])
    assert not prefix[0].any() and not prefix[:, -1].any()


@pytest.mark.parametrize("bridge, defect", [(1e-14, None), (1e-11, "residual"), (1e-11, "gain")])
def test_tikhonov_pruning_and_dense_recovery(monkeypatch, bridge, defect):
    """Trace the first cut and the stronger cut after a bad dense solution."""
    edges = [1., bridge, 1.]
    lap = laplacian(sparse.diags([edges, edges], [-1, 1]), normed=True)
    splu, lstsq = sparse.linalg.splu, np.linalg.lstsq
    calls = []

    def record_factor(system, **kwargs):
        calls.append(("sparse", system.shape[0]))
        return splu(system, **kwargs)

    def bad_dense(system, rhs, rcond):
        calls.append(("dense", system.shape[0]))
        np.testing.assert_array_equal(system, system.T)
        assert rcond == 1e-12
        solved, *info = lstsq(system, rhs, rcond=rcond)
        if defect == "residual":
            solved *= .5  # Bounded and finite, but violates the anchor equation.
        else:
            solved[-1] = -2e-6  # Small residual, invalid gain at a non-target.
        return solved, *info

    monkeypatch.setattr(sparse.linalg, "splu", record_factor)
    monkeypatch.setattr(np.linalg, "lstsq", bad_dense)
    pred = scalable._tikhonov(lap, .01, np.array([0]), np.ones((1, 1)),
                                np.ones((1, 1), bool), np.array([1, 2]))
    assert calls == ([("sparse", 2)] if bridge == 1e-14 else
                     [("sparse", 4), ("dense", 4), ("sparse", 2)])
    _error(pred, np.array([[1., 0.]]), tol=1e-10)


def test_tikhonov_same_mask_retries_only_failed_row(monkeypatch):
    edges = [1., 1e-7, 1.]
    lap = laplacian(sparse.diags([edges, edges], [-1, 1]), normed=True)
    solve = scalable._tikhonov_gain

    def marginal_residual(*args, dense=False):
        gain, errors = solve(*args, dense=dense)
        # The unit probe passes, but a reading of 4 exceeds its row tolerance.
        if not dense:
            return gain * (1. - 1.5e-6), np.full_like(errors, 1.5e-6)
        return gain, errors

    monkeypatch.setattr(scalable, "_tikhonov_gain", marginal_residual)
    z = np.array([[1.], [4.]])
    pred = scalable._tikhonov(lap, .01, np.array([0]), z, np.ones_like(z, bool), np.array([0]))
    _error(pred[:, 0], np.array([1. - 1.5e-6, 4.]), tol=1e-12)


@pytest.mark.parametrize("case", ["tiny_block", "bad_completion"])
def test_tikhonov_retries_only_unsafe_schur_rows(monkeypatch, case):
    # Each edge clears the weak-edge cutoff. The series conductance of
    # the whole path in the first case is below the Schur tolerance.
    edge = 1.1e-6 if case == "tiny_block" else 1.
    adj = sparse.diags([edge, edge], [-1, 1], shape=(6, 6))
    lap = laplacian(adj)
    sites, targets = np.array([0, 5]), np.array([1, 4])
    mask = np.array([[True, False], [True, True]])
    direct = scalable._tikhonov_per_mask_direct
    retried = []

    def record(graph, reg, sites, z, mask, targets):
        retried.extend(mask.tolist())
        return direct(graph, reg, sites, z, mask, targets)

    monkeypatch.setattr(scalable, "_tikhonov_per_mask_direct", record)
    if case == "bad_completion":
        monkeypatch.setattr(np.linalg, "solve", lambda a, b: np.zeros_like(b))
    pred = scalable._tikhonov(lap, .01, sites, mask.astype(float), mask, targets)
    assert retried == [[True, False]]
    _error(pred, np.ones((2, 2)), tol=1e-12)


@pytest.mark.parametrize("disconnected", [False, True])
def test_tikhonov_well_conditioned_frozen_parity(monkeypatch, disconnected):
    edges = np.linspace(.5, 1., 11)
    if disconnected:
        edges[5] = 0.
    lap = laplacian(sparse.diags([edges, edges], [-1, 1]), normed=True)
    sites = np.array([8, 0, 4, 11, 2])
    rng = np.random.default_rng(1801)
    mask = rng.random((35, len(sites))) > .35
    mask[0] = False
    z = np.where(mask, rng.normal(size=mask.shape), 0.)
    frozen_d2 = decoders.Decoder("D2", None, np.zeros(12), np.ones(12), None,
                                 lap.toarray(), False, .01)
    expected = frozen_d2._tikhonov(sites, z, mask)
    monkeypatch.setattr(scalable, "_tikhonov_per_mask_direct",
                        lambda *args: pytest.fail("Unexpected fallback on a well-conditioned graph"))
    actual = scalable._tikhonov(lap, .01, sites, z, mask, np.arange(12))
    print(f"D2 disconnected={disconnected} max_abs_diff={_error(actual, expected, 1e-12):.9g}")
