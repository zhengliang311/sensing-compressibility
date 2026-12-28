"""Offline synthetic E1 protocols and recomputation from existing compact 3C reports."""

from copy import deepcopy
from datetime import date, timedelta
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from string import ascii_lowercase
import subprocess
import sys

import numpy as np
import pytest

from sensingcompress.v2 import phase2d_adapter as adapter
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import scaling_protocol as sc


@pytest.fixture(scope="module")
def sidecar():
    root = Path(__file__).resolve().parents[1]
    batch = root / "workflow/03_diagnosis/batch_010_phase2d_preregistration_and_exposure_registry"
    report = json.loads((batch / "results/stage3c_reporting_sidecar.json").read_text(encoding="utf-8"))
    source = root / report["sources"]["directory"]
    return report, {Path(name).stem: json.loads((source / name).read_text(encoding="utf-8"))
                    for name in report["sources"]["reports"]}


def test_sidecar_all_strata_and_six_nulls(sidecar):
    report, src = sidecar
    assert report["strict_zero_v1_v2_novel"] == ["usgs_conus_L2_q"]
    old = src["stage3c_path1_path2_analysis"]["strata_summary"]
    strata = report["strata_summary"]
    assert set(strata) == (set(old) - {"strict_zero_v1_2_real"}) | {"eea_usgs_mixed_history", "retro_epa_l2"}
    for key, row in strata.items():
        retro = key == "retro_epa_l2"
        slices = src["stage3c_retro_epa_scored_report" if retro else "stage3c_primary_5l2_scored_report"]["slices"]
        if not retro:
            prior = old["strict_zero_v1_2_real" if key == "eea_usgs_mixed_history" else key]
            assert row["n_records"] == prior["n_records"]
            assert row["positive_hit"] == prior["outcome_taxonomy"].get("positive_hit", 0)
            assert row["path_a_log_loss"] == pytest.approx(prior["models"]["path_a"]["overall_log_loss"], abs=5e-5)
        for model, nulls in slices[0]["deltas"].items():
            assert len(nulls) == 6
            wins = np.array([[all(sum(s["family_deltas"][f][model][n][m] for f in row["families"]) < 0
                                  for n in nulls) for m in ("proper_log_score", "achievability_brier")]
                             for s in slices])
            assert row["log_loss_wins_vs_all6_nulls"][model] == wins[:, 0].sum()
            assert row["brier_wins_vs_all6_nulls"][model] == wins[:, 1].sum()
            assert row["joint_wins_vs_all6_nulls"][model] == wins.all(axis=1).sum()


def test_sidecar_hit_weighting_and_usgs(sidecar):
    report, src = sidecar
    slices = src["stage3c_primary_5l2_scored_report"]["slices"]
    decomp = report["path_a_decomposition"]
    assert decomp["hits"] == sum(s["metrics"]["path_a"]["n_hits"] for s in slices) == 82
    assert decomp["targets"] == sum(s["n_scored"] for s in slices) == 180
    assert decomp["log_loss"] == pytest.approx(np.mean([s["metrics"]["path_a"]["proper_log_score"] for s in slices]))
    assert decomp["log_loss"] == pytest.approx(decomp["hit_nohit_log_loss"] +
                                              82/180 * decomp["hit_weighted_conditional_mean"], abs=1e-12)
    assert [round(decomp[k], 6) for k in ("hit_nohit_log_loss", "hit_weighted_conditional_mean",
                                          "parent_macro_conditional_mean")] == [0.249697, 1.126809, 1.157316]
    usgs = report["usgs"]
    data = src["stage3c_usgs_conus_service_divergence_decomposition"]
    assert usgs["layer_weights"] == data["layer_weights"] == [0, 0, 1, 0, 0]
    assert usgs["selected_layer"] == "screened_nonlinear_mi"
    shares = [r["budgets"]["350"]["by_drainage_area"]["Q4_large_da"]["share_of_total_phys_sse_gain"]
              for r in data["rotations"].values()]
    assert usgs["drainage_area_q4_gain_pct"] == pytest.approx([100*min(shares), 100*max(shares)])
    assert usgs["service_log_loss"]["physical"] == {"path_a": 1.3196, "null_const_frac": 1.3140}
    defeats = [(s["slice"], s["family_deltas"]["usgs"]["path_a"]["null_const_frac"]["proper_log_score"])
               for s in slices]
    assert len(usgs["losses_vs_null_const_frac"]) == 4
    for spec, loss in defeats:
        if loss > 0:
            row, = [r for r in usgs["losses_vs_null_const_frac"] if spec.items() <= r.items()]
            assert row["excess_log_loss"] == round(loss, 6)


def test_sidecar_q3_and_novel_d4_pairs(sidecar):
    report, src = sidecar
    q3 = report["q3"]
    audit = src["stage3c_q3_and_tamu_audit"]
    for name, row in q3["primary"].items():
        assert row.items() <= audit["q3_aggregate"]["primary_5_l2"][name + "__" + q3["predictor"]].items()
    rows = audit["panels"]["usgs_conus_L2_q"]["budget_sufficiency_rows"]
    b, = [r for r in rows if r["method"] == "option_b_regime_envelope" and r["predictor"] == q3["predictor"]]
    assert q3["option_b_newly_served_vs_a"] == b["paired_excess_vs_option_a"]["newly_served_by_b"] == 6
    assert q3["usgs_option_b"].items() <= {**b, **b["shift"]}.items()
    d4 = report["D4_signed_readout"]
    compact = src["stage3c2_option_a_d4_compact_summary"]
    fits = src["stage3c2_option_a_d4_per_fit_provenance"]["fits"]
    assert d4["total_fits"] == len(fits) == compact["total_d4_fits"]
    assert d4["novel_fits"] == sum(not fit["is_canary_repeat"] for fit in fits) == 672
    for panel in compact["panels"]:
        pairs = {}
        for fit in fits:
            if fit["panel"] == panel and not fit["is_canary_repeat"]:
                key = (fit["rotation"], fit["budget"], fit["seed"])
                pairs.setdefault(key, {})[fit["variant"]] = fit["val_rmse"]
        wins = sum(p["D4_signed_readout"] < p["D4_full"] for p in pairs.values())
        assert d4["novel_paired_wins_vs_D4_full"][panel] == {"wins": wins, "pairs": len(pairs)}


@pytest.fixture(scope="module")
def suite():
    train, targets = [], []
    for metric, placement, eps in product(sc._SERVICES, sc._PLACEMENTS, sc._EPS_RATIOS):
        design = dict(metric=metric, placement=placement, eps_ratio=eps,
                      is_l2_derived_thinning=False, baseline_scale=1.5)
        for i in range(10):
            train.append(dict(sc.canonical_budget_grid(50+3*i, n_supported=60+3*i), **design,
                              level="L1", parent_group=f"train{i%2}", hit_index=i if i < 8 else None,
                              d_eff=3+i, c_sigma=.02*i, missing_rate=(i%3)*.05))
        for i in range(15):
            targets.append(dict(sc.canonical_budget_grid(270+i, n_supported=300+i), **design,
                                rotation=i%3, panel_id=f"test{i//3}", target_id=f"T{i}",
                                parent_group="held", level="L2", descriptor_sha256=f"{i:064x}",
                                d_eff=15+i, c_sigma=.2, missing_rate=.1))
    return sc.export_frozen_predictions_suite(train, targets, model_spec={"group_effects": ["parent_group"]})


def _reseal(payload):
    payload.pop("freeze_sha256", None)
    payload["freeze_sha256"] = sc.canonical_sha256(payload)
    return payload


def test_actual_export_replay_and_no_fitting(suite, monkeypatch):
    for model in (sc.DiscreteFirstHitHazardModel, sc.CensoredAFTScalingModel):
        monkeypatch.setattr(model, "fit", lambda *args, **kwargs: pytest.fail("refit"))
    with pytest.raises(ValueError, match="expected_freeze"):
        adapter.FrozenStage3BAdapter.from_frozen_suite(suite)
    frozen = adapter.FrozenStage3BAdapter.from_frozen_suite(suite, expected_freeze_sha256=suite["freeze_sha256"])
    for entry in (frozen.fit, frozen.fit_models, frozen.refit):
        with pytest.raises(RuntimeError, match="strictly prediction-only"):
            entry()
    with pytest.raises(ValueError, match="expected_freeze"):
        adapter.verify_frozen_suite_parity(suite)
    receipt = adapter.verify_frozen_suite_parity(suite, expected_freeze_sha256=suite["freeze_sha256"])
    assert receipt["n_targets"] == 180 and receipt["n_model_target_pairs"] == 1800
    assert set(receipt["max_abs_error_by_field"]) == {
        "log_probabilities", "probabilities", "no_hit_probability", "achievability", "expected_log_budget"}
    assert receipt["max_abs_error"] <= 1e-10
    row = dict(suite["slices"][0]["predictions"][0])
    row.pop("models")
    clean = frozen.predict_level1_transfer([row])
    poisoned = dict(row, errors=object(), validation=object(), Y_val_raw=object(), first_hit_budget=-1,
                    hit_index=1, physical_errors=[1], standardized_errors=[3], realized_mask=object())
    assert clean == frozen.predict_level1_transfer([poisoned])
    sc._verify_freeze_digest(clean, None)
    prediction = clean["predictions"][0]
    assert clean["provenance_tag"] == "level1_train_informed_transfer"
    assert prediction["unseen_hazard_steps"] > 0
    assert all("central_90_interval" in m for m in prediction["models"].values())


@pytest.mark.parametrize("digest", [None, "", "a"*63, "g"*64])
def test_adapter_requires_valid_expected_digest(suite, digest):
    with pytest.raises(ValueError, match="64-hex"):
        adapter.verify_frozen_suite_parity(suite, expected_freeze_sha256=digest)


@pytest.mark.parametrize("damage", ["envelope", "slice", "tail", "probabilities", "achievability",
                                    "expected_log_budget", "no_hit_probability", "identity", "grid",
                                    "missing_target", "missing_model", "finite_mask"])
def test_adapter_rejects_corruption(suite, damage):
    payload = deepcopy(suite)
    part = payload["slices"][-1]
    row = part["predictions"][-1]
    model = row["models"]["null_const_frac"]
    if damage == "envelope":
        payload["freeze_sha256"] = "b"*64
    elif damage == "slice":
        part["freeze_sha256"] = "b"*64
    elif damage == "tail":
        model["log_probabilities"][-1] += 1.1e-10
    elif damage == "probabilities":
        model[damage][0] += 1e-6
    elif damage == "identity":
        row["rotation"] = 9
    elif damage == "grid":
        row["effective_budgets"][-1] += 1
    elif damage == "missing_target":
        part["predictions"].pop()
    elif damage == "missing_model":
        row["models"].pop("null_const_count")
    elif damage == "finite_mask":
        model["log_probabilities"][-1] = None
    else:
        model[damage] += 1e-6
    if damage not in ("slice", "envelope"):
        _reseal(part)
    if damage != "envelope":
        _reseal(payload)
    with pytest.raises(ValueError):
        adapter.verify_frozen_suite_parity(payload, expected_freeze_sha256=payload["freeze_sha256"])


def test_discrete_open_and_closed_quantiles():
    interval = adapter.discrete_central_interval
    assert interval(np.log([.06, .90, .04]), [1, 3]) == dict(lower=1, upper=3, open_tail=False)
    assert interval(np.log([.01, .91, .08]), [1, 3]) == dict(lower=3, upper=None, open_tail=True)
    assert interval(np.log([.01, .01, .98]), [1, 3]) == dict(lower=None, upper=None, open_tail=True)
    with pytest.raises(ValueError):
        interval(np.log([.4, .6]), [1, 3])
    with pytest.raises(ValueError, match="sum to one"):
        interval(np.log([.01, .91, .080001]), [1, 3])


def test_discrete_quantile_ties_and_near_misses():
    interval = adapter.discrete_central_interval
    prior = e1.level2_prior(380, .25)
    assert prior["central_90_interval"]["lower"] == 10
    assert interval(np.log([.0499, .90, .0501]), [10, 19])["lower"] == 19
    tied = interval(np.log([.25, .35, .35, .05]), [1, 2, 5])
    assert tied["upper"] == 5 and tied["open_tail"] is False
    below = interval(np.log([.25, .35, .3499, .0501]), [1, 2, 5])
    assert below["upper"] is None and below["open_tail"] is True


def _station(i=0, **changes):
    return dict(dict(station_id=f"s{i}", physical_site_id=f"p{i}", longitude=132+i/1000,
                     latitude=-25, country="AU", offshore=False, mobile=False, platform="land"), **changes)


def _row(time="2018-01-01T00:00:00Z", **changes):
    return dict(dict(station_id="s0", time=time, source="synoptic", report_type="SYNOP",
                     sea_level_pressure=1000., air_temperature=-5., sustained_wind_speed=0.,
                     units={k: v["unit"] for k, v in e1.SPEC["variables"].items()},
                     qc=dict.fromkeys(e1.VARIABLES, "passed")), **changes)


def _ghcnh_row(report="FM12", **changes):
    raw = dict(Station_ID="AS000000001", Station_name="Synthetic", Latitude=-25, Longitude=132,
               Elevation=320, DATE="2018-01-01T00:00:00Z", sea_level_pressure="1000",
               temperature="-5", wind_speed="0.0")
    for variable in ("sea_level_pressure", "temperature", "wind_speed"):
        raw[f"{variable}_Report_Type"] = report
        raw[f"{variable}_Quality_Code"] = ""
        raw[f"{variable}_Measurement_Code"] = "C" if variable == "wind_speed" else ""
        raw[f"{variable}_Source_Code"] = "1"
        raw[f"{variable}_Source_Station_ID"] = "synthetic-source"
    return dict(raw, **changes)


@pytest.mark.parametrize("columns", [False, True])
def test_ghcnh_station_identity_and_alignment(columns):
    raw = _ghcnh_row()
    if columns:
        raw["STATION"] = raw.pop("Station_ID")
        for key in ("Latitude", "Longitude", "Elevation"):
            raw[key.upper()] = raw.pop(key)
    row = e1.normalize_ghcnh_v110_row(raw)
    expected = _row(station_id="AS000000001", country="AU", station_name="Synthetic",
                    latitude=-25, longitude=132, elevation=320)
    assert {k: row[k] for k in expected} == expected
    attributes = row["raw_attributes"]["air_temperature"]
    assert (attributes["Source_Code"], attributes["Source_Station_ID"]) == ("1", "synthetic-source")
    catalog = [_station(station_id=row["station_id"])]
    assert e1.align_reports(catalog, [row])["p0"][0].tolist() == [1000, -5, 0]


@pytest.mark.parametrize("changes", [dict(Longitude=145), dict(Longitude=132.01), dict(Latitude=-25.01)])
def test_ghcnh_relocated_report_requires_reconciliation(changes):
    first = e1.normalize_ghcnh_v110_row(_ghcnh_row())
    later = e1.normalize_ghcnh_v110_row(_ghcnh_row(DATE="2018-01-01T03:00:00Z", **changes))
    with pytest.raises(ValueError, match="relocation reconciliation required"):
        e1.align_reports([_station(station_id=first["station_id"])], [first, later])


def test_ghcnh_coordinate_rounding_at_registered_epoch():
    assert e1.SPEC["geography"]["coordinate_tolerance_deg"] == .001
    row = e1.normalize_ghcnh_v110_row(_ghcnh_row(Longitude="132.001", Latitude="-25.0005"))
    catalog = [_station(station_id=row["station_id"])]
    assert e1.align_reports(catalog, [row])["p0"][0].tolist() == [1000, -5, 0]


@pytest.mark.parametrize("coords", [dict(longitude=132), dict(latitude=-25),
                                    dict(longitude=np.nan, latitude=-25), dict(longitude=132, latitude=np.inf)])
def test_report_requires_complete_finite_coordinates_when_supplied(coords):
    with pytest.raises(ValueError):
        e1.align_reports([_station()], [_row(**coords)])


@pytest.mark.parametrize("changes", [
    dict(Station_ID="AU000000001"), dict(Station_ID="AS123"), dict(Station_ID="AS0000000001"),
    dict(STATION="AS000000002"), dict(DATE="2018-01-01T00:00:00"),
    dict(DATE="2018-01-01T10:00:00+10:00"), dict(DATE=None),
    dict(wind_speed=2), dict(wind_speed=-2, wind_speed_Measurement_Code=""),
    dict(sea_level_pressure=-1), dict(temperature=np.inf)])
def test_ghcnh_invalid_identity_time_or_measurement(changes):
    with pytest.raises(ValueError):
        e1.normalize_ghcnh_v110_row(_ghcnh_row(**changes))


def test_ghcnh_disjoint_utc_windows():
    catalog = [_station(station_id="AS000000001")]
    last = e1.normalize_ghcnh_v110_row(_ghcnh_row(DATE="2021-12-31T21:00:00+00:00"))
    first = e1.normalize_ghcnh_v110_row(_ghcnh_row(DATE="2022-01-01T00:00:00Z"))
    assert e1.align_reports(catalog, [last])["p0"][-1].tolist() == [1000, -5, 0]
    assert e1.align_reports(catalog, [first], role="eval")["p0"][0].tolist() == [1000, -5, 0]
    for role in ("train", "eval"):
        with pytest.raises(ValueError, match="Mixed"):
            e1.align_reports(catalog, [last, first], role=role)


@pytest.mark.parametrize("source,report,codes", [
    ("synoptic", "SYNOP", "FM12 FM94_1 AUST SYAU SYMT SYAE SYSA SSA"),
    ("aviation", "METAR", "FM15 SAO SAAU"), ("aviation", "SPECI", "FM16 SAOSP"),
    ("other_documented_land", "OTHER", "AUTO SOD SOM SMARS MESOS MESOH MESOW SURF")])
def test_ghcnh_land_reports(source, report, codes):
    for code in codes.split():
        row = e1.normalize_ghcnh_v110_row(_ghcnh_row(code))
        assert (row["source"], row["report_type"]) == (source, report), code


@pytest.mark.parametrize("code", ["FM13", "FM14", "FM18", "BOGUS", "AERO", "UNKNOWN", ""])
def test_ghcnh_invalid_report_even_on_failed_qc(code):
    with pytest.raises(ValueError):
        e1.normalize_ghcnh_v110_row(_ghcnh_row(temperature_Report_Type=code, temperature_Quality_Code="a"))


def test_ghcnh_buoy_code_on_ancillary_field_rejects_whole_record():
    with pytest.raises(ValueError, match="FM18"):
        e1.normalize_ghcnh_v110_row(_ghcnh_row(wind_gust_Report_Type="FM18"))


def test_ghcnh_mixed_priority_precedes_qc():
    raw = _ghcnh_row("AUTO", temperature_Report_Type="FM16", wind_speed_Report_Type="FM15",
                     wind_speed_Quality_Code="6")
    row = e1.normalize_ghcnh_v110_row(raw)
    assert (row["source"], row["report_type"]) == ("aviation", "METAR")
    assert np.isnan(row["sustained_wind_speed"])
    raw["temperature_Report_Type"] = "AUST"
    row = e1.normalize_ghcnh_v110_row(raw)
    assert (row["source"], row["report_type"]) == ("synoptic", "SYNOP")


@pytest.mark.parametrize("column", ["sea_level_pressure_Quality_Code", "wind_speed_Report_Type"])
def test_ghcnh_absent_code_column(column):
    raw = _ghcnh_row()
    del raw[column]
    with pytest.raises(ValueError):
        e1.normalize_ghcnh_v110_row(raw)


@pytest.mark.parametrize("code", [None, "", " ", *"01459", 0, 1, 4, 5, 9])
def test_ghcnh_valid_calm_wind(code):
    row = e1.normalize_ghcnh_v110_row(_ghcnh_row(wind_speed_Quality_Code=code))
    assert row["qc"]["sustained_wind_speed"] == "passed"
    assert row["sustained_wind_speed"] == 0.0


@pytest.mark.parametrize("code", [*ascii_lowercase, *"2367", 2, 3, 6, 7, "X", "8", "unknown"])
def test_ghcnh_qc_rejects_only_flagged_field(code):
    row = e1.normalize_ghcnh_v110_row(_ghcnh_row(temperature_Quality_Code=code))
    assert row["qc"] == dict(sea_level_pressure="passed", air_temperature="rejected",
                             sustained_wind_speed="passed")
    assert np.isnan(row["air_temperature"])
    assert (row["sea_level_pressure"], row["sustained_wind_speed"]) == (1000, 0)


@pytest.mark.parametrize("value", ["", " ", None, np.nan, "NaN", 99999])
def test_ghcnh_missing_wind_despite_calm_code(value):
    row = e1.normalize_ghcnh_v110_row(_ghcnh_row(wind_speed=value, wind_speed_Report_Type=""))
    assert np.isnan(row["sustained_wind_speed"])


def test_ghcnh_pressure_failure_preserves_reported_wind():
    raw = _ghcnh_row(sea_level_pressure_Quality_Code="3", wind_speed="3.5",
                     wind_speed_Measurement_Code="", wind_gust=12)
    row = e1.normalize_ghcnh_v110_row(raw)
    assert row["qc"]["sea_level_pressure"] == "rejected" and np.isnan(row["sea_level_pressure"])
    assert row["sustained_wind_speed"] == 3.5


@pytest.mark.parametrize("column,alternative,target", [
    ("sea_level_pressure", "station_level_pressure", "sea_level_pressure"),
    ("sea_level_pressure", "altimeter", "sea_level_pressure"),
    ("wind_speed", "wind_gust", "sustained_wind_speed")])
def test_ghcnh_no_substitutions(column, alternative, target):
    raw = _ghcnh_row(**{column: "", alternative: 12})
    assert np.isnan(e1.normalize_ghcnh_v110_row(raw)[target])
    del raw[column]
    with pytest.raises(ValueError):
        e1.normalize_ghcnh_v110_row(raw)


@pytest.mark.parametrize("lon,lat,inside", [
    (151.21, -33.87, True), (115.86, -31.95, True), (130.84, -12.46, True),
    (147.33, -42.88, True), (159.08, -31.55, False), (167.95, -29.05, False),
    (105.6, -10.5, False), (96.84, -12.17, False), (158.93, -54.62, False),
    (73.5, -53.1, False), (72.6, -53, False), (139.65, 35.7, False)])
def test_polygon(lon, lat, inside):
    assert e1.in_geography(_station(longitude=lon, latitude=lat)) == inside


@pytest.mark.parametrize("changes", [dict(country="NZ"), dict(mobile=True), dict(offshore=True),
                                    dict(platform="buoy"), dict(platform="ship")])
def test_land_flags(changes):
    assert not e1.in_geography(_station(**changes))


def test_single_report_alias_and_no_carry():
    alias = _station(station_id="alias")
    rows = [_row(), _row(), _row("2018-01-01T02:30:00Z", station_id="alias", air_temperature=1),
            _row("2018-01-01T03:00:00Z", source="aviation", air_temperature=999),
            _row("2018-01-01T02:59:00Z", report_type="METAR", air_temperature=9),
            _row("2018-01-01T05:29:59Z"), _row("2018-01-01T06:00:01Z")]
    aligned = e1.align_reports([_station(), alias], rows)
    assert list(aligned) == ["p0"]
    assert aligned["p0"][:2].tolist() == [[1000, -5, 0], [1000, 1, 0]]
    assert np.isnan(aligned["p0"][2:]).all()
    np.testing.assert_equal(aligned["p0"], e1.align_reports([_station(), alias], reversed(rows))["p0"])
    with pytest.raises(ValueError, match="relocated"):
        e1.align_reports([_station(), dict(alias, longitude=133)], [])
    with pytest.raises(ValueError, match="duplicate"):
        e1.align_reports([_station()], [_row(), _row(air_temperature=2)])


def test_report_coordinate_boundary_and_relocation_tolerance():
    station = _station(station_id="AS000000001", longitude=138.601, latitude=-34.999)
    # Exact 0.001 deg decimal offsets (literal 3-decimal values) in both directions must pass.
    for lon, lat in ((138.602, -34.998), (138.600, -35.000), (138.6019, -34.9999)):
        raw = _ghcnh_row(Longitude=lon, Latitude=lat)
        aligned = e1.align_reports([station], [e1.normalize_ghcnh_v110_row(raw)])
        assert aligned["p0"][0].tolist() == [1000.0, -5.0, 0.0]
    for lon, lat in ((138.601, -34.9979), (138.611, -34.999), (151.601, -34.999),
                     (np.nan, -34.999), (np.inf, -34.999)):
        raw = _ghcnh_row(Longitude=lon, Latitude=lat)
        with pytest.raises(ValueError, match="coordinates"):
            e1.align_reports([station], [e1.normalize_ghcnh_v110_row(raw)])


@pytest.mark.parametrize("missing", [None, np.nan, 99999, "99999"])
def test_missing_wind_and_suspect_exclusion(missing):
    rows = [_row(sustained_wind_speed=missing), _row(source="aviation", sustained_wind_speed=4),
            _row("2018-01-01T03:00:00Z")]
    rows[-1]["qc"]["sustained_wind_speed"] = "suspect"
    result = e1.align_reports([_station()], rows)["p0"]
    assert np.isnan(result[:2, 2]).all() and np.isfinite(result[:2, :2]).all()


@pytest.mark.parametrize("name,replacement", [("sea_level_pressure", "station_level_pressure"),
                                              ("sustained_wind_speed", "wind_gust")])
def test_no_substitutions(name, replacement):
    row = _row()
    row[replacement] = row.pop(name)
    with pytest.raises(ValueError):
        e1.align_reports([_station()], [row])


@pytest.mark.parametrize("change", [
    dict(time="2018-01-01"), dict(time="2022-01-01T00:00:00Z"), dict(source="unknown"),
    dict(units={}), dict(qc=None), dict(station_id="unknown"), dict(report_type="unknown"),
    dict(sea_level_pressure=-1), dict(sustained_wind_speed=-2), dict(air_temperature=np.inf)])
def test_malformed_report(change):
    with pytest.raises(ValueError):
        e1.align_reports([_station()], [_row(**change)])


def _training_matrix():
    return np.column_stack([np.arange(e1.TRAIN_TICKS, dtype=float) % i for i in (3, 7, 11)])


def test_eligibility_and_infeasibility():
    assert e1.TRAIN_TICKS == 11688 and e1.EVAL_TICKS == 8768
    train = _training_matrix()
    catalog = [_station(i) for i in range(299)]
    matrices = {s["physical_site_id"]: train for s in catalog}
    assert e1.training_design(catalog, matrices) == {
        "status": "infeasible_insufficient_common_sites", "eligible_count": 299}
    for field in range(3):
        x = train.copy()
        x[:, field] = 1
        assert not e1.training_design(catalog, {"p0": x})["eligible_count"]
    x = train.copy()
    x[:876, 0] = np.nan
    assert e1.training_design(catalog, {"p0": x})["eligible_count"] == 1
    x[876, 1] = np.nan
    assert not e1.training_design(catalog, {"p0": x})["eligible_count"]
    x = train.copy()
    x[::5, 2] = np.nan
    assert not e1.training_design(catalog, {"p0": x})["eligible_count"]
    x[0] = train[0]
    assert e1.training_design(catalog, {"p0": x})["eligible_count"] == 1
    with pytest.raises(ValueError, match="training ticks"):
        e1.training_design(catalog, {"p0": np.vstack([train, train])})


def test_train_only_selection_orders_forecasts_thresholds():
    catalog = [_station(i) for i in range(301)]
    train = _training_matrix()
    inputs = {s["physical_site_id"]: train for s in catalog}
    result = e1.training_design(catalog, inputs)
    poisoned = [dict(s, val_available=False, Y_val_raw=object(), mask_val=object()) for s in reversed(catalog)]
    assert result == e1.training_design(poisoned, inputs)
    assert result["eligible_count"] == 301 and set(result["density_checks"]) == {"300"}
    assert result["density_checks"]["300"] == result["physical_sites"][:300]
    held = [s for r in result["rotations"] for s in r["held_site_ids"]]
    assert len(set(held)) == len(held) == 93
    for r in result["rotations"]:
        assert not set(r["held_site_ids"]).intersection(r["geometry_order"])
        for v in e1.VARIABLES:
            assert r["thresholds"][v] == pytest.approx(np.array(e1.G3["ratios"])*r["training_scales"][v])
    for prior in result["level2"].values():
        assert np.exp(prior["log_probabilities"]).sum() == pytest.approx(1)
        assert prior["central_90_interval"]["open_tail"]


def _fields(row):
    return {v: deepcopy(row) for v in e1.VARIABLES}


def test_all_six_directional_predictions():
    data = _fields(dict(d_eff_std=10, fixed_nrmse=.2, physical=.6, rewired=.2))
    wind = data[e1.VARIABLES[-1]]
    wind.update(d_eff_std=12, fixed_nrmse=.3, physical=.55)
    assert e1.evaluate_directions(data)["passed"]
    wind.update(d_eff_std=9, fixed_nrmse=.1, physical=.7)
    assert len(e1.evaluate_directions(data)["failed"]) == 6


def test_g1_dimension_selection_ties_and_margins():
    assert e1.tied_retention([1, 2, 2], [.5, .1, .4], 2) == .75
    rows = _fields(dict(k=31, layer_weights=[.4, .6], inner_single={"A": .6, "B": .55},
                        inner_fusion=.65, fusion=.73, future_single={"A": .7, "B": .8},
                        physical=.6, pca=.9, rewired=.75))
    a, b, c = rows.values()
    c["inner_fusion"] = .6
    result = e1.evaluate_g1_representation(rows, 301)
    assert result["passed"] and result["mean_gain"] == pytest.approx(.02)
    assert all(r["pca_gap"] < 0 and r["rewired_gap"] < 0 for r in result["variables"].values())
    assert result["variables"][e1.VARIABLES[-1]]["gain"] == 0
    a["fusion"] = .7299
    assert not e1.evaluate_g1_representation(rows, 301)["passed"]
    a["fusion"], b["layer_weights"] = .95, [1, 0]
    assert not e1.evaluate_g1_representation(rows, 301)["passed"]
    with pytest.raises(ValueError):
        e1.evaluate_g1_representation(rows, 300)


def _g2():
    rows = {}
    scales = np.array([1., 5., 2.])
    for service, name in zip(sc._SERVICES, ("P2_phys", "P2_std")):
        baseline = np.tile(scales[:, None], (1, 6))
        row = dict(decoder="D1", matched_targets=True, fractions=e1.G2["fractions"],
                   training_scales=scales, MI=baseline*1.1, LW_only_P2=baseline, legacy_qr=baseline*1.1,
                   random=np.tile(baseline*1.2, (100, 1, 1)), spatial_coverage=baseline*1.1)
        row[name] = np.array([.90, .90, 1.05])[:, None] * baseline
        rows[service] = row
    return rows


def test_g2_best_comparator_and_margin_both_services():
    rows = _g2()
    assert e1.evaluate_g2_placement(rows)["passed"]
    orders = e1.random_orders(range(20))
    assert orders == e1.random_orders(range(20)) and len(orders) == 100
    rows["physical"]["P2_phys"][0, 5] += .001
    assert not e1.evaluate_g2_placement(rows)["passed"]
    rows = _g2()
    rows[sc._SERVICES[1]]["MI"] *= .75
    result = e1.evaluate_g2_placement(rows)
    assert not result["passed"] and result["services"][sc._SERVICES[1]]["strongest"] == "MI"
    for losses in ([.3, .6, 1.051], [.3, 1., 1.]):
        rows = _g2()
        rows["physical"]["P2_phys"] = rows["physical"]["LW_only_P2"] * np.array(losses)[:, None]
        assert not e1.evaluate_g2_placement(rows)["passed"]


@pytest.mark.parametrize("changes", [dict(random=np.ones((99, 3, 6))), dict(matched_targets=False),
                                     dict(decoder="D2"), dict(fractions=[.1])])
def test_g2_matched_controls(changes):
    rows = _g2()
    rows["physical"].update(**changes)
    with pytest.raises(ValueError):
        e1.evaluate_g2_placement(rows)


def _g3(*, n_candidates=270, budgets=None):
    from sensingcompress.v2 import phase2c_controls as pc
    calendar = e1.service_calendar()
    layouts = e1.G3["layouts"]
    if budgets is None:
        budgets = sc.canonical_budget_grid(270)["effective_budgets"]
    actual = {m: np.array([.65]*(len(budgets)-1) + [.10]) for m in layouts}
    raw = {m: {p: actual[m].copy() for p in pc.PREDICTORS} for m in layouts}
    residual = {m: {p: np.zeros(len(budgets)) for p in pc.PREDICTORS} for m in layouts}
    origins = [dict(start=a, end=b, cells=50, activity=i, budgets=budgets, raw=raw,
                    actual=actual, log_ratio=residual) for i, (a, b) in enumerate(calendar["calibration"])]
    forecast = deepcopy(raw)
    for name in layouts:
        for p in (pc.pf.LW, pc.pf.REPLAY):
            forecast[name][p][-1] = .15
    frozen = e1.freeze_g3_policies(origins, forecast, budgets, 1., 1., 0, n_candidates=n_candidates)
    curves = {d: actual for d in [*calendar["evaluation"], calendar["partial"], calendar["shift"]]}
    return _fields(frozen), _fields(curves)


@pytest.mark.parametrize("budgets", [[15, 30, 60, 90, 150, 210], [1, 3],
                                     sc.canonical_budget_grid(300)["effective_budgets"],
                                     [0, *sc.canonical_budget_grid(270)["effective_budgets"]]])
def test_g3_rejects_legacy_and_noncanonical_grids(budgets):
    with pytest.raises(ValueError, match="budget"):
        _g3(budgets=budgets)


def test_g3_rejects_mixed_or_noncanonical_calibration_origin_budgets():
    from sensingcompress.v2 import phase2c_controls as pc
    calendar = e1.service_calendar()
    layouts = e1.G3["layouts"]
    canonical = sc.canonical_budget_grid(270)["effective_budgets"]
    noncanonical = sc.canonical_budget_grid(300)["effective_budgets"]
    actual = {m: np.array([.65] * (len(canonical) - 1) + [.10]) for m in layouts}
    raw = {m: {p: actual[m].copy() for p in pc.PREDICTORS} for m in layouts}
    residual = {m: {p: np.zeros(len(canonical)) for p in pc.PREDICTORS} for m in layouts}
    origins = [dict(start=a, end=b, cells=50, activity=i, budgets=canonical, raw=raw,
                    actual=actual, log_ratio=residual) for i, (a, b) in enumerate(calendar["calibration"])]
    origins[0] = dict(origins[0], budgets=noncanonical)
    with pytest.raises(ValueError, match="budget"):
        e1.freeze_g3_policies(origins, deepcopy(raw), canonical, 1., 1., 0, n_candidates=270)


@pytest.mark.parametrize("n_candidates", [True, 0, -1, 270., None])
def test_g3_requires_positive_integer_capacity(n_candidates):
    with pytest.raises(ValueError, match="positive integer"):
        _g3(n_candidates=n_candidates)


@pytest.mark.parametrize("change", ["budget", "capacity", "missing", "same_grid_different_capacity"])
def test_g3_rechecks_frozen_grid_and_shared_capacity(change):
    frozen, observations = _g3()
    field = frozen[e1.VARIABLES[1]]
    if change == "budget":
        field["budgets"][-1] += 1
    elif change == "missing":
        del field["n_candidates"]
    else:
        field["n_candidates"] = 300 if change == "capacity" else 271
    with pytest.raises(ValueError, match="G3"):
        e1.evaluate_g3_decision_sufficiency(frozen, observations)


def test_g3_utc_calendar_and_unchanged_cutoff_decisions():
    c = e1.service_calendar()
    blocks = c["calibration"] + c["evaluation"]
    assert len(c["calibration"]) == 6 and len(blocks) == 42
    assert all(b-a == timedelta(days=30) for a, b in blocks)
    assert all(x[1] == y[0] for x, y in zip(blocks, blocks[1:]))
    assert c["calibration"][-1][1] == date(2022, 1, 1)
    assert c["partial"] == (date(2024, 12, 16), date(2025, 1, 1))
    frozen, observations = _g3()
    assert e1.G3["budget_grid"] == "canonical_capacity_capped"
    grid = [1, 2, 5, 10, 13, 20, 27, 40, 54, 81, 135, 189]
    assert all(f["n_candidates"] == 270 and f["budgets"] == grid for f in frozen.values())
    signature = sc.canonical_sha256(frozen)
    output = e1.evaluate_g3_decision_sufficiency(frozen, observations)
    assert output["passed"] and output["primary"]
    assert sc.canonical_sha256(frozen) == signature
    for r in output["variables"].values():
        assert not r["graph_credit"] and r["stable"]
        assert r["partial"]["queries"] == r["shift"]["queries"] == 36
        full = r["full"][e1.G3["method"]]
        assert full["queries"] == 36*36 and full["success_coverage"] == 1
        assert full["boundary_queries"] == 9*3*36
        assert sum(b["queries"] for b in r["by_lead_year"].values()) == 36*36
    assert list(output["success_gains"].values()) == pytest.approx([1/12, 1/12])
    for obs in observations.values():
        obs[c["partial"]] = obs[c["shift"]] = {l: [99.]*len(grid) for l in e1.G3["layouts"]}
    output = e1.evaluate_g3_decision_sufficiency(frozen, observations, rotation=1)
    assert output["passed"] and not output["primary"]
    assert sc.canonical_sha256(frozen) == signature


def test_g3_frontiers_weight_fields_equally_with_different_achievable_counts():
    frozen, obs = _g3()
    first = e1.VARIABLES[0]
    # Only eleven ratios are attainable for the first field, all twelve for the others.
    for d in e1.service_calendar()["evaluation"]:
        for curve in obs[first][d].values():
            curve[-1] = .15
    report = e1.evaluate_g3_decision_sufficiency(frozen, obs)
    methods = [e1.G3["method"], "option_a_partial_pool", "latest_three_max", "all_six_max",
               "pooled_legacy", "calibrated_lw", "historical_d1_replay"]
    keys = ("ff_rate", "fa_rate", "success_coverage", "declarations", "achievable",
            "boundary_coverage", "feasible", "passed")
    for field in report["variables"].values():
        assert field["risk_coverage_frontier"] == [
            dict(method=m, **{k: field["full"][m][k] for k in keys}) for m in methods]
    macro = report["risk_coverage_frontier"]
    assert [p["method"] for p in macro] == methods
    assert macro[0]["ff_rate"] == pytest.approx(1/36)
    assert macro[0]["all_variables_feasible"] is False
    replay = macro[-1]
    assert replay["all_variables_feasible"] is True
    assert replay["fa_rate"] == pytest.approx((0 + 1/12 + 1/12)/3)
    assert replay["success_coverage"] == pytest.approx((1 + 11/12 + 11/12)/3)
    assert replay["declarations"] == 33*3*36 and replay["achievable"] == 35*3*36


@pytest.mark.parametrize("failure", ["unstable", "abstain", "increment", "risk_ceiling", "missing"])
def test_g3_no_win_by_failed_control_or_fragile_calibration(failure):
    frozen, obs = _g3()
    v = e1.VARIABLES[0]
    if failure == "missing":
        obs[v].pop(e1.service_calendar()["evaluation"][0])
        with pytest.raises(ValueError):
            e1.evaluate_g3_decision_sufficiency(frozen, obs)
        return
    if failure == "unstable":
        for call in frozen[v]["deleted"][0]:
            call["effective_b"] = 1
    if failure == "increment":
        for f in frozen.values():
            f["policies"]["calibrated_lw"] = f["policies"][e1.G3["method"]]
    if failure in ("abstain", "risk_ceiling"):
        for call in frozen[v]["policies"]["historical_d1_replay"]:
            call["effective_b"] = None if failure == "abstain" else 1
    report = e1.evaluate_g3_decision_sufficiency(frozen, obs)
    assert not report["passed"]
    if failure == "abstain":
        assert report["variables"][v]["full"]["historical_d1_replay"]["ff_rate"] is None
        assert report["success_gains"]["historical_d1_replay"] is None
        replay = report["risk_coverage_frontier"][-1]
        assert replay["ff_rate"] is None and replay["all_variables_feasible"] is False
        assert replay["success_coverage"] == pytest.approx((0 + 11/12 + 11/12)/3)


def test_g3_exact_count_risk_limits():
    counts = dict(declarations=20, achievable=20, false_feasible=1, false_abstain=4,
                  boundary_queries=4, boundary_declarations=1, successes=19)
    assert e1._risk_summary(counts)["passed"]
    for change in (dict(false_feasible=2), dict(false_abstain=5), dict(achievable=19),
                   dict(declarations=19), dict(boundary_queries=5)):
        assert not e1._risk_summary(dict(counts, **change))["passed"]
    assert e1._risk_summary(dict(counts, boundary_queries=0, boundary_declarations=0))["passed"]
    assert e1._risk_summary(dict(counts, declarations=0, false_feasible=0))["ff_rate"] is None


def _g4():
    outages = np.full((3, 3, 100, 2), .5)
    outages[..., 1] -= np.array([.03, .04, -.01])[:, None, None]
    return _fields(dict(candidates=list(range(20)), P2=[1, 2, 3, 4], P4=[1, 2, 3, 5],
                        redundancy=.05, training_risks=[.4, .3, .6], normal_nrmse=[.5, .51],
                        outage_nrmse=outages, installed_losses=np.ones_like(outages),
                        matched_targets_decoder_masks=True))


def test_paired_outage_design_and_exact_g4_limits():
    args = (list(range(20)), [(130+i, -25) for i in range(20)], np.eye(20))
    trials = list(e1.outage_scenarios(*args))
    assert trials == list(e1.outage_scenarios(*args)) and len(trials) == 900
    assert len({(s["family"], s["severity"], s["seed"]) for s in trials}) == 900
    for s in trials:
        assert s["end_day"]-s["start_day"] == 7 and 0 <= s["start_day"] < s["end_day"] <= 1096
        assert len(set(s["failed"])) == round(20*s["severity"])
    result = e1.evaluate_g4_resilience(_g4())
    assert result["passed"] and result["mixed_gain"] == pytest.approx(.02)
    assert result["family_gains"]["geographic"] == pytest.approx(-.01)


@pytest.mark.parametrize("failure", ["normal", "family", "mixed", "identical", "zero", "unpaired", "decoder"])
def test_g4_hard_failures(failure):
    rows = _g4()
    r = rows[e1.VARIABLES[0]]
    if failure == "normal":
        r["normal_nrmse"][1] = .511
    elif failure == "family":
        r["outage_nrmse"][2, :, :, 1] += .01
        r["outage_nrmse"][0, :, :, 1] -= .02
    elif failure == "mixed":
        r["outage_nrmse"][0, :, :, 1] += .001
    elif failure == "identical":
        r["P4"] = r["P2"][::-1]
    elif failure == "zero":
        r.update(redundancy=0, training_risks=[.1, .2, .3])
    else:
        if failure == "unpaired":
            r["outage_nrmse"] = r["outage_nrmse"][:, :, :-1]
        else:
            r["matched_targets_decoder_masks"] = False
        with pytest.raises(ValueError):
            e1.evaluate_g4_resilience(rows)
        return
    assert not e1.evaluate_g4_resilience(rows)["passed"]


def _transfer():
    outcomes, predictions = {}, []
    grid = sc.canonical_budget_grid(270)["effective_budgets"]
    for v, metric, placement, rotation in product(e1.VARIABLES, sc._SERVICES, sc._PLACEMENTS, range(3)):
        held = list(range(rotation*30, (rotation+1)*30))
        valid = {s: e1.EVAL_TICKS//2 if i < 27 else 0 for i, s in enumerate(held)}
        hit = rotation != 2
        errors = [1.] + ([.2] if hit else [.6])*len(grid)
        outcomes[v, metric, placement, rotation] = dict(valid_ticks=valid, budgets=[0, *grid], errors=errors)
        models = {}
        for m in ("path_a", *e1.L1["nulls"]):
            p = (.9 if hit else .1) if m == "path_a" else .5
            mass = np.r_[p, np.zeros(len(grid)-1), 1-p]
            logs = np.log(np.maximum(mass, 1e-300))
            models[m] = dict(log_probabilities=logs.tolist(), achievability=p,
                             central_90_interval=adapter.discrete_central_interval(logs, grid))
        for eps in sc._EPS_RATIOS:
            predictions.append(dict(variable=v, metric=metric, placement=placement, rotation=rotation,
                                    eps_ratio=eps, baseline_scale=1., eps_abs=eps, n_supported=300,
                                    n_candidates=270, effective_budgets=grid, budgets=[0, *grid],
                                    held_site_ids=held, models=deepcopy(models)))
    return _reseal(dict(predictions=predictions, provenance_tag="level1_train_informed_transfer",
                        source_freeze_sha256=adapter.STAGE3B_FREEZE_SHA256)), outcomes


def test_level1_full_denominators_zero_anchor_and_tail():
    frozen, observed = _transfer()
    output = e1.evaluate_level1_scaling_transfer(frozen, observed)
    assert output["passed"] and output["nominal"] == 108 and len(output["cells"]) == 12
    assert output["macro"]["path_a"] == pytest.approx([-np.log(.9), .01])
    for r in output["variables"].values():
        assert (r["scored"], r["positive_hits"], r["censored"]) == (36, 24, 12)
        assert r["open_intervals"] == 36 and r["interval_coverage"] == 1
        assert all(a["resolved"] == 27 for a in r["support"])
    first, second = list(observed.values())[:2]
    first["errors"][0] = .1
    assert e1.evaluate_level1_scaling_transfer(frozen, observed)["passed"]
    second["errors"] = None
    result = e1.evaluate_level1_scaling_transfer(frozen, observed)
    assert not result["adequate"] and not result["passed"]
    counts = result["variables"][e1.VARIABLES[0]]
    assert counts["zero_anchor_hits"] == 2 and counts["unscorable"] == 2 and counts["nominal"] == 36


@pytest.mark.parametrize("failure", ["identity", "provenance", "budget", "cohort", "missing",
                                    "support", "one_variable", "brier", "log_tie"])
def test_level1_rejects_incomplete_support_or_weaker_transfer(failure):
    frozen, obs = _transfer()
    if failure in ("identity", "provenance", "budget", "cohort", "missing"):
        p = frozen["predictions"][0]
        if failure == "identity":
            p["held_site_ids"] = list(range(30, 60))
        elif failure == "budget":
            p["effective_budgets"] = [1]
        elif failure == "cohort":
            p["n_supported"] = 299
        elif failure == "provenance":
            frozen["source_freeze_sha256"] = "c"*64
        else:
            frozen["predictions"].pop()
        with pytest.raises(ValueError):
            e1.evaluate_level1_scaling_transfer(_reseal(frozen), obs)
        return
    if failure == "support":
        for (v, _, _, r), outcome in obs.items():
            if v == e1.VARIABLES[0] and r == 0:
                outcome["valid_ticks"][0] -= 1
    for p in frozen["predictions"]:
        models = p["models"]
        if failure == "log_tie" or (failure == "one_variable" and p["variable"] != e1.VARIABLES[-1]):
            models[e1.L1["nulls"][-1]] = models["path_a"]
        elif failure == "brier":
            models["path_a"]["achievability"] = 1-models["path_a"]["achievability"]
    assert not e1.evaluate_level1_scaling_transfer(_reseal(frozen), obs)["passed"]


def test_shared_year_strata_and_recomputed_first_hits():
    samples = []
    signal = np.random.default_rng(12).normal(size=e1.EVAL_TICKS)
    def rescore(idx):
        samples.append(idx)
        rmse = np.sqrt(np.mean(signal[idx]**2))
        return sc.extract_first_hit_outcome([0, 1], [2., rmse], 1., 1.)["no_hit"]
    outcomes = e1.stratified_block_bootstrap(rescore, replicates=20)
    assert set(outcomes) == {False, True}
    for idx in samples:
        assert len(idx) == e1.EVAL_TICKS
        for a, b in [(0, 2920), (2920, 5840), (5840, 8768)]:
            assert min(idx[a:b]) >= a and max(idx[a:b]) < b
            assert np.all(np.diff(idx[a:a+240]) == 1)
    assert len(list(e1.spatial_deletions([(132,-25), (133,-25), (140,-25)]))) == 2


def test_offline_commands_and_document_pin():
    from scripts.v2 import verify_phase2d_preregistration as cli
    assert cli.main(["check-registry"])["entry_count"] == 15
    receipt = cli.main(["check-e1-spec"])
    assert receipt["access"] == "sealed" and receipt["synthetic_eligible"] == 300
    assert receipt["upstream_release_verified"] is True
    assert receipt["spec_sha256"] == cli.SPEC_SHA256 == sc.canonical_sha256(e1.SPEC)
    document = cli.DOCUMENT.read_text(encoding="utf-8")
    assert receipt["document_sha256"] == cli.DOCUMENT_SHA256 == sha256(document.encode()).hexdigest()
    source = e1.SPEC["source"]
    assert source["upstream_release"] == "NOAA GHCNh Version 1.1.0 (Updated March 10, 2026)"
    assert receipt["upstream_documentation_sha256"] == source["upstream_documentation_sha256"]
    assert receipt["companion_documentation_sha256"] == source["companion_documentation_sha256"]
    assert source["upstream_documentation_sha256"] in document
    assert len(source["companion_documentation_sha256"]) == 3
    assert all(pin in document for pin in source["companion_documentation_sha256"].values())


@pytest.mark.parametrize("pin", ["SPEC_SHA256", "DOCUMENT_SHA256"])
def test_e1_rejects_changed_pin(monkeypatch, pin):
    from scripts.v2 import verify_phase2d_preregistration as cli
    monkeypatch.setattr(cli, pin, "0"*64)
    with pytest.raises(ValueError, match="digest"):
        cli.check_e1_spec()


def test_e1_rejects_wrong_country_reference_even_after_document_update(tmp_path, monkeypatch):
    from scripts.v2 import verify_phase2d_preregistration as cli
    pin = e1.SPEC["source"]["companion_documentation_sha256"]["ghcn-countries.txt"]
    document = cli.DOCUMENT.read_text(encoding="utf-8").replace(pin, "0"*64)
    path = tmp_path / "preregistration.md"
    path.write_text(document, encoding="utf-8")
    monkeypatch.setattr(cli, "DOCUMENT", path)
    monkeypatch.setattr(cli, "DOCUMENT_SHA256", sha256(document.encode()).hexdigest())
    with pytest.raises(ValueError, match="ghcn-countries.txt"):
        cli.check_e1_spec()


def test_verification_subprocess_audit_and_receipt(tmp_path, suite):
    script = Path(__file__).resolve().parents[1] / "scripts/v2/verify_phase2d_preregistration.py"
    source, receipt = tmp_path / "suite.json", tmp_path / "receipt.json"
    command = [sys.executable, "-B", str(script), "verify-adapter",
               "--out-json", str(receipt), "--frozen-suite-json"]
    # An absent synthetic path distinguishes an audit denial from a normal file-open error.
    denied = subprocess.run([*command, str(tmp_path / "absent.NPZ")], capture_output=True)
    assert denied.returncode and b"blocks all NPZ access" in denied.stderr and not receipt.exists()
    source.write_text(json.dumps(suite), encoding="utf-8")
    command.append(str(source))
    default = subprocess.run(command, capture_output=True)
    assert default.returncode and b"does not match expected_freeze_sha256" in default.stderr
    assert not receipt.exists()
    command.extend(["--expected-freeze-sha256", suite["freeze_sha256"]])
    denied = subprocess.run(command, capture_output=True)
    assert denied.returncode and b"requires --allow-synthetic-freeze" in denied.stderr
    assert not receipt.exists()
    check = subprocess.run([*command, "--allow-synthetic-freeze"], capture_output=True, check=True)
    report = json.loads(receipt.read_text(encoding="utf-8"))
    assert json.loads(check.stdout) == report
    assert report["is_production_primary_freeze"] is False
    assert report["npz_files_opened"] == 0 and report["n_model_target_pairs"] == 1800
    assert report["max_abs_error"] <= 1e-10 and report["freeze_sha256"] == suite["freeze_sha256"]


def test_training_design_to_adapter_and_scoring(suite, monkeypatch):
    synthetic_pin = suite["freeze_sha256"]
    monkeypatch.setitem(e1.L1, "freeze_sha256", synthetic_pin)
    model = adapter.FrozenStage3BAdapter.from_frozen_suite(suite, expected_freeze_sha256=synthetic_pin)
    catalog = [_station(i) for i in range(300)]
    matrix = _training_matrix()
    plan = e1.training_design(catalog, {s["physical_site_id"]: matrix for s in catalog})
    fits = _fields(dict(site_ids=plan["physical_sites"], train_ticks=e1.TRAIN_TICKS,
                        train_end=e1.SPEC["train"][1], placement=np.eye(300), d_eff=14.))
    frozen = e1.freeze_level1_predictions(model, plan, fits)
    for fit in fits.values():
        fit.update(val_available=object(), errors=object(), Y_val_raw=object(), mask_val=object())
    assert e1.freeze_level1_predictions(model, plan, fits) == frozen
    assert len(frozen["predictions"]) == 108
    outcomes = {}
    for p in frozen["predictions"]:
        order = p["installation_order"]
        assert len(set(order)) == 189 and set(order).isdisjoint(p["held_site_ids"])
        assert set(order) <= set(p["candidate_site_ids"])
        key = p["variable"], p["metric"], p["placement"], p["rotation"]
        observed = [p["baseline_scale"]] * len(p["budgets"])
        outcomes[key] = dict(budgets=p["budgets"], errors=observed,
                             valid_ticks=dict.fromkeys(p["held_site_ids"], e1.EVAL_TICKS))
    report = e1.evaluate_level1_scaling_transfer(frozen, outcomes)
    assert report["adequate"] and all(r["censored"] == 36 for r in report["variables"].values())
    fits[e1.VARIABLES[0]]["train_end"] = e1.SPEC["eval"][1]
    with pytest.raises(ValueError, match="calendar"):
        e1.freeze_level1_predictions(model, plan, fits)
    with pytest.raises(ValueError, match="feasible"):
        e1.freeze_level1_predictions(model, {"status": "infeasible_insufficient_common_sites"}, {})


def test_joint_targets_signed_anomalies_and_station_closure():
    design = dict(status="eligible", physical_sites=["land", "closed"])
    x = np.full((e1.TRAIN_TICKS, 3), 5.)
    x[1::8] = 10.
    x[0] = [99, np.nan, 5]
    y = np.full((e1.EVAL_TICKS, 3), 3.)
    y[2, 1] = np.nan
    views = dict(e1.paired_field_views(design, {"land": x, "closed": x}, {"land": y, "new": y}))
    assert list(views) == ["land", "closed"] and not views["closed"]["mask"].any()
    assert np.isnan(views["land"]["raw"][2]).all()
    assert views["land"]["anomalies"][:2].tolist() == [[-2]*3, [-7]*3]


