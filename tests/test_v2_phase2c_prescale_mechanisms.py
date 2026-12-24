"""Offline mechanism checks on synthetic folds, rolling origins and retained-only inputs."""
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
import torch
from scipy import sparse

from scripts.v2 import acquire_stage3a_hydrology as hydro
from scripts.v2 import materialize_phase2b_canaries as materialize
from scripts.v2 import run_phase2c_l0_controls as l0
from scripts.v2 import run_phase2c_prescale_diagnostics as runner
from sensingcompress.v2 import decoders, phase2a as a, phase2b, phase2c_controls as c, placement as pl
from sensingcompress.v2 import prior_forecast as pf, receipts, representation as spectral, transformer_d4 as d4


def test_standardized_cv_equal_sites_floor_and_change_of_units():
    hold = np.array([[-4., 0., -1.], [0., 2., np.nan]])
    cov = np.eye(3)
    cov[0, 1] = cov[1, 0] = .5
    for sd in (np.array([1., 2., 3.]), np.array([1., 20., .3])):
        fold = pl._CVFold(np.vstack([np.eye(3), -np.eye(3)]), hold, np.isfinite(hold),
                          sd, np.eye(3), [0], sd * [4, 1, 1], True, eval_targets=[1, 2])
        args = cov, np.array([0]), [1]
        # The floor changes the first prediction from -2 to -1. Site losses are 5/2 and 1.
        physical = (5 * sd[1]**2 + sd[2]**2) / 3
        assert fold.losses(*args) == fold.losses(*args, standardized=False)
        assert fold.losses(*args) == pytest.approx((physical, physical))
        assert fold.losses(*args, standardized=True) == pytest.approx((1.75, 1.75))
        best, rows = pl.select_standardized_p2_cv([fold], pl.CV_GRID[0], [1])
        assert best == pl.CV_GRID[0]
        # The fixed LW decoder gives zero conditional means on these orthogonal columns.
        assert all(row["P2_std_true_std_mse"] == pytest.approx(1.5) for row in rows)


def test_recency_all_origins_and_delete_one_refits_regime(monkeypatch):
    monkeypatch.setattr(a, "THRESHOLDS", (.2, .4, .6))
    budgets, baseline = [1, 3], np.array([.16, .08])
    raw = {"MI": {p: baseline for p in c.PREDICTORS}}
    origins = []
    for activity, ratio in [(1, [6, 4]), (5, [3, 2]), (3, [2, 1]), (2, [1, 1]), (4, [1, 1])]:
        origins.append(dict(raw=raw, budgets=budgets, cells=20, activity=activity,
                            actual={"MI": baseline * ratio},
                            log_ratio={"MI": {p: np.log(ratio) for p in c.PREDICTORS}}))
    origins.insert(3, dict(cells=0, raw=raw, actual=None))
    forecast = c._forecast_policies(origins, raw, budgets, 1., 5., capacity=10)
    upper = {p["method"]: p["upper"]["MI"] for p in forecast["policies"] if p["predictor"] == pf.GRAPH}
    np.testing.assert_allclose(upper["latest_three_max"], [.32, .08])
    np.testing.assert_allclose(upper["all_six_max"], [.96, .32])
    np.testing.assert_allclose(upper["option_b_regime_envelope"], [.48, .16])
    truth = {"MI": [.45, .18]}
    rows = c.score_q3_three_endpoints(forecast, truth)["budget_sufficiency"]
    scores = {r["method"]: r for r in rows if r["predictor"] == pf.GRAPH}
    assert scores["latest_three_max"]["false_feasible"] == 1
    assert scores["all_six_max"]["false_abstain"] == 1
    assert scores["option_b_regime_envelope"]["false_feasible"] == 0
    result = c.delete_one_block_sensitivity(forecast, truth, predictor=pf.GRAPH)
    # Dropping origin 1 moves activity 3 into the upper stratum. A frozen split gives two errors.
    assert [r["dropped_origin"] for r in result["blocks"]] == [0, 1, 2, 4, 5]
    for row in result["blocks"]:
        assert (row["ff"], row["declarations"], row["fa"], row["achievable"]) == (
            int(row["dropped_origin"] == 1), 3, 0, 3)
    assert result["max_delete_one_ff"] == 1


def test_envelopes_match_achieved_budgets_before_recency_and_delete_one(monkeypatch):
    monkeypatch.setattr(a, "THRESHOLDS", (5.,))
    sizes = [1, 3, 7]
    raw = {"MI": {p: np.ones(3) for p in c.PREDICTORS}}

    def origin(i, budgets, ratios):
        return dict(origin_id=i, budgets=budgets, cells=10, activity=1.,
                    raw={"MI": {p: np.ones(len(budgets)) for p in c.PREDICTORS}},
                    actual={"MI": ratios}, log_ratio={"MI": {p: np.log(ratios) for p in c.PREDICTORS}})

    # A capped duplicate carries a deliberately conspicuous residual. Origin 13 achieves
    # seven at another position. The largest seven-sensor residual predates the last three origins.
    origins = [origin(10, sizes, [8, 9, 4]), dict(origin_id=11, cells=0),
               origin(12, [1, 3, 3], [8, 7, 700]), origin(13, [1, 7], [8, 2]),
               origin(14, [1, 3, 3], [8, 7, 700]), origin(15, [1, 3, 3], [8, 7, 700])]
    forecast = c._forecast_policies(origins, raw, sizes, 1., 1.)
    assert forecast["budget_alignment"][-1] == dict(
        effective_b=7, matched_count=2, missing_count=3, matched_origins=[10, 13],
        missing_origins=[12, 14, 15])
    policies = {r["method"]: r for r in forecast["policies"] if r["predictor"] == pf.GRAPH}
    for method in ("latest_three_max", "all_six_max", "option_b_regime_envelope"):
        np.testing.assert_allclose(policies[method]["upper"]["MI"],
                                   [8, 7 if method == "latest_three_max" else 9, 4])
        assert policies[method]["decisions"][0]["effective_b"] == 7
    chosen = forecast["calibration"][pf.GRAPH]["latest_three_max"]["MI"]["by_budget"]
    assert [row["origins"] for row in chosen] == [[13, 14, 15], [12, 14, 15], [10, 13]]
    truth = {"MI": [8, 7, 4]}
    deletion = c.delete_one_block_sensitivity(forecast, truth, pf.GRAPH)
    assert [r["dropped_origin"] for r in deletion["blocks"]] == [10, 12, 13, 14, 15]
    assert all(r["declarations"] == 1 and r["ff"] == 0 for r in deletion["blocks"])
    assert deletion["blocks"][0]["by_budget"][-1]["origins"] == [13]

    capped = [origins[i] for i in (2, 4, 5)]
    single = c._forecast_policies([origins[0], *capped], raw, sizes, 1., 1.)
    result = c.delete_one_block_sensitivity(single, truth, pf.GRAPH)
    assert result["blocks"][0]["status"] == "unestimable_unmatched_achieved_budget"
    assert result["blocks"][0]["ff"] is None and result["max_delete_one_ff"] == 0
    missing = c._forecast_policies(capped, raw, sizes, 1., 1.)
    assert missing["status"] == "unestimable_unmatched_achieved_budget"
    assert missing["budget_alignment"][-1]["matched_count"] == 0
    assert missing["budget_alignment"][-1]["missing_origins"] == [12, 14, 15]


def test_recency_counters_distinguish_actions_despite_equal_aggregate_errors(monkeypatch):
    monkeypatch.setattr(a, "THRESHOLDS", (.5,))
    sizes = [1, 3, 3]

    def policy(method, first):
        point = {"P2_phys": [first, .2, .2], "MI": [.6, .5, .5]}
        return c._policy(method, pf.GRAPH, sizes, 1., point, point)

    truth = {"P2_phys": [.1]*3, "MI": [.1]*3}
    policies = [policy("option_b_regime_envelope", .4), policy("latest_three_max", .8),
                policy("all_six_max", .4)]
    policies[-1]["decisions"].reverse()
    forecast = dict(budgets=sizes, rms_train=1., raw=truth, policies=policies)
    rows = c.score_q3_three_endpoints(forecast, truth)["budget_sufficiency"]
    assert all((r["declarations"], r["false_feasible"], r["false_abstain"]) == (2, 0, 0)
               for r in rows)
    compared = rows[0]["recency_equivalence"]
    assert compared["latest_three_max"] == dict(
        upper_bound_exact_match_count=3, upper_bound_total=4, max_abs_upper_diff=.4,
        decision_exact_match_count=1, decision_total=2, median_layout_exact_match_count=1,
        median_layout_total=2)
    assert compared["all_six_max"] == dict(
        upper_bound_exact_match_count=4, upper_bound_total=4, max_abs_upper_diff=0.,
        decision_exact_match_count=2, decision_total=2, median_layout_exact_match_count=2,
        median_layout_total=2)


def test_paired_excess_intersects_success_by_layout_and_epsilon(monkeypatch):
    monkeypatch.setattr(a, "THRESHOLDS", (.2, .4, .6))
    sizes = [1, 3, 7]
    truth = {"P2_phys": [.50, .35, .16], "MI": [.38, .18, .52]}

    def policy(method, p2, mi):
        bound = {"P2_phys": p2, "MI": mi}
        return c._policy(method, pf.GRAPH, sizes, 1., bound, bound)

    policies = [policy("option_a_partial_pool", [.66, .53, .31], [.23, .18, .91]),
                policy("pooled_legacy", [.18]*3, [.8]*3),
                policy("option_b_regime_envelope", [.48, .36, .18], [.17, .47, .55])]
    policies[0]["decisions"].reverse()
    forecast = dict(budgets=sizes, rms_train=1., capacity=10, raw=truth, policies=policies)
    rows = c.score_q3_three_endpoints(forecast, truth)["budget_sufficiency"]
    b = next(r for r in rows if r["method"] == "option_b_regime_envelope")
    # At .2, B serves P2 alone and falsely declares MI. Shared differences are -4, -2, 0, 0.
    paired = b["paired_excess_vs_option_a"]
    assert (paired["n_shared_successes"], paired["newly_served_by_b"], paired["lost_vs_a"]) == (4, 1, 1)
    assert paired["mean_paired_excess"] == -1.5
    assert paired["paired_excess_pct_of_capacity"] == pytest.approx(-15.)
    pooled = b["paired_excess_vs_pooled"]
    assert (pooled["n_shared_successes"], pooled["newly_served_by_b"], pooled["lost_vs_a"]) == (1, 4, 0)
    assert pooled["mean_paired_excess"] == 0


@pytest.fixture
def river():
    rng = np.random.default_rng(4)
    w = sparse.diags(np.linspace(.2, 1., 11), 1, shape=(12, 12), format="csr")
    y = (rng.normal(size=(80, 4)) @ rng.normal(size=(4, 12)) +
         .2 * rng.normal(size=(80, 12))) * np.geomspace(1, 2., 12)
    train = SimpleNamespace(y=y[:60], mask=np.isfinite(y[:60]), W_phys=w + w.T,
                            W_phys_directed=w, nonnegative=False)
    val = SimpleNamespace(y=y[60:], mask=np.isfinite(y[60:]))
    val.mask[::3, 10] = False
    rotation = dict(held=np.array([10, 11]), budgets=[pl.budget_record(4, 10)])
    return train, a._prefix(train, 60), val, rotation


def test_q3_rolling_calibration_retains_both_p2_placements(river):
    train, _, _, rotation = river
    selection = dict(weights=np.full(5, .2), placement_covariance=pl.CV_GRID[2],
                     decoder_covariance=pl.CV_GRID[2])
    layouts = ("P2_phys", "P2_std")
    forecast = c.calibrate_q3_decision_aware(train, [30, 40, 50, 60], selection, np.arange(10),
                                             rotation["held"], [1, 3, 7], layouts=layouts)
    assert tuple(forecast["raw"]) == layouts
    assert all(tuple(row["actual"]) == layouts for row in forecast["origins"])
    for policy in forecast["policies"]:
        if policy["method"] in ("option_a_partial_pool", "option_b_regime_envelope"):
            assert {call["placement"] for call in policy["decisions"]} == set(layouts)
            assert set(policy["chosen_layouts"]) <= set(layouts)


def test_capped_three_sensor_error_cannot_change_seven_sensor_replay(river, monkeypatch):
    train, _, _, rotation = river
    selection = dict(weights=np.full(5, .2), placement_covariance=pl.CV_GRID[2],
                     decoder_covariance=pl.CV_GRID[2])
    refit, service = a._refit, a._service

    def capped_fit(train, stop, selection):
        fit = refit(train, stop, selection)
        if stop == 40:
            fit.support[3:10] = False
        return fit

    def perturb(fit, y, mask, held, sites):
        score = service(fit, y, mask, held, sites)
        if len(sites) == 3 and np.shares_memory(y, train.y[40:50]):
            score["sse"] *= 100
            score["rmse"] *= 10
        return score

    def forecast():
        return c.calibrate_q3_decision_aware(train, [30, 40, 50, 60], selection, np.arange(10),
                                             rotation["held"], [1, 3, 7], layouts=("P2_phys",))

    monkeypatch.setattr(a, "_refit", capped_fit)
    original = forecast()
    monkeypatch.setattr(a, "_service", perturb)
    changed = forecast()
    assert [o["budgets"] for o in original["origins"]] == [[1, 3, 3], [1, 3, 7]]
    name = "P2_phys"
    first, last = original["origins"]
    assert changed["raw"][name][pf.REPLAY][1] > original["raw"][name][pf.REPLAY][1]
    warm = original["warmup"]["actual"][name]
    assert last["raw"][name][pf.REPLAY][-1] == warm[-1]
    expected = np.sqrt((warm[-1]**2 + last["actual"][name][-1]**2) / 2)
    assert original["raw"][name][pf.REPLAY][-1] == pytest.approx(expected)
    expected_three = np.sqrt((warm[1]**2 + first["actual"][name][1]**2 + last["actual"][name][1]**2) / 3)
    assert original["raw"][name][pf.REPLAY][1] == pytest.approx(expected_three)

    def seven(f):
        bounds = {p["predictor"]: p["upper"][name][-1] for p in f["policies"]
                  if p["method"] == "option_b_regime_envelope"}
        return np.array([f["raw"][name][pf.REPLAY][-1], bounds[pf.REPLAY], bounds[pf.MASKED]])

    assert seven(original).tobytes() == seven(changed).tobytes()


def test_newly_attainable_count_waits_for_a_replay_observation(river, tmp_path):
    train, _, _, rotation = river
    train.mask[:20, 3:10] = False  # Only three candidates during warmup, then all ten.
    selection = dict(weights=np.full(5, .2), placement_covariance=pl.CV_GRID[2],
                     decoder_covariance=pl.CV_GRID[2])
    f = c.calibrate_q3_decision_aware(train, [30, 40, 50, 60], selection, np.arange(10),
                                      rotation["held"], [1, 3, 7], layouts=("MI",))
    assert f["warmup"]["budgets"] == [1, 3, 3]
    first, last = f["origins"]
    assert first["unmatched_replay_budgets"] == [7]
    assert last["raw"]["MI"][pf.REPLAY][-1] == first["actual"]["MI"][-1]
    assert f["budget_alignment"][-1]["matched_origins"] == [0, 1]
    assert f["calibration"][pf.REPLAY]["budget_alignment"][-1]["matched_origins"] == [1]
    assert f["calibration"][pf.REPLAY]["partial_pool_layout"]["MI"]["n"] == 5
    receipts.write(tmp_path / "forecast.json", f)
    saved = receipts.load(tmp_path / "forecast.json")
    assert saved["origins"][0]["log_ratio"]["MI"][pf.REPLAY][-1] is None
    deleted = c.delete_one_block_sensitivity(saved, {"MI": [2, 1, 1]}, pf.REPLAY)
    assert deleted["blocks"][1]["status"] == "unestimable_unmatched_achieved_budget"


def test_phase2a_replay_keeps_available_sizes_if_final_capacity_increases(river, tmp_path):
    train, _, val, rotation = river
    train.mask[:33, 3:10] = False  # Capacity rises from three to ten only at the final fit.
    pool, held, requested = np.arange(10), rotation["held"], [1, 3, 7]
    selection = dict(weights=np.full(5, .2), placement_covariance=pl.CV_GRID[2],
                     decoder_covariance=pl.CV_GRID[2])
    history, records, kappa = a._calibrate(train, [30, 40, 50, 60], selection, pool, held, requested, [])
    fit = a._refit(train, 60, selection)
    fit.decoder = fit.cov.std
    final = a._rank(fit, pool, requested)
    forecast = a._forecast(fit, train.mask, held, final, history, records, kappa)
    receipts.write(tmp_path / "forecast.json", forecast)
    saved = receipts.load(tmp_path / "forecast.json")
    assert saved["raw"]["MI"][pf.REPLAY][-1] is None
    assert [r["effective_b"] for r in saved["calibrated_layouts"] if r["predictor"] == pf.REPLAY] == [1, 3]
    actual = {name: a._curve(fit, val.y, val.mask, held, order, requested)
              for name, order in final["orders"].items()}
    scores = a._score_forecast(saved, final, actual)
    replay = [r for r in scores["raw_point_forecasts"] if r["predictor"] == pf.REPLAY]
    assert len(replay) == len(a.LAYOUTS)
    for row in replay:
        expected = np.mean(np.abs(row["actual"][:2] - row["forecast"][:2]))
        assert row["width_weighted_mae"] == pytest.approx(expected)


def test_crossed_river_operators_independently_reproduce_both_contrasts(river):
    train, fit, val, rotation = river
    result = c.crossed_directed_factorial(train, fit, val, [rotation])
    cells = {(r["placement_op"], r["decoder_op"]): r["rmse"] for r in result["cells"]
             if r["placement"] == "P2_phys"}
    ops = c.directed_operator_laplacians(train.W_phys_directed, train.W_phys)
    ops["distance_weighted_directed"] = ops.pop("travel_time_weighted_directed")
    params = dict(fusion="covariance", weight=.25, beta=.01)
    matrices = {name: pl.fit_covariance(fit.z, lap, params).std for name, lap in ops.items()}
    matrices["graph_free"] = pl.ledoit_wolf(fit.z)[1]
    assert all((name, name) in cells for name in matrices)
    for (placement, decoder), rmse in cells.items():
        order = pl.a_optimal(matrices[placement], np.arange(10), max_budget=4, target_weights=fit.target_var)
        fit.decoder = matrices[decoder]
        score = a._service(fit, val.y, val.mask, rotation["held"], order)
        assert rmse == pytest.approx(score["rmse"])
    contrasts = {(r["axis"], r["fixed_op"]): r["delta_rmse"] for r in result["contrasts"]
                 if r["placement"] == "P2_phys"}
    sym, fwd = "symmetric", "forward_directed"
    for fixed in (sym, fwd):
        assert contrasts["placement", fixed] == pytest.approx(cells[fwd, fixed] - cells[sym, fixed])
        assert contrasts["decoder", fixed] == pytest.approx(cells[fixed, fwd] - cells[fixed, sym])
        assert contrasts["placement", fixed] != 0 and contrasts["decoder", fixed] != 0


@pytest.mark.parametrize("routing", [None, sparse.csr_matrix((12, 12))], ids=["absent", "empty"])
def test_hydrology_without_routing_skips_directed_experiments(river, routing, monkeypatch):
    train, fit, val, rotation = river
    train.domain, train.unit = "hydrology", "m^3/s"
    train.site_ids, train.coords = np.arange(12), None
    train.W_phys, train.W_phys_directed = sparse.csr_matrix((12, 12)), routing
    train.metadata = dict(drainage_area_km2=[None] * 12)
    monkeypatch.setattr(spectral, "directed_routing_laplacian",
                        lambda *_: pytest.fail("No flow direction to model"))
    status = "unavailable_no_routing"
    assert c.crossed_directed_factorial(train, fit, val, [rotation]) == dict(directed_controls_status=status)
    trial = c.fit_prescale_mechanisms(train)
    result = c.score_prescale_mechanisms(trial, val)
    assert trial.directed is None and "crossed_directed_factorial" not in result
    assert result["directed_controls_status"] == status
    assert result["physical_topology_status"] == trial.params["physical_topology_status"] == status
    assert result["K_phys_only"] is None
    assert result["matched_rewiring"] == dict(status=status, n_edges=0, K_phys_only=None)
    params, design, forecast, state = c.fit_panel(train, n_random_seeds=1)
    scores = c.score_panel(state, val, design, forecast, n_rewire_seeds=1)
    assert params["directed_controls_status"] == scores["directed_controls_status"] == status
    assert not scores["directed_operators"]
    assert all(not r["directed_orders"] and "top_area" not in r["orders"] for r in design["rotations"])
    assert scores["rotations"] and result["legacy_curves"]


def test_hubeau_twelve_gauges_without_routing_have_no_physical_control(tmp_path, monkeypatch):
    sites = {f"Q{i:03}": dict(lat=47. + .1 * i, lon=2.) for i in range(12)}
    days = pd.date_range(hydro.EU[0], hydro.EU[2]).strftime("%Y-%m-%d")
    rng = np.random.default_rng(14)
    rows = ((site, day, rng.lognormal(), []) for site in sites for day in days)
    monkeypatch.setattr(hydro, "_inventory", lambda *_: sites)
    monkeypatch.setattr(hydro, "_daily", lambda *_: rows)
    manifest = hydro.acquire(SimpleNamespace(source="hubeau", data_root=tmp_path, splits_root=tmp_path,
                                             max_sites=12, resume=False))
    panel = manifest["panel"]
    train = runner._training(panel, tmp_path)
    assert train.W_phys.shape == (12, 12) and train.W_phys.nnz == train.W_phys_directed.nnz == 0
    params, design, forecast, state = c.fit_panel(train, n_random_seeds=1)
    scores = c.score_panel(state, runner._validation(panel, tmp_path), design, forecast)
    status = "unavailable_no_routing"
    assert params["directed_controls_status"] == scores["directed_controls_status"] == status
    assert not scores["directed_operators"]
    assert scores["rotations"] and all(row["placement"] != "top_area" for row in scores["rotations"])
    for fields in (params, state.basis.metrics, scores):
        assert fields["physical_topology_status"] == status
        assert fields["K_phys_only"] is None
    assert scores["matched_rewiring"] == dict(status=status, n_edges=0, K_phys_only=None)


def test_empty_directed_controls_skip_validation_gram(monkeypatch):
    monkeypatch.setattr(c, "_validation_grams", lambda *_: pytest.fail("Unexpected validation Gram"))
    fit = SimpleNamespace(directed={}, support=np.ones(4, bool))
    assert c.evaluate_directed_operators(fit, None, [], np.ones((5, 4))) == {}


def test_area_placement_requires_two_known_positive_candidate_areas():
    def orders(areas):
        return c.fair_placement_orders(np.eye(6), np.ones(6), np.ones(6, bool), np.arange(6),
                                       np.array([5]), 2, dict(drainage_area_km2=areas))

    assert "top_area" not in orders([None] * 6)
    assert "top_area" not in orders([0, -1, np.nan, np.inf, 0, None])
    assert "top_area" not in orders([0, 3, None, -1, None, 9])  # The other known area is held out.
    np.testing.assert_array_equal(orders([np.inf, 3, None, 7, -1, 9])["top_area"], [3, 1])


def test_permuted_variances_keep_concentration_and_physical_validation_fixed(river):
    train, fit, val, rotation = river
    fit.support[0] = False
    fit.target_var[0] = 0
    fit.decoder = pl.ledoit_wolf(fit.z)[1]
    cov = pl.fit_covariance(fit.z, spectral._laplacian(train.W_phys.toarray()), pl.CV_GRID[2]).std
    sd = fit.sd.copy()
    result = c.variance_weight_permutation_control(fit, val, [rotation], cov, seed=42)
    assert len(result["permutations"]) == 10
    concentration = c.variance_concentration(sd, fit.support)["c_sigma"]
    assert result["c_sigma"] == concentration > 0
    assert all(row["c_sigma"] == concentration for row in result["permutations"])
    by_alpha = {r["alpha"]: r for r in result["comparisons"]}
    assert by_alpha[0.]["permuted_rmse"] == [by_alpha[0.]["real_rmse"]] * 10
    rng = np.random.default_rng(42)
    expected = []
    for i in range(11):
        weights = np.zeros_like(sd)
        weights[1:] = sd[1:]**2 if i == 0 else rng.permutation(sd[1:]**2)
        sites = pl.a_optimal(cov, np.arange(1, 10), max_budget=4, target_weights=weights)
        expected.append(a._service(fit, val.y, val.mask, rotation["held"], sites)["rmse"])
    assert np.ptp(expected) > 0
    assert by_alpha[1.]["real_rmse"] == pytest.approx(expected[0])
    np.testing.assert_allclose(by_alpha[1.]["permuted_rmse"], expected[1:])
    np.testing.assert_array_equal(fit.sd, sd)


def test_physical_only_training_bandwidth_and_rewiring(river):
    train, _, _, _ = river
    w = train.W_phys
    basis = spectral._basis(spectral._laplacian(w.toarray()))
    z = np.vstack([basis[:, 3], -basis[:, 3]])
    assert c.physical_only_bandwidth(z, w) == 4
    diag = c.rewiring_diagnostics(w, n_seeds=3)
    assert 0 < diag["swap_acceptance_rate"] < 1
    assert 0 < diag["edge_turnover_fraction"] <= 1
    assert diag["weighted_strength_shift"] > 0


@pytest.fixture
def retained_series():
    threads = torch.get_num_threads()
    torch.set_num_threads(1)
    y = np.random.default_rng(42).normal(size=(96, 9))
    y[:, 1] = 2 * y[:, 0] - y[:, 7]
    graph = np.zeros((9, 9))
    graph[np.arange(7), np.arange(1, 8)] = 1
    graph += graph.T
    lap = np.diag(graph.sum(1)) - graph
    yield (SimpleNamespace(y=y, mask=np.isfinite(y)), np.zeros(9), np.ones(9), lap,
           np.array([0, 3, 7]), np.array([1, 4, 8]))
    torch.set_num_threads(threads)


def test_signed_head_learns_negative_mass_without_sentinel_or_future_inputs(retained_series):
    train, mu, sd, lap, sites, held = retained_series
    assert d4.D4_EXTENDED_NAMES == d4.D4_ALL_NAMES + ("D4_signed_readout", "D4_matched_random_mask")
    assert d4.D4_OPTION_A_7_NAMES == d4.D4_ALL_NAMES + ("D4_signed_readout",)
    args = mu, sd, lap, sites, d4.SIGNED_READOUT
    state, meta = d4.fit_d4(train.y, train.mask, *args, epochs=6, batch_size=16, lr=.03)
    model = d4.CausalGraphTemporalTransformer(lap, sites, d4.SIGNED_READOUT)
    model.load_state_dict(state["weights"])
    w = model.spatial.detach()
    expected = (len(sites) * w + model.bias).softmax(1) + .25 * (w - w.mean(1, keepdim=True))
    torch.testing.assert_close(model.spatial_weights(), expected)
    mass = (-expected).clamp_min(0).sum(1).mean().item()
    error = (expected.sum(1) - 1).abs().max().item()
    assert mass > 0 and error < 1e-5
    pred, score = d4.score_d4(state, train.y, train.mask, *args, nonnegative=False, sentinels=held)
    selected = (-expected[held]).clamp_min(0).sum(1)
    assert score["sentinel_negative_weight_mass_mean"] == pytest.approx(selected.mean().item())
    assert score["sentinel_negative_weight_mass_max"] == pytest.approx(selected.max().item())
    for row in (meta, score):
        assert row["mean_negative_weight_mass"] == pytest.approx(mass)
        assert row["max_abs_row_sum_error"] == pytest.approx(error)
    y, mask = train.y.copy(), train.mask.copy()
    y[:, held], mask[:, held] = -1e5, False
    changed, _ = d4.score_d4(state, y, mask, *args, nonnegative=False)
    np.testing.assert_array_equal(pred[:, held], changed[:, held])
    y[42:, sites] = 1e5
    changed, _ = d4.score_d4(state, y, mask, *args, nonnegative=False)
    np.testing.assert_array_equal(pred[:42, held], changed[:42, held])
    assert not np.array_equal(pred[42:, held], changed[42:, held])


def test_matched_random_mask_preserves_row_counts_and_sentinel_fallback(retained_series):
    train, mu, sd, lap, sites, held = retained_series
    variants = d4.TOPOLOGY_CONSTRAINED, d4.MATCHED_RANDOM_MASK
    topo, random = [d4.CausalGraphTemporalTransformer(lap, sites, name) for name in variants]
    assert torch.equal(topo.support_mask.sum(1), random.support_mask.sum(1))
    assert not torch.equal(topo.support_mask, random.support_mask)
    again = d4.CausalGraphTemporalTransformer(lap, sites, variants[1])
    assert torch.equal(again.support_mask, random.support_mask)
    for model in (topo, random):
        assert model.support_mask[held].sum(1).tolist() == [2, 1, 3]
        assert model.fallback_mask.nonzero().flatten().tolist() == [8]
        assert (model.spatial_weights()[~model.support_mask] == 0).all()
    fits = d4.fit_d4_suite(train, mu, sd, lap, sites, [3], variants=variants, seeds=(42,), epochs=1)
    train.mask[::3, held[0]] = False
    train.mask[::4, held[2]] = False
    scores = d4.score_d4_suite(fits, train, mu, sd, lap, sites, held, nonnegative=False)
    assert len(scores["per_seed"]) == 2
    for fit, row in zip(fits, scores["per_seed"], strict=True):
        assert row["sentinel_constrained_fraction"] == pytest.approx(2 / 3)
        assert row["sentinel_mean_allowed_sites"] == 2
        assert row["sentinel_fallback_count"] == 1
        pred, _ = d4.score_d4(fit["state"], train.y, train.mask, mu, sd, lap, sites,
                              row["model"], nonnegative=False)
        for kind, subset in (("constrained", held[:2]), ("fallback", held[2:])):
            err = (pred - train.y)[:, subset][train.mask[:, subset]]
            assert row[f"{kind}_only_n_cells"] == err.size
            assert row[f"{kind}_only_rmse"] == pytest.approx(np.sqrt(np.mean(err**2)))


def test_naturally_full_support_is_neither_constrained_nor_fallback(retained_series):
    train, mu, sd, lap, sites, held = retained_series
    # At four hops, site 4 reaches all three retained nodes without fallback.
    fits = d4.fit_d4_suite(train, mu, sd, lap, sites, [3], variants=(d4.TOPOLOGY_CONSTRAINED,),
                           seeds=(42,), k_hops=4, epochs=1)
    row, = d4.score_d4_suite(fits, train, mu, sd, lap, sites, held[1:2])["per_seed"]
    assert row["sentinel_constrained_count"] == row["sentinel_fallback_count"] == 0
    assert row["constrained_only_rmse"] is row["fallback_only_rmse"] is None


@pytest.fixture
def prescale_splits(tmp_path):
    """Materialize synthetic training and validation NPZs only."""
    splits, out = tmp_path / "splits", tmp_path / "results"
    dates = pd.date_range("2020-01-01", periods=96, freq="h")
    args = SimpleNamespace(splits_root=splits, min_train_coverage=.7)
    for panel in (*runner.MECHANISTIC, runner.FEEDER[1]):
        power = panel.startswith("feederbw_")
        n = 84 if power else 15
        w = sparse.diags(np.linspace(.1, 1., n - 1), 1, shape=(n, n), format="csr")
        y = np.random.default_rng(286).normal(size=(96, n)) * np.linspace(.2, 5., n)
        nonnegative = panel != runner.FEEDER[0]
        if nonnegative:
            y = np.abs(y)
        y[80::4, ::2] = np.nan
        meta = dict(voltage_group_ids=np.repeat(np.arange(3), 28).tolist()) if power else {}
        materialize._write_panel(
            args, panel, np.arange(n), w, dates[:80], dates[80:], y[:80], y[80:], meta,
            domain="power" if power else "hydrology", unit="kW" if power else "m^3/s",
            nonnegative=nonnegative, n_test_locked=-1)
    edges = [(i, i + 1, 1.) for i in range(83)]
    receipts.write(splits / "origin_weather_graphs.json", {"20": {"edges": edges}})
    return splits, out


def _write_power_split(root, panel, info, river):
    train, _, val, _ = river
    args = SimpleNamespace(splits_root=root, min_train_coverage=.7)
    dates = pd.date_range("2020-01-01", periods=80, freq="h")
    materialize._write_panel(args, panel, np.arange(12), train.W_phys, dates[:60], dates[60:],
                             train.y, val.y, dict(info, panel_id=panel), domain="power",
                             unit="pu", nonnegative=False, n_test_locked=-1)
    return {f"{panel}/{f.name}": receipts.digest(f) for f in (root / panel).glob("*.npz")}


@pytest.fixture
def simbench_splits(tmp_path, river):
    panels = {f"simbench_L{i}": dict(dataset="simbench", level=f"L{i}") for i in range(3)}
    hashes = {}
    for panel, info in panels.items():
        hashes.update(_write_power_split(tmp_path, panel, info, river))
    manifest = tmp_path / "stage3a_hpc_manifest.json"
    receipts.write(manifest, dict(panels=panels, sha256=hashes))
    return manifest


def test_stage3a_mixed_manifest_requires_selection_and_l2_opt_in(simbench_splits):
    manifest = simbench_splits
    common = ["--splits-root", str(manifest.parent), "--manifest-path", str(manifest),
              "--n-random-seeds", "1", "--n-rewire-seeds", "1"]
    args = [*common, "--out-dir", str(manifest.parent / "controls")]
    with pytest.raises(ValueError, match="--panels"):
        l0.main(args)
    with pytest.raises(ValueError, match="--allow-l2"):
        l0.main([*args, "--panels", "simbench_L2"])
    scores = l0.main([*args, "--panels", "simbench_L1"])
    assert list(scores) == ["simbench_L1"] and scores["simbench_L1"]["rotations"]
    with pytest.raises(ValueError, match="--panels"):
        l0.main([*args, "--stage", "score"])


def test_l2_in_training_metadata_requires_new_opt_in_at_scoring(tmp_path, river):
    hashes = _write_power_split(tmp_path, "voltage", dict(level="L2"), river)
    manifest = tmp_path / "manifest.json"
    receipts.write(manifest, dict(sha256=hashes))
    args = ["--panels", "voltage", "--splits-root", str(tmp_path), "--manifest-path", str(manifest),
            "--out-dir", str(tmp_path / "controls"), "--n-random-seeds", "1"]
    with pytest.raises(ValueError, match="--allow-l2"):
        l0.main([*args, "--stage", "fit"])
    l0.main([*args, "--stage", "fit", "--allow-l2"])
    with pytest.raises(ValueError, match="--allow-l2"):
        l0.main([*args, "--stage", "score"])


def test_panel_level_in_manifest_metadata_also_blocks_implicit_scoring(tmp_path):
    manifest = tmp_path / "mixed.json"
    panels = {"pilot": {"level": "L1"}, "target": {"level": "L2"}, "tamu_voltage_N10000": {}}
    receipts.write(manifest, dict(panels=panels, sha256={f"{p}/train.npz": None for p in panels}))
    with pytest.raises(ValueError, match="--panels"):
        l0._select_panels(manifest, None)
    for panel in ("target", "tamu_voltage_N10000"):
        with pytest.raises(ValueError, match="--allow-l2"):
            l0._select_panels(manifest, [panel])


def test_stage3a_power_mechanisms_use_physical_graph_without_weather(simbench_splits):
    root = simbench_splits.parent
    out = root / "mechanisms"
    runner.main(["--mode", "mechanistic", "--panels", "simbench_L1",
                 "--splits-root", str(root), "--out-dir", str(out)])
    scores = receipts.load(out / "mechanistic_simbench_L1.json")
    assert scores["panel"] == "simbench_L1" and scores["canonical_curves"]
    train = runner._training("simbench_L1", root)
    train.metadata = dict(source="Netze BW, Zenodo 17831177")
    with pytest.raises(ValueError, match="FeederBW"):
        c.fit_prescale_mechanisms(train)


def test_usgs_embedded_approved_mask_takes_priority_over_separate_flags(tmp_path):
    panel = "usgs_L1"
    folder = tmp_path / panel
    folder.mkdir()
    clean = np.array([[True, False], [False, True]])
    flags = folder / "val_flags.npz"
    np.savez(flags, approved_clean_mask=~clean)
    hashes = {f"{panel}/val_flags.npz": receipts.digest(flags)}
    np.savez(folder / "val.npz", mask_val=np.ones_like(clean), approved_clean_mask=clean)
    np.testing.assert_array_equal(l0._clean_mask(panel, tmp_path, hashes), clean)
    np.savez(folder / "val.npz", mask_val=np.ones_like(clean))
    np.testing.assert_array_equal(l0._clean_mask(panel, tmp_path, hashes), ~clean)


def test_prescale_runner_materialized_splits_and_fit_counts(prescale_splits):
    splits, out = prescale_splits
    common = ["--splits-root", str(splits), "--out-dir", str(out)]
    runner.main(["--mode", "mechanistic", *common])
    for panel in runner.MECHANISTIC:
        scores = receipts.load(out / f"mechanistic_{panel}.json")
        assert scores["realized_backend"] == "dense"
        assert scores["budget_convention"] == scores["q3"]["budget_convention"] == "round5_legacy_ceil_total"
        assert {r["budget_convention"] for r in scores["canonical_curves"]} == {
            "canonical_supported_floor_with_anchors"}
        assert {r["n_candidates"] for r in scores["canonical_curves"]} == {
            56 if panel.startswith("feederbw_") else 13}
        for row in scores["canonical_curves"]:
            grid = runner.canonical_budget_grid(row["n_candidates"])
            assert row["budgets"] == [0, *grid["effective_budgets"]]
            assert len(row["errors"]) == len(row["standardized_errors"]) == len(row["budgets"])
        assert ("crossed_directed_factorial" in scores) == (not panel.startswith("feederbw_"))
        assert {r["placement"] for r in scores["standardized_placement"]} == {
            "P2_std", "P2_std__true_std_cv"}
        assert scores["variance_weight_permutation_control"]["n_perms"] == 10
        assert scores["matched_rewiring"]["at_K_phys_only"]["K"] == scores["matched_rewiring"]["K_phys_only"]
        primary = {r["method"]: r for r in scores["q3"]["budget_sufficiency"]
                   if r["predictor"] == pf.MASKED}
        assert {"latest_three_max", "all_six_max"} <= primary.keys()
        assert len(primary["option_b_regime_envelope"]["delete_one_block_sensitivity"]["blocks"]) == 6
        compared = scores["q3"]["recency_equivalence"][pf.MASKED]
        assert set(compared) == {"latest_three_max", "all_six_max"}
        for comparison in compared.values():
            assert comparison["decision_total"] == len(a.THRESHOLDS) * len(a.LAYOUTS)
            assert comparison["median_layout_total"] == len(scores["q3"]["budget_alignment"])
            assert comparison["upper_bound_total"] == comparison["median_layout_total"] * len(a.LAYOUTS)
    runner.main(["--mode", "d4-diagnostics", "--device", "cpu", "--epochs", "1", *common])
    feeder = receipts.load(out / "d4_feederbw.json")
    assert feeder["budget_convention"] == "round5_legacy_ceil_total"
    assert feeder["n_fits"] == 12 and len(feeder["sentinels"]) == 28 and feeder["budget"] == 17
    assert not set(feeder["retained"]).intersection(feeder["sentinels"])
    for panel in runner.FEEDER:
        rows = feeder["panels"][panel]["per_seed"]
        assert {(r["model"], r["seed"]) for r in rows} == {
            (model, seed) for model in ("D4_full", d4.SIGNED_READOUT) for seed in runner.SEEDS}
    lamah = receipts.load(out / "d4_lamah.json")
    assert lamah["budget_convention"] == "round5_legacy_ceil_total"
    assert lamah["n_fits"] == 15
    assert all("sentinel_fallback_count" in r for r in lamah["panels"][runner.LAMAH]["per_seed"])


def test_canonical_curves_follow_supplied_grid_past_legacy_maximum(monkeypatch):
    from sensingcompress.v2 import scaling_protocol as sp

    rng = np.random.default_rng(768)
    y = rng.normal(size=(96, 24))
    graph = sparse.diags([1., 1.], [-1, 1], shape=(24, 24), format="csr")
    train = SimpleNamespace(y=y[:80], mask=np.isfinite(y[:80]), W_phys=graph, coords=None,
                            site_ids=np.arange(24), metadata={}, domain="synthetic",
                            nonnegative=False, unit="count")
    val = SimpleNamespace(y=y[80:], mask=np.isfinite(y[80:]))
    pool, held = c.selection_cohort(train, None)[1][0]
    train.y[:, pool[0]] = 0.  # 24 nominal, 23 supported, 20 eligible after the sentinel draw.
    monkeypatch.setattr(runner, "_training", lambda *_: train)
    monkeypatch.setattr(runner, "_validation", lambda *_: val)
    # Exercise a caller-supplied grid independent of the default operational cap.
    monkeypatch.setattr(runner, "canonical_budget_grid",
                        lambda n: dict(effective_budgets=[2, 8, n], zero_anchor=0, max_budget_cap=n))
    result = runner.mechanistic("synthetic", None)
    cv_scores = result["parameters"]["standardized_cv_scores"]
    assert cv_scores and all(len(r["fold_mse"]) == 2 for r in cv_scores)
    legacy = result["legacy_curves"][0]
    assert legacy["budget_convention"] == "round5_legacy_ceil_total"
    assert legacy["effective_budgets"] == [2, 3, 5, 8, 12, 17]
    row = result["canonical_curves"][0]
    assert row["budget_convention"] == "canonical_supported_floor_with_anchors"
    assert (row["n_nominal"], row["n_supported"], row["n_candidates"]) == (24, 23, 20)
    assert row["effective_budgets"] == [2, 8, 20]
    assert row["budgets"] == [0, *row["effective_budgets"]]
    assert row["errors"][1] == legacy["errors"][0]
    fit = a._prefix(train, 80)
    expected = np.sqrt(np.mean((val.y[:, held] - fit.mu[held])**2))
    assert row["errors"][0] == pytest.approx(expected)
    # At 20 every supported non-sentinel must contribute, even though the old cap was 17.
    selection = a.select_models(train, pool, result["parameters"]["selection_stops"])
    fit = c._final_fit(train, selection)
    score = a._service(fit, val.y, val.mask, held, pool[1:])
    assert row["errors"][-1] == pytest.approx(score["rmse"], rel=0, abs=1e-12)
    assert sp._observation(dict(row, eps_ratio=0.), "first_hit")["hit_index"] is None


def test_dual_canonical_curves_use_frozen_scales_and_observed_sentinel_cells():
    rng = np.random.default_rng(782)
    y = rng.normal(size=(96, 24)) * np.geomspace(.1, 10., 24)
    graph = sparse.diags([1., 1.], [-1, 1], shape=(24, 24), format="csr")
    train = SimpleNamespace(y=y[:80], mask=np.isfinite(y[:80]), W_phys=graph, coords=None,
                            site_ids=np.arange(24), metadata={}, domain="synthetic",
                            nonnegative=False, unit="count")
    val = SimpleNamespace(y=y[80:], mask=np.isfinite(y[80:]))
    _, held = c.selection_cohort(train, None)[1][0]
    # Two different observations in one block contribute to physical loss only.
    train.mask[:-2, held[0]] = False
    train.y[-2:, held[0]] = [-100., 100.]
    train.mask[::3, held[1]] = False
    val.mask[::2, held[1]] = False
    trial = c.fit_prescale_mechanisms(train, scaling_grid=runner.canonical_budget_grid)
    result = c.score_prescale_mechanisms(trial, val)
    fit = trial.fit
    assert fit.support[held].tolist() == [False, True, True]

    def expected(window, pred):
        valid = window.mask[:, held]
        sq = (window.y[:, held] - pred)**2
        sites = [sq[valid[:, j], j].mean() / fit.sd[held[j]]**2 for j in (1, 2)]
        return np.sqrt(sq[valid].mean()), np.sqrt(np.mean(sites))

    baseline, scaled = expected(train, fit.mu[held])
    rows = {row["placement"]: row for row in result["canonical_curves"] if row["rotation"] == 0}
    assert {"P2_phys", "P2_std", "P2_std__true_std_cv"} <= rows.keys()
    for name, row in rows.items():
        assert row["unsupported_targets"] == 1
        assert row["standardized_sites"] == row["standardized_baseline_sites"] == 2
        assert row["baseline_scale"] == pytest.approx(baseline)
        assert row["standardized_baseline_scale"] == pytest.approx(scaled)
        assert row["physical_errors"] == row["errors"]
        order = trial.rotations[0]["orders"][name]
        for b, physical, standard in zip(row["budgets"], row["errors"], row["standardized_errors"],
                                         strict=True):
            pred = phase2b._predict(fit, val.y, val.mask, held, order[:b])
            assert (physical, standard) == pytest.approx(expected(val, pred), abs=1e-12)


def test_grouped_canary_shared_prefixes_baselines_and_seed_receipts(prescale_splits):
    splits, out = prescale_splits
    runner.main(["--mode", "grouped-d4-canary", "--device", "cpu", "--epochs", "1",
                 "--seeds", "1", "--splits-root", str(splits), "--out-dir", str(out),
                 "--sparse-layers"])
    for name, panels, budgets in (("feederbw", runner.FEEDER, [17, 42]), ("lamah", (runner.LAMAH,), [3, 8])):
        group = receipts.load(out / f"grouped_d4_canary_{name}.json")
        assert group["realized_backend"] == "sparse_csr"
        assert group["budgets"] == budgets and group["budget_fracs"] == [.2, .5]
        assert group["variants"] == list(d4.D4_OPTION_A_7_NAMES)
        assert group["n_fits"] == 14 * len(panels) and group["seeds"] == [runner.SEEDS[0]]
        held = group["sentinels"]
        assert len(held) == (28 if name == "feederbw" else 2)
        assert not set(held).intersection(group["retained"])
        for panel in panels:
            train, val = runner._training(panel, splits), runner._validation(panel, splits)
            np.testing.assert_array_equal(train.site_ids[held], group["sentinel_ids"])
            scores = group["panels"][panel]
            observed = val.mask[:, held]
            assert {r["n_cells"] for r in scores["per_seed"]} == {observed.sum()}
            assert {(r["model"], r["b"]) for r in scores["per_seed"]} == {
                (model, b) for model in group["variants"] for b in budgets}
            for row in scores["per_seed"]:
                assert row["stop_epoch"] == 1 and row["wall_seconds"] > 0 and row["cuda_peak_mb"] == 0
                if row["model"] == d4.SIGNED_READOUT:
                    assert row["sentinel_negative_weight_mass_max"] >= row["sentinel_negative_weight_mass_mean"]
            fit = a._prefix(train, len(train.y))
            lap = runner.laplacian(train.W_phys, normed=True).toarray()
            cov = pl.fit_covariance(fit.z, lap, group["covariance"]).std
            assert {(r["model"], r["b"]) for r in scores["baselines"]} == {
                (model, b) for model in ("D1_graph_reg_lmmse", decoders.D3_GRAPH) for b in budgets}
            for row in scores["baselines"]:
                layout = group["layouts"][budgets.index(row["b"])]
                sites = layout["retained"]
                np.testing.assert_array_equal(train.site_ids[sites], layout["retained_ids"])
                assert sites == group["retained"][:row["b"]]
                model = decoders.Decoder(row["model"], fit.filled, fit.mu, fit.sd, cov, lap,
                                         train.nonnegative, param=row["params"])
                pred = model.predict(sites, val.y[:, sites], val.mask[:, sites])
                err = (pred[:, held] - val.y[:, held])[observed]
                assert row["n_cells"] == err.size
                assert row["rmse"] == pytest.approx(np.sqrt(np.mean(err**2)), abs=1e-12)


def test_canary_device_pairing_uses_seed_model_and_budget():
    rows = [dict(b=b, model=m, seed=s, rmse=i + .25, stop_epoch=i + 1,
                 constrained_only_rmse=None, fallback_only_rmse=None)
            for i, (b, m, s) in enumerate([(2, "full", 1), (2, "full", 2),
                                            (2, "signed", 1), (3, "full", 1)])]
    other = [dict(r, rmse=r["rmse"] + .1) for r in reversed(rows)]
    paired = runner._cpu_parity(rows, other)
    assert all(r["rmse_difference"] == pytest.approx(-.1) and r["stop_epoch"] == r["cpu_stop_epoch"]
               for r in paired)


def test_sparse_scientific_runner_parity(prescale_splits, monkeypatch):
    splits, root = prescale_splits
    panel = runner.LAMAH
    manifest = splits / "manifest_phase2c_synthetic.json"
    receipts.write(manifest, dict(sha256={f"{panel}/{p.name}": receipts.digest(p)
                                          for p in (splits / panel).glob("*.npz")}))
    train, val = runner._training(panel, splits), runner._validation(panel, splits)

    def run(csr):
        out = root / ("sparse" if csr else "dense")
        flags = ["--sparse-layers"] if csr else []
        scores = l0.main(["--splits-root", str(splits), "--out-dir", str(out),
                          "--n-rewire-seeds", "2", "--n-random-seeds", "2", *flags])[panel]
        backend = "sparse_csr" if csr else "dense"
        assert receipts.load(out / receipts.CONFIG)["realized_backend"] == backend
        assert scores["parameters"]["realized_backend"] == backend
        designs = receipts.load(out / "placement_orders.json")[panel]
        forecasts = receipts.load(out / "forecast_arrays.json")[panel]
        trial = c.fit_prescale_mechanisms(train, scaling_grid=runner.canonical_budget_grid,
                                          sparse_graph_layers=csr)
        assert sparse.isspmatrix_csr(trial.fit.basis.L) == csr
        result = c.score_prescale_mechanisms(trial, val)
        assert result["realized_backend"] == backend
        assert result["parameters"]["spectral"]["K_optw"]["k_resolved"] == trial.fit.basis.metrics["K_optw"]
        return scores, designs, forecasts, trial, result

    dense, designs, forecasts, trial, result = run(False)
    monkeypatch.setattr(spectral, "layers", lambda *_: pytest.fail("Dense layer construction in CSR CV or Q3"))
    monkeypatch.setattr(spectral, "_layer_adjacencies", lambda *_: pytest.fail("Dense final layers"))
    csr, orders, forecast_csr, other, score_csr = run(True)
    assert designs == orders
    for key in ("decoder_covariance", "covariance_choices", "best_single"):
        assert dense["parameters"][key] == csr["parameters"][key]
    for key in ("joint_cv", "true_std_cv", "decoder", "best_single"):
        assert trial.params[key] == other.params[key]
    np.testing.assert_allclose(trial.params["weights"], other.params["weights"], atol=1e-12, rtol=0)
    for r, s in zip(trial.rotations, other.rotations, strict=True):
        for name, order in r["orders"].items():
            np.testing.assert_array_equal(order, s["orders"][name])
    for metric in ("rmse", "equal_site_standardized_rmse"):
        np.testing.assert_allclose([r[metric] for r in dense["rotations"]],
                                   [r[metric] for r in csr["rotations"]], atol=1e-12, rtol=0)
    for r, s in zip(result["canonical_curves"], score_csr["canonical_curves"], strict=True):
        for key in ("errors", "standardized_errors"):
            np.testing.assert_allclose(r[key], s[key], atol=1e-12, rtol=0)
    for left, right in ((forecasts, forecast_csr), (trial.forecast, other.forecast)):
        for p, q in zip(left["policies"], right["policies"], strict=True):
            assert p["chosen_layouts"] == q["chosen_layouts"]
            assert p["decisions"] == q["decisions"]


def test_mi_breaks_equal_gains_by_site_across_dense_and_csr():
    np.testing.assert_array_equal(pl.mi_greedy(np.eye(3), [2, 1, 0]), [0, 1, 2])
    z = np.random.default_rng(5).normal(size=(48, 10)).repeat(2, axis=1)
    graph, weights = sparse.eye(20, format="csr"), np.full(5, .2)
    dense = spectral.combine(spectral.layers(z, graph), weights)
    csr = spectral.combine_sparse(spectral.sparse_layers(z, graph), weights)
    orders = [pl.mi_greedy(pl.fit_covariance(z, lap, pl.CV_GRID[3]).std, np.arange(18), 14)
              for lap in (dense, csr)]
    np.testing.assert_array_equal(*orders)
