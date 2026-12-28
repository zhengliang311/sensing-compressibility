"""Synthetic requests only. The registry contains no observations or inventories."""

from copy import deepcopy
from pathlib import Path

import pytest

from sensingcompress.v2.phase2d_registry import (
    RELEASE_ID,
    authorize_phase2d_request,
    check_registry,
    load_registry,
    registry_sha256,
    validate_release_namespace,
)

CONFIG = Path(__file__).resolve().parents[1] / "configs/phase2d_exposure_registry.json"
NOAA = "noaa_ghcnh_australia_e1_2022_2024"
USGS = "usgs_conus_L2_q_2023_2024"
HUB = "hubeau_L1_q_2023_2024"
LAMA = "lamah_ce_L0_q_2016_2017"
WEB = "webtris_uk_2024_04_01_to_2024_06_30"
PEMS = "pems_d4_2026_05_11_to_2026_05_31"
EPA = "epa_us_2023_2024"
LEGACY = "V2_SEALED_WITH_LEGACY_V1_OVERLAP"
AUDIT = "SEALED_AFTER_OVERLAP_AUDIT"
ELIGIBLE = "SEALED_ELIGIBLE"
RULINGS = {
    NOAA: ("STRICT_BLIND_SEALED", "2022-01-01", "2024-12-31"),
    USGS: (ELIGIBLE, "2023-01-01", "2024-12-31"),
    "usgs_huc05_L0_q_2023_2024": (ELIGIBLE, "2023-01-01", "2024-12-31"),
    "usgs_mississippi_L1_q_2023_2024": (ELIGIBLE, "2023-01-01", "2024-12-31"),
    HUB: (ELIGIBLE, "2023-01-01", "2024-12-31"),
    LAMA: ("CONDITIONAL_SEALED", "2016-01-01", "2017-12-31"),
    WEB: (AUDIT, "2024-04-01", "2024-06-30"),
    "webtris_uk_2024_03_04_to_2024_03_24": (LEGACY, "2024-03-04", "2024-03-24"),
    PEMS: (AUDIT, "2026-05-11", "2026-05-31"),
    "pems_d4_2026_05_04_to_2026_05_10": (LEGACY, "2026-05-04", "2026-05-10"),
    EPA: (LEGACY, "2023-01-01", "2024-12-31"),
    "epa_us_2022": ("DEV_EXPOSED", "2022-01-01", "2022-12-31"),
    "eea_europe_2023_2024": (LEGACY, "2023-01-01", "2024-12-31"),
    "tamu_and_simbench_q4_2016": (LEGACY, "2016-10-01", "2016-12-31"),
    "feederbw_2024_11_to_2025_03": ("DEV_ONLY", "2024-11-01", "2025-03-31"),
}


@pytest.fixture
def registry():
    return load_registry(CONFIG)


def entry(registry, key):
    return next(row for row in registry["entries"] if row["entry_id"] == key)


def request_for(registry, key=NOAA, **overrides):
    row = entry(registry, key)
    req = {k: row[k] for k in ("provider", "product_version", "panel_id", "time_convention",
                               "inclusive_date_start", "inclusive_date_end")}
    q = row["quantity"]
    if isinstance(q, list):
        q = q[0]
    unit = row["unit"]
    req.update(quantity=q, unit=unit[q] if isinstance(unit, dict) else unit,
               station_ids=["001", "002"], source_sha256="b" * 64, purpose="strict_confirmation",
               min_ts=row["inclusive_date_start"] + "T10:00",
               max_ts=row["inclusive_date_end"] + "T10:00")
    return dict(req, **overrides)


def test_complete_dated_registry_and_canonical_digest(registry):
    assert {r["entry_id"]: (r["exposure_role"], r["inclusive_date_start"], r["inclusive_date_end"])
            for r in registry["entries"]} == RULINGS
    receipt = check_registry(CONFIG)
    assert receipt["entry_count"] == 15
    assert set(receipt["rejected_strict_requests"]) == {
        key for key, (role, *_) in RULINGS.items() if role not in {ELIGIBLE, "STRICT_BLIND_SEALED"}
    }
    assert receipt["registry_sha256"] == registry_sha256(dict(reversed(registry.items())))
    assert entry(registry, NOAA)["dev_model_provenance"] == dict(
        train_start="2018-01-01", train_end="2021-12-31")
    assert entry(registry, EPA)["constraints"]["legacy_daily"] == "test_years=2023-2024"
    assert "689" in entry(registry, EPA)["constraints"]["eligibility"]
    assert "test_frac=0.30" in entry(registry, EPA)["constraints"]["legacy_hourly"]
    assert entry(registry, PEMS)["constraints"]["legacy_cache"] == "20260413_20260510"


@pytest.mark.parametrize("key", RULINGS)
def test_purpose_allowlist_including_all_negative_cases(registry, key):
    req = request_for(registry, key, overlap_audit_sha256="c" * 64, degimpact_excluded=True)
    role = RULINGS[key][0]
    if role in {LEGACY, "DEV_EXPOSED", "DEV_ONLY"}:
        with pytest.raises(ValueError, match=role):
            authorize_phase2d_request(registry, req, allow_conditional={key})
        req["purpose"] = "robustness_only"
        if role != LEGACY:
            with pytest.raises(ValueError, match=role):
                authorize_phase2d_request(registry, req)
            return
    result = authorize_phase2d_request(registry, req, allow_conditional={key})
    assert result["entry_id"] == key and result["exposure_role"] == role


def test_nested_parent_and_provider_units(registry):
    result = authorize_phase2d_request(registry, request_for(registry, USGS))
    assert result["parent_group"] == "usgs"
    assert len(result["matched_entry_ids"]) == 3
    assert entry(registry, USGS)["constraints"]["analysis_role"] == "primary"
    assert [entry(registry, key)["constraints"]["analysis_role"]
            for key in result["matched_entry_ids"] if key != USGS] == ["nested_sensitivity"] * 2
    assert entry(registry, HUB)["constraints"]["source_conversion"] == "L/s /1000.0"
    assert authorize_phase2d_request(registry, request_for(registry, HUB))["parent_group"] != "usgs"
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, request_for(registry, HUB, unit="L/s"))


@pytest.mark.parametrize("field", ["provider", "panel_id", "quantity", "unit", "product_version",
                                    "station_alias_namespace", "time_convention", "parent_group"])
def test_unknown_identity(registry, field):
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, request_for(registry, **{field: "unknown"}))


@pytest.mark.parametrize("changes", [
    dict(station_ids=["001", "usgs::001"]), dict(station_ids=["001", "USGS-001"]),
    dict(physical_station_ids=["usgs:9", "usgs::9"]), dict(station_ids=["", "002"]),
    dict(station_ids=[]), dict(source_sha256=""), dict(source_sha256="unverified"),
    dict(inclusive_date_start="2023-02-29"), dict(inclusive_date_start="2025-01-01"),
    dict(inclusive_date_end="2025-01-01"), dict(min_ts="2024-10-10", max_ts="2024-08-08"),
    dict(min_ts="2022-12-31"), dict(max_ts="2025-01-01"), dict(max_ts=""),
    dict(role="train"), dict(purpose="training"), dict(process_role="train"),
    dict(train_start="2023-01-01", train_end="2024-12-31"),
    dict(dev_model_provenance=dict(train_start="2023-01-01", train_end="2024-12-31")),
])
def test_invalid_source_or_training_request(registry, changes):
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, request_for(registry, USGS, **changes))


def test_source_required_by_default_and_immutable_provenance(registry):
    req = request_for(registry)
    del req["source_sha256"]
    with pytest.raises(ValueError, match="source_sha256"):
        authorize_phase2d_request(registry, req)
    authorize_phase2d_request(registry, req, require_source_sha256=False)
    req["source_sha256"] = "a" * 64
    entry(registry, NOAA)["dev_model_provenance"]["train_end"] = "2022-01-01"
    with pytest.raises(ValueError, match="overlaps"):
        authorize_phase2d_request(registry, req)


def test_noaa_registered_quantities_and_disjoint_training(registry):
    for q, unit in [("air_temperature", "degC"), ("sustained_wind_speed", "m/s"), ("SLP", "hPa")]:
        authorize_phase2d_request(registry, request_for(registry, quantity=q, unit=unit))
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, request_for(
            registry, inclusive_date_start="2018-01-01", inclusive_date_end="2021-12-31"))


def test_conditions_apply_to_all_stages(registry):
    req = request_for(registry, LAMA)
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, req, allow_conditional={LAMA})
    req["degimpact_excluded"] = True
    with pytest.raises(ValueError):
        authorize_phase2d_request(registry, req)
    for field in ("eligibility", "features", "tuning", "inference"):
        with pytest.raises(ValueError, match="degimpact"):
            authorize_phase2d_request(registry, dict(req, **{field: ["degimpact"]}),
                                      allow_conditional={LAMA})
    req["purpose"] = "conditional_confirmation"
    authorize_phase2d_request(registry, req, allow_conditional={LAMA})


@pytest.mark.parametrize("key,changes", [
    (PEMS, dict(min_ts="2026-05-10T23:59:59")),
    (PEMS, dict(min_ts="2026-05-11T07:59:59Z")),
    (PEMS, dict(max_ts="2026-05-31T16:00:00")),
    (WEB, dict(min_ts="2024-03-24T00:00:00Z")),
    (WEB, dict(min_ts="2024-04-01T00:59:59")),
    (WEB, dict(min_ts="2024-04-01T00:30:00+01:00")),
    (WEB, dict(max_ts="2024-06-30T23:05:00Z")),
    (NOAA, dict(min_ts="2022-01-01T00:15:00+10:00")),
    (NOAA, dict(min_ts="2021-12-31T22:30:00-02:00")),
    (EPA, dict(purpose="robustness_only", min_ts="2022-12-31T23:00:00Z")),
])
def test_full_unfiltered_file_must_fit_both_calendars(registry, key, changes):
    req = request_for(registry, key, overlap_audit_sha256="a" * 64, **changes)
    with pytest.raises(ValueError, match="local or UTC"):
        authorize_phase2d_request(registry, req)


@pytest.mark.parametrize("key,first,last", [
    (WEB, "2024-04-01T01:00:00", "2024-06-30T22:59:59Z"),
    (PEMS, "2026-05-11T08:00:00Z", "2026-05-31T15:59:59"),
])
def test_date_bounds_after_overlap_audit(registry, key, first, last):
    req = request_for(registry, key, min_ts=first, max_ts=last)
    with pytest.raises(ValueError, match="overlap_audit_sha256"):
        authorize_phase2d_request(registry, req)
    authorize_phase2d_request(registry, dict(req, overlap_audit_sha256="a" * 64))


def test_physical_alias_interior_conflict_and_precedence(registry):
    req = request_for(registry, USGS)
    for key, role, purpose in [
        ("prior", LEGACY, "robustness_only"), ("exposed", "DEV_EXPOSED", "dev_only_prohibited"),
        ("excluded", "DEV_ONLY", "dev_only_prohibited"),
    ]:
        registry["entries"].append(dict(
            entry(registry, HUB), entry_id=key, station_ids=["201"], physical_station_ids=["usgs::001"],
            inclusive_date_start="2023-12-15", inclusive_date_end="2023-12-15",
            exposure_role=role, approved_purpose=purpose, outcome_authorization=purpose))
        with pytest.raises(ValueError, match=role):
            authorize_phase2d_request(registry, req)
    authorize_phase2d_request(registry, dict(req, station_ids=["002"]))
    with pytest.raises(ValueError, match="DEV_ONLY"):
        authorize_phase2d_request(registry, dict(req, station_ids=["003"],
                                                physical_station_ids=["hubeau:201"]))


def test_transitive_aliases_from_registered_rosters(registry):
    req = request_for(registry, USGS, station_ids=["001"])
    entry(registry, USGS).update(station_ids=["001"], physical_station_ids=["shared:11"])
    hub = entry(registry, HUB)
    hub.update(station_ids=["201"], physical_station_ids=["shared:11"])
    registry["entries"].append(dict(
        hub, entry_id="prior", station_ids=["201"], physical_station_ids=["hubeau:201"],
        exposure_role=LEGACY, approved_purpose="robustness_only",
        outcome_authorization="robustness_only"))
    with pytest.raises(ValueError, match=LEGACY):
        authorize_phase2d_request(registry, req)
    with pytest.raises(ValueError, match="UNREGISTERED station"):
        authorize_phase2d_request(registry, dict(req, station_ids=["003"]))
    with pytest.raises(ValueError, match="Duplicate registered physical"):
        authorize_phase2d_request(registry, dict(req, station_ids=["001", "003"],
                                                physical_station_ids=["001", "hubeau::201"]))


def test_cross_panel_provenance_conflict(registry):
    hub = entry(registry, HUB)
    hub.update(station_ids=["201"], physical_station_ids=["usgs::001"],
               inclusive_date_start="2021-12-01", inclusive_date_end="2021-12-31")
    with pytest.raises(ValueError, match="reuses outcome dates"):
        authorize_phase2d_request(registry, request_for(registry, USGS))


@pytest.fixture
def release():
    train = dict(attempt_id="a", host="train-node", release_id=RELEASE_ID, process_id="101",
                 role="train", can_read_outcomes=False, environment="env1", code_ref="code1",
                 inputs_ref="train-only", status="completed")
    failed = dict(train, attempt_id="b", process_id="102", host="eval-node", role="eval",
                  inputs_ref="frozen-a", can_read_outcomes=True, status="failed",
                  score_start="2026-12-20T12:30:00Z", failure_reason="technical",
                  affected_outcomes=["pending-1"], pre_score_attestation=dict(
                      attested_at="2026-12-20T12:29:59Z", release_id=RELEASE_ID,
                      train_attempt_id="a", eval_attempt_id="b", forecasts_frozen=True,
                      outcomes_sealed_at_freeze=True))
    resumed = dict(failed, attempt_id="c", process_id="103", recovery_of="b", status="ready",
                   byte_identical_recovery=True, score_start="2026-12-21T12:30:00Z",
                   pre_score_attestation=dict(failed["pre_score_attestation"], eval_attempt_id="c",
                                              attested_at="2026-12-21T12:00:00Z"))
    del resumed["affected_outcomes"], resumed["failure_reason"]
    return dict(release_id=RELEASE_ID, preregistered_release_id=RELEASE_ID,
                scheduleurm_hosts=[dict(host=h, release_id=RELEASE_ID)
                                   for h in ("train-node", "eval-node")],
                prior_attempts=deepcopy([train, failed]), attempts=[train, failed, resumed])


def test_release_namespace_keeps_technical_failure(release):
    original = deepcopy(release)
    assert validate_release_namespace(release)
    assert release == original
    del release["attempts"][1]
    with pytest.raises(ValueError, match="history"):
        validate_release_namespace(release)


@pytest.fixture
def archived_ready(release):
    release["prior_attempts"] = deepcopy(release["attempts"])
    return release


def test_archived_ready_can_stay_ready_or_complete(archived_ready):
    assert validate_release_namespace(archived_ready)
    archived_ready["attempts"][-1]["status"] = "completed"
    assert validate_release_namespace(archived_ready)
    assert archived_ready["prior_attempts"][-1]["status"] == "ready"


@pytest.mark.parametrize("status", ["ready", "completed", "failed"])
def test_only_technical_failure_allows_next_recovery(archived_ready, status):
    current = archived_ready["attempts"][-1]
    recovery = dict(current, attempt_id="d", process_id="104", recovery_of="c",
                    score_start="2026-12-21T12:31:00Z", pre_score_attestation=dict(
                        current["pre_score_attestation"], eval_attempt_id="d",
                        attested_at=current["score_start"]))
    current["status"] = status
    if status == "failed":
        current.update(failure_reason="technical", affected_outcomes=["pending-2"])
    assert validate_release_namespace(archived_ready)
    archived_ready["attempts"].append(recovery)
    if status == "failed":
        assert validate_release_namespace(archived_ready)
    else:
        with pytest.raises(ValueError, match="technical recovery"):
            validate_release_namespace(archived_ready)


@pytest.mark.parametrize("status", ["completed", "failed"])
@pytest.mark.parametrize("change", [
    lambda a: a.update(process_id="999"),
    lambda a: a.update(host="train-node"),
    lambda a: a.update(score_start="2026-12-21T12:31:00Z"),
    lambda a: a["pre_score_attestation"].update(attested_at="2026-12-21T11:59:59Z"),
    lambda a: a.update(recovery_of="a"),
    lambda a: a.update(byte_identical_recovery=1),
])
def test_finalizing_ready_preserves_custody(archived_ready, status, change):
    current = archived_ready["attempts"][-1]
    current["status"] = status
    if status == "failed":
        current.update(failure_reason="technical", affected_outcomes=["pending-2"])
    change(current)
    with pytest.raises(ValueError, match="history"):
        validate_release_namespace(archived_ready)


@pytest.mark.parametrize("details", [
    dict(status="completed", failure_reason="technical"),
    dict(status="completed", affected_outcomes=["pending-2"]),
    dict(status="failed", failure_reason=" ", affected_outcomes=["pending-2"]),
    dict(status="failed", failure_reason="technical", affected_outcomes=[]),
    dict(status="failed", failure_reason="technical", affected_outcomes="pending-2"),
])
def test_finalizing_ready_validates_failure_details(archived_ready, details):
    archived_ready["attempts"][-1].update(details)
    with pytest.raises(ValueError):
        validate_release_namespace(archived_ready)


def test_nontrailing_prior_ready_is_invalid(release):
    release["prior_attempts"][0]["status"] = "ready"
    with pytest.raises(ValueError, match="final prior attempt"):
        validate_release_namespace(release)


@pytest.mark.parametrize("old,new", [
    ("completed", "completed"), ("failed", "failed"),
    ("completed", "failed"), ("failed", "completed"),
    ("completed", "ready"), ("failed", "ready"),
])
def test_terminal_attempt_is_immutable(release, old, new):
    current = release["attempts"][-1]
    failure = dict(failure_reason="technical", affected_outcomes=["pending-2"])
    archived = dict(current, status=old)
    if old == "failed":
        archived.update(failure)
    release["prior_attempts"].append(archived)
    current["status"] = new
    if new == "failed":
        current.update(failure)
    if old == new:
        current["process_id"] = "999"
    with pytest.raises(ValueError, match="history"):
        validate_release_namespace(release)


@pytest.mark.parametrize("attested,start", [
    ("12:28:00Z", "12:29:00Z"), ("12:29:59Z", "12:30:00Z"),
    ("13:29:59+01:00", "12:31:00Z"),
])
def test_recovery_must_follow_failed_start(release, attested, start):
    resumed = release["attempts"][-1]
    resumed["pre_score_attestation"]["attested_at"] = "2026-12-20T" + attested
    resumed["score_start"] = "2026-12-20T" + start
    with pytest.raises(ValueError, match="Recovery must follow"):
        validate_release_namespace(release)


@pytest.mark.parametrize("change", [
    lambda m: m.update(preregistered_release_id="unapproved"),
    lambda m: m["scheduleurm_hosts"][1].update(release_id="different"),
    lambda m: m["attempts"][-1].update(release_id="different"),
    lambda m: m["attempts"][-1].update(process_id="102"),
    lambda m: m["attempts"][-1].update(role="train"),
    lambda m: m["attempts"][-1].update(can_read_outcomes=False),
    lambda m: m["attempts"][-1].update(attempt_id="b"),
    lambda m: m["attempts"][1].update(affected_outcomes=[]),
    lambda m: m["attempts"][-1].update(inputs_ref="changed"),
    lambda m: m["attempts"][-1].update(byte_identical_recovery=False),
    lambda m: m["attempts"][-1].pop("recovery_of"),
    lambda m: m["attempts"][-1].pop("pre_score_attestation"),
    lambda m: m["attempts"][-1]["pre_score_attestation"].update(forecasts_frozen=False),
    lambda m: m["attempts"][-1]["pre_score_attestation"].update(train_attempt_id="b"),
    lambda m: m["attempts"][-1]["pre_score_attestation"].update(attested_at="2026-12-22T12:00Z"),
])
def test_invalid_release(release, change):
    change(release)
    with pytest.raises(ValueError):
        validate_release_namespace(release)


def test_outcome_based_retries_and_shared_process_rejected(release):
    release["prior_attempts"] = []
    release["attempts"][1]["failure_reason"] = "unfavorable"
    with pytest.raises(ValueError, match="technical recovery"):
        validate_release_namespace(release)
    release["attempts"][1].update(failure_reason="technical", host="train-node", process_id="101")
    with pytest.raises(ValueError, match="shared process"):
        validate_release_namespace(release)
