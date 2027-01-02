"""Synthetic Stage 3A inputs and mocked WebTRIS replies only."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
from itertools import product
import json
import os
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


def test_registered_utc_partition():
    spec = c.check_spec()
    assert spec["protocol_id"] == "phase3_tier3_webtris_v1"
    assert spec["access"] == "sealed"
    assert spec["registry_entry_id"] == "webtris_uk_2024_04_01_to_2024_06_30"
    assert spec["stage3b_primary_freeze_sha256"] == c.STAGE3B_FREEZE_SHA256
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
    # Synthetic audit events exercise the hooks without constructing a socket.
    for role in ("freeze", "score"):
        with c._offline(role):
            for event in ("socket.connect", "socket.__new__", "socket.getaddrinfo"):
                with pytest.raises(PermissionError, match="network"):
                    sys.audit(event)
            if role == "freeze":
                for name in ("20240401", "2024_04", "tier3_eval", "2024-06-01", "val.npz"):
                    with pytest.raises(PermissionError, match="sealed"):
                        (tmp_path / name).read_bytes()


def reply(rows=(), status=200, **header):
    response = requests.Response()
    response.status_code = status
    response._content = json.dumps({"Header": header, "Rows": rows}).encode()
    return response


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
    with pytest.raises(requests.HTTPError):
        list(c._reports("11"))
    assert delays == [1, 2, 4, 8]


def synthetic_panel(dev, panel, numbers, *, power=False):
    folder = dev / panel
    folder.mkdir(parents=True)
    n = len(numbers)
    ids = [f"{panel}::bus_{i}" if power else f"webtris::{i}" for i in numbers]
    start, stop, minutes = ("2016-01-01", "2016-07-01", 60) if power else ("2024-01-01", "2024-02-12", 15)
    dates = np.arange(start, stop, np.timedelta64(minutes, "m"), dtype="datetime64[ns]")
    rng = np.random.default_rng(n)
    y = 20 + rng.normal(size=(len(dates), 1)) + rng.normal(size=(len(dates), n))
    np.savez(folder / "train.npz", Y_train_raw=y, mask_train=np.isfinite(y), dates_train_ns=dates.view("i8"))
    graph = sparse.diags([np.ones(n-1)]*2, [-1, 1], format="csr")
    arrays = {"W_phys_sym_" + k: getattr(graph, k) for k in ("data", "indices", "indptr", "shape")}
    if not power:
        arrays["coords"] = np.column_stack((np.full(n, 51.), np.arange(n)*.4))
    validation = ["2016-07-01", "2016-09-30"] if power else c.SPEC["dev_val_window"]
    info = dict(panel_id=panel, dataset="tamu" if power else "webtris",
                variable="load_mw" if power else "vehicle_count",
                train_date_range=[start, str(dates[-1])[:10]], val_date_range=validation)
    np.savez(folder / "meta.npz", **arrays, metadata_json=json.dumps(info), site_ids=ids,
             unit="MW" if power else "veh/15min", nonnegative=True, domain="power" if power else "traffic")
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


def test_dev_only_without_forecasts_cannot_open_window(tmp_path):
    out = tmp_path / "release"
    for n, panel in enumerate(c.PANELS, 4):
        synthetic_panel(tmp_path, panel, range(n))
    receipt = c.freeze(tmp_path, out)
    assert receipt["forecasts_frozen"] is False
    auth = tmp_path / "grant.json"
    auth.write_text(json.dumps(dict(authorized=True, spec_sha256=receipt["spec_sha256"],
                                    expected_freeze_receipt_sha256=receipt["freeze_receipt_sha256"])))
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


def test_full_offline_release(tmp_path, monkeypatch):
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
            return reply([row("2024-04-01", 0, "excluded"), row("2024-04-01", 4, site)],
                         page=1, totalPages=2, links=[link])
        return reply([row("2024-05-01", 4, 15), row("2024-06-30", 95, 30)], page=2, totalPages=2)

    monkeypatch.setattr(requests, "get", get)
    receipt = cli.main(["freeze", "--dev-root", str(dev), "--out-dir", str(out),
                        "--stage3b-predictions-json", str(suite)])
    assert not calls
    assert read(out / "tier3a_freeze_receipt.json") == receipt
    freeze_id = receipt.pop("freeze_receipt_sha256")
    assert freeze_id == c.sc.canonical_sha256(receipt)
    journal = out / "release_journal.json"
    assert read(journal)["eval_authorized"] is False
    frozen = read(out / "tier3a_freeze_manifest.json")
    assert frozen["overlap_audit"]["overlap_count"] == 0
    for state in frozen["panels"].values():
        assert len(state["level1"]["predictions"]) == 36
        with np.load(out / ("tier3a_" + state["panel_id"] + ".npz")) as arrays:
            assert {"mu", "sd", "support", "W_phys_sym_data", "laplacian_data",
                    "decoder", "placement"}.issubset(arrays.files)
        for rotation in state["rotations"]:
            assert set(rotation["policies"]) == set(c.Q3["policies"])
            assert set(rotation["orders"]) == set(c.FAULTS["placements"])
            assert not set(rotation["held"]) & set(rotation["pool"])
        hazards = state["hazards"]
        assert all(set(a).isdisjoint(b) for _, _, a in hazards["design"] for _, _, b in hazards["evaluation"])
    auth = tmp_path / "grant.json"
    valid = dict(authorized=True, spec_sha256=receipt["spec_sha256"], expected_freeze_receipt_sha256=freeze_id)

    def run(role, **changes):
        auth.write_text(json.dumps(dict(valid, **changes)), encoding="utf-8")
        return cli.main([role, "--out-dir", str(out), "--release-authorization-json", str(auth)])

    for change in (dict(authorized=False), dict(authorized=1), dict(spec_sha256="wrong"),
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
    assert audit["outside_utc_window"] == len(rosters[-1])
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
    with pytest.raises(ValueError, match="authorization"):
        run("score", authorized=False)
    with pytest.raises(ValueError, match="authorization"):
        run("score", changed=True)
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
        for path in (out / "tier3a_freeze_manifest.json", out / "tier3a_freeze_receipt.json",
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
    assert output.with_suffix(".sha256").read_text().strip() == sha256(output.read_bytes()).hexdigest()
    with pytest.raises(ValueError, match="calendar"):
        robustness._read_eval(path, dates + 1, ids, {})
    with pytest.raises(ValueError, match="roster"):
        robustness._read_eval(path, dates, ids[::-1], {})
