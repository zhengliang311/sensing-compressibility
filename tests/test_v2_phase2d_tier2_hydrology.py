"""Offline checks on synthetic daily panels and isolated, temporary custody artifacts."""

from dataclasses import replace
from functools import partial
from itertools import product
from unittest.mock import Mock, call
import errno
import json
import os
import stat

import numpy as np
import pytest

from sensingcompress.v2 import phase2d_tier2_hydrology_custody as cust
from sensingcompress.v2 import phase2d_tier2_hydrology_spec as spec
from sensingcompress.v2 import phase2d_tier2_hydrology_runner as run
from sensingcompress.v2 import phase2d_tier2_hydrology_harness as hydro
from scripts.v2 import verify_phase2d_tier2_hydrology as verify


_OLD_RELEASE = "phase2d_e1_australia_v1"


def _cust_ready(**changes):
    row = dict(release_id=cust.TIER2_RELEASE_ID, role="freeze", job_id="j1", host="local",
               attempt_id="f1", code_ref="ref", environment="env", inputs_ref="b"*64,
               started_at="2026-01-01T00:00:00Z", expires_at="2026-01-02T00:00:00Z",
               can_read_outcomes=False, allowed_panels=list(cust.PANELS), allow_conditional_panels=True)
    return dict(row, **changes)


def test_tier2_journal_recovery_and_chain(tmp_path):
    path = tmp_path / "release_journal.json"
    with pytest.raises(ValueError, match="namespace"):
        cust.Tier2ReleaseJournal(path, _OLD_RELEASE)
    ledger = cust.Tier2ReleaseJournal(path)
    for change in (dict(role="train"), dict(release_id=_OLD_RELEASE), dict(allowed_panels=[]),
                   dict(role="eval", can_read_outcomes=True), dict(can_read_outcomes=True)):
        with pytest.raises(ValueError):
            ledger.reserve_attempt(_cust_ready(**change), prior_journal_sha256=None)
    lock = tmp_path / "release_journal.json.lock"
    lock.touch()
    with pytest.raises(ValueError, match="Concurrent"):
        ledger.reserve_attempt(_cust_ready(), prior_journal_sha256=None)
    lock.unlink()
    first = ledger.reserve_attempt(_cust_ready(), prior_journal_sha256=None)
    with pytest.raises(ValueError, match="Stale"):
        ledger.reserve_attempt(_cust_ready(), prior_journal_sha256=None)
    end = "2026-01-01T02:00:00Z"
    failure = dict(status="failed", ended_at=end, failure_reason="technical",
                   affected_outcomes=["all panels"], prior_journal_sha256=first["journal_sha256"])
    with pytest.raises(ValueError, match="failure"):
        ledger.finalize_attempt("f1", exception_type="ValueError", **failure)
    failed = ledger.finalize_attempt("f1", exception_type="OSError", **failure)
    retry = _cust_ready(attempt_id="f2", recovery_of="f1", started_at=end, byte_identical_recovery=True)
    for change in (dict(inputs_ref="c"*64), dict(recovery_of="x"), dict(byte_identical_recovery=False)):
        with pytest.raises(ValueError):
            ledger.reserve_attempt(dict(retry, **change), prior_journal_sha256=failed["journal_sha256"])
    ready = ledger.reserve_attempt(retry, prior_journal_sha256=failed["journal_sha256"])
    assert ready["attempts"][0]["affected_outcomes"] == ["all panels"]
    ledger.finalize_attempt("f2", status="failed", ended_at=end, failure_reason="nontechnical",
                            affected_outcomes=["bad units"], prior_journal_sha256=ready["journal_sha256"])
    with pytest.raises(ValueError, match="OSError"):
        ledger.reserve_attempt(dict(retry, attempt_id="f3", recovery_of="f2"),
                               prior_journal_sha256=ledger.snapshot()["journal_sha256"])
    doc = json.loads(path.read_bytes())
    doc["transitions"][0]["fields"]["inputs_ref"] = "e"*64
    path.write_text(json.dumps(doc), encoding="utf-8")
    with pytest.raises(ValueError, match="chain"):
        ledger.snapshot()


def test_tier2_staging_permissions(tmp_path):
    stage = tmp_path / "role"
    stage.mkdir()
    (stage / "unexpected").touch()
    with pytest.raises(ValueError, match="Unexpected"):
        cust.verify_stage_isolation(stage, ["expected"], inputs_manifest=tmp_path/"in.json",
                                    require_strict_posix_isolation=False)
    with pytest.raises(ValueError, match="non-writable"):
        cust._readonly(stage / "unexpected")
    if os.name != "posix" or os.geteuid() == 0:
        with pytest.raises(ValueError, match="non-root"):
            cust.verify_stage_isolation(stage, ["unexpected"], inputs_manifest=tmp_path/"in.json")


def _cust_job(root, ledger, role, *, authority_id=cust.TIER2_RELEASE_ID, payload=None, **overrides):
    from scripts.v2 import verify_phase2d_tier2_hydrology as pins

    directory = root / role
    directory.mkdir(parents=True)
    inputs = directory / "inputs.json"
    digest = cust.write_json(inputs, payload or {"role": role})
    head = ledger.snapshot()["journal_sha256"]
    grant = dict(grant_version="phase2d_tier2_stage_grant_v1", release_id=cust.TIER2_RELEASE_ID,
                 allowed_role=role, status="authorized", offline=True, requeues_disabled=True,
                 authorized_host=cust.socket.gethostname(), authorized_job_id=role, authorized_inputs_ref=digest,
                 expected_prior_journal_sha256=head, issued_at="2020-01-01T00:00:00Z",
                 expires_at="2100-01-01T00:00:00Z", environment=cust.environment(), code_ref="fixture",
                 registry_sha256=cust.REGISTRY_SHA256, spec_sha256=pins.TIER2_SPEC_SHA256,
                 document_sha256=pins.TIER2_DOCUMENT_SHA256, stage3b_freeze_sha256=cust.STAGE3B_FREEZE_SHA256,
                 allowed_panels=sorted(set(cust.PANELS)-{cust.LAMAH}), allow_conditional_panels=False)
    grant.update(overrides)
    grant_path = directory / "stage_grant.json"
    authority_path = directory / "authority.json"
    anchor = cust.write_json(grant_path, grant)
    cust.write_json(authority_path, dict(authority_version="phase2d_tier2_custodian_authority_v1",
                                         release_id=authority_id,
                                         authorized_grants=dict(dict.fromkeys(cust.ROLES), **{role: anchor})))
    return cust.Tier2Dispatch(role, role, role, "fixture", cust.environment(), ledger.path, head,
                              inputs, digest, directory/"out", authority_path, grant_path, anchor)


def _cust_eval_job(root, ledger, committed, payload, **receipt_changes):
    root.mkdir(parents=True, exist_ok=True)
    panels = payload["panels"]
    snapshots = payload.setdefault("snapshot_utc_by_provider",
                                   {spec.PANELS[p]["provider"]: "2025-01-01T00:00:00Z" for p in panels})
    links = {k: committed[k] for k in cust.FREEZE_LINKS[:-1]}
    links["tier2_freeze_authorization_review_sha256"] = "d"*64
    cohort = dict(allowed_panels=sorted(panels), allow_conditional_panels=spec.LAMAH in panels)
    receipt = dict(links, **cohort, receipt_version="phase2d_tier2_custodian_acquisition_v1",
                   release_id=cust.TIER2_RELEASE_ID, synthetic=False, snapshot_utc_by_provider=snapshots,
                   freeze_committed_at=committed["freeze_committed_at"],
                   authorization_issued_at="2025-01-01T00:00:01Z",
                   first_custodian_eval_access_at="2025-01-01T00:00:02Z",
                   acquisition_completed_at="2025-01-01T00:00:03Z",
                   staged_inputs_manifest_sha256=cust.canonical_sha256(payload),
                   broad_inventory_discovery_performed=False, replacement_stations_added=0,
                   panels={p: dict(roster_sha256=cust.canonical_sha256(entry["station_ids"]),
                                   dates=spec.PANELS[p]["eval"], transfer_failure_count=0,
                                   observations_sha256=entry["sha256"]["observations.jsonl"],
                                   genuine_absence_fraction=0.0) for p, entry in panels.items()})
    receipt.update(receipt_changes)
    path = root / "custodian_acquisition_receipt.json"
    links.update(custodian_acquisition_receipt_sha256=cust.write_json(path, receipt),
                 authorization_issued_at=receipt["authorization_issued_at"],
                 first_custodian_eval_access_at=receipt["first_custodian_eval_access_at"])
    job = _cust_job(root, ledger, "eval", payload=payload, issued_at="2025-01-01T00:00:04Z", **links, **cohort)
    att = root / "pre_score_attestation.json"
    cust.write_json(att, dict(links, release_id=cust.TIER2_RELEASE_ID, eval_attempt_id="eval",
                              forecasts_frozen=True, outcomes_sealed_at_freeze=True,
                              attested_at="2025-01-01T00:00:05Z"))
    return job, dict(acquisition_receipt_json=path, attestation_json=att)


@pytest.fixture
def custodian_freeze(tmp_path, monkeypatch):
    # Simulate only the deployment host and its committed checkout. Exercise real grants and file bytes.
    monkeypatch.setattr(cust.subprocess, "check_output",
                        lambda args, **kw: "fixture" if args[1] == "rev-parse" else b"")
    if os.name != "posix" or os.geteuid() == 0:
        monkeypatch.setattr(cust, "_nonroot", lambda: None)
        monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)
    ledger = cust.Tier2ReleaseJournal(tmp_path / "release_journal.json")
    stage = tmp_path / "stage"
    for i, change in enumerate((dict(authority_id=_OLD_RELEASE), dict(release_id=_OLD_RELEASE),
                                dict(expires_at="2021-01-01T00:00:00Z"), dict(allowed_role="eval"),
                                dict(authorized_inputs_ref="0"*64), dict(requeues_disabled=False))):
        bad = _cust_job(tmp_path/str(i), ledger, "freeze", **change)
        with pytest.raises(ValueError):
            bad.verify("freeze", stage_dir=stage)
    job = _cust_job(tmp_path, ledger, "freeze")
    with pytest.raises(ValueError, match="sealed"):
        replace(job, custodian_authority_json=None).verify("freeze", stage_dir=stage)
    commitments, grant, evidence = job.verify("freeze", stage_dir=stage)
    with monkeypatch.context() as patch:
        patch.setattr(cust, "_now", lambda: "2025-01-01T00:00:00Z")
        job.reserve(ledger, grant=grant, evidence=evidence)
        job.out_dir.mkdir()
        iso = cust.write_json(job.out_dir / "physical_isolation_receipt.json", {"synthetic": True})
        frozen = dict(release_id=cust.TIER2_RELEASE_ID, commitments=commitments,
                      panels={}, excluded={cust.LAMAH: "excluded_unresolved_exposure"})
        with pytest.raises(ValueError, match="panel"):
            job.commit_freeze(ledger, frozen, iso)
        frozen["panels"] = {p: {"station_ids": ["001"]} for p in grant["allowed_panels"]}
        result = job.commit_freeze(ledger, frozen, iso)
    payload = {"panels": {p: dict(row, sha256={"observations.jsonl": "a"*64})
                          for p, row in frozen["panels"].items()}}
    return ledger, stage, job.out_dir/"freeze_manifest.json", result, payload


def test_custodian_receipt_before_discovery(tmp_path, custodian_freeze):
    ledger, stage, manifest, committed, payload = custodian_freeze
    # Issue a distinct authorized grant for each bad receipt so a stale digest cannot mask the error.
    cases = [
        (dict(first_custodian_eval_access_at="2025-01-01T00:00:01Z"), "chronology"),
        (dict(first_custodian_eval_access_at="2025-01-01T00:00:00Z"), "chronology"),
        (dict(authorization_issued_at="2024-12-31T23:59:59Z"), "chronology"),
        (dict(acquisition_completed_at="2025-01-01T00:00:05Z"), "chronology"),
        (dict(broad_inventory_discovery_performed=True), "broad_inventory_discovery_performed"),
        (dict(replacement_stations_added=1), "replacement_stations_added"),
        (dict(staged_inputs_manifest_sha256="0"*64), "staged_inputs_manifest_sha256"),
        (dict(synthetic=True), "synthetic"),
        (dict(snapshot_utc_by_provider={"usgs": "2025-01-01T00:00:00Z"}), "snapshot"),
    ]
    _, files = _cust_eval_job(tmp_path, ledger, committed, payload)
    receipt = json.loads(files["acquisition_receipt_json"].read_bytes())
    snapshots = receipt["snapshot_utc_by_provider"]
    for provider in snapshots:
        future = dict(snapshots, **{provider: "2025-01-01T00:00:04Z"})
        cases.append((dict(snapshot_utc_by_provider=future), "snapshot_utc"))
    panels = receipt["panels"]
    for key, value in (("roster_sha256", "0"*64), ("dates", []), ("transfer_failure_count", 1),
                       ("snapshot_utc", "2025-01-01T00:00:02Z"),
                       ("genuine_absence_fraction", .21), ("observations_sha256", "")):
        cases.append(({"panels": dict(panels, **{US: dict(panels[US], **{key: value})})}, key))
    for i, (change, reason) in enumerate(cases):
        bad, metadata = _cust_eval_job(tmp_path/f"receipt{i}", ledger, committed, payload, **change)
        metadata.update(freeze_manifest=manifest)
        commitments, grant, _ = bad.verify("eval", stage_dir=stage, **metadata)
        with pytest.raises(ValueError, match=reason):
            bad.verify_frozen(ledger, commitments, grant, **metadata)
    assert not stage.exists() and len(ledger.snapshot()["attempts"]) == 1


def test_tier2_dispatch(tmp_path, custodian_freeze):
    ledger, stage, manifest, committed, payload = custodian_freeze
    ev, files = _cust_eval_job(tmp_path, ledger, committed, payload)
    files.update(freeze_manifest=manifest)
    for misplaced in (None, stage/"receipt.json", ev.out_dir/"receipt.json", cust.ROOT/"receipt.json"):
        with pytest.raises(ValueError, match="acquisition receipt|outside"):
            ev.verify("eval", stage_dir=stage, **dict(files, acquisition_receipt_json=misplaced))
    commitments, grant, evidence = ev.verify("eval", stage_dir=stage, **files)
    for key in cust.FREEZE_LINKS:
        with pytest.raises(ValueError, match=key):
            ev.verify_frozen(ledger, commitments, dict(grant, **{key: "0"*64}), **files)
    with pytest.raises(ValueError, match="archive bytes"):
        ev.verify_frozen(ledger, commitments, dict(grant, custodian_acquisition_receipt_sha256="0"*64), **files)
    loaded, history, acquired = ev.verify_frozen(ledger, commitments, grant, **files)
    assert loaded == json.loads(manifest.read_bytes()) and not stage.exists()
    assert acquired["staged_inputs_manifest_sha256"] == ev.inputs_ref
    snapshots = acquired["snapshot_utc_by_provider"]
    assert history["snapshot_utc_by_provider"] == snapshots
    late = dict(snapshots, usgs="2025-01-01T00:00:04Z")
    with pytest.raises(ValueError, match="snapshot_utc"):
        ev.reserve(ledger, grant=grant, evidence=evidence, **dict(history, snapshot_utc_by_provider=late))
    att = history["pre_score_attestation"]
    for change in (dict(release_id=_OLD_RELEASE), dict(forecasts_frozen=False),
                   dict(tier2_freeze_authorization_review_sha256="0"*64), dict(attested_at=grant["expires_at"]),
                   dict(custodian_acquisition_receipt_sha256="0"*64), dict(attested_at=history["acquisition_completed_at"]),
                   dict(authorization_issued_at="2025-01-01T00:00:00Z"), dict(first_custodian_eval_access_at="x")):
        with pytest.raises(ValueError):
            ev.reserve(ledger, grant=grant, evidence=evidence,
                       **dict(history, pre_score_attestation=dict(att, **change)))
    for change in (dict(first_custodian_eval_access_at=history["authorization_issued_at"]),
                   dict(authorization_issued_at="2024-12-31T23:59:59Z"),
                   dict(acquisition_completed_at=att["attested_at"])):
        invalid = dict(history, **change, pre_score_attestation=dict(att, **change))
        with pytest.raises(ValueError, match="chronology"):
            ev.reserve(ledger, grant=grant, evidence=evidence, **invalid)
    ready = ev.reserve(ledger, grant=grant, evidence=evidence, **history)
    assert all(ready["attempts"][-1][k] == att[k] == grant[k] for k in cust.EVAL_LINKS)
    with pytest.raises(ValueError, match="score_start"):
        ev.finish(ledger, evaluation_sha256="1"*64)
    started = ev.score_start(ledger)
    assert cust.Tier2ReleaseJournal(ledger.path).snapshot()["attempts"][-1]["score_start"] == started
    digest = cust.canonical_sha256({"synthetic": True})
    final = ev.finish(ledger, evaluation_sha256=digest)
    assert [a["status"] for a in final["attempts"]] == ["completed", "completed"]
    assert [e["event"] for e in json.loads(ledger.path.read_bytes())["transitions"]] == [
        "ready", "completed", "ready", "score_start", "completed"]


def test_python310_runner_uses_streaming_digest(tmp_path):
    import ast
    from hashlib import sha256
    from sensingcompress.v2.receipts import digest

    modules = [*spec.ROOT.glob("sensingcompress/v2/phase2d_tier2_hydrology_*.py"),
               *spec.ROOT.glob("scripts/v2/*phase2d_tier2_hydrology*.py"), spec.ROOT / "tests" / os.path.basename(__file__)]
    for path in modules:
        ast.parse(path.read_text(encoding="utf-8"), filename=str(path), feature_version=(3, 10))
    member = tmp_path / "multi_chunk"
    data = b"x" * (1024**2 + 1)
    member.write_bytes(data)
    assert run._digest is digest and run._digest(member) == sha256(data).hexdigest()


def test_freeze_rejects_new_stage3b_bytes_even_with_matching_manifest(tmp_path, monkeypatch):
    assert run.STAGE3B_ARCHIVE_SHA256 == verify.STAGE3B_ARCHIVE_SHA256 == spec.SPEC["stage3b_archive_sha256"]
    assert run.STAGE3B_ARCHIVE_SHA256 == "26388a28c938c82a4a6ffb9af866bcf02bfd8e45a8485b7de642dffb89f2ade2"
    stage = tmp_path / "dev"
    stage.mkdir()
    suite = stage / "stage3b.json"
    suite.write_text(json.dumps({"synthetic": True}, indent=2), encoding="utf-8")
    source = dict(stage3b_archive_sha256=run._digest(suite))
    journal = cust.Tier2ReleaseJournal(tmp_path / "journal.json")
    job = _cust_job(tmp_path, journal, "freeze", payload=source)
    monkeypatch.setattr(cust.subprocess, "check_output", lambda args, **kw: "fixture" if args[1] == "rev-parse" else b"")
    monkeypatch.setattr(cust, "_nonroot", lambda: None)
    monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)
    monkeypatch.setattr(run, "_stage", lambda *args: (source, {}, None))
    with pytest.raises(ValueError, match="Stage 3B archive changed"):
        run.run_freeze_stage(job, stage_dir=stage)
    assert journal.snapshot()["attempts"][-1]["status"] == "failed"


def _null_usgs_row(pid, i):
    # Only HUC-05 swaps the two dates. Panel-wide QC counts stay identical.
    approved = (i == 0) != (pid == spec.USGS[1])
    return _us(None, station_id="1000", date=f"2023-01-0{i+1}",
               status="Approved" if approved else "Provisional",
               qualifiers=["ICE"] if approved else [], revision="v1" if approved else "v2")


@pytest.fixture
def artificial_stages(tmp_path, monkeypatch, request):
    """Exercise the actual stage I/O with fixture-only DEV receipts and coefficients."""
    from scripts.v2 import run_phase2d_tier2_hydrology_runner as cli

    # Exercise native isolation whenever the process can enforce read-only stage permissions.
    monkeypatch.setattr(cust.subprocess, "check_output", lambda args, **kw: "fixture" if args[1] == "rev-parse" else b"")
    native = os.name == "posix" and os.geteuid() != 0
    if not native:
        monkeypatch.setattr(cust, "_nonroot", lambda: None)
        monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)

    def seal_stage(stage):
        if native:
            for path in [*stage.rglob("*"), stage]:
                if path.is_dir():
                    path.chmod(0o555)
                    request.addfinalizer(partial(path.chmod, 0o755))
                else:
                    path.chmod(0o444)

    journal = cust.Tier2ReleaseJournal(tmp_path / "release_journal.json")
    dev = tmp_path / "train_stage"
    dev.mkdir()
    adapter = verify._synthetic_adapter()
    monkeypatch.setattr(run.FrozenStage3BAdapter, "from_frozen_suite", lambda obj: adapter)
    monkeypatch.setattr(run, "STAGE3B_FREEZE_SHA256", adapter.source_freeze_sha256)
    bundle = cust.write_json(dev / "stage3b.json", {"synthetic": True})
    monkeypatch.setattr(run, "STAGE3B_ARCHIVE_SHA256", bundle)
    payload = dict(role="freeze", release_id=spec.TIER2_RELEASE_ID, panels={}, stage3b_archive_sha256=bundle)
    for pid, p in spec.PANELS.items():
        if pid == spec.LAMAH:
            continue
        tr = verify._synthetic_panel(pid)
        folder = dev / pid
        folder.mkdir()
        fields = dict(site_ids=tr.site_ids, coords=tr.coords, domain="hydrology",
                      unit="m^3/s", nonnegative=True, metadata_json=json.dumps({"is_dag": p["routed"]}))
        for name, graph in (("W_phys_directed", tr.W_phys_directed), ("W_phys_sym", tr.W_phys)):
            for part in ("data", "indices", "indptr", "shape"):
                fields[name+"_"+part] = getattr(graph, part)
        np.savez(folder / "meta.npz", **fields)
        dates = np.array(spec.calendar(pid, "freeze"), dtype="datetime64[ns]").view(np.int64)
        np.savez(folder / "train.npz", Y_train_raw=tr.y, dates_train_ns=dates, mask_train=tr.mask)
        entry = dict(station_ids=tr.site_ids.tolist(), product_version=p["product_version"],
                     dates=p["dev_train"], sha256={n: run._digest(folder / n) for n in ("train.npz", "meta.npz")})
        if pid == US:
            mapping = dict(reversed(list(zip(entry["station_ids"], tr.metadata["huc2"]))))
            # The leading key in the DEV roster sorts last in the canonical crosswalk.
            mapping["USGS-9999"] = mapping.pop(entry["station_ids"][0])
            payload["alias_pairs"] = [["9999", entry["station_ids"][0]]]
            entry.update(huc2_by_station=mapping, huc2_crosswalk_sha256=cust.canonical_sha256(mapping))
        payload["panels"][pid] = entry
    entries = payload["panels"]
    anchors = {k: v["sha256"] for k, v in entries.items()}
    monkeypatch.setattr(spec, "dev_commitments", lambda root: dict(anchors, **{spec.LAMAH: {}}))

    def invoke(job, stage, **extra):
        args = []
        for name, value in dict(vars(job), stage_dir=stage, **extra).items():
            if value is not None or name == "prior_journal_sha256":
                args.extend(["--"+name.replace("_", "-"), "none" if value is None else str(value)])
        return cli.main(args)

    job = _cust_job(tmp_path, journal, "freeze", payload=payload)
    seal_stage(dev)
    with monkeypatch.context() as patch:
        patch.setattr(cust, "_now", lambda: "2025-01-01T00:00:00Z")
        committed = invoke(job, dev)
    assert committed["all_frozen_parents_present"] and not journal.snapshot()["attempts"][0]["can_read_outcomes"]
    frozen = job.out_dir / "freeze_manifest.json"
    record = json.loads(frozen.read_bytes())
    assert record["excluded"] == {spec.LAMAH: "excluded_unresolved_exposure"}
    assert all(len(p["level1"]["predictions"]) == 36 for p in record["panels"].values())

    evaluation = tmp_path / "evaluation_stage"
    future = dict(role="eval", release_id=spec.TIER2_RELEASE_ID, panels={})
    for pid, entry in entries.items():
        folder = evaluation / pid
        folder.mkdir(parents=True)
        path = folder / "observations.jsonl"
        ids = entry["station_ids"]
        with path.open("w", encoding="utf-8") as stream:
            for i, day in enumerate(spec.calendar(pid)):
                row = (dict(unit="L/s", grandeur_hydro_elab="QmnJ", qualification_obs_elab="Bonne",
                            value=10000 + (i % 4)*1000) if pid == FR else _us(400 + i%20))
                for station in ids:
                    record = dict(row, station_id=station, date=day)
                    if (pid in spec.USGS and i < 2 and station == "1000"
                            and getattr(request, "param", None) == "swapped_null_qc"):
                        record = _null_usgs_row(pid, i)
                    if pid == spec.USGS[1] and i == 0 and station == ids[0]:
                        if getattr(request, "param", None) == "nested_conflict":
                            record["value"] = 1000
                        if getattr(request, "param", None) == "duplicate_field":
                            stream.write(json.dumps(record)[:-1] + ', "value": 400}\n')
                            continue
                    stream.write(json.dumps(record)+"\n")
        future["panels"][pid] = dict(station_ids=ids, dates=spec.PANELS[pid]["eval"],
                                     product_version=entry["product_version"], site_status=dict.fromkeys(ids, "ok"),
                                     sha256={"observations.jsonl": run._digest(path)})
    ev, files = _cust_eval_job(tmp_path, journal, committed, future)
    seal_stage(evaluation)
    monkeypatch.setattr(run.a, "_prefix", lambda *x: pytest.fail("Refit after freeze"))
    monkeypatch.setattr(run.FrozenStage3BAdapter, "fit", lambda *x: pytest.fail("Scaling refit"))
    return invoke, ev, evaluation, dict(files, freeze_manifest=frozen), journal


@pytest.mark.skipif(os.name != "posix" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="requires non-root POSIX")
def test_native_posix_freeze_and_eval_isolation(artificial_stages):
    invoke, ev, evaluation, files, journal = artificial_stages
    assert invoke(ev, evaluation, **files)["status"] == "completed"
    freeze_dir = files["freeze_manifest"].parent
    isolation = json.loads((freeze_dir / "physical_isolation_receipt.json").read_bytes())
    result = json.loads((ev.out_dir / "evaluation.json").read_bytes())
    assert result["custodian_acquisition_receipt_sha256"] == run._digest(files["acquisition_receipt_json"])
    for role, receipt in (("freeze", isolation), ("eval", result["isolation"])):
        assert receipt["role"] == role and receipt["strict_posix_isolation"] is True
        assert receipt["euid"] == os.geteuid() != 0
    assert [a["status"] for a in journal.snapshot()["attempts"]] == ["completed", "completed"]


def test_external_stages_with_artificial_archive(artificial_stages):
    invoke, ev, evaluation, files, journal = artificial_stages
    frozen = files["freeze_manifest"]
    panels = json.loads(frozen.read_bytes())["panels"]
    us = run._restore_arrays(frozen.parent, US, panels[US])
    assert us["basin_groups"] == verify._synthetic_panel(US).metadata["huc2"]
    for r, row in enumerate(us["rotations"]):
        expected = np.random.default_rng(20261223 + r).permutation(row["pool"])[:row["scaling_grid"]["max_budget_cap"]]
        np.testing.assert_array_equal(row["orders"]["random"], expected)
    with pytest.raises(SystemExit):
        invoke(ev, evaluation, freeze_manifest=frozen, attestation_json=files["attestation_json"])
    result = invoke(ev, evaluation, **files)
    assert result["status"] == "completed"
    output = ev.out_dir / "evaluation.json"
    assert run._digest(output) == journal.snapshot()["attempts"][-1]["evaluation_sha256"]
    scores = json.loads(output.read_bytes())
    assert scores["level1"]["nominal"] == 72 and scores["level1"]["conditional_secondary"] == {}
    assert scores["directed_mechanism"]["panels"][FR] == hydro.NO_ROUTING
    primary = scores["directed_mechanism"]
    for key in hydro._endpoint_fields():
        assert primary[key] == primary["panels"][US][key]
    assert primary["causal_propagation"] == "not_identified"
    assert scores["usgs_nested_overlap"]["consistency_verified"] is True
    assert scores["usgs_nested_overlap"]["unique_gauge_dates"] == 731 * len(us["station_ids"])
    assert all(len(x) == 3 for x in scores["g3"]["panels"].values())
    assert scores["g3"]["panels"][US][0]["action_vector_comparison"] == us["g3"][0]["action_vector_comparison"]
    assert scores["custodian_acquisition_receipt_sha256"] == run._digest(files["acquisition_receipt_json"])
    assert not (ev.out_dir / "evaluation.json.tmp").exists()


@pytest.mark.parametrize("artificial_stages, message", [
    ("nested_conflict", "USGS nested panel consistency violation"),
    ("swapped_null_qc", "returned_qc_id differs for 1000"),
    ("duplicate_field", "Duplicate JSON field name: value"),
], indirect=["artificial_stages"])
def test_abort_inconsistent_observations_before_score_start(artificial_stages, message, monkeypatch):
    invoke, ev, stage, files, journal = artificial_stages
    monkeypatch.setattr(cust.Tier2Dispatch, "score_start", lambda *a: pytest.fail("Premature scoring marker"))
    monkeypatch.setattr(run, "_score", lambda *a: pytest.fail("Invalid observations reached scoring"))
    with pytest.raises(ValueError, match=message):
        invoke(ev, stage, **files)
    last = journal.snapshot()["attempts"][-1]
    assert last["status"] == "failed" and "score_start" not in last
    assert not (ev.out_dir / "evaluation.json.tmp").exists()


def test_eval_stage_matches_receipt_to_snapshot_and_observation_bytes(tmp_path, monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(cust, "_nonroot", lambda: None)
    monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)
    stamp = "2025-01-01T00:00:00Z"
    stage = tmp_path / "observations"
    (stage / US).mkdir(parents=True)
    path = stage / US / "observations.jsonl"
    path.write_bytes(run.sc._canonical_json(_us(10)) + b"\n")
    entry = dict(station_ids=["0001"], dates=spec.PANELS[US]["eval"], product_version=spec.PANELS[US]["product_version"],
                 site_status={"0001": "ok"}, sha256={"observations.jsonl": run._digest(path)})
    manifest = dict(role="eval", release_id=spec.TIER2_RELEASE_ID, snapshot_utc_by_provider={"usgs": stamp},
                    panels={US: entry})
    inputs = tmp_path / "inputs.json"
    job = SimpleNamespace(role="eval", inputs_manifest=inputs, inputs_ref=cust.write_json(inputs, manifest))
    grant = dict(allowed_panels=[US], allow_conditional_panels=False)
    acquired = dict(dates=entry["dates"], observations_sha256=run._digest(path),
                    transfer_failure_count=0, genuine_absence_fraction=0.)
    receipt = dict(panels={US: acquired}, snapshot_utc_by_provider={"usgs": stamp})
    with pytest.raises(ValueError, match="snapshot_utc_by_provider"):
        run._stage(job, stage, grant, manifest, dict(receipt, snapshot_utc_by_provider={"usgs": "2025-02-01T00:00:00Z"}))
    for key, value in (("observations_sha256", "a"*64), ("genuine_absence_fraction", .1)):
        changed = dict(receipt, panels={US: dict(acquired, **{key: value})})
        with pytest.raises(ValueError, match=key):
            run._stage(job, stage, grant, manifest, changed)
    path.write_bytes(run.sc._canonical_json(_us(30)) + b"\n")
    with pytest.raises(ValueError, match="transfer_failure"):
        run._stage(job, stage, grant, manifest, receipt)


@pytest.mark.parametrize("at_commit", [False, True])
def test_expired_grant_never_publishes_evaluation(artificial_stages, monkeypatch, at_commit):
    invoke, ev, evaluation, files, journal = artificial_stages
    final = ev.out_dir / "evaluation.json"
    pending = ev.out_dir / "evaluation.json.tmp"

    class Expired(run.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2101, 1, 1, tzinfo=tz)

    def scored(*args):
        if not at_commit:
            monkeypatch.setattr(run, "datetime", Expired)
        monkeypatch.setattr(cust, "_now", lambda: "2101-01-01T00:00:00Z")
        return {}

    finish = cust.Tier2Dispatch.finish

    def committing(job, ledger, **fields):
        assert at_commit and not final.exists() and pending.exists()
        assert not pending.stat().st_mode & 0o222
        return finish(job, ledger, **fields)

    monkeypatch.setattr(cust.Tier2Dispatch, "finish", committing)
    monkeypatch.setattr(run, "_score", scored)
    message = "Grant expired before completion" if at_commit else "Stage grant expired before evaluation publication"
    with pytest.raises(ValueError, match=message):
        invoke(ev, evaluation, **files)
    last = journal.snapshot()["attempts"][-1]
    assert last["status"] == "failed" and "score_start" in last and "evaluation_sha256" not in last
    assert not final.exists() and not pending.exists()
    with pytest.raises(ValueError, match="completed evaluation"):
        cust.publish_committed_evaluation(ev.out_dir, journal.path)


def test_recover_completed_evaluation_after_publication_failure(artificial_stages, monkeypatch):
    invoke, ev, evaluation, files, journal = artificial_stages
    final = ev.out_dir / "evaluation.json"
    pending = ev.out_dir / "evaluation.json.tmp"
    original_replace, original_fsync = os.replace, os.fsync
    score, calls = run._score, []

    def score_once(*args):
        calls.append(1)
        return score(*args)

    def fail_publication(src, dst):
        if dst == final:
            raise OSError("evaluation publication failed")
        original_replace(src, dst)

    def sync_file_only(fd):
        if stat.S_ISDIR(os.fstat(fd).st_mode):
            raise OSError(errno.EINVAL, "directory sync unsupported")
        original_fsync(fd)

    with monkeypatch.context() as patch:
        patch.setattr(run, "_score", score_once)
        patch.setattr(os, "replace", fail_publication)
        patch.setattr(os, "fsync", sync_file_only)
        with pytest.raises(OSError, match="evaluation publication failed"):
            invoke(ev, evaluation, **files)
    state = journal.snapshot()
    last = state["attempts"][-1]
    assert last["role"] == "eval" and last["status"] == "completed"
    assert not final.exists() and pending.exists() and not pending.stat().st_mode & 0o222
    assert run._digest(pending) == last["evaluation_sha256"]
    monkeypatch.setattr(run, "_score", lambda *args: pytest.fail("Committed evaluation was rescored"))
    wrong_dir = ev.out_dir / "mismatched"
    wrong_dir.mkdir()
    cust.write_json(wrong_dir / pending.name, {})
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        cust.publish_committed_evaluation(wrong_dir, journal.path)
    os.replace(wrong_dir / pending.name, wrong_dir / final.name)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        cust.publish_committed_evaluation(wrong_dir, journal.path)
    monkeypatch.setattr(os, "fsync", sync_file_only)
    cust.publish_committed_evaluation(ev.out_dir, journal.path)
    assert calls == [1] and not pending.exists() and not final.stat().st_mode & 0o222
    assert run._digest(final) == last["evaluation_sha256"] and journal.snapshot() == state


US, FR = spec.PRIMARY


@pytest.mark.parametrize("number", [errno.EINVAL, errno.EBADF, errno.EROFS, errno.EOPNOTSUPP,
                                    getattr(errno, "ENOTSUP", errno.EOPNOTSUPP),
                                    errno.EIO, errno.ENOSPC, errno.EINTR, None])
def test_directory_sync_error_handling(tmp_path, monkeypatch, number):
    posix = Mock()
    posix.name = "posix"
    posix.fsync.side_effect = OSError(number, "directory sync") if number else OSError("unknown error")
    monkeypatch.setattr(cust, "os", posix)
    if number in {errno.EIO, errno.ENOSPC, errno.EINTR, None}:
        with pytest.raises(OSError) as error:
            cust._sync_directory(tmp_path)
        assert error.value.errno == number
    else:
        cust._sync_directory(tmp_path)
    posix.open.assert_called_once_with(tmp_path, posix.O_RDONLY)
    posix.fsync.assert_called_once_with(posix.open.return_value)
    posix.close.assert_called_once_with(posix.open.return_value)


@pytest.mark.parametrize("lock_error", [False, True])
def test_score_start_directory_sync_failure_stops_scoring(artificial_stages, monkeypatch, lock_error):
    invoke, job, stage, files, journal = artificial_stages
    lock = journal.path.with_name(journal.path.name + ".lock")
    score = Mock(side_effect=AssertionError("Scored despite failed journal sync"))
    sync = cust._sync_directory

    def fail_start(directory):
        if directory == journal.path.parent and journal._load()[-1]["event"] == "score_start":
            if lock_error:
                patch.setattr(cust.Path, "unlink", Mock(side_effect=OSError("cleanup failed")))
            raise OSError(errno.EIO, "io error")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(run, "_score", score)
        patch.setattr(cust, "_sync_directory", fail_start)
        with pytest.raises(OSError, match="io error") as error:
            invoke(job, stage, **files)
    assert error.value.errno == errno.EIO and lock.exists() == lock_error
    score.assert_not_called()
    row = journal.snapshot()["attempts"][-1]
    assert "score_start" in row and row["status"] == ("ready" if lock_error else "failed")
    assert not list(job.out_dir.glob("evaluation.json*"))


@pytest.mark.parametrize("point, number", [
    ("completed", errno.EIO), ("publication", errno.EIO), ("publication", errno.EINTR),
])
def test_committed_directory_sync_failure_requires_publication_recovery(
        artificial_stages, monkeypatch, point, number):
    invoke, job, stage, files, journal = artificial_stages
    pending, final = (job.out_dir / name for name in ("evaluation.json.tmp", "evaluation.json"))
    score = Mock(return_value={key: {"passed": False} for key in ("level1", "directed_mechanism", "g3")})
    monkeypatch.setattr(run, "_score", score)
    monkeypatch.setattr(cust.Tier2Dispatch, "failed", lambda *args: pytest.fail("Committed evaluation failed"))
    sync = Mock(wraps=cust._sync_directory)

    def fail_sync(directory):
        if ((point == "completed" and directory == journal.path.parent
             and journal._load()[-1]["event"] == "completed")
                or (point == "publication" and directory == final.parent)):
            raise OSError(number, "io error" if number == errno.EIO else "interrupted")
        sync(directory)

    with monkeypatch.context() as patch:
        patch.setattr(cust, "_sync_directory", fail_sync)
        with pytest.raises(OSError) as error:
            invoke(job, stage, **files)
    assert error.value.errno == number
    before = journal.path.read_bytes()
    row = journal.snapshot()["attempts"][-1]
    assert row["status"] == "completed" and "score_start" in row
    result = pending if point == "completed" else final
    assert final.exists() == (point == "publication") and pending.exists() == (point == "completed")
    assert stat.S_IMODE(result.stat().st_mode) == 0o444 and run._digest(result) == row["evaluation_sha256"]
    score.assert_called_once()
    sync.reset_mock()
    monkeypatch.setattr(cust, "_sync_directory", sync)
    assert cust.publish_committed_evaluation(job.out_dir, journal.path) == final
    assert sync.call_args_list == [call(journal.path.parent), call(final.parent)]
    assert not pending.exists() and stat.S_IMODE(final.stat().st_mode) == 0o444
    assert run._digest(final) == row["evaluation_sha256"] and journal.path.read_bytes() == before
    score.assert_called_once()


@pytest.mark.parametrize("lock_error", [False, True])
def test_precommit_cleanup_preserves_primary_error(tmp_path, monkeypatch, lock_error):
    journal = cust.Tier2ReleaseJournal(tmp_path / "release_journal.json")
    journal.reserve_attempt(_cust_ready(), prior_journal_sha256=None)
    lock = tmp_path / "release_journal.json.lock"
    before = journal.path.read_bytes()
    unlink = cust.Path.unlink

    def faulty_cleanup(path, *args, **kwargs):
        if path.suffix == ".tmp" or (lock_error and path == lock):
            raise OSError("cleanup fault")
        unlink(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(cust.Path, "unlink", faulty_cleanup)
        with pytest.raises(ValueError, match="Stale prior"):
            journal.reserve_attempt(_cust_ready(), prior_journal_sha256=None)
    assert lock.exists() == lock_error and journal.path.read_bytes() == before
    if lock_error:
        with pytest.raises(ValueError, match="terminal journal"):
            cust.clear_stale_journal_lock(journal.path)
        journal.path.write_bytes(before.replace(b'"role":"freeze"', b'"role":"other"'))
        with pytest.raises(ValueError, match="chain"):
            cust.clear_stale_journal_lock(journal.path)
        assert lock.exists()


def _fail_terminal_unlink(patch, journal, suffix):
    target = journal.path.with_name(journal.path.name + suffix)
    unlink, calls = cust.Path.unlink, []

    def cleanup(path, *args, **kwargs):
        if path == target and journal.snapshot()["attempts"][-1]["status"] == "completed":
            calls.append(path)
            raise OSError("post-replacement cleanup")
        unlink(path, *args, **kwargs)

    patch.setattr(cust.Path, "unlink", cleanup)
    return calls


@pytest.mark.parametrize("mixed", [False, True])
def test_joint_freeze_withheld_or_durably_completed(tmp_path, monkeypatch, mixed):
    journal = cust.Tier2ReleaseJournal(tmp_path / "release_journal.json")
    stage = tmp_path / "train"
    stage.mkdir()
    digest = cust.write_json(stage / "stage3b.json", {"synthetic": True})
    entries = {pid: {"station_ids": ["0001"]} for pid in spec.PANELS if pid != spec.LAMAH}
    source = dict(panels=entries, stage3b_archive_sha256=digest)
    job = _cust_job(tmp_path, journal, "freeze", payload=source)
    monkeypatch.setattr(cust.subprocess, "check_output", lambda args, **kw: "fixture" if args[1] == "rev-parse" else b"")
    monkeypatch.setattr(cust, "_nonroot", lambda: None)
    monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)
    monkeypatch.setattr(run, "STAGE3B_ARCHIVE_SHA256", digest)
    monkeypatch.setattr(run.FrozenStage3BAdapter, "from_frozen_suite", lambda obj: None)
    monkeypatch.setattr(run, "_stage", lambda *args: (source, {}, None))
    monkeypatch.setattr(run, "_training_input", lambda *args, **kwargs: None)
    status = "ready" if mixed else hydro.NO_MIXING
    monkeypatch.setattr(run, "_freeze_panel", lambda *args: dict(directed=dict(status=status)))
    if not mixed:
        with pytest.raises(ValueError, match="R1 rewiring"):
            run.run_freeze_stage(job, stage_dir=stage)
        assert journal.snapshot()["attempts"][-1]["status"] == "failed"
        assert not (job.out_dir / "freeze_manifest.json").exists()
        before = journal.path.read_bytes()
        lock = tmp_path / "release_journal.json.lock"
        lock.touch()
        cust.clear_stale_journal_lock(journal.path)
        assert not lock.exists() and journal.path.read_bytes() == before
        return
    with monkeypatch.context() as patch:
        calls = _fail_terminal_unlink(patch, journal, ".lock")
        patch.setattr(cust.Tier2Dispatch, "failed", lambda *args: pytest.fail("Committed freeze failed"))
        with pytest.raises(OSError, match="post-replacement cleanup"):
            run.run_freeze_stage(job, stage_dir=stage)
    state = journal.snapshot()
    assert len(calls) == 1 and state["attempts"][-1]["status"] == "completed"
    for name in ("freeze_manifest", "freeze_receipt"):
        path = job.out_dir / (name + ".json")
        assert run._digest(path) == state["freeze"][name + "_sha256"]
        assert stat.S_IMODE(path.stat().st_mode) == 0o444
    cust.clear_stale_journal_lock(journal.path)
    assert not calls[0].exists() and journal.snapshot() == state


@pytest.mark.parametrize("fault", ["lock", "tmp", "unreadable", "ambiguous", "directory_sync"])
def test_terminal_evaluation_only_permits_publication(artificial_stages, monkeypatch, fault):
    invoke, job, stage, files, journal = artificial_stages
    pending, final = (job.out_dir / name for name in ("evaluation.json.tmp", "evaluation.json"))
    lock = journal.path.with_name(journal.path.name + ".lock")
    scores = []

    def score(*args):
        scores.append(1)
        return {key: {"passed": False} for key in ("level1", "directed_mechanism", "g3")}

    monkeypatch.setattr(run, "_score", score)
    monkeypatch.setattr(cust.Tier2Dispatch, "failed", lambda *args: pytest.fail("Committed evaluation failed"))
    with monkeypatch.context() as patch:
        if fault in {"lock", "tmp"}:
            calls = _fail_terminal_unlink(patch, journal, "." + fault)
            if fault == "tmp":
                assert invoke(job, stage, **files)["status"] == "completed"
            else:
                with pytest.raises(OSError, match="post-replacement cleanup"):
                    invoke(job, stage, **files)
            assert len(calls) == 1
        elif fault == "directory_sync":
            sync = cust._sync_directory

            def interrupt(directory):
                if directory == job.out_dir:
                    raise KeyboardInterrupt("publication directory sync")
                sync(directory)

            patch.setattr(cust, "_sync_directory", interrupt)
            with pytest.raises(KeyboardInterrupt, match="directory sync"):
                invoke(job, stage, **files)
        else:
            finish = cust.Tier2Dispatch.finish

            def replay(self):
                if fault == "unreadable":
                    raise OSError("unreadable journal")
                return {"attempts": []}

            def interrupted_finish(*args, **kwargs):
                finish(*args, **kwargs)
                patch.setattr(cust.Tier2ReleaseJournal, "snapshot", replay)
                raise OSError("interrupted finish")

            patch.setattr(cust.Tier2Dispatch, "finish", interrupted_finish)
            with pytest.raises((ValueError, OSError), match="Ambiguous journal|unreadable journal"):
                invoke(job, stage, **files)
    row = journal.snapshot()["attempts"][-1]
    before = journal.path.read_bytes()
    assert row["status"] == "completed" and "score_start" in row
    published = fault in {"tmp", "directory_sync"}
    assert final.exists() == published and pending.exists() != published
    result = final if published else pending
    assert stat.S_IMODE(result.stat().st_mode) == 0o444 and run._digest(result) == row["evaluation_sha256"]
    assert lock.exists() == (fault == "lock")
    assert cust.publish_committed_evaluation(job.out_dir, journal.path) == final
    assert cust.publish_committed_evaluation(job.out_dir, journal.path) == final
    assert not pending.exists() and stat.S_IMODE(final.stat().st_mode) == 0o444
    assert run._digest(final) == row["evaluation_sha256"] and scores == [1]
    if fault == "lock":
        assert lock.exists()
        cust.clear_stale_journal_lock(journal.path)
    assert not lock.exists() and journal.path.read_bytes() == before


def test_preregistration_and_conditional_clearance(monkeypatch, tmp_path):
    receipt = verify.check_spec()
    assert receipt["access"] == "sealed" and receipt["primary_targets"] == 72
    assert receipt["dev_receipts_checked"] == 5
    assert spec.SPEC["stopping_rule"]["next"] == "paper-writing-relay"
    audit = spec.audit_lamah_ce_clearance(spec.ROOT)
    archive = (spec.ROOT / "workflow/03_diagnosis/batch_015_phase2d_tier2_hydrology_protocol"
               / "results/lamah_ce_exposure_clearance_report.json")
    assert audit == spec.loads_strict_json(archive.read_bytes())
    assert spec.SPEC["lamah_clearance"]["decision"] == "CLEARED_CONDITIONAL"
    assert audit["review_status"] == "pending_Tier-W" and not audit["archive_access"]
    assert audit["qc_audit"]["post_cutoff_payload_parsed_false"] == 230
    assert "calendar_day(tail)" in "".join(audit["audit"]["post_cutoff_code"])
    with pytest.raises(ValueError, match="excluded_unresolved"):
        spec.authorize_panel(spec.LAMAH, "eval", ["1"], "1"*64)
    for pid, role in product(spec.PANELS, ("freeze", "eval")):
        result = spec.authorize_panel(pid, role, ["1"], "1"*64, allow_conditional=True)
        assert result["entry_id"] == spec.PANELS[pid]["entry_id"]
    changed = tmp_path / "changed.md"
    changed.write_bytes(verify.DOCUMENT.read_bytes() + b"\r\n")
    monkeypatch.setattr(verify, "DOCUMENT", changed)
    with pytest.raises(ValueError, match="mismatch"):
        verify.check_spec()


@pytest.mark.parametrize("payload", [
    {"eligibility": {"degimpact": 0}}, {"features": ["a", "DEGIMPACT"]},
    {"tuning": [{"key": "old_degimpact_attribute"}]}, {"inference": ("x", {"y": "degimpact"})},
    {"metadata_json": np.array(['{"degimpact_policy":null}'])}])
def test_prohibited_attribute(payload):
    with pytest.raises(ValueError, match="^degimpact prohibited$"):
        spec.assert_no_degimpact_anywhere(payload)


@pytest.fixture
def lamah_meta_projection(tmp_path):
    tr = verify._synthetic_panel(spec.LAMAH)
    metadata = dict(tr.metadata, qc_policy="aspub", degimpact=[0] * len(tr.site_ids),
                    degimpact_policy="retrospective_diagnostic_only_never_prospective")
    fields = dict(site_ids=tr.site_ids, coords=tr.coords, domain="hydrology",
                  unit="m^3/s", nonnegative=True, n_test_locked=-1)
    for name, graph in (("W_phys_directed", tr.W_phys_directed), ("W_phys_sym", tr.W_phys),
                        ("W_phys", tr.W_phys)):
        for part in ("data", "indices", "indptr", "shape"):
            fields[name + "_" + part] = getattr(graph, part)
    src, dst = tmp_path / "original.npz", tmp_path / "meta.npz"
    np.savez(src, metadata_json=json.dumps(metadata), **fields)
    receipt = spec.sanitize_lamah_meta_npz(src, dst)
    return tr, fields, src, dst, receipt


def test_lamah_aspub_redaction_preserves_only_the_authorized_projection(tmp_path, lamah_meta_projection):
    from hashlib import sha256
    from zipfile import ZipFile

    tr, fields, src, dst, receipt = lamah_meta_projection
    original = run._digest(src)
    assert not dst.stat().st_mode & 0o222
    assert receipt == json.loads((tmp_path / "lamah_redaction_receipt.json").read_bytes())
    assert receipt["removed_keys"] == ["degimpact", "degimpact_policy"]
    assert receipt["preserved_metadata_sha256"] == run.sc.canonical_sha256(dict(tr.metadata, qc_policy="aspub"))
    with ZipFile(src) as archive:
        assert receipt["preserved_member_sha256"] == {
            key: sha256(archive.read(key + ".npy")).hexdigest() for key in fields}
    spec.verify_lamah_meta_projection(dst, receipt, original)
    with pytest.raises(ValueError, match="LamaH"):
        spec.verify_lamah_meta_projection(dst, receipt, "0" * 64)
    with pytest.raises(ValueError, match="redaction keys"):
        spec.verify_lamah_meta_projection(dst, dict(receipt, removed_keys=["drainage_area_km2"]), original)

    # Refresh the outer digest to exercise the independent preserved-content commitments.
    for key in ("site_ids", "coords", "drainage_area_km2", "W_phys_directed_data"):
        with np.load(dst, allow_pickle=False) as staged:
            changed = dict(staged)
        if key == "drainage_area_km2":
            meta = json.loads(changed["metadata_json"].item())
            meta[key][0] += 1
            changed["metadata_json"] = json.dumps(meta)
        elif key == "site_ids":
            changed[key] = changed[key][::-1]
        else:
            changed[key].flat[0] += 1
        tampered = tmp_path / (key + ".npz")
        np.savez(tampered, **changed)
        forged = dict(receipt, redacted_meta_sha256=run._digest(tampered))
        with pytest.raises(ValueError, match="LamaH projection"):
            spec.verify_lamah_meta_projection(tampered, forged, original)


def test_lamah_freeze_stage_requires_the_dev_projection(tmp_path, monkeypatch, lamah_meta_projection):
    from types import SimpleNamespace

    tr, _, src, dst, receipt = lamah_meta_projection
    pid = spec.LAMAH
    stage = tmp_path / "stage"
    panel = stage / pid
    panel.mkdir(parents=True)
    (stage / "stage3b.json").write_bytes(b"{}")
    (panel / "meta.npz").write_bytes(dst.read_bytes())
    np.savez(panel / "train.npz", Y_train_raw=tr.y, mask_train=tr.mask)
    hashes = {name: run._digest(panel / name) for name in ("meta.npz", "train.npz")}
    dev = {pid: {"meta.npz": run._digest(src), "train.npz": hashes["train.npz"]}}
    monkeypatch.setattr(spec, "dev_commitments", lambda root: dev)
    monkeypatch.setattr(cust, "_nonroot", lambda: None)
    monkeypatch.setattr(cust, "_readonly", lambda path, directory=False: None)
    entry = dict(station_ids=tr.site_ids.tolist(), dates=spec.PANELS[pid]["dev_train"],
                 product_version=spec.PANELS[pid]["product_version"], sha256=hashes)
    source = dict(role="freeze", release_id=spec.TIER2_RELEASE_ID, panels={pid: entry})
    grant = dict(allowed_panels=[pid], allow_conditional_panels=True)

    def stage_inputs():
        path = tmp_path / "inputs.json"
        path.write_bytes(run.sc._canonical_json(source))
        job = SimpleNamespace(role="freeze", inputs_manifest=path, inputs_ref=run._digest(path))
        return run._stage(job, stage, grant)[0]

    with pytest.raises(ValueError, match="Missing LamaH redaction receipt"):
        stage_inputs()
    entry["lamah_redaction_receipt"] = receipt
    assert stage_inputs() == source
    dev[pid]["meta.npz"] = "0"*64
    with pytest.raises(ValueError, match="LamaH projection"):
        stage_inputs()


def test_conus_crosswalk_preserves_physical_station_alignment():
    ids = ["USGS-0001", "usgs::0002", "0003"]
    mapping = {"usgs::0003": "18", "0001": "05", "99": "01"}
    aliases = [("99", "USGS-0002")]

    def entry(codes):
        return dict(station_ids=ids, huc2_by_station=codes, huc2_crosswalk_sha256=run.sc.canonical_sha256(codes))

    for codes in (mapping, dict(reversed(list(mapping.items())))):
        assert spec.huc2_crosswalk(entry(codes), aliases) == {"0001": "05", "0002": "01", "0003": "18"}
    for changes in ({"0001": "00"}, {"0001": "19"}, {"0001": "5"}, {"0001": 5},
                    {"999": "03"}, {"USGS-0001": "05"}):
        with pytest.raises(ValueError, match="HUC-2"):
            spec.huc2_crosswalk(entry(dict(mapping, **changes)), aliases)
    for bad_key in (None, "USGS-", "000 1", "hubeau::0001", "1"):
        codes = mapping.copy()
        codes.pop("0001")
        if bad_key is not None:
            codes[bad_key] = "05"
        with pytest.raises(ValueError):
            spec.huc2_crosswalk(entry(codes), aliases)
    with pytest.raises(ValueError, match="crosswalk"):
        spec.huc2_crosswalk(dict(entry(mapping), huc2_crosswalk_sha256="a"*64), aliases)


def _us(value, **fields):
    return dict(dict(station_id="USGS-0001", date="2024-02-29", unit="cfs", value=value,
                     parameter="00060", statistic="00003", status="Approved", qualifiers=[]), **fields)


def test_usgs_tiers_aliases_and_duplicate_day_medians():
    rows = [_us(8, status="Provisional"), _us(10, qualifiers=["ICE"]), _us(9, qualifiers=["BACKWATER"]),
            _us(4, unit="ft^3/s"), _us(2, unit="ft3/s", station_id="3"),
            _us(0, date="2023-01-01", qualifiers=["BACKWATER"]),
            _us(1, date="2023-01-02", qualifiers=["ESTIMATED"]),
            _us(-999999, date="2023-01-03"), _us(np.inf, date="2023-01-04")]
    result = spec.normalize_hydrology_observations(US, rows, ["usgs::0001"],
                                                  alias_pairs=[("usgs::3", "2"), ("2", "USGS-0001")])
    y = result["y"][:, 0]
    assert y[result["dates"].index("2024-02-29")] == 3*.028316846592
    assert y[0] == 0 and y[1] > 0 and np.isnan(y[2:4]).all()
    assert result["approved_clean_mask"][:4, 0].tolist() == [True, False, False, False]
    assert result["mask"].sum() == 3 and result["diagnostics"]["duplicate_rows"] == 4
    masks = {p: ([s], result["mask"]) for p, s in zip(spec.USGS, ("USGS-0001", "2", "3"))}
    diag = spec.reconcile_usgs_nested_gauge_dates(masks, [("0001", "mid"), ("2", "3"), ("3", "mid")])
    assert diag["unique_gauges"] == 1 and diag["unique_gauge_dates"] == 3
    assert diag["duplicate_gauge_dates"] == 6
    assert all(x["shared_gauge_dates"] == 3 for x in diag["pairwise"])
    with pytest.raises(ValueError, match="duplicate physical"):
        spec.reconcile_usgs_nested_gauge_dates({US: (["USGS-1", "2"], None)}, [("1", "2")])


@pytest.mark.parametrize("older,newer", [("rev1", "rev2"), ("rev2", "rev10"), (1, 2),
                                         ("v1.2.0", "v1.10.0"), ("2025-01-01", "2025-02-01")])
def test_latest_revision_in_best_quality_tier(older, newer):
    rows = [_us(10, revision=older), _us(30, revision=newer)]

    def value(records):
        obs = spec.normalize_hydrology_observations(US, records, ["0001"])
        return obs["y"][obs["dates"].index("2024-02-29"), 0]

    assert value(rows) == value(reversed(rows)) == 30 * 0.028316846592
    lower = [_us(100, status="Provisional"), _us(200, status="Provisional", revision="rev99")]
    assert value(lower + rows + [_us(40, revision=newer)]) == 35 * 0.028316846592
    with pytest.raises(ValueError, match="Mixed revisioned and unrevisioned duplicates"):
        value(rows + [_us(40)])


def test_provider_snapshot_bounds_dated_revisions_before_selection():
    def normalize(*rows):
        return spec.normalize_hydrology_observations(
            US, rows, ["0001"], site_status={"0001": "ok"}, snapshot_utc="2025-01-01T00:00:00Z")

    older = _us(10, revision="2024-12-31")
    newer = _us(30, revision="2025-06-01")
    for rows in ((older, newer), (newer,), (_us(30, revision="2025-06-01T12:00:00Z"),),
                 (older, dict(newer, status="Provisional", revision="2025-01-01T00:00:01Z"))):
        with pytest.raises(ValueError, match="^Revision newer than registered provider snapshot$"):
            normalize(*rows)
    for revision in ("2024-12-31", "2025-01-01", "2025-01-01T00:00:00Z"):
        obs = normalize(dict(older, revision=revision))
        assert obs["y"][obs["dates"].index("2024-02-29"), 0] == 10 * 0.028316846592


@pytest.mark.parametrize("revision", [
    "20250601T120000Z", "2025-W23-7T12:00:00Z", "20250601", 20250601, "20250601120000",
    "2025-06-01T12:00:00", "2025-06-01 12:00:00", "2025-02-29", "2025-01-01T24:00:00Z",
    "2025-01-01T00:00:00.1234567Z", "2025-01-01T00:00:00+24:00", "2025-01-01T00:00:00-03:60",
    "r", "latest", "", " ", True, False, -1,
])
def test_strict_revision_rejection_on_every_row(revision):
    for rows in _revision_cases(revision):
        with pytest.raises(ValueError, match="^Unsupported or ambiguous revision label$"):
            spec.normalize_hydrology_observations(US, rows, ["0001"], snapshot_utc="2025-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="snapshot_utc"):
        spec._snapshot_moment(revision)


def _revision_cases(revision):
    old = _us(10, revision="2024-12-31")
    new = _us(30, revision=revision)
    return [[new], [old, new], [old, dict(new, status="Provisional")],
            [new, new], *[[dict(new, value=v)] for v in (None, -1, np.nan, np.inf)]]


@pytest.mark.parametrize("stamp", ["2025-01-01T00:00:01Z", "2025-01-01T02:00:01+02:00",
                                   "2024-12-31T19:00:00.000001-05:00"])
def test_revision_cutoff_excess_on_every_row(stamp):
    for rows in _revision_cases(stamp):
        with pytest.raises(ValueError, match="^Revision newer than registered provider snapshot$"):
            spec.normalize_hydrology_observations(US, rows, ["0001"], snapshot_utc="2025-01-01T00:00:00Z")


def test_revision_canonical_ties_and_inclusive_cutoff():
    cutoff = "2025-01-01T00:00:00Z"
    for label in ("2025-01-01", cutoff, "2025-01-01T02:00:00+02:00", "2024-12-31T19:00:00.000000-05:00"):
        assert spec._parse_revision_label(label) == ("iso", spec._snapshot_moment(cutoff))
        for rows in _revision_cases(label):
            spec.normalize_hydrology_observations(US, rows, ["0001"], snapshot_utc=cutoff)
    for label in ("r1.02", "rev01.2", "V1.2", "1.2"):
        assert spec._parse_revision_label(label) == ("version", (1, 2))
    assert spec._parse_revision_label(0) == ("version", (0,))
    assert spec._parse_revision_label("9999999") == ("version", (9999999,))
    for a, b in (("rev01", "rev1"), (cutoff, "2025-01-01"), (None, None)):
        rows = [_us(10, revision=a, qualifiers=["z"]), _us(30, revision=b, qualifiers=["a"])]
        obs = spec.normalize_hydrology_observations(US, rows, ["0001"], snapshot_utc=cutoff)
        assert obs["y"][obs["mask"]].item() == 20*.028316846592
        assert obs["qualifier_vocab"][obs["selected_qualifiers_id"][obs["mask"]].item()] == ("A", "Z")
        assert obs["selected_revision_id"][obs["mask"]].item() == (-1 if a is None else 0)


def test_duplicate_fields_in_nested_custody_json(tmp_path, monkeypatch):
    path = tmp_path / "release_journal.json"
    path.write_bytes(b'{"panels":[{"revision":"r1","revision":"r2"}]}')
    monkeypatch.setattr(cust, "_readonly", lambda p: None)
    for load in (lambda: spec.loads_strict_json(path.read_bytes()), lambda: cust._read_external(path),
                 cust.Tier2ReleaseJournal(path).snapshot):
        with pytest.raises(ValueError, match="Duplicate JSON field name: revision"):
            load()


def test_provider_snapshot_is_shared_and_qc_uses_selected_revision():
    stamp = "2026-01-01T00:00:00Z"
    spec.verify_provider_snapshots({"usgs": stamp}, spec.USGS)
    for invalid in ({}, dict.fromkeys(spec.USGS, stamp), {"usgs": "2026-01-01T00:00:00"}):
        with pytest.raises(ValueError, match="snapshot_utc"):
            spec.verify_provider_snapshots(invalid, spec.USGS)
    with pytest.raises(ValueError, match="snapshot_utc"):
        spec.normalize_hydrology_observations(US, [_us(1, snapshot_utc="2026-01-02T00:00:00Z")],
                                               ["0001"], snapshot_utc=stamp)
    row = dict(station_id="a", date="2023-01-01", unit="L/s", grandeur_hydro_elab="QmnJ",
               qualification_obs_elab="Douteuse", revision="rev1", value=1000)
    latest = dict(row, qualification_obs_elab="Bonne", revision="rev2", value=3000)
    result = spec.normalize_hydrology_observations(FR, [row, latest], ["a"], snapshot_utc=stamp)
    assert result["y"][0, 0] == 3 and result["clean_mask"][0, 0]


@pytest.mark.parametrize("bad", [dict(date="2022-12-31"), dict(date="2025-01-01"), dict(date="20240229"),
                                dict(date="2023-02-29"), dict(unit="m^3/s"), dict(station_id="0002"),
                                dict(parameter="00065"), dict(statistic="00001"), dict(status="unknown")])
def test_strict_roster_dates_quantity_and_unit(bad):
    with pytest.raises(ValueError):
        spec.normalize_hydrology_observations(US, [_us(1, **bad)], ["0001"])


@pytest.mark.parametrize("pid", [FR, spec.LAMAH])
def test_eu_clean_masks(pid):
    dates = spec.calendar(pid)
    assert len(dates) == 731 and ("2016-02-29" if pid == spec.LAMAH else "2024-02-29") in dates
    rows = []
    for i, v in enumerate([1000, 0, 20, -999, np.nan, -1]):
        fields = (dict(grandeur_hydro_elab="QmnJ", qualification_obs_elab="Bonne" if not i else "Douteuse",
                       unit=("L/s", "ls-1", "l/s")[i % 3]) if pid == FR else
                  dict(unit="m^3/s", qceq=int(i == 1), qcol=int(i == 2)))
        rows.append(dict(fields, station_id="x", date=dates[i], value=v, revision="r1"))
    result = spec.normalize_hydrology_observations(pid, rows, ["x"])
    assert result["y"][0, 0] == (1 if pid == FR else 1000) and result["y"][1, 0] == 0
    assert result["mask"].sum() == 3 and result["clean_mask"].sum() == 1
    if pid == FR:
        assert result["diagnostics"]["qualification_obs_elab"] == {"Bonne": 1, "Douteuse": 5}
    else:
        assert np.array_equal(result["mask"], result["aspub"])
        assert np.array_equal(result["clean_mask"], result["qc_strict"])
    for bad in (dict(unit="cms"), dict(date="2018-01-01")):
        with pytest.raises(ValueError):
            spec.normalize_hydrology_observations(pid, [dict(rows[0], **bad)], ["x"])


def test_usgs_canonical_union_and_panel_projections():
    aliases = [("0001", "mid"), ("mid", "USGS-99")]
    rosters = dict(zip(spec.USGS, (["0001", "1"], ["99"], ["1", "usgs::mid"])))
    status = {pid: dict.fromkeys(ids, "ok") for pid, ids in rosters.items()}
    a = _us(10, revision="rev01", qualifiers=["b", "a"])
    rows = [a, a, _us(999, revision="rev30", status="Provisional"),
            _us(5, station_id="1", unit="FT3/S", revision="2024-12-31"),
            _us(None, date="2023-01-01", station_id="99")]
    panels = spec.project_canonical_usgs_panels(
        iter(rows), rosters, site_status_by_panel=status, alias_pairs=aliases, snapshot_utc="2025-01-01T00:00:00Z")
    summary = spec.verify_usgs_nested_consistency({p: (rosters[p], obs) for p, obs in panels.items()}, aliases)
    assert summary["consistency_verified"] and summary["shared_gauges_verified"] == summary["unique_gauges"] == 2
    assert summary["unique_gauge_dates"] == 2 and summary["duplicate_gauge_dates"] == 3
    first = panels[US]
    types = dict(returned=bool, returned_qc_id=np.int32, selected_tier=np.int8, selected_status_code=np.int8,
                 selected_revision_id=np.int32, selected_qualifiers_id=np.int32)
    for key, dtype in types.items():
        assert first[key].shape == (731, 2) and first[key].dtype == dtype
    assert sum(first[k].dtype.itemsize for k in types)*731*7780 < 90_000_000
    assert first["returned"][0, 0] and not first["mask"][0, 0]
    assert all(first[k][0, 0] == -1 for k in types if k.startswith("selected_"))
    assert first["returned_qc_id"][0, 0] >= 0 and first["returned_qc_id"][0, 1] == -1
    day = first["dates"].index(a["date"])
    assert first["selected_tier"][day, 0] == 2 and first["selected_status_code"][day, 0] == 1
    assert first["qualifier_vocab"][first["selected_qualifiers_id"][day, 0]] == ("A", "B")
    assert first["revision_vocab"][first["selected_revision_id"][day, 0]] == "v1"
    assert first["returned_qc_vocab"][first["returned_qc_id"][day, 0]] == (
        ("Approved", "v1", ("A", "B"), True), ("Provisional", "v30", (), True))
    assert first["y"][day, 0] == 2*first["y"][day, 1] == 10*.028316846592
    for pid, ids in rosters.items():
        records = [r for r in rows if pid != spec.USGS[1] or r["station_id"] != "1"]
        local = spec.normalize_hydrology_observations(pid, records, ids, site_status=status[pid], alias_pairs=aliases)
        assert local["diagnostics"] == panels[pid]["diagnostics"]
        for field in ("y", "mask", "clean_mask", "returned", "selected_tier", "selected_status_code"):
            np.testing.assert_array_equal(local[field], panels[pid][field])


def test_usgs_swapped_null_qc_on_shared_dates():
    panels = {}
    for pid in spec.USGS:
        rows = [_null_usgs_row(pid, i) for i in range(2)]
        obs = spec.normalize_hydrology_observations(pid, rows, ["1000"])
        panels[pid] = ["1000"], obs
        assert obs["returned"][:2, 0].all() and not obs["mask"].any() and not obs["clean_mask"].any()
        assert (obs["selected_tier"][:2, 0] == -1).all()
        assert (obs["returned_qc_id"][:2, 0] >= 0).all()
        assert (obs["returned_qc_id"][2:, 0] == -1).all()
        assert obs["diagnostics"] == panels[US][1]["diagnostics"]
    with pytest.raises(ValueError, match="returned_qc_id differs for 1000"):
        spec.verify_usgs_nested_consistency(panels)


@pytest.mark.parametrize("invalid", [None, -1, -999999, np.inf, np.nan])
def test_usgs_unusable_duplicate_qc_survives_valid_selection(invalid):
    first, second = spec.USGS[:2]
    winner = _us(10, revision="v1")
    other = _us(invalid, qualifiers=["ice", "X"])
    a = spec.normalize_hydrology_observations(first, [winner, other, other], ["0001"])
    b = spec.normalize_hydrology_observations(
        second, [dict(other, qualifiers=["x", "ICE"]), dict(winner, revision="rev01")], ["0001"])
    assert spec.verify_usgs_nested_consistency({first: (["0001"], a), second: (["0001"], b)})["consistency_verified"]
    day = a["dates"].index(winner["date"])
    assert a["returned_qc_vocab"][a["returned_qc_id"][day, 0]] == (
        ("Approved", None, ("ICE", "X"), False), ("Approved", "v1", (), True))
    b = spec.normalize_hydrology_observations(second, [winner, dict(other, qualifiers=["ICE"])], ["0001"])
    assert a["clean_mask"][day, 0] and a["y"][day, 0] == b["y"][day, 0]
    with pytest.raises(ValueError, match="returned_qc_id differs for 0001"):
        spec.verify_usgs_nested_consistency({first: (["0001"], a), second: (["0001"], b)})


def test_usgs_union_absence_limits_are_panel_local():
    rosters = {pid: [*list("abcd"), site] for pid, site in zip(spec.USGS[:2], ("e", "f"))}
    states = {pid: {s: "ok" if s in "abcd" else "http_404" for s in ids} for pid, ids in rosters.items()}
    panels = spec.project_canonical_usgs_panels(
        [_us(0, station_id=s) for s in "abcd"], rosters, site_status_by_panel=states)
    assert all(obs["diagnostics"]["genuine_absence_fraction"] == .2 for obs in panels.values())


@pytest.mark.parametrize("unit", ["cfs", "ft^3/s", "ft3/s", "ft³/s", "FT3/S", " CFS "])
def test_usgs_equivalent_units_aliases_and_local_vocabularies(unit):
    aliases = [("2", "3"), ("0001", "2")]
    first, second = spec.USGS[:2]
    a = [_us(10, revision="2024-12-31", qualifiers=["X", "y"]), _us(0, date="2023-01-01", revision="rev01")]
    b = [_us(0, station_id="3", date="2023-01-01", revision="v1"),
         _us(10, station_id="3", unit=unit, revision="2024-12-31T00:00:00Z", qualifiers=["Y", "x"])]
    panels = {first: (["0001"], spec.normalize_hydrology_observations(first, a + a, ["0001"])),
              second: (["3"], spec.normalize_hydrology_observations(second, b, ["3"]))}
    assert spec.verify_usgs_nested_consistency(panels, aliases)["unique_gauge_dates"] == 2
    b[1]["value"] = 1000
    panels[second] = ["3"], spec.normalize_hydrology_observations(second, b, ["3"])
    with pytest.raises(ValueError, match="USGS nested panel consistency violation: physical"):
        spec.verify_usgs_nested_consistency(panels, aliases)


def test_usgs_nested_value_counterexample_at_score_entry(tmp_path):
    panels, observations = {}, {}
    for pid, value in zip(spec.USGS, (10, 1000, 0)):
        panels[pid] = dict(station_ids=["0001"])
        observations[pid] = spec.normalize_hydrology_observations(
            pid, [_us(value, revision="2024-12-31")], ["0001"], snapshot_utc="2025-01-01T00:00:00Z")
    with pytest.raises(ValueError, match="USGS nested panel consistency violation: physical"):
        run._score(dict(panels=panels, alias_pairs=[]), tmp_path, observations)


@pytest.mark.parametrize("change", ["dates", "site_status", "absent", "invalid", "missing_return", "qc",
                                    "tier", "status", "revision", "qualifiers", "zero"])
def test_usgs_shared_day_disagreement(change):
    first, second = spec.USGS[1:]
    common = _us(1, date="2023-01-01")
    row = _us(10, revision="r1")
    a = spec.normalize_hydrology_observations(first, [common, row], ["0001"])
    changes = {"invalid": dict(value=None), "qc": dict(qualifiers=["ice"]),
               "tier": dict(qualifiers=["backwater"]), "revision": dict(revision="r2"),
               "qualifiers": dict(qualifiers=["X"]), "zero": dict(value=0)}
    rows = [common] if change == "absent" else [common, dict(row, **changes.get(change, {}))]
    if change == "missing_return":
        rows.append(_us(None, date="2023-01-02"))
    b = spec.normalize_hydrology_observations(second, rows, ["0001"])
    if change == "dates":
        b["dates"].reverse()
    if change == "site_status":
        b["site_status_by_physical_id"]["0001"] = "discontinued"
    if change == "status":
        b["selected_status_code"][b["mask"]] = 0
    with pytest.raises(ValueError, match="USGS nested panel consistency violation:"):
        spec.verify_usgs_nested_consistency({first: (["0001"], a), second: (["0001"], b)})


def test_abort_and_support_boundaries():
    ids = list("abcde")
    rows = [_us(0, station_id=s) for s in ids[:4]]
    status = dict.fromkeys(ids, "ok")
    status["e"] = "http_404"
    obs = spec.normalize_hydrology_observations(US, rows, ids, site_status=status)
    assert np.isnan(obs["y"][:, 4]).all() and obs["diagnostics"]["genuine_absence_fraction"] == .2
    for reason in ("http_5xx", "timeout", "checksum_error"):
        with pytest.raises(ValueError, match="transfer_failure"):
            spec.normalize_hydrology_observations(US, [], ids, site_status=dict(status, e=reason))
    with pytest.raises(ValueError, match="genuine_absence"):
        spec.normalize_hydrology_observations(US, [], ids, site_status=dict(status, d="discontinued"))
    mask = np.ones((731, 30), bool)
    mask[365:, [0, 10, 11]] = False
    mask[366:, 1] = False
    pairs = [(np.setdiff1d(np.arange(30), h), h) for h in np.split(np.arange(30), 3)]
    report = spec.availability_report(US, mask, pairs)
    assert report["adequate"] and report["adequate_rotations"] == 2
    r = report["rotations"][0]
    assert r["held_resolved"] == 9
    for name, count in (("held_target", 10), ("input_pool", 20)):
        assert r[name]["overall"]["scheduled"] == count*731
        assert len(r[name]["by_block"]) == 25 and r[name]["by_block"][-1]["scheduled"] == count*11
        assert r[name]["by_year"]["2024"]["scheduled"] == count*366
    mask[365:, 1] = False
    assert spec.availability_report(US, mask, pairs)["status"] == "insufficient_support"


def test_paired_days_and_basin_deletion():
    draws = run.synchronized_block_draws(US)
    assert np.array_equal(draws, run.synchronized_block_draws(FR))
    assert draws.shape == (1000, 731)
    for panel, split in ((US, 365), (spec.LAMAH, 366)):
        idx = run.synchronized_block_draws(panel)
        assert (idx[:, :split] < split).all() and (idx[:, split:] >= split).all()
        for start in (0, split):
            assert (np.diff(idx[:, start:start+360].reshape(-1, 30)) == 1).all()
    groups = ["a", "b", "c"]
    pairs = [([], np.array([0, 1]))]*3
    paired = run.PairedUncertainty(US, groups, pairs)
    squared = np.arange(1462).reshape(731, 2)
    totals = paired.totals(0, squared)
    assert np.array_equal(totals[1:4], squared[draws[:3]].sum(1))
    assert np.array_equal(totals[-2:], [[0, squared[:, 1].sum()], [squared[:, 0].sum(), 0]])


def _level1_fixture(pid, *, p_hit=.8, zero=False, miss=False):
    grid = run.sc.canonical_budget_grid(10)["effective_budgets"]
    def law(prob):
        return dict(log_probabilities=np.log([prob/len(grid)]*len(grid)+[1-prob]).tolist(),
                    central_90_interval=dict(lower=1, upper=None))
    curves, targets = {}, []
    for r, placement, metric, eps in product(range(3), run.sc._PLACEMENTS, run.SERVICES, (.25, .50)):
        targets.append(dict(panel_id=pid, rotation=r, placement=placement, metric=metric, eps_ratio=eps,
                            eps_abs=eps, baseline_scale=1., effective_budgets=grid, budgets=[0, *grid],
                            unseen_hazard_steps=1, n_candidates=10,
                            models={m: law(p_hit if m == "path_a" else .5) for m in run.MODELS[:-1]}))
        values = np.ones((1002, len(grid)+1, 2))
        values[:, 2] = .25
        if r == 0 and zero:
            values[:, 0] = .1
        if r == 1 and miss:
            values[:] = np.nan
        curves[r, placement] = values
    return run._level1_panel(pid, targets, curves, ["basin"])


def test_macro_is_not_replication_and_secondary_panels_have_no_vote():
    us, fr = _level1_fixture(US, p_hit=.9, zero=True), _level1_fixture(FR, p_hit=.45)
    tables = {US: us, FR: fr, spec.USGS[1]: _level1_fixture(spec.USGS[1], p_hit=.01),
              spec.LAMAH: _level1_fixture(spec.LAMAH, p_hit=.01)}
    scores = run.evaluate_level1_scaling_transfer(tables)
    assert scores["nominal"] == 72 and scores["equal_parent"]["scored"] == 60
    assert scores["passed"] and not scores["replicated_both_parents"]
    assert us[0]["zero_anchor_hits"] == 12 and us[0]["positive_hits"] == 24
    assert {row["first_hit_budget"] for row in us[0]["targets"]} == {0, 2}
    for group in (scores["equal_parent"], *scores["equal_parent"]["services"].values()):
        row = group["losses"]["path_a"]
        assert row["event_log_loss"] == pytest.approx(-np.log([.9, .45]).mean())
        assert row["joint_log_loss"] == pytest.approx(row["conditional_budget_contribution"] + row["event_log_loss"])
        for other in run.NULLS:
            d = group["path_a_minus_null"][other]
            assert d["joint_log_loss"] == pytest.approx(d["event_log_loss"] + d["conditional_budget_contribution"])
    assert run.evaluate_level1_scaling_transfer({US: us, FR: _level1_fixture(FR)})["replicated_both_parents"]
    inadequate = _level1_fixture(FR, zero=True, miss=True)
    assert inadequate[0]["unscorable"] == 12 and not run.evaluate_level1_scaling_transfer({US: us, FR: inadequate})["passed"]
    assert run._losses(dict(log_probabilities=np.log([.25, .75])), np.array([-1]), np.array([False]))[0, 2] == 0


def _decision_fixture():
    cal = hydro.tier2_service_calendar(US)
    grid = run.sc.canonical_budget_grid(20)["effective_budgets"]
    raw = {m: {p: np.linspace(.4, .08, len(grid)) for p in run.pc.PREDICTORS} for m in run.a.LAYOUTS}
    origins = []
    for i, (start, stop) in enumerate(cal["calibration"]):
        residual = {m: {p: np.full(len(grid), np.log(1.4) if i == 5 else 0.) for p in raw[m]} for m in raw}
        actual = {m: raw[m][run.pc.pf.MASKED] * np.exp(residual[m][run.pc.pf.MASKED]) for m in raw}
        origins.append(dict(start=start, end=stop, raw=raw, actual=actual, log_ratio=residual,
                            cells=60, activity=1, budgets=grid))
    return hydro.freeze_tier2_g3_policies(
        origins, raw, grid, 1., .1, 0., panel_id=US, rotation=0, n_candidates=20,
        held_site_ids=[20, 21], candidate_site_ids=list(range(20)),
        installation_orders={m: list(range(grid[-1])) for m in raw})


def test_frozen_g3_actions_distinguish_equal_counts_from_equal_vectors():
    frozen = _decision_fixture()
    comparison = frozen["action_vector_comparison"]
    assert set(comparison) == set(hydro.COMPARATORS)
    assert comparison["calibrated_lw"] == dict(
        identical_effective_budget_vector=True, n_differing_queries=0, n_queries=36,
        positive_success_gain_structurally_impossible=True)
    assert comparison["historical_d1_replay"]["n_differing_queries"] == 27
    zeros = np.zeros((len(frozen["budgets"]), 731, 2))
    result = hydro.evaluate_tier2_g3_decision_sufficiency(frozen, dict.fromkeys(run.a.LAYOUTS, zeros))
    assert result["action_vector_comparison"] == comparison
    assert not result["passed"] and result["success_gains"]["calibrated_lw"] == 0
    policies = frozen["policies"]
    reference = policies[hydro.METHOD]
    # Keep even the budget histogram identical, swapping only two declared installations.
    other = [row.copy() for row in reversed(reference)]
    i, j = next((i, j) for i, x in enumerate(other) for j, y in enumerate(other)
                if x["declared"] and y["declared"] and x["effective_b"] != y["effective_b"])
    other[i]["effective_b"], other[j]["effective_b"] = other[j]["effective_b"], other[i]["effective_b"]
    assert hydro._action_counts(other) == hydro._action_counts(reference)
    changed = hydro._compare_action_vectors(dict(policies, calibrated_lw=other))
    assert changed["calibrated_lw"] == dict(
        identical_effective_budget_vector=False, n_differing_queries=2, n_queries=36,
        positive_success_gain_structurally_impossible=False)


def test_complete_action_ledger_and_stress_isolation():
    policy = _decision_fixture()
    cal = policy["calendar"]
    assert sum(window[0][:4] == "2023" for window in cal["evaluation"]) == 13
    assert cal["complete_day_weight"] == 720/731 and cal["partial_day_weight"] == 11/731
    assert cal["calibration"][-1][1] == "2022-01-01"
    assert hydro.tier2_service_calendar(spec.LAMAH)["calibration"][-1][1] == "2015-01-01"
    assert policy["action_counts"][hydro.METHOD]["escalated_declared"] > 0
    for method, rows in policy["policies"].items():
        counts = policy["action_counts"][method]
        assert counts["queries"] == len(rows) == 36
        assert counts["total_declared"] == counts["escalated_declared"] + counts["non_escalated_declared"]
        for row in rows:
            assert row["declared"] == (row["effective_b"] is not None) != row["abstained"]
            if row["declared"]:
                idx = policy["budgets"].index(row["effective_b"])
                assert row["upper_bound_rmse"] == policy["curves"][method]["upper"][row["placement"]][idx]
    sse = np.zeros((len(policy["budgets"]), 731, 2))
    sse[:, 720:] = 4
    data = dict.fromkeys(run.a.LAYOUTS, sse)
    result = hydro.evaluate_tier2_g3_decision_sufficiency(policy, data)
    for m in hydro.METHODS:
        full = result["full"][m]
        assert full["false_feasible"] == 0 and full["queries"] == 24*36
        assert full["total_declared"] == 24 * policy["action_counts"][m]["total_declared"]
        assert result["partial"][m]["ff_rate"] == 1 and result["shift"][m]["queries"] == 36
    sse.fill(4)
    result = hydro.evaluate_tier2_g3_decision_sufficiency(policy, data)
    assert not result["passed"] and result["status"] == "infeasible_comparator"
    assert all(x is None for x in result["success_gains"].values())
    assert result["full"][hydro.METHOD]["fa_rate"] is result["full"][hydro.METHOD]["success_coverage"] is None
    sse[:, 365:] = np.nan
    inadequate = hydro.evaluate_tier2_g3_decision_sufficiency(policy, data)
    assert inadequate["status"] == "insufficient_support"
    assert inadequate["action_vector_comparison"] == policy["action_vector_comparison"]
    zero = hydro.g3_risk_summary(dict(declarations=0, achievable=20, successes=0, false_abstain=20,
                                      false_feasible=0, boundary_declarations=0, boundary_queries=20))
    assert not zero["feasible"] and zero["ff_rate"] is None


@pytest.mark.parametrize("dense_fixture", [False, True])
def test_hydro_sparse_rewire_matches_e1(dense_fixture):
    from scipy import sparse
    from scripts.v2.verify_phase2d_tier2_hydrology import _synthetic_panel
    from sensingcompress.v2 import phase2d_e1_harness as e1
    from sensingcompress.v2 import phase2d_tier2_hydrology_harness as h

    train = _synthetic_panel("usgs_conus_L2_q")
    if dense_fixture:
        # Retain the original E1 parity example alongside the routed path.
        rng = np.random.default_rng(410 + list(spec.PANELS).index(US))
        train.coords = rng.uniform([40, -92], [48, -80], (26, 2))
        w = np.triu((rng.random((26, 26)) < .21) * rng.uniform(.2, 1., (26, 26)), 1)
        train.W_phys = sparse.csr_matrix(w + w.T)
    xy = train.coords[:, ::-1]
    d = e1.haversine_km_matrix(xy)
    for sparse_switch, reference in (
            (h.sparse_distance_constrained_rewire, e1.distance_constrained_rewire),
            (h.component_degree_nonspatial_rewire, e1.component_degree_nonspatial_rewire)):
        actual = sparse_switch(train.W_phys, xy, 20261231, min_changed_fraction=0.)
        dense = reference(train.W_phys.toarray(), d, 20261231, min_changed_fraction=0.)
        assert actual["accepted_swaps"] == dense["accepted_swaps"] > 0
        assert actual["changed_edge_fraction"] == dense["changed_edge_fraction"]
        np.testing.assert_array_equal(actual["adjacency"].toarray(), dense["adjacency"])
        if "bin_counts_before" in actual:
            assert actual["bin_counts_after"] == dense["bin_counts_before"]


def _r1_forest():
    from scipy import sparse

    path = verify._synthetic_panel(US).W_phys
    w = sparse.block_diag([path, 2*path[:13, :13], [[0., 4.], [4., 0.]], [[0.]]], format="csr")
    points = np.random.default_rng(42).uniform([-92, 40], [-80, 48], (w.shape[0], 2))
    return w, points


def test_hydro_r1_per_component_proposals_and_diagnostics(monkeypatch):
    from scipy import sparse

    w, xy = _r1_forest()
    calls, switch = [], hydro._switch_slots

    def observe(graph, edges, rng, attempts):
        original = edges.copy()
        accepted = switch(graph, edges, rng, attempts)
        calls.append((original, edges, attempts))
        return accepted

    monkeypatch.setattr(hydro, "_switch_slots", observe)
    row = hydro.per_component_degree_rewire(w, xy, 20261231, min_changed_fraction=0.)
    new = row["adjacency"]
    assert [(before[0], n) for before, _, n in calls] == [((0, 1), 40*25), ((26, 27), 40*12)]
    for before, after, _ in calls:
        assert before == sorted(before)
        assert all(w[u, v] == new[x, y] for (u, v), (x, y) in zip(before, after))
    assert row["total_edges"] == 38 and row["immutable_edges"] == 1 and new[39, 40] == 4.
    assert row["multi_edge_component_edges"] == 37 and row["attempted_swaps"] == 40*37
    assert 0 < row["accepted_swaps"] < row["attempted_swaps"]
    assert all(row[k] is True for k in ("components_preserved", "degree_preserved", "simple_edges_preserved",
                                        "weight_multiset_preserved", "invariants_verified"))
    np.testing.assert_array_equal(np.diff(w.indptr), np.diff(new.indptr))
    np.testing.assert_array_equal(sparse.csgraph.connected_components(w)[1],
                                  sparse.csgraph.connected_components(new)[1])
    assert not (new != new.T).nnz and not new.diagonal().any()
    assert (new.data > 0).all() and np.isfinite(new.data).all()
    i, j, weight = sparse.find(sparse.triu(new, 1))
    assert row["adjacency_sha256"] == hydro.sc.canonical_sha256(sorted(zip(i, j, weight)))
    lost = set(zip(*sparse.triu(w, 1).nonzero())) - set(zip(i, j))
    assert row["changed_edge_fraction"] == len(lost)/38
    strength = np.asarray(w.sum(1)).ravel()
    delta = np.abs(np.asarray(new.sum(1)).ravel() - strength)
    assert row["max_abs_strength_change"] == delta.max() > 0
    assert row["mean_abs_strength_change"] == delta.mean()
    assert row["l1_strength_change_ratio"] == delta.sum()/strength.sum()
    distance = hydro.e1.haversine_km_matrix(xy)
    for suffix, graph in (("before", w), ("after", new)):
        km = distance[sparse.triu(graph, 1).nonzero()]
        for name, stat in (("max", np.max), ("mean", np.mean), ("median", np.median)):
            assert row[f"{name}_edge_distance_{suffix}"] == pytest.approx(stat(km))
    benchmark = hydro._rewiring_summary(w, [], [dict(matched=row)])["prufer_tree_benchmark"]
    assert benchmark["all_components_are_trees"] and benchmark["expected_retained_edges"] == 2+2+1
    assert benchmark["expected_changed_fraction"] == 1 - 5/38


def test_hydro_r1_invariant_failures_are_detected_from_csr():
    from scipy import sparse

    w, xy = _r1_forest()
    wrong_component = np.arange(w.shape[0])
    wrong_component[[2, 28]] = [28, 2]  # Same degrees, altered component membership.
    degree = w.toarray()
    degree[0, 1] = degree[1, 0] = 0.
    degree[0, 2] = degree[2, 0] = w[0, 1]
    weights = w.toarray()
    weights[0, 1] = weights[1, 0] = w[26, 27]
    weights[26, 27] = weights[27, 26] = w[0, 1]  # Same global multiset.
    for altered in (w[wrong_component][:, wrong_component], degree, weights, w+sparse.eye(w.shape[0]),
                    w[:-1, :-1], sparse.triu(w), -w, w*np.nan):
        with pytest.raises(ValueError, match="R1 rewiring invariant violated"):
            hydro._r1_diagnostics(w, sparse.csr_matrix(altered), xy)
    for invalid in (w+sparse.eye(w.shape[0]), sparse.triu(w), -w, w*np.nan, sparse.csr_matrix(w.shape)):
        with pytest.raises(ValueError, match="positive, symmetric"):
            hydro.per_component_degree_rewire(invalid, xy, 20261231)


def _r1_freeze(train):
    fit = hydro.a._prefix(train, len(train.y))
    pairs = [(np.delete(np.arange(len(train.site_ids)), i), np.array([i])) for i in range(3)]
    orders = [dict(P2_phys=p, P2_std=p[::-1]) for p, _ in pairs]
    return hydro.freeze_directed_mechanism(spec.LAMAH, train, fit, pairs, orders, [1.]*3)


def test_hydro_r1_fresh_process_and_overlap():
    import subprocess
    import sys
    from itertools import combinations

    frozen = _r1_freeze(verify._synthetic_panel(spec.LAMAH))
    summary, records = frozen["rewiring_summary"], frozen["rewiring"]
    command = """
import json, sys
sys.path.insert(0, "tests")
from test_v2_phase2d_tier2_hydrology import _r1_freeze, verify, spec
state = _r1_freeze(verify._synthetic_panel(spec.LAMAH))
print(json.dumps([state["rewiring_summary"], state["rewiring"]]))
"""
    output = subprocess.check_output([sys.executable, "-B", "-c", command], cwd=spec.ROOT)
    assert json.loads(output) == [summary, records]
    edges = [{(u, v) for u, v in zip(g["i"], g["j"]) if u < v} for g in frozen["matched"]]
    overlap = [len(a & b)/25 for a, b in combinations(edges, 2)]
    assert len(overlap) == 300
    assert summary["between_seed_overlap"] == dict(n_pairs=300, min=min(overlap), max=max(overlap),
                                                   median=np.median(overlap), mean=np.mean(overlap))
    tree = summary["prufer_tree_benchmark"]
    assert tree["expected_retained_edges"] == 2 and tree["expected_changed_fraction"] == 1-2/25
    turnovers = [r["matched"]["changed_edge_fraction"] for r in records]
    assert min(turnovers) == .80 and tree["empirical_mean_changed_fraction"] == np.mean(turnovers)
    companions = [r["distance_2bin_sensitivity"] for r in records]
    assert all(c["role"] == "descriptive_only" and c["n_bins"] == 2 and c["min_changed_fraction"] == .50
               for c in companions)
    assert all(c["status"] == "ok" and c["changed_edge_fraction"] >= .50 for c in companions)
    assert frozen["status"] == "ready"


def test_two_bin_spatial_sensitivity_preserves_primary_results():
    train = verify._synthetic_panel(spec.LAMAH)
    frozen = _r1_freeze(train)
    assert len(frozen["distance_2bin_matched"]) == 25
    y = train.y[:731]
    row = hydro.evaluate_directed_mechanism(frozen, {"operational": y})["operational"]
    sensitivity = row["distance_2bin_sensitivity"]
    assert sensitivity["role"] == "descriptive_only" and sensitivity["status"] == "scored"

    # The 26-gauge path has 25 positive modes. Compute the lowest three directly.
    z = (y - frozen["mu"]) / frozen["strata"]["sd"]
    residual = z - z.mean(axis=1, keepdims=True)
    expected = []
    for seed in hydro.SEEDS:
        graph = hydro.sparse_distance_constrained_rewire(
            train.W_phys, train.coords[:, ::-1], seed, n_bins=2, min_changed_fraction=.50)["adjacency"]
        values, vectors = np.linalg.eigh(hydro.spectral.sparse_laplacian(graph).toarray())
        energy = np.square(residual @ vectors[:, values > 1e-10]).sum(axis=0)
        expected.append(energy[:3].sum() / energy.sum())
    np.testing.assert_allclose(sensitivity["Q1_spatial_nontrivial"], expected, rtol=0., atol=1e-12)
    assert sensitivity["mean_Q1_spatial_nontrivial"] == pytest.approx(np.mean(expected), abs=1e-12)
    original = row["symmetrized_Q1_spatial_nontrivial"]
    assert sensitivity["Q1_topology_empirical_p"] == (1 + sum(x >= original - 1e-12 for x in expected)) / 26

    incomplete = dict(frozen, distance_2bin_matched=frozen["distance_2bin_matched"][:-1])
    other = hydro.evaluate_directed_mechanism(incomplete, {"operational": y})["operational"]
    assert other["distance_2bin_sensitivity"]["status"] == "unresolved_insufficient_mixing"
    for key in (*hydro._endpoint_fields(), "Q1_topology_empirical_p", "matched_rewired_Q1_spatial_nontrivial", "nrmse"):
        assert row[key] == other[key]


def test_hydro_r1_threshold_in_generation_and_evaluation():
    train = verify._synthetic_panel(spec.LAMAH)
    # Every new edge on a straight, equally spaced path exceeds both original distance bins.
    train.coords = np.column_stack((np.full(26, 45.), np.arange(26)))
    frozen = _r1_freeze(train)
    assert frozen["status"] == "ready"
    assert frozen["distance_2bin_matched"] == []
    assert all(r["distance_2bin_sensitivity"]["status"] == "unresolved_insufficient_mixing"
               for r in frozen["rewiring"])
    y = train.y[:731]
    row = hydro.evaluate_directed_mechanism(frozen, {"operational": y})["operational"]
    assert row["rewiring_summary"] == frozen["rewiring_summary"]
    assert row["distance_2bin_sensitivity"] == dict(
        role="descriptive_only", status="unresolved_insufficient_mixing", Q1_spatial_nontrivial=[],
        mean_Q1_spatial_nontrivial=None, Q1_topology_empirical_p=None)
    # Isolate the mixing decision by making all prediction and retention contrasts favorable.
    controls, matched = row["controls"], row["matched_rewired"]
    for control in [*controls.values(), *matched]:
        control.update(nrmse=dict.fromkeys(hydro.SERVICES, 1.), Q1_spatial_nontrivial=.4)
    controls["downstream_directed"]["nrmse"] = dict.fromkeys(hydro.SERVICES, .98)
    controls["symmetrized"]["Q1_spatial_nontrivial"] = .5

    def report(companion=()):
        return hydro._directed_report(dict(frozen, cells=[]), y, None, controls, matched, {}, companion)

    assert report()["passed"]
    adverse = report([.6]*25)
    assert adverse["distance_2bin_sensitivity"]["Q1_topology_empirical_p"] == 1.
    assert adverse["passed"]
    last = frozen["rewiring"][-1]["matched"]
    for key, value in (("changed_edge_fraction", .799), ("invariants_verified", False)):
        original = last[key]
        last[key] = value
        bad = report()
        assert bad["status"] == hydro.NO_MIXING and not bad["topology_retention_passed"] and not bad["passed"]
        last[key] = original
    frozen["rewiring"].pop()
    assert report()["status"] == hydro.NO_MIXING
    train.W_phys_directed[23, 24] = 0.
    train.W_phys_directed.eliminate_zeros()
    train.W_phys = train.W_phys_directed.maximum(train.W_phys_directed.T)
    failed = _r1_freeze(train)
    worst = min((r["matched"] for r in failed["rewiring"]), key=lambda r: r["changed_edge_fraction"])
    assert .50 <= worst["changed_edge_fraction"] < .80
    assert worst["status"] == "unresolved_insufficient_mixing"
    assert failed["status"] == hydro.NO_MIXING and not failed["matched"]
    assert failed["rewiring_summary"]["between_seed_overlap"] is None


def test_hydro_routing_gate_and_no_mixing():
    from scipy import sparse
    from sensingcompress.v2 import phase2d_tier2_hydrology_harness as h

    unavailable = h.freeze_directed_mechanism("hubeau_L1_q", None, None, None, None, None)
    assert h.evaluate_directed_mechanism(unavailable, {"operational": None})["operational"] == {
        "status": "unavailable_no_routing", "routed": False, "directed_controls_eligible": False,
        "endpoint_name": "directed_spatial_prior_predictive_advantage", "causal_propagation": "not_identified",
        "topology_retention_passed": False, "predictive_advantage_passed": False,
        "directed_spatial_prior_predictive_advantage": False, "passed": False}
    train = verify._synthetic_panel(h.LAMAH)
    train.W_phys_directed = sparse.csr_matrix((np.ones(13), (np.arange(0, 26, 2), np.arange(1, 26, 2))),
                                             shape=(26, 26))
    train.W_phys = train.W_phys_directed.maximum(train.W_phys_directed.T)
    frozen = _r1_freeze(train)
    assert [r["seed"] for r in frozen["rewiring"]] == list(range(20261231, 20261256))
    assert all(r["matched"]["changed_edge_fraction"] == 0 for r in frozen["rewiring"])
    assert all(r["matched"]["attempted_swaps"] == r["matched"]["accepted_swaps"] == 0
               for r in frozen["rewiring"])
    assert frozen["rewiring_summary"]["prufer_tree_benchmark"]["expected_retained_edges"] == 13
    result = h.evaluate_directed_mechanism(frozen, {"operational": train.y[:731]})["operational"]
    assert result["causal_propagation"] == "not_identified"
    assert result["status"] == "unresolved_insufficient_rewiring_mixing"
    assert not result["passed"] and not result["matched_rewired"]
    assert result["Q1_topology_empirical_p"] is None
    train.W_phys_directed = train.W_phys
    with pytest.raises(ValueError, match="DAG"):
        _r1_freeze(train)


def test_hydro_lag_uses_only_inputs_available_at_issue():
    from scipy import sparse
    from sensingcompress.v2 import phase2d_tier2_hydrology_harness as h

    # 0 -> 1 -> 2, observing both ends. Only the middle gauge at day 1 is scored.
    w = sparse.csr_matrix(([1., 1.], ([0, 1], [1, 2])), shape=(3, 3))
    z = np.random.default_rng(14).normal(size=(200, 3))
    z[1:, 1] = z[:-1, 0]
    sites, held = np.array([0, 2]), np.array([1])
    lag = h._freeze_lags(z, np.isfinite(z), sites, held, w)
    cell = dict(lag=lag, sites=sites, held=held, scale=1.)
    y = np.array([[12., np.nan, 10.], [10., 12., 10.], [10., np.nan, 10.]])
    mu, sd = np.full(3, 10.), np.ones(3)

    def scores():
        return h._lag_scores(cell, y, h._standardized(y, mu, sd), mu, sd)

    initial = scores()
    ahead = initial["one_day_ahead"]
    assert ahead["upstream_on_common"]["physical"] < ahead["reversed_on_common"]["physical"]
    assert ahead["common_reachable_targets"] == ahead["common_target_days"] == 1
    assert ahead["nuisance_on_common"]["physical"] == 1.
    assert ahead["time_of_issue"] == "<= t-1" and ahead["max_input_day_index"] == 1
    assert initial["contemporaneous_plus_lagged"]["time_of_issue"] == "<= t"
    y[2, 2] = 10000.
    assert scores() == initial
    y[0, 0] = 10.
    assert scores()["one_day_ahead"]["upstream_on_common"]["physical"] > ahead["upstream_on_common"]["physical"]
    with pytest.raises(ValueError, match="later"):
        h.assert_time_of_issue([0, 2], [0, 1])
    with pytest.raises(ValueError, match="later"):
        h.assert_time_of_issue([0, 2], [1, 2])


def test_paired_lag_uses_common_reachable_observed_days_only():
    from scipy import sparse

    # 0 -> 1 -> 2, 0 -> 3 and 4 -> 2. Only gauge 1 has both directions.
    w = sparse.csr_matrix((np.ones(4), ([0, 1, 0, 4], [1, 2, 3, 2])), shape=(5, 5))
    sites, held = np.array([0, 2]), np.array([1, 3, 4])
    z = np.random.default_rng(22).normal(size=(100, 5))
    lag = hydro._freeze_lags(z, np.isfinite(z), sites, held, w)
    cell = dict(lag=lag, sites=sites, held=held, scale=1.)
    y = np.full((731, 5), 10.)
    y[0, 0], y[0, 2] = 15., 11.
    y[1, 0], y[2, 2], y[4, 1] = np.nan, np.nan, np.nan
    mu, sd = np.full(5, 10.), np.ones(5)

    def ahead():
        return hydro._lag_scores(cell, y, hydro._standardized(y, mu, sd), mu, sd)["one_day_ahead"]

    report = ahead()
    assert report["upstream_reachable_targets"] == report["reversed_reachable_targets"] == 2
    assert report["common_reachable_targets"] == 1 and report["common_target_days"] == 727
    assert report["time_of_issue"] == "<= t-1" and report["max_input_day_index"] == 729
    assert report["nuisance_predictor"] == "installed_lag1_mean"
    assert report["nuisance_on_common"]["physical"] == pytest.approx(3/np.sqrt(727))
    for field in ("upstream_on_common", "reversed_on_common", "nuisance_on_common"):
        assert report[field]["cells"] == 727 and report[field]["sites"] == 1
    for field in ("upstream_lag1", "reversed_lag1", "lag1_nuisance_only"):
        assert report[field]["cells"] == 730*3-1
    y[0, held] = 1000.  # Unscored held history.
    y[-1, sites] = 1000.  # Same-day installed observations on the last target day.
    assert ahead() == report


def test_hydro_strata_keep_training_thresholds():
    from scripts.v2.verify_phase2d_tier2_hydrology import _synthetic_panel
    from sensingcompress.v2 import phase2a, phase2d_tier2_hydrology_harness as h

    train = _synthetic_panel("usgs_conus_L2_q")
    fit = phase2a._prefix(train, len(train.y))
    frozen = h.freeze_hydrologic_strata("usgs_conus_L2_q", train, fit)
    held = np.arange(26)
    y = np.stack([frozen["q95"], frozen["q10"]])
    strata = h.hydrologic_strata(frozen, held, y, np.ones_like(y), 1.)
    assert strata["flood_days_ge_q95"]["cells"] == strata["low_flow_days_le_q10"]["cells"] == 26
    assert strata["mainstem_top5_sd"]["sites"] == 2
    assert strata["large_basin_q4_area"]["sites"] == strata["small_basin_q1_area"]["sites"] == 7
    assert strata["regulation_stratum"]["kind"] == "geographic_huc2_grouping_no_regulation_class"
    assert set(strata["regulation_stratum"]["groups"]) == {"01", "02", "03", "04"}
    train.metadata["regulation_class"] = ["natural", "regulated"] * 13
    classified = h.freeze_hydrologic_strata("usgs_conus_L2_q", train, fit)
    regulation = h.hydrologic_strata(classified, held, y, np.ones_like(y), 1.)["regulation_stratum"]
    assert regulation["kind"] == "regulation_class"
    assert set(regulation["groups"]) == {"natural", "regulated"}
    lama = h.freeze_hydrologic_strata(h.LAMAH, train, fit)
    assert h.hydrologic_strata(lama, held, y, np.ones_like(y), 1.)[
        "regulation_stratum"] == "not_applicable_degimpact_excluded"


def test_hydro_common_mode_uses_only_observed_installed_sites():
    train = verify._synthetic_panel(US)
    fit = hydro.a._prefix(train, len(train.y))
    strata = hydro.freeze_hydrologic_strata(US, train, fit)
    cell = dict(rotation=0, layout="P2_phys", fraction=.1, budget=2, scale=1.,
                sites=np.array([0, 1]), held=np.array([2]))
    frozen = dict(strata=strata, mu=fit.mu, cells=[cell])
    y = np.full((4, len(fit.mu)), 100.)
    installed = np.array([[1., -1.], [np.nan, 2.], [np.nan, np.nan], [-20., np.nan]])
    y[:, :2] = fit.mu[:2] + fit.sd[:2] * installed
    y[:, 2] = [fit.mu[2], fit.mu[2] + 2 * fit.sd[2], fit.mu[2], 0.]
    z = hydro._standardized(y, fit.mu, fit.sd)
    report, _ = hydro._operator_scores(frozen, None, y, z, None)
    assert report["cells"][0]["physical"] < 1e-13


def test_installed_physical_mean_and_target_climatology_fallback():
    installed = np.array([[1., 5.], [np.nan, 9.], [np.nan, np.nan], [-1., np.nan]])
    prediction = hydro._installed_physical_mean(installed, np.array([7., -2.]))
    np.testing.assert_array_equal(prediction, [[3., 3.], [9., 9.], [7., 0.], [0., 0.]])


def test_hydro_six_required_comparisons_on_one_common_service():
    controls = ["reversed_directed", "symmetrized", "matched_rewired", "covariance_only",
                "common_mode_only", "installed_physical_mean"]
    assert spec.SPEC["directed_mechanism"]["comparators"] == controls
    scores = {name: dict.fromkeys(hydro.SERVICES, 1.) for name in controls}
    scores["downstream_directed"] = dict.fromkeys(hydro.SERVICES, .98)

    def passed():
        return hydro.directed_mechanism_passed(scores, .50, [.40]*25)

    assert passed()
    scores["symmetrized"] = dict.fromkeys(hydro.SERVICES, .50)
    assert not passed()
    scores["symmetrized"] = dict.fromkeys(hydro.SERVICES, 1.)
    for control in controls:
        row = scores.pop(control)
        assert not passed()
        scores[control] = row
        for invalid in (None, 0., -1., np.nan, np.inf):
            row["physical"] = invalid
            assert not passed() and hydro._relative_gain(.98, invalid) is None
        row["physical"] = 1.
    assert hydro._relative_gain(0., 0.) is None
    for invalid in (None, np.nan, np.inf):
        assert hydro._relative_gain(invalid, 1.) is None
        assert not hydro.directed_mechanism_passed(scores, .5, [.4]*24 + [invalid])
    scores["symmetrized"]["physical"] = .98
    scores["installed_physical_mean"]["equal_site_standardized"] = .98
    assert not passed()


def test_hydro_directional_margin_and_empirical_tail():
    from sensingcompress.v2 import phase2d_tier2_hydrology_harness as h

    scores = {name: dict(physical=1., equal_site_standardized=1.)
              for name in spec.SPEC["directed_mechanism"]["comparators"]}
    scores["downstream_directed"] = dict(physical=.99, equal_site_standardized=1.01)
    assert h.directed_mechanism_passed(scores, .5, [.4]*25)
    assert not h.directed_mechanism_passed(scores, .5, [.4]*24)
    assert not h.directed_mechanism_passed(scores, .5, [.4]*24 + [.5])
    assert not h.directed_mechanism_passed(scores, .5, [.4]*24 + [.5-5e-13])
    scores["downstream_directed"]["equal_site_standardized"] = 1.011
    assert not h.directed_mechanism_passed(scores, .5, [.4]*25)
    scores["downstream_directed"]["equal_site_standardized"] = 1.
    scores["common_mode_only"]["physical"] = .999
    assert not h.directed_mechanism_passed(scores, .5, [.4]*25)
    scores["common_mode_only"]["physical"] = 1.
    scores["covariance_only"]["physical"] = .999
    assert not h.directed_mechanism_passed(scores, .5, [.4]*25)


def test_hydro_lags_fit_observed_responses_only():
    from scipy import sparse

    # 0 -> 1 -> 2. Held gauges 3 and 4 have complete and absent responses.
    w = sparse.csr_matrix(([1., 1.], ([0, 1], [1, 2])), shape=(5, 5))
    z = np.random.default_rng(23).normal(size=(101, 5))
    z[1:, 1] = 2 * z[:-1, 0] + z[:-1, 2]
    mask = np.ones_like(z, dtype=bool)
    mask[2::2, 1] = False
    mask[:, 4] = False
    z[~mask] = 0.
    sites, held = np.array([0, 2]), np.array([1, 3, 4])
    lag = hydro._freeze_lags(z, mask, sites, held, w)
    obs = mask[1:, 1]
    assert obs.sum() == 50
    for key, col in (("upstream", 0), ("reversed", 2)):
        x = z[:-1, col][obs]
        nuisance = z[:-1, sites][obs].mean(axis=1)
        expected = (x @ (z[1:, 1][obs] - nuisance)) / (x @ x + .01 * obs.sum())
        np.testing.assert_allclose(lag[key]["weights"], [expected], atol=1e-13, rtol=0)
    design = np.column_stack((z[1:, sites], z[:-1, sites]))
    for j, col in enumerate(held[:2]):
        rows = mask[1:, col]
        x = design[rows]
        expected = np.linalg.solve(x.T @ x + .01 * len(x) * np.eye(4), x.T @ z[1:, col][rows])
        np.testing.assert_allclose(lag["gain"][:, j], expected, atol=1e-13, rtol=0)
    assert not lag["gain"][:, 2].any()


@pytest.mark.parametrize("n_sites", [3, 18])
def test_hydro_lags_share_one_solve_per_response_mask(n_sites):
    from scipy import sparse
    from unittest.mock import patch

    sites = np.arange(n_sites)
    held = n_sites + np.arange(6)
    z = np.random.default_rng(21).normal(size=(61, n_sites + len(held)))
    mask = np.ones_like(z, dtype=bool)
    mask[::3, 0] = False
    mask[1::2, held[:2]] = False
    mask[2::3, held[2:4]] = False
    mask[:, held[-1]] = False
    w = sparse.csr_matrix((z.shape[1], z.shape[1]))
    with patch.object(hydro.linalg, "solve", wraps=hydro.linalg.solve) as solve:
        gain = hydro._freeze_lags(z, mask, sites, held, w)["gain"]
    assert solve.call_count == 3  # Two incomplete masks and one complete response.
    inputs = np.where(mask[:, sites], z[:, sites], 0.)
    design = np.column_stack((inputs[1:], inputs[:-1]))
    expected = np.zeros_like(gain)
    for j, col in enumerate(held[:-1]):
        obs = mask[1:, col]
        x = design[obs]
        expected[:, j] = np.linalg.solve(x.T @ x + .01 * len(x) * np.eye(2*n_sites),
                                         x.T @ z[1:, col][obs])
    assert np.max(np.abs(gain - expected)) < 1e-13


def test_hydro_rotation_seed_at_warmup_calibration_and_freeze():
    train = verify._synthetic_panel(US)
    train.y[:-115, 0] = 10.  # Gauge 0 first acquires variation during G3 calibration.
    state = run._freeze_panel(US, train, verify._synthetic_adapter())
    assert len(state["g3"]) == len(state["rotations"]) == 3
    for r, (design, policy) in enumerate(zip(state["rotations"], state["g3"], strict=True)):
        pool = design["pool"]
        cap = design["scaling_grid"]["max_budget_cap"]
        replay = [policy["warmup"], *policy["origins"]]
        assert len(replay) == 7
        for i, row in enumerate(replay):
            stop = len(train.y) - 210 + 30*i
            eligible = pool[pool != 0] if stop <= len(train.y) - 115 else pool
            expected = np.random.default_rng(20261223 + r).permutation(eligible)[:cap]
            np.testing.assert_array_equal(row["orders"]["random"], expected)
        final = np.random.default_rng(20261223 + r).permutation(pool)[:cap]
        np.testing.assert_array_equal(design["orders"]["random"], final)
        np.testing.assert_array_equal(policy["installation_orders"]["random"], train.site_ids[final])


def test_hydro_component_spectra_and_fusion_match_dense_disconnected_reference():
    from scipy import linalg, sparse

    # Two interleaved three-node paths and two isolates tie at eigenvalue 1.
    a = sparse.csr_matrix(([.35, .9, .7, .5], ([0, 2, 1, 3], [2, 4, 3, 5])), shape=(8, 8))
    w = a + a.T
    z = np.random.default_rng(23).normal(size=(43, 8))
    lap = hydro.spectral.sparse_laplacian(w)
    values, vectors = linalg.eigh(lap.toarray())
    fractions = np.square(z @ vectors).sum(0) / np.square(z).sum()
    expected = hydro.e1.tied_retention(values, fractions, 3)
    residual = z - z.mean(1, keepdims=True)
    raw, spatial = hydro._component_retention(w, z, z_perp=residual)
    assert abs(raw - expected) < 1e-12
    positive = values > 1e-10
    energy = np.square(residual @ vectors[:, positive]).sum(0)
    reference = hydro.e1.tied_retention(values[positive], energy / energy.sum(), 1)
    assert abs(spatial - reference) < 1e-12
    # Opposing component zero modes can have zero global mean but no positive energy.
    degree_root = np.sqrt(np.asarray(w.sum(1)).ravel())
    null = degree_root.reshape(1, -1)
    null[:, 1::2] *= -null[:, ::2].sum() / null[:, 1::2].sum()
    assert abs(null.sum()) < 1e-12 and np.square(null).sum() > 1
    assert hydro._component_retention(w, null, z_perp=null)[1] is None
    lw = z.T @ z / len(z)
    dense = hydro.pl._fused(lw, None, lap, "covariance", .25, .01)
    assert np.max(np.abs(hydro._fused_sym_cov(lw, w) - dense)) < 1e-13


def _hydro_counterexample(w, coords):
    from types import SimpleNamespace

    n = len(coords)
    y = np.tile(np.array([9., 12., 9.])[:, None], (40, n))
    train = SimpleNamespace(y=y, mask=np.isfinite(y), nonnegative=True, coords=coords,
                            W_phys_directed=w, W_phys=w.maximum(w.T), metadata={})
    fit = hydro.a._prefix(train, len(y))
    rotations = [(np.delete(np.arange(n), i), np.array([i])) for i in range(3)]
    orders = [dict(P2_phys=p, P2_std=p[::-1]) for p, _ in rotations]
    frozen = hydro.freeze_directed_mechanism(spec.PRIMARY[0], train, fit, rotations, orders, [1.]*3)
    assert len(frozen["matched"]) == 25
    return frozen


def test_hydro_isolated_gauge_null_and_shared_qc_operators():
    from scipy import sparse
    from unittest.mock import patch

    train = verify._synthetic_panel(spec.PRIMARY[0])
    w = sparse.block_diag([train.W_phys_directed, sparse.csr_matrix((1, 1))], format="csr")
    frozen = _hydro_counterexample(w, np.vstack([train.coords, [41., -90.]]))
    y = np.full((731, 27), 10.)
    y[:, -1] += np.sin(np.arange(731))
    clean = y.copy()
    clean[:, -1] = np.nan
    with (patch.object(hydro.spectral, "sparse_laplacian", wraps=hydro.spectral.sparse_laplacian) as sym,
          patch.object(hydro.spectral, "directed_routing_laplacian",
                       wraps=hydro.spectral.directed_routing_laplacian) as directed,
          patch.object(hydro, "_fused_sym_cov", wraps=hydro._fused_sym_cov) as blocks,
          patch.object(hydro.pl, "_fused", wraps=hydro.pl._fused) as dense):
        reports = hydro.evaluate_directed_mechanism(frozen, y_list={"operational": y, "clean": clean})
    assert sym.call_count == 26 + len(frozen["distance_2bin_matched"])
    assert blocks.call_count == 26
    assert directed.call_count == dense.call_count == 2
    assert reports["clean"]["Q1_topology_empirical_p"] is None
    row = reports["operational"]
    assert (row["n_zero"], row["n_isolated"], row["k_eff"]) == (1, 1, 4)
    assert row["Q1_downstream_chung"] > 0 and row["Q1_reversed_chung"] > 0
    assert all(seed["Q1"] == row["symmetrized_Q1"] == 0 for seed in row["matched_rewired"])
    assert hydro._empirical_p(row["symmetrized_Q1"], [s["Q1"] for s in row["matched_rewired"]]) == 1.
    assert row["Q1_topology_empirical_p"] > .05 and not row["passed"]


def test_hydro_identical_signals_on_weighted_forest():
    from scipy import sparse

    rng = np.random.default_rng(123)
    coords = rng.uniform([-92, 40], [-80, 48], (128, 2))[:, ::-1]
    weights = rng.uniform(.2, 1., 127)
    weights[63] = 0.  # Two weighted paths with distinct edge weights.
    w = sparse.diags(weights, 1, format="csr")
    frozen = _hydro_counterexample(w, coords)
    y = np.tile(10. + np.sin(np.arange(731))[:, None], (1, 128))
    row = hydro.evaluate_directed_mechanism(frozen, y_list={"operational": y})["operational"]
    assert (row["n_zero"], row["n_isolated"], row["k_eff"]) == (2, 0, 15)
    null = [seed["Q1"] for seed in row["matched_rewired"]]
    assert min(row["Q1_downstream_chung"], row["Q1_reversed_chung"]) > max(null)
    assert row["symmetrized_Q1_spatial_nontrivial"] is None
    assert row["Q1_topology_empirical_p"] is None and not row["passed"]


@pytest.fixture(scope="module")
def weighted_forest_reports():
    from copy import deepcopy
    from scipy import sparse
    from types import SimpleNamespace

    rng = np.random.default_rng(123)
    x = rng.uniform([40, -92], [41, -91], (64, 2))
    coords = np.stack([x, x + rng.uniform(-.05, .05, x.shape)], axis=1).reshape(128, 2)
    xyz = hydro.e1._unit_vectors(coords[:, ::-1])
    d = 2 * 6371.0088 * np.arcsin(np.linalg.norm(np.diff(xyz, axis=0), axis=1) / 2)
    weights = np.exp(-d / 50)
    weights[63] = 0
    w = sparse.diags(weights, 1, format="csr").T.tocsr()
    yf = 10 + rng.normal(size=(1461, 128))
    train_y = (yf - yf.mean(0)) / yf.std(0) + 10
    train = SimpleNamespace(y=train_y, mask=np.isfinite(train_y), coords=coords,
                            site_ids=np.arange(1000, 1128).astype(str), W_phys_directed=w, W_phys=w+w.T,
                            metadata=dict(huc2=["01"]*64 + ["02"]*64), domain="hydrology",
                            unit="m^3/s", nonnegative=True)
    state = run._freeze_panel(US, train, verify._synthetic_adapter())
    rotations = [(row["pool"], row["held"]) for row in state["rotations"]]
    paired = run.PairedUncertainty(US, state["basin_groups"], rotations)
    t = np.arange(731)[:, None]
    common = np.tile(10 + np.sin(t), (1, 128))
    # Both published fixtures draw their next samples from this state.
    iid_driver = deepcopy(rng).normal(size=(731, 1))
    noisy = common + rng.normal(0, .1, common.shape)
    # Edges run from j to j-1. The wave travels one gauge downstream per day.
    j = np.arange(128) % 64
    river = 10 + np.exp(-j / 32) * np.sin(2 * np.pi * (t + j) / 192)
    reports = hydro.evaluate_directed_mechanism(
        state["directed"], dict(common=common, noisy=noisy, wave=river), uncertainty=paired)
    amplitude = np.exp(-j / 32)
    shuffle = np.random.default_rng(79).permutation(len(t))
    reports.update(hydro.evaluate_directed_mechanism(
        state["directed"], dict(permuted_wave=river[shuffle], synchronous=10 + amplitude*np.sin(t),
                                iid_common=10 + amplitude*iid_driver)))
    # The installed physical mean is exact even when training climatologies differ.
    train.y = train_y - 2*amplitude
    other = run._freeze_panel(US, train, verify._synthetic_adapter())
    reports.update(hydro.evaluate_directed_mechanism(other["directed"], dict(same_flow=common)))
    return reports


@pytest.mark.parametrize("case", ["common", "noisy"])
def test_weighted_forest_rejects_common_signal(weighted_forest_reports, case):
    row = weighted_forest_reports[case]
    assert not row["passed"] and len(row["matched_rewired"]) == 25
    assert (row["n_zero"], row["n_pos"], row["k_pos"]) == (2, 126, 13)
    # The former raw statistic still reproduces the false positive.
    raw_null = [seed["Q1_raw"] for seed in row["matched_rewired"]]
    assert hydro._empirical_p(row["controls"]["symmetrized"]["Q1_raw"], raw_null) == 1/26
    if case == "common":
        assert row["symmetrized_Q1_spatial_nontrivial"] is None
        assert row["Q1_topology_empirical_p"] is None
    else:
        assert row["symmetrized_Q1_spatial_nontrivial"] is not None
        assert row["Q1_topology_empirical_p"] > .05
    for service in hydro.SERVICES:
        assert row["nrmse"]["common_mode_only"][service] < row["nrmse"]["downstream_directed"][service]
        paired = row["uncertainty"]["common_mode_only"]
        assert paired["bootstrap"][service]["usable"] == 1000
        assert paired["deletion"][service]["usable"] == 2


def test_weighted_forest_wave_is_a_same_day_comparison(weighted_forest_reports):
    row = weighted_forest_reports["wave"]
    shuffled = weighted_forest_reports["permuted_wave"]
    assert row["passed"] and shuffled["passed"]
    assert row["topology_retention_passed"] and row["Q1_topology_empirical_p"] == 1/26
    assert row["symmetrized_Q1_spatial_nontrivial"] > max(row["matched_rewired_Q1_spatial_nontrivial"])
    comparators = spec.SPEC["directed_mechanism"]["comparators"]
    assert set(row["uncertainty"]) == set(comparators)
    for service in hydro.SERVICES:
        for control in comparators:
            assert row["nrmse"]["downstream_directed"][service] < .99 * row["nrmse"][control][service]
            assert row["uncertainty"][control]["bootstrap"][service]["usable"] == 1000
            assert row["uncertainty"][control]["deletion"][service]["usable"] == 2
        for name in spec.SPEC["directed_mechanism"]["controls"]:
            assert abs(row["nrmse"][name][service] - shuffled["nrmse"][name][service]) < 1e-12


def test_identical_physical_flows_fail_despite_spatial_retention(weighted_forest_reports):
    row = weighted_forest_reports["same_flow"]
    assert row["topology_retention_passed"] and not row["predictive_advantage_passed"]
    assert not row["passed"]
    for service in hydro.SERVICES:
        assert row["nrmse"]["installed_physical_mean"][service] < 1e-12
        assert row["nrmse"]["downstream_directed"][service] > 0.
    controls = row["controls"]
    for baseline, primary in zip(controls["installed_physical_mean"]["cells"],
                                 controls["downstream_directed"]["cells"], strict=True):
        for key in ("rotation", "layout", "fraction", "budget", "cells", "sites", "adequate"):
            assert baseline[key] == primary[key]
        assert baseline["strata"].keys() == primary["strata"].keys()


def test_predictive_reports_never_identify_propagation(weighted_forest_reports):
    for case, row in weighted_forest_reports.items():
        assert row["endpoint_name"] == "directed_spatial_prior_predictive_advantage"
        assert row["causal_propagation"] == "not_identified"
        assert row["passed"] is row[row["endpoint_name"]]
        assert row["passed"] is (row["topology_retention_passed"] and row["predictive_advantage_passed"])
        if case in ("synchronous", "iid_common"):
            assert row["passed"]
        lag = row["lag_analysis"]
        assert lag["role"] == "descriptive_only" and lag["causal_propagation"] == "not_identified"
        assert lag["historical_held_target_used"] is False
        assert (lag["first_target_day_index"], lag["last_target_day_index"]) == (1, 730)
        for cell in lag["cells"]:
            assert "causal_ridge" not in cell
            joint, ahead = cell["contemporaneous_plus_lagged"], cell["one_day_ahead"]
            assert joint["time_of_issue"] == "<= t" and joint["max_input_day_index"] == 730
            assert ahead["time_of_issue"] == "<= t-1" and ahead["max_input_day_index"] == 729
            for key in ("upstream_on_common", "reversed_on_common", "nuisance_on_common"):
                assert ahead[key]["cells"] == ahead["common_target_days"]


def test_delayed_common_forcing_can_favor_upstream_without_propagation():
    # Each site responds independently to the same driver at delays 0, 1 and 2.
    rng = np.random.default_rng(1501)
    driver = rng.normal(size=5200)
    background = rng.normal(size=len(driver))
    target = np.roll(driver, 1)[3:]

    def rmse(source):
        design = np.column_stack((background[2:-1], source[2:-1]))
        beta = np.linalg.lstsq(design[:3000], target[:3000], rcond=None)[0]
        return np.sqrt(np.mean((design[3000:] @ beta - target[3000:])**2))

    assert rmse(driver) < 1e-10 and rmse(np.roll(driver, 2)) > .9
