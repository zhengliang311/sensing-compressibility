"""Fail-closed parallel-v3 supervisor for one TAMU V10k SLEPc slice.

Parallelism is strictly inter-node: one node-level V10k lock and exactly twelve
node-qualified CPU locks are inherited by the complete compute chain. Prefix,
run and publication isolation remain unchanged from the guarded-direct runner.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import math
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import BinaryIO

import numpy as np

CANONICAL_ROOT = Path("/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
RESULT_DIR_REL = Path(
    "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2"
)
PYTHON_BIN = Path("/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python")
PETSC_DIR = "/cm/shared/apps/petsc-3.14.0"
PETSC_ARCH = "test"
SLEPC_DIR = "/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2"
SLEPC_PYTHON = "/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current"
SOLVER_BUNDLE_NAME = "stage1_slepc_spectrum_slice.py"
EXPECTED_SOLVER_SHA256 = "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
EXPECTED_PARSEVAL_TOTAL_ENERGY = 15915.344416774478
CACHE_REL = Path("data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl")
EXPECTED_MATRIX_SHA256 = "ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1"
SPECTRAL_CONTRACT = "parseval_full_lifted_projector_v2"
BACKEND = "slepc-3.14.2-krylovschur-spectrum-slicing"
HEARTBEAT_SECONDS = 300
WATCHDOG_SECONDS = 82800
SCHEDULER_POLL_SECONDS = 15
TERMINATION_GRACE_SECONDS = 120
MIN_AVAILABLE_KIB = 100663296
MIN_FREE_DISK_KIB = 10485760
MAX_LOAD_FRACTION = 0.80

EXPECTED_HASHES = {
    Path(
        "scripts/revision/stage1_fullscale_sweep.py"
    ): "ed16b4ebdcdb947ef2ca952dbeed8dcd6c2eb0d56fa8aed58c1b26a27c9bde9d",
    Path(
        "scripts/revision/stage2_temporal_split.py"
    ): "8efcd75fd939bf91b37eed7f84043e04a59c209ed42e9e44e7e801496919446f",
    Path(
        "sensingcompress/__init__.py"
    ): "64a164971cf9c982ad4d8d46620885e139c3851bafe6af093052dda85f1e8f3b",
    Path(
        "sensingcompress/theory/__init__.py"
    ): "dd7033dae8d8e145842d5164cf991d1962db6d7b571bf08e5a940957cd721386",
    Path(
        "sensingcompress/theory/multilayer_gsp.py"
    ): "38257159519d0890a9b7cd4416af99932ce0fbf818bb04254b64e4afdf7e713f",
    Path(
        "sensingcompress/theory/gsp.py"
    ): "241c37c62ff0f047025b790f50e5aab9b5502e5ff32f5eeb2c8318e410370f49",
    Path(
        "sensingcompress/theory/directed_gsp.py"
    ): "5e73e7af6f5849593bc2e62bf1388f37a8778b85d4e15e79f7ab0a97a007607f",
    Path(
        "configs/fullscale_systems_registry.csv"
    ): "ad1622168d27a0a3673c39062155c2d9808e369294e7913a3604921cff517cb8",
    CACHE_REL: "23dd4c0181dba6e2de842699bd5d0fd3f0d8da9dda403b29dca0f6f8c591c1b6",
}

EXECUTION_PROTOCOL = "parallel_v3"
RESOURCE_LOCK_PROTOCOL = "one_v10k_per_node_plus_12_cpu_locks_v1"
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
_RUN_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")
_PREFIX = re.compile(r"^all4_w10_(\d{8})_(\d{8})_recert_r([1-9][0-9]*)$")
_NODE = re.compile(r"^node00[1-7]$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_V10K_JOB_NAME = re.compile(r"(?:slepc|v10k|s1.*slice|stage1.*slice)", re.IGNORECASE)
LEGACY_ORPHAN_BLOCK_REL = Path(".direct_locks/stage1_v10k_orphan_block.json")
PARALLEL_ORPHAN_DIR_REL = Path(".direct_locks/stage1_v10k_orphans")
_EVENT_LOG_PATH: Path | None = None


class DirectRunError(RuntimeError):
    """Raised when a direct execution safety or scientific check fails."""


def utc_now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def emit(event: str, **fields: object) -> None:
    line = json.dumps({"event": event, "timestamp_utc": utc_now(), **fields}, sort_keys=True)
    try:
        print(line, flush=True)
    except (BrokenPipeError, OSError):
        pass
    if _EVENT_LOG_PATH is not None:
        try:
            with _EVENT_LOG_PATH.open("a", encoding="utf-8") as stream:
                stream.write(line + "\n")
                stream.flush()
                os.fsync(stream.fileno())
        except OSError:
            pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(8 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def atomic_json_no_replace(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f".{path.name}.{os.getpid()}.{time.time_ns()}.tmp")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(temp, flags, 0o440)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, indent=2, sort_keys=True)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.link(temp, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
        try:
            temp.unlink()
        except OSError:
            pass
    except Exception:
        raise


def process_identity(pid: int) -> dict[str, object]:
    stat_text = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8")
    closing = stat_text.rfind(")")
    if closing < 0:
        raise DirectRunError(f"invalid /proc stat record for pid {pid}")
    fields = stat_text[closing + 2 :].split()
    if len(fields) < 20:
        raise DirectRunError(f"short /proc stat record for pid {pid}")
    command_bytes = Path(f"/proc/{pid}/cmdline").read_bytes()
    argv = [item.decode("utf-8", "surrogateescape") for item in command_bytes.split(b"\0") if item]
    return {
        "pid": pid,
        "ppid": int(fields[1]),
        "pgid": int(fields[2]),
        "sid": int(fields[3]),
        "start_ticks": int(fields[19]),
        "affinity": sorted(os.sched_getaffinity(pid)),
        "argv": argv,
    }


def process_start_ticks(pid: int) -> int:
    return int(process_identity(pid)["start_ticks"])


def process_group_members(pgid: int) -> list[dict[str, object]]:
    members: list[dict[str, object]] = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            identity = process_identity(int(entry.name))
        except (OSError, ProcessLookupError, DirectRunError, ValueError):
            continue
        if identity["pgid"] == pgid:
            members.append(identity)
    return sorted(members, key=lambda item: int(item["pid"]))


def verify_inherited_lock_fds(
    pid: int,
    expected_locks: tuple[dict[str, object], ...],
) -> list[dict[str, object]]:
    if len(expected_locks) != 13:
        raise DirectRunError(f"expected 13 inherited locks, got {len(expected_locks)}")
    expected_keys = {(int(item["device"]), int(item["inode"])) for item in expected_locks}
    if len(expected_keys) != len(expected_locks):
        raise DirectRunError("expected lock inode identities are not unique")
    observed: list[dict[str, object]] = []
    for item in expected_locks:
        descriptor = int(item["fd"])
        status = os.stat(f"/proc/{pid}/fd/{descriptor}")
        path_status = Path(str(item["path"])).stat()
        actual = (int(status.st_dev), int(status.st_ino))
        path_actual = (int(path_status.st_dev), int(path_status.st_ino))
        expected = (int(item["device"]), int(item["inode"]))
        if actual != expected or path_actual != expected:
            raise DirectRunError(
                f"inherited lock mismatch pid={pid} fd={descriptor} "
                f"expected={expected} actual={actual} path_actual={path_actual}"
            )
        observed.append(
            {
                "fd": descriptor,
                "path": item["path"],
                "device": actual[0],
                "inode": actual[1],
                "path_device": path_actual[0],
                "path_inode": path_actual[1],
            }
        )
    return observed


def validate_compute_chain(
    *,
    supervisor_pid: int,
    wrapper_pid: int,
    wrapper_start_ticks: int,
    wrapper_argv: tuple[str, ...],
    solver_pid: int,
    solver_start_ticks: int,
    solver_argv: tuple[str, ...],
    cpus: tuple[int, ...],
    expected_locks: tuple[dict[str, object], ...],
) -> dict[str, object]:
    wrapper = process_identity(wrapper_pid)
    solver = process_identity(solver_pid)
    expected_affinity = list(cpus)
    if int(wrapper["start_ticks"]) != wrapper_start_ticks:
        raise DirectRunError("GNU time wrapper PID identity changed")
    if int(wrapper["ppid"]) != supervisor_pid:
        raise DirectRunError(f"GNU time wrapper PPID changed: {wrapper}")
    if int(wrapper["pgid"]) != wrapper_pid or int(wrapper["sid"]) != wrapper_pid:
        raise DirectRunError(f"GNU time wrapper is not the computation group leader: {wrapper}")
    if wrapper["affinity"] != expected_affinity:
        raise DirectRunError(f"GNU time wrapper affinity changed: {wrapper}")
    if tuple(wrapper["argv"]) != wrapper_argv:
        raise DirectRunError(f"GNU time wrapper argv changed: {wrapper['argv']!r}")
    if int(solver["start_ticks"]) != solver_start_ticks:
        raise DirectRunError("Python solver PID identity changed")
    if int(solver["ppid"]) != wrapper_pid:
        raise DirectRunError(f"Python solver PPID changed: {solver}")
    if int(solver["pgid"]) != wrapper_pid or int(solver["sid"]) != wrapper_pid:
        raise DirectRunError(f"Python solver left the computation group/session: {solver}")
    if solver["affinity"] != expected_affinity:
        raise DirectRunError(f"Python solver affinity changed: {solver}")
    if tuple(solver["argv"]) != solver_argv or "--force" in solver["argv"]:
        raise DirectRunError(f"Python solver argv changed: {solver['argv']!r}")
    members = process_group_members(wrapper_pid)
    member_pids = {int(item["pid"]) for item in members}
    if member_pids != {wrapper_pid, solver_pid}:
        raise DirectRunError(f"unexpected computation-group members: {members}")
    wrapper_locks = verify_inherited_lock_fds(wrapper_pid, expected_locks)
    solver_locks = verify_inherited_lock_fds(solver_pid, expected_locks)
    return {
        "time_wrapper": wrapper,
        "python_solver": solver,
        "group_members": members,
        "time_wrapper_lock_fds": wrapper_locks,
        "python_solver_lock_fds": solver_locks,
    }


def discover_python_solver(
    process: subprocess.Popen[bytes],
    solver_argv: tuple[str, ...],
    timeout_seconds: float = 30.0,
) -> tuple[int, int]:
    deadline = time.monotonic() + timeout_seconds
    last_members: list[dict[str, object]] = []
    while time.monotonic() < deadline:
        last_members = process_group_members(process.pid)
        matches = [item for item in last_members if tuple(item["argv"]) == solver_argv]
        if len(matches) == 1:
            match = matches[0]
            return int(match["pid"]), int(match["start_ticks"])
        if len(matches) > 1:
            raise DirectRunError(f"multiple exact Python solver processes: {matches}")
        if process.poll() is not None:
            break
        time.sleep(0.1)
    raise DirectRunError(
        f"could not identify the exact Python solver in the computation group: {last_members}"
    )


def scheduler_snapshot(node: str) -> str:
    completed = subprocess.run(
        ["squeue", "-h", "-w", node, "-o", "%A|%u|%j|%T|%N|%R"],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise DirectRunError(
            f"scheduler query failed rc={completed.returncode}: {completed.stderr.strip()}"
        )
    return completed.stdout.strip()


def cluster_v10k_scheduler_snapshot() -> str:
    completed = subprocess.run(
        [
            "squeue",
            "-h",
            "-u",
            "zhengliang01",
            "-o",
            "%A|%u|%j|%T|%N|%R",
        ],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode != 0:
        raise DirectRunError(
            "cluster V10k scheduler query failed "
            f"rc={completed.returncode}: {completed.stderr.strip()}"
        )
    conflicts: list[str] = []
    for line in completed.stdout.splitlines():
        fields = line.split("|", maxsplit=5)
        if len(fields) >= 4 and _V10K_JOB_NAME.search(fields[2]):
            conflicts.append(line)
    return "\n".join(conflicts)


def fail_on_scheduler_conflict(node: str) -> None:
    snapshot = scheduler_snapshot(node)
    if snapshot:
        raise DirectRunError(f"scheduler conflict on {node}: {snapshot}")
    v10k_snapshot = cluster_v10k_scheduler_snapshot()
    if v10k_snapshot:
        raise DirectRunError(f"cluster-wide V10k scheduler conflict: {v10k_snapshot}")


def fail_on_v10k_process_conflict() -> None:
    completed = subprocess.run(
        ["pgrep", "-af", "stage1_slepc_spectrum_slice.py"],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode not in (0, 1):
        raise DirectRunError(f"pgrep failed rc={completed.returncode}: {completed.stderr.strip()}")
    conflicts = []
    for line in completed.stdout.splitlines():
        first = line.split(maxsplit=1)[0]
        if first.isdigit() and int(first) != os.getpid():
            conflicts.append(line)
    if conflicts:
        raise DirectRunError("existing V10k solver process detected: " + " | ".join(conflicts))


def parse_cpu_set(specification: str, logical_cpus: int) -> tuple[int, ...]:
    values: set[int] = set()
    for item in specification.split(","):
        item = item.strip()
        if not item:
            raise DirectRunError("empty CPU-set component")
        if "-" in item:
            parts = item.split("-")
            if len(parts) != 2 or not all(part.isdigit() for part in parts):
                raise DirectRunError(f"invalid CPU range: {item}")
            start, end = map(int, parts)
            if start > end:
                raise DirectRunError(f"descending CPU range: {item}")
            values.update(range(start, end + 1))
        elif item.isdigit():
            values.add(int(item))
        else:
            raise DirectRunError(f"invalid CPU identifier: {item}")
    ordered = tuple(sorted(values))
    if len(ordered) != 12:
        raise DirectRunError(f"V10k contract requires exactly 12 CPUs, got {ordered}")
    if ordered[0] < 0 or ordered[-1] >= logical_cpus:
        raise DirectRunError(f"CPU set {ordered} exceeds 0..{logical_cpus - 1}")
    return ordered


def _cpu_times(cpus: tuple[int, ...]) -> dict[int, tuple[int, int]]:
    wanted = set(cpus)
    values: dict[int, tuple[int, int]] = {}
    for line in Path("/proc/stat").read_text(encoding="ascii").splitlines():
        fields = line.split()
        if not fields or not re.fullmatch(r"cpu\d+", fields[0]):
            continue
        cpu = int(fields[0][3:])
        if cpu not in wanted:
            continue
        counters = [int(value) for value in fields[1:]]
        total = sum(counters)
        idle = counters[3] + (counters[4] if len(counters) > 4 else 0)
        values[cpu] = (total, idle)
    if set(values) != wanted:
        raise DirectRunError(f"could not sample all selected CPUs: {sorted(wanted - set(values))}")
    return values


def selected_cpu_busy(cpus: tuple[int, ...]) -> dict[int, float]:
    first = _cpu_times(cpus)
    time.sleep(1)
    second = _cpu_times(cpus)
    busy: dict[int, float] = {}
    for cpu in cpus:
        total_delta = second[cpu][0] - first[cpu][0]
        idle_delta = second[cpu][1] - first[cpu][1]
        if total_delta <= 0:
            raise DirectRunError(f"invalid CPU counter delta for cpu{cpu}")
        busy[cpu] = max(0.0, min(1.0, 1.0 - idle_delta / total_delta))
    return busy


def resource_snapshot(cpu_count: int, cpus: tuple[int, ...]) -> dict[str, object]:
    load_1m = float(Path("/proc/loadavg").read_text(encoding="ascii").split()[0])
    memory: dict[str, int] = {}
    for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
        key, value = line.split(":", maxsplit=1)
        if key in {"MemAvailable", "MemTotal"}:
            memory[key] = int(value.strip().split()[0])
    disk = os.statvfs(CANONICAL_ROOT)
    free_disk_kib = int(disk.f_bavail * disk.f_frsize // 1024)
    per_cpu_busy = selected_cpu_busy(cpus)
    mean_busy = sum(per_cpu_busy.values()) / len(per_cpu_busy)
    max_busy = max(per_cpu_busy.values())
    snapshot: dict[str, object] = {
        "logical_cpus": cpu_count,
        "load_1m": load_1m,
        "mem_available_kib": memory.get("MemAvailable", -1),
        "mem_total_kib": memory.get("MemTotal", -1),
        "free_disk_kib": free_disk_kib,
        "selected_cpu_busy": {str(cpu): value for cpu, value in per_cpu_busy.items()},
        "selected_cpu_mean_busy": mean_busy,
        "selected_cpu_max_busy": max_busy,
    }
    if load_1m + len(cpus) > cpu_count * MAX_LOAD_FRACTION:
        raise DirectRunError(f"insufficient CPU headroom: {snapshot}")
    if mean_busy > 0.35 or max_busy > 0.90:
        raise DirectRunError(f"selected CPUs are too busy: {snapshot}")
    if int(snapshot["mem_available_kib"]) < MIN_AVAILABLE_KIB:
        raise DirectRunError(f"insufficient available memory: {snapshot}")
    if free_disk_kib < MIN_FREE_DISK_KIB:
        raise DirectRunError(f"insufficient shared-storage free space: {snapshot}")
    return snapshot


def acquire_lock(path: Path) -> BinaryIO:
    import fcntl

    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    stream = os.fdopen(descriptor, "ab", buffering=0)
    try:
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        stream.close()
        if exc.errno in {errno.EACCES, errno.EAGAIN}:
            raise DirectRunError(f"lock already held: {path}") from exc
        raise
    return stream


def resource_lock_paths(expected_node: str, cpus: tuple[int, ...]) -> tuple[Path, ...]:
    """Return the complete parallel-v3 lock set in its canonical order."""
    if not _NODE.fullmatch(expected_node):
        raise DirectRunError(f"invalid node for resource locks: {expected_node!r}")
    if len(cpus) != 12 or len(set(cpus)) != 12 or any(cpu < 0 for cpu in cpus):
        raise DirectRunError(f"parallel-v3 requires exactly 12 unique CPUs: {cpus}")
    resource_root = CANONICAL_ROOT / ".direct_locks/resources"
    node_lock = resource_root / f"{expected_node}.v10k.lock"
    cpu_locks = tuple(
        resource_root / f"{expected_node}.cpu{cpu:03d}.lock" for cpu in cpus
    )
    paths = (node_lock, *cpu_locks)
    if len(paths) != 13 or len(set(paths)) != 13:
        raise DirectRunError(f"parallel-v3 resource-lock set is incomplete: {paths}")
    return paths


def parallel_orphan_marker_path(run_id: str) -> Path:
    if not _RUN_TOKEN.fullmatch(run_id):
        raise DirectRunError(f"invalid run ID for parallel orphan marker: {run_id!r}")
    return CANONICAL_ROOT / PARALLEL_ORPHAN_DIR_REL / f"{run_id}.json"


def unresolved_parallel_orphan_markers() -> tuple[Path, ...]:
    orphan_dir = CANONICAL_ROOT / PARALLEL_ORPHAN_DIR_REL
    if orphan_dir.is_symlink():
        raise DirectRunError(f"parallel orphan directory must not be a symlink: {orphan_dir}")
    if orphan_dir.exists() and not orphan_dir.is_dir():
        raise DirectRunError(f"parallel orphan path is not a directory: {orphan_dir}")
    orphan_dir.mkdir(parents=True, exist_ok=True)
    markers = tuple(sorted(orphan_dir.iterdir(), key=lambda path: path.name))
    if any(path.is_symlink() or not path.is_file() for path in markers):
        raise DirectRunError(f"invalid entry in parallel orphan directory: {markers}")
    return markers


def validate_transition_claim(
    args: argparse.Namespace,
    cpus: tuple[int, ...],
) -> dict[str, object]:
    if args.batch_id != BATCH_ID:
        raise DirectRunError(f"batch ID must equal {BATCH_ID}")
    if not _SHA256.fullmatch(args.transition_id):
        raise DirectRunError("transition ID must be 64 lowercase hexadecimal digits")
    if not _SHA256.fullmatch(args.transition_evidence_sha256):
        raise DirectRunError("transition evidence SHA256 is invalid")
    if not _SHA256.fullmatch(args.transition_claim_payload_sha256):
        raise DirectRunError("transition claim payload SHA256 is invalid")
    if args.transition_generation <= 0:
        raise DirectRunError("transition generation must be positive")
    if args.max_concurrent_executions not in {3, 6}:
        raise DirectRunError("maximum concurrent executions must be 3 or 6")
    expected_path = (
        CANONICAL_ROOT
        / ".direct_transition_claims/stage1_v10k"
        / f"{args.transition_id}.json"
    )
    claim_path = Path(args.transition_claim_path)
    if claim_path.is_symlink() or claim_path.resolve() != expected_path.resolve():
        raise DirectRunError(f"transition claim path differs: {claim_path} != {expected_path}")
    if not claim_path.is_file():
        raise DirectRunError(f"transition claim is absent: {claim_path}")
    if sha256_file(claim_path) != args.transition_claim_payload_sha256:
        raise DirectRunError("transition claim payload SHA256 differs")
    try:
        claim = json.loads(claim_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DirectRunError(f"transition claim is invalid: {claim_path}") from exc
    exact = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": args.transition_id,
        "transition_evidence_sha256": args.transition_evidence_sha256,
        "transition_generation": args.transition_generation,
        "batch_id": args.batch_id,
        "prefix": args.prefix,
        "interval": [args.lower, args.upper],
        "run_id": args.run_id,
        "node": args.expected_node,
        "cpu_set": list(cpus),
        "maximum_concurrent_executions": args.max_concurrent_executions,
        "execution_protocol": EXECUTION_PROTOCOL,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "automatic_retry_forbidden": True,
    }
    if not isinstance(claim, dict) or any(claim.get(key) != value for key, value in exact.items()):
        raise DirectRunError(f"transition claim identity differs: {claim}")
    return {
        **exact,
        "transition_claim_path": str(claim_path),
        "transition_claim_payload_sha256": args.transition_claim_payload_sha256,
    }


def validate_contract(
    args: argparse.Namespace,
) -> tuple[str, tuple[int, ...], dict[str, object]]:
    if args.execution_protocol != EXECUTION_PROTOCOL:
        raise DirectRunError(
            f"execution protocol must equal {EXECUTION_PROTOCOL}, "
            f"got {args.execution_protocol!r}"
        )
    if os.environ.get("DIRECT_EXECUTION_MODE") != "guarded_direct_ssh":
        raise DirectRunError("DIRECT_EXECUTION_MODE must equal guarded_direct_ssh")
    if os.environ.get("SLURM_JOB_ID"):
        raise DirectRunError("direct runner refuses a Slurm allocation")
    node = socket.gethostname().split(".", maxsplit=1)[0].lower()
    if not _NODE.fullmatch(args.expected_node) or node != args.expected_node:
        raise DirectRunError(f"node mismatch expected={args.expected_node} actual={node}")
    if (
        os.getuid() != 1004
        or subprocess.check_output(["id", "-un"], text=True).strip() != "zhengliang01"
    ):
        raise DirectRunError("scientific runner must execute as zhengliang01 uid=1004")
    if CANONICAL_ROOT.resolve() != Path.cwd().resolve():
        raise DirectRunError(f"cwd must be canonical shared root: {Path.cwd()}")
    if not _RUN_TOKEN.fullmatch(args.run_id):
        raise DirectRunError("invalid run ID")
    match = _PREFIX.fullmatch(args.prefix)
    if match is None:
        raise DirectRunError("prefix must follow all4_w10_<lower>_<upper>_recert_rN")
    if not args.lower < args.upper:
        raise DirectRunError("lower must be less than upper")
    encoded_lower = f"{round(args.lower * 10_000_000):08d}"
    encoded_upper = f"{round(args.upper * 10_000_000):08d}"
    if (match.group(1), match.group(2)) != (encoded_lower, encoded_upper):
        raise DirectRunError(
            f"prefix/interval mismatch prefix={match.groups()[:2]} "
            f"interval={(encoded_lower, encoded_upper)}"
        )
    actual_runner_hash = sha256_file(Path(__file__).resolve())
    if actual_runner_hash != args.expected_runner_sha256:
        raise DirectRunError(
            f"runner hash mismatch expected={args.expected_runner_sha256} "
            f"actual={actual_runner_hash}"
        )
    cpu_count = os.cpu_count() or 0
    cpus = parse_cpu_set(args.cpu_set, cpu_count)
    allowed_cpus = set(os.sched_getaffinity(0))
    disallowed = sorted(set(cpus) - allowed_cpus)
    if disallowed:
        raise DirectRunError(f"selected CPUs are outside the process affinity mask: {disallowed}")
    transition = validate_transition_claim(args, cpus)
    return actual_runner_hash, cpus, transition


def verify_dependency_hashes() -> dict[str, str]:
    verified: dict[str, str] = {}
    bundled_solver = Path(__file__).resolve().with_name(SOLVER_BUNDLE_NAME)
    if not bundled_solver.is_file():
        raise DirectRunError(f"missing bundled solver: {bundled_solver}")
    solver_hash = sha256_file(bundled_solver)
    if solver_hash != EXPECTED_SOLVER_SHA256:
        raise DirectRunError(
            f"bundled solver hash mismatch expected={EXPECTED_SOLVER_SHA256} actual={solver_hash}"
        )
    verified[f"bundle/{SOLVER_BUNDLE_NAME}"] = solver_hash
    emit(
        "dependency_hash_ok",
        path=str(bundled_solver),
        sha256=solver_hash,
    )

    for relative, expected in EXPECTED_HASHES.items():
        path = CANONICAL_ROOT / relative
        if not path.is_file():
            raise DirectRunError(f"missing dependency: {relative}")
        actual = sha256_file(path)
        if actual != expected:
            raise DirectRunError(
                f"dependency hash mismatch path={relative} expected={expected} actual={actual}"
            )
        verified[relative.as_posix()] = actual
        emit("dependency_hash_ok", path=relative.as_posix(), sha256=actual)
    return verified


def ensure_prefix_absent(prefix_path: Path) -> None:
    directory = prefix_path.parent
    base = prefix_path.name
    if directory.resolve() != (CANONICAL_ROOT / RESULT_DIR_REL).resolve():
        raise DirectRunError(f"result directory mismatch: {directory}")
    directory.mkdir(parents=True, exist_ok=True)
    matches = sorted(
        item.name
        for item in directory.iterdir()
        if item.name.startswith(base) or item.name.startswith(f".{base}")
    )
    if matches:
        raise DirectRunError(f"canonical prefix is not empty: {matches}")


def terminate_process_group(process: subprocess.Popen[bytes], reason: str) -> None:
    members = process_group_members(process.pid)
    if not members:
        if process.poll() is None:
            try:
                process.wait(timeout=30)
            except subprocess.TimeoutExpired:
                pass
        return
    emit("runner_terminate", reason=reason, pgid=process.pid, members=members)
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    deadline = time.monotonic() + TERMINATION_GRACE_SECONDS
    while process_group_members(process.pid) and time.monotonic() < deadline:
        time.sleep(1)
    survivors = process_group_members(process.pid)
    if survivors:
        emit("runner_kill", reason=reason, pgid=process.pid, members=survivors)
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if process.poll() is None:
        try:
            process.wait(timeout=30)
        except subprocess.TimeoutExpired:
            pass


def heartbeat(
    process: subprocess.Popen[bytes],
    run_id: str,
    wrapper_start_ticks: int,
    wrapper_argv: tuple[str, ...],
    solver_pid: int,
    solver_start_ticks: int,
    solver_argv: tuple[str, ...],
    cpus: tuple[int, ...],
    expected_locks: tuple[dict[str, object], ...],
    transition: dict[str, object],
) -> None:
    if process.poll() is not None:
        raise DirectRunError(
            f"GNU time wrapper exited before heartbeat: returncode={process.returncode}"
        )
    chain = validate_compute_chain(
        supervisor_pid=os.getpid(),
        wrapper_pid=process.pid,
        wrapper_start_ticks=wrapper_start_ticks,
        wrapper_argv=wrapper_argv,
        solver_pid=solver_pid,
        solver_start_ticks=solver_start_ticks,
        solver_argv=solver_argv,
        cpus=cpus,
        expected_locks=expected_locks,
    )
    completed = subprocess.run(
        [
            "ps",
            "-g",
            str(process.pid),
            "-o",
            "pid,ppid,pgid,sid,psr,etime,time,%cpu,%mem,rss,vsz,state,cmd",
        ],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    emit(
        "heartbeat",
        execution_protocol=EXECUTION_PROTOCOL,
        resource_lock_protocol=RESOURCE_LOCK_PROTOCOL,
        transition_id=transition["transition_id"],
        transition_evidence_sha256=transition["transition_evidence_sha256"],
        transition_generation=transition["transition_generation"],
        batch_id=transition["batch_id"],
        maximum_concurrent_executions=transition["maximum_concurrent_executions"],
        run_id=run_id,
        time_wrapper_pid=process.pid,
        time_wrapper_start_ticks=wrapper_start_ticks,
        python_solver_pid=solver_pid,
        python_solver_start_ticks=solver_start_ticks,
        compute_chain=chain,
        ps_returncode=completed.returncode,
        ps=completed.stdout.strip(),
        ps_stderr=completed.stderr.strip(),
    )


def validate_staged_result(
    json_path: Path,
    npz_path: Path,
    time_path: Path,
    lower: float,
    upper: float,
) -> dict:
    for path in (json_path, npz_path, time_path):
        if not path.is_file() or path.stat().st_size <= 0:
            raise DirectRunError(f"missing or empty staged result: {path}")
    metadata = json.loads(json_path.read_text(encoding="utf-8"))
    time_text = time_path.read_text(encoding="utf-8", errors="replace")
    if "Exit status: 0" not in time_text:
        raise DirectRunError("GNU time record does not report Exit status: 0")
    exact = {
        "status": "complete",
        "scale_id": "tamu_voltage_N10000",
        "subset": "L1+L2+L3+L4",
        "spectral_contract": SPECTRAL_CONTRACT,
        "backend": BACKEND,
        "matrix_sha256": EXPECTED_MATRIX_SHA256,
        "cache_path": CACHE_REL.as_posix(),
        "system": "power",
        "layer_count": 4,
    }
    for key, expected in exact.items():
        if metadata.get(key) != expected:
            raise DirectRunError(f"metadata mismatch {key}: {metadata.get(key)!r} != {expected!r}")
    numeric = {
        "omega": 10.0,
        "tol": 1e-9,
        "max_relative_residual_allowed": 1e-7,
    }
    for key, expected in numeric.items():
        try:
            actual = float(metadata[key])
        except (KeyError, TypeError, ValueError) as exc:
            raise DirectRunError(f"invalid metadata numeric field {key}") from exc
        if actual != expected:
            raise DirectRunError(f"metadata mismatch {key}: {actual} != {expected}")
    try:
        interval = [float(value) for value in metadata["interval"]]
    except (KeyError, TypeError, ValueError) as exc:
        raise DirectRunError("invalid metadata interval") from exc
    if interval != [lower, upper]:
        raise DirectRunError(f"metadata interval mismatch: {interval} != {[lower, upper]}")
    if metadata.get("matrix_shape") != [40000, 40000]:
        raise DirectRunError(f"matrix shape mismatch: {metadata.get('matrix_shape')!r}")
    if int(metadata.get("matrix_nnz", -1)) != 67942238:
        raise DirectRunError(f"matrix nnz mismatch: {metadata.get('matrix_nnz')!r}")
    if int(metadata.get("eps_converged_reason", 0)) <= 0:
        raise DirectRunError("SLEPc convergence reason is not positive")
    if int(metadata.get("eps_iteration_count", 0)) <= 0:
        raise DirectRunError("SLEPc iteration count is not positive")
    for key in ("setup_time_s", "solve_time_s"):
        value = float(metadata.get(key, math.nan))
        if not math.isfinite(value) or value < 0:
            raise DirectRunError(f"invalid nonnegative runtime field {key}: {value}")
    if metadata.get("validation") != {
        "performed": False,
        "reason": "not requested",
    }:
        raise DirectRunError(
            f"unexpected optional validation contract: {metadata.get('validation')!r}"
        )
    parseval_total = float(metadata.get("parseval_total_energy", math.nan))
    if not math.isfinite(parseval_total) or not math.isclose(
        parseval_total, EXPECTED_PARSEVAL_TOTAL_ENERGY, rel_tol=1e-12, abs_tol=1e-9
    ):
        raise DirectRunError(
            f"Parseval total mismatch: {parseval_total} != {EXPECTED_PARSEVAL_TOTAL_ENERGY}"
        )
    count = int(metadata.get("n_eigenpairs", -1))
    if count <= 0:
        raise DirectRunError(f"expected a non-empty P0 slice, got n={count}")
    with np.load(npz_path, allow_pickle=False) as arrays:
        required = ("eigenvalues", "modal_energy", "relative_residual")
        missing = [name for name in required if name not in arrays]
        if missing:
            raise DirectRunError(f"staged NPZ missing arrays: {missing}")
        eigenvalues = np.asarray(arrays["eigenvalues"], dtype=np.float64)
        modal_energy = np.asarray(arrays["modal_energy"], dtype=np.float64)
        residual = np.asarray(arrays["relative_residual"], dtype=np.float64)
    for name, values in {
        "eigenvalues": eigenvalues,
        "modal_energy": modal_energy,
        "relative_residual": residual,
    }.items():
        if values.shape != (count,) or not np.all(np.isfinite(values)):
            raise DirectRunError(f"invalid staged array {name}: shape={values.shape}")
    if np.any(np.diff(eigenvalues) < 0):
        raise DirectRunError("eigenvalues are not sorted")
    boundary_tolerance = 1e-8
    if (
        float(eigenvalues[0]) < lower - boundary_tolerance
        or float(eigenvalues[-1]) > upper + boundary_tolerance
    ):
        raise DirectRunError(
            f"eigenvalues outside declared interval: {eigenvalues[0]}, {eigenvalues[-1]}"
        )
    if np.any(modal_energy < -1e-12):
        raise DirectRunError("modal energy contains a negative value")
    recorded_min = float(metadata.get("eigenvalue_min", math.nan))
    recorded_max = float(metadata.get("eigenvalue_max", math.nan))
    if not math.isclose(recorded_min, float(eigenvalues[0]), rel_tol=1e-12, abs_tol=1e-14):
        raise DirectRunError(
            f"eigenvalue_min metadata mismatch: {recorded_min} != {eigenvalues[0]}"
        )
    if not math.isclose(recorded_max, float(eigenvalues[-1]), rel_tol=1e-12, abs_tol=1e-14):
        raise DirectRunError(
            f"eigenvalue_max metadata mismatch: {recorded_max} != {eigenvalues[-1]}"
        )
    if np.any(residual < 0):
        raise DirectRunError("relative residual contains a negative value")
    residual_max = float(np.max(residual))
    if residual_max > 1e-7:
        raise DirectRunError(f"actual residual gate failed: {residual_max} > 1e-7")
    recorded_residual = float(metadata.get("relative_residual_max", math.nan))
    if not math.isclose(recorded_residual, residual_max, rel_tol=1e-12, abs_tol=1e-15):
        raise DirectRunError(
            f"residual metadata mismatch: recorded={recorded_residual} actual={residual_max}"
        )
    residual_median = float(np.median(residual))
    recorded_median = float(metadata.get("relative_residual_median", math.nan))
    if not math.isclose(recorded_median, residual_median, rel_tol=1e-12, abs_tol=1e-15):
        raise DirectRunError(
            f"residual median metadata mismatch: {recorded_median} != {residual_median}"
        )
    modal_sum = float(np.sum(modal_energy, dtype=np.float64))
    recorded_modal_sum = float(metadata.get("modal_energy_sum", math.nan))
    if not math.isclose(recorded_modal_sum, modal_sum, rel_tol=1e-12, abs_tol=1e-9):
        raise DirectRunError(
            f"modal-energy sum metadata mismatch: {recorded_modal_sum} != {modal_sum}"
        )
    captured = float(metadata.get("captured_energy_fraction", math.nan))
    computed_captured = modal_sum / parseval_total
    if not math.isfinite(captured) or not 0 <= captured <= 1:
        raise DirectRunError(f"invalid captured energy fraction: {captured}")
    if not math.isclose(captured, computed_captured, rel_tol=1e-12, abs_tol=1e-15):
        raise DirectRunError(
            f"captured-energy fraction mismatch: {captured} != {computed_captured}"
        )
    return {
        "n_eigenpairs": count,
        "eigenvalue_min": float(eigenvalues[0]),
        "eigenvalue_max": float(eigenvalues[-1]),
        "relative_residual_max": residual_max,
        "captured_energy_fraction": captured,
    }


def publish_no_replace(
    staged: dict[str, Path],
    canonical_prefix: Path,
) -> tuple[dict[str, str], dict[str, str]]:
    targets = {
        "npz": canonical_prefix.with_suffix(".npz"),
        "time": Path(f"{canonical_prefix}.time.txt"),
        "json": canonical_prefix.with_suffix(".json"),
    }
    for path in targets.values():
        if path.exists():
            raise DirectRunError(f"publish target appeared during run: {path}")
    devices = {path.stat().st_dev for path in staged.values()}
    devices.add(canonical_prefix.parent.stat().st_dev)
    if len(devices) != 1:
        raise DirectRunError(f"staging and canonical outputs are not on one filesystem: {devices}")
    hashes = {name: sha256_file(path) for name, path in staged.items()}
    for path in staged.values():
        descriptor = os.open(path, os.O_RDONLY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        path.chmod(0o440)

    published: list[Path] = []
    try:
        os.link(staged["npz"], targets["npz"])
        published.append(targets["npz"])
        os.link(staged["time"], targets["time"])
        published.append(targets["time"])
        os.link(staged["json"], targets["json"])
        published.append(targets["json"])
        result_dir_fd = os.open(canonical_prefix.parent, os.O_RDONLY)
        try:
            os.fsync(result_dir_fd)
        finally:
            os.close(result_dir_fd)
    except Exception as exc:
        raise DirectRunError(
            f"non-overwriting publish failed after {[str(path) for path in published]}: {exc}"
        ) from exc

    return hashes, {name: str(path) for name, path in targets.items()}


def main() -> int:
    global _EVENT_LOG_PATH

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--execution-protocol", required=True, choices=(EXECUTION_PROTOCOL,))
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--lower", type=float, required=True)
    parser.add_argument("--upper", type=float, required=True)
    parser.add_argument("--expected-node", required=True)
    parser.add_argument("--cpu-set", required=True)
    parser.add_argument("--expected-runner-sha256", required=True)
    parser.add_argument("--batch-id", required=True)
    parser.add_argument("--transition-id", required=True)
    parser.add_argument("--transition-evidence-sha256", required=True)
    parser.add_argument("--transition-generation", type=int, required=True)
    parser.add_argument("--transition-claim-path", required=True)
    parser.add_argument("--transition-claim-payload-sha256", required=True)
    parser.add_argument("--max-concurrent-executions", type=int, required=True)
    args = parser.parse_args()

    process: subprocess.Popen[bytes] | None = None
    time_wrapper_start_ticks: int | None = None
    python_solver_pid: int | None = None
    python_solver_start_ticks: int | None = None
    solver_stdout: BinaryIO | None = None
    solver_stderr: BinaryIO | None = None
    commit_started = False
    canonical_committed = False
    completion_committed = False
    locks: list[BinaryIO] = []
    lock_paths: list[Path] = []
    inherited_lock_identities: tuple[dict[str, object], ...] = ()
    run_dir: Path | None = None
    claim_dir: Path | None = None
    canonical_prefix: Path | None = None
    orphan_marker: Path | None = None
    published_hashes: dict[str, str] | None = None
    published_targets: dict[str, str] | None = None
    exit_payload: dict[str, object] = {
        "status": "failed_before_start",
        "reason": "uninitialized",
        "run_id": args.run_id,
        "execution_protocol": args.execution_protocol,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "transition_id": args.transition_id,
        "transition_evidence_sha256": args.transition_evidence_sha256,
        "transition_generation": args.transition_generation,
        "batch_id": args.batch_id,
        "maximum_concurrent_executions": args.max_concurrent_executions,
        "finished_at": None,
    }
    signal_received: list[int] = []
    handled_signals = {signal.SIGHUP, signal.SIGINT, signal.SIGTERM}

    def remember_signal(signum: int, _frame: object) -> None:
        if not signal_received:
            signal_received.append(signum)

    def check_interrupted(context: str) -> None:
        if signal_received:
            signum = signal_received[0]
            emit("interrupt_observed", signal=signum, context=context)
            raise DirectRunError(f"interrupted by signal {signum} during {context}")

    for signum in handled_signals:
        signal.signal(signum, remember_signal)

    try:
        inherited_mask = signal.pthread_sigmask(signal.SIG_BLOCK, set())
        inherited_blocked = inherited_mask.intersection(handled_signals)
        if inherited_blocked:
            raise DirectRunError(
                "runner inherited blocked termination signals: "
                f"{sorted(int(item) for item in inherited_blocked)}"
            )

        runner_hash, cpus, transition_identity = validate_contract(args)
        canonical_cpu_set = ",".join(str(cpu) for cpu in cpus)
        check_interrupted("contract validation")
        import fcntl  # noqa: F401

        lock_paths = list(resource_lock_paths(args.expected_node, cpus))
        for lock_path in lock_paths:
            locks.append(acquire_lock(lock_path))

        legacy_orphan_block = CANONICAL_ROOT / LEGACY_ORPHAN_BLOCK_REL
        if legacy_orphan_block.exists():
            raise DirectRunError(
                f"unresolved legacy orphan block exists: {legacy_orphan_block}"
            )
        parallel_orphans = unresolved_parallel_orphan_markers()
        if parallel_orphans:
            raise DirectRunError(f"unresolved parallel orphan markers exist: {parallel_orphans}")
        orphan_marker = parallel_orphan_marker_path(args.run_id)
        inherited_lock_identities = tuple(
            {
                "fd": stream.fileno(),
                "path": str(lock_path),
                "device": int(os.fstat(stream.fileno()).st_dev),
                "inode": int(os.fstat(stream.fileno()).st_ino),
            }
            for stream, lock_path in zip(locks, lock_paths, strict=True)
        )
        if (
            len(inherited_lock_identities) != 13
            or len(
                {(int(item["device"]), int(item["inode"])) for item in inherited_lock_identities}
            )
            != 13
        ):
            raise DirectRunError(
                f"node-level and CPU lock identities are incomplete: {inherited_lock_identities}"
            )
        for item in inherited_lock_identities:
            path_status = Path(str(item["path"])).stat()
            path_identity = (int(path_status.st_dev), int(path_status.st_ino))
            recorded_identity = (int(item["device"]), int(item["inode"]))
            if path_identity != recorded_identity:
                raise DirectRunError(
                    "lock path identity changed during acquisition: "
                    f"path={item['path']} recorded={recorded_identity} actual={path_identity}"
                )
        check_interrupted("resource lock acquisition")

        fail_on_scheduler_conflict(args.expected_node)
        fail_on_v10k_process_conflict()
        initial_resources = resource_snapshot(os.cpu_count() or 0, cpus)
        check_interrupted("initial resource sampling")
        verified_hashes = verify_dependency_hashes()
        check_interrupted("dependency hashing")

        canonical_prefix = CANONICAL_ROOT / RESULT_DIR_REL / args.prefix
        ensure_prefix_absent(canonical_prefix)
        check_interrupted("canonical-prefix inspection")

        candidate_run_dir = CANONICAL_ROOT / ".direct_runs/stage1_v10k" / args.run_id
        candidate_run_dir.parent.mkdir(parents=True, exist_ok=True)
        candidate_run_dir.mkdir()
        run_dir = candidate_run_dir
        event_log = run_dir / "events.jsonl"
        event_fd = os.open(event_log, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o640)
        os.close(event_fd)
        _EVENT_LOG_PATH = event_log
        emit("durable_event_log_ready", path=str(event_log))
        if event_log.stat().st_size <= 0:
            raise DirectRunError("durable event log did not accept its first event")
        check_interrupted("run-directory creation")

        candidate_claim_dir = CANONICAL_ROOT / ".direct_claims/stage1_v10k" / args.prefix
        candidate_claim_dir.parent.mkdir(parents=True, exist_ok=True)
        candidate_claim_dir.mkdir()
        claim_dir = candidate_claim_dir
        atomic_json_no_replace(
            claim_dir / "claim.json",
            {
                "state": "CLAIMED",
                "claimed_at": utc_now(),
                "execution_protocol": EXECUTION_PROTOCOL,
                "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
                "run_id": args.run_id,
                "node": args.expected_node,
                "canonical_prefix": str(canonical_prefix),
                "lower": args.lower,
                "upper": args.upper,
                "runner_sha256": runner_hash,
                **transition_identity,
            },
        )
        check_interrupted("prefix claim")

        staging_dir = run_dir / "staging"
        staging_dir.mkdir()
        staging_prefix = staging_dir / args.prefix
        receipt = {
            "run_id": args.run_id,
            "execution_protocol": EXECUTION_PROTOCOL,
            "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
            **transition_identity,
            "node": args.expected_node,
            "uid": os.getuid(),
            "supervisor_pid": os.getpid(),
            "supervisor_start_ticks": process_start_ticks(os.getpid()),
            "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip(),
            "cpu_set": list(cpus),
            "canonical_cpu_set": canonical_cpu_set,
            "lower": args.lower,
            "upper": args.upper,
            "canonical_prefix": str(canonical_prefix),
            "staging_prefix": str(staging_prefix),
            "runner_path": str(Path(__file__).resolve()),
            "runner_sha256": runner_hash,
            "dependency_sha256": verified_hashes,
            "initial_resources": initial_resources,
            "started_at": utc_now(),
            "heartbeat_seconds": HEARTBEAT_SECONDS,
            "watchdog_seconds": WATCHDOG_SECONDS,
            "scheduler_poll_seconds": SCHEDULER_POLL_SECONDS,
            "one_v10k_per_node": True,
            "node_v10k_lock_path": str(lock_paths[0]),
            "node_v10k_lock_inherited_by_solver": True,
            "inherited_lock_fds": list(inherited_lock_identities),
        }
        atomic_json_no_replace(run_dir / "receipt.json", receipt)
        check_interrupted("receipt creation")

        fail_on_scheduler_conflict(args.expected_node)
        fail_on_v10k_process_conflict()
        final_resources = resource_snapshot(os.cpu_count() or 0, cpus)
        emit(
            "final_preflight_ok",
            execution_protocol=EXECUTION_PROTOCOL,
            resource_lock_protocol=RESOURCE_LOCK_PROTOCOL,
            node=args.expected_node,
            resources=final_resources,
        )
        check_interrupted("final preflight")

        environment = os.environ.copy()
        environment.update(
            {
                "PETSC_DIR": PETSC_DIR,
                "PETSC_ARCH": PETSC_ARCH,
                "SLEPC_DIR": SLEPC_DIR,
                "PYTHONPATH": SLEPC_PYTHON
                + (":" + environment["PYTHONPATH"] if environment.get("PYTHONPATH") else ""),
                "PATH": f"{PETSC_DIR}/{PETSC_ARCH}/bin:" + environment.get("PATH", ""),
                "LD_LIBRARY_PATH": (
                    f"{SLEPC_DIR}/{PETSC_ARCH}/lib:{PETSC_DIR}/{PETSC_ARCH}/lib:"
                    + environment.get("LD_LIBRARY_PATH", "")
                ),
                "MPICH_CC": "/usr/bin/gcc",
                "MPICH_CXX": "/usr/bin/g++",
                "MPICH_FC": "/usr/bin/gfortran",
                "OMP_NUM_THREADS": "12",
                "MKL_NUM_THREADS": "12",
                "OPENBLAS_NUM_THREADS": "12",
                "PYTHONOPTIMIZE": "0",
                "SENSINGCOMPRESS_REPO_ROOT": str(CANONICAL_ROOT),
                "LC_ALL": "C",
                "LANG": "C",
            }
        )
        time_path = Path(f"{staging_prefix}.time.txt")
        solver_command = [
            str(PYTHON_BIN),
            "-u",
            str(Path(__file__).resolve().with_name(SOLVER_BUNDLE_NAME)),
            "--registry",
            "configs/fullscale_systems_registry.csv",
            "--scale-id",
            "tamu_voltage_N10000",
            "--subset",
            "L1+L2+L3+L4",
            "--omega",
            "10",
            f"--lower={args.lower:.17g}",
            f"--upper={args.upper:.17g}",
            "--tol",
            "1e-9",
            "--max-relative-residual",
            "1e-7",
            "--out-prefix",
            str(staging_prefix.relative_to(CANONICAL_ROOT)),
        ]
        time_wrapper_command = [
            "/usr/bin/time",
            "-v",
            "-o",
            str(time_path),
            *solver_command,
        ]
        command = [
            "nice",
            "-n",
            "5",
            "taskset",
            "-c",
            canonical_cpu_set,
            *time_wrapper_command,
        ]
        stdout_fd = os.open(
            run_dir / "solver.stdout.log",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o640,
        )
        solver_stdout = os.fdopen(stdout_fd, "wb", buffering=0)
        stderr_fd = os.open(
            run_dir / "solver.stderr.log",
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o640,
        )
        solver_stderr = os.fdopen(stderr_fd, "wb", buffering=0)
        emit(
            "runner_command",
            execution_protocol=EXECUTION_PROTOCOL,
            resource_lock_protocol=RESOURCE_LOCK_PROTOCOL,
            command=command,
            force_present="--force" in command,
        )

        check_interrupted("immediately before solver spawn")
        process = subprocess.Popen(
            command,
            cwd=CANONICAL_ROOT,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=solver_stdout,
            stderr=solver_stderr,
            start_new_session=True,
            pass_fds=tuple(stream.fileno() for stream in locks),
        )
        for _ in range(100):
            try:
                time_wrapper_start_ticks = process_start_ticks(process.pid)
                break
            except OSError:
                if process.poll() is not None:
                    break
                time.sleep(0.05)
        if time_wrapper_start_ticks is None:
            raise DirectRunError("could not establish GNU time wrapper PID identity")
        solver_argv = tuple(solver_command)
        wrapper_argv = tuple(time_wrapper_command)
        python_solver_pid, python_solver_start_ticks = discover_python_solver(
            process,
            solver_argv,
        )
        compute_chain = validate_compute_chain(
            supervisor_pid=os.getpid(),
            wrapper_pid=process.pid,
            wrapper_start_ticks=time_wrapper_start_ticks,
            wrapper_argv=wrapper_argv,
            solver_pid=python_solver_pid,
            solver_start_ticks=python_solver_start_ticks,
            solver_argv=solver_argv,
            cpus=cpus,
            expected_locks=inherited_lock_identities,
        )

        receipt_update = {
            "run_id": args.run_id,
            "execution_protocol": EXECUTION_PROTOCOL,
            "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
            **transition_identity,
            "node": args.expected_node,
            "node_v10k_lock_path": str(lock_paths[0]),
            "time_wrapper_pid": process.pid,
            "time_wrapper_start_ticks": time_wrapper_start_ticks,
            "time_wrapper_argv": list(wrapper_argv),
            "python_solver_pid": python_solver_pid,
            "python_solver_start_ticks": python_solver_start_ticks,
            "python_solver_argv": list(solver_argv),
            "computation_pgid": process.pid,
            "computation_sid": process.pid,
            "inherited_lock_fds": list(inherited_lock_identities),
            "initial_compute_chain": compute_chain,
            "command": command,
            "spawned_at": utc_now(),
            "stdout_path": str(run_dir / "solver.stdout.log"),
            "stderr_path": str(run_dir / "solver.stderr.log"),
        }
        atomic_json_no_replace(run_dir / "runner.json", receipt_update)
        emit("runner_started", **receipt_update)
        check_interrupted("immediately after solver spawn")

        started = time.monotonic()
        next_scheduler = started
        next_heartbeat = started + HEARTBEAT_SECONDS
        stop_reason: str | None = None
        forced_status: int | None = None
        while process.poll() is None:
            now = time.monotonic()
            if signal_received:
                stop_reason = f"signal_{signal_received[0]}"
                forced_status = 128 + signal_received[0]
                break
            if now - started >= WATCHDOG_SECONDS:
                stop_reason = "watchdog_timeout"
                forced_status = 124
                break
            if now >= next_scheduler:
                try:
                    conflict = scheduler_snapshot(args.expected_node)
                    v10k_conflict = cluster_v10k_scheduler_snapshot()
                except Exception as exc:
                    stop_reason = f"scheduler_query_failed:{exc}"
                    forced_status = 91
                    break
                if conflict:
                    stop_reason = f"scheduler_conflict:{conflict}"
                    forced_status = 90
                    break
                if v10k_conflict:
                    stop_reason = f"cluster_v10k_scheduler_conflict:{v10k_conflict}"
                    forced_status = 92
                    break
                next_scheduler = now + SCHEDULER_POLL_SECONDS
            if now >= next_heartbeat:
                if (
                    time_wrapper_start_ticks is None
                    or python_solver_pid is None
                    or python_solver_start_ticks is None
                ):
                    raise DirectRunError("compute-chain identity is incomplete")
                heartbeat(
                    process,
                    args.run_id,
                    time_wrapper_start_ticks,
                    wrapper_argv,
                    python_solver_pid,
                    python_solver_start_ticks,
                    solver_argv,
                    cpus,
                    inherited_lock_identities,
                    transition_identity,
                )
                next_heartbeat = now + HEARTBEAT_SECONDS
            time.sleep(2)

        if signal_received and stop_reason is None:
            stop_reason = f"signal_{signal_received[0]}"
            forced_status = 128 + signal_received[0]

        if stop_reason is not None:
            terminate_process_group(process, stop_reason)
            process.wait(timeout=30)
            exit_payload.update(
                status="terminated",
                reason=stop_reason,
                exit_code=forced_status,
                solver_returncode=process.returncode,
            )
            return int(forced_status or 1)

        returncode = process.wait()
        residual_group = process_group_members(process.pid)
        if residual_group:
            terminate_process_group(process, "time_wrapper_exited_with_live_group")
            survivors = process_group_members(process.pid)
            if survivors:
                raise DirectRunError(f"computation group survived time-wrapper exit: {survivors}")
            raise DirectRunError(
                "GNU time wrapper exited while computation-group members were still live: "
                f"{residual_group}"
            )
        check_interrupted("solver completion")
        if returncode != 0:
            exit_payload.update(
                status="solver_failed",
                reason=f"solver_returncode_{returncode}",
                exit_code=returncode,
                solver_returncode=returncode,
            )
            return returncode if 0 < returncode < 256 else 1

        for stream in (solver_stdout, solver_stderr):
            stream.flush()
            os.fsync(stream.fileno())

        staged = {
            "json": staging_prefix.with_suffix(".json"),
            "npz": staging_prefix.with_suffix(".npz"),
            "time": time_path,
        }
        check_interrupted("before staged-result validation")
        validation = validate_staged_result(
            staged["json"], staged["npz"], staged["time"], args.lower, args.upper
        )
        check_interrupted("after staged-result validation")

        previous_mask = signal.pthread_sigmask(signal.SIG_BLOCK, handled_signals)
        try:
            check_interrupted("before publication commit")
            pending = signal.sigpending().intersection(handled_signals)
            if pending:
                raise DirectRunError(
                    "pending signal(s) before publication commit: "
                    f"{sorted(int(item) for item in pending)}"
                )
            commit_started = True
            published_hashes, published_targets = publish_no_replace(
                staged,
                canonical_prefix,
            )
            canonical_committed = True
            emit(
                "canonical_publish_committed",
                canonical=published_targets,
                sha256=published_hashes,
            )
            atomic_json_no_replace(
                run_dir / "published.json",
                {
                    "published_at": utc_now(),
                    "execution_protocol": EXECUTION_PROTOCOL,
                    "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
                    "canonical": published_targets,
                    "sha256": published_hashes,
                    "json_published_last": True,
                },
            )
            atomic_json_no_replace(
                claim_dir / "complete.json",
                {
                    "state": "COMPLETED",
                    "execution_protocol": EXECUTION_PROTOCOL,
                    "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
                    "completed_at": utc_now(),
                    "run_id": args.run_id,
                    "node": args.expected_node,
                    "canonical_prefix": str(canonical_prefix),
                    "validation": validation,
                    "sha256": published_hashes,
                },
            )
            completion_committed = True
            exit_payload.update(
                status="complete",
                reason="success",
                exit_code=0,
                solver_returncode=0,
                validation=validation,
                sha256=published_hashes,
            )
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous_mask)

        if signal_received:
            exit_payload["signal_received_after_commit"] = signal_received[0]
            emit(
                "signal_deferred_until_after_publication",
                signal=signal_received[0],
            )
        emit("publish_complete", canonical_prefix=str(canonical_prefix), **validation)
        return 0
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        if completion_committed:
            exit_payload.update(
                status="complete",
                reason="success_with_post_commit_supervisor_error",
                exit_code=0,
                post_commit_error=error,
            )
            emit("post_commit_supervisor_error", error_type=type(exc).__name__, error=str(exc))
            return 0
        if canonical_committed:
            exit_payload.update(
                status="canonical_complete_audit_incomplete",
                reason=error,
                exit_code=2,
                canonical=published_targets,
                sha256=published_hashes,
            )
            emit(
                "canonical_complete_audit_incomplete",
                error_type=type(exc).__name__,
                error=str(exc),
            )
            return 2
        failure_status = "failed_during_publication_commit" if commit_started else "failed"
        exit_payload.update(
            status=failure_status,
            reason=error,
            exit_code=1,
        )
        emit("direct_run_error", error_type=type(exc).__name__, error=str(exc))
        return 1
    finally:
        if process is not None and process_group_members(process.pid):
            try:
                terminate_process_group(process, "supervisor_finally")
            except Exception as exc:
                emit("cleanup_terminate_error", error_type=type(exc).__name__, error=str(exc))
        if process is not None and process.poll() is None:
            try:
                process.wait(timeout=30)
            except Exception as exc:
                emit("cleanup_wait_error", error_type=type(exc).__name__, error=str(exc))

        orphan_marker_written = False
        while process is not None and process_group_members(process.pid):
            surviving_members = process_group_members(process.pid)
            exit_payload.update(
                status="orphaned_solver_blocking",
                reason="computation process group survived termination attempts",
                exit_code=93,
                time_wrapper_pid=process.pid,
                time_wrapper_start_ticks=time_wrapper_start_ticks,
                python_solver_pid=python_solver_pid,
                python_solver_start_ticks=python_solver_start_ticks,
                surviving_group_members=surviving_members,
            )
            if not orphan_marker_written:
                orphan_payload = {
                    "state": "BLOCKED_BY_ORPHANED_SOLVER",
                    "recorded_at": utc_now(),
                    "run_id": args.run_id,
                    "node": args.expected_node,
                    "execution_protocol": EXECUTION_PROTOCOL,
                    "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
                    "node_v10k_lock_path": str(lock_paths[0]),
                    "orphan_marker": str(orphan_marker),
                    "time_wrapper_pid": process.pid,
                    "time_wrapper_start_ticks": time_wrapper_start_ticks,
                    "python_solver_pid": python_solver_pid,
                    "python_solver_start_ticks": python_solver_start_ticks,
                    "surviving_group_members": surviving_members,
                    "canonical_prefix": (
                        str(canonical_prefix) if canonical_prefix is not None else None
                    ),
                }
                try:
                    if orphan_marker is not None and orphan_marker.exists():
                        orphan_marker_written = True
                    else:
                        atomic_json_no_replace(
                            parallel_orphan_marker_path(args.run_id),
                            orphan_payload,
                        )
                        orphan_marker_written = True
                except Exception as exc:
                    emit(
                        "orphan_marker_error",
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
            emit(
                "orphaned_solver_wait",
                pgid=process.pid,
                members=surviving_members,
            )
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            if process.poll() is None:
                try:
                    process.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
            time.sleep(1)

        log_hashes: dict[str, str] = {}
        for label, stream in (
            ("solver_stdout", solver_stdout),
            ("solver_stderr", solver_stderr),
        ):
            if stream is None or stream.closed:
                continue
            try:
                stream.flush()
                os.fsync(stream.fileno())
            except Exception as exc:
                emit(
                    "cleanup_log_fsync_error",
                    stream=label,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
            try:
                stream.close()
            except Exception as exc:
                emit(
                    "cleanup_log_close_error",
                    stream=label,
                    error_type=type(exc).__name__,
                    error=str(exc),
                )
            if run_dir is not None:
                log_path = run_dir / (
                    "solver.stdout.log" if label == "solver_stdout" else "solver.stderr.log"
                )
                try:
                    log_path.chmod(0o440)
                    log_hashes[label] = sha256_file(log_path)
                except OSError:
                    pass

        if log_hashes:
            exit_payload["log_sha256"] = log_hashes
        exit_payload["finished_at"] = utc_now()
        if run_dir is not None:
            try:
                atomic_json_no_replace(run_dir / "exit.json", exit_payload)
            except Exception as exc:
                emit("exit_record_error", error_type=type(exc).__name__, error=str(exc))

        for stream in reversed(locks):
            try:
                stream.close()
            except Exception as exc:
                emit(
                    "lock_release_error",
                    error_type=type(exc).__name__,
                    error=str(exc),
                )

        emit("direct_run_end", **exit_payload)
        if _EVENT_LOG_PATH is not None:
            try:
                _EVENT_LOG_PATH.chmod(0o440)
            except OSError:
                pass
        _EVENT_LOG_PATH = None


if __name__ == "__main__":
    sys.exit(main())
