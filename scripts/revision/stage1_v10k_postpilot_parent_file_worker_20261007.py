"""Prepared HPC-only file adapter; no launcher or scientific acceptance entry.

An independently reviewed binding must be supplied by the future compute entry.
Only parent/new-upper mode arrays are read; settled lower arrays are never read.
"""

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import sys

from scripts.revision import hpc_compute_guard

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
BASE = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
RELEASE = "code_snapshots/stage1_v10k_postpilot_seq2_20261006/logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json"
SCHEMA = "stage1_v10k_postpilot_parent_file_binding_v1"
ROLES = {"release", "lower_summary", "upper_publication", "upper_summary",
         "parent_summary", "parent_npz", "upper_npz"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_bound(record, path):
    require(record["path"] == str(path), "explicit file path differs")
    body = path.read_bytes()
    require(len(body) == record["size"] and 0 < len(body) <= 65536
            and hashlib.sha256(body).hexdigest() == record["sha256"], "file identity differs")
    return body


def modules():
    # Deliberately deferred until compute/UID guards and source binding checks.
    import numpy as np
    from scripts.revision import stage1_v10k_postpilot_parent_comparison_20261007 as comparison
    from scripts.revision import build_stage1_v10k_post_pilot_release_20261006 as release
    return np, comparison, release


def publish(path, report):
    body = (json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    require(len(body) <= 65536, "comparison report is not small")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())


def run(binding):
    """Execute only inside an approved CPU allocation with the reviewed input closure."""
    node = hpc_compute_guard.assert_slurm_compute_context()
    require(node in {f"node{i:03d}" for i in range(1, 7)}, "CPU node001-node006 required")
    require(hasattr(os, "getuid") and os.getuid() == 1004 and os.getgid() == 1008,
            "UID1004/GID1008 required before input or NumPy loads")
    require(binding.get("schema") == SCHEMA and binding.get("reviewed") is True,
            "reviewed explicit file binding required")
    require(type(binding.get("sequence")) is int and binding["sequence"] in (2, 4),
            "only fixed sequences 2/4 are supported")
    output = PurePosixPath(binding["output_relative_path"])
    require(not output.is_absolute() and ".." not in output.parts and
        output.parts[:2] == ("logs", "stage1_v10k_postpilot_parent_comparison_20261007")
        and output.suffix == ".json", "dedicated comparison output required")
    directory = Path(__file__).resolve().parent
    sources = dict(worker=Path(__file__).resolve(), guard=Path(hpc_compute_guard.__file__).resolve(),
        comparison=directory / "stage1_v10k_postpilot_parent_comparison_20261007.py",
        release=directory / "build_stage1_v10k_post_pilot_release_20261006.py")
    require(set(binding.get("sources", {})) == set(sources), "source closure differs")
    for name, path in sources.items():
        read_bound(binding["sources"][name], path)
    np, comparison, release = modules()
    require(Path(comparison.__file__).resolve() == sources["comparison"]
            and Path(release.__file__).resolve() == sources["release"], "loaded source differs")
    require(binding["runtime"] == dict(python_executable=sys.executable,
        python_version=sys.version.split()[0], numpy_version=np.__version__), "runtime identity differs")
    parent, _, _, lower, _, upper, _, run_id, _ = comparison.TARGETS[binding["sequence"]]
    relative = dict(release=RELEASE, lower_summary=f"{BASE}/v10k_slepc_slices_r2/{lower}.json",
        upper_publication=f".slurm_runs/stage1_v10k/{run_id}/published.json",
        upper_summary=f"{BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_npz=f"{BASE}/v10k_slepc_slices_r2/{upper}.npz",
        parent_summary=f"{BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{BASE}/v10k_slepc_slices/{parent}.npz")
    require(set(binding.get("files", {})) == ROLES, "scientific input closure differs")
    bodies = {name: read_bound(binding["files"][name], Path(ROOT) / path)
              for name, path in relative.items()}
    metadata = {name: json.loads(body) for name, body in bodies.items() if not name.endswith("npz")}
    release.verify_release_record(metadata["release"])
    existing = {item["remote_relative_path"]: item for item in metadata["release"]["evidence_files"]}
    for name in ("lower_summary", "parent_summary", "parent_npz"):
        pin = existing[relative[name]]
        require(all(binding["files"][name][key] == pin[key] for key in ("sha256", "size")),
                "settled release file pin differs")
    publication = metadata["upper_publication"]
    for name, suffix in (("upper_summary", "json"), ("upper_npz", "npz")):
        require(publication["canonical"][suffix] == binding["files"][name]["path"]
                and publication["sha256"][suffix] == binding["files"][name]["sha256"],
                "original upper publication file pin differs")
    review = next(item for item in metadata["release"]["boundary_reviews"]
                  if item["sequence"] == binding["sequence"] - 1)
    values = []
    for name in ("parent_npz", "upper_npz"):
        with np.load(io.BytesIO(bodies[name]), allow_pickle=False) as payload:
            values.extend((payload["eigenvalues"].copy(), payload["modal_energy"].copy()))
    result = comparison.compare_parent(binding["sequence"], review, metadata["lower_summary"],
        publication, metadata["upper_summary"], metadata["parent_summary"], *values)
    report = dict(state="COMPARISON_WORKER_COMPLETE", node=node,
        slurm_job_id=os.environ["SLURM_JOB_ID"], comparison=result,
        full_parent_acceptance="PENDING_INDEPENDENT_SCIENTIFIC_READBACK",
        stage1_acceptance="PENDING_ALL_TEN_PARENTS_AND_COMPLETE_NONOVERLAPPING_MERGE")
    publish(Path(ROOT) / str(output), report)
    return report
