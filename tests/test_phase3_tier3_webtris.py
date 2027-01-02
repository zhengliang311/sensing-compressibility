"""Synthetic Stage 3A inputs and mocked WebTRIS replies only."""
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import gzip
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import stat
import sys
from urllib.parse import urlencode

import numpy as np
import pytest
import requests
from scipy import sparse
from threadpoolctl import threadpool_limits

from scripts.v2 import run_phase3_robustness_temporal as robustness
from scripts.v2 import run_phase3_tier3_webtris as cli
from sensingcompress.v2 import phase3_tier3_webtris_custody as c


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("Unexpected live request")

    monkeypatch.setattr(requests.Session, "send", unexpected)
    with threadpool_limits(limits=1):
        yield


def read(path):
    return json.loads(path.read_bytes())


def grant(receipt):
    return dict(authorized=True, expected_spec_sha256=receipt["spec_sha256"],
                expected_freeze_receipt_sha256=receipt["freeze_receipt_sha256"],
                expected_dev_splits_sha256=receipt["dev_splits_sha256"],
                tier1_codex_audit_sha256="a"*64, tier2_web_review_sha256="b"*64,
                authorization_issued_at_utc="2027-01-02T00:00:00Z")


def test_registered_utc_partition():
    spec = c.check_spec()
    assert spec["protocol_id"] == "phase3_tier3_webtris_v1"
    assert spec["access"] == "sealed"
    assert spec["registry_entry_id"] == "webtris_uk_2024_04_01_to_2024_06_30"
    assert spec["stage3b_primary_freeze_sha256"] == c.STAGE3B_FREEZE_SHA256
    assert spec["decoders"] == ["D1_graph_reg_lmmse", "D3_graph", "D4_signed_readout"]
    assert spec["decoder_budget_fracs"] == [.1, .2, .5]
    assert spec["decoder_rotation"] == 0 and spec["decoder_placement"] == "P2_phys"
    assert spec["d4_training"] == dict(epochs=80, batch_size=64, patience=6, val_fraction=.15,
                                       weight_decay=1e-4, k_hops=2, signed_lambda=.25, seeds=[20261222])
    assert c.WINDOW["api_query_local_dates"] == ["2024-04-01", "2024-06-30"]
    assert c.WINDOW["pre_utc_boundary_bst_discard_policy"] == "drop_in_flight_before_raw_archive_write"
    entry = c.load_registry_entry(spec["registry_entry_id"])
    assert entry["exposure_role"] == "SEALED_AFTER_OVERLAP_AUDIT"
    assert entry["approved_purpose"] == "strict_confirmation"
    assert c.WINDOW["utc_half_open_window"] == entry["constraints"]["utc_half_open_window"]
    assert c.operational_blocks() == dict(block_1_apr=slice(0, 2880), block_2_may=slice(2880, 5760),
                                          block_3_jun=slice(5760, 8732))
    clock = c._eval_calendar().view("datetime64[ns]")
    assert len(clock) == 2880 + 2880 + 2972 == entry["constraints"]["max_complete_slots_per_site"]
    assert clock[0] == np.datetime64("2024-04-01T00:00")
    assert clock[-1] == np.datetime64("2024-06-30T22:45")
    assert (np.diff(clock) == np.timedelta64(15, "m")).all()


def row(day, interval, volume, **fields):
    return {"Report Date": day, "Time Interval": interval, "Total Volume": volume, **fields}


@pytest.mark.parametrize("number, ending, expected", [
    ("0", "00:14:59", 0), (0, "00:14:00", 0), (3, "00:58:00", 3), (94, "23:43:00", 94),
    (95, "23:59:59", 95), (95, "23:59:00", 95), (0, "00:00:00", 0),
    (0, "00:15:00", 0), (1, "00:15:00", 1), (95, "00:00:00", 95), (95, "24:00:00", 95),
    (3, " 0:58 ", 3), (0, "00:07:23", 0), (95, "", 95),
    (None, "00:14:59", 0), ("", "00:15:00", 0), (None, "23:59:00", 95),
    (None, "00:00:00", 95), (None, "24:00", 95),
])
def test_webtris_interval(number, ending, expected):
    assert c._interval({"Time Interval": number, "Time Period Ending": ending}) == expected


@pytest.mark.parametrize("number, ending, reason", [
    (0, "00:30:00", "Inconsistent"), (1, "00:14:59", "Inconsistent"),
    (0, "00:15:01", "Inconsistent"), (0, "24:00:00", "Inconsistent"),
    (96, "23:59:59", "15-minute"), (-1, "00:00:00", "15-minute"), (None, "", "15-minute"),
    (0, "00:60:00", "Off-grid"), (0, "00:14:60", "Off-grid"), (None, "25:00:00", "Off-grid"),
    (95, "24:01:00", "Off-grid"), (95, "24:00:01", "Off-grid"), (0, "noon", "Invalid"),
    (None, "00:07:00", "Off-grid"), ("", "00:14:58", "Off-grid"),
])
def test_reject_webtris_interval(number, ending, reason):
    with pytest.raises(ValueError, match=reason):
        c._interval({"Time Interval": number, "Time Period Ending": ending})


def test_bst_interval_starts_and_duplicates():
    counts = Counter()
    y = c.normalize_site([
        row("2024-04-01", i, 20) for i in range(4)
    ] + [row("2024-04-01", 4, 3, **{"Time Period Ending": "01:15:00"}),
         row("2024-06-30", None, 4, **{"Time Period Ending": "00:00:00"}),
         row("2024-04-01", 4, 5), row("2024-05-01", 4, 0)], "11", counts)
    assert counts["outside_utc_window"] == 4 and counts["duplicates_summed"] == 1
    assert np.flatnonzero(np.isfinite(y)).tolist() == [0, 2880, 8731]
    assert y[[0, 2880, -1]].tolist() == [8, 0, 4]
    assert c.london_to_utc(datetime(2024, 5, 1, 1)) == datetime(2024, 5, 1, tzinfo=timezone.utc)
    with pytest.raises(ValueError, match="nonexistent"):
        c.london_to_utc(datetime(2024, 3, 31, 1, 15))
    with pytest.raises(ValueError, match="ambiguous"):
        c.london_to_utc(datetime(2024, 10, 27, 1, 15))


def test_registry_accepts_archived_interval_and_rejects_wire_boundary():
    entry = c.load_registry_entry(c.SPEC["registry_entry_id"])
    registry = c.registry.load_registry(c.REGISTRY_PATH)
    audit = dict(status="passed", overlap_count=0)
    first, stop = map(datetime.fromisoformat, c.WINDOW["utc_half_open_window"])
    request = dict(entry, purpose="strict_confirmation", station_ids=["webtris::11"],
                   min_ts=first.isoformat(), max_ts=(stop-c.STEP).isoformat(),
                   overlap_audit_receipt=audit, overlap_audit_sha256=c.sc.canonical_sha256(audit))
    approved = c.registry.authorize_phase2d_request(registry, request, require_source_sha256=False)
    assert approved["entry_id"] == entry["entry_id"]
    for change in (dict(min_ts="2024-03-31T23:00:00Z"), dict(max_ts=stop.isoformat())):
        with pytest.raises(ValueError, match="window"):
            c.registry.authorize_phase2d_request(registry, dict(request, **change), require_source_sha256=False)


@pytest.mark.parametrize("bad, reason", [
    (row("2024-03-31", 80, 1), "outside"),
    (row("2024-07-01", 0, 1), "outside"),
    (row("2024-04-02", 2, -1), "Negative"),
    (row("2024-04-02", 96, 1), "15-minute"),
    (row("2024-04-02", 2, 1, **{"Time Period Ending": "01:00:00"}), "Inconsistent"),
    (row("2024-04-02", 2, 1, **{"Site ID": 22}), "site mismatch"),
])
def test_reject_bad_rows(bad, reason):
    with pytest.raises(ValueError, match=reason):
        c.normalize_site([bad], "11", Counter())


def test_audit_hooks(tmp_path):
    dev, out = tmp_path / "dev", tmp_path / "release"
    suite, auth = tmp_path / "suite.json", tmp_path / "grant.json"
    inputs = [dev / panel / split for panel in c.PANELS for split in c.DEV_FILES]
    frozen = out / c.FREEZE / "decoders" / "frozen.pt"
    evaluation = out / c.RAW / "eval_panel.npz"
    for path in (suite, auth, *inputs, frozen, evaluation):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"data")
    for role in ("freeze", "score"):
        with c._offline(role, out, dev_root=dev, stage3b=suite, authorization=auth):
            for event in ("socket.connect", "socket.__new__", "socket.getaddrinfo"):
                with pytest.raises(PermissionError, match="network"):
                    sys.audit(event)
            assert c.check_spec() == c.SPEC
            allowed = [suite, *inputs] if role == "freeze" else [auth, evaluation]
            for path in [frozen, *allowed]:
                assert path.read_bytes() == b"data"
            denied = [auth, evaluation] if role == "freeze" else [suite, *inputs]
            for name in ("train.npz", "meta.npz", "file.npz", "file.pkl", "file.pt", "file.csv",
                         "file.csv.gz", "file.parquet", "file.json"):
                denied.append(tmp_path / "unrelated" / name)
            for path in denied + [out / c.FREEZE / name for name in ("val.npz", "test.npz", "train.npz")]:
                with pytest.raises(PermissionError):
                    path.read_bytes()
            if role == "freeze":
                for name in ("20240401", "2024_04", "tier3_eval", "2024-06-01", "eval_q2.npz", "tier3b.json"):
                    with pytest.raises(PermissionError, match="sealed"):
                        (out / c.FREEZE / name).read_bytes()
    assert evaluation.read_bytes() == b"data"


@pytest.mark.parametrize("day, slot", [("2024-03-31", 95), ("2024-07-01", 0)])
def test_reject_before_archive_write(tmp_path, monkeypatch, day, slot):
    path = tmp_path / "site_11.csv.gz"
    monkeypatch.setattr(c, "_reports", lambda site: [row(day, slot, 30)])
    with pytest.raises(ValueError, match="outside"):
        c._fetch_site("11", path, Counter())
    with gzip.open(path, "rt", encoding="utf-8") as stream:
        assert list(csv.DictReader(stream)) == []


def reply(rows=(), status=200, **header):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps({"Header": header, "Rows": rows}).encode()
    return response


def acquire_sites(tmp_path, monkeypatch, *sites):
    panels = {panel: dict(station_ids=[f"webtris::{site}" for site in sites]) for panel in c.PANELS}
    monkeypatch.setattr(c, "_authorized", lambda *args: (panels, [dict(event=c.EVENTS[0])], {}))
    c.acquire(tmp_path, tmp_path / "grant.json")
    return read(tmp_path / c.RAW / "custody_audit.json")


def test_full_bst_calendar_with_webtris_endings(tmp_path, monkeypatch):
    class BoundaryRow(dict):
        def __getitem__(self, key):
            assert key != "Total Volume", "Read excluded BST volume"
            return super().__getitem__(key)

        def get(self, key, default=None):
            return self[key] if key in self else default

    def reports():
        for i in range(8736):
            start = datetime(2024, 4, 1) + i * c.STEP
            end = start + timedelta(minutes=14, seconds=59 if i % 2 else 0)
            record = row(start.date().isoformat(), i % 96, i, **{"Time Period Ending": end.time().isoformat()})
            yield BoundaryRow(record) if i < 4 else record

    monkeypatch.setattr(c, "_reports", lambda site: reports())
    audit = acquire_sites(tmp_path, monkeypatch, "11")
    assert audit["http_telemetry"]["http_requests_total"] == 0
    assert audit["discarded_pre_utc_bst_rows"] == audit["outside_utc_window"] == 4
    assert audit["valid_site_slots"] == 8732
    raw = tmp_path / c.RAW
    with gzip.open(raw / "site_11.csv.gz", "rt", encoding="utf-8") as stream:
        archived = [int(r["Total Volume"]) for r in csv.DictReader(stream)]
    assert archived == list(range(4, 8736))
    with np.load(raw / f"eval_{c.PANELS[-1]}.npz") as data:
        np.testing.assert_array_equal(data["Y_eval_raw"][:, 0], archived)
        np.testing.assert_array_equal(data["dates_eval_ns"], c._eval_calendar())
        mask = data["mask_eval"][:, 0]
        assert [mask[block].sum() for block in c.operational_blocks().values()] == [2880, 2880, 2972]


def test_acquire_http_telemetry(tmp_path, monkeypatch):
    blank = reply()
    blank._content = b" "
    responses = iter([
        requests.Timeout(), requests.ConnectionError(), reply(status=503),
        reply([row("2024-04-01", 0, "excluded-volume"), row("2024-04-01", 4, 12)],
              links=[dict(rel="nextPage", href="?page=2")], note="body-marker"),
        reply([row("2024-04-01", 5, 13)]), reply(status=204), blank, reply([]),
    ])

    def get(*args, **kwargs):
        response = next(responses)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(c.time, "sleep", lambda delay: None)
    audit = acquire_sites(tmp_path, monkeypatch, "11", "12", "13", "14")
    encoded = json.dumps(audit)
    assert "excluded-volume" not in encoded and "body-marker" not in encoded
    telemetry = audit["http_telemetry"]
    start = datetime.fromisoformat(telemetry.pop("acquire_started_at_utc"))
    finish = datetime.fromisoformat(telemetry.pop("acquire_finished_at_utc"))
    assert start.tzinfo == finish.tzinfo == timezone.utc and start <= finish
    assert telemetry == dict(http_requests_total=8, http_retries_total=3,
                             http_status_counts={"connection_or_timeout_error": 2, "503": 1, "200": 4, "204": 1},
                             pages_fetched_total=3, empty_204_sites=3)


def test_pagination_redirect_and_backoff(monkeypatch):
    delays = []
    monkeypatch.setattr(c.time, "sleep", delays.append)
    monkeypatch.setattr(requests, "get", lambda *a, **kw: reply(status=302))
    with pytest.raises(ValueError, match="redirect"):
        list(c._reports("11"))
    link = dict(rel="nextPage", href="?page=2&sites=22")
    monkeypatch.setattr(requests, "get", lambda *a, **kw: reply([{}], links=[link]))
    with pytest.raises(ValueError, match="pagination changed sites"):
        list(c._reports("11"))
    monkeypatch.setattr(requests, "get", lambda *a, **kw: reply(status=503))
    telemetry = {}
    with pytest.raises(requests.HTTPError):
        list(c._reports("11", telemetry))
    assert delays == [1, 2, 4, 8]
    assert telemetry == dict(http_requests_total=5, http_retries_total=4, http_status_counts={"503": 5},
                             pages_fetched_total=0, empty_204_sites=0)


def synthetic_panel(dev, panel, numbers, *, power=False, synthetic=True):
    folder = dev / panel
    folder.mkdir(parents=True)
    n = len(numbers)
    family = panel.split("_")[0]
    ids = [f"{panel}::bus_{i}" if power else f"{family}::{i}" for i in numbers]
    start, stop, minutes = ("2016-01-01", "2016-07-01", 60) if power else ("2024-01-01", "2024-02-12", 15)
    variable, unit = ("load_mw", "MW") if power else ("vehicle_count", "veh/15min")
    if family == "pems":
        start, stop, minutes = "2026-04-13", "2026-04-27", 5
        variable, unit = "total_flow", "veh/5min"
    dates = np.arange(start, stop, np.timedelta64(minutes, "m"), dtype="datetime64[ns]")
    rng = np.random.default_rng(n)
    y = 20 + rng.normal(size=(len(dates), 1)) + rng.normal(size=(len(dates), n))
    np.savez(folder / "train.npz", Y_train_raw=y, mask_train=np.isfinite(y), dates_train_ns=dates.view("i8"))
    graph = sparse.diags([np.ones(n-1)]*2, [-1, 1], format="csr")
    arrays = {"W_phys_sym_" + k: getattr(graph, k) for k in ("data", "indices", "indptr", "shape")}
    if not power:
        arrays["coords"] = np.column_stack((np.full(n, 51.), np.arange(n)*.4))
    validation = ["2016-07-01", "2016-09-30"] if power else c.SPEC["dev_val_window"]
    info = dict(panel_id=panel, dataset=family, synthetic=synthetic, variable=variable,
                train_date_range=[start, str(dates[-1])[:10]], val_date_range=validation)
    np.savez(folder / "meta.npz", **arrays, metadata_json=json.dumps(info), site_ids=ids,
             unit=unit, nonnegative=True, domain="power" if power else "traffic")
    return ids


def mock_coefficients(payload):
    """Replace archive authentication only. Exercise the actual frozen prediction kernels."""
    assert payload == {"fixture": "synthetic"}
    adapter = c.FrozenStage3BAdapter()
    adapter.source_freeze_sha256 = c.STAGE3B_FREEZE_SHA256
    records = {name: dict(features=["log_n"], size_field="n_candidates", mean=[0.], scale=[1.],
                          groups=[], fixed_size_slope=None, intercept=.1*i, beta=[.5], sigma=1.,
                          supported_count_range=[1, 100], risk_budgets=[1, 100])
               for i, name in enumerate(c.ENDPOINTS["level1"]["models"])}
    adapter._records = {k: records for k in product(c.sc._SERVICES, c.sc._PLACEMENTS, c.sc._EPS_RATIOS)}
    return adapter


def test_training_calendar_precedes_measurements(tmp_path):
    panel = c.PANELS[0]
    (tmp_path / panel).mkdir()
    np.savez(tmp_path / panel / "train.npz", dates_train_ns=[np.datetime64("2024-04-01", "ns").astype("i8")])
    with pytest.raises(ValueError, match="training calendar"):
        c.freeze(tmp_path, tmp_path / "release")
    assert not (tmp_path / "release/release_journal.json").exists()


def test_unpinned_suite_is_rejected(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text('{"freeze_sha256":"bad"}', encoding="utf-8")
    with pytest.raises(ValueError, match="(?i)digest|sha256|freeze"):
        c.freeze(tmp_path, tmp_path / "release", bad)


def test_epoch_override_only_for_synthetic_training(tmp_path):
    synthetic_panel(tmp_path, c.PANELS[0], range(8), synthetic=False)
    with pytest.raises(ValueError, match="synthetic"):
        c.freeze(tmp_path, tmp_path / "release", d4_epochs=1)


def test_streaming_disks_and_spatial_order(tmp_path, monkeypatch):
    panel = c.PANELS[0]
    synthetic_panel(tmp_path, panel, range(18))
    train = c.load_train(tmp_path, panel, c.load_registry_entry(c.SPEC["registry_entry_id"]))
    design, evaluation = c.pl.disjoint_hazards(train.coords, train.site_ids)
    candidates = np.arange(len(train.site_ids))
    expected = c.pl._coverage(c.pl.distances(None, train.coords), candidates)
    monkeypatch.setattr(c.pl, "distances", lambda *args: pytest.fail("allocated all-pairs distances"))
    profile, disks = c._hazards(train)
    for name, reference in (("design", design), ("evaluation", evaluation)):
        for actual, ref in zip(disks[name], reference, strict=True):
            assert actual[:2] == ref[:2]
            np.testing.assert_array_equal(actual[2], ref[2])
    order = [i for i, _ in c.fault._maximin(profile, candidates, len(candidates))]
    np.testing.assert_array_equal(order, expected)


def test_dev_only_without_forecasts_cannot_open_window(tmp_path):
    out = tmp_path / "release"
    for n, panel in enumerate(c.PANELS, 4):
        synthetic_panel(tmp_path, panel, range(n))
    receipt = c.freeze(tmp_path, out, d4_epochs=1)
    assert receipt["forecasts_frozen"] is False
    auth = tmp_path / "grant.json"
    auth.write_text(json.dumps(grant(receipt)))
    with pytest.raises(ValueError, match="Stage 3B forecasts"):
        c.acquire(out, auth)
    assert not (out / c.RAW).exists()


def test_shared_prefix_declarations_match_phase2c(tmp_path, monkeypatch):
    panel = c.PANELS[0]
    synthetic_panel(tmp_path, panel, range(8))
    train = c.load_train(tmp_path, panel, c.load_registry_entry(c.SPEC["registry_entry_id"]))
    # Introduce intermittent unavailability to distinguish mask-aware risk from LW.
    train.y[::17, ::2] = np.nan
    train.mask = np.isfinite(train.y)
    refits = []
    original = c.a._refit

    def traced(source, stop, selection):
        refits.append(stop)
        return original(source, stop, selection)

    monkeypatch.setattr(c.a, "_refit", traced)
    state = c.fit_panel(train, panel)
    assert refits == state["calibration_stops"][:-1] and len(refits) == 7
    monkeypatch.setattr(c.a, "_refit", original)
    for rotation in state["rotations"]:
        result = c.pc.calibrate_q3_decision_aware(
            train, state["calibration_stops"], state["selection"], rotation["pool"], rotation["held"],
            rotation["scaling_grid"]["effective_budgets"])
        reference = {(p["method"], p["predictor"]): p["decisions"] for p in result["policies"]}
        for name, decisions in rotation["policies"].items():
            key = {"calibrated_lw": ("option_b_regime_envelope", c.pf.LW),
                   "historical_d1_replay": (c.pf.REPLAY, c.pf.REPLAY)}.get(name, (name, c.pf.MASKED))
            assert decisions == reference[key]


def test_first_hit_censoring_and_exclusions():
    models = {name: dict(log_probabilities=np.log([.2, .3, .5]))
              for name in c.ENDPOINTS["level1"]["models"]}
    predictions = [dict(rotation=i, placement="MI", metric="physical", eps_ratio=.5, baseline_scale=2.,
                        eps_abs=1., budgets=[0, 1, 2], models=models) for i in range(4)]
    curves = {(i, "MI"): [dict(physical=e) for e in errors] for i, errors in enumerate(
        ([2., .8, 2.], [2., 1.1, 1.2], [.8, .7, .6], [None]*3))}
    result = c._level1(predictions, curves)
    assert [row["status"] for row in result["targets"]] == [
        "positive_hit", "no_hit", "zero_anchor_hit", "insufficient_support"]
    assert result["scored"] == 2 and result["targets"][0]["first_hit_budget"] == 1
    assert result["losses"]["path_a"] == pytest.approx(dict(
        joint_log_loss=-np.log(.2*.5)/2, event_log_loss=-np.log(.5),
        conditional_budget_contribution=-np.log(.2/.5)/2, brier=.25))


def test_physical_cell_pooling_and_equal_site_weight():
    state = dict(sd=np.array([2., 1., 1.]), support=np.array([True, True, False]))
    y = np.array([[2., 3., 5.], [2., np.nan, np.nan]])
    scores = c._errors(state, np.zeros_like(y), y, np.arange(3), {"full": slice(None)})["full"]
    assert scores == pytest.approx(dict(cells=4, standardized_sites=2, physical=np.sqrt(42/4),
                                         equal_site_standardized=np.sqrt((1 + 9)/2)))


def test_q3_pooled_denominators_and_cutoff():
    def block(dec, ff, ach, fa, excess):
        point = dict(queries=36, declarations=dec, false_feasible=ff, achievable=ach,
                     false_abstain=fa, successes=dec-ff, avg_excess_sensors=excess)
        return dict(block="complete", policies=dict.fromkeys(c.Q3["policies"], point))

    rows = [block(18, 1, 20, 3, 2.), block(2, 0, 5, 3, 1.)]
    result = c._q3_summary(rows)
    assert result["option_b_passed"] is True
    b = result["policies"]["option_b_regime_envelope"]
    assert b["ff_rate_given_declared"] == .05 and b["fa_rate_given_achievable"] == 6/25
    assert b["avg_excess_sensors"] == 36/19
    assert c._q3_summary(rows[:1])["option_b_passed"] is False
    assert c._q3_summary([block(0, 0, 3, 3, None)])["option_b_passed"] is None
    assert c._q3_summary([*rows, dict(block="missing", policies={})])["option_b_passed"] is None


def test_authorization_schema_and_split_binding():
    splits = {p: {"meta.npz": "1"*64, "train.npz": "2"*64} for p in c.PANELS}
    receipt = dict(spec_sha256=c.SPEC_SHA256, dev_splits_sha256=splits)
    freeze_id = c.sc.canonical_sha256(receipt)
    valid = grant(dict(receipt, freeze_receipt_sha256=freeze_id))
    assert set(valid) == set(c.SPEC["release"]["required_fields"])
    c._check_authorization(valid, receipt, freeze_id)
    for key in valid:
        with pytest.raises(ValueError, match="authorization"):
            c._check_authorization({k: v for k, v in valid.items() if k != key}, receipt, freeze_id)
    different = dict(splits)
    different[c.PANELS[-1]] = {"meta.npz": "3"*64, "train.npz": "2"*64}
    for invalid in [[], None, dict(valid, expected_spec_sha256="1"*64),
                    dict(valid, expected_freeze_receipt_sha256="2"*64),
                    dict(valid, expected_dev_splits_sha256=different),
                    dict(valid, expected_dev_splits_sha256={c.PANELS[0]: splits[c.PANELS[0]]}),
                    dict(valid, tier1_codex_audit_sha256="g"*64),
                    dict(valid, tier2_web_review_sha256="a"*63),
                    dict(valid, tier2_web_review_sha256=123),
                    dict(valid, authorization_issued_at_utc="2027-01-02T08:00:00+08:00"),
                    dict(valid, authorization_issued_at_utc="2027-01-02T08:00:00"),
                    dict(valid, authorization_issued_at_utc="2027-02-30T00:00:00Z")]:
        with pytest.raises(ValueError, match="authorization"):
            c._check_authorization(invalid, receipt, freeze_id)


@pytest.fixture
def sealed_modes(monkeypatch):
    """Exercise POSIX publication on Windows without changing Windows file attributes."""
    modes = {}
    chmod = Path.chmod

    def record(path, mode):
        modes[path] = mode
        if os.name == "posix":
            chmod(path, mode)

    monkeypatch.setattr(c, "POSIX", True)
    monkeypatch.setattr(Path, "chmod", record)
    return modes


def test_full_offline_release(tmp_path, monkeypatch, sealed_modes):
    dev, out = tmp_path / "dev", tmp_path / "release"
    suite = tmp_path / "stage3b.json"
    suite.write_text('{"fixture":"synthetic"}', encoding="utf-8")
    monkeypatch.setattr(c.FrozenStage3BAdapter, "from_frozen_suite", staticmethod(mock_coefficients))
    rosters = [[18, 13, 12, 16, 11], [15, 16, 13, 12, 18, 11], list(range(11, 19))]
    for panel, roster in zip(c.PANELS, rosters, strict=True):
        synthetic_panel(dev, panel, roster)
    calls = []

    def get(url, *, params, timeout, allow_redirects):
        assert url == "https://webtris.nationalhighways.co.uk/api/v1.0/reports/daily"
        site, page = params["sites"], params["page"]
        assert not allow_redirects and timeout == 120
        assert params == dict(sites=site, start_date="01042024", end_date="30062024", page_size=10000,
                              page=page)
        calls.append((site, page))
        if page == 1:
            link = dict(rel="nextPage", href="?" + urlencode(dict(params, page=2)))
            return reply([*(row("2024-04-01", i, "excluded") for i in range(4)), row("2024-04-01", 4, site)],
                         page=1, totalPages=2, links=[link])
        return reply([row("2024-05-01", 4, 15), row("2024-06-30", 95, 30)], page=2, totalPages=2)

    monkeypatch.setattr(requests, "get", get)
    receipt = cli.main(["freeze", "--dev-root", str(dev), "--out-dir", str(out),
                        "--stage3b-predictions-json", str(suite), "--d4-epochs", "1"])
    assert not calls
    folder = out / c.FREEZE
    assert read(folder / "tier3a_freeze_receipt.json") == receipt
    valid = grant(receipt)
    freeze_id = receipt.pop("freeze_receipt_sha256")
    assert freeze_id == c.sc.canonical_sha256(receipt)
    journal = out / "release_journal.json"
    assert read(journal)["eval_authorized"] is False
    frozen = read(folder / "tier3a_freeze_manifest.json")
    assert frozen["overlap_audit"]["overlap_count"] == 0
    assert receipt["d4_epochs"] == frozen["d4_epochs"] == 1
    assert receipt["dev_splits_sha256"] == frozen["dev_splits_sha256"] == {
        p: {name: c.receipts.digest(dev / p / name) for name in ("train.npz", "meta.npz")} for p in c.PANELS}
    assert frozen["decoder_sha256"] == receipt["decoder_sha256"]
    assert set(receipt["decoder_sha256"]) == set(c.PANELS)
    for panel, artifacts in receipt["decoder_sha256"].items():
        assert {k: len(v) for k, v in artifacts.items()} == {c.D1: 1, c.D3: 3, c.D4: 3}
        for family, paths in artifacts.items():
            for name, digest in paths.items():
                assert c.receipts.digest(folder / name) == digest
                if family != c.D1:
                    assert name.startswith("decoders/") and panel in name
        assert len(list((folder / "decoders").glob(f"{panel}*.pt"))) == 3
        assert len(list((folder / "decoders").glob(f"{panel}*.pkl"))) == 3
        rotation = frozen["panels"][panel]["rotations"][0]
        for frac, ridge, d4 in zip(c.SPEC["decoder_budget_fracs"], c._load_checkpoints(folder, panel, c.D3),
                                   c._load_checkpoints(folder, panel, c.D4), strict=True):
            budget = max(1, int(frac*len(rotation["pool"])))
            assert ridge["ridge_fit"][0].tolist() == rotation["orders"]["P2_phys"][:budget]
            assert ridge["param"] == dict(alpha_rel=.25, gamma=.02)
            assert d4["seed"] == 20261222 and d4["signed_lambda"] == .25
            assert d4["weights"]["spatial"].shape[1] == budget
            assert not d4["tail_mask"].any()
    for state in frozen["panels"].values():
        assert len(state["level1"]["predictions"]) == 36
        with np.load(folder / ("tier3a_" + state["panel_id"] + ".npz")) as arrays:
            assert {"mu", "sd", "support", "W_phys_sym_data", "laplacian_data",
                    "decoder", "placement"}.issubset(arrays.files)
        for rotation in state["rotations"]:
            assert set(rotation["policies"]) == set(c.Q3["policies"])
            assert set(rotation["orders"]) == set(c.FAULTS["placements"])
            assert not set(rotation["held"]) & set(rotation["pool"])
        hazards = state["hazards"]
        assert all(set(a).isdisjoint(b) for _, _, a in hazards["design"] for _, _, b in hazards["evaluation"])
    auth = tmp_path / "grant.json"

    def run(role, **changes):
        auth.write_text(json.dumps(dict(valid, **changes)), encoding="utf-8")
        return cli.main([role, "--out-dir", str(out), "--release-authorization-json", str(auth)])

    def corrupt_checkpoint(role, panel, family):
        index = receipt["decoder_sha256"][panel][family]
        path = folder / next(iter(index))
        original = path.read_bytes()
        path.chmod(0o644)
        path.write_bytes(original + b"corrupted")
        with pytest.raises(ValueError, match="SHA-256"):
            run(role)
        path.write_bytes(original)
        path.chmod(0o444)

    for panel, family in zip(c.PANELS, (c.D1, c.D3, c.D4), strict=True):
        corrupt_checkpoint("acquire", panel, family)
    missing_path = folder / next(iter(receipt["decoder_sha256"][c.PANELS[1]][c.D4]))
    with monkeypatch.context() as absent:
        is_file = Path.is_file
        absent.setattr(Path, "is_file", lambda path: path != missing_path and is_file(path))
        with pytest.raises(ValueError, match="SHA-256"):
            run("acquire")
    # Removing the declaration from both records must still fail portfolio completeness.
    for name in c.SPEC["decoders"]:
        records = receipt["decoder_sha256"][c.PANELS[0]]
        missing = records.pop(name)
        with pytest.raises(ValueError, match="portfolio"):
            c._verify_decoders(folder, dict(frozen, decoder_sha256=receipt["decoder_sha256"]), receipt)
        records[name] = missing

    for change in (dict(authorized=False), dict(authorized=1), dict(expected_spec_sha256="wrong"),
                   dict(expected_freeze_receipt_sha256="wrong")):
        with pytest.raises(ValueError, match="authorization"):
            run("acquire", **change)
    raw = out / c.RAW
    assert not calls and not raw.exists()
    raw.mkdir()
    marker = raw / "acquisition_completed.json"
    marker.write_bytes(b"{}")
    with pytest.raises(ValueError, match="already completed"):
        run("acquire")
    marker.unlink()
    raw.rmdir()
    completed = run("acquire")
    assert calls == [(str(i), page) for i in rosters[-1] for page in (1, 2)]
    assert read(marker) == completed
    audit = read(raw / "custody_audit.json")
    assert audit["discarded_pre_utc_bst_rows"] == audit["outside_utc_window"] == 4*len(rosters[-1])
    assert audit["utc_half_open_window"] == c.WINDOW["utc_half_open_window"]
    for directory in (folder, folder / "decoders", raw):
        assert sealed_modes[directory] == 0o555
        if os.name == "posix":
            assert stat.S_IMODE(directory.stat().st_mode) == 0o555
        for path in directory.iterdir():
            if path.is_file():
                assert sealed_modes[path] == 0o444
    for site in rosters[-1]:
        with gzip.open(raw / f"site_{site}.csv.gz", "rt", encoding="utf-8") as stream:
            rows = list(csv.DictReader(stream))
        assert [r["Total Volume"] for r in rows] == [str(site), "15", "30"]
        instants = [c.london_to_utc(datetime.fromisoformat(r["Report Date"]) + c._interval(r)*c.STEP)
                    for r in rows]
        assert instants == [c.START, datetime(2024, 5, 1, tzinfo=timezone.utc), c.STOP-c.STEP]
    assert audit["ambiguous_wall_time"] == audit["nonexistent_wall_time"] == 0
    assert audit["valid_site_slots"] == 24
    for panel, roster in zip(c.PANELS, rosters, strict=True):
        with np.load(raw / f"eval_{panel}.npz", allow_pickle=False) as data:
            assert data["Y_eval_raw"].shape == (8732, len(roster))
            np.testing.assert_array_equal(data["Y_eval_raw"][0], roster)
            assert np.all(data["Y_eval_raw"][-1] == 30)
    with pytest.raises(ValueError, match="journal"):
        run("acquire")
    lock = out / "score_attempt.lock"
    with monkeypatch.context() as preflight:
        preflight.setattr(c, "_verify_acquisition", lambda *args: pytest.fail("premature evaluation access"))
        for bad in (dict(authorized=False), dict(changed=True), dict(tier2_web_review_sha256=""),
                    dict(expected_dev_splits_sha256={}), dict(authorization_issued_at_utc="invalid")):
            with pytest.raises(ValueError, match="authorization"):
                run("score", **bad)
        for family in c.SPEC["decoders"]:
            corrupt_checkpoint("score", c.PANELS[-1], family)
    manifest = raw / "custody_manifest.json"
    original = manifest.read_bytes()
    manifest.chmod(0o644)
    manifest.write_bytes(original + b" ")
    with pytest.raises(ValueError, match="SHA-256"):
        run("score")
    manifest.write_bytes(original)
    if os.name == "posix":
        manifest.chmod(0o444)
    assert not lock.exists()
    lock.touch()
    with pytest.raises(FileExistsError):
        run("score")
    lock.unlink()
    from sensingcompress.v2 import phase3_d4_scalable as scalable

    def no_fit(*args, **kwargs):
        pytest.fail("Offline scoring attempted a refit")

    monkeypatch.setattr(scalable, "fit_d4_scalable", no_fit)
    monkeypatch.setattr(scalable.linear, "_ridge_fit", no_fit)
    result = run("score")
    assert lock.exists()
    with pytest.raises(ValueError, match="journal"):
        run("score")
    assert len(calls) == 16
    log = read(journal)
    assert [e["event"] for e in log["events"]] == [
        "tier3a_freeze_committed", "custodian_acquire_started", "custodian_acquire_completed",
        "scorer_started", "scorer_completed"]
    assert log.pop("journal_sha256") == result["journal_sha256"] == c.sc.canonical_sha256(log)
    evaluation = out / "tier3b_evaluation.json"
    summary = out / "tier3b_summary.json"
    assert c.receipts.digest(evaluation) == read(summary)["evaluation_sha256"]
    assert c.receipts.digest(summary) == log["events"][-1]["summary_sha256"]
    panels = read(evaluation)["panels"]
    compact = read(summary)["panels"]
    assert set(panels) == set(c.PANELS)
    for panel, data in panels.items():
        assert compact[panel]["decoders"] == data["decoders"]
        check_decoder_scores(data["decoders"], c.SPEC["decoders"], c.operational_blocks())
        for family in c.SPEC["decoders"]:
            for point in data["decoders"][family]:
                assert point["full"]["cells"] == 3
                assert all(p["cells"] == 1 for p in point["blocks"].values())
        level = data["level1"]
        assert level["nominal"] == level["scored"] == 36
        assert set(level["losses"]) == set(c.ENDPOINTS["level1"]["models"])
        for losses in level["losses"].values():
            assert losses["joint_log_loss"] == pytest.approx(
                losses["event_log_loss"] + losses["conditional_budget_contribution"])
            assert 0 <= losses["brier"] <= 1
        assert data["q3"]["summary"]["scored_rotation_blocks"] == 9
        for point in data["q3"]["blocks"]:
            assert point["held_target"]["availability_shift"] < 0
            assert all(policy["queries"] == 36 for policy in point["policies"].values())
        curves = data["q4_q5"]["curves"]
        assert {x["outage"] for x in curves} == {"normal", "random_persistent", "block"}
        assert Counter(x["seed_or_center"] for x in curves if x["outage"] == "random_persistent") == {
            s: 3*7 for s in c.FAULTS["paired_seeds"]}
        random = [x for x in compact[panel]["q4_q5"] if x["outage"] == "random_persistent"]
        assert len(random) == 3*7 and all(x["draws"] == 10 for x in random)
        observed = [x["curve"][-1]["physical"] for x in curves if x["outage"] == "random_persistent"
                    and x["rotation"] == 0 and x["placement"] == "P2_phys"]
        assert random[0]["mean_rmse"][-1]["physical"] == pytest.approx(np.mean(observed))
        for curve in curves:
            if curve["outage"] != "random_persistent":
                continue
            rotation = frozen["panels"][panel]["rotations"][curve["rotation"]]
            order = rotation["orders"][curve["placement"]]
            population = rotation["pool"]
            permutation = np.random.default_rng(curve["seed_or_center"]).permutation(population)
            failed = permutation[:int(np.ceil(.2*len(population)))]
            for point in curve["curve"]:
                assert point["lost"] == len(set(order[:point["budget"]]).intersection(failed))
    if os.name == "posix":
        for path in (folder / "tier3a_freeze_manifest.json", folder / "tier3a_freeze_receipt.json",
                     evaluation, summary, journal, marker):
            assert stat.S_IMODE(path.stat().st_mode) == 0o444


@pytest.mark.parametrize("entry", [
    "webtris_uk_2024_04_01_to_2024_06_30", "noaa_ghcnh_australia_e1_2022_2024",
    "feederbw_2024_11_to_2025_03", "epa_us_2022",
])
def test_robustness_refuses_before_open(tmp_path, entry):
    with pytest.raises(ValueError, match="robustness_only"):
        robustness.run(tmp_path, "tamu_load_N1125", entry, tmp_path / "missing.npz", tmp_path)


@pytest.mark.parametrize("entry, family, slots, full, tail", [
    ("webtris_uk_2024_03_04_to_2024_03_24", "webtris", 21*96, 3, 0),
    ("pems_d4_2026_05_04_to_2026_05_10", "pems", 7*288-96, 1, 0),
    ("epa_us_2023_2024", "epa", 731*24, 24, 11*24),
    ("eea_europe_2023_2024", "eea", 731*24, 24, 11*24),
    ("tamu_and_simbench_q4_2016", "simbench", 92*96, 3, 2*96),
])
def test_other_robustness_calendars(entry, family, slots, full, tail):
    dates, blocks, calendar = robustness._calendar(robustness.robustness_entry(entry), family)
    assert len(dates) == slots
    assert len(blocks) == full + bool(tail)
    assert calendar["partial_slots"] == tail
    if family == "pems":
        assert calendar["last_authorized_interval_start"] == "2026-05-10T15:55"


def check_decoder_scores(scores, families, blocks):
    assert set(scores) == set(families)
    for points in scores.values():
        assert [p["budget_frac"] for p in points] == [.10, .20, .50]
        for point in points:
            assert point["rotation"] == 0 and point["placement"] == "P2_phys"
            assert set(point["blocks"]) == set(blocks)
            full = point["full"]
            parts = list(point["blocks"].values())
            assert full["cells"] == sum(p["cells"] for p in parts)
            for p in [full, *parts]:
                assert p["cells"] > 0 and p["standardized_sites"] > 0
                assert np.isfinite(p["physical"]) and np.isfinite(p["equal_site_standardized"])
            assert full["physical"]**2 == pytest.approx(
                sum(p["physical"]**2*p["cells"] for p in parts) / full["cells"])


@pytest.mark.parametrize("panel", ["pems_d4_fwy101_L0", "pems_d4_all_mainline_L1", "pems_04050607_mainline_L2"])
def test_robustness_pems_authorized_denominator(tmp_path, monkeypatch, panel):
    entry = "pems_d4_2026_05_04_to_2026_05_10"
    ids = synthetic_panel(tmp_path, panel, range(13))
    dates = np.arange("2026-05-04", "2026-05-10T16:00", np.timedelta64(5, "m"), dtype="datetime64[ns]")
    y = np.random.default_rng(42).uniform(10, 30, (len(dates), len(ids)))
    path = tmp_path / "later.npz"
    np.savez(path, dates_eval_ns=dates.view("i8"), site_ids=ids, Y_eval_raw=y, mask_eval=np.isfinite(y))
    original = robustness._read_eval
    fitted = []
    fit = c.fit_ridge_decoders

    def trace_fit(state):
        for model in fit(state):
            fitted.append(model["ridge_fit"][0].tolist())
            yield model

    def open_later(*args):
        assert list(map(len, fitted)) == [1, 2, 5]
        return original(*args)

    monkeypatch.setattr(c, "fit_ridge_decoders", trace_fit)
    monkeypatch.setattr(robustness, "_read_eval", open_later)
    data = read(robustness.run(tmp_path, panel, entry, path, tmp_path))
    if panel == "pems_04050607_mainline_L2":
        assert data["pems_district_scope_note"] == "post_stage3b_d4_d7_extension_paired_with_d4_registry_window"
    else:
        assert "pems_district_scope_note" not in data
    assert data["strict_confirmation_eligible"] is False
    assert data["calendar"]["authorized_slots"] == 1920
    assert data["calendar"]["excluded_boundary_slots"] == 96
    assert len(data["q3"]["blocks"]) == 3
    for block in data["q3"]["blocks"]:
        assert block["slots"] == 1920
        for group in ("input_pool", "held_target"):
            assert block[group]["availability"] == 1.
            assert block[group]["scheduled"] == block[group]["observed"]
    check_decoder_scores(data["decoders"], [c.D1, c.D3], ["block_1"])
    assert [p["budget"] for p in data["decoders"][c.D3]] == [1, 2, 5]


def test_robustness_power_and_receipt(tmp_path):
    panel, entry = "tamu_load_N1125", "tamu_and_simbench_q4_2016"
    ids = synthetic_panel(tmp_path, panel, range(6), power=True)
    dates = np.arange("2016-10-01", "2017-01-01", dtype="datetime64[h]").astype("datetime64[ns]").view("i8")
    y = np.random.default_rng(3).normal(20, 1, (len(dates), len(ids)))
    path = tmp_path / "later.npz"
    np.savez(path, dates_eval_ns=dates, site_ids=ids, Y_eval_raw=y, mask_eval=np.isfinite(y))
    output = robustness.main(["--dev-root", str(tmp_path), "--panel", panel, "--registry-entry-id", entry,
                              "--eval-npz", str(path), "--out-dir", str(tmp_path)])
    assert output.name == f"robustness_{panel}_{entry}.json"
    data = read(output)
    assert data["evidence_tier"] == "robustness_only_legacy_v1_overlap"
    assert data["strict_confirmation_eligible"] is False
    assert data["registry_exposure_role"] == "V2_SEALED_WITH_LEGACY_V1_OVERLAP"
    assert data["calendar"]["complete_blocks"] == 3 and data["calendar"]["partial_slots"] == 48
    assert data["q3"]["summary"]["scored_rotation_blocks"] == 9
    assert data["q4_q5"]["radius_unit"] == "graph_hops"
    check_decoder_scores(data["decoders"], [c.D1, c.D3], ["block_1", "block_2", "block_3", "partial"])
    assert output.with_suffix(".sha256").read_text().strip() == sha256(output.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="calendar"):
        robustness._read_eval(path, dates + 1, ids, {})
    with pytest.raises(ValueError, match="roster"):
        robustness._read_eval(path, dates, ids[::-1], {})
