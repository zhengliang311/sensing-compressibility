"""Bind settled Stage 1 leaves and review their previously unreleased boundaries.

This entry reads only small published results and terminal records. It does not
run an eigensolver or repeat accepted residual certification. A release is
published exclusively only when every actual terminal record is available.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
BATCH_REL = "configs/stage1_v10k_parallel_batch_20260901.csv"
BATCH_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
RESULT_BASE = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
RESULT_REL = f"{RESULT_BASE}/v10k_slepc_slices_r2"
PARENT_REL = f"{RESULT_BASE}/v10k_slepc_slices"
EVIDENCE_REL = "logs/stage1_v10k_post_pilot_terminal_evidence_20261006_r1"
OUTPUT_REL = "logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json"
TARGET = {
    "sequence": 2,
    "prefix": "all4_w10_10468750_10500000_recert_r2",
    "interval": [1.046875, 1.05],
}
SCIENTIFIC_CONTRACT = {
    "scale": "tamu_voltage_N10000",
    "subset": "L1+L2+L3+L4",
    "omega": 10.0,
    "matrix_sha256": "ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1",
    "spectral_contract": "parseval_full_lifted_projector_v2",
    "tol": 1e-9,
    "residual_gate": 1e-7,
    "boundary_tolerance": 1e-8,
    "spectral_match_atol": 1e-8,
    "modal_match_atol": 1e-6,
}

# These are already accepted results, not new scientific acceptance targets.
# Their byte identities prevent substituting a different result into this release.
LEAVES = (
    {
        "prefix": "all4_w10_10437500_10468750_recert_r2",
        "run_id": "p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b",
        "family": "direct", "interval": [1.04375, 1.046875], "count": 164,
        "sha256": {
            "json": "e62331333e4ac6100a8a57339924da9d60879fa7a621b88d41eb667f9cdb7042",
            "npz": "b17c02473f4a567bf96433c279eb1683f4b820dc1aa1e06eecc2e0f32c6ba755",
            "time": "20c19c842a5070ac4847fa269b76ae29cae3711aad3ecac5bd41dff2fbc2de06",
        },
    },
    {
        "prefix": "all4_w10_10500000_10531250_recert_r3",
        "run_id": "slot1_10500000_10531250_r3_20260913T003238Z",
        "family": "direct", "interval": [1.05, 1.053125], "count": 183,
        "sha256": {
            "json": "1f30bca9f498ba35e820db8c76e1407ee9f482f3705f9435663022711055e768",
            "npz": "c4434fb960a80099dc7fbd490eeb3a658cb2d066605e049f9bbb16573cc1723b",
            "time": "caabaf002289ecbbb88fab97e7c6241abd7cb11854df578101c245c0119e334f",
        },
    },
    {
        "prefix": "all4_w10_07500000_07750000_recert_r3",
        "run_id": "slot2_07500000_07750000_r3_20260913T143813Z",
        "family": "direct", "interval": [0.75, 0.775], "count": 245,
        "sha256": {
            "json": "9babf21a46188f3e47eda25542c716546afd5f6754558956ebb72677bd6f0dc2",
            "npz": "112f2a87d9d6b0097e68a1356d412886f110f9725c2dd7652d08257ba3141b97",
            "time": "bc7a72677662d82e20b8c112a6a07edcf129c42ed10c83d309d51d04e2c803c0",
        },
    },
    {
        "prefix": "all4_w10_09750000_09781250_recert_r5",
        "run_id": "slot3_09750000_09781250_r5_slurm_20260923T092556Z",
        "family": "slurm", "job_id": "19146",
        "interval": [0.975, 0.978125], "count": 63,
        "sha256": {
            "json": "19cf36bb24ba8a94b2da2928ab8b0044a19e0691388f8b1fe3d4c636c92bffe0",
            "npz": "a7db4c58b8929f82b0449386813ba163ef332d24ad5651834a9f153d9b5bf32d",
            "time": "4cb3f241a85377bd245f2a6c4cf1edc8680fb891f1268616b05cfb8406c2656f",
        },
    },
    {
        "prefix": "all4_w10_09781250_09812500_recert_r5",
        "run_id": "slot3_09781250_09812500_r5_slurm_20260924T001032Z",
        "family": "slurm", "job_id": "19162",
        "interval": [0.978125, 0.98125], "count": 66,
        "sha256": {
            "json": "7879658985d143109de56cc6accac9a354c0e9b4fe44e9f2b52c05d80a2120b6",
            "npz": "3a83f3983c6e60cff828af804381b7790004d0ca5e4bd72b6caa8b35f3bfbdf6",
            "time": "9a378882ea7adb04b51b29098d711aefbdcca4765d79226c810fb39c6fc02adc",
        },
    },
    {
        "prefix": "all4_w10_09812500_09875000_recert_r4",
        "run_id": "slot3_09812500_09875000_r4_slurm_20260926T173133Z",
        "family": "slurm", "job_id": "19194",
        "interval": [0.98125, 0.9875], "count": 138,
        "sha256": {
            "json": "64903c826786d6444b31b5f954aa6bad58c6ef0bdbd1f5fdd6a290da4a585df3",
            "npz": "d1a672a11bd36fc35d21f12563db4d5a1a1401853035b50248a99968f8d5a11c",
            "time": "d16cfd9bd9db16512eb500d4877ae81505b6b611abfdcf67a27fd0ea761b1c36",
        },
    },
)
GROUPS = (
    (1, "all4_w10_104375_105000", 1.046875, (0,), 361),
    (3, "all4_w10_105000_105625", 1.053125, (1,), 358),
    (5, "all4_w10_075_080", 0.775, (2,), 452),
    (7, "all4_w10_0975_1000", 0.9875, (3, 4, 5), 593),
)
PILOT_RELEASE = {
    "logical_sequences": [3, 5, 7],
    "accepted_leaf_prefixes": [leaf["prefix"] for leaf in LEAVES[1:]],
    "sequence7_replacement": {
        "original_prefix": "all4_w10_09750000_09875000_recert_r2",
        "interval": [0.975, 0.9875],
        "accepted_leaf_prefixes": [leaf["prefix"] for leaf in LEAVES[3:]],
        "eigenpair_count": 267,
    },
    "max_parallel_jobs": 6,
    "max_jobs_per_node": 1,
}


class ReleaseError(RuntimeError):
    pass


def terminal_relative_paths(leaf: dict) -> dict[str, str]:
    family = leaf["family"]
    return {
        "exit": f".{family}_runs/stage1_v10k/{leaf['run_id']}/exit.json",
        "published": f".{family}_runs/stage1_v10k/{leaf['run_id']}/published.json",
        "complete": f".{family}_claims/stage1_v10k/{leaf['prefix']}/complete.json",
    }


def _bind(path: Path, relative: str, evidence: list[dict], expected: str | None = None) -> bytes:
    if not 0 < path.stat().st_size <= 65536:
        raise ReleaseError(f"source is not a small release artifact: {relative}")
    body = path.read_bytes()
    digest = hashlib.sha256(body).hexdigest()
    if expected is not None and digest != expected:
        raise ReleaseError(f"accepted source bytes differ: {relative}")
    evidence.append({"remote_relative_path": relative, "sha256": digest, "size": len(body)})
    return body


def _same(payload: dict, expected: dict, label: str) -> None:
    if any(payload.get(key) != value for key, value in expected.items()):
        raise ReleaseError(f"{label} identity differs")


def verify_terminal_copy_manifest(manifest: dict) -> dict[str, dict]:
    expected = {(leaf["prefix"], f"{label}.json", relative)
                for leaf in LEAVES for label, relative in terminal_relative_paths(leaf).items()}
    records = manifest.get("records", [])
    _same(manifest, {"state": "SMALL_TERMINAL_RECORDS_COPIED", "file_count": 18,
                    "remote_root": REMOTE_ROOT}, "terminal copied-byte manifest")
    if (len(records) != 18
            or {(item.get("prefix"), item.get("name"), item.get("remote_relative_path"))
                for item in records} != expected
            or any(not isinstance(item.get("size"), int) or not 0 < item["size"] <= 65536
                   or not isinstance(item.get("sha256"), str) or len(item["sha256"]) != 64
                   or any(character not in "0123456789abcdef" for character in item["sha256"])
                   for item in records)
            or manifest.get("total_bytes") != sum(item["size"] for item in records)):
        raise ReleaseError("terminal copied-byte closure differs")
    return {item["remote_relative_path"]: item for item in records}


def _terminal_identity(leaf: dict, records: dict[str, dict]) -> None:
    terminal = records["exit"]
    _same(terminal, {
        "run_id": leaf["run_id"], "status": "complete", "exit_code": 0,
        "solver_returncode": 0,
        "reason": "success" if leaf["family"] == "direct" else "scientific_result_published",
    }, f"terminal {leaf['prefix']}")
    if leaf["family"] == "slurm":
        _same(terminal, {"slurm_job_id": leaf["job_id"], "prefix": leaf["prefix"],
                         "interval": leaf["interval"]}, "Slurm terminal")
        expected = {"state": "COMPLETED", "run_id": leaf["run_id"],
                    "slurm_job_id": leaf["job_id"], "prefix": leaf["prefix"],
                    "interval": leaf["interval"], "json_published_last": True,
                    "sha256": leaf["sha256"]}
        for label in ("published", "complete"):
            _same(records[label], expected, label)
    else:
        _same(terminal, {"sha256": leaf["sha256"]}, "direct terminal artifacts")
        _same(records["published"], {"sha256": leaf["sha256"],
              "json_published_last": True}, "direct publication")
        _same(records["complete"], {"state": "COMPLETED", "run_id": leaf["run_id"],
              "canonical_prefix": f"{REMOTE_ROOT}/{RESULT_REL}/{leaf['prefix']}",
              "sha256": leaf["sha256"]}, "direct complete")


def review_shared_boundary(sequence: int, parent_prefix: str, boundary: float,
                           indices: tuple[int, ...], parent_count: int,
                           parent_values: np.ndarray, parent_energy: np.ndarray,
                           leaf_arrays: dict[str, tuple[np.ndarray, np.ndarray]]) -> dict:
    """Apply the existing boundary/per-mode matching rules; no residual recheck."""
    values = np.concatenate([leaf_arrays[LEAVES[i]["prefix"]][0] for i in indices])
    energy = np.concatenate([leaf_arrays[LEAVES[i]["prefix"]][1] for i in indices])
    arrays = (parent_values, parent_energy, values, energy)
    if any(array.ndim != 1 or not np.all(np.isfinite(array)) for array in arrays):
        raise ReleaseError(f"boundary comparison arrays invalid: {parent_prefix}")
    if parent_values.size != parent_count or parent_energy.shape != parent_values.shape:
        raise ReleaseError(f"historical diagnostic count differs: {parent_prefix}")
    if np.any(np.diff(parent_values) <= 0) or np.any(np.diff(values) <= 0):
        raise ReleaseError(f"boundary spectra overlap: {parent_prefix}")
    lower = parent_values < boundary
    upper = parent_values > boundary
    expected_count = sum(LEAVES[i]["count"] for i in indices)
    if (values.size != expected_count or energy.shape != values.shape
            or int(lower.sum()) != expected_count or not np.any(upper)
            or int(lower.sum() + upper.sum()) != parent_count):
        raise ReleaseError(f"shared-boundary diagnostic split differs: {parent_prefix}")
    spectral = float(np.max(np.abs(values - parent_values[lower])))
    modal = float(np.max(np.abs(energy - parent_energy[lower])))
    left, right = float(values[-1]), float(parent_values[upper][0])
    if (left >= boundary - 1e-8 or right <= boundary + 1e-8
            or spectral > 1e-8 or modal > 1e-6):
        raise ReleaseError(f"shared boundary cuts spectrum or modal match differs: {parent_prefix}")
    return {"sequence": sequence, "parent_prefix": parent_prefix, "boundary": boundary,
            "accepted_leaf_prefixes": [LEAVES[i]["prefix"] for i in indices],
            "accepted_count": expected_count, "parent_diagnostic_count": parent_count,
            "diagnostic_lower_count": int(lower.sum()), "left_max": left,
            "right_min": right, "gap": right - left,
            "spectral_match_max_abs": spectral, "modal_match_max_abs": modal,
            "boundary_review_passed": True}


def build_release(repository_root: Path, terminal_evidence_directory: Path) -> dict:
    root, terminal_dir = Path(repository_root), Path(terminal_evidence_directory)
    missing = [{"local_path": str(terminal_dir / leaf["prefix"] / f"{label}.json"),
                "remote_path": f"{REMOTE_ROOT}/{relative}"}
               for leaf in LEAVES for label, relative in terminal_relative_paths(leaf).items()
               if not (terminal_dir / leaf["prefix"] / f"{label}.json").is_file()]
    copy_manifest_path = terminal_dir / "copy_manifest.json"
    if missing or not copy_manifest_path.is_file():
        return {"schema": "stage1_v10k_post_pilot_release_v1", "state": "INCOMPLETE",
                "target": TARGET, "missing_terminal_evidence": missing,
                "missing_copy_manifest": None if copy_manifest_path.is_file()
                else str(copy_manifest_path)}
    if not 0 < copy_manifest_path.stat().st_size <= 65536:
        raise ReleaseError("copied-byte manifest is not small")
    copy_manifest = json.loads(copy_manifest_path.read_bytes())
    copied = verify_terminal_copy_manifest(copy_manifest)
    evidence: list[dict] = []
    _bind(root / BATCH_REL, BATCH_REL, evidence, BATCH_SHA256)
    with (root / BATCH_REL).open(encoding="utf-8", newline="") as handle:
        rows = {int(row["sequence"]): row for row in csv.DictReader(handle)}
    row = rows[2]
    if (row["proposed_prefix"] != TARGET["prefix"]
            or [float(row["lower"]), float(row["upper"])] != TARGET["interval"]
            or row["depends_on"] != f"{LEAVES[0]['prefix']}:child_pass_and_boundary_review"):
        raise ReleaseError("frozen sequence2 task differs")
    leaf_arrays = {}
    for leaf in LEAVES:
        prefix = leaf["prefix"]
        for label, suffix in (("json", ".json"), ("npz", ".npz"), ("time", ".time.txt")):
            relative = f"{RESULT_REL}/{prefix}{suffix}"
            body = _bind(root / relative, relative, evidence, leaf["sha256"][label])
            if label == "json":
                _same(json.loads(body), {"interval": leaf["interval"],
                      "n_eigenpairs": leaf["count"], "scale_id": SCIENTIFIC_CONTRACT["scale"],
                      **{key: SCIENTIFIC_CONTRACT[key] for key in
                         ("subset", "omega", "matrix_sha256", "spectral_contract", "tol")}},
                      f"accepted summary {prefix}")
        records = {}
        for label, relative in terminal_relative_paths(leaf).items():
            path = terminal_dir / prefix / f"{label}.json"
            if path.stat().st_size != copied[relative]["size"]:
                raise ReleaseError(f"copied terminal size differs: {relative}")
            records[label] = json.loads(_bind(path, relative, evidence, copied[relative]["sha256"]))
        _terminal_identity(leaf, records)
        with np.load(root / f"{RESULT_REL}/{prefix}.npz", allow_pickle=False) as payload:
            leaf_arrays[prefix] = (payload["eigenvalues"].copy(), payload["modal_energy"].copy())
    reviews = []
    for sequence, parent, boundary, indices, count in GROUPS:
        relative = f"{PARENT_REL}/{parent}.json"
        summary = json.loads(_bind(root / relative, relative, evidence, rows[sequence]["parent_json_sha256"]))
        _same(summary, {"scale_id": SCIENTIFIC_CONTRACT["scale"],
              **{key: SCIENTIFIC_CONTRACT[key] for key in
                 ("subset", "omega", "matrix_sha256", "spectral_contract")}}, "parent diagnostic")
        relative = f"{PARENT_REL}/{parent}.npz"
        _bind(root / relative, relative, evidence)
        with np.load(root / relative, allow_pickle=False) as payload:
            reviews.append(review_shared_boundary(sequence, parent, boundary, indices, count,
                           payload["eigenvalues"], payload["modal_energy"], leaf_arrays))
    record = {"schema": "stage1_v10k_post_pilot_release_v1", "state": "RELEASE_VERIFIED",
              "generated_at_utc": datetime.now(timezone.utc).isoformat(),
              "batch_id": "stage1_v10k_parallel_v3_20260901", "batch_csv_sha256": BATCH_SHA256,
              "target": TARGET, "scientific_contract": SCIENTIFIC_CONTRACT,
              "pilot_release": PILOT_RELEASE, "accepted_leaves": list(LEAVES),
              "boundary_reviews": reviews, "evidence_files": evidence,
              "terminal_copy_manifest": copy_manifest,
              "historical_parent_reconciliation": "pending_all_ten_original_parents",
              "submission_evidence_status": "provisional_excluded"}
    return verify_release_record(record)


def verify_release_record(record: dict) -> dict:
    _same(record, {"schema": "stage1_v10k_post_pilot_release_v1", "state": "RELEASE_VERIFIED",
          "batch_id": "stage1_v10k_parallel_v3_20260901", "batch_csv_sha256": BATCH_SHA256,
          "target": TARGET, "scientific_contract": SCIENTIFIC_CONTRACT,
          "pilot_release": PILOT_RELEASE, "accepted_leaves": list(LEAVES),
          "historical_parent_reconciliation": "pending_all_ten_original_parents",
          "submission_evidence_status": "provisional_excluded"}, "release")
    reviews = record.get("boundary_reviews", [])
    if len(reviews) != len(GROUPS):
        raise ReleaseError("four required boundary reviews absent")
    for review, (sequence, parent, boundary, indices, count) in zip(reviews, GROUPS):
        accepted_count = sum(LEAVES[i]["count"] for i in indices)
        _same(review, {"sequence": sequence, "parent_prefix": parent, "boundary": boundary,
              "accepted_leaf_prefixes": [LEAVES[i]["prefix"] for i in indices],
              "accepted_count": accepted_count, "parent_diagnostic_count": count,
              "diagnostic_lower_count": accepted_count, "boundary_review_passed": True}, "boundary")
        numbers = [review.get(key) for key in
                   ("left_max", "right_min", "gap", "spectral_match_max_abs", "modal_match_max_abs")]
        if any(not isinstance(value, (int, float)) or not math.isfinite(value) for value in numbers):
            raise ReleaseError("boundary review numbers invalid")
        left, right, gap, spectral, modal = numbers
        if (left >= boundary - 1e-8 or right <= boundary + 1e-8
                or gap != right - left or not 0 <= spectral <= 1e-8 or not 0 <= modal <= 1e-6):
            raise ReleaseError("boundary review conclusion differs")
    expected_paths = {BATCH_REL}
    for leaf in LEAVES:
        expected_paths.update(f"{RESULT_REL}/{leaf['prefix']}{suffix}" for suffix in
                              (".json", ".npz", ".time.txt"))
        expected_paths.update(terminal_relative_paths(leaf).values())
    for _, parent, _, _, _ in GROUPS:
        expected_paths.update(f"{PARENT_REL}/{parent}{suffix}" for suffix in (".json", ".npz"))
    bindings = record.get("evidence_files", [])
    if (len(bindings) != len(expected_paths)
            or {item.get("remote_relative_path") for item in bindings} != expected_paths
            or any(not isinstance(item.get("size"), int) or not 0 < item["size"] <= 65536
                   or not isinstance(item.get("sha256"), str) or len(item["sha256"]) != 64
                   or any(character not in "0123456789abcdef" for character in item["sha256"])
                   for item in bindings)):
        raise ReleaseError("release evidence closure differs")
    known_hashes = {BATCH_REL: BATCH_SHA256}
    for leaf in LEAVES:
        known_hashes.update({f"{RESULT_REL}/{leaf['prefix']}{suffix}": leaf["sha256"][label]
                            for label, suffix in (("json", ".json"), ("npz", ".npz"),
                                                  ("time", ".time.txt"))})
    copied = verify_terminal_copy_manifest(record.get("terminal_copy_manifest", {}))
    for item in bindings:
        relative = item["remote_relative_path"]
        if relative in known_hashes and item["sha256"] != known_hashes[relative]:
            raise ReleaseError(f"known release source identity differs: {relative}")
        if relative in copied and any(item[key] != copied[relative][key] for key in ("sha256", "size")):
            raise ReleaseError(f"copied terminal binding differs: {relative}")
    return record


def verify_evidence_files(record: dict, remote_root: Path) -> None:
    """Verify frozen small source bytes, not accepted scientific calculations."""
    verify_release_record(record)
    for item in record["evidence_files"]:
        path = Path(remote_root) / item["remote_relative_path"]
        if path.stat().st_size != item["size"]:
            raise ReleaseError(f"release evidence size changed: {item['remote_relative_path']}")
        body = path.read_bytes()
        if len(body) != item["size"] or hashlib.sha256(body).hexdigest() != item["sha256"]:
            raise ReleaseError(f"release evidence changed: {item['remote_relative_path']}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--terminal-evidence-directory", type=Path)
    parser.add_argument("--write", action="store_true", help="Publish the fixed release exclusively")
    args = parser.parse_args()
    directory = args.terminal_evidence_directory or args.repository_root / EVIDENCE_REL
    record = build_release(args.repository_root, directory)
    if args.write and record["state"] == "RELEASE_VERIFIED":
        with (args.repository_root / OUTPUT_REL).open("x", encoding="utf-8") as handle:
            json.dump(record, handle, indent=2, sort_keys=True, allow_nan=False)
            handle.write("\n")
    print(json.dumps(record, indent=2, sort_keys=True, allow_nan=False))
    return 0 if record["state"] == "RELEASE_VERIFIED" else 2


if __name__ == "__main__":
    raise SystemExit(main())
