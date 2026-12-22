"""Pure, preparation-only constructor; supplied observations are not production review.

No files, arrays, runtime, SSH or execution entry are read or invoked. Existing
release/publication pins are consumed, never reconstructed from scientific data.
"""

from copy import deepcopy
import hashlib
import json
from pathlib import PurePosixPath

from scripts.revision import stage1_v10k_postpilot_parent_file_worker_20261007 as worker

TARGETS = {
    2: ("all4_w10_104375_105000", "all4_w10_10437500_10468750_recert_r2",
        "all4_w10_10468750_10500000_recert_r2", [1.046875, 1.05], 197,
        "seq2_10468750_10500000_r2_slurm_20261006T074837Z", "19254"),
    4: ("all4_w10_105000_105625", "all4_w10_10500000_10531250_recert_r3",
        "all4_w10_10531250_10562500_recert_r2", [1.053125, 1.05625], 175,
        "seq4_10531250_10562500_r2_slurm_20261006T080942Z", "19261"),
}
SOURCE_NAMES = dict(worker="stage1_v10k_postpilot_parent_file_worker_20261007.py",
    comparison="stage1_v10k_postpilot_parent_comparison_20261007.py",
    guard="hpc_compute_guard.py", release="build_stage1_v10k_post_pilot_release_20261006.py")
RUNTIME_KEYS = {"python_executable", "python_version", "numpy_version"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(record, expected_path=None):
    require(isinstance(record, dict) and {"path", "size", "sha256"} <= record.keys(),
            "file observation missing")
    path = PurePosixPath(record["path"])
    require(path.is_absolute() and ".." not in path.parts and
        (expected_path is None or record["path"] == expected_path), "explicit observed path differs")
    require(type(record["size"]) is int and 0 < record["size"] <= 65536 and
        isinstance(record["sha256"], str) and len(record["sha256"]) == 64 and
        all(char in "0123456789abcdef" for char in record["sha256"]), "file identity missing")


def supplied_json(body, observed, label):
    require(isinstance(body, bytes) and len(body) == observed["size"] and
        hashlib.sha256(body).hexdigest() == observed["sha256"], f"{label} observed bytes differ")
    return json.loads(body)


def build_binding(sequence, release_bytes, upper_publication_bytes, file_observations,
                  source_observations, runtime_observation, output_relative_path):
    """Return a worker-shaped candidate which deliberately fails its production review guard."""
    require(type(sequence) is int and sequence in TARGETS, "only fixed sequences 2/4 are supported")
    parent, lower, upper, interval, count, run_id, job = TARGETS[sequence]
    paths = dict(release=worker.RELEASE,
        lower_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{lower}.json",
        upper_publication=f".slurm_runs/stage1_v10k/{run_id}/published.json",
        upper_summary=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_npz=f"{worker.BASE}/v10k_slepc_slices_r2/{upper}.npz",
        parent_summary=f"{worker.BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{worker.BASE}/v10k_slepc_slices/{parent}.npz")
    require(isinstance(file_observations, dict) and set(file_observations) == worker.ROLES,
            "fixed seven-file observation closure required")
    for role, relative in paths.items():
        identity(file_observations[role], f"{worker.ROOT}/{relative}")
    require(isinstance(source_observations, dict) and set(source_observations) == set(SOURCE_NAMES),
            "four actual source observations required")
    for role, name in SOURCE_NAMES.items():
        identity(source_observations[role])
        require(PurePosixPath(source_observations[role]["path"]).name == name,
                "source module observation differs")
    directory = PurePosixPath(source_observations["worker"]["path"]).parent
    require(all(PurePosixPath(source_observations[role]["path"]).parent == directory
        for role in ("comparison", "release")), "worker source module directory differs")
    require(isinstance(runtime_observation, dict) and set(runtime_observation) == RUNTIME_KEYS
        and all(isinstance(value, str) and value.strip() for value in runtime_observation.values())
        and PurePosixPath(runtime_observation["python_executable"]).is_absolute(),
        "explicit Python executable/version and NumPy observations required")
    output = PurePosixPath(output_relative_path)
    require(not output.is_absolute() and ".." not in output.parts and output.parts[:2] ==
        ("logs", "stage1_v10k_postpilot_parent_comparison_20261007") and output.suffix == ".json",
        "dedicated explicit comparison output required")
    release = supplied_json(release_bytes, file_observations["release"], "frozen release")
    require(release.get("schema") == "stage1_v10k_post_pilot_release_v1"
        and release.get("state") == "RELEASE_VERIFIED"
        and release.get("historical_parent_reconciliation") == "pending_all_ten_original_parents"
        and release.get("submission_evidence_status") == "provisional_excluded", "frozen release identity differs")
    pins = {item["remote_relative_path"]: item for item in release["evidence_files"]}
    for role in ("lower_summary", "parent_summary", "parent_npz"):
        pin = pins[paths[role]]
        require(all(file_observations[role][key] == pin[key] for key in ("sha256", "size")),
                "existing release pin differs")
    reviews = [item for item in release["boundary_reviews"] if item.get("sequence") == sequence - 1]
    require(len(reviews) == 1 and reviews[0].get("parent_prefix") == parent and
        reviews[0].get("accepted_leaf_prefixes") == [lower] and
        reviews[0].get("boundary_review_passed") is True, "settled lower review identity differs")
    publication = supplied_json(upper_publication_bytes, file_observations["upper_publication"], "upper publication")
    expected = dict(sequence=sequence, prefix=upper, run_id=run_id, slurm_job_id=job,
        interval=interval, state="COMPLETED", json_published_last=True, tol=1e-9, residual_gate=1e-7)
    require(all(publication.get(key) == value for key, value in expected.items()) and
        publication.get("validation", {}).get("n_eigenpairs") == count, "settled upper publication identity differs")
    for role, suffix in (("upper_summary", "json"), ("upper_npz", "npz")):
        require(publication["canonical"][suffix] == file_observations[role]["path"] and
            publication["sha256"][suffix] == file_observations[role]["sha256"], "original upper publication pin differs")
    return dict(schema=worker.SCHEMA, state="PREPARATION_ONLY", reviewed=False,
        scientific_execution_authorized=False, sequence=sequence,
        files=deepcopy(file_observations), sources=deepcopy(source_observations),
        runtime=deepcopy(runtime_observation), output_relative_path=output_relative_path)
