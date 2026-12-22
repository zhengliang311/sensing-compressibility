"""Fail-closed direct dispatcher for the fixed Stage 1 V10k P0 slice.

One persistent Paramiko connection is kept through GPU2 to the HPC login. The
default mode performs every preflight but does not start science; --launch is
the sole launch switch. Passwords are read only from environment variables.
"""

from __future__ import annotations

import argparse
import ast
import base64
import hashlib
import json
import posixpath
import re
import secrets
import shlex
import stat
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import paramiko
from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    connect_client,
    env_secret,
)

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
EXPECTED_PARAMIKO_VERSION = "4.0.0"
RUNNER_REL = Path("scripts/revision/stage1_v10k_direct_runner.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")

GATEWAY = ("tf290q6n.zjz-service.cn", 23035, "erzhu419", "GPU2_PASSWORD")
HPC = ("202.197.46.16", 22, "zhengliang01", "HPC_PASSWORD")
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
PETSC_DIR = "/cm/shared/apps/petsc-3.14.0"
PETSC_ARCH = "test"
SLEPC_DIR = "/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2"
SLEPC_PYTHON = "/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current"

ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
CPU_NODES = ALL_NODES
PREFIX = "all4_w10_10437500_10468750_recert_r2"
RECOVERY_OF_PREFIX = "all4_w10_10437500_10468750_recert_r1"
RECOVERY_OF_RUN_ID = "p0_10437500_10468750_20260831T215742Z_6983d277"
SELECTION_POLICY = "node001_node007_live_resource_rank_user_authorized_20260901"
LOWER, UPPER = 1.04375, 1.046875
CPU_COUNT = 12
HEARTBEAT_SECONDS = 300
HEARTBEAT_DEADLINE_SECONDS = 900
WATCHDOG_SECONDS = 82800
EXPECTED_UID = 1004
EXPECTED_CACHE_BYTES = 2_231_800_531
MIN_AVAILABLE_KIB = 100_663_296
MIN_FREE_DISK_KIB = 10_485_760
MAX_LOAD_FRACTION = 0.80
MAX_MEAN_BUSY = 0.35
MAX_CORE_BUSY = 0.90
LATE_CPU_SELECTION_ATTEMPTS = 3

RESULT_DIR = posixpath.join(
    REMOTE_ROOT,
    "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2",
)
GLOBAL_LOCK = posixpath.join(REMOTE_ROOT, ".direct_locks/stage1_v10k.lock")
ORPHAN_BLOCK = posixpath.join(REMOTE_ROOT, ".direct_locks/stage1_v10k_orphan_block.json")
V10K_PATTERN = re.compile(r"(?:slepc|v10k|s1.*slice|stage1.*slice)", re.IGNORECASE)


class SafetyError(RuntimeError):
    """A fail-closed preflight or identity check failed."""


class TransientCpuBusyError(SafetyError):
    """A typed, pre-intent CPU-busy sample that may trigger bounded reselection."""

    def __init__(self, reason: str, payload: dict[str, Any]) -> None:
        super().__init__(f"{reason}: {payload}")
        self.reason = reason
        self.payload = payload


class UnknownActiveError(SafetyError):
    """A launch intent exists but the remote launch outcome is ambiguous."""


@dataclass(frozen=True)
class Result:
    stdout: str
    stderr: str
    returncode: int

    def require(self, context: str) -> Result:
        if self.returncode:
            raise SafetyError(
                f"{context} failed rc={self.returncode}; "
                f"stdout={self.stdout[-4000:]!r}; stderr={self.stderr[-4000:]!r}"
            )
        return self


@dataclass(frozen=True)
class Member:
    name: str
    data: bytes
    sha256: str


@dataclass(frozen=True)
class Bundle:
    members: tuple[Member, ...]
    manifest_sha256: str
    runner_sha256: str
    solver_sha256: str


def now() -> str:
    return time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())


def emit(event: str, **fields: object) -> None:
    print(
        json.dumps({"event": event, "timestamp_utc": now(), **fields}, sort_keys=True),
        flush=True,
    )


def json_output(text: str, context: str) -> dict[str, Any]:
    for line in reversed(text.splitlines()):
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise SafetyError(f"{context} returned no JSON object: {text[-4000:]!r}")


def channel_text(value: bytes | str, context: str) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    raise SafetyError(f"{context} returned unexpected stream type: {type(value).__name__}")


def python_command(
    source: str,
    *arguments: str,
    environment: dict[str, str] | None = None,
) -> str:
    payload = base64.b64encode(source.encode())
    driver = (
        "import base64;"
        f"exec(compile(base64.b64decode({payload!r}),"
        "'<stage1-direct-preflight>','exec'))"
    )
    words: list[str] = []
    if environment:
        words.append("env")
        words.extend(f"{key}={value}" for key, value in sorted(environment.items()))
    words.extend((REMOTE_PYTHON, "-c", driver, *arguments))
    return shlex.join(words)


class Session:
    """Persistent GPU2 -> login transport; compute commands use sudo ssh/runuser."""

    def __init__(self) -> None:
        gateway_host, gateway_port, gateway_user, gateway_env = GATEWAY
        hpc_host, hpc_port, hpc_user, hpc_env = HPC
        self.gateway = connect_client(
            gateway_host,
            gateway_port,
            gateway_user,
            env_secret(gateway_env),
        )
        self.hpc: paramiko.SSHClient | None = None
        try:
            transport = self.gateway.get_transport()
            if transport is None or not transport.is_active():
                raise SafetyError("GPU2 transport is inactive")
            transport.set_keepalive(30)
            tunnel = transport.open_channel("direct-tcpip", (hpc_host, hpc_port), ("127.0.0.1", 0))
            self.hpc = connect_client(
                hpc_host,
                hpc_port,
                hpc_user,
                env_secret(hpc_env),
                sock=tunnel,
            )
            transport = self.hpc.get_transport()
            if transport is None or not transport.is_active():
                raise SafetyError("HPC transport is inactive")
            transport.set_keepalive(30)
        except Exception:
            if self.hpc is not None:
                self.hpc.close()
            self.gateway.close()
            raise

    def __enter__(self) -> Session:
        return self

    def __exit__(self, *_args: object) -> None:
        if self.hpc is not None:
            self.hpc.close()
        self.gateway.close()

    @staticmethod
    def wrap_node(node: str, command: str) -> str:
        if node not in ALL_NODES:
            raise SafetyError(f"unapproved node: {node}")
        as_user = "runuser -u " + shlex.quote(HPC[2]) + " -- bash -lc " + shlex.quote(command)
        return "sudo -n /usr/bin/ssh " + shlex.quote(node) + " " + shlex.quote(as_user)

    def _run(self, command: str, timeout: int) -> Result:
        if self.hpc is None:
            raise SafetyError("HPC connection is closed")
        stdin, stdout, stderr = self.hpc.exec_command(command, timeout=timeout)
        stdin.close()
        out = channel_text(stdout.read(), "SSH stdout")
        err = channel_text(stderr.read(), "SSH stderr")
        return Result(out, err, stdout.channel.recv_exit_status())

    def login(self, command: str, timeout: int = 120) -> Result:
        return self._run(command, timeout)

    def node(self, node: str, command: str, timeout: int = 120) -> Result:
        return self._run(self.wrap_node(node, command), timeout)

    def start_node(
        self, node: str, command: str, timeout: int = 120
    ) -> tuple[paramiko.ChannelFile, paramiko.ChannelFile]:
        if self.hpc is None:
            raise SafetyError("HPC connection is closed")
        stdin, stdout, stderr = self.hpc.exec_command(
            self.wrap_node(node, command), timeout=timeout
        )
        stdin.close()
        return stdout, stderr

    def sftp(self) -> paramiko.SFTPClient:
        if self.hpc is None:
            raise SafetyError("HPC connection is closed")
        return self.hpc.open_sftp()


NODE_AUDIT = r"""
import json, os, pwd, socket, sys, time
from pathlib import Path
root = Path(sys.argv[1])
allowed = sorted(os.sched_getaffinity(0))
def counters(wanted):
    wanted, result = set(wanted), {}
    for line in Path("/proc/stat").read_text().splitlines():
        fields = line.split()
        if fields and fields[0].startswith("cpu") and fields[0][3:].isdigit():
            cpu = int(fields[0][3:])
            if cpu in wanted:
                values = [int(value) for value in fields[1:]]
                result[cpu] = (sum(values), values[3] + (values[4] if len(values) > 4 else 0))
    if set(result) != wanted:
        raise RuntimeError("missing CPU counters")
    return result
first = counters(allowed)
time.sleep(1.25)
second = counters(allowed)
busy = {}
for cpu in allowed:
    total = second[cpu][0] - first[cpu][0]
    idle = second[cpu][1] - first[cpu][1]
    if total <= 0:
        raise RuntimeError("bad CPU counter delta")
    busy[cpu] = max(0.0, min(1.0, 1.0 - idle / total))
groups = {}
for cpu in allowed:
    topology = Path("/sys/devices/system/cpu") / ("cpu%d" % cpu) / "topology"
    try:
        physical = (
            int((topology / "physical_package_id").read_text()),
            int((topology / "core_id").read_text()),
        )
    except (OSError, ValueError):
        physical = (0, cpu)
    groups.setdefault(physical, []).append(cpu)
ranked = []
for physical, siblings in groups.items():
    logical = min(siblings, key=lambda value: (busy[value], value))
    values = [busy[value] for value in siblings]
    ranked.append({
        "package": physical[0], "core": physical[1], "siblings": sorted(siblings),
        "logical_cpu": logical, "logical_busy": busy[logical],
        "core_mean_busy": sum(values) / len(values), "core_max_busy": max(values),
    })
ranked.sort(key=lambda item: (
    item["core_max_busy"], item["core_mean_busy"],
    item["logical_busy"], item["logical_cpu"],
))
selected = ranked[:12]
memory = {}
for line in Path("/proc/meminfo").read_text().splitlines():
    key, value = line.split(":", 1)
    if key in ("MemAvailable", "MemTotal"):
        memory[key] = int(value.strip().split()[0])
disk = os.statvfs(root)
cache = root / "data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl"
print(json.dumps({
    "hostname": socket.gethostname().split(".", 1)[0].lower(),
    "uid": os.getuid(), "user": pwd.getpwuid(os.getuid()).pw_name,
    "logical_cpus": os.cpu_count(), "allowed_cpu_count": len(allowed),
    "physical_core_count": len(groups),
    "load_1m": float(Path("/proc/loadavg").read_text().split()[0]),
    "mem_available_kib": memory.get("MemAvailable", -1),
    "mem_total_kib": memory.get("MemTotal", -1),
    "free_disk_kib": int(disk.f_bavail * disk.f_frsize // 1024),
    "root_realpath": str(root.resolve()),
    "python_is_file": Path(sys.executable).is_file(),
    "cache_bytes": cache.stat().st_size if cache.is_file() else -1,
    "selected_cpus": [item["logical_cpu"] for item in selected],
    "selected_physical_cores": selected,
}, sort_keys=True))
"""


SELECTED_CPU_AUDIT = r"""
import json, os, sys, time
from pathlib import Path
cpus = [int(value) for value in sys.argv[1].split(",")]
allowed = set(os.sched_getaffinity(0))
if not set(cpus).issubset(allowed):
    raise RuntimeError("CPU outside affinity")
groups = {}
for cpu in cpus:
    topology = Path("/sys/devices/system/cpu") / ("cpu%d" % cpu) / "topology"
    physical = (
        int((topology / "physical_package_id").read_text()),
        int((topology / "core_id").read_text()),
    )
    siblings = set()
    for item in (topology / "thread_siblings_list").read_text().strip().split(","):
        if "-" in item:
            start, end = map(int, item.split("-", 1))
            siblings.update(range(start, end + 1))
        else:
            siblings.add(int(item))
    groups[physical] = sorted(siblings.intersection(allowed))
if len(groups) != len(cpus):
    raise RuntimeError("CPUs are not physically distinct")
sample = sorted(set().union(*map(set, groups.values())))
def counters(wanted):
    result = {}
    for line in Path("/proc/stat").read_text().splitlines():
        fields = line.split()
        if fields and fields[0].startswith("cpu") and fields[0][3:].isdigit():
            cpu = int(fields[0][3:])
            if cpu in wanted:
                values = [int(value) for value in fields[1:]]
                result[cpu] = (sum(values), values[3] + (values[4] if len(values) > 4 else 0))
    return result
first = counters(set(sample))
time.sleep(1.25)
second = counters(set(sample))
busy = {}
for cpu in sample:
    total = second[cpu][0] - first[cpu][0]
    idle = second[cpu][1] - first[cpu][1]
    if total <= 0:
        raise RuntimeError("bad CPU delta")
    busy[cpu] = max(0.0, min(1.0, 1.0 - idle / total))
core_max = [max(busy[cpu] for cpu in siblings) for siblings in groups.values()]
print(json.dumps({
    "selected_cpus": cpus,
    "logical_mean_busy": sum(busy[cpu] for cpu in cpus) / len(cpus),
    "logical_max_busy": max(busy[cpu] for cpu in cpus),
    "physical_core_mean_of_max": sum(core_max) / len(core_max),
    "physical_core_max_of_max": max(core_max),
    "load_1m": float(Path("/proc/loadavg").read_text().split()[0]),
    "logical_cpus": os.cpu_count(),
}, sort_keys=True))
"""


PREFIX_AUDIT = r"""
import json, sys
from pathlib import Path
root, result_dir = Path(sys.argv[1]), Path(sys.argv[2])
prefix, run_id = sys.argv[3], sys.argv[4]
matches = []
if result_dir.is_dir():
    matches = sorted(item.name for item in result_dir.iterdir()
                     if item.name.startswith(prefix) or item.name.startswith("." + prefix))
print(json.dumps({
    "root_realpath": str(root.resolve()), "canonical_matches": matches,
    "claim_exists": (root / ".direct_claims/stage1_v10k" / prefix).exists(),
    "run_dir_exists": (root / ".direct_runs/stage1_v10k" / run_id).exists(),
    "dispatch_dir_exists": (root / ".direct_dispatches/stage1_v10k" / run_id).exists(),
    "launch_intent_exists": (
        root / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
    ).exists(),
    "orphan_block_exists": (
        root / ".direct_locks/stage1_v10k_orphan_block.json"
    ).exists(),
}, sort_keys=True))
"""


LAUNCH_INTENT = r"""
import base64, json, os, sys
from pathlib import Path
path = Path(sys.argv[1])
payload = base64.b64decode(sys.argv[2])
path.parent.mkdir(parents=True, exist_ok=True)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o440)
try:
    os.write(fd, payload)
    os.fsync(fd)
finally:
    os.close(fd)
directory_fd = os.open(path.parent, os.O_RDONLY)
try:
    os.fsync(directory_fd)
finally:
    os.close(directory_fd)
print(json.dumps({
    "created": True, "path": str(path),
    "payload": json.loads(payload.decode("utf-8")),
}, sort_keys=True))
"""


LAUNCH_RECONCILE = r"""
import json, sys
from pathlib import Path
root, prefix, run_id = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None
processes = []
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit():
        continue
    try:
        command = (entry / "cmdline").read_bytes().replace(b"\0", b" ").decode(
            "utf-8", "replace"
        )
    except OSError:
        continue
    if run_id in command and (
        "stage1_v10k_direct_runner.py" in command
        or "stage1_slepc_spectrum_slice.py" in command
    ):
        processes.append({"pid": int(entry.name), "command": command})
run_dir = root / ".direct_runs/stage1_v10k" / run_id
dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
claim_dir = root / ".direct_claims/stage1_v10k" / prefix
intent = root / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
print(json.dumps({
    "state": "UNKNOWN_ACTIVE",
    "run_id": run_id,
    "prefix": prefix,
    "intent": read_json(intent),
    "intent_exists": intent.exists(),
    "dispatch_dir_exists": dispatch_dir.exists(),
    "run_dir_exists": run_dir.exists(),
    "claim_dir_exists": claim_dir.exists(),
    "receipt": read_json(run_dir / "receipt.json"),
    "runner": read_json(run_dir / "runner.json"),
    "exit": read_json(run_dir / "exit.json"),
    "matching_processes": processes,
}, sort_keys=True))
"""


LAUNCH_SCRIPT_AUDIT = r"""
import base64, hashlib, json, subprocess, sys
payload = base64.b64decode(sys.argv[1], validate=True)
expected = sys.argv[2]
actual = hashlib.sha256(payload).hexdigest()
syntax = subprocess.run(
    ["/bin/bash", "-n"], input=payload, stdout=subprocess.PIPE,
    stderr=subprocess.PIPE, check=False,
)
result = {
    "sha256": actual, "expected_sha256": expected,
    "syntax_returncode": int(syntax.returncode),
    "syntax_stdout": syntax.stdout.decode("utf-8", "replace"),
    "syntax_stderr": syntax.stderr.decode("utf-8", "replace"),
}
print(json.dumps(result, sort_keys=True))
if actual != expected or syntax.returncode != 0:
    raise SystemExit(65)
"""


LOCK_TEST = r"""
import fcntl, json, os, sys, time
path, mode, token = sys.argv[1:4]
if mode == "hold":
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL, 0o600)
    os.write(fd, (token + "\n").encode())
    os.fsync(fd)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    info = os.fstat(fd)
    print(json.dumps({
        "state": "held", "token": token, "inode": info.st_ino, "size": info.st_size,
    }, sort_keys=True), flush=True)
    time.sleep(12)
    print(json.dumps({"state": "released", "token": token}), flush=True)
    os.close(fd)
else:
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
    info = os.fstat(fd)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        acquired = False
    else:
        acquired = True
    print(json.dumps({
        "state": mode, "token": token, "acquired": acquired,
        "inode": info.st_ino, "size": info.st_size,
    }, sort_keys=True), flush=True)
    os.close(fd)
    if mode == "contend" and acquired:
        raise SystemExit(42)
    if mode == "available" and not acquired:
        raise SystemExit(43)
"""


GLOBAL_LOCK_AUDIT = r"""
import fcntl, json, os, sys
path, expected_word = sys.argv[1:3]
expected = expected_word == "available"
os.makedirs(os.path.dirname(path), exist_ok=True)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    available = False
else:
    available = True
print(json.dumps({"available": available, "expected": expected}, sort_keys=True))
os.close(fd)
if available != expected:
    raise SystemExit(44)
"""


REMOTE_AST_AUDIT = r"""
import ast, hashlib, json, sys
from pathlib import Path
runner, solver = Path(sys.argv[1]), Path(sys.argv[2])
expected_runner, expected_solver = sys.argv[3:5]
trees, payload = {}, {}
for label, path, expected in (
    ("runner", runner, expected_runner), ("solver", solver, expected_solver)
):
    data = path.read_bytes()
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        raise RuntimeError(label + " hash mismatch")
    trees[label] = ast.parse(data, filename=str(path))
    payload[label + "_sha256"] = actual
    payload[label + "_ast_nodes"] = sum(1 for _ in ast.walk(trees[label]))
declared = None
for node in trees["runner"].body:
    if isinstance(node, ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Name) and target.id == "EXPECTED_SOLVER_SHA256":
                declared = ast.literal_eval(node.value)
if declared != expected_solver:
    raise RuntimeError("runner solver-hash declaration differs")
payload["runner_declared_solver_sha256"] = declared
print(json.dumps(payload, sort_keys=True))
"""


SLEPC_PREFLIGHT = r"""
import importlib.util, json, sys
import numpy as np
import scipy.sparse as sp
solver_path = sys.argv[1]
spec = importlib.util.spec_from_file_location("stage1_bundle_solver_preflight", solver_path)
if spec is None or spec.loader is None:
    raise RuntimeError("cannot load bundled solver")
solver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(solver)
matrix = sp.diags(np.arange(1.0, 7.0), offsets=0, format="csr")
(
    values, _vectors, errors, setup_time, solve_time, reason, iterations
) = solver.solve_interval(matrix, 1.5, 4.5, 1.0e-9)
expected = np.asarray([2.0, 3.0, 4.0])
payload = {
    "contract": "HEP/KRYLOVSCHUR/ALL/interval/SINVERT/PREONLY/CHOLESKY",
    "interval": [1.5, 4.5],
    "nconv": int(values.size),
    "values": values.tolist(),
    "relative_errors": errors.tolist(),
    "reason": int(reason),
    "iterations": int(iterations),
    "setup_time_s": float(setup_time),
    "solve_time_s": float(solve_time),
}
print(json.dumps(payload, sort_keys=True))
if values.shape != expected.shape or not np.allclose(values, expected, rtol=0., atol=1.e-7):
    raise SystemExit(51)
if errors.shape != expected.shape or not np.all(np.isfinite(errors)):
    raise SystemExit(52)
if float(np.max(errors)) > 1.e-8 or int(reason) <= 0:
    raise SystemExit(53)
"""


LIVE_PROBE = r"""
import json, os, sys
from pathlib import Path
root, run_id, supervisor_pid = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
run_dir = root / ".direct_runs/stage1_v10k" / run_id

def read_json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None

def proc_stat(pid):
    raw = Path("/proc/%d/stat" % pid).read_text()
    closing = raw.rfind(")")
    if closing < 0:
        raise ValueError("invalid stat")
    fields = raw[closing + 2:].split()
    return {
        "ppid": int(fields[1]), "pgid": int(fields[2]), "sid": int(fields[3]),
        "start_ticks": int(fields[19]),
    }

def lock_fds(pid, expected):
    observed = []
    for item in expected:
        fd = int(item["fd"])
        try:
            status = os.stat("/proc/%d/fd/%d" % (pid, fd))
            actual = [int(status.st_dev), int(status.st_ino)]
            present = True
        except OSError:
            actual, present = None, False
        try:
            path_status = os.stat(str(item["path"]))
            path_actual = [int(path_status.st_dev), int(path_status.st_ino)]
            path_present = True
        except OSError:
            path_actual, path_present = None, False
        wanted = [int(item["device"]), int(item["inode"])]
        observed.append({
            "fd": fd, "path": item["path"], "expected": wanted,
            "actual": actual, "present": present, "matches": actual == wanted,
            "path_actual": path_actual, "path_present": path_present,
            "path_matches": path_actual == wanted,
        })
    return observed

def process(pid, expected_locks):
    try:
        fields = proc_stat(pid)
        command = Path("/proc/%d/cmdline" % pid).read_bytes()
        fields.update({
            "alive": True, "pid": pid,
            "affinity": sorted(os.sched_getaffinity(pid)),
            "argv": [
                value.decode("utf-8", "surrogateescape")
                for value in command.split(b"\0") if value
            ],
            "lock_fds": lock_fds(pid, expected_locks),
        })
        return fields
    except (OSError, ValueError):
        return {"alive": False, "pid": pid}

def group_members(pgid, expected_locks):
    result = []
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        item = process(int(entry.name), expected_locks)
        if item.get("alive") and int(item.get("pgid", -1)) == pgid:
            result.append(item)
    return sorted(result, key=lambda item: int(item["pid"]))

receipt = read_json(run_dir / "receipt.json")
runner = read_json(run_dir / "runner.json")
exit_record = read_json(run_dir / "exit.json")
heartbeat = None
events = run_dir / "events.jsonl"
if events.is_file():
    for line in events.read_text(errors="replace").splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if event.get("event") == "heartbeat":
            heartbeat = event
expected_locks = []
if runner and isinstance(runner.get("inherited_lock_fds"), list):
    expected_locks = runner["inherited_lock_fds"]
elif receipt and isinstance(receipt.get("inherited_lock_fds"), list):
    expected_locks = receipt["inherited_lock_fds"]
time_wrapper = None
python_solver = None
members = []
if runner and isinstance(runner.get("time_wrapper_pid"), int):
    time_wrapper = process(runner["time_wrapper_pid"], expected_locks)
    members = group_members(runner["time_wrapper_pid"], expected_locks)
if runner and isinstance(runner.get("python_solver_pid"), int):
    python_solver = process(runner["python_solver_pid"], expected_locks)
print(json.dumps({
    "boot_id": Path("/proc/sys/kernel/random/boot_id").read_text().strip(),
    "supervisor": process(supervisor_pid, expected_locks),
    "receipt": receipt, "runner": runner,
    "time_wrapper": time_wrapper, "python_solver": python_solver,
    "computation_group_members": members,
    "heartbeat": heartbeat, "exit": exit_record,
}, sort_keys=True))
"""


def local_bundle() -> Bundle:
    expected = LOCAL_ROOT.resolve()
    if Path.cwd().resolve() != expected:
        raise SafetyError(f"cwd must be canonical D-drive repository: {Path.cwd()}")
    if Path(sys.executable).resolve() != CONTROLLER_PYTHON.resolve():
        raise SafetyError(f"controller must use {CONTROLLER_PYTHON}, got {sys.executable}")
    if paramiko.__version__ != EXPECTED_PARAMIKO_VERSION:
        raise SafetyError(
            "Paramiko version changed: "
            f"expected={EXPECTED_PARAMIKO_VERSION} actual={paramiko.__version__}"
        )
    completed = subprocess.run(
        ["git", "-C", str(LOCAL_ROOT), "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode:
        raise SafetyError(f"git root query failed: {completed.stderr.strip()}")
    if Path(completed.stdout.strip()).resolve() != expected:
        raise SafetyError(f"git root mismatch: {completed.stdout.strip()}")

    runner_data = (LOCAL_ROOT / RUNNER_REL).read_bytes()
    solver_data = (LOCAL_ROOT / SOLVER_REL).read_bytes()
    runner_tree = ast.parse(runner_data, filename=str(RUNNER_REL))
    ast.parse(solver_data, filename=str(SOLVER_REL))
    literals: dict[str, Any] = {}
    for node in runner_tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if isinstance(target, ast.Name):
                try:
                    literals[target.id] = ast.literal_eval(node.value)
                except (TypeError, ValueError):
                    pass
    runner_sha = hashlib.sha256(runner_data).hexdigest()
    solver_sha = hashlib.sha256(solver_data).hexdigest()
    if literals.get("EXPECTED_SOLVER_SHA256") != solver_sha:
        raise SafetyError("runner's solver hash does not match the local solver")
    if literals.get("HEARTBEAT_SECONDS") != HEARTBEAT_SECONDS:
        raise SafetyError("runner heartbeat contract changed")
    if literals.get("WATCHDOG_SECONDS") != WATCHDOG_SECONDS:
        raise SafetyError("runner watchdog contract changed")
    members = (
        Member(RUNNER_REL.name, runner_data, runner_sha),
        Member(SOLVER_REL.name, solver_data, solver_sha),
    )
    manifest = json.dumps(
        [{"name": item.name, "sha256": item.sha256} for item in members],
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return Bundle(
        members,
        hashlib.sha256(manifest).hexdigest(),
        runner_sha,
        solver_sha,
    )


def process_scan(session: Session, node: str) -> list[str]:
    pattern = r"([s]tage1_slepc_spectrum_slice[.]py|[s]tage1_v10k_direct_runner[.]py)"
    result = session.node(node, "pgrep -af " + shlex.quote(pattern), timeout=60)
    if result.returncode not in (0, 1):
        result.require(f"V10k process scan {node}")
    return [line for line in result.stdout.splitlines() if line.strip()]


def queue_snapshot(session: Session) -> tuple[list[str], dict[str, list[str]]]:
    format_spec = "%A|%u|%j|%T|%N|%R"
    global_result = session.login("squeue -h -o " + shlex.quote(format_spec), timeout=60).require(
        "cluster queue audit"
    )
    per_node: dict[str, list[str]] = {}
    for node in ALL_NODES:
        result = session.login(
            "squeue -h -w " + shlex.quote(node) + " -o " + shlex.quote(format_spec),
            timeout=60,
        ).require(f"queue audit {node}")
        per_node[node] = [line for line in result.stdout.splitlines() if line.strip()]
    return (
        [line for line in global_result.stdout.splitlines() if line.strip()],
        per_node,
    )


def singleton_audit(
    session: Session,
    phase: str,
    *,
    node: str | None = None,
    run_id: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    queue, per_node = queue_snapshot(session)
    v10k_jobs = []
    for line in queue:
        fields = line.split("|", 5)
        if len(fields) >= 3 and V10K_PATTERN.search(fields[2]):
            v10k_jobs.append(line)
    if v10k_jobs:
        raise SafetyError(f"cluster-wide V10k queue conflict: {v10k_jobs}")
    processes = {candidate: process_scan(session, candidate) for candidate in ALL_NODES}
    if phase == "pre":
        conflicts = {key: value for key, value in processes.items() if value}
        if conflicts:
            raise SafetyError(f"cluster-wide V10k process conflict: {conflicts}")
    elif phase == "post":
        if node is None or run_id is None or bundle_dir is None:
            raise SafetyError("postlaunch singleton identity is incomplete")
        for candidate, lines in processes.items():
            if candidate != node and lines:
                raise SafetyError(f"V10k process on other node {candidate}: {lines}")
        selected = processes[node]
        if not selected:
            raise SafetyError("postlaunch V10k process set is empty")
        unexpected = [line for line in selected if run_id not in line and bundle_dir not in line]
        if unexpected:
            raise SafetyError(f"unrelated V10k process on {node}: {unexpected}")
        joined = "\n".join(selected)
        if RUNNER_REL.name not in joined or SOLVER_REL.name not in joined:
            raise SafetyError(f"runner/solver pair not both visible: {selected}")
    else:
        raise SafetyError(f"invalid singleton phase: {phase}")
    return {"queue": queue, "node_queues": per_node, "processes": processes}


def cpu_audit_sort_key(item: dict[str, Any]) -> tuple[float, float, int, str]:
    return (
        sum(float(core["core_max_busy"]) for core in item["selected_physical_cores"]) / CPU_COUNT,
        float(item["load_1m"]) / int(item["logical_cpus"]),
        -int(item["mem_available_kib"]),
        str(item["node"]),
    )


def audit_cpu_nodes(
    session: Session,
    node_queues: dict[str, list[str]],
    candidates: tuple[str, ...] = CPU_NODES,
) -> tuple[str, tuple[int, ...], list[dict[str, Any]]]:
    if (
        not candidates
        or len(set(candidates)) != len(candidates)
        or any(node not in CPU_NODES for node in candidates)
    ):
        raise SafetyError(f"invalid CPU-node candidates: {candidates}")
    audits: list[dict[str, Any]] = []
    for node in candidates:
        result = session.node(node, python_command(NODE_AUDIT, REMOTE_ROOT), timeout=120).require(
            f"resource audit {node}"
        )
        payload = json_output(result.stdout, f"resource audit {node}")
        payload["node"] = node
        payload["scheduled_jobs"] = node_queues[node]
        cores = payload.get("selected_physical_cores", [])
        core_busy = [float(item["core_max_busy"]) for item in cores]
        reasons: list[str] = []
        if payload.get("hostname") != node:
            reasons.append("hostname mismatch")
        if payload.get("uid") != EXPECTED_UID or payload.get("user") != HPC[2]:
            reasons.append("user or uid mismatch")
        if payload.get("root_realpath") != REMOTE_ROOT:
            reasons.append("shared root mismatch")
        if not payload.get("python_is_file"):
            reasons.append("remote Python missing")
        if payload.get("cache_bytes") != EXPECTED_CACHE_BYTES:
            reasons.append("V10k cache missing or wrong size")
        selected_values = payload.get("selected_cpus", [])
        physical_keys = {(item.get("package"), item.get("core")) for item in cores}
        core_logical_cpus = [item.get("logical_cpu") for item in cores]
        if (
            len(selected_values) != CPU_COUNT
            or len(cores) != CPU_COUNT
            or len(physical_keys) != CPU_COUNT
            or len(set(core_logical_cpus)) != CPU_COUNT
            or set(core_logical_cpus) != set(selected_values)
            or any(item.get("logical_cpu") not in item.get("siblings", ()) for item in cores)
        ):
            reasons.append("fewer than 12 distinct physical cores")
        if node_queues[node]:
            reasons.append("scheduler has a job on node")
        logical = int(payload.get("logical_cpus") or 0)
        load = float(payload.get("load_1m", 1e9))
        if logical <= 0 or load + CPU_COUNT > logical * MAX_LOAD_FRACTION:
            reasons.append("insufficient load headroom")
        if int(payload.get("mem_available_kib", -1)) < MIN_AVAILABLE_KIB:
            reasons.append("insufficient memory")
        if int(payload.get("free_disk_kib", -1)) < MIN_FREE_DISK_KIB:
            reasons.append("insufficient shared disk")
        if core_busy and sum(core_busy) / len(core_busy) > MAX_MEAN_BUSY:
            reasons.append("selected physical cores busy on average")
        if core_busy and max(core_busy) > MAX_CORE_BUSY:
            reasons.append("selected physical core too busy")
        payload["eligibility_reasons"] = reasons
        payload["eligible"] = not reasons
        audits.append(payload)
    eligible = [item for item in audits if item["eligible"]]
    if not eligible:
        raise SafetyError(f"no eligible CPU node: {audits}")
    eligible.sort(key=cpu_audit_sort_key)
    chosen = eligible[0]
    cpus = tuple(sorted(int(value) for value in chosen["selected_cpus"]))
    if len(cpus) != CPU_COUNT or len(set(cpus)) != CPU_COUNT:
        raise SafetyError(f"invalid CPU selection: {cpus}")
    return str(chosen["node"]), cpus, audits


def choose_contender(node: str, audits: list[dict[str, Any]]) -> str:
    for item in audits:
        if item["node"] != node and item["eligible"]:
            return str(item["node"])
    raise SafetyError("cross-node flock proof needs a second eligible CPU node")


def prefix_audit(
    session: Session, node: str, run_id: str, *, expect_claim: bool = False
) -> dict[str, Any]:
    result = session.node(
        node,
        python_command(PREFIX_AUDIT, REMOTE_ROOT, RESULT_DIR, PREFIX, run_id),
        timeout=60,
    ).require("canonical-prefix audit")
    payload = json_output(result.stdout, "canonical-prefix audit")
    if payload.get("root_realpath") != REMOTE_ROOT:
        raise SafetyError(f"shared root changed: {payload}")
    if payload.get("canonical_matches"):
        raise SafetyError(f"canonical prefix is nonempty: {payload}")
    if payload.get("orphan_block_exists"):
        raise SafetyError(f"unresolved orphan block exists: {ORPHAN_BLOCK}")
    if expect_claim:
        if not all(
            payload.get(key)
            for key in (
                "claim_exists",
                "run_dir_exists",
                "dispatch_dir_exists",
                "launch_intent_exists",
            )
        ):
            raise SafetyError(f"postlaunch receipt paths are incomplete: {payload}")
    elif any(
        payload.get(key)
        for key in (
            "claim_exists",
            "run_dir_exists",
            "dispatch_dir_exists",
            "launch_intent_exists",
        )
    ):
        raise SafetyError(f"prelaunch target state is nonempty: {payload}")
    return payload


def nfs_flock_test(
    session: Session, holder_node: str, contender_node: str, run_id: str
) -> dict[str, Any]:
    token = secrets.token_hex(16)
    path = posixpath.join(REMOTE_ROOT, ".direct_preflight/nfs_flock", f"{run_id}.{token}.lock")
    stdout, stderr = session.start_node(
        holder_node,
        python_command(LOCK_TEST, path, "hold", token),
        timeout=60,
    )
    stdout.channel.settimeout(30)
    first_line = channel_text(stdout.readline(), "NFS holder first line")
    held = json_output(first_line, "NFS lock holder")
    if held.get("state") != "held" or held.get("token") != token:
        raise SafetyError(f"NFS lock holder identity failed: {held}")
    contender = session.node(
        contender_node,
        python_command(LOCK_TEST, path, "contend", token),
        timeout=60,
    ).require("cross-node NFS lock contention")
    blocked = json_output(contender.stdout, "NFS lock contender")
    if blocked.get("acquired") is not False or blocked.get("inode") != held.get("inode"):
        raise SafetyError(f"cross-node flock exclusion failed: {held}, {blocked}")
    tail = channel_text(stdout.read(), "NFS holder tail")
    holder_error = channel_text(stderr.read(), "NFS holder stderr")
    holder_code = stdout.channel.recv_exit_status()
    if holder_code:
        raise SafetyError(f"NFS holder failed rc={holder_code}: {tail!r}, {holder_error!r}")
    released = json_output(tail, "NFS lock release")
    if released.get("state") != "released":
        raise SafetyError(f"NFS lock was not released: {released}")
    available_result = session.node(
        contender_node,
        python_command(LOCK_TEST, path, "available", token),
        timeout=60,
    ).require("post-release NFS lock acquisition")
    available = json_output(available_result.stdout, "post-release NFS lock")
    if available.get("acquired") is not True:
        raise SafetyError(f"NFS lock stayed unavailable: {available}")
    return {
        "path": path,
        "holder_node": holder_node,
        "contender_node": contender_node,
        "held": held,
        "blocked": blocked,
        "released": available,
    }


def global_lock_audit(session: Session, node: str, *, expected_available: bool) -> dict[str, Any]:
    expected = "available" if expected_available else "held"
    result = session.node(
        node,
        python_command(GLOBAL_LOCK_AUDIT, GLOBAL_LOCK, expected),
        timeout=60,
    ).require(f"global-lock audit expected {expected}")
    return json_output(result.stdout, "global-lock audit")


def remote_sha256(session: Session, path: str, node: str | None = None) -> str:
    command = "sha256sum -- " + shlex.quote(path)
    result = (
        session.node(node, command, timeout=120)
        if node is not None
        else session.login(command, timeout=120)
    ).require(f"remote SHA256 {path}")
    digest = result.stdout.strip().split(maxsplit=1)[0].lower()
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise SafetyError(f"invalid SHA256 output: {result.stdout!r}")
    return digest


def ensure_remote_directory(sftp: paramiko.SFTPClient, path: str) -> None:
    current = "/"
    for component in (value for value in path.split("/") if value):
        current = posixpath.join(current, component)
        try:
            attributes = sftp.lstat(current)
        except OSError:
            try:
                sftp.mkdir(current, mode=0o750)
            except OSError:
                pass
            attributes = sftp.lstat(current)
        if stat.S_ISLNK(attributes.st_mode) or not stat.S_ISDIR(attributes.st_mode):
            raise SafetyError(f"remote component is not a real directory: {current}")


def install_bundle(session: Session, bundle: Bundle) -> tuple[str, dict[str, str]]:
    bundle_dir = posixpath.join(REMOTE_ROOT, ".direct_uploads/stage1_v10k", bundle.manifest_sha256)
    installed: dict[str, str] = {}
    sftp = session.sftp()
    try:
        ensure_remote_directory(sftp, bundle_dir)
        for member in bundle.members:
            target = posixpath.join(bundle_dir, member.name)
            try:
                attributes = sftp.lstat(target)
            except OSError:
                attributes = None
            if attributes is not None:
                if stat.S_ISLNK(attributes.st_mode) or not stat.S_ISREG(attributes.st_mode):
                    raise SafetyError(f"bundle target is not regular: {target}")
                if remote_sha256(session, target) != member.sha256:
                    raise SafetyError(f"existing bundle target differs: {target}")
                installed[member.name] = member.sha256
                continue

            temporary = posixpath.join(
                bundle_dir,
                f".{member.name}.{member.sha256}.{secrets.token_hex(12)}.upload",
            )
            try:
                stream = sftp.open(temporary, mode="wx", bufsize=1024 * 1024)
                try:
                    stream.write(member.data)
                    stream.flush()
                finally:
                    stream.close()
                sftp.chmod(temporary, 0o440)
            except OSError as exc:
                raise SafetyError(f"exclusive upload failed {temporary}: {exc}") from exc
            if remote_sha256(session, temporary) != member.sha256:
                raise SafetyError(f"temporary upload hash mismatch: {temporary}")
            linked = session.login(
                "ln -- " + shlex.quote(temporary) + " " + shlex.quote(target),
                timeout=60,
            )
            if linked.returncode:
                try:
                    target_hash = remote_sha256(session, target)
                except SafetyError as exc:
                    raise SafetyError(
                        f"hardlink failed without valid target {target}: {linked.stderr!r}"
                    ) from exc
                if target_hash != member.sha256:
                    raise SafetyError(f"concurrent target differs: {target}")
            session.login("chmod 0440 -- " + shlex.quote(target), timeout=60).require(
                f"protect bundle target {target}"
            )
            if remote_sha256(session, target) != member.sha256:
                raise SafetyError(f"installed target hash mismatch: {target}")
            installed[member.name] = member.sha256
    finally:
        sftp.close()
    return bundle_dir, installed


def validate_remote_bundle(
    session: Session, node: str, bundle: Bundle, bundle_dir: str
) -> dict[str, Any]:
    paths = (
        posixpath.join(bundle_dir, RUNNER_REL.name),
        posixpath.join(bundle_dir, SOLVER_REL.name),
    )
    for member, path in zip(bundle.members, paths, strict=True):
        if remote_sha256(session, path) != member.sha256:
            raise SafetyError(f"login hash mismatch: {path}")
        if remote_sha256(session, path, node) != member.sha256:
            raise SafetyError(f"compute-node hash mismatch: {path}")
    result = session.node(
        node,
        python_command(
            REMOTE_AST_AUDIT,
            paths[0],
            paths[1],
            bundle.runner_sha256,
            bundle.solver_sha256,
        ),
        timeout=120,
    ).require("remote AST audit")
    return json_output(result.stdout, "remote AST audit")


def slepc_preflight(session: Session, node: str, bundle_dir: str) -> dict[str, Any]:
    environment = {
        "PETSC_DIR": PETSC_DIR,
        "PETSC_ARCH": PETSC_ARCH,
        "SLEPC_DIR": SLEPC_DIR,
        "PYTHONPATH": f"{SLEPC_PYTHON}:{REMOTE_ROOT}",
        "SENSINGCOMPRESS_REPO_ROOT": REMOTE_ROOT,
        "PATH": f"{PETSC_DIR}/{PETSC_ARCH}/bin:/usr/bin:/bin",
        "LD_LIBRARY_PATH": (f"{SLEPC_DIR}/{PETSC_ARCH}/lib:{PETSC_DIR}/{PETSC_ARCH}/lib"),
        "LC_ALL": "C",
        "LANG": "C",
    }
    solver_path = posixpath.join(bundle_dir, SOLVER_REL.name)
    result = session.node(
        node,
        python_command(SLEPC_PREFLIGHT, solver_path, environment=environment),
        timeout=180,
    ).require("formal-chain SLEPc interval preflight")
    payload = json_output(result.stdout, "formal-chain SLEPc interval preflight")
    if (
        int(payload.get("nconv", 0)) != 3
        or int(payload.get("reason", 0)) <= 0
        or payload.get("contract") != "HEP/KRYLOVSCHUR/ALL/interval/SINVERT/PREONLY/CHOLESKY"
    ):
        raise SafetyError(f"SLEPc interval preflight failed: {payload}")
    errors = [float(value) for value in payload.get("relative_errors", [])]
    if len(errors) != 3 or max(errors) > 1e-8:
        raise SafetyError(f"SLEPc interval residual preflight failed: {payload}")
    return payload


def selected_cpu_recheck(session: Session, node: str, cpus: tuple[int, ...]) -> dict[str, Any]:
    specification = ",".join(map(str, cpus))
    result = session.node(
        node,
        python_command(SELECTED_CPU_AUDIT, specification),
        timeout=120,
    ).require("selected-CPU recheck")
    payload = json_output(result.stdout, "selected-CPU recheck")
    if tuple(payload.get("selected_cpus", ())) != cpus:
        raise SafetyError(f"selected CPU identity changed: {payload}")
    logical = int(payload["logical_cpus"])
    if float(payload["load_1m"]) + CPU_COUNT > logical * MAX_LOAD_FRACTION:
        raise SafetyError(f"node load headroom disappeared: {payload}")
    if float(payload["logical_mean_busy"]) > MAX_MEAN_BUSY:
        raise TransientCpuBusyError("selected logical CPUs became busy", payload)
    if float(payload["physical_core_mean_of_max"]) > MAX_MEAN_BUSY:
        raise TransientCpuBusyError(
            "selected physical cores became busy on average",
            payload,
        )
    if float(payload["physical_core_max_of_max"]) > MAX_CORE_BUSY:
        raise TransientCpuBusyError("selected physical core became busy", payload)
    return payload


def choose_stable_cpu_node(
    session: Session,
    audits: list[dict[str, Any]],
) -> tuple[str, tuple[int, ...], list[dict[str, Any]]]:
    eligible = sorted(
        (item for item in audits if item.get("eligible") is True),
        key=cpu_audit_sort_key,
    )
    if not eligible:
        raise SafetyError("initial stable-node selection has no eligible CPU node")
    attempts: list[dict[str, Any]] = []
    for rank, item in enumerate(eligible, start=1):
        node = str(item["node"])
        cpus = tuple(sorted(int(value) for value in item["selected_cpus"]))
        cores = item.get("selected_physical_cores", [])
        physical_keys = {(core.get("package"), core.get("core")) for core in cores}
        core_logical_cpus = {core.get("logical_cpu") for core in cores}
        if (
            len(cpus) != CPU_COUNT
            or len(set(cpus)) != CPU_COUNT
            or len(cores) != CPU_COUNT
            or len(physical_keys) != CPU_COUNT
            or core_logical_cpus != set(cpus)
        ):
            raise SafetyError(f"invalid initial stability CPU selection on {node}: {item}")
        try:
            state = selected_cpu_recheck(session, node, cpus)
        except TransientCpuBusyError as exc:
            rejected = {
                "rank": rank,
                "node": node,
                "cpu_set": list(cpus),
                "outcome": "retryable_cpu_busy",
                "retry_stage": "initial_candidate_stability_recheck",
                "retryable_reason": exc.reason,
                "cpu_payload": exc.payload,
                "resource_audit": item,
            }
            attempts.append(rejected)
            emit("initial_cpu_candidate_rejected", **rejected)
            continue
        accepted = {
            "rank": rank,
            "node": node,
            "cpu_set": list(cpus),
            "outcome": "passed",
            "retry_stage": "initial_candidate_stability_recheck",
            "cpu_payload": state,
            "resource_audit": item,
        }
        attempts.append(accepted)
        return node, cpus, attempts
    raise SafetyError(f"no initially stable CPU node before node fixation: {attempts}")


def create_launch_intent(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    launch_script_sha256: str,
    preintent_cpu_state: dict[str, Any],
) -> dict[str, Any]:
    path = posixpath.join(
        REMOTE_ROOT,
        ".direct_launch_intents/stage1_v10k",
        f"{PREFIX}.json",
    )
    payload = {
        "state": "LAUNCH_INTENT",
        "created_at_utc": now(),
        "run_id": run_id,
        "recovery_of_prefix": RECOVERY_OF_PREFIX,
        "recovery_of_run_id": RECOVERY_OF_RUN_ID,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "node": node,
        "cpu_set": list(cpus),
        "runner_sha256": bundle.runner_sha256,
        "solver_sha256": bundle.solver_sha256,
        "bundle_manifest_sha256": bundle.manifest_sha256,
        "launch_script_sha256": launch_script_sha256,
        "preintent_cpu_state": preintent_cpu_state,
        "automatic_retry_forbidden": True,
        "selection_policy": SELECTION_POLICY,
    }
    encoded = base64.b64encode((json.dumps(payload, sort_keys=True) + "\n").encode("utf-8")).decode(
        "ascii"
    )
    result = session.node(
        node,
        python_command(LAUNCH_INTENT, path, encoded),
        timeout=60,
    ).require("exclusive launch-intent creation")
    created = json_output(result.stdout, "exclusive launch-intent creation")
    if created.get("created") is not True or created.get("payload") != payload:
        raise SafetyError(f"launch-intent identity differs: {created}")
    return {"path": path, "payload": payload}


def reconcile_unknown_launch(session: Session, node: str, run_id: str) -> dict[str, Any]:
    try:
        result = session.node(
            node,
            python_command(LAUNCH_RECONCILE, REMOTE_ROOT, PREFIX, run_id),
            timeout=60,
        ).require("ambiguous-launch reconciliation")
        return json_output(result.stdout, "ambiguous-launch reconciliation")
    except Exception as exc:
        return {
            "state": "UNKNOWN_ACTIVE",
            "run_id": run_id,
            "prefix": PREFIX,
            "reconciliation_error": f"{type(exc).__name__}: {exc}",
        }


def launch_direct(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    bundle_dir: str,
) -> dict[str, Any]:
    cpu_set = ",".join(map(str, cpus))
    dispatch_dir = posixpath.join(REMOTE_ROOT, ".direct_dispatches/stage1_v10k", run_id)
    stdout_path = posixpath.join(dispatch_dir, "supervisor.stdout.log")
    stderr_path = posixpath.join(dispatch_dir, "supervisor.stderr.log")
    runner_path = posixpath.join(bundle_dir, RUNNER_REL.name)
    arguments = [
        REMOTE_PYTHON,
        "-u",
        runner_path,
        "--run-id",
        run_id,
        "--prefix",
        PREFIX,
        "--lower",
        f"{LOWER:.17g}",
        "--upper",
        f"{UPPER:.17g}",
        "--expected-node",
        node,
        "--cpu-set",
        cpu_set,
        "--expected-runner-sha256",
        bundle.runner_sha256,
    ]
    science = shlex.join(arguments)
    script = "\n".join(
        (
            "set -Eeuo pipefail",
            "umask 027",
            "test " + shlex.quote(node) + ' = "$(hostname -s)"',
            "cd " + shlex.quote(REMOTE_ROOT),
            "mkdir -p -- " + shlex.quote(posixpath.dirname(dispatch_dir)),
            "mkdir -- " + shlex.quote(dispatch_dir),
            "set -o noclobber",
            (
                "nohup setsid taskset -c "
                + shlex.quote(cpu_set)
                + " env DIRECT_EXECUTION_MODE=guarded_direct_ssh "
                + science
                + " >"
                + shlex.quote(stdout_path)
                + " 2>"
                + shlex.quote(stderr_path)
                + " </dev/null &"
            ),
            "pid=$!",
            "sleep 5",
            'kill -0 "$pid"',
            "ticks=$(awk '{print $22}' \"/proc/$pid/stat\")",
            "boot=$(tr -d '\\n' </proc/sys/kernel/random/boot_id)",
            "affinity=$(awk '/^Cpus_allowed_list:/{print $2}' \"/proc/$pid/status\")",
            "sid=$(ps -o sid= -p \"$pid\" | tr -d ' ')",
            (
                "printf '%s|%s|%s|%s|%s|%s|%s\\n' "
                '"$pid" "$ticks" "$boot" "$affinity" "$sid" '
                + shlex.quote(stdout_path)
                + " "
                + shlex.quote(stderr_path)
            ),
        )
    )
    launch_script_sha256 = hashlib.sha256(script.encode("utf-8")).hexdigest()
    if "--force" in arguments or "--force" in script:
        raise SafetyError("forbidden --force token appeared in launch contract")
    encoded_script = base64.b64encode(script.encode("utf-8")).decode("ascii")
    script_audit_result = session.node(
        node,
        python_command(
            LAUNCH_SCRIPT_AUDIT,
            encoded_script,
            launch_script_sha256,
        ),
        timeout=60,
    ).require("remote launch-script byte-hash and syntax audit")
    script_audit = json_output(
        script_audit_result.stdout,
        "remote launch-script byte-hash and syntax audit",
    )
    if (
        script_audit.get("sha256") != launch_script_sha256
        or int(script_audit.get("syntax_returncode", -1)) != 0
    ):
        raise SafetyError(f"remote launch-script audit differs: {script_audit}")
    preintent_cpu_state = selected_cpu_recheck(session, node, cpus)
    try:
        intent = create_launch_intent(
            session,
            node,
            cpus,
            run_id,
            bundle,
            launch_script_sha256,
            preintent_cpu_state,
        )
    except (Exception, KeyboardInterrupt) as exc:
        reconciliation = reconcile_unknown_launch(session, node, run_id)
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE while recording exclusive launch intent; automatic retry is "
            f"forbidden; run_id={run_id}; reconciliation={reconciliation}"
        ) from exc
    try:
        result = session.node(node, script, timeout=90).require("nohup/setsid launch")
        fields = result.stdout.strip().splitlines()[-1].split("|", 6)
        if len(fields) != 7:
            raise SafetyError(f"invalid launch receipt: {result.stdout!r}")
        pid, ticks, boot_id, affinity, session_id, out_path, err_path = fields
        if not pid.isdigit() or not ticks.isdigit() or not session_id.isdigit():
            raise SafetyError(f"invalid PID identity receipt: {fields}")
        if int(pid) != int(session_id):
            raise SafetyError(f"setsid identity failed: pid={pid}, sid={session_id}")
    except (Exception, KeyboardInterrupt) as exc:
        reconciliation = reconcile_unknown_launch(session, node, run_id)
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE after exclusive launch intent; automatic retry is forbidden; "
            f"run_id={run_id}; reconciliation={reconciliation}"
        ) from exc
    return {
        "run_id": run_id,
        "node": node,
        "cpu_set": list(cpus),
        "pid": int(pid),
        "start_ticks": int(ticks),
        "boot_id": boot_id,
        "affinity_text": affinity,
        "session_id": int(session_id),
        "supervisor_argv": arguments,
        "stdout_path": out_path,
        "stderr_path": err_path,
        "dispatch_dir": dispatch_dir,
        "bundle_dir": bundle_dir,
        "launch_script_sha256": launch_script_sha256,
        "remote_launch_script_audit": script_audit,
        "preintent_cpu_state": preintent_cpu_state,
        "launch_intent": intent,
    }


def live_probe(session: Session, node: str, run_id: str, supervisor_pid: int) -> dict[str, Any]:
    result = session.node(
        node,
        python_command(LIVE_PROBE, REMOTE_ROOT, run_id, str(supervisor_pid)),
        timeout=60,
    ).require("live-run probe")
    return json_output(result.stdout, "live-run probe")


def expected_compute_argv(receipt: dict[str, Any]) -> tuple[list[str], list[str]]:
    run_id = str(receipt["run_id"])
    bundle_dir = str(receipt["bundle_dir"])
    staging_prefix = posixpath.join(
        REMOTE_ROOT,
        ".direct_runs/stage1_v10k",
        run_id,
        "staging",
        PREFIX,
    )
    solver = [
        REMOTE_PYTHON,
        "-u",
        posixpath.join(bundle_dir, SOLVER_REL.name),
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
        posixpath.relpath(staging_prefix, REMOTE_ROOT),
    ]
    wrapper = [
        "/usr/bin/time",
        "-v",
        "-o",
        f"{staging_prefix}.time.txt",
        *solver,
    ]
    return wrapper, solver


def validate_lock_evidence(
    process: dict[str, Any],
    expected_locks: list[dict[str, Any]],
    label: str,
) -> None:
    observed = process.get("lock_fds")
    if not isinstance(observed, list) or len(observed) != 13:
        raise SafetyError(f"{label} does not expose all 13 inherited locks: {process}")
    if any(not item.get("matches") or not item.get("path_matches") for item in observed):
        raise SafetyError(f"{label} inherited-lock identity mismatch: {observed}")
    expected = [
        (int(item["fd"]), str(item["path"]), int(item["device"]), int(item["inode"]))
        for item in expected_locks
    ]
    actual = [
        (
            int(item["fd"]),
            str(item["path"]),
            int(item["actual"][0]),
            int(item["actual"][1]),
        )
        for item in observed
    ]
    if actual != expected:
        raise SafetyError(f"{label} inherited-lock set differs: {actual} != {expected}")


def validate_live(payload: dict[str, Any], receipt: dict[str, Any], cpus: tuple[int, ...]) -> None:
    supervisor = payload.get("supervisor") or {}
    if not supervisor.get("alive"):
        raise SafetyError(f"supervisor exited before heartbeat: {payload.get('exit')}")
    if int(supervisor.get("start_ticks", -1)) != receipt["start_ticks"]:
        raise SafetyError("supervisor PID identity changed")
    if payload.get("boot_id") != receipt["boot_id"]:
        raise SafetyError("node boot identity changed")
    if tuple(supervisor.get("affinity", ())) != cpus:
        raise SafetyError(f"supervisor affinity changed: {supervisor}")
    if supervisor.get("argv") != receipt.get("supervisor_argv") or "--force" in supervisor.get(
        "argv", []
    ):
        raise SafetyError(f"supervisor argv changed: {supervisor.get('argv')}")
    durable = payload.get("receipt")
    runner = payload.get("runner")
    if durable is None or runner is None:
        return
    if durable.get("run_id") != receipt["run_id"]:
        raise SafetyError("durable run ID differs")
    if int(durable.get("supervisor_pid", -1)) != receipt["pid"]:
        raise SafetyError("durable supervisor PID differs")
    if int(durable.get("supervisor_start_ticks", -1)) != receipt["start_ticks"]:
        raise SafetyError("durable supervisor ticks differ")
    if tuple(durable.get("cpu_set", ())) != cpus:
        raise SafetyError("durable CPU set differs")

    locks = runner.get("inherited_lock_fds")
    if (
        not isinstance(locks, list)
        or len(locks) != 13
        or locks != durable.get("inherited_lock_fds")
    ):
        raise SafetyError("durable 13-lock contract differs from runner record")
    lock_keys = {(int(item["device"]), int(item["inode"])) for item in locks}
    expected_paths = [GLOBAL_LOCK] + [
        posixpath.join(
            REMOTE_ROOT,
            ".direct_locks/resources",
            f"{receipt['node']}.cpu{cpu:03d}.lock",
        )
        for cpu in cpus
    ]
    if len(lock_keys) != 13 or [str(item["path"]) for item in locks] != expected_paths:
        raise SafetyError(f"lock identities/paths are incomplete: {locks}")

    time_wrapper = payload.get("time_wrapper") or {}
    python_solver = payload.get("python_solver") or {}
    if not time_wrapper.get("alive") or not python_solver.get("alive"):
        raise SafetyError(f"compute chain exited before heartbeat: {payload.get('exit')}")
    wrapper_pid = int(runner.get("time_wrapper_pid", -1))
    solver_pid = int(runner.get("python_solver_pid", -1))
    if int(time_wrapper.get("pid", -2)) != wrapper_pid or int(
        time_wrapper.get("start_ticks", -1)
    ) != int(runner.get("time_wrapper_start_ticks", -2)):
        raise SafetyError("GNU time wrapper PID identity differs")
    if int(python_solver.get("pid", -2)) != solver_pid or int(
        python_solver.get("start_ticks", -1)
    ) != int(runner.get("python_solver_start_ticks", -2)):
        raise SafetyError("Python solver PID identity differs")
    if int(time_wrapper.get("ppid", -1)) != receipt["pid"]:
        raise SafetyError(f"GNU time wrapper PPID differs: {time_wrapper}")
    if (
        int(time_wrapper.get("pgid", -1)) != wrapper_pid
        or int(time_wrapper.get("sid", -1)) != wrapper_pid
    ):
        raise SafetyError(f"GNU time wrapper group/session differs: {time_wrapper}")
    if int(python_solver.get("ppid", -1)) != wrapper_pid:
        raise SafetyError(f"Python solver PPID differs: {python_solver}")
    if (
        int(python_solver.get("pgid", -1)) != wrapper_pid
        or int(python_solver.get("sid", -1)) != wrapper_pid
    ):
        raise SafetyError(f"Python solver group/session differs: {python_solver}")
    if (
        tuple(time_wrapper.get("affinity", ())) != cpus
        or tuple(python_solver.get("affinity", ())) != cpus
    ):
        raise SafetyError("compute-chain affinity differs from selected CPUs")
    expected_wrapper, expected_solver = expected_compute_argv(receipt)
    if (
        time_wrapper.get("argv") != expected_wrapper
        or runner.get("time_wrapper_argv") != expected_wrapper
    ):
        raise SafetyError(f"GNU time wrapper argv differs: {time_wrapper.get('argv')}")
    if (
        python_solver.get("argv") != expected_solver
        or runner.get("python_solver_argv") != expected_solver
        or "--force" in expected_solver
    ):
        raise SafetyError(f"Python solver argv differs: {python_solver.get('argv')}")
    members = payload.get("computation_group_members")
    if not isinstance(members, list) or {int(item["pid"]) for item in members} != {
        wrapper_pid,
        solver_pid,
    }:
        raise SafetyError(f"unexpected computation-group membership: {members}")
    validate_lock_evidence(supervisor, locks, "supervisor")
    validate_lock_evidence(time_wrapper, locks, "GNU time wrapper")
    validate_lock_evidence(python_solver, locks, "Python solver")


def wait_heartbeat(
    session: Session,
    node: str,
    contender: str,
    cpus: tuple[int, ...],
    receipt: dict[str, Any],
) -> dict[str, Any]:
    started = time.monotonic()
    deadline = started + HEARTBEAT_DEADLINE_SECONDS
    lock_confirmed = False
    last: dict[str, Any] | None = None
    while time.monotonic() < deadline:
        payload = live_probe(session, node, str(receipt["run_id"]), receipt["pid"])
        last = payload
        validate_live(payload, receipt, cpus)
        if not lock_confirmed:
            try:
                global_lock_audit(session, contender, expected_available=False)
            except SafetyError:
                if time.monotonic() - started > 90:
                    raise
            else:
                lock_confirmed = True
        heartbeat = payload.get("heartbeat")
        elapsed = time.monotonic() - started
        if heartbeat is not None and elapsed >= HEARTBEAT_SECONDS:
            runner = payload.get("runner") or {}
            if int(heartbeat.get("python_solver_pid", -1)) != int(
                runner.get("python_solver_pid", -2)
            ):
                raise SafetyError("heartbeat Python solver PID differs")
            if int(heartbeat.get("python_solver_start_ticks", -1)) != int(
                runner.get("python_solver_start_ticks", -2)
            ):
                raise SafetyError("heartbeat Python solver ticks differ")
            if int(heartbeat.get("time_wrapper_pid", -1)) != int(
                runner.get("time_wrapper_pid", -2)
            ):
                raise SafetyError("heartbeat GNU time wrapper PID differs")
            if not lock_confirmed:
                raise SafetyError("global lock was not confirmed held")
            return payload
        emit(
            "heartbeat_wait",
            elapsed_seconds=round(elapsed, 1),
            supervisor_alive=True,
            solver_started=payload.get("python_solver") is not None,
            heartbeat_seen=heartbeat is not None,
            global_lock_confirmed=lock_confirmed,
        )
        time.sleep(15)
    raise SafetyError(f"first heartbeat not verified by deadline; last={last}")


def execute(launch: bool) -> int:
    bundle = local_bundle()
    run_id = f"p0_10437500_10468750_recert_r2_{now()}_{secrets.token_hex(4)}"
    emit(
        "local_contract_ok",
        launch_requested=launch,
        run_id=run_id,
        prefix=PREFIX,
        interval=[LOWER, UPPER],
        recovery_of_prefix=RECOVERY_OF_PREFIX,
        recovery_of_run_id=RECOVERY_OF_RUN_ID,
        selection_policy=SELECTION_POLICY,
        runner_sha256=bundle.runner_sha256,
        solver_sha256=bundle.solver_sha256,
        bundle_manifest_sha256=bundle.manifest_sha256,
        controller_python=str(Path(sys.executable).resolve()),
        paramiko_version=paramiko.__version__,
    )
    launched: dict[str, Any] | None = None
    try:
        with Session() as session:
            identity = session.login("id -u; id -un; hostname -s", timeout=60).require(
                "HPC login identity"
            )
            if identity.stdout.splitlines()[:2] != [str(EXPECTED_UID), HPC[2]]:
                raise SafetyError(f"unexpected HPC identity: {identity.stdout!r}")

            initial = singleton_audit(session, "pre")
            _, _, audits = audit_cpu_nodes(session, initial["node_queues"])
            node, cpus, initial_stability_attempts = choose_stable_cpu_node(
                session,
                audits,
            )
            contender = choose_contender(node, audits)
            if contender == node:
                raise SafetyError(f"lock-only contender equals compute node: {node}")
            emit(
                "cpu_node_selected",
                node=node,
                cpus=cpus,
                contender_node=contender,
                contender_role="lock_only_contender",
                audits=audits,
                initial_stability_attempts=initial_stability_attempts,
            )
            prefix_audit(session, node, run_id)
            nfs = nfs_flock_test(session, node, contender, run_id)
            global_lock_audit(session, contender, expected_available=True)
            emit("cross_node_nfs_flock_ok", **nfs)

            bundle_dir, installed = install_bundle(session, bundle)
            remote_ast = validate_remote_bundle(session, node, bundle, bundle_dir)
            slepc = slepc_preflight(session, node, bundle_dir)
            emit(
                "remote_bundle_and_slepc_ok",
                bundle_dir=bundle_dir,
                installed_sha256=installed,
                ast=remote_ast,
                slepc=slepc,
            )

            late_cpu_attempts: list[dict[str, Any]] = []
            for attempt in range(1, LATE_CPU_SELECTION_ATTEMPTS + 1):
                final_cluster = singleton_audit(session, "pre")
                if final_cluster["node_queues"][node]:
                    raise SafetyError(
                        f"scheduler acquired selected node: {final_cluster['node_queues'][node]}"
                    )
                prefix_state = prefix_audit(session, node, run_id)
                lock_state = global_lock_audit(
                    session,
                    contender,
                    expected_available=True,
                )
                late_node, fresh_cpus, late_cpu_audits = audit_cpu_nodes(
                    session,
                    final_cluster["node_queues"],
                    candidates=(node,),
                )
                if late_node != node:
                    raise SafetyError(f"late CPU audit changed node: {late_node} != {node}")
                cpus = fresh_cpus
                try:
                    cpu_state = selected_cpu_recheck(session, node, cpus)
                except TransientCpuBusyError as exc:
                    rejected = {
                        "attempt": attempt,
                        "max_attempts": LATE_CPU_SELECTION_ATTEMPTS,
                        "outcome": "retryable_cpu_busy",
                        "retry_stage": "post_late_audit_recheck",
                        "node": node,
                        "cpu_set": list(cpus),
                        "retryable_reason": exc.reason,
                        "cpu_payload": exc.payload,
                        "late_cpu_audits": late_cpu_audits,
                        "dynamic_guards": {
                            "cluster_queue": final_cluster["queue"],
                            "selected_node_queue": final_cluster["node_queues"][node],
                            "processes": final_cluster["processes"],
                            "prefix": prefix_state,
                            "global_lock": lock_state,
                        },
                    }
                    late_cpu_attempts.append(rejected)
                    emit("late_cpu_reselection_retry", **rejected)
                    if attempt == LATE_CPU_SELECTION_ATTEMPTS:
                        raise SafetyError(
                            "late CPU selection exhausted before launch intent: "
                            f"{late_cpu_attempts}"
                        ) from exc
                    continue

                accepted = {
                    "attempt": attempt,
                    "max_attempts": LATE_CPU_SELECTION_ATTEMPTS,
                    "outcome": "passed",
                    "retry_stage": "post_late_audit_recheck",
                    "node": node,
                    "cpu_set": list(cpus),
                    "cpu_payload": cpu_state,
                    "late_cpu_audits": late_cpu_audits,
                    "dynamic_guards": {
                        "cluster_queue": final_cluster["queue"],
                        "selected_node_queue": final_cluster["node_queues"][node],
                        "processes": final_cluster["processes"],
                        "prefix": prefix_state,
                        "global_lock": lock_state,
                    },
                }
                late_cpu_attempts.append(accepted)
                break

            emit(
                "final_preflight_ok",
                node=node,
                cpus=cpus,
                late_cpu_attempts=late_cpu_attempts,
                cpu_state=cpu_state,
                prefix_state=prefix_state,
                global_lock=lock_state,
                command_contract={
                    "prefix": PREFIX,
                    "interval": [LOWER, UPPER],
                    "tol": 1e-9,
                    "residual_gate": 1e-7,
                    "heartbeat_seconds": HEARTBEAT_SECONDS,
                    "watchdog_seconds": WATCHDOG_SECONDS,
                    "cpu_count": CPU_COUNT,
                    "late_cpu_selection_attempt_limit": LATE_CPU_SELECTION_ATTEMPTS,
                    "recovery_of_prefix": RECOVERY_OF_PREFIX,
                    "recovery_of_run_id": RECOVERY_OF_RUN_ID,
                    "selection_policy": SELECTION_POLICY,
                },
            )
            if not launch:
                emit(
                    "preflight_only_complete",
                    launch_performed=False,
                    selected_node=node,
                    selected_cpus=cpus,
                    bundle_dir=bundle_dir,
                    late_cpu_attempts=late_cpu_attempts,
                )
                return 0

            launched = launch_direct(session, node, cpus, run_id, bundle, bundle_dir)
            emit("direct_launch_accepted", **launched)
            heartbeat = wait_heartbeat(session, node, contender, cpus, launched)
            post = singleton_audit(
                session,
                "post",
                node=node,
                run_id=run_id,
                bundle_dir=bundle_dir,
            )
            if post["node_queues"][node]:
                raise SafetyError(f"scheduler acquired selected node: {post['node_queues'][node]}")
            global_lock_audit(session, contender, expected_available=False)
            post_prefix = prefix_audit(session, node, run_id, expect_claim=True)
            runner = heartbeat.get("runner") or {}
            emit(
                "first_heartbeat_verified",
                run_id=run_id,
                node=node,
                supervisor_pid=launched["pid"],
                supervisor_start_ticks=launched["start_ticks"],
                time_wrapper_pid=runner.get("time_wrapper_pid"),
                time_wrapper_start_ticks=runner.get("time_wrapper_start_ticks"),
                python_solver_pid=runner.get("python_solver_pid"),
                python_solver_start_ticks=runner.get("python_solver_start_ticks"),
                cpu_set=cpus,
                launch_script_sha256=launched["launch_script_sha256"],
                launch_intent=launched["launch_intent"],
                heartbeat=heartbeat.get("heartbeat"),
                prefix_state=post_prefix,
                success_gate={
                    "solver_exit_status": 0,
                    "relative_residual_max_at_most": 1e-7,
                    "tol": 1e-9,
                    "canonical_json_published_last": True,
                    "watchdog_seconds": WATCHDOG_SECONDS,
                },
            )
            return 0
    except UnknownActiveError as exc:
        emit(
            "dispatch_unknown_active",
            state="UNKNOWN_ACTIVE",
            automatic_retry_forbidden=True,
            run_id=run_id,
            prefix=PREFIX,
            error=str(exc),
        )
        return 2
    except KeyboardInterrupt:
        if launched is not None:
            emit(
                "dispatcher_interrupted_after_launch",
                run_may_still_be_active=True,
                launch_receipt=launched,
            )
        raise
    except Exception as exc:
        fields: dict[str, object] = {
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        if launched is not None:
            fields["run_may_still_be_active"] = True
            fields["launch_receipt"] = launched
        emit("dispatch_failed", **fields)
        return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--launch",
        action="store_true",
        help=(
            "Launch the fixed P0 slice only after every preflight passes, then "
            "wait for its first 300-second heartbeat. The default does not launch."
        ),
    )
    return execute(launch=parser.parse_args().launch)


if __name__ == "__main__":
    sys.exit(main())
