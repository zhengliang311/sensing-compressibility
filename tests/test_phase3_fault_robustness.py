"""Offline Phase 3 tests. All split, sensor and custody inputs are synthetic."""
import json
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import sparse

from scripts.v2 import extract_phase3_l2_summary as extract
from scripts.v2 import materialize_phase3_pems_l2 as pems
from scripts.v2 import materialize_stage3a_hpc as stage3a
from scripts.v2 import run_phase3_fault_robustness as runner
from scripts.v2.materialize_dev_splits import write_meta
from sensingcompress.v2 import phase2a, phase2b, phase2c_controls as controls, placement
from sensingcompress.v2 import phase3_fault_robustness as q5
from sensingcompress.v2.decoders import conditional_predict
from sensingcompress.v2.scaling_protocol import canonical_sha256

NAMES = {"P2_phys", "P2_std", "P4_010", "P4_020", "P4_030", "P5_block_a_opt",
         "MI", "spatial_coverage", "random_5seed", "P1_weighted_qr", "legacy_qr"}


def _path(n):
    return sparse.diags([1., 1.], [-1, 1], shape=(n, n), format="csr")


def _coords(n):
    return np.random.default_rng(114).uniform([33., -123.], [36., -120.], (n, 2))


def _data(t=120, n=60):
    rng = np.random.default_rng(123)
    y = np.abs(rng.normal(size=(t, 4)) @ rng.normal(size=(4, n)) + .1 * rng.normal(size=(t, n)))
    y[rng.random(y.shape) < .06] = np.nan
    y[:, -1] = 2.
    return SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=True, W_phys=_path(n),
                           site_ids=rng.permutation(n).astype(str), coords=_coords(n), metadata={})


def _write_splits(folder, train, val):
    folder.mkdir()
    write_meta(folder / "meta.npz", train.W_phys, train.site_ids, domain="traffic", unit="count",
               nonnegative=True, n_test_locked=0, metadata=train.metadata, coords=train.coords)
    dates = pd.date_range("2026-01-01", periods=len(train.y), freq="h").as_unit("ns")
    calendar = {"dates_train_ns": dates.asi8} if train.metadata else {}
    np.savez(folder / "train.npz", Y_train_raw=train.y, mask_train=train.mask, **calendar)
    np.savez(folder / "val.npz", Y_val_raw=val.y, mask_val=val.mask)
    return dates


@pytest.mark.parametrize("nonnegative", [True, False])
def test_sentinel_prediction_matches_phase2b_and_service(nonnegative):
    train = _data(n=20)
    train.nonnegative = nonnegative
    fit = phase2a._prefix(train, 90)
    # A negative sensor-to-target covariance forces an actual clipping decision.
    fit.decoder = np.eye(20)
    fit.decoder[0, 8] = fit.decoder[8, 0] = -.65
    fit.decoder[3, 4] = fit.decoder[4, 3] = .35
    y, mask = train.y[90:].copy(), train.mask[90:].copy()
    held = np.array([4, 8, 19])
    y[0, 0] = fit.mu[0] + 10 * fit.sd[0]
    mask[0, 0] = True
    mask[1] = False
    mask[:, 2] = False
    mask[:8, 4] = False
    for sites in (np.array([0, 2, 3, 5, 6]), np.empty(0, int)):
        raw = phase2b._predict(fit, y, mask, held, sites)
        pred = q5._predict_sentinels(fit.decoder, fit, y, mask, sites, held)
        np.testing.assert_allclose(pred, raw, atol=1e-11, rtol=0)
        z = (y[:, sites] - fit.mu[sites]) / fit.sd[sites]
        full = conditional_predict(fit.decoder, sites, z, mask[:, sites])
        reference = fit.mu[held] + full[:, held] * np.sqrt(fit.target_var[held])
        np.testing.assert_allclose(pred, reference, atol=1e-11, rtol=0)
        assert np.all(pred[:, -1] == 2.)
        if len(sites):
            assert (raw < 0).any()
        fit.decoder_cov = fit.decoder
        state = SimpleNamespace(fit=fit)
        loss, cells, count = q5._sentinel_loss(state, y, mask, held)
        ref = phase2a._service(fit, y, mask, held, sites)
        assert (cells, count) == (ref["cells"], 2)
        np.testing.assert_allclose(loss(sites), [ref["rmse"], ref[q5.METRICS[1]]], atol=1e-11)


def test_weighted_leverage_matches_brute_force(monkeypatch):
    rng = np.random.default_rng(45)
    x = rng.normal(size=(32, 17))
    cov = x.T @ x / len(x) + .1 * np.eye(17)
    weights = rng.uniform(0, 6, 17)
    weights[-2:] = 0
    sites = rng.permutation(17)[:9]

    def trace(s):
        posterior = cov - cov[:, s] @ np.linalg.inv(cov[np.ix_(s, s)]) @ cov[s]
        return weights @ posterior.diagonal()

    baseline = trace(sites)
    brute = np.array([trace(np.delete(sites, j)) - baseline for j in range(len(sites))])
    calls = []
    inverse = placement._inverse

    def counted(a):
        calls.append(a.shape)
        return inverse(a)

    monkeypatch.setattr(placement, "_inverse", counted)
    fast = q5.leave_one_out_leverage(cov, sites, weights)
    assert calls == [(9, 9)]
    np.testing.assert_allclose(fast, brute, atol=1e-10, rtol=0)
    np.testing.assert_array_equal(np.argsort(-fast), np.argsort(-brute))


@pytest.mark.parametrize("geo", [True, False])
def test_streamed_cohorts_and_coverage_equal_original(geo):
    train = _data()
    coords = train.coords if geo else None
    profile, _ = q5._profiles(train.W_phys, coords)
    for groups in (None, np.arange(60) // 3):
        ref = placement.sentinel_rotations(train.site_ids, train.W_phys, coords,
                                           group_ids=groups, stratify_all=True)
        actual = q5._streamed_rotations(train.site_ids, profile, groups)
        for (pool, held), (candidate, h) in zip(ref, actual, strict=True):
            np.testing.assert_array_equal(pool, candidate)
            np.testing.assert_array_equal(held, h)
            if groups is not None:
                assert not set(groups[h]).intersection(groups[candidate])
    pool = actual[0][0]
    dense = placement._coverage(placement.distances(train.W_phys, coords), pool)
    assert [c for c, _ in q5._maximin(profile, pool, 14)] == dense[:14].tolist()


def _assert_disjoint(hz):
    left = set().union(*hz["design_footprints"])
    right = set().union(*hz["eval_footprints"])
    assert left.isdisjoint(right)
    assert hz["disjoint_enforced"] is True
    assert hz["overlap_sites"] == hz["jaccard"] == hz["overlap_fraction"] == 0
    assert max(hz["unreachable_counts"]) == 0


@pytest.mark.parametrize("n,geo", [(60, False), (10458, False), (10458, True)])
def test_hazards_stream_twelve_profiles(n, geo, monkeypatch):
    graph = _path(n)
    coords = (np.indices((126, 83)).reshape(2, n).T * .01 + [33., -123.]) if geo else None
    ids = np.arange(n).astype(str)
    shortest = q5.shortest_path
    calls = []

    def indexed(*args, **kwargs):
        assert len(kwargs["indices"]) == 1 and kwargs["unweighted"]
        calls.append(kwargs["indices"][0])
        return shortest(*args, **kwargs)

    monkeypatch.setattr(q5, "shortest_path", indexed)
    monkeypatch.setattr(placement, "distances", lambda *a: pytest.fail("all-pairs distances"))
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("opened a split"))
    hz = q5.disjoint_panel_hazards(graph, coords, ids)
    assert hz == q5.disjoint_panel_hazards(graph, coords, ids)
    assert hz["radius_type"] == ("km" if geo else "hops")
    assert len(calls) == (0 if geo else 24)
    assert len(set(hz["centers"])) == 12
    _assert_disjoint(hz)
    design, evaluation = hz["design_footprints"], hz["eval_footprints"]
    left = set().union(*design)
    for offset, group in enumerate((design, evaluation)):
        assert len(group) == 6
        for c, f in zip(hz["centers"][offset::2], group, strict=True):
            assert 3 <= len(f) <= n // 4
            if not offset or c not in left:
                assert c in f
    if not geo:
        # Interior path balls have 2h + 1 sites. Pick the nearest size to 10%.
        assert abs((2 * hz["radius_value"] + 1) - .10 * n) <= 1
        assert abs(np.median(list(map(len, design))) - .10 * n) <= 1


def test_hazards_exclude_isolated_centres_and_unreachable_members():
    graph = sparse.block_diag((_path(59), sparse.csr_matrix((1, 1))), format="csr")
    # Make the isolated site first in canonical order.
    hz = q5.disjoint_panel_hazards(graph, None, np.roll(np.arange(60), -1))
    _assert_disjoint(hz)
    assert 59 not in hz["centers"]
    assert all(59 not in f for f in hz["design_footprints"] + hz["eval_footprints"])
    isolated = q5.disjoint_panel_hazards(sparse.csr_matrix((60, 60)), None, np.arange(60))
    _assert_disjoint(isolated)
    assert isolated["footprint_sizes"] == [1] * 12


def test_hop_jump_and_nonfinite_coordinates_use_bfs_knn():
    n = 100
    star = sparse.csr_matrix((np.ones(n - 1), (np.zeros(n - 1, int), np.arange(1, n))),
                             shape=(n, n))
    coords = _coords(n)
    coords[2, 0] = np.nan
    hz = q5.disjoint_panel_hazards(star + star.T, coords, np.arange(n))
    assert hz["radius_type"] == "bfs_knn"
    assert hz["radius_value"] == 10 and hz["footprint_sizes"] == [10] * 12
    _assert_disjoint(hz)
    assert all(0 in f for f in hz["design_footprints"])


def test_feederbw_weather_cohort_and_calendar_match_controls(tmp_path, monkeypatch):
    train = _data()
    train.coords = None
    panel = "feederbw_test"
    with pytest.raises(ValueError, match="group_ids"):
        q5.fit_panel(train, panel)
    groups = np.arange(60) // 2
    train.metadata["voltage_group_ids"] = groups.tolist()
    with pytest.raises(ValueError, match="weather"):
        q5.fit_panel(train, panel)
    dates = _write_splits(tmp_path / panel, train, _data(t=24))
    perm = np.random.default_rng(37).permutation(60)
    first = train.W_phys[perm][:, perm]
    weather = {35: first, 60: train.W_phys}
    path = tmp_path / "origin_weather_graphs.json"
    path.write_text(json.dumps({panel: {"site_ids": train.site_ids.tolist(), "origins": {
        str(dates[stop]): graph.toarray().tolist() for stop, graph in weather.items()}}}))
    early, pairs = controls.selection_cohort(train, weather)
    assert not np.array_equal(pairs[0][1], controls.selection_cohort(train, None)[1][0][1])
    states = []
    original = q5.fit_panel

    def fit(*args, **kwargs):
        states.append(original(*args, **kwargs))
        return states[-1]

    monkeypatch.setattr(q5, "fit_panel", fit)
    args = ["--splits-root", str(tmp_path), "--panels", panel, "--out-dir", str(tmp_path),
            "--threads", "1", "--rotations", "0,1,2", "--fractions", ".1,.5",
            "--max-budget-cap", "7", "--sparse-layers"]
    runner.main(args)
    state, = states
    assert state.spectral["realized_backend"] == "dense"
    stops, _ = controls.calendar_plan(len(train.y), 35)
    assert state.selection["selection_stops"] == stops
    with runner.threadpool_limits(limits=1):
        expected = phase2a.select_models(early, pairs[0][0], stops)
    np.testing.assert_allclose(state.selection["layer_weights"], expected["weights"])
    for draw, (pool, held) in zip(state.draws, pairs, strict=True):
        np.testing.assert_array_equal(draw.held, held)
        assert draw.budgets == [0, 6, 7]
        for orders in draw.orders.values():
            for sites in orders:
                assert len(set(sites)) == 7 and state.fit.support[sites].all()
                assert set(sites) <= set(pool)
                assert not set(groups[sites]).intersection(groups[draw.held])
    path.write_text(json.dumps({"35": train.W_phys.toarray().tolist()}))
    with pytest.raises(ValueError, match="different Q5 inputs"):
        runner.main([*args, "--skip-existing"])


@pytest.mark.parametrize("csr,legacy", [(False, True), (True, True), (True, False)])
def test_adaptive_cv_matches_frozen_selection_and_routes_covariances(csr, legacy, monkeypatch):
    train = _data(t=48, n=30)
    early, pairs = controls.selection_cohort(train, None)
    pool, held = pairs[0]
    if csr:
        # Exercise the actual large-panel selection and refit on a small fixture.
        monkeypatch.setattr(q5, "DENSE_LIMIT", 29)
        monkeypatch.setattr(placement, "distances", lambda *a: pytest.fail("dense distances"))
        monkeypatch.setattr(q5.rep, "layers", lambda *a: pytest.fail("dense graph layers"))
    monkeypatch.setattr(np, "load", lambda *a, **kw: pytest.fail("opened a split during CV"))
    stops, _ = controls.calendar_plan(len(train.y))
    with runner.threadpool_limits(limits=1):
        expected = phase2a.select_models(early, pool, stops, sparse_graph_layers=csr)
        std, _ = controls.tune_standardized_p2_covariance(early, pool, expected)
        state = q5.fit_panel(train, "synthetic", sparse_layers=csr, skip_qr_above=3500 if legacy else 29)
        selected, fit = state.selection, state.fit
        assert state.spectral["realized_backend"] == ("sparse_csr" if csr else "dense")
        assert selected["covariance_selection_mode"] == "decoupled_cv"
        np.testing.assert_allclose(selected["layer_weights"], expected["weights"], atol=1e-12)
        assert selected["decoder_params"] == expected["decoder_covariance"]
        assert selected["placement_params"] == expected["placement_covariance"]
        assert selected["std_placement_params"] == std
        z = phase2a._prefix(train, len(train.y)).z
        lap = phase2a._selected_laplacian(z, train.W_phys, expected)
        assert sparse.isspmatrix_csr(lap) == csr
        for role in ("decoder", "placement", "std_placement"):
            matrix = placement.fit_covariance(z, lap, selected[role + "_params"]).std
            np.testing.assert_allclose(getattr(fit, role + "_cov"), matrix, atol=1e-12)
        assert not np.allclose(fit.decoder_cov, fit.placement_cov)
        assert not np.allclose(fit.std_placement_cov, fit.placement_cov)
        draw, = state.draws
        assert ("legacy_qr" in draw.orders) == legacy
        candidates = placement.eligible_candidates(pool, fit.support)
        b = draw.budgets[-1]
        for name, rate in (("P2_phys", 0.), ("P4_010", .1), ("P4_020", .2), ("P4_030", .3),
                           ("P2_std", 0.)):
            cov = fit.std_placement_cov if name == "P2_std" else fit.placement_cov
            weights = fit.support.astype(float) if name == "P2_std" else fit.target_var
            ref = placement.a_optimal(cov, candidates, rate, max_budget=b, target_weights=weights)
            np.testing.assert_array_equal(draw.orders[name][0], ref)
        np.testing.assert_array_equal(draw.orders["MI"][0],
                                      placement.mi_greedy(fit.placement_cov, candidates, b))
        ref = placement.block_a_optimal(fit.placement_cov, candidates,
                                        [[]] + state.hazards["design_footprints"],
                                        [.5] + [.5/6] * 6, max_budget=b, target_weights=fit.target_var)
        np.testing.assert_array_equal(draw.orders["P5_block_a_opt"][0], ref)
        sites = draw.orders["P2_std"][0]
        rank = q5.leave_one_out_leverage(fit.placement_cov, sites, fit.target_var)
        np.testing.assert_array_equal(draw.rankings["P2_std"][0][b], np.argsort(-rank, kind="stable"))
        val = _data(t=12, n=30)
        loss, _, _ = q5._sentinel_loss(state, val.y, val.mask, held)
        fit.decoder = fit.decoder_cov
        assert loss(sites)[0] == pytest.approx(phase2a._service(
            fit, val.y, val.mask, held, sites)["rmse"])


def test_tiny_calendar_default_does_not_mask_cv_failures(monkeypatch):
    with runner.threadpool_limits(limits=1):
        state = q5.fit_panel(_data(t=16, n=20), "synthetic")
        assert state.selection["covariance_selection_mode"] == "tiny_fold_default"
        for name in ("decoder_params", "placement_params", "std_placement_params"):
            assert state.selection[name] == q5.DEFAULT_PARAMS
        short_panel = _data(t=16, n=20)
        short_panel.metadata["panel_id"] = "traffic_L0"
        with pytest.raises(ValueError, match="Too few calendar rows"):
            q5.fit_panel(short_panel, "traffic_L0")

        def fail(*args, **kwargs):
            raise ValueError("CV failed")

        monkeypatch.setattr(placement, "tune_decoupled_covariance", fail)
        with pytest.raises(ValueError, match="CV failed"):
            q5.fit_panel(_data(t=48, n=20), "synthetic")


def test_schur_and_mi_survive_step_128_with_six_design_scenarios():
    # The small end-to-end panel never reaches the first residual compaction.
    n, budget = 270, 135
    graph, coords = _path(n), _coords(n)
    ids = np.arange(n).astype(str)
    design = q5.disjoint_panel_hazards(graph, coords, ids)["design_footprints"]
    profile, _ = q5._profiles(graph, coords)
    rng = np.random.default_rng(123)
    modes = rng.normal(size=(n, 12))
    cov = modes @ modes.T / 12 + np.eye(n)
    fit = SimpleNamespace(target_var=rng.uniform(.2, 4, n), support=np.ones(n, bool),
                          placement_cov=cov, std_placement_cov=cov)
    pool = rng.permutation(n)[:243]
    timing = []
    with runner.threadpool_limits(limits=1):
        orders = q5._orders(fit, pool, budget, design, profile, modes, None, 0, timing)
    assert set(orders) == NAMES - {"legacy_qr"}
    for draws in orders.values():
        for order in draws:
            assert len(order) == len(set(order)) == budget
            assert set(order) <= set(pool)
    assert {"MI", "P5_block_a_opt", "P2_phys"} <= {t["operation"] for t in timing}
    assert all(t["seconds"] > 0 and t["peak_rss_mb"] > 0 for t in timing)


def test_paired_random_indices_and_targeted_removals():
    b, seeds = 20, 3
    draws = q5._paired_drops(b, seeds)
    for p, masks in draws.items():
        for i, failed in enumerate(masks):
            rng = np.random.default_rng(20261231 + i * 1009 + round(p * 100))
            np.testing.assert_array_equal(failed, rng.choice(b, size=round(b * p), replace=False))
    sites = np.arange(b) + 7
    rank = np.roll(np.arange(b), 8)

    def loss(live):
        return np.array([live.sum(), len(live)])

    scores, lost = q5._outcomes(loss, sites, rank, draws, [[7, 8], [1]])
    np.testing.assert_array_equal(scores[4], loss(np.delete(sites, rank[:2])))
    np.testing.assert_array_equal(scores[5], loss(np.delete(sites, rank[:4])))
    assert lost == [.1, 0.]
    np.testing.assert_array_equal(scores[-1], scores[0])


def test_q5_end_to_end_training_barrier_metrics_pareto_and_resume(tmp_path, monkeypatch):
    panel = "synthetic_L0"
    folder, out = tmp_path / panel, tmp_path / "results"
    train = _data()
    val = _data(t=24)
    _write_splits(folder, train, val)
    original_fit, original_load = q5.fit_panel, np.load
    original_open = Path.open
    opened, designs = [], []

    def check_open(path, *args, **kwargs):
        if path.name == "val.npz":
            assert len(designs) == 1, "validation bytes read before fit finished"
        return original_open(path, *args, **kwargs)

    def fit(*args, **kwargs):
        state = original_fit(*args, **kwargs)
        assert set(opened) == {"train.npz", "meta.npz"}
        for draw in state.draws:
            assert set(draw.orders) == set(draw.rankings) == NAMES
            assert all(set(r) == set(draw.budgets) for rr in draw.rankings.values() for r in rr)
        assert len(state.hazards["eval_footprints"]) == 6
        designs.append(state)
        return state

    def load(path, **kwargs):
        if Path(path).name == "val.npz":
            assert len(designs) == 1
        opened.append(Path(path).name)
        return original_load(path, **kwargs)

    monkeypatch.setattr(q5, "fit_panel", fit)
    monkeypatch.setattr(np, "load", load)
    monkeypatch.setattr(Path, "open", check_open)
    args = ["--splits-root", str(tmp_path / "empty"), "--splits-root", str(tmp_path),
            "--panels", panel, "--out-dir", str(out), "--threads", "1"]
    runner.main(args)
    result = out / f"q5_{panel}.json"
    receipt = result.with_suffix(".sha256")
    assert set(out.iterdir()) == {result, receipt}
    assert receipt.read_text().strip() == sha256(result.read_bytes()).hexdigest()
    data = json.loads(result.read_text(encoding="utf-8"))
    json.dumps(data, allow_nan=False)
    assert set(data["placements"]) == NAMES
    assert data["resources"]["wall_seconds"] > 0 and data["resources"]["peak_rss_mb"] > 0
    assert data["covariance_selection_mode"] == "decoupled_cv"
    assert data["selection_stops"] == [30, 40, 50, 60]
    np.testing.assert_allclose(data["layer_weights"], designs[0].selection["layer_weights"])
    for key in ("decoder_params", "placement_params", "std_placement_params"):
        assert data[key] == designs[0].selection[key]
    for name in ("train", "meta", "val"):
        assert data[f"{name}_npz_sha256"] == sha256((folder / f"{name}.npz").read_bytes()).hexdigest()
    rows = data["curves"]
    assert len(rows) == 11 * 6 * 7
    assert {r["regime"] for r in rows} == {"normal", "random_persistent",
                                           "targeted_leverage", "block_eval"}
    budgets = [0, 3, 6, 12, 18, 30]
    assert {r["b"] for r in rows} == set(budgets)
    assert all(r["n_seeds"] == 10 for r in rows if r["regime"] == "random_persistent")
    base = [r for r in rows if r["b"] == 0]
    for metric in q5.METRICS:
        np.testing.assert_allclose([r[metric] for r in base], base[0][metric], atol=1e-12)

    draw = designs[0].draws[0]
    pool, _ = placement.sentinel_rotations(train.site_ids, train.W_phys, train.coords,
                                          stratify_all=True)[0]
    pool = pool[designs[0].fit.support[pool]]
    for s, order in enumerate(draw.orders["random_5seed"]):
        np.testing.assert_array_equal(order, np.random.default_rng(20261223 + s).permutation(pool)[:30])
    normal = next(r for r in rows if r["placement"] == "random_5seed" and r["b"] == 30
                  and r["regime"] == "normal")
    fit = designs[0].fit
    fit.decoder = fit.decoder_cov
    reference = [phase2a._service(fit, val.y, val.mask, draw.held, order)
                 for order in draw.orders["random_5seed"]]
    assert normal["physical_rmse"] == pytest.approx(np.mean([r["rmse"] for r in reference]))
    pareto = data["pareto_summary"]
    assert len(pareto["pairwise_deltas"]) == 8
    for name, summary in pareto["placements"].items():
        assert set(summary) == {"normal", "random_10", "random_20", "random_30", "leverage_10",
                                "leverage_20", "block_eval_mean", "block_eval_worst"}
        normal = [r for r in rows if r["placement"] == name and r["regime"] == "normal"]
        block = [r for r in rows if r["placement"] == name and r["regime"] == "block_eval"]
        for metric in q5.METRICS:
            y = np.array([r[metric] for r in normal])
            area = np.diff(budgets) @ ((y[1:] + y[:-1]) / 2) / budgets[-1]
            assert summary["normal"][metric] == pytest.approx(area)
            for ref, row in zip(normal, block, strict=True):
                errors = [f[metric] for f in row["per_footprint"]]
                assert len(errors) == 6 and max(errors) == row["worst_footprint_rmse"][metric]
                assert row["mean_degradation"][metric] == pytest.approx(np.mean(errors) - ref[metric])
    for delta in pareto["pairwise_deltas"]:
        a, b = [pareto["placements"][delta[k]] for k in ("placement", "reference")]
        for metric in q5.METRICS:
            assert delta["normal_cost"][metric] == a["normal"][metric] - b["normal"][metric]
            for regime, gain in delta["outage_gain"].items():
                assert gain[metric] == b[regime][metric] - a[regime][metric]

    before = result.stat().st_mtime_ns
    runner.main([*args, "--skip-existing"])
    assert opened == ["meta.npz", "train.npz", "val.npz"]
    assert before == result.stat().st_mtime_ns
    with pytest.raises(ValueError, match="different Q5 request"):
        runner.main([*args, "--skip-existing", "--max-budget-cap", "5"])
    for name, field in (("train", "Y_train_raw"), ("meta", "coords"), ("val", "Y_val_raw")):
        path = folder / f"{name}.npz"
        original = path.read_bytes()
        with original_load(path) as split:
            changed = dict(split)
        changed[field][0, 0] = 999.
        np.savez(path, **changed)
        with pytest.raises(ValueError, match="different Q5 inputs"):
            runner.main([*args, "--skip-existing"])
        path.write_bytes(original)
    assert len(designs) == 1 and before == result.stat().st_mtime_ns


def test_q5_portfolio_paired_wins_and_pareto(tmp_path):
    def scores(normal, outage):
        return {regime: {q5.METRICS[0]: value, q5.METRICS[1]: value / 10}
                for regime, value in (("normal", normal), ("random_20", outage))}

    records = []
    for i, (normal, outage, ref) in enumerate([(11, 6, 10), (90, 110, 100), (10, 10, 10)]):
        placements = {"P2_phys": scores(ref, ref), "P4_020": scores(normal, outage)}
        if i < 2:
            placements["legacy_qr"] = scores(2 * ref, 2 * ref)
        record = dict(panel=f"p{i}", pareto_summary=dict(placements=placements))
        records.append(record)
        (tmp_path / f"q5_p{i}.json").write_text(json.dumps(record))
    out = tmp_path / "portfolio.json"
    runner.main(["--aggregate-dir", str(tmp_path), "--aggregate-out", str(out)])
    result = json.loads(out.read_text())
    assert result == q5.aggregate_q5_portfolio(records)
    assert result["n_panels"] == 3 and result["panels"] == ["p0", "p1", "p2"]
    for metric in q5.METRICS:
        matrix = result["win_matrices"][metric]["random_20"]
        row = matrix["P4_020"]["P2_phys"]
        assert (row["wins"], row["losses"], row["ties"]) == (1, 1, 1)
        assert row["mean_relative_delta"] == pytest.approx(-.1)
        assert row["median_relative_delta"] == pytest.approx(0.)
        assert matrix["P2_phys"]["legacy_qr"]["wins"] == 2
        assert matrix["legacy_qr"]["P2_phys"]["losses"] == 2
        assert matrix["legacy_qr"]["P2_phys"]["n_panels"] == 2
        trade, = [r for r in result["pareto_table"] if r["metric"] == metric]
        assert (trade["placement"], trade["reference"], trade["regime"]) == (
            "P4_020", "P2_phys", "random_20")
        assert trade["mean_normal_cost"] == pytest.approx(0.)
        assert trade["mean_outage_gain"] == pytest.approx(.1)
    with pytest.raises(ValueError, match="Duplicate Q5 panel"):
        q5.aggregate_q5_portfolio([records[0], records[0]])


def test_extract_l2_full_curves_and_verify_inputs(tmp_path):
    panel = "synthetic_L2"
    desc = tmp_path / "stage3b_l2_descriptors.json"
    mech = tmp_path / f"mechanistic_{panel}.json"
    output = tmp_path / "summary.json"
    rotations = [dict(rotation=i, budgets=[0, 2, 9+i], d_eff=12.345678, c_sigma=.45, scale_cv=.6)
                 for i in range(3)]
    exported = dict(panels={panel: dict(rotations=rotations, val_files_opened=0)}, val_files_opened=0)
    exported["export_sha256"] = canonical_sha256(exported)
    desc.write_text(json.dumps(exported))
    ledger = tmp_path / "stage3b_remote_artifact_sha256.txt"
    pinned = exported["export_sha256"]
    ledger.write_text(f"# export_sha256: {pinned}\n"
                      f"{sha256(desc.read_bytes()).hexdigest()}  {desc.name}\n")
    names = ("P2_phys", "P2_std", "P2_std__true_std_cv", "MI", "random")
    curves = [dict(rotation=r["rotation"], placement=name, budgets=r["budgets"],
                   physical_errors=[4., 3., 1. + r["rotation"]], standardized_errors=[1., .8, .6])
              for name in names for r in rotations]
    rewiring = dict(n_seeds=25, empirical_p_value=1/26, K_optw=12, K_phys=11, K_phys_only=9,
                    rewired_1layer_mean=.72, rewired_1layer_std=.02, at_K_phys=dict(K=11))
    policies = [dict(method=m, predictor="mismatched_graph_under_lw", queries=36, by_layout={})
                for m in extract.POLICIES]
    record = dict(panel=panel, unit="count", train_rows=500, validation_rows=200, n_supported=55,
                  realized_backend="sparse_csr", physical_topology_status="available",
                  directed_controls_status="not_applicable", matched_rewiring=rewiring,
                  canonical_curves=curves, q3=dict(budget_sufficiency=policies))
    mech.write_text(json.dumps(record))
    custody = dict(panel=panel, mech_json_sha256=sha256(mech.read_bytes()).hexdigest())
    (tmp_path / f"custody_{panel}.json").write_text(json.dumps(custody))
    args = ["--mech-json", str(mech), "--descriptors-json", str(desc),
            "--custody-dir", str(tmp_path), "--out-json", str(output)]
    verified = [*args, "--remote-ledger-txt", str(ledger)]
    extract.main(verified)
    result = json.loads(output.read_text())[panel]
    assert result["matched_rewiring"] == rewiring
    assert [result[k] for k in ("K_optw", "K_phys", "K_phys_only")] == [12, 11, 9]
    assert (result["d_eff"], result["c_sigma"], result["scale_cv"]) == (12.3457, .45, .6)
    assert result["q3_mismatched_lw"]["option_a_partial_pool"]["queries"] == 36
    assert result["n_canonical_curves"] == 15
    assert set(result["curves_summary"]) == set(names)
    for name in names:
        summary = result["curves_summary"][name]
        assert len(summary["by_rotation"]) == 3
        assert summary["b_max_phys"] == 2. and summary["b0_std"] == 1.
        assert summary["by_rotation"][1]["budgets"] == [0, 2, 10]
        assert summary["by_rotation"][0]["standardized_errors"] == [1., .8, .6]
    extra = [dict(c, placement="extra") for c in curves[:3]]
    assert "extra" in extract.summarize(dict(record, canonical_curves=curves + extra),
                                       exported["panels"][panel])["curves_summary"]
    extract.main([*args, "--expected-export-sha256", pinned])
    with pytest.raises(ValueError, match="export_sha256"):
        extract.main([*verified, "--expected-export-sha256", "0" * 64])
    mech.write_text(json.dumps(record) + " ")
    with pytest.raises(ValueError, match="SHA-256"):
        extract.main(verified)
    mech.write_text(json.dumps(record))
    desc.write_text(json.dumps(exported) + " ")
    with pytest.raises(ValueError, match="SHA-256"):
        extract.main(verified)
    rotations[0]["scale_cv"] = .2
    desc.write_text(json.dumps(exported))
    with pytest.raises(ValueError, match="export_sha256"):
        extract.main(verified)
    # A self-consistent new export cannot replace the ledger's canonical object.
    del exported["export_sha256"]
    exported["export_sha256"] = canonical_sha256(exported)
    desc.write_text(json.dumps(exported))
    with pytest.raises(ValueError, match="export_sha256"):
        extract.main(verified)
    with pytest.raises(ValueError, match="export_sha256"):
        extract.main([*args, "--expected-export-sha256", pinned])


def test_pems_four_districts_future_invariance_and_cutoff(tmp_path):
    raw, out = tmp_path / "dev", tmp_path / "output"
    raw.mkdir()
    days = pd.date_range("2026-04-13", "2026-05-03")
    for district, metadata in stage3a.PEMS_META.items():
        station = 1000 + district
        (raw / f"d{district:02d}_text_meta_{metadata}.txt").write_text(
            "ID\tType\tFwy\tDir\tAbs_PM\tLatitude\tLongitude\n"
            f"{station}\tML\t101\tN\t{district}\t37\t{-122+.01*district}\n")
        for day in days:
            path = raw / f"d{district:02d}_text_station_5min_{day:%Y_%m_%d}.txt"
            slots = pd.date_range(day, periods=288, freq="5min")
            path.write_text("".join(f"{t:%m/%d/%Y %H:%M:%S},{station},{district},101,N,ML,0,1,100,"
                                    f"{i % 17 + district}\n" for i, t in enumerate(slots)))
    args = ["--pems-dev-dir", str(raw), "--out-root", str(out)]
    pems.main(args)
    manifest = json.loads((out / "pems_l2_manifest.json").read_text())
    panel = "pems_04050607_mainline_L2"
    assert set(manifest["panels"]) == {panel}
    assert set(out.iterdir()) == {out / panel, out / "pems_l2_manifest.json"}
    info = manifest["panels"][panel]
    with np.load(out / panel / "meta.npz") as meta:
        metadata = json.loads(meta["metadata_json"].item())
    for item in (metadata, manifest, info):
        assert item["phase3_role"] == "post_stage3b_l2_extension"
        assert item["alters_frozen_stage3b_5l2_score"] is False
        assert item["historical_5l2_freeze_sha256"] == (
            "80baa1883bcc53d81dc74f16ae1e1805aca3477667595f9db97d2fb1da6aecde")
    assert info["train_date_range"] == ["2026-04-13", "2026-04-26"]
    assert info["val_date_range"] == ["2026-04-27", "2026-05-03"]
    assert {"Y_train", "W_phys", "eligible_sites"} <= set(info["future_row_invariance"])
    for name in ("meta", "train", "val"):
        key = f"{panel}/{name}.npz"
        assert manifest["sha256"][key] == sha256((out / key).read_bytes()).hexdigest()
    for name, rows in (("train", 4032), ("val", 2016)):
        with np.load(out / panel / f"{name}.npz") as data:
            assert data[f"Y_{name}_raw"].shape == (rows, 4)
            assert data[f"mask_{name}"].all()
    (raw / "d07_text_station_5min_2026_05_04.txt.gz").touch()
    with pytest.raises(ValueError, match="2026-05-04"):
        pems.main([*args[:-1], str(tmp_path / "forbidden")])
    assert not (tmp_path / "forbidden").exists()
