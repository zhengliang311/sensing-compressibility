"""Offline synthetic Phase 2C controls and cold-process receipt tests."""
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from scipy.sparse.csgraph import connected_components

from scripts.v2 import materialize_phase2b_canaries as prep, run_phase2c_l0_controls as run
from sensingcompress.v2 import data_loading as dl, phase2a as a, phase2c_controls as c
from sensingcompress.v2 import placement as pl, prior_forecast as pf, receipts as rc
from sensingcompress.v2 import representation as spectral


def _network():
    rng = np.random.default_rng(40)
    w = sparse.diags(np.linspace(.2, 1., 19), 1, shape=(20, 20), format="csr")
    y = (rng.normal(size=(120, 5)) @ rng.normal(size=(5, 20)) +
         .4 * rng.normal(size=(120, 20))) * np.geomspace(.1, 10, 20)
    return SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=False, W_phys=w.maximum(w.T),
                           W_phys_directed=w, site_ids=np.arange(20), coords=None, metadata={},
                           domain="power", unit="kW")


def test_variance_descriptors_and_alpha_endpoints_in_both_units():
    train = _network()
    fit = a._prefix(train, 100)
    sd, keep = fit.sd, fit.support
    keep[0] = False
    sd[0] = 1e9
    cov = pl.ledoit_wolf(fit.z)[1]
    candidates = np.arange(18)
    descriptor = c.variance_concentration(sd, keep)
    assert descriptor["c_sigma"] == c.variance_concentration(sd[keep])
    assert descriptor == pytest.approx(c.variance_concentration(sd * 1000, keep), rel=1e-12)
    assert 0 < descriptor["h_sigma_entropy"] < 1
    assert descriptor["c_sigma"] == pytest.approx(1 - descriptor["h_sigma_entropy"])
    variance = sd[keep]**2
    gini = np.abs(variance[:, None] - variance).mean() / (2 * variance.mean())
    assert descriptor["gini_var"] == pytest.approx(gini)
    assert descriptor["top10_var_share"] == pytest.approx(np.sort(variance)[-2:].sum() / variance.sum())
    assert descriptor["sd_log10_iqr"] == pytest.approx(np.ptp(np.percentile(np.log10(sd[keep]), [25, 75])))
    assert descriptor["sd_p95_p05_ratio"] == pytest.approx(np.percentile(sd[keep], 95) /
                                                           np.percentile(sd[keep], 5))
    assert c.variance_concentration(np.ones(20), keep)["c_sigma"] == 0.
    sweep = c.alpha_objective_sweep(cov, sd, keep, candidates, 12)
    other = c.alpha_objective_sweep(cov, sd * 1000, keep, candidates, 12)
    for alpha in c.ALPHAS:
        np.testing.assert_array_equal(sweep[alpha], other[alpha])
        assert 0 not in sweep[alpha]
    for alpha, weights in ((0., keep.astype(float)), (1., keep * sd**2)):
        reference = pl.a_optimal(cov, candidates[1:], max_budget=12, target_weights=weights)
        np.testing.assert_array_equal(sweep[alpha], reference)


def test_five_step_heteroskedastic_tradeoff_on_exact_covariance():
    # Five independent sensor/target pairs. Adjacent trace gains cross halfway
    # between consecutive alpha values. Orthogonal innovations remove sampling noise.
    i = np.arange(5)
    rho = np.sqrt(.9 * np.exp(-.05 * i**2))
    cov = np.eye(10)
    cov[i, i + 5] = cov[i + 5, i] = rho
    sd = np.r_[np.ones(5), np.exp(.2 * i)]
    keep = np.ones(10, bool)
    orders = c.alpha_objective_sweep(cov, sd, keep, i, 1)
    np.testing.assert_array_equal([order[0] for order in orders.values()], i)
    y = np.vstack([np.eye(10), -np.eye(10)]) @ np.linalg.cholesky(cov).T * np.sqrt(10) * sd
    fit = SimpleNamespace(sd=sd, target_var=sd**2, mu=np.zeros(10), decoder=cov,
                          support=keep, nonnegative=False)
    val = SimpleNamespace(y=y, mask=np.isfinite(y))
    rotation = dict(held=i + 5, budgets=[pl.budget_record(1, 5)], alpha_orders=orders)
    rows = c.score_alpha_sweep(fit, val, [rotation])
    assert np.all(np.diff([row["rmse"] for row in rows]) < 0)
    assert np.all(np.diff([row["equal_site_standardized_rmse"] for row in rows]) > 0)
    assert rows[0]["jaccard_std"] == rows[-1]["jaccard_phys"] == 1.
    assert rows[0]["jaccard_phys"] == 0.
    assert all(r["achieved_width_rmse"] == r["rmse"] and r["reverse_export_cells"] for r in rows)


@pytest.mark.parametrize("as_sparse", [True, False])
def test_physical_null_preserves_membership_degree_and_exact_weights(as_sparse):
    w = sparse.block_diag([_network().W_phys, _network().W_phys[:8, :8], np.zeros((1, 1))], format="csr")
    original = w.toarray()
    source = w if as_sparse else original
    null = c.rewire_physical_preserving_components(source, np.random.default_rng(2))
    assert not np.array_equal(null, original)
    np.testing.assert_array_equal(null, null.T)
    assert not null.diagonal().any()
    np.testing.assert_array_equal((null > 0).sum(1), (original > 0).sum(1))
    np.testing.assert_array_equal(np.sort(null[null > 0]), np.sort(w.data[w.data > 0]))
    np.testing.assert_array_equal(connected_components(null, directed=False)[1],
                                  connected_components(w, directed=False)[1])


def test_matched_null_at_both_training_bandwidths(monkeypatch):
    train = _network()
    keep = np.arange(20) < 18
    rep = SimpleNamespace(metrics={"K_optw": 4, "K_std": 7})
    monkeypatch.setattr(spectral, "layers", lambda *_: pytest.fail("Extra layer used in null"))
    result = c.matched_physical_rewiring_control(rep, train.W_phys, train.y, keep, n_seeds=5)
    basis = spectral._basis(spectral._laplacian(train.W_phys.toarray()))
    for view, z in ((result, train.y), (result["supported_only"], train.y * keep)):
        for row, k in ((view, 4), (view["at_K_phys"], 7)):
            assert row["K"] == k and row["component_preserved"]
            assert row["physical_only_retention"] == pytest.approx(
                np.sum((z @ basis[:, :k])**2) / np.sum(z**2))
            assert 1 / 6 <= row["empirical_p_value"] <= 1
            assert row["delta_mean"] == pytest.approx(row["physical_only_retention"] -
                                                        row["rewired_1layer_mean"])
            assert row["rewired_1layer_q05"] < row["rewired_1layer_q95"]


def test_directed_chain_psd_direction_and_unit_outdegree_weights():
    def chain(weights, reverse=False):
        w = sparse.diags(weights, 1, shape=(3, 3), format="csr")
        return c.directed_operator_laplacians(w.T if reverse else w, w + w.T)

    ops = chain([.2, .8])
    assert set(ops) == {"symmetric", "forward_directed", "reversed_directed",
                        "travel_time_weighted_directed"}
    for matrix in ops.values():
        np.testing.assert_allclose(matrix, matrix.T, atol=1e-14)
        assert np.linalg.eigvalsh(matrix).min() >= -1e-12
    weighted = "travel_time_weighted_directed"
    changed = chain([.6, .8])
    np.testing.assert_allclose(ops["forward_directed"], changed["forward_directed"])
    assert not np.allclose(ops[weighted], changed[weighted])
    assert not np.allclose(ops[weighted], chain([.2, .8], True)[weighted])
    np.testing.assert_allclose(ops[weighted], chain([2., 8.])[weighted])


def test_cv_uses_same_common_targets_and_independent_search(monkeypatch):
    train = _network()
    pool = np.arange(18)
    selection = a.select_models(train, pool, [30, 40, 50, 60])
    calls = []
    original = pl.mi_greedy

    def record(cov, candidates, max_budget):
        calls.append((candidates, max_budget))
        return original(cov, candidates, max_budget)

    monkeypatch.setattr(pl, "mi_greedy", record)
    result = c.tune_independent_mi_covariance(train, pool, selection)
    eligible = [r for r in selection["cv"] if not r["ablation"]]
    assert len(calls) == 2 * len(eligible)
    assert all(np.array_equal(sites, pool) and n == 2 for sites, n in calls)
    for mi, p2 in zip(result["cv"], eligible, strict=True):
        for fold, ref in zip(mi["folds"], p2["folds"], strict=True):
            for key in ("fit_rows", "hold_rows", "eval_targets", "common_cells"):
                assert fold[key] == ref[key]
    for obj in ("phys", "std"):
        best = min(result["cv"], key=lambda r: r[f"MI_{obj}_mse"])
        assert result[f"MI_indep_{obj}_cv"] == {key: best[key] for key in pl.CV_GRID[0]}
    assert result["MI_indep_phys_cv"] != selection["placement_covariance"]
    assert result["MI_indep_phys_cv"] != result["MI_indep_std_cv"]
    fit = a._refit(train, 40, selection)
    fit.decoder = fit.cov.std
    order = original(fit.cov.lw, pool, 2)
    scores = a._curve(fit, train.y[40:50], train.mask[40:50], np.array([18, 19]), order, [1, 2])
    lw_fold = result["cv"][0]["folds"][0]
    for objective, key in (("phys", "rmse"), ("std", "equal_site_standardized_rmse")):
        assert lw_fold[f"MI_{objective}_mse"] == pytest.approx(np.mean([r[key]**2 for r in scores]))


def test_objective_cv_and_capped_heuristics():
    records = [dict(**p, P2_phys_mse=x, P2_std_mse=y, placement_mse=(x + y) / 2, ablation=i == 3)
               for i, (p, (x, y)) in enumerate(zip(pl.CV_GRID, [(1, 9), (8, 2), (3, 4), (0, 0)]))]
    assert c.select_objective_specific_covariances(records) == dict(
        P2_phys_only_cv=pl.CV_GRID[0], P2_std_only_cv=pl.CV_GRID[1], joint_cv=pl.CV_GRID[2])
    sd = np.array([1., 2., 3., 4., 5., 6., 7.])
    mask = sd != 5
    held = np.array([5, 6])
    args = (np.eye(7), sd, mask, np.arange(7), held, 7, {"drainage_area_km2": [3, 2, 5, 4, 6, 7, 8]})
    orders = c.fair_placement_orders(*args)
    np.testing.assert_array_equal(orders["top_var"], [3, 2, 1, 0])
    np.testing.assert_array_equal(orders["top_area"], [2, 3, 0, 1])
    area = c._area_stats(np.asarray(args[-1]["drainage_area_km2"]), np.arange(4), orders["top_area"])
    assert area == pytest.approx(dict(mean_area_percentile=.625, area_priority_spearman=1.))
    assert sum(key.startswith("random_repeated_") for key in orders) == 10
    for name, order in c.fair_placement_orders(*args).items():
        assert sorted(order) == [0, 1, 2, 3]
        np.testing.assert_array_equal(orders[name], order)


def _row(rows, method, predictor=pf.GRAPH):
    row, = [r for r in rows if r["method"] == method and r["predictor"] == predictor]
    return row


def test_layout_miscalibration_vs_legacy_and_rolling_envelope():
    sizes = [1, 3, 7]
    curve = np.array([.46, .32, .20])
    raw = {name: {p: curve for p in c.PREDICTORS} for name in a.LAYOUTS}
    actual = {name: curve * (1. if name == "P2_phys" else 1.6) for name in a.LAYOUTS}
    ratios = {name: {p: np.log((actual[name] + 1e-12) / (curve + 1e-12)) for p in c.PREDICTORS}
              for name in a.LAYOUTS}
    origins = [dict(budgets=sizes, raw=raw, actual=actual, log_ratio=ratios, activity=i, cells=200)
               for i in range(6)]
    forecast = c._forecast_policies(origins, raw, sizes, 1., 4.)
    shift = forecast["policies"][0]["shift_stratification"]
    assert all(shift[k] is None for k in ("origin_months", "origin_seasons", "issue_month",
                                          "issue_season", "horizon_step_ratio", "horizon_matched"))
    scores = c.score_q3_three_endpoints(forecast, actual)
    legacy = _row(scores["budget_sufficiency"], "pooled_legacy")
    option = _row(scores["budget_sufficiency"], "option_a_partial_pool")
    for name in ("MI", "random"):
        assert legacy["by_layout"][name]["false_feasible"] > 0
        assert option["by_layout"][name]["false_feasible"] == 0
    assert option["queries"] == 36
    params = forecast["calibration"][pf.GRAPH]
    assert params["kappa"] == pytest.approx(np.sqrt((1 + 2 * 1.6**2) / 3))
    p2 = params["partial_pool_layout"]["P2_phys"]
    assert p2["n"] == 18 and p2["mu"] == pytest.approx(.1 * 2 * np.log(1.6) / 3)
    assert np.exp(p2["mu"] + p2["q_upper"]) < 1.04
    assert option["by_layout"]["P2_phys"]["declarations"] >= legacy["by_layout"]["P2_phys"]["declarations"]
    assert set(scores) == {"point_forecasts", "layout_selection", "budget_sufficiency"}
    assert {r["method"] for r in scores["layout_selection"]} == {
        "pooled_legacy", "option_a_partial_pool", "option_b_regime_envelope", pf.REPLAY,
        "fixed_P2_phys", "fixed_MI"}
    assert _row(scores["layout_selection"], "option_a_partial_pool")["exact_oracle"] == 3
    assert _row(scores["layout_selection"], "fixed_MI", pf.REPLAY)["mean_regret"] > 0


def test_regime_stratification_escalation_and_nonmonotone_search():
    r = np.log([[10, 10, 10], [5, 5, 5], [1, 1, 1], [2, 1, 1.5]])
    group = c.regime_envelope(r, [1, 2, 3, 4], 3.5)
    assert group["stratum"] == "high"
    np.testing.assert_allclose(group["upper"], [2, 1, 1.5])
    pooled = c.regime_envelope(r[:3], [1, 2, 3], 3.5)
    assert pooled["stratum"] == "all"
    np.testing.assert_allclose(pooled["upper"], 10.)
    curve = np.array([.18, .29, .40])
    policy = c._policy("option_b_regime_envelope", pf.LW, [1, 3, 7], 1.,
                       {"MI": curve * group["median"]}, {"MI": curve * group["upper"]})
    call, = [r for r in policy["decisions"] if r["ratio"] == .30]
    assert call["nominal_b"] == 1 and call["effective_b"] == 3 and call["escalated"]
    assert policy["decisions"][0]["effective_b"] is None


def test_three_endpoint_decision_denominators_and_widths():
    sizes = [1, 3, 7]
    point = {"P2_phys": [.49, .4, .42]}
    upper = {"P2_phys": [.5, .4, .44]}
    policy = c._policy("fixed_P2_phys", pf.REPLAY, sizes, 1., point, upper)
    truth = {"P2_phys": [.60, .30, .45], "MI": [.55, .35, .35]}
    forecast = dict(budgets=sizes, rms_train=1., raw=truth, policies=[policy])
    scores = c.score_q3_three_endpoints(forecast, truth)
    p, = scores["point_forecasts"]
    assert p["wMAE"] == pytest.approx((.21 + .26) / 6)
    assert p["discrete_mae"] == pytest.approx(.08)
    assert p["wNRMSE"] == p["wMAE"]
    choice, = scores["layout_selection"]
    assert choice["exact_oracle"] == 1
    assert choice["mean_regret"] == pytest.approx(.15 / 3)
    assert choice["regret_vs_fixed_P2_phys"] == 0
    assert choice["regret_vs_fixed_MI"] == pytest.approx(.1 / 3)
    result, = scores["budget_sufficiency"]
    assert (result["queries"], result["declarations"], result["achievable"]) == (12, 6, 8)
    assert result["false_feasible"] == 1 and result["ff_rate_given_declared"] == 1 / 6
    assert result["false_abstain"] == 2 and result["fa_rate_given_achievable"] == 2 / 8
    assert result["correct_abstention"] == 4 and result["avg_excess_sensors"] == 0
    assert result["boundary_queries"] == 4 and result["boundary_ff_rate"] == 1 / 3
    empty = c._sufficiency([dict(placement="MI", epsilon=.1, effective_b=None)], sizes, truth)
    assert empty["ff_rate_given_declared"] is empty["fa_rate_given_achievable"] is None
    assert empty["avg_excess_sensors"] is empty["boundary_ff_rate"] is None
    calls = [dict(placement="P2_phys", epsilon=.60, effective_b=3),
             dict(placement="P2_phys", epsilon=.40, effective_b=1)]
    assert c._sufficiency(calls, sizes, truth)["avg_excess_sensors"] == 2


def test_fit_panel_future_mask_cannot_change_selection_or_earlier_forecasts():
    train = _network()
    train.dates = pd.date_range("2024-01-01", periods=len(train.y), freq="D")
    train.mask[[10, 90, 110, 117]] = False
    weather = {stop: train.W_phys for stop in (30, 60, 67, 80, 100)}
    initial, design, first, _ = c.fit_panel(train, origin_weather_graphs=weather)
    train.mask[117] = True
    restored, other, second, _ = c.fit_panel(train, origin_weather_graphs=weather)
    assert initial["selection_stops"] == restored["selection_stops"] == [30, 40, 50, 60]
    for key in ("weights", "best_single", "decoder_covariance", "placement_covariance",
                "cv", "mi_cv", "covariance_choices"):
        np.testing.assert_equal(initial[key], restored[key])
    np.testing.assert_array_equal(design["rotations"][0]["held"], other["rotations"][0]["held"])
    assert len(first["origins"]) == 6
    shift = first["policies"][0]["shift_stratification"]
    assert shift["origin_months"] == [3, 3, 3, 4, 4, 4]
    assert shift["origin_seasons"] == ["MAM"] * 6
    assert (shift["issue_month"], shift["issue_season"]) == (4, "MAM")
    assert shift["horizon_step_ratio"] == [9 / 8, 8 / 8, 9 / 8, 8 / 8, 9 / 8, 9 / 8]
    assert shift["horizon_matched"] is False
    for left, right in zip(first["origins"], second["origins"], strict=True):
        assert left["fit_end"] == right["fit_end"] < 117
        assert left["weather_stop"] == right["weather_stop"] <= left["fit_end"]
        for layout in a.LAYOUTS:
            for predictor in c.PREDICTORS:
                assert left["raw"][layout][predictor].tobytes() == right["raw"][layout][predictor].tobytes()
    assert second["origins"][-1]["cells"] > first["origins"][-1]["cells"]


def test_equal_width_calibration_uses_training_issue_dates():
    train = _network()
    train.dates = pd.date_range("2024-02-02", periods=len(train.y), freq="D")
    pool, held = np.arange(18), np.array([18, 19])
    selection = a.select_models(train, pool, [30, 40, 50, 60])
    forecast = c.calibrate_q3_decision_aware(train, [60, 80, 100, 120], selection, pool, held, [1, 4])
    shift = forecast["policies"][0]["shift_stratification"]
    assert shift["origin_months"] == [4, 5] and shift["origin_seasons"] == ["MAM"] * 2
    assert (shift["issue_month"], shift["issue_season"]) == (5, "MAM")
    assert shift["horizon_step_ratio"] == [1., 1.] and shift["horizon_matched"] is True


def test_committed_rotations_require_full_disjoint_novel_groups():
    train = _network()
    ids = np.asarray(train.site_ids, str)
    groups = np.arange(len(ids)) // 2
    panel = "test_L2"
    train.metadata = dict(panel_id=panel, variable="y", n_candidates=len(ids), window_start="2025-01-01",
                          window_end="2025-01-31", level="L2", group_ids=groups.tolist())
    target = dict(train.metadata, raw_roster_count=len(ids), eligible_site_count=len(ids),
                  role="incremental_novel_target", site_ids=ids.tolist(), is_l2_derived_thinning=False,
                  novel_target_site_ids=ids[10:].tolist(),
                  sites=[dict(station_id=sid, group_id=g, supported=True)
                         for sid, g in zip(ids, groups, strict=True)])

    def draw(i, held):
        pool = np.setdiff1d(np.arange(len(ids)), held)
        return dict(rotation=i, held_indices=held, pool_indices=pool.tolist(),
                    held_site_ids=ids[held].tolist(), candidate_site_ids=ids[pool].tolist())

    def resolve(draws, **changed):
        roster = dict(prior_use_crosswalk={panel: dict(target, **changed)},
                      novel_sentinel_rotations={panel: draws}, roster_sha256="test")
        return c.resolve_committed_rotations(train, panel, roster)

    draws = [draw(i, [10 + 2 * i, 11 + 2 * i]) for i in range(3)]
    assert [held.tolist() for pool, held in resolve(draws)] == [d["held_indices"] for d in draws]
    for change in (dict(panel_id="x"), dict(site_ids=ids[::-1].tolist()), dict(eligible_site_count=19),
                   dict(variable="z"), dict(raw_roster_count=21), dict(window_start="2024-01-01"),
                   dict(window_end="2025-02-01")):
        with pytest.raises(ValueError, match="panel and window"):
            resolve(draws, **change)
    with pytest.raises(ValueError, match="three committed"):
        resolve(draws[:2])
    for bad in (draw(2, [2, 3]), draw(2, [10, 11]), draw(2, [14, 16]),
                dict(draws[2], pool_indices=draws[2]["pool_indices"][:-1])):
        with pytest.raises(ValueError, match="sentinel assignment"):
            resolve([*draws[:2], bad])


def test_empty_calendar_block_keeps_forecasts_and_contributes_no_residuals():
    train = _network()
    _, _, complete, _ = c.fit_panel(train)
    train.mask[111:] = False
    _, _, sparse, _ = c.fit_panel(train)
    last = sparse["origins"][-1]
    assert last["fit_end"] == 111 and last["cells"] == 0
    np.testing.assert_equal(last["raw"], complete["origins"][-1]["raw"])
    calibration = sparse["calibration"][pf.GRAPH]
    assert calibration["partial_pool_layout"]["MI"]["n"] == 5 * len(a.PERCENT)
    assert 5 not in calibration["regime_envelope"]["MI"]["origins"]

    train.mask[68:] = False
    _, design, forecast, state = c.fit_panel(train)
    np.testing.assert_equal(forecast["origins"][0]["raw"], complete["origins"][0]["raw"])
    assert c.score_panel(state, _network(), design, forecast, n_rewire_seeds=1)["q3"]["status"] == (
        "unestimable_no_calibration_targets")


@pytest.mark.parametrize("missing,stop", [(slice(0, 30), 30), (slice(30, 90), 77)])
def test_fit_panel_checks_variation_in_selection_and_calibration_prefixes(missing, stop, monkeypatch):
    train = _network()
    train.mask[missing, 1:] = False
    assert a._prefix(train, len(train.y)).support.all()
    monkeypatch.setattr(a, "select_models", lambda *_: pytest.fail("Invalid prefix reached model selection"))
    params, design, forecast, state = c.fit_panel(train)
    assert params["status"] == state.status == "unestimable_insufficient_supported_variation"
    assert params["fit_end"] == stop and params["n_supported"] == 1
    assert c.score_panel(state, None, design, forecast)["status"] == state.status


def test_standalone_mi_and_calibration_stop_on_constant_prefix():
    train = _network()
    train.y[:60] = 2.
    pool, held = np.arange(18), np.array([18, 19])
    selection = dict(selection_stops=[30, 40, 50, 60])
    mi = c.tune_independent_mi_covariance(train, pool, selection)
    q3 = c.calibrate_q3_decision_aware(train, [60, 80, 100, 120], selection, pool, held, [1])
    assert mi["status"] == q3["status"] == "unestimable_insufficient_supported_variation"
    assert (mi["fit_end"], q3["fit_end"]) == (40, 60)


def test_origin_fits_and_replay_never_use_the_next_window():
    train = _network()
    pool, held = np.arange(18), np.array([18, 19])
    selection = a.select_models(train, pool, [30, 40, 50, 60])
    stops = [60, 72, 84, 96, 108, 120]
    args = (stops, selection, pool, held, [1, 3, 5, 25])
    first = c.calibrate_q3_decision_aware(train, *args)
    train.y[72:] *= 4.
    changed = c.calibrate_q3_decision_aware(train, *args)
    origin = first["origins"][0]
    later = changed["origins"][0]
    assert first["warmup"]["hold_end"] == origin["fit_end"] == 72
    assert len(first["origins"]) == 4 and origin["budgets"][-1] == 18
    assert origin["activity"] == later["activity"]
    assert not np.allclose(origin["actual"]["MI"], later["actual"]["MI"])
    for name in a.LAYOUTS:
        assert set(origin["raw"][name]) == set(c.PREDICTORS)
        np.testing.assert_allclose(origin["raw"][name][pf.REPLAY], first["warmup"]["actual"][name])
        for p in c.PREDICTORS:
            np.testing.assert_array_equal(origin["raw"][name][p], later["raw"][name][p])
            np.testing.assert_allclose(origin["log_ratio"][name][p],
                                       np.log((origin["actual"][name] + 1e-12) /
                                              (origin["raw"][name][p] + 1e-12)))
    with pytest.raises(ValueError, match="Selection"):
        c.calibrate_q3_decision_aware(train, [50, 60, 90, 120], selection, pool, held, [1, 2])


def test_short_history_capped_budgets_and_oracle_ties():
    train = _network()
    short = c._origin_stops(train, np.array([19]), [90, 100, 120], None)
    train.mask[112:, 19] = False
    assert short == c._origin_stops(train, np.array([19]), [90, 100, 120], None) == [90, 100, 110, 120]
    # Historical sizes can differ even where today's capacity is capped.
    sizes = [1, 3, 3]
    curves = {name: [.7, .5, .1] for name in ("MI", "P2_phys")}
    policy = c._policy(pf.REPLAY, pf.REPLAY, sizes, 1., curves, curves)
    assert all(d["effective_b"] is None for d in policy["decisions"] if d["ratio"] < .5)
    forecast = dict(budgets=sizes, rms_train=1., raw=curves, policies=[policy])
    scores = c.score_q3_three_endpoints(forecast, {name: [.7, .5, .5] for name in curves})
    selection, = scores["layout_selection"]
    assert selection["chosen"] == selection["oracle"] == ["P2_phys", "P2_phys"]
    assert selection["exact_oracle"] == 2
    assert all(r["wMAE"] == 0. for r in scores["point_forecasts"])


def test_directed_graph_changes_reach_d1_with_fixed_nonzero_fusion():
    train = _network()
    fit = a._prefix(train, 80)
    fit.basis = SimpleNamespace(metrics={"K_optw": 5})
    choice = dict(placement_covariance=pl.CV_GRID[2], decoder_covariance=pl.CV_GRID[4])
    pairs = pl.sentinel_rotations(train.site_ids, train.W_phys, stratify_all=True)
    rotations = [dict(held=held, directed_orders={}, budgets=[pl.budget_record(k, len(pool)) for k in (1, 5)])
                 for pool, held in pairs]
    fit.directed = c._fit_directed(train, fit, choice, rotations)
    val = SimpleNamespace(y=train.y[80:], mask=train.mask[80:])
    scores = c.evaluate_directed_operators(fit, val, rotations)
    assert len(scores) == 4
    for name, lap in c.directed_operator_laplacians(train.W_phys_directed, train.W_phys).items():
        decoder = pl.fit_covariance(fit.z, lap, choice["decoder_covariance"]).std
        np.testing.assert_allclose(fit.directed[name]["decoder"], decoder)
        placement = pl.fit_covariance(fit.z, lap, choice["placement_covariance"]).std
        assert scores[name]["K_optw"] == 5 and 0 < scores[name]["retention"] < 1
        assert len(scores[name]["rotations"]) == 12
        fit.decoder = decoder
        for row in scores[name]["rotations"]:
            pool, held = pairs[row["rotation"]]
            weights = fit.target_var if row["placement"] == "P2_phys" else fit.support.astype(float)
            order = pl.a_optimal(placement, pool, target_weights=weights, max_budget=row["effective_b"])
            expected = a._service(fit, val.y, val.mask, held, order)
            assert row["rmse"] == pytest.approx(expected["rmse"])
    assert scores["forward_directed"]["rotations"] != scores["reversed_directed"]["rotations"]


def _materialize(splits, panels, weather):
    train = _network()
    dates = pd.date_range("2024-01-01", periods=120, freq="h")
    args = SimpleNamespace(splits_root=splits, min_train_coverage=.7)
    flow = np.abs(train.y)
    flow[80] = 1000.
    flow[82, ::2] = np.nan
    power = train.y.copy()
    power[80] = -20.
    prep._write_panel(args, panels[0], train.site_ids, train.W_phys_directed,
                      dates[:80], dates[80:], flow[:80], flow[80:],
                      dict(drainage_area_km2=[172.8] * 20), domain="hydrology",
                      unit="m^3/s", nonnegative=True, n_test_locked=731)
    prep._write_panel(args, panels[1], train.site_ids, train.W_phys,
                      dates[:80], dates[80:], power[:80], power[80:],
                      dict(voltage_group_ids=(np.arange(20) // 2).tolist()), domain="power",
                      unit="kW", nonnegative=False, n_test_locked=-1)
    origins = {str(stop): dict(origin_stop=dates[stop].isoformat(),
                               edges=[[j, j + 1, 1 + j / stop] for j in range(19)])
               for stop in (33, 40, 53, 66)}
    rc.write(weather, dict(site_ids=train.site_ids.tolist(), timezone="UTC", origins=origins))
    hashes = {f"{panel}/{file.name}": rc.digest(file)
              for panel in panels for file in (splits / panel).glob("*.npz")}
    hashes[weather.name] = rc.digest(weather)
    manifest = splits / "manifest_phase2c.json"
    rc.write(manifest, dict(panels=panels, sha256=hashes))
    return manifest, flow


def test_grouped_power_draws_replayed_with_all_mi_and_random_prefixes(tmp_path, monkeypatch):
    from scripts.v2 import build_stage3b_roster_and_crosswalk as builder
    from scripts.v2 import export_stage3b_descriptors as exporter

    panel = "simbench_L2"
    manifest, _ = _materialize(tmp_path, ("river_L0", panel), tmp_path / "weather.json")
    manifests = builder.load_manifests([manifest])
    manifests[panel][0].update(variable="voltage", is_l2_derived_thinning=True)
    roster = builder.build_roster([], [panel], [tmp_path], manifests)
    assert roster["prior_use_crosswalk"][panel]["role"] == "descriptive_nested"
    monkeypatch.setattr(pl, "sentinel_rotations", lambda *a, **kw: pytest.fail("Regenerated sentinels"))
    train, meta, hashes = builder.load_panel(panel, [tmp_path], manifests)
    rows = exporter.export_panel(train, meta, hashes, roster=roster)["rotations"]
    trial = c.fit_prescale_mechanisms(train, panel=panel, meta=meta, roster=roster,
                                      scaling_grid=c.canonical_budget_grid)
    for i, (row, rotation) in enumerate(zip(rows, trial.rotations, strict=True)):
        assert row == rotation["scaling_grid"]
        assert row["level"] == "L2" and row["is_l2_derived_thinning"] is True
        assert len(row["installation_order"]["MI"]) == row["max_budget_cap"]
        expected = np.random.default_rng(20261223 + i).permutation(row["candidate_site_ids"])
        random = rotation["orders"]["random"]
        np.testing.assert_array_equal(trial.site_ids[random], expected[:len(random)])


def test_manifest_discovery_requires_an_unambiguous_choice(tmp_path):
    with pytest.raises(ValueError, match="Missing"):
        run._manifest(tmp_path, None)
    legacy = tmp_path / "manifest_phase2b.json"
    legacy.touch()
    assert run._manifest(tmp_path, None) == legacy
    current = tmp_path / "manifest_phase2c_feederbw4ch.json"
    current.touch()
    assert run._manifest(tmp_path, None) == current
    (tmp_path / "manifest_phase2c_lamah_qc.json").touch()
    with pytest.raises(ValueError, match="Ambiguous"):
        run._manifest(tmp_path, None)
    assert run._manifest(tmp_path, current) == current


@pytest.mark.parametrize("panel", ["feederbw_4ch_p_mean", "feederbw_L0_p", "feederbw_L0_s"])
def test_fixed_power_weather_is_explicit_for_four_channels(tmp_path, panel):
    splits, out = tmp_path / "splits", tmp_path / "out"
    weather = splits / "origin_weather_graphs.json"
    manifest, _ = _materialize(splits, (dl.PHASE2B[0], panel), weather)
    args = ["--splits-root", str(splits), "--manifest-path", str(manifest), "--out-dir", str(out),
            "--panels", panel, "--stage", "fit", "--n-random-seeds", "1"]
    source = rc.load(manifest)
    del source["sha256"][weather.name]
    rc.write(manifest, source)
    weather.unlink()
    if panel.startswith("feederbw_4ch_"):
        with pytest.raises(ValueError, match="allow-fixed-power-weather"):
            run.main(args)
        args.append("--allow-fixed-power-weather")
    run.main(args)
    params = rc.load(out / "chosen_parameters.json")[panel]
    assert params["replay_graph_mode"] == "fixed_training_graph_non_strict"


def test_cold_four_stages_and_tamper_rejection(tmp_path):
    splits, out = tmp_path / "splits", tmp_path / "out"
    weather = splits / "origin_weather_graphs.json"
    panels = (dl.PHASE2B[0], "feederbw_4ch_p_mean")
    manifest, flow = _materialize(splits, panels, weather)
    train = run._training(panels[1], splits)
    assert run._weather_graphs(None, panels[1], train) is None
    source = rc.load(weather)
    source["site_ids"].reverse()
    with pytest.raises(ValueError, match="site order"):
        run._weather_graphs(source, panels[1], train)
    source["site_ids"].reverse()
    source["origins"]["33"]["origin_stop"] = train.dates[34].isoformat()
    with pytest.raises(ValueError, match="cutoff"):
        run._weather_graphs(source, panels[1], train)
    command = [sys.executable, "-B", str(Path(run.__file__).resolve()), "--splits-root", str(splits),
               "--manifest-path", str(manifest), "--panels", ",".join(panels), "--out-dir", str(out),
               "--threads", "1", "--n-rewire-seeds", "3", "--n-random-seeds", "10"]

    def cold(stage, *extra, reject=None):
        proc = subprocess.run([*command, "--stage", stage, *extra], capture_output=True,
                              encoding="utf-8", errors="replace")
        if reject:
            assert proc.returncode != 0 and reject in proc.stderr, proc.stdout + proc.stderr
        else:
            assert proc.returncode == 0, proc.stdout + proc.stderr

    # Training and scoring each have only the inputs for that stage.
    for name in panels:
        (splits / name / "val.npz").rename(splits / name / "future.npz")
    cold("fit", "--origin-weather-graphs", str(weather))
    for name in panels:
        (splits / name / "future.npz").rename(splits / name / "val.npz")
        (splits / name / "train.npz").rename(splits / name / "past.npz")
    designs = rc.load(out / "placement_orders.json")
    forecasts = rc.load(out / "forecast_arrays.json")
    history = [forecasts[panels[1]]["warmup"], *forecasts[panels[1]]["origins"]]
    assert len(history) == 7
    assert {o["weather_stop"] for o in history} == {40, 53, 66}
    assert all(o["weather_stop"] <= o["fit_end"] < o["hold_end"] for o in history)
    for rotation in designs[panels[1]]["rotations"]:
        held_groups = set(np.array(rotation["held"]) // 2)
        for order in rotation["orders"].values():
            assert not held_groups.intersection(np.asarray(order) // 2)
    frozen = out / "forecast_arrays.json"
    original = frozen.read_bytes()
    frozen.write_bytes(original + b" ")
    cold("score", reject="SHA-256 mismatch for forecast_arrays.json")
    frozen.write_bytes(original)
    cold("score")
    receipt = out / rc.VALIDATION
    original = receipt.read_bytes()
    receipt.write_bytes(original + b" ")
    cold("aggregate", reject="SHA-256 mismatch for " + rc.VALIDATION)
    receipt.write_bytes(original)
    cold("aggregate")
    cold("restart-check")
    assert rc.load(out / "restart" / "restart_check.json") == {"changed_scientific_fields": 0}
    result = rc.load(out / run.RESULTS)
    assert result == rc.load(out / "restart" / run.RESULTS)
    hydro, power = (result[name] for name in panels)
    assert len(hydro["directed_operators"]) == 4 and not power["directed_operators"]
    assert power["parameters"]["replay_graph_mode"] == "origin_specific_strict"
    for panel in (hydro, power):
        assert panel["matched_rewiring"]["n_seeds"] == 3
        assert {r["covariance_cv"] for r in panel["rotations"] if r["covariance_cv"]} == {
            "joint_cv", "P2_phys_only_cv", "P2_std_only_cv", "MI_indep_phys_cv", "MI_indep_std_cv"}
        assert {r["placement"] for r in panel["rotations"] if r["target_aware_upper_bound"]} == {
            "P2_target_phys", "MI_target_sentinel"}
        for row in panel["rotation_summary"]:
            targeted = row["placement"] in {"P2_target_phys", "MI_target_sentinel"}
            assert row["target_aware_upper_bound"] is targeted
        assert len(panel["alpha_sweep"]) == 3 * 6 * 5
        assert len(panel["random_repeated"]) == 3 * 6
        assert len(panel["q3"]["layout_selection"]) == 5 * 3 + 3
        assert all(r["queries"] == (12 if r["method"].startswith("fixed_") else 36)
                   for r in panel["q3"]["budget_sufficiency"])
        for row in panel["random_repeated"]:
            actual = [r["rmse"] for r in panel["rotations"] if r["placement"].startswith("random_repeated_")
                      and r["rotation"] == row["rotation"] and r["requested_b"] == row["requested_b"]]
            assert len(actual) == row["n_random_seeds"] == 10
            assert row["rmse"] == pytest.approx(dict(mean=np.mean(actual), std=np.std(actual),
                                                     min=min(actual), max=max(actual)))
    assert all(row["reverse_export_cells"] > 0 for row in power["alpha_sweep"])
    for row in hydro["alpha_sweep"]:
        assert row["specific_discharge_rmse_mm_day"] == pytest.approx(.5 * row["rmse"])
        assert 0 < row["mean_area_percentile"] <= 1 and row["area_priority_spearman"] is None
        held = designs[panels[0]]["rotations"][row["rotation"]]["held"]
        threshold = np.nanpercentile(flow[:80, held], 95, axis=0)
        assert row["flood_cells"] == (flow[80:, held] >= threshold).sum()
