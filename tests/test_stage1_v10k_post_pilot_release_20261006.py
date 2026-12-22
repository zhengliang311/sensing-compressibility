"""New release contracts only; accepted Stage 1 solvers are never invoked."""

from __future__ import annotations

import copy
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from scripts.revision import build_stage1_v10k_post_pilot_release_20261006 as release

REPOSITORY = Path(__file__).resolve().parents[1]


@pytest.fixture
def mock_preparation(tmp_path: Path) -> tuple[Path, Path]:
    """Copy only existing tiny spectral artifacts; fabricate no real acceptance."""
    root, terminals = tmp_path / "repository", tmp_path / "mock_terminals"
    paths = [release.BATCH_REL]
    copied = []
    for leaf in release.LEAVES:
        paths.extend(f"{release.RESULT_REL}/{leaf['prefix']}{suffix}" for suffix in
                     (".json", ".npz", ".time.txt"))
        directory = terminals / leaf["prefix"]
        directory.mkdir(parents=True)
        terminal = {"run_id": leaf["run_id"], "status": "complete", "exit_code": 0,
                    "solver_returncode": 0, "sha256": leaf["sha256"],
                    "reason": "success" if leaf["family"] == "direct"
                    else "scientific_result_published"}
        publication = {"sha256": leaf["sha256"], "json_published_last": True}
        completed = {"state": "COMPLETED", "run_id": leaf["run_id"],
                     "canonical_prefix": f"{release.REMOTE_ROOT}/{release.RESULT_REL}/{leaf['prefix']}",
                     "sha256": leaf["sha256"]}
        if leaf["family"] == "slurm":
            identity = {"slurm_job_id": leaf["job_id"], "prefix": leaf["prefix"],
                        "interval": leaf["interval"]}
            terminal.update(identity)
            publication.update(identity, state="COMPLETED", run_id=leaf["run_id"])
            completed.update(publication)
        for name, payload in (("exit", terminal), ("published", publication), ("complete", completed)):
            body = json.dumps(payload).encode("utf-8")
            (directory / f"{name}.json").write_bytes(body)
            copied.append({"prefix": leaf["prefix"], "name": f"{name}.json",
                           "remote_relative_path": release.terminal_relative_paths(leaf)[name],
                           "sha256": hashlib.sha256(body).hexdigest(), "size": len(body)})
    (terminals / "copy_manifest.json").write_text(json.dumps({
        "state": "SMALL_TERMINAL_RECORDS_COPIED", "file_count": 18,
        "total_bytes": sum(item["size"] for item in copied),
        "remote_root": release.REMOTE_ROOT, "records": copied}), encoding="utf-8")
    for _, parent, _, _, _ in release.GROUPS:
        paths.extend(f"{release.PARENT_REL}/{parent}{suffix}" for suffix in (".json", ".npz"))
    for relative in paths:
        destination = root / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPOSITORY / relative, destination)
    return root, terminals


def test_new_release_uses_four_boundaries_and_true_sequence7_replacement(mock_preparation):
    record = release.build_release(*mock_preparation)
    assert record["state"] == "RELEASE_VERIFIED"
    assert record["target"] == release.TARGET
    assert [item["sequence"] for item in record["boundary_reviews"]] == [1, 3, 5, 7]
    assert [item["accepted_count"] for item in record["boundary_reviews"]] == [164, 183, 245, 267]
    assert record["pilot_release"]["sequence7_replacement"]["interval"] == [0.975, 0.9875]
    assert len(record["pilot_release"]["sequence7_replacement"]["accepted_leaf_prefixes"]) == 3
    assert record["historical_parent_reconciliation"] == "pending_all_ten_original_parents"
    assert record["submission_evidence_status"] == "provisional_excluded"
    assert not (mock_preparation[0] / release.OUTPUT_REL).exists()
    assert len(record["evidence_files"]) == 45


def test_missing_real_receipt_is_incomplete_and_has_exact_readonly_path(mock_preparation):
    root, terminals = mock_preparation
    # A distinct empty evidence directory models no copied receipts, not a retry.
    record = release.build_release(root, terminals / "absent")
    assert record["state"] == "INCOMPLETE"
    assert len(record["missing_terminal_evidence"]) == 18
    assert record["missing_terminal_evidence"][0]["remote_path"] == (
        f"{release.REMOTE_ROOT}/.direct_runs/stage1_v10k/{release.LEAVES[0]['run_id']}/exit.json")
    assert not (root / release.OUTPUT_REL).exists()


@pytest.mark.parametrize("leaf_index,label,key,value", [
    (0, "exit", "run_id", "different_run"),
    (1, "exit", "reason", "scientific_result_published"),
    (2, "complete", "state", "FAILED"),
    (3, "exit", "slurm_job_id", "19122"),
    (4, "published", "json_published_last", False),
    (5, "complete", "sha256", {}),
])
def test_wrong_terminal_identity_cannot_release(mock_preparation, leaf_index, label, key, value):
    root, terminals = mock_preparation
    path = terminals / release.LEAVES[leaf_index]["prefix"] / f"{label}.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload[key] = value
    body = json.dumps(payload).encode("utf-8")
    path.write_bytes(body)
    # Keep mock transfer verification consistent, so the test reaches identity checking.
    manifest_path = terminals / "copy_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    for item in manifest["records"]:
        if item["prefix"] == release.LEAVES[leaf_index]["prefix"] and item["name"] == f"{label}.json":
            item.update(sha256=hashlib.sha256(body).hexdigest(), size=len(body))
    manifest["total_bytes"] = sum(item["size"] for item in manifest["records"])
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(release.ReleaseError, match="identity differs"):
        release.build_release(root, terminals)


def test_existing_accepted_bytes_cannot_be_substituted(mock_preparation):
    root, terminals = mock_preparation
    path = root / f"{release.RESULT_REL}/{release.LEAVES[0]['prefix']}.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(release.ReleaseError, match="accepted source bytes differ"):
        release.build_release(root, terminals)


@pytest.mark.parametrize("failure", ["cut", "equal", "count", "spectral", "modal"])
def test_new_boundary_review_rejects_unreleased_scientific_mismatch(failure):
    sequence, parent, boundary, indices, count = release.GROUPS[0]
    lower = np.linspace(1.04376, boundary - 2e-5, 164)
    upper = np.linspace(boundary + 2e-5, 1.04999, count - 164)
    diagnostic = np.concatenate((lower, upper))
    parent_energy = np.ones(count)
    accepted_values, accepted_energy = lower.copy(), np.ones(164)
    if failure == "cut":
        diagnostic[164] = boundary + 5e-9
    elif failure == "equal":
        diagnostic[164] = boundary
    elif failure == "count":
        diagnostic[163] = boundary + 1e-5
    elif failure == "spectral":
        accepted_values[0] += 2e-8
    elif failure == "modal":
        accepted_energy[0] += 2e-6
    with pytest.raises(release.ReleaseError):
        release.review_shared_boundary(sequence, parent, boundary, indices, count,
            diagnostic, parent_energy,
            {release.LEAVES[0]["prefix"]: (accepted_values, accepted_energy)})


@pytest.mark.parametrize("key,value", [
    ("target", {"sequence": 8, "interval": [0.9875, 1.0]}),
    ("pilot_release", {}),
    ("scientific_contract", {"tol": 1e-8}),
])
def test_consumer_rejects_changed_release_definition(mock_preparation, key, value):
    record = release.build_release(*mock_preparation)
    record[key] = value
    with pytest.raises(release.ReleaseError, match="release identity differs"):
        release.verify_release_record(record)


def test_consumer_rejects_removed_boundary_or_evidence(mock_preparation):
    record = release.build_release(*mock_preparation)
    changed = copy.deepcopy(record)
    changed["boundary_reviews"].pop()
    with pytest.raises(release.ReleaseError, match="four required"):
        release.verify_release_record(changed)


def test_copied_terminal_bytes_must_match_transfer_record(mock_preparation):
    root, terminals = mock_preparation
    path = terminals / release.LEAVES[0]["prefix"] / "exit.json"
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(release.ReleaseError, match="copied terminal size differs"):
        release.build_release(root, terminals)


def test_consumer_enforces_known_and_copied_source_bindings(mock_preparation):
    record = release.build_release(*mock_preparation)
    changed = copy.deepcopy(record)
    changed["evidence_files"][0]["sha256"] = "a" * 64
    with pytest.raises(release.ReleaseError, match="known release source identity differs"):
        release.verify_release_record(changed)
    changed = copy.deepcopy(record)
    terminal = next(item for item in changed["evidence_files"]
                    if item["remote_relative_path"].startswith(".direct_runs"))
    terminal["sha256"] = "a" * 64
    with pytest.raises(release.ReleaseError, match="copied terminal binding differs"):
        release.verify_release_record(changed)
    changed = copy.deepcopy(record)
    changed["evidence_files"].pop()
    with pytest.raises(release.ReleaseError, match="closure differs"):
        release.verify_release_record(changed)


def test_runtime_binding_checks_bytes_without_recomputing_science(mock_preparation):
    root, terminals = mock_preparation
    record = release.build_release(root, terminals)
    for leaf in release.LEAVES:
        for label, relative in release.terminal_relative_paths(leaf).items():
            destination = root / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(terminals / leaf["prefix"] / f"{label}.json", destination)
    release.verify_evidence_files(record, root)
    path = root / record["evidence_files"][0]["remote_relative_path"]
    path.write_bytes(path.read_bytes() + b"\n")
    with pytest.raises(release.ReleaseError, match="evidence size changed"):
        release.verify_evidence_files(record, root)
