"""Synthetic Phase 2C scaling, exposure and temporal isolation tests."""

from hashlib import sha256

import numpy as np
import pytest
from scipy.special import expit
from scipy.stats import norm

from sensingcompress.v2 import exposure_ledger as el
from sensingcompress.v2 import scaling_protocol as sp


def test_historical_exposure_and_conditional_eligibility():
    ledger = el.DEFAULT_EXPOSURE_LEDGER
    epa = ledger["epa_f3_l2_2022_val"]
    assert epa["status"] == "DEV_EXPOSED" and epa["n_nominal"] == 1160
    assert "epa_us_cutoff2021_prospective" in epa["prior_exposure"]
    assert ledger["epa_f3_2023_2024_locked"]["status"] == "SEALED_ELIGIBLE"
    assert ledger["usgs_huc05_2023_2024_locked"]["status"] == "SEALED_ELIGIBLE"
    assert ledger["feederbw_2024_11_to_2025_03"]["status"] == "DEV_ONLY"
    assert ledger["noaa_ghcnh_e1"]["status"] == "STRICT_BLIND_SEALED"
    lamah = ledger["lamah_ce_2016_2017_locked"]
    assert lamah["status"] == "CONDITIONAL_SEALED"
    assert lamah["degimpact_prospective_allowed"] is False


def test_panel_quantities_and_parent_regimes():
    tamu = [dict(dataset="TAMU", unit=u, ladder_id="power") for u in ("MW", "pu")]
    with pytest.raises(ValueError, match="TAMU"):
        el.validate_panel_harmonization(tamu)
    el.validate_panel_harmonization([dict(r, harmonized_quantity_split=True) for r in tamu])
    el.validate_panel_harmonization([tamu[0], dict(tamu[1], ladder_id="voltage")])
    power = [dict(dataset=d, parent_group="power") for d in ("SimBench", "FeederBW")]
    with pytest.raises(ValueError, match="SimBench"):
        el.validate_panel_harmonization(power)
    el.validate_panel_harmonization([power[0], dict(power[1], parent_group="operational")])
    with pytest.raises(ValueError, match="SimBench"):
        el.validate_panel_harmonization([
            dict(r, parent_group=r["dataset"], parent_family="power") for r in power
        ])


def _gauge(station, lat, **fields):
    row = dict(station_id=station, provider="source", lat=lat, lon=10., drainage_area_km2=100.,
               reach_id=None, variable="flow", unit="m3/s", embargo_status="STRICT_BLIND_SEALED",
               parent_group="basin", window_start="2018-01-01", window_end="2018-12-31")
    return {**row, **fields}


def test_transitive_embargo_and_transfer_across_providers():
    # Only the intermediate records connect the held-out endpoints.
    rows = [
        _gauge("a", 40., embargo_status="DEV_EXPOSED"),
        _gauge("a", 41., provider="second", reach_id="R"),
        _gauge("b", 42., reach_id="R", embargo_status="CONDITIONAL_SEALED"),
        _gauge("c", 42.003, provider="third", drainage_area_km2=103.),
        _gauge("d", 42.003, drainage_area_km2=200.),
        _gauge("e", 42.02),
    ]
    walk = el.AliasCrosswalk(rows, max_km=0.5, max_area_rel_diff=0.05)
    assert len({r["alias_component"] for r in walk.records}) == 3
    assert [r["embargo_status"] for r in walk.records] == (
        ["DEV_EXPOSED"] * 4 + ["STRICT_BLIND_SEALED"] * 2
    )
    assert rows[3]["embargo_status"] == "STRICT_BLIND_SEALED"
    with pytest.raises(ValueError, match="alias"):
        walk.check_transfer_split_leakage(rows[:1], rows[3:4])
    with pytest.raises(ValueError, match="alias"):
        el.check_transfer_split_leakage(walk.records[:1], walk.records[3:4])
    walk.check_transfer_split_leakage(rows[:1], rows[4:])


def test_nested_overlap_needs_same_parent_and_disjoint_labels():
    train = _gauge("a", 40.)
    later = _gauge("b", 40., window_start="2019-01-01", window_end="2019-12-31")
    check = el.check_transfer_split_leakage
    with pytest.raises(ValueError, match="alias"):
        check([train], [later])
    check([train], [later], allow_nested_within_parent=True)
    with pytest.raises(ValueError, match="alias"):
        check([train], [dict(later, parent_group="other")], allow_nested_within_parent=True)
    with pytest.raises(ValueError, match="labels"):
        check([train], [dict(later, window_start=train["window_end"])],
              allow_nested_within_parent=True)
    with pytest.raises(ValueError, match="labels"):
        check([dict(train, evaluation_labels=["x"])],
              [dict(later, lat=50., evaluation_labels=["x"])])


def test_future_perturbation_preserves_cutoff_artifacts_and_catches_leaks():
    raw = np.array([(i, f"s{i}", i + .25) for i in range(6)],
                   dtype=[("timestamp", "i8"), ("station_id", "U3"), ("reading", "f8")])
    original = raw.copy()

    def build(data, cutoff):
        train = data[data["timestamp"] <= cutoff]
        return dict(ids=train["station_id"].tobytes(), signal=train["reading"],
                    stats={"scale": train["reading"].std(), "split": train["timestamp"]})

    hashes = el.verify_future_row_invariance(build, raw, 2)
    assert hashes["ids"] == sha256(raw["station_id"][:3].tobytes()).hexdigest()
    assert set(hashes) == {"ids", "signal", "stats"}

    def leaky(data, cutoff):
        result = build(data, cutoff)
        result["stats"]["scale"] = np.nanstd(data["reading"])
        return result

    with pytest.raises(AssertionError, match="stats"):
        el.verify_future_row_invariance(leaky, raw, 2)
    with pytest.raises(AssertionError, match="ids"):
        el.verify_future_row_invariance(lambda d, t: {"ids": d["station_id"]}, raw, 2)
    np.testing.assert_array_equal(raw, original)


def test_future_coverage_denominator_and_timestamp_leakage():
    raw = np.column_stack((np.arange(8), np.linspace(1., 2., 8)))

    def build(data, cutoff):
        training = data[data[:, 0] <= cutoff]
        return dict(signal=training[:, 1], coverage={"fraction": len(training) / len(data)},
                    calendar={"end": data[:, 0].max()})

    with pytest.raises(AssertionError, match="calendar.*coverage"):
        el.verify_future_row_invariance(build, raw, 4)


def test_positive_grid_uses_candidate_count_and_separate_climatology():
    grid = sp.canonical_budget_grid(100, n_supported=110, n_nominal=120)
    assert (grid["n_nominal"], grid["n_supported"], grid["n_candidates"]) == (120, 110, 100)
    assert grid["effective_budgets"] == [5, 10, 20, 30, 40, 50, 70]
    assert grid["zero_anchor"] == 0 and grid["collapsed_duplicate_caps"] == 3
    small = sp.canonical_budget_grid(9, include_zero=False)
    assert small["effective_budgets"] == [1, 2, 4, 5, 6]
    assert small["zero_anchor"] is None
    assert sp.canonical_budget_grid(93)["max_budget_cap"] == 65
    assert sp.canonical_budget_grid(93, rounding="ceil")["max_budget_cap"] == 66
    assert sp.canonical_budget_grid(90)["max_budget_cap"] == 63
    for n in (0, -1):
        result = sp.canonical_budget_grid(n)
        assert result["status"] == "unestimable_zero_candidates"
        assert result["effective_budgets"] == [] and result["max_budget_cap"] == 0


@pytest.mark.parametrize("errors, first, sustained, rebound", [
    ([1, .5, .8, .4, .5], 1, 20, True),
    ([.3, .5, .4, .4, .5], 0, 0, False),
    ([1, .8, .7, .3, .6], 3, None, True),
    ([1, .8, .7, .9, .6], None, None, False),
])
def test_discrete_first_hit_on_nonmonotone_service(errors, first, sustained, rebound):
    grid = [0, 5, 10, 20, 40]
    out = sp.extract_first_hit_outcome(grid, errors, eps_ratio=.25, baseline_scale=2.)
    assert out["eps_abs"] == .5 and out["hit_index"] == first
    assert out["first_hit_budget"] == (None if first is None else grid[first])
    assert out["no_hit"] is (first is None)
    assert out["floor_hit"] is (first == 0)
    assert out["nonmonotone_after_hit"] is rebound
    assert out["sustained_hit_budget"] == sustained


def test_zero_inclusive_first_hit_composes_with_canonical_grid():
    grid = sp.canonical_budget_grid(100)
    x = grid["effective_budgets"]
    o = sp.extract_first_hit_outcome([0] + x, [1.] + [.4] * len(x), .5, 1)
    assert o["positive_budgets"] == x and o["climatology_passed"] is False
    assert o["hit_index_grid"] == "input" and o["hit_index"] == 1
    assert o["first_hit_budget"] == o["positive_budgets"][o["positive_hit_index"]] == 5
    row = sp._observation(dict(grid, **o), "first_hit")
    assert row["hit_index_grid"] == "positive" and row["hit_index"] == o["positive_hit_index"] == 0
    assert sp._row_grid(row)[row["hit_index"]] == 5
    for change in ({"positive_hit_index": 1}, {"hit_index": 2}, {"first_hit_budget": 10}):
        with pytest.raises(ValueError, match="Inconsistent"):
            sp._observation({**grid, **o, **change}, "first_hit")
    with pytest.raises(ValueError, match="Inconsistent"):
        sp._observation(dict(grid, first_hit_budget=5, hit_index=1), "first_hit")
    raw = dict(grid, budgets=[0] + x, errors=[1.] * len(x) + [.5], eps_ratio=.5, baseline_scale=1)
    assert sp._observation(raw, "first_hit")["hit_index"] == len(x) - 1
    with pytest.raises(ValueError, match="Inconsistent"):
        sp._observation(dict(raw, first_hit_budget=x[-1], hit_index=0), "first_hit")
    rebound = dict(grid, errors=[.4, .6] + [.4] * (len(x) - 1), eps_ratio=.5, baseline_scale=1)
    assert sp._observation(rebound, "first_hit")["climatology_hit"] is True
    sustained = sp._observation(rebound, "sustained_hit")
    assert not sustained["climatology_hit"] and sustained["hit_index"] == 1
    assert sp.extract_first_hit_outcome(x, [.4] * len(x), .5, 1)["climatology_passed"] is None
    for first, zero in ((.5, True), (1., False)):
        outcome = sp.extract_first_hit_outcome([0] + x, [first] + [1.] * len(x), .5, 1)
        assert outcome["positive_hit_index"] is None and outcome["climatology_passed"] is zero
        assert outcome["first_hit_budget"] == (0 if zero else None)
        obs = sp._observation(dict(grid, **outcome), "first_hit")
        assert obs["hit_index"] is None and obs["climatology_hit"] is zero
        assert outcome["no_hit"] is (not zero)


def test_percent_floor_manufactures_scaling_of_constant_sensor_count():
    sizes = np.geomspace(200, 5000, 80).round().astype(int)

    def slope(anchors):
        hits = []
        for n in sizes:
            g = sp.canonical_budget_grid(n, abs_anchors=anchors)["effective_budgets"]
            service = sp.extract_first_hit_outcome(g, 15 / np.asarray(g), 1., 1.)
            hits.append(service["first_hit_budget"])
        return np.polyfit(np.log(sizes), np.log(hits), 1)[0]

    assert slope(()) > .8
    assert abs(slope((0, 5, 10, 20, 40))) < .05


MODELS = (sp.DiscreteFirstHitHazardModel, sp.CensoredAFTScalingModel)


def test_climatology_success_is_neither_a_positive_hit_nor_right_censoring():
    rows = []
    for i, b in enumerate((0, 5, 20, None, 0, 5, None)):
        grid = sp.canonical_budget_grid(100 if b != 0 else 200)
        x = [0] + grid["effective_budgets"]
        outcome = sp.extract_first_hit_outcome(x, [.4 if k == b else 1. for k in x], .5, 1)
        rows.append(dict(grid, **outcome, parent_group=i, is_l2_derived_thinning=False,
                         level="L0" if i < 4 else "L2"))
    result = sp.evaluate_scaling_protocol(rows)
    assert result["climatology_hit_indices"] == [0, 4]
    assert result["folds"][0]["train_indices"] == [1, 2, 3]
    assert result["folds"][0]["test_indices"] == [5, 6]
    assert {(m["n_observations"], m["n_hits"]) for m in result["metrics"].values()} == {(2, 1)}
    for path, model_type in zip(("path_a", "path_b"), MODELS, strict=True):
        fitted = model_type().fit(rows[:4])
        reference = model_type().fit(rows[1:4], [0, 2, None])
        np.testing.assert_allclose(fitted.mean_, [np.log(100)])
        np.testing.assert_allclose(fitted.predict_distribution(rows[5:]),
                                   reference.predict_distribution(rows[5:]))
        score = reference.score(rows[5:], [0, None])
        assert fitted.score(rows[4:]) == pytest.approx(score)
        assert result["metrics"][path]["proper_log_score"] == pytest.approx(score)
        with pytest.raises(ValueError, match="positive budgets"):
            model_type().fit(rows[:1])


def test_unseen_hazard_steps_reuse_last_fitted_intercept():
    grid = sp.canonical_budget_grid(100)
    larger = sp.canonical_budget_grid(221)
    model = sp.DiscreteFirstHitHazardModel().fit([dict(grid, hit_index=None)] * 4)
    prediction = model.predict([grid, larger])
    np.testing.assert_array_equal(prediction["unseen_hazard_steps"], [0, 3])
    p, q = prediction["achievability"]
    assert q == pytest.approx(1 - (1 - p) * (1 - expit(model.alpha_[-1])) ** 3)
    assert q < .55
    assert model.predict_distribution([larger])[0, -1] == pytest.approx(1 - q)
    assert model.score([dict(larger, hit_index=None)]) == pytest.approx(-np.log1p(-q))


@pytest.mark.parametrize("model_type", MODELS)
@pytest.mark.parametrize("event", [0, None])
def test_small_all_censored_fold_with_candidate_specific_grids(model_type, event):
    rows = [dict(sp.canonical_budget_grid(n), hit_index=event) for n in (9, 18, 30, 50)]
    model = model_type().fit(rows)
    test = [dict(sp.canonical_budget_grid(221), hit_index=1)]
    probabilities = model.predict_distribution(test)
    assert probabilities.shape == (1, len(test[0]["effective_budgets"]) + 1)
    assert probabilities.sum() == pytest.approx(1.)
    assert np.isfinite(model.score(test))


@pytest.mark.parametrize("model_type", MODELS)
def test_category_likelihood_and_conditional_log_budget(model_type):
    # At the training mean the common covariate term vanishes.
    x = np.full((4, 1), np.log(120.))
    g = np.array([5, 10, 40])
    y = [0, 1, 2, None]
    model = model_type().fit(x, y, g)
    if model_type is sp.DiscreteFirstHitHazardModel:
        h = expit(model.alpha_)
        expected = np.r_[h, 1.] * np.r_[1., np.cumprod(1 - h)]
    else:
        z = (np.log(g) - model.intercept_) / model.sigma_
        expected = np.r_[norm.cdf(z[0]), np.diff(norm.cdf(z)), norm.sf(z[-1])]
    probs = model.predict_distribution(x, g)
    np.testing.assert_allclose(probs, np.tile(expected, (4, 1)), rtol=1e-10)
    assert model.score(x, y, g) == pytest.approx(-np.log(expected).mean())
    prediction = model.predict(x, g)
    np.testing.assert_allclose(prediction["achievability"], 1 - expected[-1])
    np.testing.assert_allclose(prediction["expected_log_budget"],
                               expected[:-1] @ np.log(g) / (1 - expected[-1]))
    with pytest.raises(ValueError, match="l2_reg"):
        model_type(l2_reg=0.)


def _sublinear(sizes, *, held_out=False):
    rows = []
    grid = [5, 10, 20, 40, 80, 160]
    for i, n in enumerate(sizes):
        n = int(round(n))
        target = .25 * np.sqrt(n)
        rows.append(dict(
            n_supported=n, d_eff=np.sqrt(n) + i % 3, c_sigma=.1 * (i % 4),
            missing_rate=.01 * (i % 5), matched_horizon_flag=i % 2,
            budgets=grid, hit_index=next((k for k, b in enumerate(grid) if b >= target), None),
            parent_group=f"{'held' if held_out else 'network'}-{i % 4}", family=f"family-{i % 2}",
            provider=f"provider-{(i % 4) % 3}", domain=f"domain-{i % 2}",
            level="L2" if held_out else f"L{i % 2}", is_l2_derived_thinning=False,
        ))
    return rows


def test_sublinear_scaling_beats_both_fixed_slopes_out_of_sample():
    train = _sublinear(np.geomspace(256, 500000, 16))
    test = _sublinear(np.geomspace(280, 560000, 40), held_out=True)
    result = sp.evaluate_scaling_protocol(train + test)
    metrics = result["metrics"]
    assert result["folds"][0]["train_indices"] == list(range(16))
    nulls = sp.fit_null_comparators(train)
    assert set(nulls) == {"null_const_frac", "null_const_count", "null_size_only"}
    for name, model in nulls.items():
        assert metrics[name]["proper_log_score"] == pytest.approx(model.score(test))
    for path in ("path_a", "path_b"):
        for null in ("null_const_frac", "null_const_count"):
            assert metrics[path]["proper_log_score"] < metrics[null]["proper_log_score"]
            assert result["deltas"][path][null]["proper_log_score"] < 0
    assert {m["n_hits"] for m in metrics.values()} == {38}
    assert {m["n_observations"] for m in metrics.values()} == {40}
    # Doubling N doubles the constant-fraction quantiles and leaves constant count fixed.
    x = np.log([400., 800.])
    g = np.array([5, 10, 20])
    count = nulls["null_const_count"].predict_distribution(x, g)
    frac = nulls["null_const_frac"].predict_distribution(x, [g, 2 * g])
    np.testing.assert_allclose(count[0], count[1])
    np.testing.assert_allclose(frac[0], frac[1])


@pytest.mark.parametrize("model_type", MODELS)
def test_structural_features_ragged_grids_and_unseen_intercepts(model_type):
    train = _sublinear(np.geomspace(256, 500000, 12))
    train[0] = dict(train[0], budgets=[5, 10])
    model = model_type(sp.SENSITIVITY_FEATURES, group_effects=("domain", "parent_group"))
    model.fit(train)
    expected_support = [r["n_supported"] ** -r["c_sigma"] for r in train]
    assert model.mean_[-2] == pytest.approx(np.mean(expected_support))
    unknown = dict(train[2], domain="new", parent_group="held")
    other = dict(unknown, domain="another", parent_group="unobserved", hit_index=None)
    probs = model.predict_distribution([unknown, other])
    np.testing.assert_allclose(probs[0], probs[1])
    np.testing.assert_allclose(probs.sum(axis=1), 1., atol=1e-13)
    assert np.all(probs >= 0)
    # Pooled prediction equals the same fitted model with all group effects set to zero.
    model.beta_[len(sp.SENSITIVITY_FEATURES):] = 0.
    np.testing.assert_allclose(model.predict_distribution([train[2]])[0], probs[0])
    ragged = model.predict_distribution(train[:2])
    assert list(map(len, ragged)) == [3, 7]
    np.testing.assert_allclose([p.sum() for p in ragged], 1.)


@pytest.mark.parametrize("split, group, features", [
    ("lopo", "parent_group", sp.PRIMARY_FEATURE_SETS[1]),
    ("loprovider", "provider", sp.PRIMARY_FEATURE_SETS[2]),
    ("lodo", "domain", sp.STRUCTURAL_FEATURES),
])
def test_transfer_isolation_and_family_influence(split, group, features):
    rows = _sublinear(np.geomspace(256, 500000, 16))
    result = sp.evaluate_scaling_protocol(rows, split, features=features,
                                          group_effects=("parent_group", "domain"))
    tested = []
    for fold in result["folds"]:
        assert {rows[i][group] for i in fold["test_indices"]} == {fold["held_out"]}
        assert all(rows[i][group] != fold["held_out"] for i in fold["train_indices"])
        tested.extend(fold["test_indices"])
    assert sorted(tested) == list(range(16))
    for metrics in result["metrics"].values():
        assert np.isfinite(metrics["proper_log_score"])
        assert 0 <= metrics["achievability_brier"] <= 1
        assert metrics["n_hits"] == 15
    assert set(result["family_deltas"]) == {"family-0", "family-1"}
    influence = result["leave_one_family_influence"]
    # Each family has exactly two parents, so deleting either changes the mean equally.
    assert influence["family-0"]["path_a"]["proper_log_score"] == pytest.approx(
        -influence["family-1"]["path_a"]["proper_log_score"]
    )


def test_common_hits_and_parent_macro_scores_with_unequal_parent_sizes():
    train = _sublinear(np.geomspace(256, 500000, 16))
    test = _sublinear([256, 1600, 3200, 560000], held_out=True)
    test[0]["parent_group"] = "small"
    for row in test[1:]:
        row["parent_group"] = "large"
    metrics = sp.evaluate_scaling_protocol(train + test)["metrics"]
    weights = np.array([.5, 1/6, 1/6, 1/6])
    models = dict(path_a=MODELS[0]().fit(train), path_b=MODELS[1]().fit(train),
                  **sp.fit_null_comparators(train))
    for name, model in models.items():
        probs = model.predict_distribution(test)
        observed = [r["hit_index"] if r["hit_index"] is not None else -1 for r in test]
        nll = -np.log(probs[np.arange(len(test)), observed])
        brier = (probs[:, -1] - [0., 0., 0., 1.]) ** 2
        assert metrics[name]["proper_log_score"] == pytest.approx(weights @ nll)
        assert metrics[name]["achievability_brier"] == pytest.approx(weights @ brier)
        err = model.predict(test)["expected_log_budget"][:3] - np.log([5, 10, 20])
        w = np.array([.5, .25, .25])
        assert metrics[name]["log_budget_mae"] == pytest.approx(w @ np.abs(err))
        assert metrics[name]["log_budget_rmse"] == pytest.approx(np.sqrt(w @ (err ** 2)))


def test_l2_thinning_rejected_before_any_fit_and_sustained_endpoint_stays_common():
    with pytest.raises(ValueError, match="^L2-derived thinning leakage detected$"):
        sp.evaluate_scaling_protocol([dict(level="L1", is_l2_derived_thinning=True)])
    rows = _sublinear(np.geomspace(256, 500000, 10))
    rows.append(dict(level="L2", n_supported=1000, parent_group="held", budgets=[5, 10, 20],
                     errors=[.7, .5, .6], eps_ratio=.5, baseline_scale=1.,
                     is_l2_derived_thinning=True))
    first = sp.evaluate_scaling_protocol(rows)
    assert all(m["n_hits"] == 1 for m in first["metrics"].values())
    for row in rows[:-1]:
        j = row["hit_index"]
        row["sustained_hit_budget"] = None if j is None else row["budgets"][j]
    sustained = sp.evaluate_scaling_protocol(rows, endpoint="sustained_hit")
    assert all(m["n_hits"] == 0 and m["log_budget_mae"] is None
               for m in sustained["metrics"].values())


def test_leave_provider_out_rejects_audit_overlap():
    grid = sp.canonical_budget_grid(100)
    rows = [dict(grid, provider=i, parent_group="same", alias_component="g", hit_index=i,
                 evaluation_labels=["x"], is_l2_derived_thinning=True, level="L2") for i in range(2)]
    with pytest.raises(ValueError, match="L2-derived thinning"):
        sp.evaluate_scaling_protocol(rows, "loprovider")


def _transfer_pair():
    return [dict(sp.canonical_budget_grid(n), parent_group=i, provider=i, domain=i,
                 level=("L1", "L2")[i], hit_index=i, is_l2_derived_thinning=False)
            for i, n in enumerate((100, 221))]


@pytest.mark.parametrize("split", ["lopo", "loprovider", "lodomain", "lodo", "l0l1_to_l2"])
def test_all_transfer_schemes_enforce_each_isolation_rule(split):
    rows = _transfer_pair()
    for metadata, reason in [
        (dict(alias_component="same"), "alias_component"),
        (dict(evaluation_labels=["shared-label"]), "evaluation labels"),
        (dict(station_id=12), "alias component"),
        (dict(physical_station_ids=[12]), "station IDs"),
    ]:
        with pytest.raises(ValueError, match=reason):
            sp.evaluate_scaling_protocol([dict(r, **metadata) for r in rows], split)
    gauges = [dict(r, station_id=i, lat=40. + i * .001, lon=10., drainage_area_km2=100.)
              for i, r in enumerate(rows)]
    with pytest.raises(ValueError, match="alias component"):
        sp.evaluate_scaling_protocol(gauges, split)
    if split != "lopo":
        with pytest.raises(ValueError, match="parent_group"):
            sp.evaluate_scaling_protocol([dict(r, parent_group="same") for r in rows], split)
    with pytest.raises(ValueError, match="L2-derived thinning"):
        sp.evaluate_scaling_protocol([dict(rows[0], is_l2_derived_thinning=True), rows[1]], split)
    for status, window in [("DEV_EXPOSED", "epa_f3_l2_2022_val"),
                           ("DEV_ONLY", "feederbw_2024_11_to_2025_03")]:
        for metadata in (dict(embargo_status=status), el.DEFAULT_EXPOSURE_LEDGER[window],
                         dict(window_id=window, embargo_status="SEALED_ELIGIBLE")):
            with pytest.raises(ValueError, match=status):
                sp.evaluate_scaling_protocol([rows[0], dict(rows[1], **metadata)], split,
                                             strict_confirmation=True)


def test_required_thinning_provenance_and_explicit_synthetic_opt_out():
    rows = _transfer_pair()
    rows[1].pop("is_l2_derived_thinning")
    with pytest.raises(ValueError, match="boolean is_l2_derived_thinning"):
        sp.evaluate_scaling_protocol(rows)
    with pytest.raises(ValueError, match="boolean is_l2_derived_thinning"):
        sp.evaluate_scaling_protocol(rows, "lodomain", require_thinning_provenance=True)
    for invalid in (0, None, "False"):
        with pytest.raises(ValueError, match="boolean is_l2_derived_thinning"):
            sp.evaluate_scaling_protocol([rows[0], dict(rows[1], is_l2_derived_thinning=invalid)])
    result = sp.evaluate_scaling_protocol(rows, require_thinning_provenance=False)
    assert result["folds"][0]["unseen_hazard_steps"] == [3]


def test_audit_hpc_aliases_and_exposure_synthetic(tmp_path):
    import gzip
    import json
    import pickle
    import pandas as pd
    from scripts.v2 import audit_hpc_aliases_and_exposure as ah

    # Create miniature synthetic HPC cache layout covering EPA overlap, TAMU MW vs pu, and PeMS raw files
    epa_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache_external"
    epa_hist_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache"
    tamu_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache_fullscale"
    pems_raw = tmp_path / "sensing-compressibility-v2/data/pems"
    for d in (epa_dir, epa_hist_dir, tamu_dir, pems_raw):
        d.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range("2018-01-01", periods=4, freq="YE")
    with (epa_dir / "epa_hourly_pm25_california_L0_site_mean_c050_gap720_gmt_20180101_20241231.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["06-001-0001", "06-001-0002"], "dates": dates}, fh)
    with (epa_dir / "epa_hourly_pm25_us_L2_site_mean_c050_gap720_gmt_20180101_20241231.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 3)), "station_ids": ["06-001-0001", "06-001-0002", "36-001-0001"], "dates": dates}, fh)
    with (epa_hist_dir / "epa_us_multiyear_N689.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["06-001-0001", "36-001-0001"], "dates": dates[:2]}, fh)
    with (tamu_dir / "tamu_full2016_N1125.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["bus1", "bus2"], "unit": "MW"}, fh)
    with (tamu_dir / "tamu_voltage_full2016_N2000.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["bus1", "bus3"], "unit": "pu"}, fh)

    with gzip.open(pems_raw / "d04_text_station_5min_2026_04_13.txt.gz", "wt", encoding="utf-8") as fh:
        fh.write("04/13/2026 00:00:00,400001,4,101,N,ML,0,0,0,120.0\n")
        fh.write("04/13/2026 00:05:00,400002,4,101,N,ML,0,0,0,80.0\n")
    with gzip.open(pems_raw / "d04_text_station_5min_2026_04_28.txt.gz", "wt", encoding="utf-8") as fh:
        fh.write("04/28/2026 00:00:00,400001,4,101,N,ML,0,0,0,999.0\n")

    out = tmp_path / "audit.json"
    assert ah.main(["--work-root", str(tmp_path), "--out", str(out)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    assert report["post_cutoff_values_read"] is False
    assert report["alias_crosswalk_summary"]["F3"]["pairwise_overlap"]["F3_epa_L0__vs__F3_epa_L2"]["shared_alias_components"] == 2
    assert report["alias_crosswalk_summary"]["F3"]["propagated_embargo_counts"]["F3_epa_L0"]["DEV_EXPOSED"] == 2
    assert report["harmonization_checks"]["tamu_naive_single_ladder"]["passed"] is False
    assert report["harmonization_checks"]["tamu_split_quantity_ladders"]["passed"] is True
    assert report["harmonization_checks"]["simbench_feederbw_guard"]["passed"] is True
    assert report["pems_raw_cutoff_invariance"]["status"] == "ok"
