"""Run only frozen siblings 4/6/8 with explicit targets and the accepted solver."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage1_v10k_postpilot_slurm_runner_20261006 as approved

engine, v3 = approved.engine, approved.v3
release_builder = approved.release_builder
hpc_compute_guard = approved.hpc_compute_guard
ROOT = approved.ROOT
RELEASE_REL = approved.RELEASE_REL
CONFIG_REL = Path("configs/stage1_v10k_postpilot_siblings_20261006.json")
MEMORY_LIMIT = approved.MEMORY_LIMIT
SEQUENCES = (4, 6, 8)
SETTINGS = dict(allocated_logical_cpus=24, scientific_physical_cores=12, memory_gib=64,
    minimum_live_available_memory_gib=96, walltime_seconds=86400, watchdog_seconds=82800,
    heartbeat_seconds=300, tol=1e-9, residual_gate=1e-7, max_parallel_jobs=6, max_jobs_per_node=1)


def snapshot_relative(sequence):
    if sequence not in SEQUENCES:
        raise engine.SlurmRunError("only frozen siblings 4/6/8 are supported")
    return Path(f"code_snapshots/stage1_v10k_postpilot_siblings_seq{sequence}_20261006")


def manifest_relative(sequence):
    return snapshot_relative(sequence) / "configs/sibling_execution.json"


def task_binding(configuration, sequence, batch_bytes, release):
    """Consume settled release relationships; never reconstruct accepted science."""
    release_builder.verify_release_record(release)
    if (sequence not in SEQUENCES or configuration.get("schema") != "stage1_v10k_postpilot_siblings_v1"
            or configuration.get("batch_id") != release["batch_id"]
            or configuration.get("release_relative_path") != RELEASE_REL.as_posix()
            or any(configuration.get(key) != value for key, value in SETTINGS.items())
            or [row.get("sequence") for row in configuration.get("tasks", [])] != list(SEQUENCES)):
        raise engine.SlurmRunError("fixed siblings configuration differs")
    if hashlib.sha256(batch_bytes).hexdigest() != release_builder.BATCH_SHA256:
        raise engine.SlurmRunError("frozen batch bytes differ")
    rows = {int(row["sequence"]): row for row in csv.DictReader(io.StringIO(batch_bytes.decode("utf-8-sig")))}
    for task in configuration["tasks"]:
        number = task["sequence"]
        row, dependency = rows[number], rows[number-1]
        if (task.get("prefix") != row["proposed_prefix"]
                or task.get("interval") != [float(row["lower"]), float(row["upper"])]
                or task.get("parent_prefix") != row["parent_prefix"]
                or task.get("dependency_sequence") != number-1
                or task.get("dependency_prefix") != dependency["proposed_prefix"]
                or row["depends_on"] != dependency["proposed_prefix"]+":child_pass_and_boundary_review"
                or row["execution_role"] != "post_pilot_sibling"):
            raise engine.SlurmRunError("target differs from its frozen batch row")
        review = next(item for item in release["boundary_reviews"] if item["sequence"] == number-1)
        leaves = [item for item in release["accepted_leaves"]
                  if item["prefix"] in review["accepted_leaf_prefixes"]]
        if (task.get("accepted_dependency_prefixes") != review["accepted_leaf_prefixes"]
                or review["parent_prefix"] != row["parent_prefix"]
                or review["boundary"] != task["interval"][0]
                or review["boundary_review_passed"] is not True
                or leaves[0]["interval"][0] != float(dependency["lower"])
                or leaves[-1]["interval"][1] != float(dependency["upper"])
                or any(left["interval"][1] != right["interval"][0] for left, right in zip(leaves, leaves[1:]))):
            raise engine.SlurmRunError("settled dependency replacement/boundary differs")
        if number == 8 and (release["pilot_release"]["sequence7_replacement"]["original_prefix"]
                != task["dependency_prefix"] or release["pilot_release"]["sequence7_replacement"]
                ["accepted_leaf_prefixes"] != task["accepted_dependency_prefixes"]):
            raise engine.SlurmRunError("sequence-7 replacement mapping differs")
    return next(dict(task) for task in configuration["tasks"] if task["sequence"] == sequence)


def run_id_prefix(task):
    coordinate = task["prefix"].removeprefix("all4_w10_").removesuffix("_recert_r2")
    return f"seq{task['sequence']}_{coordinate}_r2_slurm_"


def validate_run_id(environment, task):
    prefix = run_id_prefix(task)
    value = environment.get("S1_V10K_RUN_ID", "")
    suffix = value[len(prefix):] if value.startswith(prefix) else ""
    if not suffix or not suffix.replace("_", "").isalnum() or len(value) > 127:
        raise engine.SlurmRunError("submitted sibling run identity differs")
    return value


def solver_command(root, solver, staging_prefix, selected, task):
    lower, upper = task["interval"]
    return ["taskset", "-c", ",".join(map(str, selected)), "/usr/bin/time", "-v", "-o",
        str(staging_prefix)+".time.txt", str(v3.PYTHON_BIN), "-u", str(solver),
        "--registry", "configs/fullscale_systems_registry.csv", "--scale-id", "tamu_voltage_N10000",
        "--subset", "L1+L2+L3+L4", "--omega", "10", f"--lower={lower:.17g}", f"--upper={upper:.17g}",
        "--tol", "1e-9", "--max-relative-residual", "1e-7", "--out-prefix", str(staging_prefix.relative_to(root))]


def check_manifest(root, manifest, task, snapshot):
    if (manifest.get("task") != task or manifest.get("sequence") != task["sequence"]
            or manifest.get("prefix") != task["prefix"] or manifest.get("interval") != task["interval"]
            or manifest.get("code_snapshot") != snapshot.as_posix()
            or any(manifest.get(key) != value for key, value in SETTINGS.items())):
        raise engine.SlurmRunError("sibling execution manifest differs")
    for relative, digest in manifest["files"].items():
        if v3.sha256_file(root / relative) != digest:
            raise engine.SlurmRunError("execution bundle differs: "+relative)
    solver = Path(__file__).resolve().with_name(v3.SOLVER_BUNDLE_NAME)
    if v3.sha256_file(solver) != v3.EXPECTED_SOLVER_SHA256:
        raise engine.SlurmRunError("accepted scientific solver source differs")
    return solver


def run_science(root, solver, task, run_id, node, selected, allowed, locks):
    prefix, interval = task["prefix"], task["interval"]
    run_dir = root / ".slurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".slurm_claims/stage1_v10k" / prefix
    canonical = root / v3.RESULT_DIR_REL / prefix
    process, created_run = None, False
    signals, streams = [], []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    receipt = dict(state="RUNNING", execution_protocol="slurm_post_pilot_siblings_v1",
        run_id=run_id, slurm_job_id=os.environ["SLURM_JOB_ID"], node=node, sequence=task["sequence"],
        prefix=prefix, interval=interval, release=RELEASE_REL.as_posix(), dependency_binding=task,
        allocated_logical_cpus=list(allowed), scientific_physical_cpus=list(selected),
        resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",
        heartbeat_seconds=300, watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        dependency_sha256={relative.as_posix(): digest for relative, digest in v3.EXPECTED_HASHES.items()},
        virtual_address_limit_bytes=MEMORY_LIMIT, started_at=engine.utc_now())
    previous = {number: signal.getsignal(number) for number in (signal.SIGTERM, signal.SIGINT)}
    for number in previous:
        signal.signal(number, lambda value, _frame: signals.append(value))
    try:
        engine.ensure_absent(canonical)
        run_dir.mkdir(parents=True, exist_ok=False)
        created_run = True
        claim_dir.mkdir(parents=True, exist_ok=False)
        staging = run_dir / "staging"
        staging.mkdir()
        staged_prefix = staging / prefix
        v3.atomic_json_no_replace(run_dir/"receipt.json", receipt)
        v3.atomic_json_no_replace(claim_dir/"claim.json", receipt)
        command = solver_command(root, solver, staged_prefix, selected, task)
        for name in ("solver.stdout.log", "solver.stderr.log"):
            streams.append((run_dir/name).open("xb", buffering=0))
        engine.check_interrupted(signals, "before_solver_start")
        process = subprocess.Popen(command, cwd=root, env=approved.solver_environment(root), stdin=subprocess.DEVNULL,
            stdout=streams[0], stderr=streams[1], start_new_session=True, pass_fds=locks.fds)
        wrapper_ticks = v3.process_start_ticks(process.pid)
        solver_pid, solver_ticks = v3.discover_python_solver(process, tuple(command[7:]))
        v3.atomic_json_no_replace(run_dir/"solver.json", dict(receipt, pid=process.pid, command=command))
        start = time.monotonic()
        next_heartbeat, index = start, 0
        while process.poll() is None:
            now = time.monotonic()
            if signals or now-start >= 82800:
                reason = f"signal_{signals[0]}" if signals else "watchdog_timeout"
                exit_code = 128+signals[0] if signals else 124
                v3.terminate_process_group(process, reason)
                break
            if now >= next_heartbeat:
                chain = v3.validate_compute_chain(supervisor_pid=os.getpid(), wrapper_pid=process.pid,
                    wrapper_start_ticks=wrapper_ticks, wrapper_argv=tuple(command[3:]), solver_pid=solver_pid,
                    solver_start_ticks=solver_ticks, solver_argv=tuple(command[7:]), cpus=selected,
                    expected_locks=locks.resource_identities)
                v3.atomic_json_no_replace(run_dir/f"heartbeat_{index:06d}.json",
                    dict(receipt, pid=process.pid, elapsed_seconds=now-start, at=engine.utc_now(), compute_chain=chain))
                index += 1
                next_heartbeat = now+300
            time.sleep(2)
        returncode = process.wait(timeout=180)
        if reason == "watchdog_timeout" or reason.startswith("signal_"):
            status = "terminated"
        elif returncode:
            status, reason = "solver_failed", f"solver_returncode_{returncode}"
            exit_code = returncode if 0 < returncode < 256 else 1
        else:
            engine.check_interrupted(signals, "before_result_validation")
            for stream in streams:
                stream.flush()
                os.fsync(stream.fileno())
            staged = dict(json=staged_prefix.with_suffix(".json"), npz=staged_prefix.with_suffix(".npz"),
                time=Path(str(staged_prefix)+".time.txt"))
            validation = v3.validate_staged_result(staged["json"], staged["npz"], staged["time"], *interval)
            def record_publication(hashes, paths):
                published = dict(receipt, state="COMPLETED", validation=validation, canonical=paths,
                    sha256=hashes, json_published_last=True, completed_at=engine.utc_now())
                v3.atomic_json_no_replace(run_dir/"published.json", published)
                v3.atomic_json_no_replace(claim_dir/"complete.json", published)
            engine.publish_with_signal_barrier(staged, canonical, signals, after_publish=record_publication)
            status, reason, exit_code = "complete", "scientific_result_published", 0
    except engine.RunInterruptedError as exc:
        status, reason, exit_code = "terminated", str(exc), 128+exc.signum
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        for stream in streams:
            stream.close()
        cleanup_error = None
        try:
            engine.terminate_live_process_before_unlock(process, locks, reason)
        except Exception as exc:
            cleanup_error = str(exc)
            raise
        finally:
            try:
                if created_run:
                    v3.atomic_json_no_replace(run_dir/"exit.json", dict(receipt, status=status, reason=reason,
                        exit_code=exit_code, solver_returncode=process.returncode if process else None,
                        cleanup_error=cleanup_error, finished_at=engine.utc_now()))
            finally:
                for number, handler in previous.items():
                    signal.signal(number, handler)
    return exit_code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", type=int, choices=SEQUENCES, required=True)
    parser.add_argument("--expected-manifest-sha256", required=True)
    args = parser.parse_args(argv)
    node = hpc_compute_guard.assert_slurm_compute_context()
    if (node not in engine.CPU_NODES or node != socket.gethostname().split(".", 1)[0]
            or (os.getuid(), os.getgid()) != (1004, 1008)):
        raise engine.SlurmRunError("sibling worker requires the approved CPU account")
    root = ROOT.resolve()
    if Path.cwd().resolve() != root:
        raise engine.SlurmRunError("cwd differs from the existing science root")
    snapshot = snapshot_relative(args.sequence)
    manifest_path = root/manifest_relative(args.sequence)
    if v3.sha256_file(manifest_path) != args.expected_manifest_sha256:
        raise engine.SlurmRunError("execution manifest differs from submit intent")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    release = json.loads((root/snapshot/RELEASE_REL).read_text(encoding="utf-8"))
    task = task_binding(json.loads((root/snapshot/CONFIG_REL).read_text(encoding="utf-8")), args.sequence,
        (root/release_builder.BATCH_REL).read_bytes(), release)
    solver = check_manifest(root, manifest, task, snapshot)
    release_builder.verify_evidence_files(release, root)
    approved.verify_scientific_dependencies(manifest)
    allowed = tuple(sorted(os.sched_getaffinity(0)))
    selected = engine.validate_slurm_allocation(os.environ, socket.gethostname(), allowed, engine.topology_for(allowed))
    run_id = validate_run_id(os.environ, task)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    v3.resource_snapshot(os.cpu_count() or 0, selected)
    locks = approved.acquire_locks(root, node, selected)
    return run_science(root, solver, task, run_id, node, selected, allowed, locks)


if __name__ == "__main__":
    raise SystemExit(main())
