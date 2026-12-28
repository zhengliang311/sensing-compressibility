"""Synthetic, isolated station-year rehearsals of the sealed Australia experiment."""

from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from scripts.v2 import run_phase2d_e1_runner as cli
from sensingcompress.v2 import phase2d_e1_harness as e1
from sensingcompress.v2 import phase2d_runner as runner
from sensingcompress.v2.phase2d_registry import CrossHostReleaseJournal
from tests.test_v2_phase2d_protocol import _g3, _ghcnh_row, _reseal, _station, _transfer, suite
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
NONROOT_POSIX = os.name == "posix" and os.geteuid() != 0


def _job(root, attempt, inputs, *, journal="journal", recovery=None):
    path = root / (journal + ".json")
    source = root / (attempt + ".json")
    digest = runner._write(source, inputs)
    head = CrossHostReleaseJournal(path).snapshot()["journal_sha256"]
    ref = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, encoding="utf-8").strip()
    return runner.Dispatch(inputs["role"], runner.UNIT, "job-" + attempt, attempt, ref, runner.environment(),
                           path, head, source, digest, root / attempt, rehearsal_mode=True, recovery_of=recovery)


def _dispatch(job):
    args = [sys.executable, "-B", str(CLI), "--role", job.role, "--unit-id", job.unit_id,
            "--code-ref", job.code_ref, "--environment", job.environment, "--job-id", job.job_id,
            "--attempt-id", job.attempt_id, "--journal-path", str(job.journal_path),
            "--prior-journal-sha256", job.prior_journal_sha256 or "none",
            "--inputs-manifest", str(job.inputs_manifest), "--inputs-ref", job.inputs_ref,
            "--out-dir", str(job.out_dir)]
    if job.rehearsal_mode:
        args.append("--rehearsal-mode")
    if job.recovery_of:
        args.extend(["--recovery-of", job.recovery_of])
    if job.stage_grant_json:
        args.extend(["--custodian-authority-json", str(job.custodian_authority_json),
                     "--stage-grant-json", str(job.stage_grant_json),
                     "--expected-stage-grant-sha256", job.expected_stage_grant_sha256])
    return args


def _issue(job, stage3b, **changes):
    """Synthetic custodian fixture. Keep the train approval when opening evaluation."""
    folder = job.out_dir.parent / "custodian"
    folder.mkdir(exist_ok=True)
    grant_path = folder / (job.attempt_id + ".json")
    authority_path = folder / (job.attempt_id + "_authority.json")
    grant = dict(grant_version="phase2d_stage_grant_v1", status="authorized", synthetic=True,
                 release_id=runner.RELEASE, unit_id=runner.UNIT, allowed_role=job.role,
                 issued_at="2020-01-01T00:00:00Z", expires_at="2100-01-01T00:00:00+00:00",
                 code_ref=job.code_ref, environment=job.environment, stage3b_freeze_sha256=stage3b,
                 registry_sha256=runner.pins.REGISTRY_SHA256, spec_sha256=runner.pins.SPEC_SHA256,
                 document_sha256=runner.pins.DOCUMENT_SHA256, authorized_host=runner.socket.gethostname(),
                 authorized_job_id=job.job_id, authorized_inputs_ref=job.inputs_ref,
                 expected_prior_journal_sha256=job.prior_journal_sha256)
    active = dict(train=None, eval=None)
    if job.role == "train":
        grant.update(stage="tier1a_train_only", source_years=[2018, 2019, 2020, 2021],
                     prohibited_years=[2022, 2023, 2024])
    else:
        event = runner._read_json(job.journal_path)["transitions"][1]
        train = event["attempt"]
        assert train["role"] == "train" and train["status"] == "completed"
        active["train"] = train["grant_evidence"]["stage_grant_sha256"]
        grant.update(stage="tier1c_eval_only", source_years=[2022, 2023, 2024],
                     forecast_sha256=train["forecast_sha256"], freeze_receipt_sha256=train["freeze_receipt_sha256"],
                     train_attempt_id=train["attempt_id"], train_journal_sha256=event["journal_sha256"])
    grant.update(changes)
    grant_path.write_bytes(runner.sc._canonical_json(grant))
    active[job.role] = sha256(grant_path.read_bytes()).hexdigest()
    authority = dict(authority_version="phase2d_custodian_authority_v1", release_id=runner.RELEASE,
                     unit_id=runner.UNIT, synthetic=True, authorized_grants=active)
    authority_path.write_bytes(runner.sc._canonical_json(authority))
    return replace(job, custodian_authority_json=authority_path, stage_grant_json=grant_path,
                   expected_stage_grant_sha256=active[job.role])


@pytest.mark.parametrize("role", ["train", "eval"])
@pytest.mark.parametrize("access", ["sealed", "tier1a_train_only", "unknown"])
def test_production_dispatch_denies_without_grant(tmp_path, role, access):
    job = replace(_job(tmp_path, "dispatch", dict(role=role)), rehearsal_mode=False)
    with patch.object(runner.pins, "check_e1_spec", return_value=dict(access=access)) as check:
        with pytest.raises(ValueError) as denied:
            job.verify(role)
        check.assert_called_once_with()
    reason = "" if access == "sealed" else " (unapproved specification access state)"
    assert str(denied.value) == "PHASE2D_DATA_ACCESS: SEALED" + reason
    assert not job.journal_path.exists() and not job.out_dir.exists()


@pytest.fixture
def dispatch_only(tmp_path, monkeypatch):
    monkeypatch.setattr(runner.pins, "check_e1_spec", lambda: dict(access="sealed"))
    return _job(tmp_path, "dispatch", dict(role="train"))


@pytest.mark.parametrize("field", ["custodian_authority_json", "stage_grant_json", "expected_stage_grant_sha256"])
def test_partial_grants_fail_in_both_modes(dispatch_only, field):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256)
    for rehearsal in (True, False):
        partial = replace(job, rehearsal_mode=rehearsal, **{field: None})
        with pytest.raises(ValueError, match="PHASE2D_DATA_ACCESS: SEALED"):
            partial.verify("train")


@pytest.mark.parametrize("field", ["out_dir", "journal_path", "inputs_manifest"])
def test_rehearsal_paths_outside_repository(dispatch_only, field):
    with pytest.raises(ValueError, match="outside the repository"):
        replace(dispatch_only, **{field: ROOT / "synthetic"}).verify("train")


@pytest.mark.parametrize("change", [
    dict(expires_at="2021-01-01T00:00:00Z"), dict(issued_at="2099-01-01T00:00:00Z"),
    dict(expires_at="2100-01-01T00:00:00"), dict(authorized_host="another-host"),
    dict(authorized_job_id="another-job"), dict(authorized_inputs_ref="a"*64),
    dict(expected_prior_journal_sha256="b"*64), dict(stage="unknown"), dict(allowed_role="eval"),
    dict(status="revoked"), dict(grant_version="v0"), dict(synthetic=False),
    dict(release_id="other"), dict(unit_id="other"), dict(code_ref="other"), dict(environment="other"),
    dict(registry_sha256="0"*64), dict(spec_sha256="0"*64), dict(document_sha256="0"*64),
    dict(stage3b_freeze_sha256="0"*64), dict(source_years=[2018, 2022]), dict(prohibited_years=[]),
])
def test_custodian_bound_training_rejects_mismatch(dispatch_only, change):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256, **change)
    with _probes(job.out_dir.parent) as probes, \
            patch.object(runner.registry, "CrossHostReleaseJournal", side_effect=AssertionError), \
            patch.object(runner, "_verify_train_physical_isolation", side_effect=AssertionError):
        with pytest.raises(ValueError):
            runner.run_e1_train_stage(job, train_dir=job.out_dir.parent / "train",
                                      frozen_suite_json=None, verify_inaccessible_paths=probes)


@pytest.mark.parametrize("change", [
    dict(authority_version="other"), dict(synthetic=False), dict(unit_id="other"), dict(release_id="other"),
    dict(authorized_grants=[]), dict(authorized_grants={"train": "0"*64}), dict(authorized_grants={}),
])
def test_custodian_authority_required(dispatch_only, change):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256)
    authority = runner._read_json(job.custodian_authority_json)
    authority.update(change)
    job.custodian_authority_json.write_bytes(runner.sc._canonical_json(authority))
    with pytest.raises(ValueError, match="custodian"):
        job.verify("train")


def test_grants_require_exact_bytes_and_known_roles(dispatch_only):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256)
    authority = runner._read_json(job.custodian_authority_json)
    authority["authorized_grants"]["other"] = None
    job.custodian_authority_json.write_bytes(runner.sc._canonical_json(authority))
    with pytest.raises(ValueError, match="grant roles"):
        job.verify("train")
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256)
    data = job.stage_grant_json.read_bytes() + b" "
    job.stage_grant_json.write_bytes(data)
    with pytest.raises(ValueError, match="canonical bytes"):
        job.verify("train")
    digest = sha256(data).hexdigest()
    job = replace(job, expected_stage_grant_sha256=digest)
    with pytest.raises(ValueError, match="not anchored"):
        job.verify("train")
    authority["authorized_grants"] = {"train": digest}
    job.custodian_authority_json.write_bytes(runner.sc._canonical_json(authority))
    with pytest.raises(ValueError, match="canonical bytes"):
        job.verify("train")


@pytest.mark.parametrize("field", ["custodian_authority_json", "stage_grant_json"])
def test_custodian_files_separate_from_mount_and_output(dispatch_only, field):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256)
    path = job.out_dir.parent / "separate" / field
    path.parent.mkdir()
    path.write_bytes(getattr(job, field).read_bytes())
    job = replace(job, **{field: path})
    with pytest.raises(ValueError, match="outside stage and output"):
        job.verify("train", stage_dir=path.parent)
    with pytest.raises(ValueError, match="outside stage and output"):
        replace(job, out_dir=path.parent).verify("train")
    for invalid in (path.parent, path.with_suffix(".missing")):
        with pytest.raises(ValueError, match="regular files"):
            replace(job, **{field: invalid}).verify("train")
    if os.name == "posix":
        link = path.with_suffix(".link")
        link.symlink_to(path)
        with pytest.raises(ValueError, match="regular files"):
            replace(job, **{field: link}).verify("train")


def _run(args, reject=None):
    result = subprocess.run(args, cwd=ROOT, capture_output=True, encoding="utf-8", errors="replace")
    if reject:
        assert result.returncode and "ValueError" in result.stderr and reject in result.stderr, result.stderr
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _train(root, inputs, coefficients, attempt="training", journal="journal", *, verify, reject=None):
    suite_path = root / "synthetic_suite.json"
    if not suite_path.exists():
        runner._write(suite_path, coefficients)
    job = _issue(_job(root, attempt, inputs, journal=journal), coefficients["freeze_sha256"])
    args = [*_dispatch(job), "--train-dir", str(root / "train"),
            "--frozen-suite-json", str(suite_path), "--expected-stage3b-sha256", coefficients["freeze_sha256"]]
    for path in verify:
        args.extend(["--verify-inaccessible-path", str(path)])
    return _run(args, reject)


@contextmanager
def _probes(root):
    absent = root / "absent_eval_mount"
    if not NONROOT_POSIX:
        yield (absent,)
        return
    sentinel = root / "inert_sentinel"
    sentinel.mkdir(exist_ok=True)
    try:
        sentinel.chmod(0o000)
        yield sentinel, absent
    finally:
        sentinel.chmod(0o700)


def _reject_readable_eval(root, inputs, coefficients):
    with _probes(root) as probes:
        _train(root, inputs, coefficients, attempt="readable", verify=[*probes, root / "eval"],
               reject="read access to forbidden outcome path")
    assert not (root / "journal.json").exists()
    assert not (root / "readable").exists()


def _isolated_train(root, inputs, coefficients, attempt="training", journal="journal"):
    eval_dir, absent = root / "eval", root / "absent_eval_mount"
    lock = NONROOT_POSIX and eval_dir.exists()
    out = root / attempt
    try:
        if lock:
            os.chmod(eval_dir, 0o000)
        with _probes(root) as probes:
            result = _train(root, inputs, coefficients, attempt, journal, verify=probes)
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
    assert iso["os_permission_denied_verified"] is NONROOT_POSIX
    probes = iso["inaccessible_path_probes"]
    assert len(probes) == (2 if NONROOT_POSIX else 1)
    assert probes[-1] == dict(path=str(absent), status="absent", exists=False, readable=False)
    if NONROOT_POSIX:
        assert (iso["uid"], iso["euid"], iso["gid"]) == (os.getuid(), os.geteuid(), os.getgid())
        denied = probes[0]
        assert denied["path"] == str(root / "inert_sentinel") and denied["status"] == "permission_denied"
        assert denied["exists"] is True and denied["readable"] is False
        assert denied["mode_octal"] == "0o0" and denied["errno"] == 13
    return result


def test_ungranted_cli_train_checks_seal_before_synthetic_coefficients(tmp_path):
    job = replace(_job(tmp_path, "sealed", dict(role="train")), rehearsal_mode=False)
    args = [*_dispatch(job), "--train-dir", str(tmp_path / "train"),
            "--frozen-suite-json", "absent.json", "--expected-stage3b-sha256", "0"*64]
    with _probes(tmp_path) as probes:
        for probe in probes:
            args.extend(["--verify-inaccessible-path", str(probe)])
        _run(args, "PHASE2D_DATA_ACCESS: SEALED")
    assert not job.journal_path.exists() and not job.out_dir.exists()


def test_grant_can_require_strict_posix_isolation(dispatch_only, tmp_path):
    job = _issue(dispatch_only, runner.STAGE3B_FREEZE_SHA256, require_strict_posix_isolation=True)
    train = tmp_path / "train"
    train.mkdir()
    with _probes(tmp_path) as probes, pytest.raises(ValueError, match="Strict isolation requires"):
        runner.run_e1_train_stage(job, train_dir=train, frozen_suite_json=None, verify_inaccessible_paths=probes)
    assert not job.journal_path.exists() and not job.out_dir.exists()


def test_train_isolation_cli(tmp_path, suite):
    inputs = make_inputs(tmp_path / "train", "train", n=1)
    (tmp_path / "eval").mkdir()
    _reject_readable_eval(tmp_path, inputs, suite)
    stop = _isolated_train(tmp_path, inputs, suite)
    assert stop["status"] == runner.INFEASIBLE
    assert runner._read_json(tmp_path / "training/infeasibility_receipt.json") == stop
    args = _dispatch(_job(tmp_path, "wrong_role", dict(role="eval")))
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
        runner._verify_train_physical_isolation(train, (tmp_path / "absent",))


def test_train_requires_probes_and_flat_regular_files(tmp_path):
    with pytest.raises(ValueError, match="Physical isolation requires explicit"):
        runner._verify_train_physical_isolation(tmp_path, ())
    directory = tmp_path / "GHCNh_AS000000001_2018.psv"
    directory.mkdir()
    with pytest.raises(ValueError, match="regular files"):
        runner._verify_train_physical_isolation(tmp_path, [tmp_path / "absent"])


def test_strict_posix_isolation(tmp_path):
    train = tmp_path / "train"
    train.mkdir()
    station = train / "GHCNh_AS000000001_2018.psv"
    station.touch()

    def strict(paths):
        return runner._verify_train_physical_isolation(train, paths, require_strict_posix_isolation=True)

    with _probes(tmp_path) as probes:
        if not NONROOT_POSIX:
            with pytest.raises(ValueError, match="non-root POSIX"):
                strict(probes)
            return
        with pytest.raises(ValueError, match="read-only"):
            strict(probes)
        extra = train / "GHCNh_AS000000001_2019.psv"
        for kind in ("symlink", "directory", "flat"):
            if kind == "symlink":
                extra.symlink_to(station)
            elif kind == "directory":
                extra.unlink()
                extra.mkdir()
            else:
                extra.rmdir()
                extra.touch()
            files = (station, extra) if kind == "flat" else (station,)
            try:
                for child in files:
                    child.chmod(0o444)
                train.chmod(0o555)
                if kind != "flat":
                    with pytest.raises(ValueError, match="regular files"):
                        strict(probes)
                    continue
                extra.chmod(0o600)
                with pytest.raises(ValueError, match="Strict isolation requires non-writable training files"):
                    strict(probes)
                extra.chmod(0o444)
                for single in probes:
                    with pytest.raises(ValueError, match="absent evaluation mount and a denied inert sentinel"):
                        strict([single])
                receipt = strict(probes)
                assert receipt["train_dir_readonly_verified"] and receipt["os_permission_denied_verified"]
                assert receipt["train_files_readonly_verified"] is True
                assert receipt["inaccessible_path_probes"][0]["errno"] == 13
            finally:
                train.chmod(0o700)
                for child in files:
                    child.chmod(0o600)


@pytest.mark.parametrize("failure", [None, "pre_extract", "output_write"])
def test_score_start_follows_extraction(tmp_path, monkeypatch, release, failure):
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
    monkeypatch.setattr(runner.Dispatch, "verify", lambda self, role, **kwargs: ({}, {}, {}))
    monkeypatch.setattr(runner, "_verify_frozen", lambda *args: (frozen, train, links))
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

    def score(*args):
        ready = CrossHostReleaseJournal(journal.path).snapshot()["attempts"][-1]
        assert ready["status"] == "ready" and ready["score_start"] == now
        return dict(level1=dict(passed=False, nominal=108))

    def fail_write(path, payload):
        assert path.name == "evaluation.json" and payload["scoring_started_at"] == now
        raise OSError("simulated output failure")

    monkeypatch.setattr(runner, "_score", score)
    if failure == "pre_extract":
        source.unlink()
    if failure == "output_write":
        monkeypatch.setattr(runner, "_write", fail_write)
    kwargs = dict(eval_dir=tmp_path / "eval", freeze_manifest=None,
                  expected_freeze_manifest_sha256=train["forecast_sha256"], attestation_json=None)
    if failure:
        with pytest.raises(OSError, match="simulated output failure" if failure == "output_write" else None):
            runner.run_e1_eval_stage(job, **kwargs)
        failed = CrossHostReleaseJournal(journal.path).snapshot()["attempts"][-1]
        assert failed["status"] == "failed" and failed["failure_reason"] == "technical"
        assert "evaluation_sha256" not in failed
        if failure == "pre_extract":
            assert "score_start" not in failed
        else:
            assert failed["score_start"] == now == "2026-12-20T12:30:01Z"
        return
    done = runner.run_e1_eval_stage(job, **kwargs)
    completed = journal.snapshot()["attempts"][-1]
    assert completed["evaluation_sha256"] == done["evaluation_sha256"]
    result = runner._read_json(job.out_dir / "evaluation.json")
    assert completed["first_outcome_access_at"] < completed["score_start"] == result["scoring_started_at"] == now
    assert completed["score_start"] <= completed["ended_at"]


def test_299_terminal_stop(tmp_path, suite):
    inputs = make_inputs(tmp_path / "train", "train", n=299)
    stop = _isolated_train(tmp_path, inputs, suite)
    assert stop["status"] == runner.INFEASIBLE and stop["eligible_count"] == 299
    assert runner._read_json(tmp_path / "training/infeasibility_receipt.json") == stop
    journal = CrossHostReleaseJournal(tmp_path / "journal.json")
    record, = journal.snapshot()["attempts"]
    assert record["status"] == runner.INFEASIBLE and record["can_read_outcomes"] is False
    assert not (tmp_path / "training/freeze_manifest.json").exists()
    assert not (tmp_path / "eval").exists()
    args = _dispatch(_job(tmp_path, "blocked", dict(role="eval")))
    _run([*args, "--eval-dir", str(tmp_path / "eval"), "--freeze-manifest", "absent.json",
          "--expected-freeze-manifest-sha256", "0"*64, "--attestation-json", "absent.json"],
         "requires completed training")
    assert journal.snapshot()["attempts"] == [record]


def _attest(root, train, attempt, train_id="training", premature=False):
    att = dict(unit_id=runner.UNIT, release_id=runner.RELEASE, train_attempt_id=train_id,
               eval_attempt_id=attempt, forecasts_frozen=True, outcomes_sealed_at_freeze=True,
               forecast_sha256=train["forecast_sha256"], freeze_receipt_sha256=train["freeze_receipt_sha256"],
               attested_at="2026-01-01T00:00:00Z" if premature else runner._now())
    path = root / (attempt + "_attestation.json")
    runner._write(path, att)
    return path


def _evaluation(root, inputs, train, attempt, *, recovery=None, premature=False, journal="journal",
                forecast=None, train_id="training", eval_name="eval"):
    path = _attest(root, train, attempt, train_id, premature)
    stage3b = runner._read_json(root / train_id / "freeze_receipt.json")["stage3b_sha256"]
    job = _issue(_job(root, attempt, inputs, journal=journal, recovery=recovery), stage3b)
    return [*_dispatch(job),
            "--eval-dir", str(root / eval_name), "--attestation-json", str(path),
            "--freeze-manifest", str(root / train_id / "freeze_manifest.json"),
            "--expected-freeze-manifest-sha256", forecast or train["forecast_sha256"]]


@pytest.mark.parametrize("via_cli", [False, True], ids=["api", "cli"])
def test_synthetic_stage_grant_lifecycle(tmp_path, suite, via_cli):
    """Exercise custody with one Parquet series and the compact protocol forecast fixtures."""
    def run(job, **stage):
        if not via_cli:
            fn = runner.run_e1_train_stage if job.role == "train" else runner.run_e1_eval_stage
            return fn(job, **stage)
        args = _dispatch(job)[3:]
        for probe in stage.pop("verify_inaccessible_paths", ()):
            args.extend(["--verify-inaccessible-path", str(probe)])
        for key, value in stage.items():
            args.extend(["--" + key.replace("_", "-"), str(value)])
        # Avoid installing a process-wide audit hook in pytest. Subprocess tests exercise it.
        with patch.object(cli, "sys"):
            return cli.main(args)

    train_dir = tmp_path / "train"
    inputs = make_inputs(train_dir, "train", n=1)
    inputs["catalog"].extend(_station(i, station_id=f"AS{i:09d}", physical_site_id=f"p{i:04d}")
                             for i in range(2, 301))
    stage3b = suite["freeze_sha256"]
    suite_path = tmp_path / "suite.json"
    runner._write(suite_path, suite)
    training = _issue(_job(tmp_path, "training", inputs), stage3b)
    extract = runner._extract

    def replicate_training(*args):
        observed, lineage = extract(*args)
        return {s["physical_site_id"]: observed["p0001"] for s in inputs["catalog"]}, lineage

    level1, outcomes = _transfer()
    forecast = dict(level1=_reseal(dict(level1, source_freeze_sha256=stage3b)),
                    g3=[_g3(rotation=r)[0] for r in range(3)])
    # Represent two distinct worker processes in this in-process dispatch test.
    with patch.object(runner.os, "getpid", return_value=os.getpid()+1), _probes(tmp_path) as probes, \
            patch.object(runner, "_extract", replicate_training), patch.object(runner, "_freeze", return_value=forecast):
        train = run(training, train_dir=train_dir, frozen_suite_json=suite_path,
                    expected_stage3b_sha256=stage3b, verify_inaccessible_paths=probes)
    assert train["status"] == "completed" and train["eligible_count"] == 300
    manifest = training.out_dir / "freeze_manifest.json"
    frozen = runner._read_json(manifest)
    assert frozen["commitments"] == dict(code_ref=training.code_ref, environment=training.environment,
                                         registry=runner.pins.REGISTRY_SHA256, spec=runner.pins.SPEC_SHA256,
                                         document=runner.pins.DOCUMENT_SHA256, stage3b=runner.STAGE3B_FREEZE_SHA256,
                                         rehearsal=True)
    journal = CrossHostReleaseJournal(training.journal_path)
    future = make_inputs(tmp_path / "eval", "eval", n=1)
    job = _job(tmp_path, "scored", future)
    stage = dict(eval_dir=tmp_path / "eval", freeze_manifest=manifest,
                 expected_freeze_manifest_sha256=train["forecast_sha256"],
                 attestation_json=_attest(tmp_path, train, job.attempt_id))
    denied = replace(job, custodian_authority_json=training.custodian_authority_json,
                     stage_grant_json=training.stage_grant_json,
                     expected_stage_grant_sha256=training.expected_stage_grant_sha256)
    with patch.object(runner.registry, "CrossHostReleaseJournal", side_effect=AssertionError), \
            patch.object(runner, "_read_json", side_effect=AssertionError), \
            patch.object(Path, "iterdir", side_effect=AssertionError):
        with pytest.raises(ValueError, match="role 'eval' not authorized by custodian"):
            run(denied, **stage)
    if not via_cli:
        for key in ("forecast_sha256", "freeze_receipt_sha256", "train_attempt_id",
                    "train_journal_sha256", "stage3b_freeze_sha256"):
            wrong = _issue(job, stage3b, **{key: "0"*64})
            with pytest.raises(ValueError, match="Tier 1B freeze binding"):
                run(wrong, **stage)
    assert journal.snapshot()["journal_sha256"] == job.prior_journal_sha256
    assert not job.out_dir.exists()

    def score(frozen, receipt, evaluation):
        assert "p0001" in evaluation
        return dict(level1=e1.evaluate_level1_scaling_transfer(
            frozen["level1"], outcomes, expected_freeze_sha256=receipt["level1_sha256"],
            rehearsal_freeze_sha256=stage3b))

    evaluation = _issue(job, stage3b)
    with patch.object(runner, "_score", score):
        done = run(evaluation, **stage)
    assert done["status"] == "completed" and done["nominal"] == 108
    history = journal.snapshot()
    assert history["attempts"][-1]["evaluation_sha256"] == done["evaluation_sha256"]
    for attempt, worker in zip(history["attempts"], (training, evaluation), strict=True):
        grant = runner._read_json(worker.stage_grant_json)
        assert attempt["grant_evidence"] == dict(
            custodian_authority_sha256=sha256(worker.custodian_authority_json.read_bytes()).hexdigest(),
            stage_grant_sha256=worker.expected_stage_grant_sha256, stage=grant["stage"],
            allowed_role=worker.role, issued_at=grant["issued_at"], expires_at=grant["expires_at"])
    with pytest.raises(ValueError, match="Stale"):
        run(evaluation, **stage)
    assert journal.snapshot() == history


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
    _run(stale, "expected_prior_journal_sha256")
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
    assert c["evaluation_sha256"] == done["evaluation_sha256"]
    assert (a["ended_at"] <= a["freeze_committed_at"] <= c["pre_score_attestation"]["attested_at"]
            < c["first_outcome_access_at"] < c["score_start"] == results["scoring_started_at"] <= c["ended_at"])

    # In the other sandbox a schema/authorization error permanently bars retry.
    def repeat_job(name, **extra):
        return _evaluation(tmp_path, dict(future, units={}), second, name, journal="independent",
                           train_id="repeat", **extra)
    _run(repeat_job("invalid"), "units")
    _run(repeat_job("retry", recovery="invalid"), "technical recovery")


def _physical_row(**changes):
    raw = _ghcnh_row(temperature=5, wind_speed=3, LONGITUDE=132)
    # The final empty token is required, even when the observation itself is valid.
    del raw["wind_speed_Measurement_Code"]
    raw["wind_speed_Measurement_Code"] = ""
    return dict(raw, **changes)


def _read_station_year(tmp_path, kind, columns, rows, *, role="train", year=2018, first=None, last=None,
                       station="AS000000001"):
    path = tmp_path / f"GHCNh_{station}_{year}.{kind}"
    if kind == "psv":
        path.write_bytes("".join("|".join(map(str, row)) + "\n" for row in [columns, *rows]).encode())
    else:
        arrays = [pa.array(values) for values in zip(*rows)]
        pq.write_table(pa.Table.from_arrays(arrays, names=columns), path)
    first = first or f"{year}-01-01T00:00:00Z"
    entry = dict(filename=path.name, source_sha256=sha256(path.read_bytes()).hexdigest(),
                 min_ts=first, max_ts=last or first)
    catalog = [_station(station_id=station)]
    return list(runner._reports(tmp_path, (station, year), entry, role, 1, *e1._station_index(catalog)))


def test_ghcnh_parquet_utc_string_and_hyphenated_station(tmp_path):
    station = "ASU094261-1"
    match = runner._STATION_YEAR.fullmatch(f"GHCNh_{station}_2018.parquet")
    assert match and match.groups() == (station, "2018", "parquet")
    raw = _physical_row(Station_ID=station, DATE="2018-01-03T01:00:00")
    row, = _read_station_year(tmp_path, "parquet", list(raw), [list(raw.values())],
                              station=station, first="2018-01-03T01:00:00Z")
    assert row["station_id"] == station and row["time"] == "2018-01-03T01:00:00+00:00"


@pytest.mark.parametrize("stamp", ["2018-01-03T01:00:00+10:00",
                                   pa.scalar(datetime(2018, 1, 3, 1), type=pa.timestamp("ns"))])
def test_ghcnh_parquet_rejects_non_utc_offset_and_naive_timestamp(tmp_path, stamp):
    raw = _physical_row(DATE=stamp)
    with pytest.raises(ValueError, match="Expected an explicit UTC report timestamp"):
        _read_station_year(tmp_path, "parquet", list(raw), [list(raw.values())], first="2018-01-03T01:00:00Z")


@pytest.mark.parametrize("kind", ["psv", "parquet"])
@pytest.mark.parametrize("column,first,second", [
    ("temperature", 5, 40), ("temperature", 40, 5), ("temperature", 5, 5),
    ("Station_ID", "AS000000001", "AS000000002"), ("Station_ID", "AS000000002", "AS000000001"),
    ("", None, 1), (" ", None, 1), (" temperature", None, 1),
])
def test_ambiguous_physical_columns(tmp_path, kind, column, first, second):
    raw = _physical_row()
    if column in raw:
        raw[column] = first
    with pytest.raises(ValueError, match="Duplicate or blank physical column name in GHCNh"):
        _read_station_year(tmp_path, kind, [*raw, column], [[*raw.values(), second]])


@pytest.mark.parametrize("kind", ["psv", "parquet"])
def test_physical_empty_provenance_and_distinct_aliases(tmp_path, kind):
    raw = _physical_row()
    if kind == "parquet":
        raw["DATE"] = datetime(2018, 1, 1, tzinfo=timezone.utc)
    row, = _read_station_year(tmp_path, kind, list(raw), [list(raw.values())])
    assert row["raw_attributes"]["sustained_wind_speed"]["Measurement_Code"] == ""
    assert [row[v] for v in e1.VARIABLES] == [1000, 5, 3]
    raw["LONGITUDE"] = 145
    with pytest.raises(ValueError, match="Conflicting co-present GHCNh metadata aliases"):
        _read_station_year(tmp_path, kind, list(raw), [list(raw.values())])


@pytest.mark.parametrize("role,year,tail", [("train", 2018, False), ("train", 2021, True), ("eval", 2024, True)])
@pytest.mark.parametrize("delta", [-1, 1])
def test_exact_psv_width_including_annual_tail(tmp_path, role, year, tail, delta):
    raw = _physical_row(DATE=f"{year}-01-01T00:00:00Z")
    rows = [list(raw.values())]
    if tail:
        raw["DATE"] = f"{year}-12-31T22:00:00Z"
        rows.append(list(raw.values()))
    rows[-1] = rows[-1][:-1] if delta < 0 else [*rows[-1], ""]
    with pytest.raises(ValueError, match="Malformed GHCNh PSV row width"):
        _read_station_year(tmp_path, "psv", list(raw), rows, role=role, year=year, last=raw["DATE"])


@pytest.mark.parametrize("data", [b"", b"\n"])
def test_missing_psv_header(data):
    with pytest.raises(ValueError, match="Duplicate or blank physical column name in GHCNh PSV header"):
        list(runner._records(data, "station.psv"))


@pytest.mark.parametrize("field", [
    pa.array([[1]]), pa.array([b"x"]), pa.array([b"x"], pa.large_binary()), pa.array([b"x"], pa.binary(1)),
    pa.array([b"x"], pa.dictionary(pa.int32(), pa.binary())),
    *([pa.array([b"x"], pa.binary_view()),
       pa.DictionaryArray.from_arrays(pa.array([0], pa.int32()), pa.array([b"x"], pa.binary_view()))]
      if hasattr(pa, "binary_view") else []),
])
def test_nested_or_binary_parquet_column(tmp_path, field, monkeypatch):
    path = tmp_path / "station.parquet"
    try:
        pq.write_table(pa.table({"ancillary": field}), path)
    except pa.ArrowNotImplementedError:
        pq.write_table(pa.table({"ancillary": pa.array(["x"])}), path)
        real_parquet_file = pq.ParquetFile

        class _SchemaOverlayParquetFile:
            def __init__(self, source):
                self._pf = real_parquet_file(source)
                self.schema_arrow = pa.schema([pa.field("ancillary", field.type)])

            def iter_batches(self, *args, **kwargs):
                return self._pf.iter_batches(*args, **kwargs)

        monkeypatch.setattr(pq, "ParquetFile", _SchemaOverlayParquetFile)
    with pytest.raises(ValueError, match="Nested or binary GHCNh Parquet column"):
        list(runner._records(path.read_bytes(), path.name))


@pytest.mark.parametrize("line", [b'{"temperature":5,"temperature":40}', b'{"":1}', b'{" Station_ID":1}'])
def test_duplicate_or_blank_jsonl_key(line):
    with pytest.raises(ValueError, match="Duplicate or blank key in GHCNh JSONL record"):
        list(runner._records(b'{"temperature":5}\n' + line, "station.jsonl"))

