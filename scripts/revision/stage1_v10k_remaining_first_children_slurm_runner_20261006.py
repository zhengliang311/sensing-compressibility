"""Explicit fixed odd-child Slurm entry; no execution occurs during preparation."""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_remaining_children_binding_20261006 as preparation
import stage1_v10k_postpilot_siblings_slurm_runner_20261006 as explicit

engine,v3=explicit.engine,explicit.v3
approved=explicit.approved
hpc_compute_guard=explicit.hpc_compute_guard
release_builder=preparation.release_reader
ROOT=explicit.ROOT
SEQUENCES=preparation.ODD_SEQUENCES
SETTINGS=dict(preparation.SETTINGS)
MEMORY_LIMIT=explicit.MEMORY_LIMIT
CONFIG_REL=Path(preparation.CONFIG_REL)
RELEASE_REL=Path(preparation.PILOT_RELEASE_REL)
WORKER_REL=Path("scripts/revision/stage1_v10k_remaining_first_children_slurm_runner_20261006.py")
LAUNCHER_REL=Path("scripts/revision/launch_stage1_v10k_remaining_first_children_slurm_20261006.sh")
BUNDLE_FILES=tuple(Path("scripts/revision")/name for name in (
    "stage1_v10k_remaining_first_children_slurm_runner_20261006.py",
    "prepare_stage1_v10k_remaining_children_binding_20261006.py",
    "stage1_v10k_postpilot_siblings_slurm_runner_20261006.py",
    "stage1_v10k_postpilot_slurm_runner_20261006.py",
    "stage1_v10k_slurm_runner_v1.py","stage1_v10k_parallel_runner_v3.py",
    "stage1_slepc_spectrum_slice.py","hpc_compute_guard.py",
    "build_stage1_v10k_post_pilot_release_20261006.py"))+(LAUNCHER_REL,CONFIG_REL,RELEASE_REL)


def snapshot_relative(sequence):
    if sequence not in SEQUENCES:
        raise engine.SlurmRunError("only fixed first children9/11/13/15/17/19 are supported")
    return Path(f"code_snapshots/stage1_v10k_remaining_first_child_seq{sequence}_20261006")


def manifest_relative(sequence):
    return snapshot_relative(sequence)/"configs/first_child_execution.json"


def task_binding(configuration,sequence,batch_bytes,pilot_release):
    if sequence not in SEQUENCES:
        raise engine.SlurmRunError("even and other rows remain held before input consumption")
    prepared=preparation.build_bindings(configuration,batch_bytes,pilot_release)
    task=preparation.target_binding(prepared,sequence)
    if (task["state"]!="READY_FOR_FOCUSED_EXECUTION_INTEGRATION" or task["child_index"]!=1
            or task["execution_role"]!="parallel_v3_regular" or task["dependency_sequence"] is not None
            or task["dependency_prefix"] is not None):
        raise engine.SlurmRunError("first-child preparation target differs")
    # These three fields describe preparation readiness, not the real Slurm
    # execution. Keep all frozen target/scientific/lineage fields unchanged.
    for field in ("state","scientific_execution_authorized","integration_requirements"):
        task.pop(field)
    return task


def check_manifest(root,manifest,task,snapshot,node):
    if (manifest.get("task")!=task or manifest.get("sequence")!=task["sequence"]
            or manifest.get("prefix")!=task["prefix"] or manifest.get("interval")!=task["interval"]
            or manifest.get("requested_node")!=node
            or manifest.get("job_name")!=f"s1-v10k-postpilot-seq{task['sequence']}"
            or manifest.get("code_snapshot")!=snapshot.as_posix()
            or any(manifest.get(key)!=value for key,value in SETTINGS.items())):
        raise engine.SlurmRunError("fixed first-child execution manifest differs")
    expected={(snapshot/relative).as_posix() for relative in BUNDLE_FILES}
    if set(manifest.get("files",{}))!=expected:
        raise engine.SlurmRunError("required imported source/config/release bundle is incomplete")
    for relative,digest in manifest["files"].items():
        if v3.sha256_file(root/relative)!=digest:
            raise engine.SlurmRunError("execution bundle differs: "+relative)
    solver=root/snapshot/"scripts/revision"/v3.SOLVER_BUNDLE_NAME
    if v3.sha256_file(solver)!=v3.EXPECTED_SOLVER_SHA256:
        raise engine.SlurmRunError("original accepted scientific solver differs")
    return solver


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence",type=int,choices=SEQUENCES,required=True)
    parser.add_argument("--expected-manifest-sha256",required=True)
    args=parser.parse_args(argv)
    node=hpc_compute_guard.assert_slurm_compute_context()
    hostname=socket.gethostname()
    if (node not in engine.CPU_NODES or node!=hostname.split(".",1)[0]
            or (os.getuid(),os.getgid())!=(1004,1008)):
        raise engine.SlurmRunError("first-child worker requires the approved CPU allocation/account")
    root=ROOT.resolve()
    if Path.cwd().resolve()!=root:
        raise engine.SlurmRunError("cwd differs from the canonical shared science root")
    snapshot=snapshot_relative(args.sequence)
    if Path(__file__).resolve()!=(root/snapshot/WORKER_REL).resolve():
        raise engine.SlurmRunError("worker must run from its fixed, independently installed snapshot")
    allowed=tuple(sorted(os.sched_getaffinity(0)))
    selected=engine.validate_slurm_allocation(os.environ,hostname,allowed,engine.topology_for(allowed))
    manifest_path=root/manifest_relative(args.sequence)
    if v3.sha256_file(manifest_path)!=args.expected_manifest_sha256:
        raise engine.SlurmRunError("first-child manifest differs from the one-shot submit intent")
    manifest=json.loads(manifest_path.read_text(encoding="utf-8"))
    release=json.loads((root/snapshot/RELEASE_REL).read_text(encoding="utf-8"))
    task=task_binding(json.loads((root/snapshot/CONFIG_REL).read_text(encoding="utf-8")),args.sequence,
        (root/release_builder.BATCH_REL).read_bytes(),release)
    solver=check_manifest(root,manifest,task,snapshot,node)
    run_id=explicit.validate_run_id(os.environ,task)
    release_builder.verify_evidence_files(release,root)
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(MEMORY_LIMIT,MEMORY_LIMIT))
    approved.verify_scientific_dependencies(manifest)
    v3.resource_snapshot(os.cpu_count() or 0,selected)
    locks=approved.acquire_locks(root,node,selected)
    return explicit.run_science(root,solver,task,run_id,node,selected,allowed,locks)


if __name__=="__main__":
    raise SystemExit(main())
