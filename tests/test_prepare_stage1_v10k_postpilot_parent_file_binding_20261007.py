"""Synthetic byte identities only; no real source, release, array or runtime observations."""

from copy import deepcopy
import hashlib
import json

import pytest

from scripts.revision import prepare_stage1_v10k_postpilot_parent_file_binding_20261007 as preparation


def inputs(sequence=2):
    parent, lower, upper, interval, count, run, job = preparation.TARGETS[sequence]
    worker = preparation.worker
    relative = dict(release=worker.RELEASE, lower_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{lower}.json",
        parent_summary=f"{worker.BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{worker.BASE}/v10k_slepc_slices/{parent}.npz",
        upper_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_npz=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.npz",
        upper_publication=f".slurm_runs/stage1_v10k/{run}/published.json")
    observations = {role: dict(path=f"{worker.ROOT}/{path}", size=12, sha256="a" * 64)
                    for role, path in relative.items()}
    release = dict(schema="stage1_v10k_post_pilot_release_v1", state="RELEASE_VERIFIED",
        historical_parent_reconciliation="pending_all_ten_original_parents", submission_evidence_status="provisional_excluded",
        evidence_files=[dict(remote_relative_path=relative[role], size=12, sha256="a" * 64)
                        for role in ("lower_summary", "parent_summary", "parent_npz")],
        boundary_reviews=[dict(sequence=sequence - 1, parent_prefix=parent,
                              accepted_leaf_prefixes=[lower], boundary_review_passed=True)])
    publication = dict(sequence=sequence, prefix=upper, run_id=run, slurm_job_id=job, interval=interval,
        state="COMPLETED", json_published_last=True, tol=1e-9, residual_gate=1e-7, validation=dict(n_eigenpairs=count),
        canonical={suffix: observations[role]["path"] for role, suffix in (("upper_summary", "json"), ("upper_npz", "npz"))},
        sha256=dict(json="a" * 64, npz="a" * 64))
    def raw(record, role):
        body = json.dumps(record).encode()
        observations[role].update(size=len(body), sha256=hashlib.sha256(body).hexdigest())
        return body
    release_body, publication_body = raw(release, "release"), raw(publication, "upper_publication")
    sources = {role: dict(path=f"/explicit/observed/source/{name}", size=12, sha256="b" * 64)
               for role, name in preparation.SOURCE_NAMES.items()}
    runtime = dict(python_executable="/explicit/observed/runtime/python", python_version="observed-python",
                   numpy_version="observed-numpy")
    return [sequence, release_body, publication_body, observations, sources, runtime,
            f"logs/stage1_v10k_postpilot_parent_comparison_20261007/synthetic_seq{sequence}.json"]


@pytest.mark.parametrize("sequence", [2, 4])
def test_candidate_is_unreviewed_and_preserves_observations(sequence):
    args = inputs(sequence)
    before = deepcopy(args)
    candidate = preparation.build_binding(*args)
    assert candidate["schema"] == preparation.worker.SCHEMA
    assert candidate["state"] == "PREPARATION_ONLY" and candidate["reviewed"] is False
    assert candidate["scientific_execution_authorized"] is False
    assert args == before and candidate["files"] == args[3] and candidate["runtime"] == args[5]
    candidate["sources"]["worker"]["size"] = 1
    assert args == before


@pytest.mark.parametrize("failure", ["coordinate", "missing_source", "source_path", "source_size", "source_directory",
    "missing_runtime", "empty_version", "runtime_path", "lower_npz", "input_path", "release_bytes",
    "publication_bytes", "release_pin", "publication_pin", "lower_review", "output"])
def test_missing_observation_or_pin_mismatch_holds(failure):
    args = inputs()
    if failure == "coordinate": args[0] = 8
    elif failure == "missing_source": args[4].pop("guard")
    elif failure == "source_path": args[4]["worker"]["path"] = "relative.py"
    elif failure == "source_size": args[4]["guard"]["size"] = 0
    elif failure == "source_directory": args[4]["comparison"]["path"] = "/different/stage1_v10k_postpilot_parent_comparison_20261007.py"
    elif failure == "missing_runtime": args[5].pop("numpy_version")
    elif failure == "empty_version": args[5]["python_version"] = ""
    elif failure == "runtime_path": args[5]["python_executable"] = "python"
    elif failure == "lower_npz": args[3]["lower_npz"] = {}
    elif failure == "input_path": args[3]["parent_summary"]["path"] = "/different.json"
    elif failure == "release_bytes": args[1] += b"changed"
    elif failure == "publication_bytes": args[2] += b"changed"
    elif failure in ("release_pin", "publication_pin", "lower_review"):
        index, role = (2, "upper_publication") if failure == "publication_pin" else (1, "release")
        record = json.loads(args[index])
        if failure == "release_pin": record["evidence_files"][0]["sha256"] = "c" * 64
        elif failure == "publication_pin": record["sha256"]["npz"] = "c" * 64
        else: record["boundary_reviews"][0]["parent_prefix"] = "other"
        args[index] = json.dumps(record).encode()
        args[3][role].update(size=len(args[index]), sha256=hashlib.sha256(args[index]).hexdigest())
    else: args[6] = "logs/settled.json"
    with pytest.raises(ValueError): preparation.build_binding(*args)
