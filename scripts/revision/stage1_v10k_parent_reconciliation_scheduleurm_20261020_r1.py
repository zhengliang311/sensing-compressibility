"""Fixed seq2/4 scalar parent comparisons on Scheduleurm CPU nodes.

Reuse the original pure comparator and settled lower comparison. Read only the
parent and accepted new-upper eigenvalue/energy arrays, never the lower NPZ or
residual arrays. Existing pins are carried forward, not rehashed.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import socket
import sys

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
NAME = "stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1"
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
BINDING = SNAPSHOT + "/configs/sequence2_4.json"
COMPARATOR = "stage1_v10k_postpilot_parent_comparison_20261007.py"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
SCHEMA = "stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1"
BASE = "figures/revision/stage1_parseval_v2/tamu_resolution_20260714"
ROLES = {"lower_summary", "upper_publication", "upper_summary", "upper_npz", "parent_summary", "parent_npz"}
MEMORY_BYTES = 1024**3


def validate_context(hostname, uid, gid, environment, affinity_count, available_kib):
    node = hostname.split(".", 1)[0]
    task_id = environment.get("SCHEDULEURM_TASK_ID", "")
    if (node not in {f"node{i:03d}" for i in range(1, 7)} or (uid, gid) != (1004, 1008)
            or re.fullmatch(r"t\d+", task_id) is None or not environment.get("SCHEDULEURM_LAUNCH_TOKEN")):
        raise RuntimeError("real Scheduleurm CPU-node/account context required")
    if affinity_count < 1 or available_kib < MEMORY_BYTES // 1024:
        raise RuntimeError("one CPU and1GiB live memory required")
    return node, task_id


def expected_paths(sequence, comparison):
    parent, _, _, lower, _, upper, _, run_id, _ = comparison.TARGETS[sequence]
    return dict(lower_summary=f"{BASE}/v10k_slepc_slices_r2/{lower}.json",
        upper_publication=f".slurm_runs/stage1_v10k/{run_id}/published.json",
        upper_summary=f"{BASE}/v10k_slepc_slices_r2/{upper}.json",
        upper_npz=f"{BASE}/v10k_slepc_slices_r2/{upper}.npz",
        parent_summary=f"{BASE}/v10k_slepc_slices/{parent}.json",
        parent_npz=f"{BASE}/v10k_slepc_slices/{parent}.npz")


def validate_binding(binding, sequence, comparison):
    if (binding.get("schema") != SCHEMA or binding.get("sequences") != [2, 4]
            or sequence not in (2, 4) or set(binding.get("targets", {})) != {"2", "4"}
            or binding.get("runtime") != dict(python_executable=PYTHON, python_version="3.10.14", numpy_version="2.1.3")):
        raise RuntimeError("only this fixed seq2/4 binding and observed runtime are supported")
    target = binding["targets"][str(sequence)]
    paths = expected_paths(sequence, comparison)
    if set(target.get("files", {})) != ROLES:
        raise RuntimeError("six exact parent/new-upper metadata and scalar files required")
    for role, relative in paths.items():
        record = target["files"][role]
        if record.get("path") != ROOT + "/" + relative or type(record.get("size")) is not int or not 0 < record["size"] <= 65536:
            raise RuntimeError("fixed original scalar-file path/size differs: " + role)
    return target


def read_small(record):
    path = Path(record["path"])
    with path.open("rb") as stream:
        body = stream.read(65537)
    if len(body) != record["size"] or not 0 < len(body) <= 65536:
        raise RuntimeError("original scalar-file size differs: " + path.name)
    return body


def compare_sequence(sequence, target, comparison, read=read_small):
    metadata = {role: json.loads(read(record)) for role, record in target["files"].items() if not role.endswith("npz")}
    publication = metadata["upper_publication"]
    for role, suffix in (("upper_summary", "json"), ("upper_npz", "npz")):
        if (publication["canonical"][suffix] != target["files"][role]["path"]
                or publication["sha256"][suffix] != target["files"][role]["sha256"]):
            raise RuntimeError("existing original upper publication pin differs")
    # Only these scalar coordinates are consumed; accepted residual validation is
    # reused through the original publication, not performed again.
    import io
    values = []
    for role in ("parent_npz", "upper_npz"):
        with comparison.np.load(io.BytesIO(read(target["files"][role])), allow_pickle=False) as payload:
            values.extend((payload["eigenvalues"].copy(), payload["modal_energy"].copy()))
    return comparison.compare_parent(sequence, target["settled_lower_comparison"], metadata["lower_summary"],
        publication, metadata["upper_summary"], metadata["parent_summary"], *values)


def write_new(path, payload):
    body = (json.dumps(payload, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    if len(body) > 65536:
        raise RuntimeError("parent comparison report exceeds small-output bound")
    with path.open("xb") as stream:
        stream.write(body)
        stream.flush()
        os.fsync(stream.fileno())


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", type=int, choices=(2, 4), required=True)
    parser.add_argument("--binding", type=Path, required=True)
    args = parser.parse_args(argv)
    available = next(int(line.split()[1]) for line in Path("/proc/meminfo").read_text().splitlines()
                     if line.startswith("MemAvailable:"))
    node, task_id = validate_context(socket.gethostname(), os.getuid(), os.getgid(), os.environ,
                                    len(os.sched_getaffinity(0)), available)
    if (Path.cwd().resolve() != Path(ROOT).resolve() or args.binding.resolve() != Path(BINDING).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT + "/" + NAME + ".py").resolve()):
        raise RuntimeError("new parent worker/cwd/binding differs from the fixed installation")
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    spec = importlib.util.spec_from_file_location("fixed_original_parent_scalar_comparison", Path(SNAPSHOT) / COMPARATOR)
    comparison = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(comparison)
    if (Path(sys.executable).resolve() != Path(PYTHON).resolve() or sys.version.split()[0] != "3.10.14"
            or comparison.np.__version__ != "2.1.3"):
        raise RuntimeError("actual original Python/NumPy runtime differs")
    with args.binding.open("rb") as stream:
        wire = stream.read(65537)
    if not 0 < len(wire) <= 65536:
        raise RuntimeError("small fixed parent binding required")
    binding = json.loads(wire)
    target = validate_binding(binding, args.sequence, comparison)
    parent = Path(ROOT) / "logs" / NAME
    parent.mkdir(exist_ok=True)
    output = parent / ("sequence" + str(args.sequence))
    output.mkdir()  # A duplicate cannot read scientific inputs or replace output.
    identity = dict(schema=SCHEMA, sequence=args.sequence, scheduler_task_id=task_id, node=node,
        uid=1004, gid=1008, runtime=binding["runtime"], cpu_count=1, virtual_limit_bytes=MEMORY_BYTES)
    write_new(output / "intent.json", dict(identity, state="CONSUMED_BEFORE_NEW_PARENT_COMPARISON"))
    result = compare_sequence(args.sequence, target, comparison)
    result = {key: value for key, value in result.items()
              if key not in ("state", "execution_status", "scientific_execution_authorized")}
    report = dict(identity, state="PARENT_SCALAR_COMPARISON_COMPLETE_PENDING_INDEPENDENT_ACCEPTANCE",
        comparison=result, original_lower_comparison_reused=True, settled_lower_npz_read=False,
        scalar_fields_read=["eigenvalues", "modal_energy"], residual_validator_repeated=False,
        existing_file_pins_reused=True, original_file_hashes_recomputed=False,
        new_eigensolver_run=False, scientific_execution=True, scientific_acceptance=False,
        full_Stage1_or_energy_promoted=False)
    write_new(output / "complete.json", report)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
