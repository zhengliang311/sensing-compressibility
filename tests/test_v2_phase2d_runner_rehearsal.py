"""Synthetic, isolated station-year rehearsals of the sealed Australia experiment."""

from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import phase2d_runner as runner
from sensingcompress.v2.phase2d_registry import CrossHostReleaseJournal
from tests.test_v2_phase2d_protocol import suite
from tests.test_v2_phase2d_registry import _reserve_train, release


def make_inputs(directory, role, n=300):
    """Stage only the requested role, with independent station and common field variation."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    years = range(2018, 2022) if role == "train" else range(2022, 2025)
    files, catalog = [], []
    for year in years:
        start = datetime(year, 1, 1, tzinfo=timezone.utc)
        end = start.replace(year=year+1)
        tick = np.arange((end-start)//e1.CADENCE)
        time = np.asarray([(start+int(i)*e1.CADENCE).strftime("%Y-%m-%dT%H:%M:%SZ")
                           for i in tick])
        annual = np.cos(2*np.pi*tick/len(tick))
        daily = np.sin(2*np.pi*tick/e1.PER_DAY)
        for i in range(1, n+1):
            if year == 2024 and i == n:  # Closure after the second evaluation year.
                continue
            station = f"AS{i:09d}"
            if year == 2019 and i == 2:
                station = "AS900000002"  # One earlier station alias at this physical site.
            lon = 121 + 1.25*((i-1) % 20) + .025*np.sin(i)
            lat = -30 + .5*((i-1)//20) + .025*np.cos(i)
            if year == 2018 or (year == 2019 and i == 2):
                catalog.append(dict(station_id=station, physical_site_id=f"p{i:04d}",
                                    longitude=lon, latitude=lat, country="AU",
                                    mobile=False, offshore=False, platform="land"))

            # Six shared telemetry schedules in early training, complete calibration year.
            keep = tick if year >= 2021 else tick[tick//e1.PER_DAY % 6 != i % 6]
            nt = len(keep)
            stamps = time[keep].tolist()
            columns = dict(Station_ID=pa.repeat(station, nt), Station_name=pa.repeat(f"Site {i}", nt),
                           Longitude=pa.repeat(lon, nt), Latitude=pa.repeat(lat, nt),
                           Elevation=pa.repeat(50 + i, nt), DATE=pa.array(stamps))
            if i == 1:
                columns.update(STATION=columns["Station_ID"], LONGITUDE=columns["Longitude"])
            noise = np.random.default_rng([year, i]).normal(size=(3, len(tick)))
            front = np.sin(.081*tick + .03*(lon-133))
            signals = dict(sea_level_pressure=1012 + 6*front - 3*annual + .95*noise[0],
                           temperature=20 + 5*annual + 3*daily - 2*front + 1.7*noise[1],
                           wind_speed=np.maximum(0, 5 + 1.4*front + daily + 2.2*noise[2]))
            for key, values in signals.items():
                observed = np.round(values[keep], 1)
                report = pa.repeat("FM12", nt)
                if i == 1:
                    # An ancillary report with no core fields, plus an isolated wind gap.
                    observed[4] = np.nan
                    report = pa.array(["FM12"]*4 + [None] + ["FM12"]*(nt-5))
                    if key == "wind_speed":
                        observed[8] = np.nan
                columns[key] = pa.array(observed, mask=np.isnan(observed))
                columns[key+"_Report_Type"] = report
                columns[key+"_Source_Station_ID"] = columns["Station_ID"]
                columns[key+"_Source_Code"] = pa.repeat("1", nt)
                columns[key+"_Quality_Code"] = pa.repeat("0", nt)
                columns[key+"_Measurement_Code"] = pa.repeat("", nt)
            path = directory / f"GHCNh_{station}_{year}.parquet"
            pq.write_table(pa.table(columns), path, compression="zstd", compression_level=1)
            files.append(dict(filename=path.name, source_sha256=sha256(path.read_bytes()).hexdigest(),
                              min_ts=stamps[0], max_ts=stamps[-1]))
    manifest = dict(role=role, unit_id="noaa_ghcnh_australia_e1", synthetic=True,
                    archive_vintage="2026-12-28", files=files,
                    units={k: v["unit"] for k, v in e1.SPEC["variables"].items()})
    if role == "train":
        manifest["catalog"] = catalog
    return manifest


def mutate_eval(directory, manifest):
    """Change a hidden evaluation value and its custodian's raw-byte receipt."""
    assert manifest["role"] == "eval"
    record = manifest["files"][0]
    path = Path(directory) / record["filename"]
    table = pq.read_table(path)
    temperatures = table["temperature"].to_pylist()
    temperatures[0] += 15.
    table = table.set_column(table.schema.get_field_index("temperature"), "temperature",
                             pa.array(temperatures))
    pq.write_table(table, path, compression="zstd", compression_level=1)
    record["source_sha256"] = sha256(path.read_bytes()).hexdigest()
    return manifest


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "scripts/v2/run_phase2d_e1_runner.py"


def _dispatch(root, attempt, inputs, *, journal="journal", recovery=None):
    path = root / (journal + ".json")
    source = root / (attempt + ".json")
    digest = runner._write(source, inputs)
    head = CrossHostReleaseJournal(path).snapshot()["journal_sha256"]
    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
    args = [sys.executable, "-B", str(CLI), "--role", inputs["role"], "--unit-id", runner.UNIT,
            "--code-ref", ref, "--environment", runner.environment(), "--job-id", "job-" + attempt,
            "--attempt-id", attempt, "--journal-path", str(path), "--prior-journal-sha256", head or "none",
            "--inputs-manifest", str(source), "--inputs-ref", digest, "--rehearsal-mode",
            "--out-dir", str(root / attempt)]
    if recovery:
        args.extend(["--recovery-of", recovery])
    return args


def _run(args, reject=None):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    if reject:
        assert result.returncode and "ValueError" in result.stderr and reject in result.stderr, result.stderr
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _train(root, inputs, coefficients, attempt="training", journal="journal", *, verify=(), reject=None):
    suite_path = root / "synthetic_suite.json"
    if not suite_path.exists():
        runner._write(suite_path, coefficients)
    args = [*_dispatch(root, attempt, inputs, journal=journal), "--train-dir", str(root / "train"),
            "--frozen-suite-json", str(suite_path), "--expected-stage3b-sha256", coefficients["freeze_sha256"]]
    for path in verify:
        args.extend(["--verify-inaccessible-path", str(path)])
    return _run(args, reject)


def _reject_readable_eval(root, inputs, coefficients):
    _train(root, inputs, coefficients, attempt="readable", verify=[root / "eval"],
           reject="read access to forbidden outcome path")
    assert not (root / "journal.json").exists()
    assert not (root / "readable").exists()


def _isolated_train(root, inputs, coefficients, attempt="training", journal="journal"):
    eval_dir, absent = root / "eval", root / "absent_eval_mount"
    lock = os.name == "posix" and os.geteuid() != 0
    out = root / attempt
    try:
        if lock:
            os.chmod(eval_dir, 0o000)
        result = _train(root, inputs, coefficients, attempt, journal,
                        verify=[eval_dir, absent] if lock else [absent])
        if result["status"] == "completed":
            assert (out / "freeze_manifest.json").is_file() and (out / "freeze_receipt.json").is_file()
    finally:
        if lock:
            os.chmod(eval_dir, 0o700)

    receipt = out / "physical_isolation_receipt.json"
    iso = runner._read_json(receipt)
    record, = CrossHostReleaseJournal(root / (journal + ".json")).snapshot()["attempts"]
    assert iso == result["physical_isolation"] == record["physical_isolation"]
    digest = sha256(receipt.read_bytes()).hexdigest()
    assert digest == result["physical_isolation_receipt_sha256"] == record["physical_isolation_receipt_sha256"]
    assert e1._utc(iso["probed_at"]) <= e1._utc(record["started_at"])
    assert iso["host"] == record["host"] and iso["process_id"] == record["process_id"]
    assert iso["platform"] == sys.platform and iso["train_dir_real_path"] == str((root / "train").resolve())
    assert iso["can_read_outcomes"] is False and iso["all_probed_paths_inaccessible"] is True
    assert iso["os_permission_denied_verified"] is lock
    probes = iso["inaccessible_path_probes"]
    assert len(probes) == (2 if lock else 1)
    assert probes[-1] == dict(path=str(absent), status="absent", exists=False, readable=False)
    if lock:
        assert (iso["uid"], iso["euid"], iso["gid"]) == (os.getuid(), os.geteuid(), os.getgid())
        denied = probes[0]
        assert denied["path"] == str(eval_dir) and denied["status"] == "permission_denied"
        assert denied["exists"] is True and denied["readable"] is False
        assert denied["mode_octal"] == "0o0" and denied["errno"]
    return result


def test_train_isolation_cli(tmp_path, suite):
    inputs = make_inputs(tmp_path / "train", "train", n=1)
    (tmp_path / "eval").mkdir()
    _reject_readable_eval(tmp_path, inputs, suite)
    stop = _isolated_train(tmp_path, inputs, suite)
    assert stop["status"] == runner.INFEASIBLE
    assert runner._read_json(tmp_path / "training/infeasibility_receipt.json") == stop
    args = _dispatch(tmp_path, "wrong_role", dict(role="eval"))
    rejected = subprocess.run([*args, "--verify-inaccessible-path", str(tmp_path / "eval")],
                              cwd=ROOT, capture_output=True)
    assert rejected.returncode and b"--verify-inaccessible-path is restricted to --role train" in rejected.stderr


@pytest.mark.parametrize("filename", ["GHCNh_AS000000001_2022.parquet", "eval_manifest.json"])
def test_train_isolation_excludes_outcome_files(tmp_path, filename):
    train = tmp_path / "train"
    train.mkdir()
    forbidden = tmp_path / filename
    forbidden.touch()
    with pytest.raises(ValueError, match="read access to forbidden outcome path"):
        runner._verify_train_physical_isolation(train, (forbidden,))
    (train / filename).touch()
    with pytest.raises(ValueError, match="only training station-year files"):
        runner._verify_train_physical_isolation(train, ())


def test_score_start_follows_extraction(tmp_path, monkeypatch, release):
    """Use a single station and advance the clock only after the Parquet extract returns."""
    train, ev, _ = release["attempts"]
    journal = CrossHostReleaseJournal(tmp_path / "journal.json")
    head, fields = _reserve_train(journal, train)
    head = journal.finalize_attempt(train["attempt_id"], status="completed",
                                    prior_journal_sha256=head["journal_sha256"], **fields)
    catalog = make_inputs(tmp_path / "train", "train", n=1)["catalog"]
    inputs = make_inputs(tmp_path / "eval", "eval", n=1)
    source = tmp_path / "eval_inputs.json"
    job = runner.Dispatch(role="eval", unit_id=runner.UNIT, job_id=ev["job_id"], attempt_id=ev["attempt_id"],
                          code_ref=ev["code_ref"], environment=ev["environment"], journal_path=journal.path,
                          prior_journal_sha256=head["journal_sha256"], inputs_manifest=source,
                          inputs_ref=runner._write(source, inputs), out_dir=tmp_path / "scored", rehearsal_mode=True)
    frozen = dict(design=dict(physical_sites=[catalog[0]["physical_site_id"]]), inputs=dict(catalog=catalog))
    links = {k: ev[k] for k in ("forecast_sha256", "freeze_receipt_sha256", "pre_score_attestation")}
    monkeypatch.setattr(runner.Dispatch, "verify", lambda self, role: {})
    monkeypatch.setattr(runner, "_verify_frozen", lambda *args: (frozen, train, links))
    monkeypatch.setattr(runner, "_score", lambda *args: dict(level1=dict(passed=False, nominal=108)))
    now = ev["first_outcome_access_at"]
    monkeypatch.setattr(runner, "_now", lambda: now)
    extract = runner._extract

    def extract_one(*args):
        nonlocal now
        ready = journal.snapshot()["attempts"][-1]
        assert ready["status"] == "ready" and "score_start" not in ready
        data = extract(*args)
        now = "2026-12-20T12:30:01Z"
        return data

    monkeypatch.setattr(runner, "_extract", extract_one)
    runner.run_e1_eval_stage(job, eval_dir=tmp_path / "eval", freeze_manifest=None,
                             expected_freeze_manifest_sha256=train["forecast_sha256"], attestation_json=None)
    completed = journal.snapshot()["attempts"][-1]
    result = runner._read_json(job.out_dir / "evaluation.json")
    assert completed["first_outcome_access_at"] < completed["score_start"] == result["scoring_started_at"] == now
    assert completed["score_start"] <= completed["ended_at"]


def test_299_terminal_stop(tmp_path, suite):
    inputs = make_inputs(tmp_path / "train", "train", n=299)
    stop = _train(tmp_path, inputs, suite)
    assert stop["status"] == runner.INFEASIBLE and stop["eligible_count"] == 299
    assert runner._read_json(tmp_path / "training/infeasibility_receipt.json") == stop
    journal = CrossHostReleaseJournal(tmp_path / "journal.json")
    record, = journal.snapshot()["attempts"]
    assert record["status"] == runner.INFEASIBLE and record["can_read_outcomes"] is False
    assert not (tmp_path / "training/freeze_manifest.json").exists()
    assert not (tmp_path / "eval").exists()
    args = _dispatch(tmp_path, "blocked", dict(role="eval"))
    _run([*args, "--eval-dir", str(tmp_path / "eval"), "--freeze-manifest", "absent.json",
          "--expected-freeze-manifest-sha256", "0"*64, "--attestation-json", "absent.json"],
         "requires completed training")
    assert journal.snapshot()["attempts"] == [record]


def _evaluation(root, inputs, train, attempt, *, recovery=None, premature=False, journal="journal",
                forecast=None, train_id="training", eval_name="eval"):
    att = dict(unit_id=runner.UNIT, release_id=runner.RELEASE, train_attempt_id=train_id,
               eval_attempt_id=attempt, forecasts_frozen=True, outcomes_sealed_at_freeze=True,
               forecast_sha256=train["forecast_sha256"], freeze_receipt_sha256=train["freeze_receipt_sha256"],
               attested_at="2026-01-01T00:00:00Z" if premature else runner._now())
    path = root / (attempt + "_attestation.json")
    runner._write(path, att)
    return [*_dispatch(root, attempt, inputs, journal=journal, recovery=recovery),
            "--eval-dir", str(root / eval_name), "--attestation-json", str(path),
            "--freeze-manifest", str(root / train_id / "freeze_manifest.json"),
            "--expected-freeze-manifest-sha256", forecast or train["forecast_sha256"]]


def test_offline_single_shot_rehearsal(tmp_path, suite):
    train = make_inputs(tmp_path / "train", "train")
    future = make_inputs(tmp_path / "eval", "eval")
    _reject_readable_eval(tmp_path, train, suite)
    first = _isolated_train(tmp_path, train, suite)
    assert first["status"] == "completed" and first["eligible_count"] == 300
    manifest = tmp_path / "training/freeze_manifest.json"
    assert sha256(manifest.read_bytes()).hexdigest() == first["forecast_sha256"]
    f = runner._read_json(manifest)
    assert f["physical_isolation"] == dict(can_read_outcomes=False, all_probed_paths_inaccessible=True)
    assert len(f["level1"]["predictions"]) == 108
    assert len(f["g3"]) == 3 and len(f["evaluation_blocks"]) == 38
    assert f["bootstrap"]["replicates"] == 1000
    for field in f["fields"].values():
        assert all(len(trial["scenarios"]) == 900 for trial in field["g4"])
        for audit in field["calibration"]:
            warm = audit["warmup"]
            assert warm["cells"] and len(audit["origins"]) == 6
            for origin in audit["origins"]:
                assert warm["hold_end"] == origin["fit_end"] and max(origin["mask_draws"]) < origin["fit_end"]
                warm = origin
    # An independent rehearsal sandbox repeats training after the future value changes.
    before = future["files"][0]["source_sha256"]
    mutate_eval(tmp_path / "eval", future)
    assert future["files"][0]["source_sha256"] != before
    second = _isolated_train(tmp_path, train, suite, attempt="repeat", journal="independent")
    assert first["forecast_sha256"] == second["forecast_sha256"]
    for name in ("freeze_manifest.json", "freeze_receipt.json"):
        assert (tmp_path / "training" / name).read_bytes() == (tmp_path / "repeat" / name).read_bytes()

    journal = CrossHostReleaseJournal(tmp_path / "journal.json")
    head = journal.snapshot()["journal_sha256"]
    _run(_evaluation(tmp_path, future, first, "badsha", forecast="f"*64), "digest mismatch")
    _run(_evaluation(tmp_path, future, first, "early", premature=True), "Attestation")
    stale = _evaluation(tmp_path, future, first, "stale")
    stale[stale.index("--prior-journal-sha256")+1] = "0"*64
    _run(stale, "Stale")
    assert journal.snapshot()["journal_sha256"] == head

    # A missing mount is an incomplete technical failure. Only its original inputs can resume.
    interrupted = _evaluation(tmp_path, future, first, "interrupted", eval_name="offline")
    failure = subprocess.run(interrupted, cwd=ROOT, capture_output=True)
    assert failure.returncode and b"FileNotFoundError" in failure.stderr, failure.stderr
    failed = journal.snapshot()["attempts"][-1]
    assert failed["status"] == "failed" and failed["failure_reason"] == "technical"
    assert "score_start" not in failed
    assert failed["affected_outcomes"]
    _run(_evaluation(tmp_path, future, first, "unlogged"), "technical recovery")
    changed = dict(future, archive_vintage="2026-12-29")
    _run(_evaluation(tmp_path, changed, first, "altered", recovery="interrupted"), "technical recovery")
    done = _run(_evaluation(tmp_path, future, first, "scored", recovery="interrupted"))
    assert done["status"] == "completed" and done["nominal"] == 108
    path = tmp_path / "scored/evaluation.json"
    assert sha256(path.read_bytes()).hexdigest() == done["evaluation_sha256"]
    results = runner._read_json(path)
    assert len(results["curves"]) == 54
    assert len(results["directions"]["raw"]["predictions"]) == 6
    assert len(results["directions"]["anomalies"]["predictions"]) == 6
    assert results["directions"]["raw"]["unresolved"] == []
    assert results["directions"]["anomalies"]["unresolved"] == []
    assert [trial["seed"] for trial in results["graph_trials"]] == list(range(20261223, 20261248))
    for trial in results["graph_trials"]:
        assert trial["status"] == "ok" and trial["changed_edge_fraction"] >= .80, trial
    assert results["level1"]["level2_prior_descriptive"]["variables"].keys() == set(e1.VARIABLES)
    assert results["g1"]["k"] == 30
    assert len(results["g2"]["rotations"]) == len(results["g4"]["rotations"]) == 3
    for rotation in results["g3"]:
        assert all(len(rotation["realized_blocks"][v]) == 38 for v in e1.VARIABLES)
        assert rotation["primary"] is (rotation["rotation"] == 0)
    draws = results["uncertainty"]["bootstrap"]
    assert draws["replicates"] == draws["usable"] + draws["unresolved"] == 1000
    spatial = results["uncertainty"]["spatial_deletions"]
    summary = results["uncertainty"]["spatial_deletion_summary"]
    assert summary == dict(total_cells=15, effective_deletion_cells=13, unchanged_cells=2)
    assert summary["total_cells"] == summary["effective_deletion_cells"] + summary["unchanged_cells"] == len(spatial)
    cells = dict(zip(f["design"]["physical_sites"], np.floor(np.asarray(f["coordinates"])/5).astype(int).tolist()))
    for row in spatial:
        removed = [{s for s in r["held_site_ids"] if cells[s] == row["cell"]} for r in f["design"]["rotations"]]
        assert row["removed_held_targets_by_rotation"] == list(map(len, removed))
        assert row["removed_unique_held_sites"] == len(set().union(*removed))
        assert row["effective_deletion"] is (row["removed_unique_held_sites"] > 0)
        if not row["effective_deletion"]:
            assert row["macro"] == results["level1"]["macro"]
    _run(_evaluation(tmp_path, future, first, "replay", recovery="scored"), "technical recovery")
    a, b, c = journal.snapshot()["attempts"]
    assert len({row["process_id"] for row in (a, b, c)}) == 3
    assert [row["status"] for row in (a, b, c)] == ["completed", "failed", "completed"]
    assert b["inputs_ref"] == c["inputs_ref"] and c["byte_identical_recovery"]
    assert (a["ended_at"] <= a["freeze_committed_at"] <= c["pre_score_attestation"]["attested_at"]
            < c["first_outcome_access_at"] < c["score_start"] == results["scoring_started_at"] <= c["ended_at"])

    # In the other sandbox a schema/authorization error permanently bars retry.
    def repeat_job(name, **extra):
        return _evaluation(tmp_path, dict(future, units={}), second, name, journal="independent",
                           train_id="repeat", **extra)
    _run(repeat_job("invalid"), "units")
    _run(repeat_job("retry", recovery="invalid"), "technical recovery")

