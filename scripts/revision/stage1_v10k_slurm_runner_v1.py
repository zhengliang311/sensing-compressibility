"""Run one TAMU V10k slice inside a scheduler-owned CPU allocation.

The cluster advertises each hardware thread as a Slurm core.  This runner
therefore requires a 24-CPU allocation, reads the real Linux topology, and
binds the scientific solver to one logical CPU from each of 12 distinct
physical cores.  It fails before starting science when that mapping cannot be
proved.
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Mapping
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import stage1_v10k_parallel_runner_v3 as v3

CANONICAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
RESULT_DIR_REL = v3.RESULT_DIR_REL
PREFIX = "all4_w10_09750000_09875000_recert_r3"
LOWER = 0.975
UPPER = 0.9875
PARENT_PREFIX = "all4_w10_09750000_09875000_recert_r2"
PARENT_RUN_ID = "slot3_09750000_09875000_r2_20260919T123351Z"
EXECUTION_PROTOCOL = "slurm_managed_v1"
ALLOCATED_LOGICAL_CPUS = 24
SCIENTIFIC_PHYSICAL_CORES = 12
HEARTBEAT_SECONDS = 300
WATCHDOG_SECONDS = 82800
CPU_NODES = tuple(f"node{i:03d}" for i in range(1, 7))
RUN_ID_PREFIX = "slot3_09750000_09875000_r3_slurm_"


class SlurmRunError(RuntimeError):
    """Raised when the allocation or scientific result violates the contract."""


class RunInterruptedError(SlurmRunError):
    """Raised after science exits but before publication when a signal is pending."""

    def __init__(self, signum: int, phase: str) -> None:
        super().__init__(f"signal_{signum}_during_{phase}")
        self.signum = signum
        self.phase = phase


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def topology_for(cpus: tuple[int, ...]) -> dict[int, tuple[int, int]]:
    topology: dict[int, tuple[int, int]] = {}
    root = Path("/sys/devices/system/cpu")
    for cpu in cpus:
        directory = root / f"cpu{cpu}" / "topology"
        try:
            package = int((directory / "physical_package_id").read_text().strip())
            core = int((directory / "core_id").read_text().strip())
        except (OSError, ValueError) as exc:
            raise SlurmRunError(f"cannot read physical topology for cpu{cpu}") from exc
        topology[cpu] = (package, core)
    return topology


def select_physical_cpus(
    allowed: tuple[int, ...],
    topology: Mapping[int, tuple[int, int]],
) -> tuple[int, ...]:
    if len(allowed) != ALLOCATED_LOGICAL_CPUS or len(set(allowed)) != len(allowed):
        raise SlurmRunError(
            f"expected exactly {ALLOCATED_LOGICAL_CPUS} allocated logical CPUs, got {allowed}"
        )
    missing = sorted(set(allowed) - set(topology))
    if missing:
        raise SlurmRunError(f"missing topology for allocated CPUs: {missing}")
    by_core: dict[tuple[int, int], list[int]] = {}
    for cpu in sorted(allowed):
        by_core.setdefault(tuple(topology[cpu]), []).append(cpu)
    if len(by_core) < SCIENTIFIC_PHYSICAL_CORES:
        raise SlurmRunError(
            "allocation exposes fewer than 12 distinct physical cores: "
            f"{len(by_core)} from logical CPUs {allowed}"
        )
    selected = tuple(
        min(by_core[key]) for key in sorted(by_core)[:SCIENTIFIC_PHYSICAL_CORES]
    )
    if len({topology[cpu] for cpu in selected}) != SCIENTIFIC_PHYSICAL_CORES:
        raise SlurmRunError("selected CPU set is not physically distinct")
    return selected


def _env_int(environment: Mapping[str, str], name: str) -> int:
    try:
        return int(environment[name])
    except (KeyError, ValueError) as exc:
        raise SlurmRunError(f"missing or invalid Slurm variable {name}") from exc


def validate_slurm_allocation(
    environment: Mapping[str, str],
    hostname: str,
    allowed: tuple[int, ...],
    topology: Mapping[int, tuple[int, int]],
) -> tuple[int, ...]:
    job_id = environment.get("SLURM_JOB_ID", "")
    if not job_id.isdigit():
        raise SlurmRunError("runner must execute inside one numeric Slurm job")
    node = hostname.split(".", maxsplit=1)[0]
    if node not in CPU_NODES:
        raise SlurmRunError(f"Slurm job is not on an approved CPU node: {node}")
    if environment.get("SLURM_JOB_PARTITION") != "cpu":
        raise SlurmRunError(
            f"expected cpu partition, got {environment.get('SLURM_JOB_PARTITION')!r}"
        )
    exact = {
        "SLURM_NNODES": 1,
        "SLURM_NTASKS": 1,
        "SLURM_CPUS_PER_TASK": ALLOCATED_LOGICAL_CPUS,
    }
    for name, expected in exact.items():
        actual = _env_int(environment, name)
        if actual != expected:
            raise SlurmRunError(f"{name}={actual}, expected {expected}")
    if _env_int(environment, "SLURM_MEM_PER_NODE") < 65536:
        raise SlurmRunError("Slurm allocation has less than 64 GiB memory")
    return select_physical_cpus(allowed, topology)


def validate_run_id(environment: Mapping[str, str]) -> str:
    run_id = environment.get("S1_V10K_RUN_ID", "")
    suffix = run_id.removeprefix(RUN_ID_PREFIX)
    if not suffix or not suffix.replace("_", "").isalnum() or len(run_id) > 127:
        raise SlurmRunError(f"invalid or missing submitted run ID: {run_id!r}")
    return run_id


def acquire_global_v10k_lock(root: Path):
    """Serialize against the established guarded-direct entry point."""
    import fcntl

    path = root / ".direct_locks/stage1_v10k.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    stream = path.open("ab", buffering=0)
    try:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        stream.close()
        raise SlurmRunError(f"global V10k lock is already held: {path}") from exc
    return stream


def ensure_absent(prefix: Path) -> None:
    matches = [
        prefix.with_suffix(".json"),
        prefix.with_suffix(".npz"),
        Path(f"{prefix}.time.txt"),
    ]
    existing = [str(path) for path in matches if path.exists()]
    if existing:
        raise SlurmRunError(f"canonical r3 target is not empty: {existing}")


def validate_parent_lineage(root: Path) -> dict[str, object]:
    parent_run_dir = root / ".direct_runs/stage1_v10k" / PARENT_RUN_ID
    exit_path = parent_run_dir / "exit.json"
    try:
        payload = json.loads(exit_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SlurmRunError(f"cannot read fixed r2 terminal lineage: {exit_path}") from exc
    expected = {
        "run_id": PARENT_RUN_ID,
        "status": "terminated",
        "exit_code": 90,
        "solver_returncode": -15,
    }
    for name, value in expected.items():
        if payload.get(name) != value:
            raise SlurmRunError(f"r2 terminal lineage mismatch {name}: {payload.get(name)!r}")
    reason = str(payload.get("reason", ""))
    if not reason.startswith("scheduler_conflict:"):
        raise SlurmRunError(f"r2 terminal reason is not scheduler conflict: {reason!r}")
    parent_prefix = root / RESULT_DIR_REL / PARENT_PREFIX
    parent_outputs = (
        parent_prefix.with_suffix(".json"),
        parent_prefix.with_suffix(".npz"),
        Path(f"{parent_prefix}.time.txt"),
        parent_run_dir / "published.json",
    )
    existing = [str(path) for path in parent_outputs if path.exists()]
    if existing:
        raise SlurmRunError(f"r2 failure unexpectedly has published outputs: {existing}")
    return payload


def atomic_replace_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    with temp.open("x", encoding="utf-8") as stream:
        json.dump(payload, stream, indent=2, sort_keys=True)
        stream.write("\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(temp, path)


def check_interrupted(signal_numbers: list[int], phase: str) -> None:
    if signal_numbers:
        raise RunInterruptedError(signal_numbers[0], phase)


def publish_with_signal_barrier(
    staged: dict[str, Path],
    canonical_prefix: Path,
    signal_numbers: list[int],
    after_publish: Callable[[dict[str, str], dict[str, str]], None] | None = None,
) -> tuple[dict[str, str], dict[str, str]]:
    """Enter the no-replace commit only when TERM/INT cannot race its start."""
    handled = {signal.SIGTERM, signal.SIGINT}
    pthread_sigmask = getattr(signal, "pthread_sigmask", None)
    if pthread_sigmask is None:
        check_interrupted(signal_numbers, "before_publication_commit")
        published = v3.publish_no_replace(staged, canonical_prefix)
        if after_publish is not None:
            after_publish(*published)
        return published
    previous = pthread_sigmask(signal.SIG_BLOCK, handled)
    try:
        check_interrupted(signal_numbers, "before_publication_commit")
        pending = signal.sigpending().intersection(handled)
        if pending:
            raise RunInterruptedError(
                min(int(item) for item in pending), "before_publication_commit"
            )
        published = v3.publish_no_replace(staged, canonical_prefix)
        if after_publish is not None:
            after_publish(*published)
        return published
    finally:
        pthread_sigmask(signal.SIG_SETMASK, previous)


def terminate_live_process_before_unlock(
    process: subprocess.Popen[bytes] | None,
    global_lock,
    reason: str,
) -> None:
    """Prove the process group is gone before releasing cross-entry serialization."""
    if process is not None and process.poll() is None:
        v3.terminate_process_group(process, reason)
        try:
            process.wait(timeout=180)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=30)
        if process.poll() is None:
            raise SlurmRunError("scientific process group remains live; global lock retained")
    global_lock.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-runner-sha256", required=True)
    args = parser.parse_args(argv)

    root = CANONICAL_ROOT.resolve()
    if Path.cwd().resolve() != root:
        raise SlurmRunError(f"cwd must be canonical shared root: {Path.cwd()}")
    runner_path = Path(__file__).resolve()
    if v3.sha256_file(runner_path) != args.expected_runner_sha256:
        raise SlurmRunError("Slurm runner identity differs from launcher contract")
    solver_path = runner_path.with_name(v3.SOLVER_BUNDLE_NAME)
    if v3.sha256_file(solver_path) != v3.EXPECTED_SOLVER_SHA256:
        raise SlurmRunError("scientific solver identity differs from reviewed solver")

    allowed = tuple(sorted(os.sched_getaffinity(0)))
    selected = validate_slurm_allocation(
        os.environ,
        socket.gethostname(),
        allowed,
        topology_for(allowed),
    )
    run_id = validate_run_id(os.environ)
    parent = validate_parent_lineage(root)
    canonical_prefix = root / RESULT_DIR_REL / PREFIX
    ensure_absent(canonical_prefix)

    job_id = os.environ["SLURM_JOB_ID"]
    global_lock = acquire_global_v10k_lock(root)
    run_dir = root / ".slurm_runs/stage1_v10k" / run_id
    claim_dir = root / ".slurm_claims/stage1_v10k" / PREFIX
    run_dir.mkdir(parents=True)
    claim_dir.mkdir(parents=True)
    staging_dir = run_dir / "staging"
    staging_dir.mkdir()
    staging_prefix = staging_dir / PREFIX

    receipt: dict[str, object] = {
        "state": "RUNNING",
        "execution_protocol": EXECUTION_PROTOCOL,
        "run_id": run_id,
        "slurm_job_id": job_id,
        "node": socket.gethostname().split(".", maxsplit=1)[0],
        "allocated_logical_cpus": list(allowed),
        "scientific_physical_cpus": list(selected),
        "scientific_physical_cores": [list(topology_for(selected)[cpu]) for cpu in selected],
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "recovery_of_prefix": PARENT_PREFIX,
        "recovery_of_run_id": PARENT_RUN_ID,
        "parent_terminal_reason": parent["reason"],
        "heartbeat_seconds": HEARTBEAT_SECONDS,
        "watchdog_seconds": WATCHDOG_SECONDS,
        "tol": 1e-9,
        "residual_gate": 1e-7,
        "started_at": utc_now(),
    }
    v3.atomic_json_no_replace(run_dir / "receipt.json", receipt)
    v3.atomic_json_no_replace(claim_dir / "claim.json", receipt)

    environment = os.environ.copy()
    environment.update(
        PETSC_DIR=v3.PETSC_DIR,
        PETSC_ARCH=v3.PETSC_ARCH,
        SLEPC_DIR=v3.SLEPC_DIR,
        PYTHONPATH=v3.SLEPC_PYTHON
        + (":" + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""),
        PATH=f"{v3.PETSC_DIR}/{v3.PETSC_ARCH}/bin:" + environment.get("PATH", ""),
        LD_LIBRARY_PATH=(
            f"{v3.SLEPC_DIR}/{v3.PETSC_ARCH}/lib:"
            f"{v3.PETSC_DIR}/{v3.PETSC_ARCH}/lib:"
            + environment.get("LD_LIBRARY_PATH", "")
        ),
        MPICH_CC="/usr/bin/gcc",
        MPICH_CXX="/usr/bin/g++",
        MPICH_FC="/usr/bin/gfortran",
        OMP_NUM_THREADS="12",
        MKL_NUM_THREADS="12",
        OPENBLAS_NUM_THREADS="12",
        PYTHONOPTIMIZE="0",
        SENSINGCOMPRESS_REPO_ROOT=str(root),
        LC_ALL="C",
        LANG="C",
    )
    time_path = Path(f"{staging_prefix}.time.txt")
    solver_command = [
        str(v3.PYTHON_BIN),
        "-u",
        str(solver_path),
        "--registry",
        "configs/fullscale_systems_registry.csv",
        "--scale-id",
        "tamu_voltage_N10000",
        "--subset",
        "L1+L2+L3+L4",
        "--omega",
        "10",
        f"--lower={LOWER:.17g}",
        f"--upper={UPPER:.17g}",
        "--tol",
        "1e-9",
        "--max-relative-residual",
        "1e-7",
        "--out-prefix",
        str(staging_prefix.relative_to(root)),
    ]
    command = [
        "taskset",
        "-c",
        ",".join(map(str, selected)),
        "/usr/bin/time",
        "-v",
        "-o",
        str(time_path),
        *solver_command,
    ]
    stdout = (run_dir / "solver.stdout.log").open("xb", buffering=0)
    stderr = (run_dir / "solver.stderr.log").open("xb", buffering=0)
    process: subprocess.Popen[bytes] | None = None
    signal_number: list[int] = []

    def receive(signum: int, _frame: object) -> None:
        signal_number.append(signum)

    signal.signal(signal.SIGTERM, receive)
    signal.signal(signal.SIGINT, receive)
    status = "runner_failed"
    reason = "runner_exception"
    exit_code = 1
    try:
        process = subprocess.Popen(
            command,
            cwd=root,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=stdout,
            stderr=stderr,
            start_new_session=True,
        )
        v3.atomic_json_no_replace(
            run_dir / "solver.json",
            {**receipt, "pid": process.pid, "command": command, "spawned_at": utc_now()},
        )
        started = time.monotonic()
        next_heartbeat = started
        heartbeat_index = 0
        while process.poll() is None:
            now = time.monotonic()
            if signal_number:
                reason = f"signal_{signal_number[0]}"
                exit_code = 128 + signal_number[0]
                v3.terminate_process_group(process, reason)
                break
            if now - started >= WATCHDOG_SECONDS:
                reason = "watchdog_timeout"
                exit_code = 124
                v3.terminate_process_group(process, reason)
                break
            if now >= next_heartbeat:
                v3.atomic_json_no_replace(
                    run_dir / f"heartbeat_{heartbeat_index:06d}.json",
                    {
                        "state": "RUNNING",
                        "run_id": run_id,
                        "slurm_job_id": job_id,
                        "pid": process.pid,
                        "at": utc_now(),
                        "elapsed_seconds": now - started,
                        "scientific_physical_cpus": list(selected),
                    },
                )
                heartbeat_index += 1
                next_heartbeat = now + HEARTBEAT_SECONDS
            time.sleep(2)
        returncode = process.wait(timeout=180)
        if reason in {"watchdog_timeout"} or reason.startswith("signal_"):
            status = "terminated"
        elif returncode != 0:
            status = "solver_failed"
            reason = f"solver_returncode_{returncode}"
            exit_code = returncode if 0 < returncode < 256 else 1
        else:
            check_interrupted(signal_number, "after_solver_exit")
            stdout.flush()
            stderr.flush()
            os.fsync(stdout.fileno())
            os.fsync(stderr.fileno())
            check_interrupted(signal_number, "before_result_validation")
            staged = {
                "json": staging_prefix.with_suffix(".json"),
                "npz": staging_prefix.with_suffix(".npz"),
                "time": time_path,
            }
            validation = v3.validate_staged_result(
                staged["json"], staged["npz"], staged["time"], LOWER, UPPER
            )
            check_interrupted(signal_number, "after_result_validation")

            def record_publication(
                committed_hashes: dict[str, str], committed_paths: dict[str, str]
            ) -> None:
                published = {
                    **receipt,
                    "state": "COMPLETED",
                    "completed_at": utc_now(),
                    "validation": validation,
                    "canonical": committed_paths,
                    "sha256": committed_hashes,
                    "json_published_last": True,
                }
                v3.atomic_json_no_replace(run_dir / "published.json", published)
                v3.atomic_json_no_replace(claim_dir / "complete.json", published)

            publish_with_signal_barrier(
                staged,
                canonical_prefix,
                signal_number,
                after_publish=record_publication,
            )
            status = "complete"
            reason = "scientific_result_published"
            exit_code = 0
    except RunInterruptedError as exc:
        status = "terminated"
        reason = str(exc)
        exit_code = 128 + exc.signum
    except Exception as exc:
        reason = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        active_exception = sys.exc_info()[0] is not None
        cleanup_error: Exception | None = None
        stdout.close()
        stderr.close()
        try:
            terminate_live_process_before_unlock(process, global_lock, reason)
        except Exception as exc:
            cleanup_error = exc
        exit_payload = {
            **receipt,
            "status": status,
            "reason": reason,
            "exit_code": exit_code,
            "solver_returncode": process.returncode if process is not None else None,
            "cleanup_error": str(cleanup_error) if cleanup_error is not None else None,
            "finished_at": utc_now(),
        }
        try:
            v3.atomic_json_no_replace(run_dir / "exit.json", exit_payload)
        except Exception:
            pass
        if cleanup_error is not None and not active_exception:
            raise cleanup_error
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
