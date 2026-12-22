"""Small, synthetic placement, routing and signed-service regressions."""
import pickle
from types import SimpleNamespace

import numpy as np
import pytest
from scipy import sparse

from scripts.v2 import materialize_dev_splits as prep, run_phase2a_canaries as run
from sensingcompress.v2 import data_loading as dl, phase2a as engine, placement as pl
from sensingcompress.v2 import receipts, representation as rep


def _training(y):
    return SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=False,
                           W_phys=sparse.eye(y.shape[1], format="csr"))


def test_p1_01_fold_support_alignment_and_nan_mask_safety(monkeypatch):
    y = np.random.default_rng(17).normal(size=(141, 12))
    y[:101, 0] = np.nan
    y[:101:25, 0] = np.arange(5.)
    y[101, [1, 11]] = np.nan
    train = _training(y)
    train.mask[:] = True
    filled, mu, sd = dl.fit_window(y[:101], train.mask[:101], observed_scale=True)
    assert np.isfinite(filled).all() and np.ptp(filled[:, 0]) > 0
    np.testing.assert_allclose(mu, np.nanmean(y[:101], axis=0))
    np.testing.assert_allclose(sd, np.nanstd(y[:101], axis=0))
    early, late = (engine._prefix(train, t) for t in (101, 121))
    assert not early.support[0] and late.support[0]
    assert early.target_var[0] == 0 and not early.z[:, 0].any()

    early.decoder = np.eye(12)
    early.decoder[1, 10] = early.decoder[10, 1] = .5
    hold = y[101:121]
    args = ([10, 11], [1, 2])
    score = engine._service(early, hold, train.mask[101:121], *args)
    assert score == engine._service(early, hold, np.isfinite(hold), *args)
    assert score["cells"] == 39 and np.isfinite(score["rmse"])

    calls = []
    original = pl.a_optimal

    def capture(matrix, pool, **kwargs):
        calls.append((pool, kwargs["target_weights"]))
        return original(matrix, pool, **kwargs)

    monkeypatch.setattr(pl, "a_optimal", capture)
    result = engine.select_models(train, np.arange(10), [80, 101, 121, 141])
    assert len(calls) == 4 * len(pl.CV_GRID)
    for fit, start in ((early, 0), (late, 2 * len(pl.CV_GRID))):
        for i in range(start, start + 2 * len(pl.CV_GRID), 2):
            (pool, physical), (_, standard) = calls[i:i+2]
            np.testing.assert_array_equal(pool, np.flatnonzero(fit.support[:10]))
            np.testing.assert_array_equal(physical, fit.target_var)
            np.testing.assert_array_equal(standard, fit.support.astype(float))
    for row in result["cv"]:
        assert all(f["eval_targets"] == [10, 11] for f in row["folds"])
        assert [f["common_cells"] for f in row["folds"]] == [39, 40]
        assert np.isfinite(row["placement_mse"] + row["unretained_mse"])

    # With the original unmasked fit matrix, variation alone gives the wrong answer.
    calls.clear()
    pl.tune_decoupled_covariance((filled - mu) / sd, (hold - mu) / sd,
                                 np.isfinite(hold), sd, np.eye(12), np.arange(10), mu,
                                 False, support_mask=early.support, eval_targets=[10, 11])
    for pool, weights in calls:
        assert 0 not in pool and weights[0] == 0.


def test_common_target_mse_excludes_retained_inputs_and_preserves_signed_flow():
    # Independent sites make every unobserved prediction its training mean.
    z = 2 * np.vstack((np.eye(4), -np.eye(4)))
    hold = np.array([[-2., 1., 0., -1.], [2., np.nan, 0., np.nan]])
    sd = np.array([2., 3., 1., 10.])
    args = (z, hold, np.ones_like(hold, bool), sd, np.eye(4), np.arange(4), -sd)
    for clip, expected in ((False, 100.), (True, 400.)):
        _, _, rows = pl.tune_decoupled_covariance(*args, clip, eval_targets=[3])
        for row in rows:
            assert row["placement_mse"] == pytest.approx(expected)
            if not clip:
                fold = row["folds"][0]
                # The highest-variance site is held out. Physical selects 1, standard 0.
                assert fold["P2_phys_unretained_mse"] == pytest.approx(132 / 5)
                assert fold["P2_std_unretained_mse"] == pytest.approx(109 / 4)
    _, _, legacy = pl.tune_decoupled_covariance(*args, False)
    for row in legacy:
        assert row["placement_mse"] == row["unretained_mse"]


def test_p1_02_unit_invariance_mw_vs_kw_with_constant_site():
    x = np.array([[-.01, -.02, 0], [-.01, .02, 0], [.01, -.02, 0], [.01, .02, 0]] * 10)
    lap = rep._laplacian(np.array([[0., 0., 1.], [0., 0., 0.], [1., 0., 0.]]))
    config = dict(fusion="covariance", weight=.15, beta=.01)
    legacy, orders = [], []
    for factor in (1, 1000):
        train = _training(x * factor)
        train.site_ids = np.arange(3)
        train.coords = np.array([[0., 0.], [1., 0.], [2., 0.]])
        fit = engine._prefix(train, len(x))
        np.testing.assert_allclose(fit.target_var, np.array([.0001, .0004, 0.]) * factor**2)
        assert fit.sd[2] == 1. and not fit.support[2]
        fit.placement = pl.fit_covariance(fit.z, lap, config).std
        legacy.append(pl.a_optimal(fit.placement, [0, 1], target_weights=fit.sd**2)[0])
        fit.basis = SimpleNamespace(U_raw=np.eye(3), K_raw=2)
        rotation = engine._rank(fit, train.site_ids, [1, 2], final=True)
        engine._hazards(train, fit, train.site_ids, rotation)
        orders.append(rotation["orders"])
    assert legacy == [0, 1]
    np.testing.assert_array_equal(orders[0]["P2_phys"], [1, 0])
    for name in ("P2_phys", "P2_std", "P4(0.05)", "P4(0.20)", "P5_block_a_opt"):
        np.testing.assert_array_equal(orders[0][name], orders[1][name])


def test_relative_scale_floor_matches_support_and_standardization():
    # Scatter below one part in 10^12 of the mean is unresolved in either unit.
    sign = np.array([-1., 1.] * 20)
    y = np.column_stack((1.e7 + sign * 1.e-6, 1.e7 + sign * 1.e-4, sign * 1.e-16))
    mask = np.isfinite(y)
    for factor in (1, 1000):
        np.testing.assert_array_equal(dl.supported_inputs(y * factor, mask), [False, True, False])
        _, _, sd = dl.fit_window(y * factor, mask, observed_scale=True)
        assert sd[0] == sd[2] == 1.
        assert sd[1] == pytest.approx(1.e-4 * factor, rel=1.e-4)


def test_p1_03_stale_carry_forward_cap_and_temporal_spread():
    y = np.full((2000, 1), np.nan)
    y[:99, 0], y[99, 0] = 0., 1.
    mask = np.isfinite(y)
    assert dl.supported_inputs(y, mask, min_coverage=.05)[0]
    assert not dl.supported_inputs(y, mask, min_coverage=.05, min_active_blocks=3)[0]
    fit = engine._prefix(_training(y), len(y))
    assert not fit.support[0] and not fit.z.any() and fit.target_var[0] == 0.
    uncapped, mu, sd = dl.fit_window(y, mask, observed_scale=True)
    assert np.mean(((uncapped - mu) / sd)**2) == pytest.approx(94.1)
    capped = dl.causal_fill(y, mask, mu, max_gap_steps=fit.max_gap_steps)
    assert capped[99 + fit.max_gap_steps, 0] == 1.
    assert np.all(capped[100 + fit.max_gap_steps:] == mu)
    assert np.mean(((capped - mu) / sd)**2) == pytest.approx(1.832)

    # Keep the same 100 observations but distribute them over all five blocks.
    spread = np.full_like(y, np.nan)
    for start in range(0, len(y), 400):
        spread[start:start + 20] = 0.
    spread[1619] = 1.
    fit = engine._prefix(_training(spread), len(y))
    assert fit.support[0] and abs(fit.z.mean()) < 1e-12
    assert 0 < pl.ledoit_wolf(fit.z)[0][0, 0] <= 2.


def test_gap_age_continues_across_windows_and_restarts_at_a_reading():
    y = np.arange(30.)[:, None]
    y[-2:] = np.nan
    fit = engine._prefix(_training(y), len(y))
    later = np.array([np.nan] * 3 + [80.] + [np.nan] * 5)[:, None]
    z = engine._later(fit, later, np.ones_like(later, bool))
    assert fit.max_gap_steps == 4
    np.testing.assert_allclose((z * fit.sd + fit.mu).ravel(),
                               [27, 27, fit.mu[0], 80, 80, 80, 80, 80, fit.mu[0]])


@pytest.mark.parametrize("stratify_all", [False, True])
def test_group_aware_sentinel_rotations_prevent_transformer_bank_leakage(stratify_all):
    banks = np.repeat(np.arange(12), [1, 2, 3] * 4)
    ids = np.arange(len(banks))
    graph = sparse.diags(np.ones(len(ids)-1), 1, shape=(len(ids), len(ids)), format="csr")

    def draws(p):
        rotations = pl.sentinel_rotations(ids[p], graph[p][:, p], stratify_all=stratify_all,
                                           group_ids=banks[p])
        seen, held_banks = set(), []
        for pool, held in rotations:
            stations = set(banks[p][held])
            assert len(stations) == 2 and stations.isdisjoint(seen)
            assert stations.isdisjoint(banks[p][pool])
            np.testing.assert_array_equal(np.sort(np.r_[pool, held]), ids)
            seen.update(stations)
            held_banks.append(stations)
        return held_banks

    assert draws(ids) == draws(np.random.default_rng(42).permutation(ids))


def test_signed_nonnegative_false_end_to_end_three_stage(tmp_path, monkeypatch):
    import torch
    from sensingcompress.v2 import transformer_d4 as d4

    # A temporary panel uses the existing loader's name and entirely synthetic inputs.
    panel = dl.PHASE2A[1]
    splits, out, cache = tmp_path / "splits", tmp_path / "out", tmp_path / "cache"
    folder = splits / panel
    folder.mkdir(parents=True)
    n = 18
    banks = np.arange(n) // 2
    graph = sparse.diags(np.ones(n-1), 1, shape=(n, n), format="csr")
    prep.write_meta(folder / "meta.npz", graph, np.arange(n), domain="power", unit="MW",
                    nonnegative=False, n_test_locked=0, metadata={"group_ids": banks.tolist()})
    rng = np.random.default_rng(24)
    y = np.tile([-8., -3., 2., -5.], 26)[:, None] + .2 * rng.normal(size=(104, n))
    y[7, 0] = np.nan
    y[-1] = np.nan
    dates = np.arange(len(y), dtype=np.int64) * 3600_000_000_000
    np.savez(folder / "train.npz", Y_train_raw=y[:80], mask_train=np.ones_like(y[:80], bool),
             dates_train_ns=dates[:80])
    np.savez(folder / "val.npz", Y_val_raw=y[80:], mask_val=np.ones_like(y[80:], bool),
             dates_val_ns=dates[80:])
    receipts.write(dl.phase2a_manifest(splits), {
        "sha256": {f"{panel}/{p.name}": receipts.digest(p) for p in folder.glob("*.npz")}})

    def fixed_d4(train, mu, scale, lap, order, budgets, **kwargs):
        # Zero readout predicts the negative training means without an optimizer.
        assert not train.nonnegative and not train.mask[7, 0]
        b = budgets[0]
        name = "D4_temporal_only"
        model = d4.CausalGraphTemporalTransformer(lap, order[:b], name)
        with torch.no_grad():
            model.spatial.zero_()
        state = dict(weights=model.state_dict(), tail=torch.empty(0, b),
                     tail_mask=torch.empty(0, b, dtype=torch.bool))
        return [dict(b=b, model=name, state=state, train_seconds=0., train_high_water_mb=0.)]

    monkeypatch.setattr(d4, "fit_smoke", fixed_d4)
    args = ["--splits-root", str(splits), "--out-dir", str(out), "--panels", panel,
            "--checkpoint-root", str(cache), "--device", "cpu", "--threads", "1", "--stage"]
    run.main(args + ["fit"])
    run.main(args + ["score"])
    result = run.main(args + ["aggregate"])[panel]
    with (cache / f"{panel}.pkl").open("rb") as stream:
        fit = pickle.load(stream)
    assert not fit.nonnegative and result["parameters"]["unit"] == "MW"
    rotation = receipts.load(out / "placement_orders.json")[panel]["rotations"][0]
    held = np.asarray(rotation["held"])
    assert len(held) == 2 and banks[held[0]] == banks[held[1]]
    site = rotation["orders"]["P2_phys"][0]
    truth = y[80:-1, held]
    z = (y[80:-1, site] - fit.mu[site]) / fit.sd[site]
    gain = fit.decoder[site, held] / fit.decoder[site, site]
    estimate = fit.mu[held] + z[:, None] * gain * fit.sd[held]
    assert estimate.min() < 0 < estimate.max()
    d1 = next(r for r in result["rotations"] if r["rotation"] == 0 and
              r["placement"] == "P2_phys" and r["effective_b"] == 1)
    assert d1["cells"] == result["d4"][0]["n_cells"] == truth.size
    for row, prediction in [(d1, estimate), (result["d4"][0], fit.mu[held])]:
        assert row["sse"] == pytest.approx(np.sum((prediction - truth)**2))
        assert row["sse"] != pytest.approx(np.sum((np.maximum(prediction, 0.) - truth)**2))
    ratios = {r["ratio"] for r in result["q3"]["calibrated_decisions"]}
    assert {.15, .25, .35, .50} < ratios and min(ratios) < .15 and max(ratios) > .50
    assert run.main(args + ["restart-check"]) == 0
    assert result == receipts.load(out / "restart" / run.RESULTS)[panel]


def test_directed_river_tree_routing_laplacian():
    w = np.zeros((7, 7))
    w[[0, 1, 2, 3, 4, 5], [3, 3, 4, 5, 5, 6]] = 1.
    lap = rep.directed_routing_laplacian(sparse.csr_matrix(w))
    assert np.isfinite(lap).all()
    np.testing.assert_allclose(lap, lap.T, atol=1e-12)
    eig = np.linalg.eigvalsh(lap)
    assert abs(eig[0]) < 1e-12 and eig[1] > 0 and eig[-1] <= 2 + 1e-12
    assert not np.allclose(lap, rep._laplacian(w + w.T))
    assert not np.allclose(lap, rep.directed_routing_laplacian(w.T))


def test_equal_site_standardized_rmse_preserves_raw_high_flow_errors():
    fit = engine._prefix(_training(np.array([[-1., -100., 0.], [1., 100., 0.]])), 2)
    fit.decoder = np.eye(3)
    y = np.array([[1., 300., 5.], [-1., np.nan, 0.]])
    score = engine._service(fit, y, np.isfinite(y), np.arange(3), np.array([], dtype=int))
    assert score["cells"] == 5 and score["standardized_sites"] == 2
    assert score["rmse"] == pytest.approx(np.sqrt((2 + 90000 + 25) / 5))
    assert score["equal_site_standardized_rmse"] == pytest.approx(np.sqrt((1 + 9) / 2))


def test_achieved_width_integrates_each_rotation_before_averaging():
    rows = []
    for rotation, capacity, losses in [(0, 10, [5, 3, 1]), (1, 3, [8, 4, 4]), (2, 2, [None]*3)]:
        for request, loss in zip([2, 4, 10], losses, strict=True):
            rows.append(dict(rotation=rotation, placement="P2_phys", rmse=loss,
                             **pl.budget_record(request, capacity), cells=int(loss is not None),
                             sse=(loss or 0)**2))
    summary = engine.summarize_rotations(rows[::-1])
    assert len(summary) == 3
    for row in summary:
        assert row["achieved_width_rmse"] == pytest.approx((2.5 + 6.) / 2)
        assert row["scored_rotations"] == 2
    assert summary[0]["equal_weight_rmse"] == pytest.approx(2.5)
    assert summary[0]["pooled_observed_cell_rmse"] == pytest.approx(np.sqrt(8.5))
