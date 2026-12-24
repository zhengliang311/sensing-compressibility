"""Synthetic Phase 2C scaling, exposure and temporal isolation tests."""

import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import pickle

import numpy as np
import pandas as pd
import pytest
from scipy.sparse import csr_matrix
from scipy.special import expit
from scipy.stats import norm

from scripts.v2 import audit_hpc_aliases_and_exposure as ah
from sensingcompress.v2 import exposure_ledger as el
from sensingcompress.v2 import representation as rep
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
    with pytest.raises(ValueError, match="TAMU"):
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


@pytest.mark.parametrize("left, right", [
    (("webtris", "webtris:735"), ("webtris", "webtris::735")),
    (("usgs-l1", "usgs::001"), ("usgs-l2", "usgs::001")),
])
def test_qualified_stations_share_the_same_evaluation_window(left, right):
    train, test = [_gauge(sid, 40., provider=source) for source, sid in (left, right)]
    assert el._station_key(train, train["station_id"]) == right[1]
    for target in (test, dict(test, station_id=None, physical_station_ids=[right[1]])):
        with pytest.raises(ValueError, match="evaluation labels"):
            el.check_transfer_split_leakage([train], [target], mode="within_parent_extrapolation")


@pytest.mark.parametrize("field", ["alias", "alias_component"])
def test_one_way_station_reference_propagates_strictest_exposure(field):
    a = _gauge("a", 40., exposure_status="DEV_EXPOSED", **{field: "source::b"})
    b = _gauge("b", 41., status="SEALED_ELIGIBLE")
    for rows in ([a, b], [b, a]):
        walk = el.AliasCrosswalk(rows, max_km=None)
        assert len(set(walk.physical_components.values())) == 1
        assert {r["embargo_status"] for r in walk.records} == {"DEV_EXPOSED"}
    with pytest.raises(ValueError, match="evaluation labels"):
        el.check_transfer_split_leakage([a], [b], mode="within_parent_extrapolation")


def test_transitive_embargo_and_transfer_across_providers():
    # Only the intermediate records connect the held-out endpoints.
    rows = [
        _gauge("a", 40., alias_component="upstream", embargo_status="DEV_EXPOSED"),
        _gauge("a", 41., provider="second", reach_id="R", alias_component="upstream"),
        _gauge("b", 42., reach_id="R", embargo_status="CONDITIONAL_SEALED", alias_component="B"),
        _gauge("c", 42.003, provider="third", physical_alias_component="B"),
        _gauge("d", 42.003, drainage_area_km2=200., parent_group="other"),
        _gauge("e", 42.02, parent_group="other"),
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


def test_spatial_blocks_never_merge_gauge_identities_or_spread_embargo():
    rows = [_gauge("a", 40., embargo_status="DEV_EXPOSED"),
            _gauge("a", 40.003, provider="second", parent_group="other"),
            _gauge("b", 40.006), _gauge("c", 40.006, drainage_area_km2=200.)]
    walk = el.AliasCrosswalk(rows, max_km=.5)
    assert len(set(walk.physical_components.values())) == 4
    assert len(set(walk.spatial_block_components.values())) == 2
    assert walk.records[0]["spatial_block_component"] == walk.records[2]["spatial_block_component"]
    assert walk.records[1]["embargo_status"] == "STRICT_BLIND_SEALED"
    assert all(r["physical_alias_component"] == r["alias_component"] for r in walk.records)
    el.check_transfer_split_leakage(rows[:1], rows[1:2])
    # Dense registries retain every distinct canonical station.
    sites = [_gauge(i, 40 + i * .001, provider="webtris") for i in range(735)]
    dense = el.AliasCrosswalk(sites)
    assert len(set(dense.physical_components.values())) == 735
    assert len(set(dense.spatial_block_components.values())) == 1


def test_nested_overlap_needs_same_parent_and_disjoint_labels():
    train = _gauge("a", 40.)
    later = _gauge("a", 40., window_start="2019-01-01", window_end="2019-12-31")
    check = el.check_transfer_split_leakage
    summary = dict(parent_group="basin", physical_alias_component="source:a",
                   window_start=train["window_start"], window_end=train["window_end"],
                   variable=train["variable"])
    with pytest.raises(ValueError, match="evaluation labels"):
        check([train], [summary], mode="within_parent_extrapolation")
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


def test_nested_network_summary_alias_variable_and_window_separation():
    train = dict(parent_group="river", level="L0", physical_station_ids=["ID-1", "ID-3"],
                 window_start="2018-01-01", window_end="2018-12-31", variable="q")
    test = dict(train, level="L2", physical_station_ids=["ID-1"])
    nested = "within_parent_extrapolation"
    check = el.check_transfer_split_leakage
    for variation in (dict(physical_station_ids=["ID-2"]), dict(variable="temperature"),
                      dict(window_start="2022-01-01", window_end="2022-12-31")):
        check([train], [dict(test, **variation)], mode=nested)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([train], [dict(train, level="L2")], allow_nested_within_parent=True)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([dict(train, evaluation_labels=["a"])], [dict(test, evaluation_labels=["b"])],
              mode=nested)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([dict(train, evaluation_labels=["a"])],
              [dict(test, physical_station_ids=["ID-2"], evaluation_labels=["a"])], mode=nested)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([train], [dict(test, window_start="2018-12-31", window_end="2019-12-31")],
              mode=nested)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([train], [dict(test, station_id="ID-1", physical_station_ids=[])], mode=nested)
    with pytest.raises(ValueError, match="evaluation labels"):
        check([dict(train, provider="source", physical_station_ids=["source:ID-1"])],
              [dict(test, provider="source", station_id="ID-1", physical_station_ids=[])],
              mode=nested)
    with pytest.raises(ValueError, match="parent_group"):
        check([train], [dict(test, physical_station_ids=["ID-2"])], mode="independent_transfer")


@pytest.mark.parametrize("split, key", [("loprovider", "provider"), ("lodomain", "domain")])
def test_independent_partitions_also_require_disjoint_split_key(split, key):
    train = dict(parent_group="A", provider="P", domain="D")
    test = dict(train, parent_group="B")
    with pytest.raises(ValueError, match=key):
        el.check_transfer_split_leakage([train], [test], split=split)
    with pytest.raises(ValueError, match="alias_component"):
        el.check_transfer_split_leakage([dict(train, physical_alias_component="a")],
                                        [dict(test, alias_component="a")])


def test_strict_confirmation_requires_positive_window_authorization():
    check = el.check_transfer_split_leakage
    train = dict(sp.canonical_budget_grid(100), parent_group="A", window_id="epa_f3_2023_2024_locked")
    check([train], [dict(sp.canonical_budget_grid(200), parent_group="B",
                         window_id="usgs_huc05_2023_2024_locked")], strict_confirmation=True)
    test = dict(parent_group="B", status="SEALED_ELIGIBLE")
    for row in (test, dict(test, window_id="UNREGISTERED")):
        with pytest.raises(ValueError, match="UNREGISTERED"):
            check([train], [row], strict_confirmation=True)
    conditional = "lamah_ce_2016_2017_locked"
    row = dict(test, window_id=conditional)
    with pytest.raises(ValueError, match="CONDITIONAL_SEALED"):
        check([train], [row], strict_confirmation=True)
    check([train], [row], strict_confirmation=True, allow_conditional_windows=frozenset({conditional}))
    check([train], [dict(test, window_id="noaa_ghcnh_e1")], strict_confirmation=True)
    with pytest.raises(ValueError, match="DEV_ONLY"):
        check([train], [dict(row, embargo_status="DEV_ONLY")], strict_confirmation=True,
              allow_conditional_windows=frozenset({conditional}))


@pytest.mark.parametrize("reported", [
    "DEV_EXPOSED", "DEV_ONLY", "CONDITIONAL_SEALED", "UNREGISTERED",
])
def test_strict_confirmation_honors_materializer_exposure_on_eligible_window(reported):
    train = dict(parent_group="usgs", window_id="usgs_huc05_2023_2024_locked")
    target = dict(parent_group="epa", window_id="epa_f3_2023_2024_locked",
                  status="SEALED_ELIGIBLE", embargo_status="SEALED_ELIGIBLE",
                  exposure_status=reported)
    with pytest.raises(ValueError, match=reported):
        el.check_transfer_split_leakage([train], [target], strict_confirmation=True)


@pytest.mark.parametrize("window, reason", [
    ("UNREGISTERED", "UNREGISTERED"),
    ("lamah_ce_2016_2017_locked", "CONDITIONAL_SEALED"),
])
def test_round7_strict_confirmation_reaches_target_window(window, reason):
    train = dict(parent_group="river", window_id="epa_f3_2023_2024_locked")
    target = dict(parent_group="other", window_id=window)
    with pytest.raises(ValueError, match=f"{reason} window '{window}'"):
        el.check_transfer_split_leakage([train], [target], strict_confirmation=True)


def test_round7_k95_retains_rotated_tied_eigenspace():
    train = np.outer([-1., 1.], [1., -1., -1., 1.])
    validation = np.outer([-1., 1.], np.ones(4))
    modes = np.column_stack((train[1], validation[1])) / 2
    for angle in (0., np.pi / 4, np.pi / 2):
        c, s = np.cos(angle), np.sin(angle)
        basis = modes @ np.array([[c, -s], [s, c]])
        k = rep._k95(rep._projected_energy(train, basis), evals=np.array([0., 0.]))
        assert k == 2
        assert rep._projected_energy(validation, basis[:, :k]).sum() == pytest.approx(1.)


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
    assert grid["effective_budgets"] == [1, 2, 5, 10, 20, 30, 40, 50, 70]
    assert grid["zero_anchor"] == 0 and grid["collapsed_duplicate_caps"] == 3
    small = sp.canonical_budget_grid(9, include_zero=False)
    assert small["effective_budgets"] == [1, 2, 4, 5, 6]
    assert small["zero_anchor"] is None
    assert sp.canonical_budget_grid(93)["max_budget_cap"] == 65
    rounded = sp.canonical_budget_grid(93, rounding="ceil")
    assert 47 in rounded["effective_budgets"] and rounded["max_budget_cap"] <= 65
    assert sp.canonical_budget_grid(90)["max_budget_cap"] == 63
    capped = sp.canonical_budget_grid(n_candidates=50)
    assert capped["op_cap"] == 35
    assert capped["effective_budgets"] == [1, 2, 5, 10, 15, 20, 25, 35]
    assert sp.canonical_budget_grid(n_supported_candidates=50, fractions=())[
        "effective_budgets"] == [1, 2, 5, 10, 20, 40]
    assert sp.canonical_budget_grid(1)["effective_budgets"] == []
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
    assert out["floor_hit"] is (first == 1)
    assert out["nonmonotone_after_hit"] is rebound
    assert out["sustained_hit_budget"] == sustained


def test_zero_inclusive_first_hit_composes_with_canonical_grid():
    first = sp.extract_first_hit_outcome([0, 5, 10], [1., .2, .3], .25, 1.)
    assert first["climatology_passed"] is False and first["positive_hit_index"] == 0
    assert first["first_hit_budget"] == 5 and first["floor_hit"] is True
    grid = sp.canonical_budget_grid(100)
    x = grid["effective_budgets"]
    o = sp.extract_first_hit_outcome([0] + x, [1.] + [.4] * len(x), .5, 1)
    assert o["positive_budgets"] == x and o["climatology_passed"] is False
    assert o["hit_index_grid"] == "input" and o["hit_index"] == 1
    assert o["first_hit_budget"] == o["positive_budgets"][o["positive_hit_index"]] == 1
    row = sp._observation(dict(grid, **o), "first_hit")
    assert row["hit_index_grid"] == "positive" and row["hit_index"] == o["positive_hit_index"] == 0
    assert sp._row_grid(row)[row["hit_index"]] == 1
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
        reference = model_type().fit(rows[1:4], [2, 4, None])
        np.testing.assert_allclose(fitted.mean_, [np.log(100)])
        np.testing.assert_allclose(fitted.predict_distribution(rows[5:]),
                                   reference.predict_distribution(rows[5:]))
        score = reference.score(rows[5:], [2, None])
        assert fitted.score(rows[4:]) == pytest.approx(score)
        assert result["metrics"][path]["proper_log_score"] == pytest.approx(score)
        with pytest.raises(ValueError, match="positive budgets"):
            model_type().fit(rows[:1])


@pytest.mark.parametrize("model_type, expected_loss", [
    (sp.DiscreteFirstHitHazardModel, .059203),
    (sp.CensoredAFTScalingModel, .028805),
])
def test_explicit_positive_indices_preserve_climatology_exclusion(model_type, expected_loss):
    grid = sp.canonical_budget_grid(100)
    budgets = [0, *grid["effective_budgets"]]
    rows = [dict(grid, **sp.extract_first_hit_outcome(
        budgets, [.4 if b == first else 1. for b in budgets], .5, 1.
    )) for first in (5, 0)]
    indices = [2, None]
    assert [r["hit_index"] for r in rows] == [3, 0]
    assert [r["positive_hit_index"] for r in rows] == indices
    reference = model_type().fit(rows)
    loss = reference.score(rows)
    assert loss == pytest.approx(expected_loss, abs=5e-7)
    assert reference.score(rows, indices) == loss
    mixed = model_type().fit(rows, indices)
    assert mixed.score(rows) == mixed.score(rows, indices) == loss
    for wrong in ([3, None], [None, None], [2, 0]):
        with pytest.raises(ValueError, match="Inconsistent"):
            model_type().fit(rows, wrong)
        with pytest.raises(ValueError, match="Inconsistent"):
            reference.score(rows, wrong)
    with pytest.raises(ValueError, match="positive budgets"):
        model_type().fit(rows[1:], [None])


@pytest.mark.parametrize("model_type", MODELS)
def test_explicit_indices_check_partial_outcomes_and_preserve_feature_only_records(model_type):
    grid = [5, 10, 20]
    rows = [dict(log_n=1.), dict(log_n=2., first_hit_budget=None),
            dict(log_n=3., climatology_passed=True), dict(log_n=4., first_hit_budget=0)]
    model = model_type().fit(rows, [1, None, None, None], grid)
    np.testing.assert_array_equal(model.mean_, [1.5])
    raw = dict(budgets=[0, *grid], errors=[1., .4, .4, .4], eps_ratio=.5, baseline_scale=1.)
    for metadata, index in [
        (dict(first_hit_budget=5), 1), (dict(first_hit_budget=None), 0),
        (dict(positive_hit_index=0), None), (dict(hit_index=1), 0),
        (dict(first_hit_budget=0), 0), (dict(climatology_passed=True), 0),
        (dict(positive_budgets=[5, 20]), 0),
        (dict(raw, climatology_passed=True), 0), (dict(raw, positive_budgets=[5, 20]), 0),
    ]:
        with pytest.raises(ValueError, match="Inconsistent|disagree"):
            model.score([dict(log_n=1., **metadata)], [index], grid)
    for index in (False, 0., -1, len(grid)):
        with pytest.raises(ValueError, match="hit_index"):
            model.score(rows[:1], [index], grid)


def test_hazard_continues_by_numerical_count_outside_training_support():
    grid = sp.canonical_budget_grid(100)
    larger = sp.canonical_budget_grid(221)
    model = sp.DiscreteFirstHitHazardModel().fit([dict(grid, hit_index=None)] * 4)
    prediction = model.predict([grid, larger])
    np.testing.assert_array_equal(prediction["unseen_hazard_steps"], [0, 2])
    p, q = prediction["achievability"]
    assert 0 < p < q < .55
    # Inserting intermediate steps preserves cumulative probability at shared counts.
    refined = dict(grid, effective_budgets=[1, 2, 3, 5, 7, 10, 50, 70])
    assert model.predict([refined])["achievability"][0] == pytest.approx(p)
    assert model.predict_distribution([larger])[0, -1] == pytest.approx(1 - q)
    assert model.score([dict(larger, hit_index=None)]) == pytest.approx(-np.log1p(-q))


def test_zero_at_risk_steps_do_not_receive_half_hazards():
    rows = [dict(sp.canonical_budget_grid(n), hit_index=3) for n in (1000, 2000, 3000, 4000)]
    model = sp.DiscreteFirstHitHazardModel().fit(rows)
    np.testing.assert_array_equal(model.at_risk_counts_[:4], [4] * 4)
    assert model.supported_count_range_ == (1, 10)
    assert np.all(model.at_risk_counts_[4:] == 0)
    assert np.all(expit(model.alpha_[4:]) > .5)
    assert model.predict(rows)["unseen_hazard_steps"][0] == len(rows[0]["effective_budgets"]) - 4


@pytest.mark.parametrize("sizes, support_fraction", [
    ((60, 120, 200, 300, 420, 560, 680, 786), 1.),
    ((60, 100, 120, 172, 250, 320, 555, 786), .9),
])
@pytest.mark.parametrize("law, expected", [
    pytest.param(lambda n: 20, 20, id="constant"),
    pytest.param(lambda n: n // 5, 1800, id="floor-20pct"),
    pytest.param(lambda n: n / 5, 1800, id="continuous-20pct"),
    pytest.param(lambda n: .25 * n, 2700, id="continuous-25pct"),
    pytest.param(lambda n: 7 * n // 10, 6300, id="floor-70pct"),
    pytest.param(lambda n: 7 * n / 10, 6300, id="continuous-70pct"),
    pytest.param(lambda n: 2 * np.sqrt(n), 450, id="square-root"),
    pytest.param(lambda n: n ** .75, 1800, id="three-quarters"),
])
def test_mixed_grid_first_hit_extrapolation(law, expected, sizes, support_fraction):
    train = []
    for n in sizes:
        row = sp.canonical_budget_grid(n, n_supported=round(n / support_fraction))
        j = next((i for i, b in enumerate(row["effective_budgets"]) if b >= law(n)), None)
        train.append(dict(row, hit_index=j))
    if law(786) > 550 and support_fraction == 1.:
        assert [r["n_candidates"] for r in train if r["hit_index"] is None] == [786]
        assert train[-1]["max_budget_cap"] == 550
        assert all(r["effective_budgets"][r["hit_index"]] == law(r["n_candidates"])
                   for r in train[:-1])
    target = sp.canonical_budget_grid(9000, n_supported=round(9000 / support_fraction))
    assert next(b for b in target["effective_budgets"] if b >= law(9000)) == expected
    model = sp.DiscreteFirstHitHazardModel().fit(train)
    p = model.predict_distribution([target])[0]
    assert p.sum() == pytest.approx(1.)
    assert p[0] < 1e-4 and p[target["effective_budgets"].index(expected)] > .99
    if expected == 20:
        assert len({r["hit_index"] for r in train}) > 1
        assert all(r["effective_budgets"][r["hit_index"]] == 20 for r in train)
    null = sp.fit_null_comparators(train)["null_size_only_hazard"]
    assert isinstance(null, sp.DiscreteFirstHitHazardModel)
    np.testing.assert_allclose(null.predict_distribution([target])[0], p)
    # A constant descriptor supplies no additional information on the size law.
    augmented = sp.DiscreteFirstHitHazardModel().fit([dict(r, missing_rate=0.) for r in train])
    np.testing.assert_allclose(augmented.predict_distribution([dict(target, missing_rate=0.)])[0],
                               p, atol=1e-7)


@pytest.mark.parametrize("hit", [0, None])
@pytest.mark.parametrize("l2_reg", [1e-3, .1, 1.])
def test_constant_feature_single_step_hazard(hit, l2_reg):
    x = np.ones((4, 1))
    model = sp.DiscreteFirstHitHazardModel(l2_reg=l2_reg).fit(x, [hit] * 4, [5])
    probs = model.predict_distribution(x, [5])
    assert probs.shape == (4, 2) and np.isfinite(probs).all()
    np.testing.assert_allclose(probs.sum(axis=1), 1.)
    assert np.isfinite(model.score(x, [hit] * 4, [5]))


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
        z = (np.log(g) - model.intercept_) / model.sigma_
        h = expit(z) * (1 - (np.r_[0., g[:-1]] / g) ** (1 / model.sigma_))
        np.testing.assert_allclose(expit(model.alpha_), h)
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
    assert set(nulls) == {"null_const_frac", "null_const_count", "null_size_only",
                          "null_size_only_hazard", "null_size_only_hazard_matched_reg",
                          "null_size_only_common_size_prior"}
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


def test_primary_features_are_frozen_in_training_and_size_only_is_flagged():
    rows = _sublinear(np.geomspace(256, 500000, 16))
    for cls in MODELS:
        model = cls().fit(rows)
        assert model.features == ("log_n", "log_d_eff", "c_sigma", "missing_rate")
        assert not model.matches_size_only_null_
        assert cls(features=("log_n",)).fit(rows).matches_size_only_null_
        logged = [dict(r, log_deff=np.log(r["d_eff"])) for r in rows]
        for r in logged:
            del r["d_eff"]
        np.testing.assert_allclose(model.predict_distribution(rows), model.predict_distribution(logged))
    fold = sp.evaluate_scaling_protocol(_transfer_pair())["folds"][0]
    assert fold["features"] == ("log_n",) and fold["matches_size_only_null"]


def test_size_features_separate_roster_support_capacity_and_explicit_logs():
    row = dict(raw_roster_count=1960, n_supported=725, installation_capacity=600,
               budgets=[5, 10, 20], hit_index=1)
    for cls, field, size in [(MODELS[0], "n_candidates", 600), (MODELS[1], "n_supported", 725)]:
        model = cls().fit([row, dict(row, n_candidates=600)])
        assert model.size_field_ == field
        assert model.mean_[0] == pytest.approx(np.log(size))
        logged = sp._feature(dict(row, log_n=np.log(size) + 1e-11), "log_n", field)
        assert logged == pytest.approx(np.log(size), abs=1e-14)
        with pytest.raises(ValueError, match="Conflicting explicit log_n and size field"):
            model.predict([dict(row, log_n=np.log(1960))])
        with pytest.raises(ValueError, match="installation_capacity"):
            cls().fit([dict(row, n_candidates=1960)])
        with pytest.raises(ValueError, match="Missing size field"):
            sp._feature(dict(raw_roster_count=1960), "log_n", field)
        assert sp._feature(dict(log_n=3.), "log_n", field) == 3.
    with pytest.raises(ValueError, match="Missing size field n_candidates"):
        MODELS[0]().fit([row, {k: v for k, v in row.items() if k != "installation_capacity"}])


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
                     d_eff=32., c_sigma=.2, missing_rate=0.,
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
        (dict(source="registry", station_id=12), "alias component"),
        (dict(physical_station_ids=[12]), "station IDs"),
    ]:
        with pytest.raises(ValueError, match=reason):
            sp.evaluate_scaling_protocol([dict(r, **metadata) for r in rows], split)
    gauges = [dict(r, station_id=i, lat=40. + i * .001, lon=10., drainage_area_km2=100.)
              for i, r in enumerate(rows)]
    result = sp.evaluate_scaling_protocol(gauges, split)
    assert result["mode"] == ("within_parent_extrapolation" if split == "l0l1_to_l2"
                              else "independent_transfer")
    if split != "lopo":
        with pytest.raises(ValueError, match="parent_group"):
            sp.evaluate_scaling_protocol([dict(r, parent_group="same") for r in rows], split)
    with pytest.raises(ValueError, match="L2-derived thinning"):
        sp.evaluate_scaling_protocol([dict(rows[0], is_l2_derived_thinning=True), rows[1]], split)
    rows = [dict(r, window_id="epa_f3_2023_2024_locked") for r in rows]
    for status, window in [("DEV_EXPOSED", "epa_f3_l2_2022_val"),
                           ("DEV_ONLY", "feederbw_2024_11_to_2025_03")]:
        for metadata in (dict(embargo_status=status), el.DEFAULT_EXPOSURE_LEDGER[window],
                         dict(window_id=window, embargo_status="SEALED_ELIGIBLE")):
            with pytest.raises(ValueError, match=status):
                sp.evaluate_scaling_protocol([rows[0], {**rows[1], **metadata}], split,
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
    assert result["folds"][0]["unseen_hazard_steps"] == [len(rows[1]["effective_budgets"]) - 1]


def test_shared_parent_extrapolation_and_confirmation_in_both_entry_points():
    train = dict(level="L0", parent_group="river", n_supported=100, is_l2_derived_thinning=False,
                 physical_station_ids=["ID-1"], window_start="2018-01-01", window_end="2018-12-31",
                 variable="q", effective_budgets=[5, 10, 20], hit_index=1)
    later = dict(train, level="L2", n_supported=500, physical_station_ids=["ID-2"],
                 window_start="2022-01-01", window_end="2022-12-31")
    assert sp.evaluate_scaling_protocol([train, later])["mode"] == "within_parent_extrapolation"
    with pytest.raises(ValueError, match="parent_group"):
        sp.evaluate_scaling_protocol([train, later], mode="independent_transfer")
    with pytest.raises(ValueError, match="evaluation labels"):
        sp.evaluate_scaling_protocol([train, dict(train, level="L2")])
    descriptor = {key: v for key, v in later.items() if key != "hit_index"}
    same = dict(descriptor, physical_station_ids=["ID-1"])
    assert len(sp.export_frozen_predictions([train], [same])["predictions"]) == 1
    with pytest.raises(ValueError, match="evaluation labels"):
        sp.export_frozen_predictions([train], [dict(same, window_start="2018-12-31")])
    with pytest.raises(ValueError, match="L2-derived thinning"):
        sp.export_frozen_predictions([dict(train, is_l2_derived_thinning=True)], [same])
    with pytest.raises(ValueError, match="L0/L1"):
        sp.export_frozen_predictions([later], [same])
    with pytest.raises(ValueError, match="boolean"):
        sp.export_frozen_predictions([train], [dict(same, is_l2_derived_thinning=None)])
    train["window_id"] = "usgs_huc05_2023_2024_locked"
    conditional = "lamah_ce_2016_2017_locked"
    for window, reason in (("UNREGISTERED", "UNREGISTERED"), (conditional, "CONDITIONAL_SEALED")):
        with pytest.raises(ValueError, match=reason):
            sp.evaluate_scaling_protocol([train, dict(later, window_id=window)],
                                         strict_confirmation=True)
        with pytest.raises(ValueError, match=reason):
            sp.export_frozen_predictions([train], [dict(descriptor, window_id=window)],
                                         strict_confirmation=True)
    opts = dict(strict_confirmation=True, allow_conditional_windows=frozenset({conditional}))
    sp.evaluate_scaling_protocol([train, dict(later, window_id=conditional)], **opts)
    sp.export_frozen_predictions([train], [dict(descriptor, window_id=conditional)], **opts)


@pytest.mark.parametrize("source, registry", [
    ("UK National Highways WebTRIS raw reports", "webtris"), ("PeMS data", "pems"),
    ("USGS OGC HUC 05", "usgs"), ("LamaH-CE", "lamah"), ("Hub'Eau", "hubeau"),
    ("UK EA daily flow", "ukea"), ("EStreams", "estreams"), ("EPA AQS", "epa"),
    ("EEA air quality", "eea"), ("SimBench grid", "simbench"), ("TAMU loads", "tamu"),
    ("FeederBW measurements", "feederbw"),
])
def test_legacy_source_registry_names(source, registry):
    for key in ("source", "provider", "dataset", "panel", "panel_id"):
        assert el._station_key({key: source}, "735") == f"{registry}::735"
    assert el._station_key({}, f"{registry}::735") == f"{registry}::735"


@pytest.mark.parametrize("legacy, metadata, canonical", [
    ("USGS-001", dict(source="USGS OGC HUC 05 Ohio River Basin, 00060/00003"), "usgs::001"),
    ("usgs-001", {}, "usgs::001"),
    ("735", dict(source="UK National Highways WebTRIS raw reports"), "webtris::735"),
    (735, dict(dataset="webtris"), "webtris::735"),
])
def test_l0_station_overlap_rejected_by_both_scaling_entry_points(legacy, metadata, canonical):
    train, target = [dict(r, parent_group="shared", window_start="2022-01-01",
                          window_end="2022-12-31") for r in _transfer_pair()]
    train.update(level="L0", **metadata)
    assert el._station_key(train, legacy) == canonical
    for key in ("station_id", "physical_station_ids", "site_ids"):
        left = dict(train, **{key: legacy if key == "station_id" else [legacy]})
        right = dict(target, **{key: canonical if key == "station_id" else [canonical]})
        with pytest.raises(ValueError, match="Overlapping evaluation labels on shared physical"):
            sp.evaluate_scaling_protocol([left, right])
        del right["hit_index"]
        with pytest.raises(ValueError, match="Overlapping evaluation labels on shared physical"):
            sp.export_frozen_predictions([left], [right])


@pytest.mark.parametrize("field", ["dataset", "panel", "panel_id", "provider", "family"])
def test_mixed_tamu_quantities_rejected_by_both_scaling_entry_points(field):
    train, target = [dict(r, unit=u, ladder_id="F5_tamu", **{field: f"F5_tamu_{r['level']}"})
                     for r, u in zip(_transfer_pair(), ("MW", "pu"), strict=True)]
    train["level"] = "L0"
    with pytest.raises(ValueError, match="TAMU"):
        sp.evaluate_scaling_protocol([train, target])
    del target["hit_index"]
    with pytest.raises(ValueError, match="TAMU"):
        sp.export_frozen_predictions([train], [target])
    sp.export_frozen_predictions([train], [dict(target, ladder_id="F5_tamu_voltage")])


def test_freeze_strips_responses_and_rejects_them_as_predictors(monkeypatch):
    train = [dict(r, physical_cells=count) for r, count in
             zip(_sublinear([400, 1600, 3200]), [100, 200, 300], strict=True)]
    target = _sublinear([4000], held_out=True)[0]
    del target["hit_index"]
    fields = ("hit_index", "hit_index_grid", "first_hit_budget", "positive_hit_index", "errors",
              "climatology_passed", "climatology_hit", "no_hit", "sustained_hit_budget", "floor_hit",
              "nonmonotone_after_hit", "physical_errors", "standardized_errors", "physical_cells",
              "standardized_sites", "standardized_cells", "rmse", "sse", "cells", "flood_rmse",
              "equal_site_standardized_rmse", "unique_missing_patterns", "realized_mask",
              "val_rmse", "hit_rate", "first_hit_index", "sustained_hit_index",
              "validation_rows", "Y_val_raw", "mask_val", "dates_val_ns", "returned_mask",
              "quality_flags", "approved_clean_mask", "calendar_audit", "pagination_audit")
    for count in (100, 300):
        with pytest.raises(ValueError, match="physical_cells"):
            sp.export_frozen_predictions(train, [dict(target, physical_cells=count)],
                                         model_spec=dict(features=("log_n", "physical_cells")))
    for key in (*fields, "evaluation_labels"):
        for cls in MODELS:
            with pytest.raises(ValueError, match=key):
                cls(features=("log_n", key))
            with pytest.raises(ValueError, match=key):
                cls(group_effects=(key,))
    with pytest.raises(ValueError, match="physical_cells"):
        sp.evaluate_scaling_protocol(train + [dict(target, climatology_passed=True)],
                                     group_effects=("physical_cells",))

    original = sp._ScalingModel._design

    def checked_design(self, rows, *, fit=False):
        if not fit:
            assert all(set(row).isdisjoint((*fields, "evaluation_labels")) for row in rows)
        return original(self, rows, fit=fit)

    monkeypatch.setattr(sp._ScalingModel, "_design", checked_design)
    target["evaluation_labels"] = ["gauge-2022"]
    clean = sp.export_frozen_predictions(train, [target])
    dirty = dict(target, **dict.fromkeys(fields, 300))
    assert sp.export_frozen_predictions(train, [dirty]) == clean
    assert clean["predictions"][0]["evaluation_labels"] == target["evaluation_labels"]
    with pytest.raises(ValueError, match="evaluation labels"):
        sp.export_frozen_predictions([dict(train[0], evaluation_labels=["gauge-2022"])], [dirty])


def test_scoring_binds_window_membership_and_identity_even_with_same_target_id():
    train = dict(level="L0", parent_group="river", n_supported=100, is_l2_derived_thinning=False,
                 physical_station_ids=["usgs::001"], window_start="2018-01-01",
                 window_end="2018-12-31", window_id="2018", variable="q",
                 budgets=[5, 10, 20], hit_index=1)
    target = dict(train, level="L2", target_id="gauge", window_id="2022",
                  window_start="2022-01-01", window_end="2022-12-31",
                  physical_station_ids=["usgs::002", "usgs:001"], alias_components=["b", "a"],
                  evaluation_labels=["001-2022", "002-2022"], exposure_status="DEV_ONLY",
                  status="ok", unit="m3/s", ladder_id="river-flow", provider="usgs", domain="water")
    del target["hit_index"]
    frozen = sp.export_frozen_predictions([train], [target])
    pred = frozen["predictions"][0]
    assert pred["physical_station_ids"] == ["usgs::001", "usgs::002"]
    observed = dict(target, hit_index=1, physical_station_ids=pred["physical_station_ids"])
    assert sp.score_frozen_predictions(frozen, [observed])["metrics"]["path_a"]["n_hits"] == 1
    old = dict(observed, window_id="2018", window_start="2018-01-01", window_end="2018-12-31")
    with pytest.raises(ValueError, match="window_id"):
        sp.score_frozen_predictions(frozen, [old])
    for key, other in dict(window_id="2018", window_start="2018-01-01", window_end="2018-12-31",
                           physical_station_ids=["usgs::001"], alias_components=["a"],
                           evaluation_labels=["001-2018"], exposure_status="DEV_EXPOSED",
                           status="DEV_ONLY", unit="cfs", ladder_id="other", parent_group="other",
                           provider="other", domain="other", budgets=[5, 15, 20]).items():
        assert key in pred
        with pytest.raises(ValueError, match=key):
            sp.score_frozen_predictions(frozen, [{**observed, key: other}])
        with pytest.raises(ValueError, match=key):
            sp.score_frozen_predictions(frozen, [{k: v for k, v in observed.items() if k != key}])


def test_native_usgs_identity_is_frozen_before_fit_and_checked_at_scoring(monkeypatch):
    train, target = _transfer_pair()
    train.update(level="L0", parent_group="river", site_ids=["USGS-001"],
                 val_date_range=["2018-01-01", "2018-12-31"])
    target.update(parent_group="river", panel="usgs_huc05_L2_q", source="usgs",
                  val_start="2022-01-01", val_end="2022-12-31",
                  val_date_range=["2022-01-01", "2022-12-31"],
                  site_ids=np.array(["usgs::002", "usgs:001"]),
                  provider_ids=["usgs:101", None], reach_ids=[None, 45])
    del target["hit_index"]
    frozen = sp.export_frozen_predictions([train], [target])
    pred = frozen["predictions"][0]
    assert [pred["window_start"], pred["window_end"]] == target["val_date_range"]
    assert pred["physical_station_ids"] == ["usgs::001", "usgs::002"]
    assert pred["panel_id"] == target["panel"]
    assert pred["provider_ids"] == ["usgs::101"] and pred["reach_ids"] == ["45"]
    observed = dict(target, hit_index=1)
    reordered = dict(observed, site_ids=["USGS-001", "USGS-002"],
                     provider_ids=[None, "usgs::101"], reach_ids=["45", None])
    assert sp.score_frozen_predictions(frozen, [reordered])["metrics"]["path_a"]["n_hits"] == 1
    old = train["val_date_range"]
    for change in (dict(val_date_range=old, val_start=old[0], val_end=old[1]),
                   dict(val_date_range=old), dict(val_start=old[0]), dict(val_end=old[1]),
                   dict(site_ids=["usgs::003", "usgs::001"]), dict(panel="usgs_huc06_L2_q"),
                   dict(provider_ids=["usgs:102", None]), dict(reach_ids=[None, 46])):
        with pytest.raises(ValueError, match="window_|physical_station_ids|panel_id|provider_ids|reach_ids"):
            sp.score_frozen_predictions(frozen, [{**observed, **change}])

    monkeypatch.setattr(sp, "_fit_models", lambda *a, **kw: pytest.fail("Fit before identity check"))
    for key, value in dict(window_start=old[0], window_end=old[1], panel_id="other",
                           physical_station_ids=["usgs::001"]).items():
        with pytest.raises(ValueError, match=key):
            sp.export_frozen_predictions([train], [dict(target, **{key: value})])
        with pytest.raises(ValueError, match=key):
            sp.score_frozen_predictions(frozen, [dict(observed, **{key: value})])


def test_nested_freeze_compares_held_targets_to_all_lower_panel_stations():
    train, target = _transfer_pair()
    common = dict(parent_group="river", provider="usgs", variable="q",
                  window_start="2018-01-01", window_end="2018-12-31")
    train.update(common, site_ids=["USGS-001", "002"], held_site_ids=["002"])
    target.update(common, held_site_ids=["003"])
    frozen = sp.export_frozen_predictions([train], [target])
    assert frozen["predictions"][0]["physical_station_ids"] == ["usgs::003"]
    with pytest.raises(ValueError, match="evaluation labels"):
        sp.export_frozen_predictions([train], [dict(target, held_site_ids=["usgs:001"])])
    unavailable = dict(train, site_ids=["003"], held_site_ids=["003"], unestimable_service=True)
    with pytest.raises(ValueError, match="evaluation labels"):
        sp.export_frozen_predictions([train, unavailable], [target])


def test_score_uses_frozen_absolute_threshold_for_raw_errors():
    train = dict(level="L0", parent_group="train", n_supported=100,
                 budgets=[5, 10, 20], is_l2_derived_thinning=False, hit_index=1)
    target = dict(level="L2", parent_group="held", n_supported=200, target_id="a",
                  budgets=[5, 10, 20], is_l2_derived_thinning=False, eps_abs=.25)
    frozen = sp.export_frozen_predictions([train], [target])
    observed = dict(target, errors=[.4, .2, .1], eps_ratio=.25, baseline_scale=1.)
    del observed["eps_abs"]
    expected = -frozen["predictions"][0]["models"]["path_a"]["log_probabilities"][1]
    for row in (observed, dict(target, errors=[.4, .2, .1]),
                dict(observed, errors=[.25 + 1e-13, .2, .1], eps_ratio=.25 + 2e-13)):
        scores = sp.score_frozen_predictions(frozen, [row])
        assert scores["metrics"]["path_a"]["proper_log_score"] == pytest.approx(expected)
    for change in (dict(eps_ratio=.45), dict(baseline_scale=2.), dict(eps_abs=.45)):
        with pytest.raises(ValueError, match="eps_abs"):
            sp.score_frozen_predictions(frozen, [{**observed, **change}])


def _service_target():
    return dict(target_id="T", row_id="r", panel_id="p", fold_id="f", parent_group="held",
                level="L2", variable="q", window_start="2022-01-01", window_end="2022-12-31",
                is_l2_derived_thinning=False, placement="P2_phys", rotation=0,
                metric="standardized", endpoint="first_hit", raw_roster_count=9,
                n_candidates=5, installation_capacity=5, n_supported=6,
                held_site_ids=[5], supported_site_ids=list(range(6)),
                installation_order=[4, 3, 2, 1, 0], descriptor_sha256="d" * 64,
                mask_rule_id="observed", partition_commitment_sha256="a" * 64,
                zero_anchor=0, budgets=[0, 1, 2, 5], effective_budgets=[1, 2, 5],
                eps_ratio=.5, baseline_scale=2., standardized_baseline_scale=1.)


def test_service_projection_selects_matching_curve_and_training_scale():
    dual = dict(_service_target(), physical_errors=[2., .4, .3, .2],
                standardized_errors=[1., .8, .7, .6])
    for metric, curve, scale, hit in [
        ("physical", "physical_errors", 2., 0),
        ("standardized", "standardized_errors", 1., None),
        ("equal_site_standardized", "standardized_errors", 1., None),
    ]:
        row = dict(dual, metric=metric)
        projected = sp.project_service_curve(row, metric)
        assert projected["errors"] == row[curve] and projected["baseline_scale"] == scale
        assert sp._observation(row, "first_hit")["hit_index"] == hit
        close = np.array(row[curve]) + 1e-13
        assert sp.project_service_curve(dict(row, errors=close), metric)["errors"] == row[curve]
        with pytest.raises(ValueError, match=curve):
            sp.project_service_curve(dict(row, errors=close + .01), metric)
        with pytest.raises(ValueError, match=curve):
            sp.project_service_curve({k: v for k, v in row.items() if k != curve}, metric)
        assert row["baseline_scale"] == 2. and "errors" not in row
    row = dual
    with pytest.raises(ValueError, match="standardized_baseline_scale"):
        sp.project_service_curve({k: v for k, v in row.items() if k != "standardized_baseline_scale"})
    for invalid in (0., -1., np.inf, np.nan, None):
        with pytest.raises(ValueError, match="baseline_scale"):
            sp.project_service_curve(dict(row, metric="physical", baseline_scale=invalid), "physical")
        with pytest.raises(ValueError, match="baseline_scale"):
            sp.project_service_curve(dict(row, standardized_baseline_scale=invalid))
    with pytest.raises(ValueError, match="metric"):
        sp.project_service_curve(row, "other")


def test_split_dual_service_curves_preserves_physical_alias_and_scales():
    row = dict(_service_target(), physical_errors=[2., .4, .3, .2],
               standardized_errors=[1., .8, .7, .6])
    del row["metric"]
    row["errors"] = row["physical_errors"]
    curves = [dict(row, rotation=i, placement=p)
              for i in range(3) for p in ("P2_phys", "P2_std", "MI", "random", "P2_std__true_std_cv")]
    services = sp.split_canonical_service_curves(curves)
    for raw, first, second in zip(curves, services[::2], services[1::2], strict=True):
        assert (first["metric"], first["errors"], first["eps_abs"]) == (
            "physical", raw["physical_errors"], 1.)
        assert (second["metric"], second["errors"], second["eps_abs"]) == (
            "equal_site_standardized", raw["standardized_errors"], .5)
        assert sp.project_service_curve(first, "physical") == first
        assert sp.project_service_curve(second, "standardized") == second
    with pytest.raises(ValueError, match="Conflicting errors and physical_errors"):
        sp.project_service_curve(dict(row, errors=row["standardized_errors"]), "standardized")
    with pytest.raises(ValueError, match="Dual curves require standardized_baseline_scale"):
        sp.project_service_curve({k: v for k, v in row.items() if k != "standardized_baseline_scale"},
                                 "equal_site_standardized")


def test_single_service_record_cannot_be_relabelled():
    dual = dict(physical_errors=[1., .25, .18], standardized_errors=[1., .8, .6],
                baseline_scale=1., standardized_baseline_scale=1.)
    physical = sp.project_service_curve(dual, "physical")
    standard = sp.project_service_curve(dual, "standardized")
    for metric in ("standardized", "equal_site_standardized"):
        with pytest.raises(ValueError, match="Cannot reproject labelled physical record as "
                                             "equal_site_standardized"):
            sp.project_service_curve(physical, metric)
        with pytest.raises(ValueError, match="Cannot project unlabelled record with generic errors"):
            sp.project_service_curve(dict(errors=physical["errors"], baseline_scale=1.), metric)
        assert sp.project_service_curve(dict(standard, metric="standardized"), metric) == standard
    with pytest.raises(ValueError, match="Cannot reproject labelled equal_site_standardized record as physical"):
        sp.project_service_curve(dict(dual, metric="standardized"), "physical")


def test_standardized_descriptor_scale_cannot_relabel_unlabelled_errors():
    descriptor = dict(baseline_scale=2., standardized_baseline_scale=1.)
    dual = dict(descriptor, physical_errors=[2., .4], standardized_errors=[1., .8])
    physical = sp.project_service_curve(dual)
    metric = "equal_site_standardized"
    with pytest.raises(ValueError, match="^Cannot project unlabelled record with generic errors as "
                                         "equal_site_standardized without standardized_errors$"):
        sp.project_service_curve({**descriptor, **physical}, metric)
    assert sp.project_service_curve(descriptor, metric) == dict(metric=metric, baseline_scale=1.)
    standard = sp.project_service_curve(dual, metric)
    assert standard == dict(metric=metric, baseline_scale=1., errors=dual["standardized_errors"])
    assert sp.project_service_curve(standard, metric) == standard


def test_freeze_separates_unavailable_training_services_from_zero_hits_and_censoring():
    train, target = _transfer_pair()
    train = dict(train, metric="standardized", eps_ratio=.5, baseline_scale=1.,
                 effective_budgets=[1, 2], errors=[1., .4, .2], physical_cells=0)
    del train["hit_index"]
    target = dict(target, metric="standardized", eps_ratio=.5, baseline_scale=1.)
    rows = [dict(train, unestimable_service=True), train, dict(train, standardized_sites=0),
            dict(train, errors=[.4, .3, .2]), dict(train, errors=[1., None, .2]),
            dict(train, errors=[1., .8, .6]), dict(train, errors=[1., np.inf, .2])]
    fold = sp.export_frozen_predictions(rows, [target])["fold"]
    assert (fold["train_total_count"], fold["train_estimable_count"], fold["train_unestimable_count"]) == (7, 3, 4)
    assert fold["train_unestimable_indices"] == [0, 2, 4, 6]
    assert fold["train_zero_hit_indices"] == [3]
    assert fold["train_indices"] == [1, 5]
    with pytest.raises(ValueError, match="No estimable positive-grid training observations remain"):
        sp.export_frozen_predictions([rows[0], rows[3]], [target])


def test_unavailable_curve_still_requires_frozen_identity_threshold_and_grid():
    train = [dict(_transfer_pair()[0], metric="standardized")]
    target = _service_target()
    frozen = sp.export_frozen_predictions(train, [target])
    errors = [1., None, np.nan, np.inf]
    row = dict(target, errors=errors, standardized_errors=list(errors))
    result = sp.score_frozen_predictions(frozen, [row])
    assert result["unestimable_indices"] == [0]
    assert result["n_estimable"] == result["n_scored"] == result["n_zero_hits"] == 0
    flagged = dict(target, errors=[.4] * 4, unestimable_service=True,
                   unestimable_reason="no_observed_validation_targets")
    assert sp.score_frozen_predictions(frozen, [flagged])["unestimable_indices"] == [0]
    with pytest.raises(ValueError, match="expected_freeze_sha256"):
        sp.score_frozen_predictions(frozen, [row], expected_freeze_sha256="0" * 64)
    for key, value in dict(rotation=1, descriptor_sha256="b" * 64, eps_abs=.25,
                           standardized_baseline_scale=2., budgets=[0, 1, 3, 5],
                           effective_budgets=[1, 3, 5]).items():
        with pytest.raises(ValueError, match=key.removeprefix("standardized_")):
            sp.score_frozen_predictions(frozen, [dict(row, **{key: value})])
    with pytest.raises(ValueError, match="metric"):
        sp.score_frozen_predictions(frozen, [dict(target, metric="physical", errors=errors)])
    with pytest.raises(ValueError, match="budget"):
        sp.score_frozen_predictions(frozen, [dict(target, errors=errors[:-1])])
    for alias in (errors[:-1], [1., .9, np.nan, np.inf], [1., np.nan, np.nan, np.inf]):
        with pytest.raises(ValueError, match="Conflicting errors and standardized_errors"):
            sp.project_service_curve(dict(row, errors=alias))


def test_unavailable_service_is_specific_to_the_projected_metric():
    row = dict(physical_errors=[2., 1.], standardized_errors=[1., .5],
               baseline_scale=2., standardized_baseline_scale=1., eps_ratio=.5)
    for cells, sites in [(0, 1), (1, 0)]:
        physical, standard = sp.split_canonical_service_curves(
            [dict(row, physical_cells=cells, standardized_sites=sites)])
        for record, count in [(physical, cells), (standard, sites)]:
            assert record.get("unestimable_service", False) == (count == 0)
            if not count:
                assert record["unestimable_reason"] == "no_observed_validation_targets"


def test_suite_retains_estimable_outcomes_with_an_unavailable_slice():
    train = [dict(_transfer_pair()[0], metric=m, eps_ratio=.5, placement="P2_phys")
             for m in ("physical", "standardized")]
    targets = [dict(_service_target(), target_id=f"T{i}", rotation=i) for i in range(3)]
    for target in targets:
        del target["metric"]
    frozen = sp.export_frozen_predictions_suite(train, sp.split_canonical_service_curves(targets))
    physical = [[2., 1.8, 1.7, 1.6], [2., None, .5, .3], [.5, .4, .3, .2]]
    curves = [dict(t, physical_errors=p, errors=list(p), physical_cells=8,
                   standardized_errors=[None] * 4, standardized_sites=0)
              for t, p in zip(targets, physical, strict=True)]
    outcomes = sp.build_outcome_records({"canonical_curves": curves}, {}, eps_ratios=(.5,))
    incomplete = outcomes[2]
    assert incomplete["unestimable_service"] and not incomplete.get("no_hit")
    assert incomplete["unestimable_reason"] == "incomplete_validation_curve"
    assert incomplete["errors"] == physical[1] and incomplete["physical_cells"] == 8
    report = sp.score_frozen_predictions_suite(frozen, outcomes)
    assert (report["n_targets"], report["n_estimable"], report["n_unestimable"],
            report["n_zero_hits"], report["n_scored"]) == (6, 2, 4, 1, 1)
    assert report["unestimable_indices"] == [1, 3, 4, 5]
    measured, unavailable = report["slices"]
    assert measured["folds"][0]["test_indices"] == [0]
    assert measured["unestimable_indices"] == [1]
    assert measured["climatology_hit_indices"] == [2]
    model = frozen["slices"][0]["predictions"][0]["models"]["path_a"]
    assert measured["metrics"]["path_a"]["proper_log_score"] == pytest.approx(
        -model["log_probabilities"][-1])
    assert unavailable["n_unestimable"] == 3 and unavailable["n_scored"] == 0
    assert unavailable["metrics"]["path_a"]["n_observations"] == 0
    assert unavailable["metrics"]["path_a"]["proper_log_score"] is None


def test_labelled_dual_outcome_can_repeat_the_frozen_standardized_scale():
    train = [dict(_transfer_pair()[0], metric="standardized")]
    target = dict(_service_target(), baseline_scale=1.)
    del target["standardized_baseline_scale"]
    frozen = sp.export_frozen_predictions(train, [target])
    standard = [1., .8, .7, .6]
    physical = [1., .4, .3, .2]
    row = dict(target, physical_errors=physical, standardized_errors=standard, errors=standard)
    assert sp.score_frozen_predictions(frozen, [row])["metrics"]["path_a"]["n_hits"] == 0
    with pytest.raises(ValueError, match="Conflicting errors and standardized_errors"):
        sp.score_frozen_predictions(frozen, [dict(row, errors=physical)])
    with pytest.raises(ValueError, match="baseline_scale"):
        sp.score_frozen_predictions(frozen, [dict(row, baseline_scale=2.)])


def test_freeze_requires_aligned_labels_thresholds_and_placements():
    train = _transfer_pair()[0]
    target = _service_target()
    labelled = dict(train, metric="equal_site_standardized", eps_ratio=.5, placement="P2_phys")
    for changed, key in [(train, "metric"), (dict(labelled, metric="physical"), "metric"),
                         (dict(labelled, eps_ratio=.25), "eps_ratio"),
                         (dict(labelled, placement="MI"), "placement")]:
        with pytest.raises(ValueError, match=key):
            sp.export_frozen_predictions([changed], [target])
    for key, value in (("metric", "physical"), ("eps_ratio", .25), ("placement", "MI")):
        with pytest.raises(ValueError, match="export_frozen_predictions_suite"):
            sp.export_frozen_predictions([labelled], [target, {**target, key: value}])
        with pytest.raises(ValueError, match="matching training"):
            sp.export_frozen_predictions_suite([labelled], [target, {**target, key: value}])


def test_freeze_projects_service_before_scoring_and_ignores_hidden_responses(monkeypatch):
    train = [dict(_transfer_pair()[0], metric=metric, eps_ratio=.5, placement="P2_phys")
             for metric in ("physical", "equal_site_standardized")]
    target = _service_target()
    physical = dict(target, target_id="P", metric="physical")
    frozen = sp.export_frozen_predictions_suite(train, [target, physical])
    digest = frozen["freeze_sha256"]
    std, phys = sp.verify_frozen_predictions(frozen, expected_freeze_sha256=digest)
    assert (std["metric"], std["baseline_scale"], std["eps_abs"]) == (
        "equal_site_standardized", 1., .5)
    assert (phys["metric"], phys["baseline_scale"], phys["eps_abs"]) == ("physical", 2., 1.)
    hidden = dict(errors=[3.] * 4, physical_errors=[0.] * 4, standardized_errors=[2.] * 4,
                  hit_index=3, physical_cells=11, standardized_cells=9, mask_val=[False])
    dirty = sp.export_frozen_predictions_suite(train, [dict(t, **hidden) for t in (target, physical)])
    assert json.dumps(dirty).encode() == json.dumps(frozen).encode()
    assert all(hidden.keys().isdisjoint(p) for p in sp.verify_frozen_predictions(dirty))

    curves = dict(physical_errors=[2., .4, .3, .2], standardized_errors=[1., .8, .7, .6])
    observed = [dict(target, metric="equal_site_standardized", **curves), dict(physical, **curves)]
    monkeypatch.setattr(sp, "_fit_models", lambda *a, **k: pytest.fail("refitted"))
    scores = sp.score_frozen_predictions_suite(frozen, observed[::-1], expected_freeze_sha256=digest)
    for score, pred, index in zip(scores["slices"], [std, phys], [-1, 0], strict=True):
        assert all(m["n_hits"] == int(index == 0) for m in score["metrics"].values())
        expected = -pred["models"]["path_a"]["log_probabilities"][index]
        assert score["metrics"]["path_a"]["proper_log_score"] == pytest.approx(expected)
    with pytest.raises(ValueError, match="expected_freeze_sha256"):
        sp.score_frozen_predictions_suite(frozen, observed, expected_freeze_sha256="0" * 64)
    with pytest.raises(ValueError, match="Invalid freeze_sha256"):
        sp.score_frozen_predictions_suite(dict(frozen, slices=frozen["slices"][::-1]), observed)
    altered = json.loads(json.dumps(frozen))
    del altered["freeze_sha256"]
    altered["slices"][0]["predictions"][0]["rotation"] = 2
    altered["freeze_sha256"] = sp.canonical_sha256(altered)
    with pytest.raises(ValueError, match="Invalid freeze_sha256"):
        sp.verify_frozen_predictions(altered, expected_freeze_sha256=altered["freeze_sha256"])
    with pytest.raises(ValueError, match="Invalid freeze_sha256"):
        sp.score_frozen_predictions_suite(altered, observed)
    with pytest.raises(ValueError, match="Missing outcomes"):
        sp.score_frozen_predictions_suite(frozen, observed[1:])
    with pytest.raises(ValueError, match="Unexpected outcome"):
        sp.score_frozen_predictions_suite(frozen, [*observed, dict(observed[0], eps_ratio=.25)])
    with pytest.raises(ValueError, match="standardized_errors"):
        sp.score_frozen_predictions_suite(frozen, [dict(observed[0], errors=curves["physical_errors"]),
                                                   observed[1]])
    with pytest.raises(ValueError, match="metric"):
        sp.score_frozen_predictions(frozen["slices"][0], [dict(observed[0], metric="physical")])
    with pytest.raises(ValueError, match="raw errors"):
        sp.score_frozen_predictions_suite(frozen, [dict(target, hit_index=0), observed[1]])
    zero = dict(observed[0], standardized_errors=[.5, .8, .7, .6])
    scored = sp.score_frozen_predictions_suite(frozen, [zero, observed[1]])
    assert scored["slices"][0]["climatology_hit_indices"] == [0]


def test_target_ids_and_composite_service_keys_are_unique_and_ordered():
    train = [dict(_transfer_pair()[0], metric="equal_site_standardized")]
    target = _service_target()
    anonymous = {k: v for k, v in target.items() if k != "target_id"}
    for left, right in [(target, target), (target, dict(target, rotation=1)),
                        (anonymous, dict(anonymous, metric="equal_site_standardized"))]:
        with pytest.raises(ValueError, match="Duplicate target identity in frozen prediction export"):
            sp.export_frozen_predictions(train, [left, right])
    with pytest.raises(ValueError, match="metric"):
        sp.export_frozen_predictions(train, [target, {k: v for k, v in anonymous.items() if k != "metric"}])
    targets = [anonymous, dict(anonymous, rotation=1)]
    frozen = sp.export_frozen_predictions(train, targets)
    rows = [dict(t, standardized_errors=[1., .4, .3, .2]) for t in targets]
    for invalid in (rows[:1], rows + rows[:1], rows[::-1], [rows[0], rows[0]]):
        with pytest.raises(ValueError, match="one outcome|rotation"):
            sp.score_frozen_predictions(frozen, invalid)


def test_labelled_absolute_threshold_requires_zero_and_uses_frozen_scale():
    train = [dict(_transfer_pair()[0], metric="physical")]
    target = dict(_service_target(), metric="physical", eps_abs=1.)
    del target["eps_ratio"], target["effective_budgets"]
    frozen = sp.export_frozen_predictions(train, [target])
    row = dict(target, physical_errors=[2., 1., .5, .3])
    result = sp.score_frozen_predictions(frozen, [row])
    assert result["metrics"]["path_a"]["n_hits"] == 1
    grid_only = dict(target, effective_budgets=target["budgets"][1:])
    del grid_only["budgets"]
    assert sp.export_frozen_predictions(train, [grid_only]) == frozen
    with pytest.raises(ValueError, match="baseline_scale"):
        sp.score_frozen_predictions(frozen, [dict(row, baseline_scale=3.)])
    with pytest.raises(ValueError, match="eps_ratio"):
        sp.score_frozen_predictions(frozen, [dict(row, eps_ratio=.5)])
    positive = dict(target, budgets=[1, 2, 5], zero_anchor=None)
    unanchored = sp.export_frozen_predictions(train, [positive])
    with pytest.raises(ValueError, match="zero-sensor"):
        sp.score_frozen_predictions(unanchored, [dict(positive, physical_errors=[1., .5, .3])])


def test_scoring_binds_service_identity_and_external_digest():
    target = _service_target()
    train = [dict(_transfer_pair()[0], metric="equal_site_standardized")]
    frozen = sp.export_frozen_predictions(train, [target])
    row = dict(target, eps_abs=.5, standardized_errors=[1., .8, .7, .6])
    assert sp.score_frozen_predictions(frozen, [row])["metrics"]["path_a"]["n_hits"] == 0
    changed = dict(fold_id="other", row_id="s", endpoint="sustained_hit", placement="P2_std",
                   is_l2_derived_thinning=True,
                   raw_roster_count=10, installation_capacity=6, held_site_ids=[4],
                   supported_site_ids=list(range(5)), installation_order=list(range(5)),
                   descriptor_sha256="e" * 64, mask_rule_id="all", partition_commitment_sha256="b" * 64,
                   eps_ratio=.4, eps_abs=.4, standardized_baseline_scale=2.,
                   budgets=[0, 1, 3, 5], effective_budgets=[1, 3, 5])
    for key, value in changed.items():
        with pytest.raises(ValueError, match=key.removeprefix("standardized_")):
            sp.score_frozen_predictions(frozen, [dict(row, **{key: value})])
    for key in ("metric", "held_site_ids", "installation_order", "eps_ratio", "descriptor_sha256"):
        with pytest.raises(ValueError, match=key):
            sp.score_frozen_predictions(frozen, [{k: v for k, v in row.items() if k != key}])
    with pytest.raises(ValueError, match="boolean is_l2_derived_thinning"):
        sp.score_frozen_predictions(frozen, [dict(row, is_l2_derived_thinning=0)])

    replacement = sp.export_frozen_predictions(train, [target], model_spec=dict(l2_reg=.3))
    assert sp.score_frozen_predictions(replacement, [row])["freeze_sha256"] != frozen["freeze_sha256"]
    for payload in (replacement, dict(replacement, endpoint="sustained_hit")):
        with pytest.raises(ValueError, match="expected_freeze_sha256"):
            sp.score_frozen_predictions(payload, [row], expected_freeze_sha256=frozen["freeze_sha256"])


def test_prospective_freeze_blind_bytes_and_scoring_without_refit(monkeypatch):
    train = _sublinear(np.geomspace(256, 500000, 16))
    targets = _sublinear([400, 1600, 3200, 560000], held_out=True)
    for i, row in enumerate(targets):
        row.update(target_id=f"panel-{i}", zero_anchor=0, eps_ratio=.5, baseline_scale=1.)
        del row["hit_index"]
    targets[1]["budgets"] = [1, 2, 5, 10, 20, 40]
    spec = dict(group_effects=("parent_group",), l2_reg=.15)

    def panel_with_labels(hits):
        return [dict(row, errors=[.25 if b == hit else 1. for b in [0, *row["budgets"]]])
                for row, hit in zip(targets, hits, strict=True)]

    def freeze(panel):
        descriptors = [{k: v for k, v in row.items() if k != "errors"} for row in panel]
        return sp.export_frozen_predictions(train, descriptors, model_spec=spec)

    observed = panel_with_labels([0, 10, 20, None])
    perturbed = panel_with_labels([40, None, 0, 5])
    frozen, second = freeze(observed), freeze(perturbed)
    assert json.dumps(frozen, allow_nan=False).encode() == json.dumps(second, allow_nan=False).encode()
    assert frozen["freeze_sha256"] == second["freeze_sha256"]
    body = {k: v for k, v in frozen.items() if k != "freeze_sha256"}
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), allow_nan=False)
    assert sha256(canonical.encode()).hexdigest() == frozen["freeze_sha256"]
    assert len(frozen["predictions"]) == 4
    assert set(frozen["models"]) == {
        "path_a", "path_a_common_size_prior", "path_b", "path_b_capacity_size",
        "null_const_frac", "null_const_count", "null_size_only",
        "null_size_only_hazard", "null_size_only_hazard_matched_reg",
        "null_size_only_common_size_prior"}
    for pred, row in zip(frozen["predictions"], targets, strict=True):
        assert pred["effective_budgets"] == row["budgets"]
        assert pred["models"].keys() == frozen["models"].keys()
        for p in pred["models"].values():
            assert len(p["probabilities"]) == len(row["budgets"])
            assert sum(p["probabilities"]) + p["no_hit_probability"] == pytest.approx(1.)
            assert np.isfinite(p["expected_log_budget"])
    reference = sp.evaluate_scaling_protocol(train + observed, **spec)
    monkeypatch.setattr(sp._ScalingModel, "fit", lambda *a, **k: pytest.fail("refitted"))
    monkeypatch.setattr(sp._IntervalModel, "_log_probabilities",
                        lambda *a, **k: pytest.fail("recomputed predictions"))
    restored = json.loads(json.dumps(frozen))
    scores = sp.score_frozen_predictions(restored, observed)
    assert scores["climatology_hit_indices"] == [0]
    assert scores["folds"][0]["test_indices"] == [1, 2, 3]
    assert scores["metrics"] == reference["metrics"]
    assert scores["deltas"] == reference["deltas"]
    for m in scores["metrics"].values():
        assert (m["n_observations"], m["n_hits"]) == (3, 2)
        assert m["mean_log_likelihood"] == -m["proper_log_score"]
        assert abs(m["calibration_gap"]) <= 1 and 0 <= m["achievability_brier"] <= 1
        assert m["log_budget_rmse"] >= m["log_budget_mae"] >= 0.
    assert sp.score_frozen_predictions(frozen, perturbed)["metrics"] != scores["metrics"]
    assert sp.score_frozen_predictions(frozen, panel_with_labels([0] * 4))["metrics"] == {}
    assert restored == frozen
    with pytest.raises(ValueError, match="target_id"):
        sp.score_frozen_predictions(frozen, observed[::-1])
    with pytest.raises(ValueError, match="eps_ratio"):
        sp.score_frozen_predictions(frozen, [dict(observed[0], eps_ratio=.9), *observed[1:]])
    with pytest.raises(ValueError, match="n_supported"):
        sp.score_frozen_predictions(frozen, [dict(observed[0], n_supported=3), *observed[1:]])
    wrong = sp.extract_first_hit_outcome(targets[0]["budgets"], [1.] * 6, .25, 1.)
    with pytest.raises(ValueError, match="eps_abs"):
        sp.score_frozen_predictions(frozen, [dict(wrong, target_id="panel-0"), *observed[1:]])
    with pytest.raises(ValueError, match="one outcome"):
        sp.score_frozen_predictions(frozen, observed[1:])
    restored["predictions"][0]["models"]["path_a"]["probabilities"][0] += .1
    for tampered in (restored, dict(frozen, endpoint="sustained_hit"), body):
        with pytest.raises(ValueError, match="freeze_sha256"):
            sp.score_frozen_predictions(tampered, None)


def test_audit_hpc_aliases_and_exposure_synthetic(tmp_path):
    # Create miniature synthetic HPC cache layout covering EPA overlap, TAMU MW vs pu, and PeMS raw files
    epa_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache_external"
    epa_hist_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache"
    tamu_dir = tmp_path / "sensing-compressibility-node007/data/path_b_cache_fullscale"
    pems_raw = tmp_path / "sensing-compressibility-v2/data/pems"
    for d in (epa_dir, epa_hist_dir, tamu_dir, pems_raw):
        d.mkdir(parents=True, exist_ok=True)

    dates = pd.date_range("2019-01-01", periods=4, freq="YE")
    registry = tmp_path / "data/v2_splits" / ah.EPA_PROSPECTIVE / "meta.json"
    registry.parent.mkdir(parents=True)
    registry.write_text(json.dumps({"site_ids": ["06-001-0001", "06-001-0002"]}), encoding="utf-8")
    with (epa_dir / "epa_hourly_pm25_california_L0_site_mean_c050_gap720_gmt_20180101_20241231.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["06-001-0001", "06-001-0002"], "dates": dates}, fh)
    with (epa_dir / "epa_hourly_pm25_us_L2_site_mean_c050_gap720_gmt_20180101_20241231.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 3)), "station_ids": ["06-001-0001", "06-001-0002", "36-001-0001"], "dates": dates}, fh)
    with (epa_hist_dir / "epa_us_multiyear_N689.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["06-001-0001", "36-001-0001"], "dates": dates[:2]}, fh)
    with (tamu_dir / "tamu_full2016_N1125.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["bus1", "bus2"], "unit": "MW"}, fh)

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
    assert report["harmonization_checks"]["tamu_naive_single_ladder"]["passed"] is True
    assert report["harmonization_checks"]["simbench_feederbw_guard"]["passed"] is True
    assert report["pems_raw_cutoff_invariance"]["status"] == "ok"
    # Mixed TAMU quantities fail on a single ladder_id and pass only with distinct quantity ladder_ids.
    with (tamu_dir / "tamu_voltage_full2016_N2000.pkl").open("wb") as fh:
        pickle.dump({"Y": np.zeros((4, 2)), "station_ids": ["bus1", "bus3"], "unit": "pu"}, fh)
    mixed_report = ah.audit_hpc(tmp_path)
    assert mixed_report["harmonization_checks"]["tamu_naive_single_ladder"]["passed"] is False
    assert mixed_report["harmonization_checks"]["tamu_split_quantity_ladders"]["passed"] is True



def _write_panel(root, pid, obj):
    path = root / next(rel for name, *_, rel in ah.CACHE_SPECS if name == pid)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(pickle.dumps(obj, protocol=5))
    return path


@pytest.mark.parametrize("family, provider, networks", [
    ("F6", "simbench", ("simbench_L0", "simbench_L1", "simbench_L2")),
    ("F5", "tamu", ("tamu_load_N1125", "tamu_voltage_N2000", "tamu_voltage_N10000")),
])
def test_audit_electrical_bus_numbers_are_local_to_network(tmp_path, family, provider, networks):
    for i in range(3):
        panel = f"{family}_{provider}_L{i}"
        _write_panel(tmp_path, panel, dict(coords=pd.DataFrame({"bus_id": [1, 2]}, index=[9, 8])))
    result = ah.audit_hpc(tmp_path)
    panels = [p for p in result["panels"] if p["exists"]]
    for network, panel in zip(networks, panels, strict=True):
        assert panel["sample_station_ids"] == [f"{network}::bus_1", f"{network}::bus_2"]
    summary = result["alias_crosswalk_summary"][family]
    assert summary["total_unique_alias_components"] == 6
    for pair in summary["pairwise_overlap"].values():
        assert pair["shared_station_ids"] == pair["shared_alias_components"] == 0


@pytest.mark.parametrize("protocol", [4, 5])
def test_selective_reader_never_reads_signal_or_graph_bytes(tmp_path, monkeypatch, protocol):
    # Exercise short framed, ordinary, and unframed buffers, including sparse graph components.
    rng = np.random.default_rng(62)
    sparse = csr_matrix(rng.normal(size=(7, 7)))
    matrices = dict(X=rng.normal(size=(5000, 2)), X_raw=rng.normal(size=(5, 2)).astype("f4"),
                    Y=rng.normal(size=(30, 2)), Y_raw=rng.normal(size=(3, 2)),
                    total_load_mw=rng.normal(size=5), L_std=rng.normal(size=(2, 2)),
                    W_corr=rng.normal(size=(2, 2)))
    coords = pd.DataFrame({"latitude": [32., 33.], "longitude": [-115., -117.]}, index=["a", "b"])
    cache = dict(matrices, coords=coords, dates=pd.Series(pd.date_range("2022", periods=4, freq="YE")),
                 W_dist=sparse, W_layer5=[sparse], meta={"unit": "ug/m3"})
    data = pickle.dumps(cache, protocol=protocol)
    spans = []
    for arr in [*matrices.values(), sparse.data, sparse.indices, sparse.indptr]:
        start = data.index(arr.tobytes())
        spans.append((start, start + arr.nbytes))

    class GuardedStream(io.BytesIO):
        def read(self, n=-1):
            left = self.tell()
            right = len(data) if n < 0 else left + n
            if any(left < end and right > begin for begin, end in spans):
                pytest.fail("Read a sealed buffer")
            return super().read(n)

        def readinto(self, buf):
            pytest.fail("Unexpected eager readinto")

    path = tmp_path / "panel.pkl"
    path.write_bytes(data)

    def open_unbuffered(self, mode, buffering=-1):
        assert mode == "rb" and buffering == 0
        return GuardedStream(data)

    monkeypatch.setattr(Path, "open", open_unbuffered)
    info, rows = ah.inspect_cache_metadata(path, "F3_epa_L2", "F3", "epa", "L2")
    assert info["status"] == "ok" and info["metadata_source"] == "selective_pickle"
    assert info["payload_buffers_skipped"] and info["sealed_payload_untouched"]
    assert info["post_cutoff_values_read"] is False
    assert info["shape"] == [5000, 2] and info["unit"] == "ug/m3"
    assert info["date_start"].startswith("2022-12-31") and info["date_end"].startswith("2025-12-31")
    assert [(r["station_id"], r["lat"], r["lon"]) for r in rows] == [
        ("a", 32., -115.), ("b", 33., -117.)]


def _payload_must_not_run():
    pytest.fail("Payload constructor ran")


class _UnsupportedSignal:
    def __reduce__(self):
        return _payload_must_not_run, ()


def test_sidecar_precedence_and_unsupported_signal(tmp_path, monkeypatch):
    path = _write_panel(tmp_path, "F3_epa_L2", dict(X=_UnsupportedSignal()))
    args = path, "F3_epa_L2", "F3", "epa", "L2"
    info, rows = ah.inspect_cache_metadata(*args)
    assert info["status"] == "unresolved_requires_static_metadata" and rows == []
    sidecar = path.with_suffix(".meta.json")
    sidecar.write_text(json.dumps(dict(station_ids=["x", "y"], T=12, N=2,
                                       temporal_scope="2022-01-01..2024-12-31")), encoding="utf-8")
    original = Path.open

    def fail_on_cache(p, *a, **kw):
        if p == path:
            pytest.fail("Opened a cache with a complete sidecar")
        return original(p, *a, **kw)

    monkeypatch.setattr(Path, "open", fail_on_cache)
    info, rows = ah.inspect_cache_metadata(*args)
    assert info["metadata_source"] == "sidecar" and info["shape"] == [12, 2]
    assert info["date_end"] == "2024-12-31" and len(rows) == 2


@pytest.mark.parametrize("sidecar", ["null", "[]", "{"])
def test_invalid_json_sidecars_fall_back_to_static_axes(tmp_path, sidecar):
    frame = pd.DataFrame(np.ones((4, 2)), columns=["s1", "s2"], index=pd.date_range("2022", periods=4))
    path = _write_panel(tmp_path, "F3_epa_L0", frame)
    path.with_suffix(".meta.json").write_text(sidecar, encoding="utf-8")
    info, _ = ah.inspect_cache_metadata(path, "F3_epa_L0", "F3", "epa", "L0")
    assert info["sidecar_meta_error"] and info["sample_station_ids"] == ["s1", "s2"]
    assert info["shape"] == [4, 2] and info["date_end"].startswith("2022-01-04")


@pytest.mark.parametrize("provider", ["epa", "eea", "pems", "webtris"])
def test_station_registry_from_producer_coords(tmp_path, provider):
    coords = pd.DataFrame(dict(Latitude=[40., 41.], Longitude=[-70., -71.]), index=[501, 502])
    if provider == "webtris":
        coords = coords.rename_axis("site_id").reset_index()
    path = tmp_path / "panel.pkl"
    path.write_bytes(pickle.dumps(dict(X=np.ones((4, 2)), coords=coords)))
    info, rows = ah.inspect_cache_metadata(path, "panel", "family", provider, "L0")
    assert info["station_ids_resolved"]
    assert [(r["station_id"], r["lat"], r["lon"]) for r in rows] == [
        ("501", 40., -70.), ("502", 41., -71.)]


@pytest.mark.parametrize("field", ["station_ids", "site_ids", "bus_ids", "node_ids", "columns"])
def test_station_id_fallback_and_unknown_overlap(tmp_path, field):
    _write_panel(tmp_path, "F3_epa_L0", {field: np.array(["a", "b"]), "X": np.ones((4, 2))})
    _write_panel(tmp_path, "F3_epa_L2", dict(X=np.ones((4, 2)), coords=pd.DataFrame({"lat": [1, 2]})))
    report = ah.audit_hpc(tmp_path)
    l0, l2 = [p for p in report["panels"] if p["exists"]]
    assert l0["sample_station_ids"] == ["a", "b"]
    assert not l2["station_ids_resolved"] and l2["sample_station_ids"] == []
    summary = report["alias_crosswalk_summary"]["F3"]
    assert summary["total_unique_alias_components"] == 2
    assert summary["pairwise_overlap"]["F3_epa_L0__vs__F3_epa_L2"] == {
        "status": "unknown_missing_station_ids"}


def test_identical_epa_coords_share_two_components_and_two_2022_embargoes(tmp_path):
    coords = pd.DataFrame(dict(latitude=[32., 33.], longitude=[-115., -117.]),
                          index=["06-001-0001", "06-001-0002"])
    for pid in ("F3_epa_L0", "F3_epa_L2"):
        _write_panel(tmp_path, pid, dict(X=np.ones((3, 2)), coords=coords,
                                        dates=pd.date_range("2022", periods=3, freq="YE")))
    folder = tmp_path / "sensing-compressibility-v2/data/v2_splits" / ah.EPA_PROSPECTIVE
    folder.mkdir(parents=True)
    np.savez(folder / "meta.npz", site_ids=coords.index.to_numpy(dtype=str))
    summary = ah.audit_hpc(tmp_path)["alias_crosswalk_summary"]["F3"]
    assert summary["total_unique_alias_components"] == 2
    assert summary["propagated_embargo_counts"]["F3_epa_L0"]["DEV_EXPOSED"] == 2


def test_epa_prospective_exposure_by_station_and_year(tmp_path):
    l0, l1, l2 = ("F3_epa_L0", "F3_epa_L1", "F3_epa_L2")
    cohort = ah.EPA_PROSPECTIVE
    a, b, c, d = ("06-001-0001", "06-001-0002", "06-001-0003", "06-001-0004")
    dates = pd.date_range("2018", periods=7, freq="YE")
    for pid, ids in [(l0, [a, b]), (l1, [a, c, d]), (l2, [a, b, c, d])]:
        # c is close enough to share a physical alias with a, but is outside the cohort.
        coords = pd.DataFrame({"latitude": [{a: 32., b: 33., c: 32.001, d: 34.}[s] for s in ids],
                               "longitude": -115.}, index=ids)
        path = _write_panel(tmp_path, pid, dict(X=np.ones((7, len(ids))), coords=coords, dates=dates))
        path.with_suffix(".meta.json").write_text(json.dumps({"N": len(ids), "T": 7}), encoding="utf-8")
    history = ("F3_epa_hist_2024_N807", "F3_epa_hist_ca_2024_N103")
    for pid in history:
        _write_panel(tmp_path, pid, dict(station_ids=[a, b], dates=dates[-1:]))
    _write_panel(tmp_path, "F3_epa_hist_multiyear_N689", dict(station_ids=[a], dates=dates[:4]))

    missing = ah.audit_hpc(tmp_path)["alias_crosswalk_summary"]["F3"]
    assert missing["propagated_embargo_counts"][l2] == {"status": "unknown_missing_station_ids"}
    registry = tmp_path / "prospective.npz"
    np.savez(registry, site_ids=np.array([a, b]), W_phys_data=np.array([None], dtype=object))
    out = tmp_path / "out.json"
    assert ah.main(["--work-root", str(tmp_path), "--out", str(out), "--require-found",
                    "--epa-prospective-meta", str(registry)]) == 0
    report = json.loads(out.read_text(encoding="utf-8"))
    summary = report["alias_crosswalk_summary"]["F3"]
    assert summary["pairwise_overlap"][f"{l0}__vs__{l2}"]["shared_alias_components"] == 2
    assert report["epa_prospective"]["station_intersections"] == {
        f"{cohort}__vs__{l0}": 2, f"{cohort}__vs__{l1}": 1, f"{cohort}__vs__{l2}": 2,
        f"{l0}__vs__{l1}": 1, f"{l0}__vs__{l2}": 2, f"{l1}__vs__{l2}": 3,
    }
    windows = summary["exposure_by_window"]
    assert summary["embargo_window"] == "2022"
    assert summary["propagated_embargo_counts"] == {
        l0: {"DEV_EXPOSED": 2, "NONE": 0}, l1: {"DEV_EXPOSED": 1, "NONE": 2},
        l2: {"DEV_EXPOSED": 2, "NONE": 2}}
    assert all(windows[p]["2023-2024"]["status"] == "SEALED_ELIGIBLE" for p in (l0, l1, l2, *history))
    assert all("2022" not in windows[p] for p in (*history, "F3_epa_hist_multiyear_N689"))


def test_tamu_string_dtype_failure_is_local_to_panel(tmp_path, monkeypatch):
    error = "StringDtype.__init__() takes from 1 to 2 positional arguments but 3 were given"
    coords = pd.DataFrame({"label": pd.array(["load", "load"], dtype=pd.StringDtype(storage="python"))},
                          index=["b1", "b2"])
    _write_panel(tmp_path, "F5_tamu_L0", dict(X=np.zeros((4, 2)), coords=coords))
    _write_panel(tmp_path, "F5_tamu_L1", dict(bus_ids=["b1", "b2"], unit="pu"))
    original = ah._StaticCache.find_class

    def incompatible(self, module, name):
        if name == "StringDtype":
            raise TypeError(error)
        return original(self, module, name)

    monkeypatch.setattr(ah._StaticCache, "find_class", incompatible)
    report = ah.audit_hpc(tmp_path)
    bad, good = [r for r in report["panels"] if r["exists"]]
    assert bad["status"] == "unreadable_pandas_compat" and bad["error"] == error
    assert "scomp-py310" in bad["reader_note"] and "pandas-3.0.2" in bad["reader_note"]
    assert good["status"] == "ok" and good["unit"] == "pu"


def test_empty_audit_requires_panels_only_in_strict_mode(tmp_path):
    args = ["--work-root", str(tmp_path), "--out", str(tmp_path / "empty.json")]
    assert ah.main(args) == 0
    assert ah.main([*args, "--require-found"]) != 0
    receipt = json.loads((tmp_path / "empty.receipt.json").read_text(encoding="utf-8"))
    assert receipt["panels_found"] == 0


def _pems_file(root, day):
    return root / f"d04_text_station_5min_{day:%Y_%m_%d}.txt.gz"


def _pems_line(ts, sid, flow):
    return f"{ts:%m/%d/%Y %H:%M:%S},{sid},4,101,N,ML,0,0,0,{flow}\n"


@pytest.mark.parametrize("dates, counts", [
    (["04-13", "05-04"], None), (["04-12", "04-28"], None),
    (["04-13", "04-27", "04-28"], (1, 2)), (["04-13", "04-27"], (1, 1)),
    (["04-12", "04-13", "05-03", "05-04"], (1, 1)),
])
def test_pems_development_calendar_and_midnight(tmp_path, monkeypatch, dates, counts):
    opened = []
    original = gzip.open
    for day in dates:
        ts = pd.Timestamp("2026-" + day)
        with gzip.open(_pems_file(tmp_path, ts), "wt") as fh:
            fh.write(_pems_line(ts, 400001, 120))
            for other in ("2026-04-12 23:55", "2026-05-04"):
                fh.write(_pems_line(pd.Timestamp(other), 400001, "out-of-window"))

    def check_open(path, *args, **kw):
        opened.append(path.name)
        assert "04_12" not in path.name and "05_04" not in path.name
        return original(path, *args, **kw)

    def check_flow(value):
        if value == "out-of-window":
            pytest.fail("Parsed flow before validating the timestamp")
        return float(value)

    monkeypatch.setattr(ah.gzip, "open", check_open)
    monkeypatch.setattr(ah, "float", check_flow, raising=False)
    result = ah.run_pems_raw_cutoff_invariance(tmp_path)
    assert result["files_sampled"] == opened
    if counts is None:
        assert result["status"] == "skipped" and not opened
    else:
        assert result["status"] == "ok" and result["cutoff_ts"] == "2026-04-26 23:55:00"
        assert (result["n_train_rows"], result["n_validation_rows"]) == counts
        assert result["eligible_stations"] == []


def test_pems_published_coverage_and_supported_variation(tmp_path):
    train = pd.date_range("2026-04-13", "2026-04-27", inclusive="left", freq="5min")
    required = int(np.ceil(.90 * len(train)))
    for offset in range(0, len(train), 288):
        with gzip.open(_pems_file(tmp_path, train[offset]), "wt") as fh:
            for i, ts in enumerate(train[offset:offset + 288], offset):
                # One site needs the final 23:55 slot to reach 90%, the next falls one short.
                if i < required - 1 or i == len(train) - 1:
                    fh.write(_pems_line(ts, 111, i % 3))
                if i < required - 1:
                    fh.write(_pems_line(ts, 222, i % 3))
                fh.write(_pems_line(ts, 333, 5))
                if i == 0:
                    fh.write(_pems_line(ts, 444, 6))
    midnight = pd.Timestamp("2026-04-27")
    with gzip.open(_pems_file(tmp_path, midnight), "wt") as fh:
        for sid in (111, 222, 333, 444, 555):
            fh.write(_pems_line(midnight, sid, 900))
    result = ah.run_pems_raw_cutoff_invariance(tmp_path)
    assert result["status"] == "ok" and result["training_slots"] == 4032
    assert result["n_train_rows"] == 11290 and result["n_validation_rows"] == 5
    assert result["eligible_stations"] == ["111"]
    assert set(result["artifact_digests"]) == {"eligible_stations", "train_means", "n_train_rows"}


def test_hazard_size_prior_with_alternating_nuisance_missingness():
    train = []
    for i, c in enumerate((60, 120, 200, 300, 420, 560, 680, 786)):
        grid = sp.canonical_budget_grid(c)
        hit = next(j for j, b in enumerate(grid["effective_budgets"]) if b >= c / 5)
        train.append(dict(grid, hit_index=hit, d_eff=30., c_sigma=.5, missing_rate=.01 * (1 + i % 2)))
    target = dict(sp.canonical_budget_grid(9000), d_eff=30., c_sigma=.5, missing_rate=.01)
    j = target["effective_budgets"].index(1800)
    models = sp._fit_models(train)
    common = models["path_a_common_size_prior"]
    assert common.features == sp.STRUCTURAL_FEATURES
    assert common.predict_distribution([target])[0, j] > .99
    assert models["path_a"].predict_distribution([target])[0, j] < 1e-6
    assert models["null_size_only_hazard"].predict_distribution([target])[0, j] > .99

    # The Round 7 control changes only the penalty on the same hazard likelihood.
    class GenericRidge(sp.DiscreteFirstHitHazardModel):
        _ridge = sp._IntervalModel._ridge

    reference = GenericRidge(("log_n",)).fit(train)
    matched = models["null_size_only_hazard_matched_reg"]
    np.testing.assert_array_equal(matched.predict_distribution([target]),
                                  reference.predict_distribution([target]))
    with pytest.raises(ValueError, match="prior_mode"):
        sp.DiscreteFirstHitHazardModel(prior_mode="unknown")


def test_common_prior_tracks_log_size_after_a_structural_feature():
    rows = [dict(n_candidates=c, missing_rate=rate, budgets=[1, 3, 7, 10], hit_index=hit)
            for c, rate, hit in [(60, .01, 1), (200, .02, 3)]]
    model = sp.DiscreteFirstHitHazardModel(
        ("missing_rate", "log_n"), prior_mode="common_size_prior").fit(rows)
    prior, weights, bounds = model._ridge(model._design(rows), np.log([1, 7]), np.log([3, 10]))
    # Disjoint intervals favor unit elasticity. The nuisance slope keeps ordinary ridge.
    np.testing.assert_allclose(prior, [0., 0., model.scale_[1], -np.log(np.sqrt(12.) * 10)])
    np.testing.assert_array_equal(weights, [0., 1., 1., .1])
    assert bounds[1:] == [(None, None), (0., model.scale_[1]), (-16., 6.)]


def test_all_censored_structural_hazard_retains_generic_intercept_penalty():
    rows = [dict(sp.canonical_budget_grid(c), hit_index=None, missing_rate=.01 * (i % 2 + 1))
            for i, c in enumerate((60, 120, 200, 300))]
    auto = sp.DiscreteFirstHitHazardModel().fit(rows)
    generic = sp.DiscreteFirstHitHazardModel(prior_mode="generic_ridge").fit(rows)
    np.testing.assert_array_equal(auto.predict(rows)["achievability"],
                                  generic.predict(rows)["achievability"])


def test_common_prior_size_null_is_identical_on_all_right_censored_fold():
    train = [dict(sp.canonical_budget_grid(c), hit_index=None, parent_group="small",
                  level="L0", is_l2_derived_thinning=False)
             for c in (60, 120, 200, 300, 420, 560, 680, 786)]
    target = dict(sp.canonical_budget_grid(9000), parent_group="large",
                  level="L2", is_l2_derived_thinning=False)
    frozen = sp.export_frozen_predictions(train, [target], model_spec=dict(features=("log_n",)))
    models = frozen["predictions"][0]["models"]
    assert len(models) == 10
    common = models["path_a_common_size_prior"]
    matched = models["null_size_only_common_size_prior"]
    assert common == matched
    assert np.max(np.abs(np.subtract(common["probabilities"], matched["probabilities"]))) == 0.
    assert abs(common["achievability"] - matched["achievability"]) == 0.


@pytest.mark.parametrize("model_type", MODELS)
def test_explicit_size_basis_for_scaling_models(model_type):
    rows = [dict(sp.canonical_budget_grid(c, n_supported=n), hit_index=i + 1)
            for i, (c, n) in enumerate([(60, 100), (120, 150), (200, 300)])]
    for field in ("n_candidates", "n_supported"):
        model = model_type(size_field=field).fit(rows)
        assert model.size_field_ == field
        np.testing.assert_allclose(model.mean_, [np.mean(np.log([r[field] for r in rows]))])
        target = sp.canonical_budget_grid(500, n_supported=800)
        np.testing.assert_allclose(model._design([target]) * model.scale_ + model.mean_,
                                   [[np.log(target[field])]])
    with pytest.raises(ValueError, match="size_field"):
        model_type(size_field="raw_roster_count")


def test_frozen_boundary_off_grid_and_censored_parent_influence():
    train = _sublinear(np.geomspace(500, 10000, 12))
    for row in train:
        row["n_candidates"] = row["n_supported"] // 2
    # Three requirements in one parent and one beyond the operating ceiling in another.
    c = 9000
    grid = sp.canonical_budget_grid(c, n_supported=10000)
    budgets = grid["effective_budgets"]
    requirements = (.20 * c - .5, .20 * c + .5, .35 * c, .70 * c + .5)
    targets = [dict(grid, level="L2", is_l2_derived_thinning=False, target_id=f"T{i}",
                    parent_group="large" if i < 3 else "small", budgets=[0, *budgets],
                    eps_ratio=.5, baseline_scale=2.) for i in range(4)]
    frozen = sp.export_frozen_predictions(
        train, targets, model_spec=dict(features=("log_n",), group_effects=("parent_group",)))
    records = frozen["models"]
    assert records["path_a"]["prior_mode"] == "auto"
    assert records["path_a_common_size_prior"]["prior_mode"] == "common_size_prior"
    assert records["null_size_only_hazard_matched_reg"]["prior_mode"] == "generic_ridge"
    assert records["path_b"]["size_field"] == "n_supported"
    mean_log_c = np.mean(np.log([r["n_candidates"] for r in train]))
    for name in ("path_a", "path_a_common_size_prior", "path_b_capacity_size"):
        assert records[name]["size_field"] == "n_candidates"
        assert records[name]["mean"][0] == pytest.approx(mean_log_c)

    observed = [dict(t, errors=[2., *(need / b for b in budgets)])
                for t, need in zip(targets, requirements, strict=True)]
    report = sp.score_frozen_predictions(frozen, observed)
    categories = [budgets.index(b) for b in (1800, 2700, 4500)] + [-1]
    metrics = report["metrics"]
    influence = report["leave_one_family_influence"]
    assert set(influence) == {"small", "large"}
    for name, values in metrics.items():
        losses = [-p["models"][name]["log_probabilities"][j]
                  for p, j in zip(frozen["predictions"], categories, strict=True)]
        large, small = np.mean(losses[:3]), losses[-1]
        score = (large + small) / 2
        assert (values["n_parents"], values["n_hits"]) == (2, 3)
        assert values["proper_log_score"] == pytest.approx(score)
        assert influence["small"][name]["proper_log_score"] == pytest.approx(large - score)
        assert influence["large"][name]["proper_log_score"] == pytest.approx(small - score)
        assert influence["large"][name]["log_budget_mae"] is None

    assert set(report["deltas"]) == {
        "path_a", "path_a_common_size_prior", "path_b", "path_b_capacity_size"}
    for path, deltas in report["deltas"].items():
        assert set(deltas) == {name for name in metrics if name.startswith("null_")}
        for null, difference in deltas.items():
            expected = metrics[path]["proper_log_score"] - metrics[null]["proper_log_score"]
            assert difference["proper_log_score"] == pytest.approx(expected)
