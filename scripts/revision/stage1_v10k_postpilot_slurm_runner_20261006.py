"""Run the released sequence-2 sibling without modifying an older runner."""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hpc_compute_guard
import stage1_v10k_slurm_runner_v1 as engine
import stage1_v10k_parallel_runner_v3 as v3
import build_stage1_v10k_post_pilot_release_20261006 as release_builder

ROOT = engine.CANONICAL_ROOT
PREFIX = "all4_w10_10468750_10500000_recert_r2"
INTERVAL = (1.046875, 1.05)
RUN_ID_PREFIX = "seq2_10468750_10500000_r2_slurm_"
RELEASE_REL = Path("logs/stage1_v10k_post_pilot_sequence2_release_20261006_r1.json")
SNAPSHOT_REL = Path("code_snapshots/stage1_v10k_postpilot_seq2_20261006")
MANIFEST_REL = SNAPSHOT_REL / "configs/sequence2_execution.json"
MEMORY_LIMIT = 64 * 1024**3


def validated_release(payload: dict) -> dict:
    release_builder.verify_release_record(payload)
    target = payload["target"]
    if (target.get("sequence") != 2 or target.get("prefix") != PREFIX
            or target.get("interval") != list(INTERVAL)):
        raise engine.SlurmRunError("release does not bind the frozen sequence-2 sibling")
    return payload


def validate_run_id(environment) -> str:
    run_id = environment.get("S1_V10K_RUN_ID", "")
    suffix = run_id[len(RUN_ID_PREFIX):] if run_id.startswith(RUN_ID_PREFIX) else ""
    if not suffix or not suffix.replace("_", "").isalnum() or len(run_id) > 127:
        raise engine.SlurmRunError("missing sequence-2 submitted run identity")
    return run_id


class Locks:
    def __init__(self, streams, paths=()):
        self.streams = streams
        self.paths = paths

    @property
    def fds(self):
        return tuple(stream.fileno() for stream in self.streams)

    @property
    def resource_identities(self):
        return tuple(dict(fd=stream.fileno(), path=str(path),
            device=os.fstat(stream.fileno()).st_dev, inode=os.fstat(stream.fileno()).st_ino)
            for stream, path in zip(self.streams[1:], self.paths[1:]))

    def close(self):
        while self.streams:
            self.streams.pop().close()


def acquire_locks(root: Path, node: str, cpus: tuple[int, ...]) -> Locks:
    import fcntl
    streams = []
    paths = []
    try:
        legacy = root / ".direct_locks/stage1_v10k.lock"
        legacy.parent.mkdir(parents=True, exist_ok=True)
        streams.append(legacy.open("ab", buffering=0))
        paths.append(legacy)
        fcntl.flock(streams[-1].fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        resources = root / ".direct_locks/resources"
        for name in (node + ".v10k.lock", *(f"{node}.cpu{cpu:03d}.lock" for cpu in cpus)):
            path = resources / name
            streams.append(v3.acquire_lock(path))
            paths.append(path)
        return Locks(streams, paths)
    except Exception:
        Locks(streams).close()
        raise


def solver_command(root, solver, staging_prefix, selected):
    return ["taskset", "-c", ",".join(map(str, selected)), "/usr/bin/time", "-v", "-o",
            str(staging_prefix) + ".time.txt", str(v3.PYTHON_BIN), "-u", str(solver),
            "--registry", "configs/fullscale_systems_registry.csv", "--scale-id", "tamu_voltage_N10000",
            "--subset", "L1+L2+L3+L4", "--omega", "10",
            f"--lower={INTERVAL[0]:.17g}", f"--upper={INTERVAL[1]:.17g}",
            "--tol", "1e-9", "--max-relative-residual", "1e-7", "--out-prefix",
            str(staging_prefix.relative_to(root))]


def solver_environment(root):
    environment = os.environ.copy()
    environment.pop("GPU2_PASSWORD", None)
    environment.pop("HPC_PASSWORD", None)
    environment.update(PETSC_DIR=v3.PETSC_DIR, PETSC_ARCH=v3.PETSC_ARCH, SLEPC_DIR=v3.SLEPC_DIR,
        PYTHONPATH=v3.SLEPC_PYTHON + (":" + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""),
        PATH=f"{v3.PETSC_DIR}/{v3.PETSC_ARCH}/bin:" + environment.get("PATH", ""),
        LD_LIBRARY_PATH=f"{v3.SLEPC_DIR}/{v3.PETSC_ARCH}/lib:{v3.PETSC_DIR}/{v3.PETSC_ARCH}/lib:"
            + environment.get("LD_LIBRARY_PATH", ""),
        MPICH_CC="/usr/bin/gcc", MPICH_CXX="/usr/bin/g++", MPICH_FC="/usr/bin/gfortran",
        OMP_NUM_THREADS="12", MKL_NUM_THREADS="12", OPENBLAS_NUM_THREADS="12", PYTHONOPTIMIZE="0",
        SENSINGCOMPRESS_REPO_ROOT=str(root), LC_ALL="C", LANG="C")
    return environment


def check_manifest(root: Path, manifest: dict):
    if (manifest.get("prefix") != PREFIX or manifest.get("interval") != list(INTERVAL)
            or manifest.get("sequence") != 2):
        raise engine.SlurmRunError("execution manifest target differs")
    for relative, digest in manifest["files"].items():
        if v3.sha256_file(root / relative) != digest:
            raise engine.SlurmRunError("execution bundle differs: " + relative)
    solver = Path(__file__).resolve().with_name(v3.SOLVER_BUNDLE_NAME)
    if v3.sha256_file(solver) != v3.EXPECTED_SOLVER_SHA256:
        raise engine.SlurmRunError("scientific solver differs from its accepted source")
    return solver


def verify_scientific_dependencies(manifest: dict):
    expected = {relative.as_posix(): digest for relative, digest in v3.EXPECTED_HASHES.items()}
    if manifest.get("scientific_dependencies") != expected:
        raise engine.SlurmRunError("scientific dependencies differ from the accepted v3 map")
    return v3.verify_dependency_hashes()


def run_science(root, solver, release, run_id, node, selected, allowed, locks):
    run_dir = root / ".slurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".slurm_claims/stage1_v10k" / PREFIX
    canonical = root / v3.RESULT_DIR_REL / PREFIX
    process = None
    created_run = False
    signals = []
    status, reason, exit_code = "runner_failed", "runner_exception", 1
    streams = []
    receipt = dict(state="RUNNING", execution_protocol="slurm_post_pilot_sequence2_v1",
        run_id=run_id, slurm_job_id=os.environ["SLURM_JOB_ID"], node=node, sequence=2, prefix=PREFIX,
        interval=list(INTERVAL), release=RELEASE_REL.as_posix(),
        allocated_logical_cpus=list(allowed), scientific_physical_cpus=list(selected),
        resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",
        heartbeat_seconds=300, watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        dependency_sha256={relative.as_posix(): digest for relative, digest in v3.EXPECTED_HASHES.items()},
        virtual_address_limit_bytes=MEMORY_LIMIT, started_at=engine.utc_now())
    previous = {signum: signal.getsignal(signum) for signum in (signal.SIGTERM, signal.SIGINT)}
    for signum in previous:
        signal.signal(signum, lambda number, _frame: signals.append(number))
    try:
        engine.ensure_absent(canonical)
        run_dir.mkdir(parents=True, exist_ok=False)
        created_run = True
        claim_dir.mkdir(parents=True, exist_ok=False)
        staging = run_dir / "staging"
        staging.mkdir()
        staged_prefix = staging / PREFIX
        v3.atomic_json_no_replace(run_dir / "receipt.json", receipt)
        v3.atomic_json_no_replace(claim_dir / "claim.json", receipt)
        command = solver_command(root, solver, staged_prefix, selected)
        for name in ("solver.stdout.log", "solver.stderr.log"):
            streams.append((run_dir / name).open("xb", buffering=0))
        engine.check_interrupted(signals, "before_solver_start")
        process = subprocess.Popen(command, cwd=root, env=solver_environment(root), stdin=subprocess.DEVNULL,
            stdout=streams[0], stderr=streams[1], start_new_session=True, pass_fds=locks.fds)
        wrapper_ticks = v3.process_start_ticks(process.pid)
        solver_pid, solver_ticks = v3.discover_python_solver(process, tuple(command[7:]))
        v3.atomic_json_no_replace(run_dir / "solver.json", dict(receipt, pid=process.pid, command=command))
        start = time.monotonic()
        next_heartbeat, index = start, 0
        while process.poll() is None:
            now = time.monotonic()
            if signals or now - start >= 82800:
                reason = f"signal_{signals[0]}" if signals else "watchdog_timeout"
                exit_code = 128 + signals[0] if signals else 124
                v3.terminate_process_group(process, reason)
                break
            if now >= next_heartbeat:
                chain = v3.validate_compute_chain(supervisor_pid=os.getpid(), wrapper_pid=process.pid,
                    wrapper_start_ticks=wrapper_ticks, wrapper_argv=tuple(command[3:]), solver_pid=solver_pid,
                    solver_start_ticks=solver_ticks, solver_argv=tuple(command[7:]), cpus=selected,
                    expected_locks=locks.resource_identities)
                v3.atomic_json_no_replace(run_dir / f"heartbeat_{index:06d}.json",
                    dict(receipt, pid=process.pid, elapsed_seconds=now-start, at=engine.utc_now(), compute_chain=chain))
                index += 1
                next_heartbeat = now + 300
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
                          time=Path(str(staged_prefix) + ".time.txt"))
            validation = v3.validate_staged_result(staged["json"], staged["npz"], staged["time"], *INTERVAL)
            def record_publication(hashes, paths):
                published = dict(receipt, state="COMPLETED", validation=validation, canonical=paths,
                    sha256=hashes, json_published_last=True, completed_at=engine.utc_now())
                v3.atomic_json_no_replace(run_dir / "published.json", published)
                v3.atomic_json_no_replace(claim_dir / "complete.json", published)
            engine.publish_with_signal_barrier(staged, canonical, signals, after_publish=record_publication)
            status, reason, exit_code = "complete", "scientific_result_published", 0
    except engine.RunInterruptedError as exc:
        status, reason, exit_code = "terminated", str(exc), 128 + exc.signum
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
                    v3.atomic_json_no_replace(run_dir / "exit.json", dict(receipt, status=status, reason=reason,
                        exit_code=exit_code, solver_returncode=process.returncode if process else None,
                        cleanup_error=cleanup_error, finished_at=engine.utc_now()))
            finally:
                for signum, handler in previous.items():
                    signal.signal(signum, handler)
    return exit_code


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-manifest-sha256", required=True)
    args = parser.parse_args(argv)
    node = hpc_compute_guard.assert_slurm_compute_context()
    if (node not in engine.CPU_NODES or node != socket.gethostname().split(".", 1)[0]
            or (os.getuid(), os.getgid()) != (1004, 1008)):
        raise engine.SlurmRunError("sequence-2 worker requires the approved CPU account")
    root = ROOT.resolve()
    if Path.cwd().resolve() != root:
        raise engine.SlurmRunError("cwd differs from the existing science root")
    allowed = tuple(sorted(os.sched_getaffinity(0)))
    selected = engine.validate_slurm_allocation(os.environ, socket.gethostname(), allowed, engine.topology_for(allowed))
    run_id = validate_run_id(os.environ)
    if v3.sha256_file(root / MANIFEST_REL) != args.expected_manifest_sha256:
        raise engine.SlurmRunError("execution manifest differs from submit intent")
    manifest = json.loads((root / MANIFEST_REL).read_text(encoding="utf-8"))
    solver = check_manifest(root, manifest)
    release = validated_release(json.loads((root / SNAPSHOT_REL / RELEASE_REL).read_text(encoding="utf-8")))
    release_builder.verify_evidence_files(release, root)
    verify_scientific_dependencies(manifest)
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_LIMIT, MEMORY_LIMIT))
    v3.resource_snapshot(os.cpu_count() or 0, selected)
    locks = acquire_locks(root, node, selected)
    return run_science(root, solver, release, run_id, node, selected, allowed, locks)


if __name__ == "__main__":
    raise SystemExit(main())
