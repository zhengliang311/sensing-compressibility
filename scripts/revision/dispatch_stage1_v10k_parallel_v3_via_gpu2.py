"""Fail-closed bounded-parallel dispatcher for one Stage 1 V10k interval.

One persistent Paramiko connection is kept through the first available authorized
jump (GPU2, then GPU1, then 311linux) to the HPC login. Failover ends before any
remote command is issued; commands are never replayed through another jump. The
default mode performs every preflight but does not start science; --launch is
the sole launch switch. Different intervals may run on different CPU nodes,
but each node admits at most one V10k. Passwords come only from environment.
"""

from __future__ import annotations

import argparse
import ast
import base64
import csv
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
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import paramiko
from deploy_stage2_masked_st_transformer_unified_to_hpc import (
    env_secret,
)

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
EXPECTED_PARAMIKO_VERSION = "4.0.0"
RUNNER_REL = Path("scripts/revision/stage1_v10k_parallel_runner_v3.py")
SOLVER_REL = Path("scripts/revision/stage1_slepc_spectrum_slice.py")

GATEWAY = ("tf290q6n.zjz-service.cn", 23035, "erzhu419", "GPU2_PASSWORD")
HPC = ("202.197.46.16", 22, "zhengliang01", "HPC_PASSWORD")
JUMP_GATEWAYS = (
    ("GPU2", "gateway", *GATEWAY),
    ("GPU1", "gpu1", "tf290q6n.zjz-service.cn", 22916, "erzhu419", "GPU1_PASSWORD"),
    ("311linux", "linux311", "tf290q6n.zjz-service.cn", 24856, "zhengliang", "LINUX311_PASSWORD"),
)
EXPECTED_TRANSPORT_HOST_KEY_SHA256 = {
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
    # Prior operator known_hosts ED25519 records for the exact backup host/ports.
    "gpu1": "ff1d42349eebe0804c9dedacfd90c004c9b77d68d53c35796a727653ee1d8b8d",
    "linux311": "7a22bc5b3e746648b4048fc62c5cf10301df4ef162a856005e2a01f160b7e4a3",
}
EXPECTED_TRANSPORT_HOST_KEY_TYPE = "ssh-ed25519"
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
REMOTE_PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
PETSC_DIR = "/cm/shared/apps/petsc-3.14.0"
PETSC_ARCH = "test"
SLEPC_DIR = "/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2"
SLEPC_PYTHON = "/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current"

ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
CPU_NODES = tuple(f"node{number:03d}" for number in range(1, 7))
PREFIX = ""
RECOVERY_OF_PREFIX = ""
RECOVERY_OF_RUN_ID = ""
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
APPROVED_BATCH_ID = BATCH_ID
EXECUTION_PROTOCOL = "parallel_v3"
RESOURCE_LOCK_PROTOCOL = "one_v10k_per_node_plus_12_cpu_locks_v1"
SELECTION_POLICY = "parallel_v3_node001_node006_live_resource_rank"
LOWER, UPPER = 0.0, 0.0
CPU_COUNT = 12
MAX_CONCURRENT_EXECUTIONS = 3
PILOT_MAX_CONCURRENT_EXECUTIONS = 3
FULL_MAX_CONCURRENT_EXECUTIONS = 6
ADMISSION_HOLD_SECONDS = 1800
HEARTBEAT_SECONDS = 300
HEARTBEAT_DEADLINE_SECONDS = 900
WATCHDOG_SECONDS = 82800
PEER_HEARTBEAT_MAX_AGE_SECONDS = 900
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
GLOBAL_LOCK = ""
LEGACY_GLOBAL_LOCK = posixpath.join(REMOTE_ROOT, ".direct_locks/stage1_v10k.lock")
LEGACY_ORPHAN_BLOCK = posixpath.join(
    REMOTE_ROOT, ".direct_locks/stage1_v10k_orphan_block.json"
)
PARALLEL_ORPHAN_DIR = posixpath.join(
    REMOTE_ROOT, ".direct_locks/stage1_v10k_orphans"
)
ADMISSION_LOCK = posixpath.join(
    REMOTE_ROOT, ".direct_locks/stage1_v10k_admission_v3.lock"
)
TRANSITION_CLAIM_ROOT = posixpath.join(
    REMOTE_ROOT, ".direct_transition_claims/stage1_v10k"
)
TRANSITION_PREFIX_INDEX_ROOT = posixpath.join(
    REMOTE_ROOT, ".direct_transition_claims/stage1_v10k_by_prefix"
)
APPROVED_BATCH = LOCAL_ROOT / "configs/stage1_v10k_parallel_batch_20260901.csv"
APPROVED_BATCH_SHA256 = (
    "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
)
EVIDENCE_SCHEMA = "stage1_v10k_parallel_v3_evidence_v1"
TRANSITION_EVIDENCE_PATH: Path | None = None
TRANSITION_EVIDENCE_SHA256 = ""
TRANSITION_ID = ""
TRANSITION_GENERATION = 0
TRANSITION_EVIDENCE: dict[str, Any] = {}
LEGACY_RUN_ID = "p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b"
LEGACY_PREFIX = "all4_w10_10437500_10468750_recert_r2"
LEGACY_NODE = "node007"
LEGACY_INTERVAL = (1.04375, 1.046875)
LEGACY_RUNNER_SHA256 = "cc8db424a00bc58d0f3e0901172bcd9bdebf3a73da25cbf09789ebcf2a8b6cf4"
LEGACY_SOLVER_SHA256 = "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
LEGACY_MANIFEST_SHA256 = "112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc"
RECONCILED_PRE_SCIENCE_PREFIX = "all4_w10_10437500_10468750_recert_r1"
RECONCILED_PRE_SCIENCE_RUN_ID = (
    "p0_10437500_10468750_20260831T215742Z_6983d277"
)
RECONCILED_PRE_SCIENCE_NODE = "node004"
RECONCILED_PRE_SCIENCE_INTERVAL = (1.04375, 1.046875)
RECONCILED_PRE_SCIENCE_CPU_SET = (0, 1, 2, 3, 4, 5, 7, 8, 10, 11, 12, 13)
RECONCILED_PRE_SCIENCE_INTENT_SHA256 = (
    "7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000"
)
RECONCILED_PRE_SCIENCE_INTENT_BYTES = 950
RECONCILED_PRE_SCIENCE_STDOUT_SHA256 = (
    "30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392"
)
RECONCILED_PRE_SCIENCE_STDERR_SHA256 = (
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
)
RECONCILED_PRE_SCIENCE_STDOUT_BYTES = 1114
RECONCILED_PRE_SCIENCE_STDERR_BYTES = 0
V10K_PATTERN = re.compile(r"(?:slepc|v10k|s1.*slice|stage1.*slice)", re.IGNORECASE)
PREFIX_PATTERN = re.compile(r"all4_w10_([0-9]{8})_([0-9]{8})_recert_r([1-9][0-9]*)")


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


class TransportHostKeyMismatch(paramiko.SSHException):
    """Identity failure, never grounds for switching to another jump."""


class JumpChainUnavailable(paramiko.SSHException):
    """All authorized jumps failed before a remote command was issued."""

    def __init__(self, attempts: list[dict[str, str]]) -> None:
        self.attempts = tuple(dict(attempt) for attempt in attempts)
        summary = "; ".join(
            f"{attempt['gateway']}:{attempt['phase']}:{attempt['error_type']}"
            for attempt in attempts
        )
        super().__init__(f"authorized jump connections unavailable ({summary})")


class PinnedHostKeyPolicy(paramiko.MissingHostKeyPolicy):
    """Reject an SSH peer before authentication unless its key is pinned."""

    def __init__(self, label: str) -> None:
        if label not in EXPECTED_TRANSPORT_HOST_KEY_SHA256:
            raise SafetyError(f"unknown transport host-key label: {label}")
        self.label = label

    def missing_host_key(
        self,
        _client: paramiko.SSHClient,
        hostname: str,
        key: paramiko.PKey,
    ) -> None:
        observed_type = key.get_name()
        observed_sha256 = hashlib.sha256(key.asbytes()).hexdigest()
        expected_sha256 = EXPECTED_TRANSPORT_HOST_KEY_SHA256[self.label]
        if (
            observed_type != EXPECTED_TRANSPORT_HOST_KEY_TYPE
            or observed_sha256 != expected_sha256
        ):
            raise TransportHostKeyMismatch(
                "pinned SSH host key mismatch "
                f"label={self.label} host={hostname} type={observed_type} "
                f"sha256={observed_sha256}"
            )


def connect_pinned_client(
    host: str,
    port: int,
    user: str,
    password: str,
    *,
    label: str,
    sock: Any = None,
    timeout: int = 45,
) -> paramiko.SSHClient:
    """Connect only after Paramiko validates the negotiated key against a pin."""

    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(PinnedHostKeyPolicy(label))
    try:
        client.connect(
            host,
            port=port,
            username=user,
            password=password,
            timeout=timeout,
            banner_timeout=timeout,
            auth_timeout=timeout,
            look_for_keys=False,
            allow_agent=False,
            sock=sock,
        )
    except Exception:
        client.close()
        raise
    return client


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
    """Bounded jump establishment; the selected connection never replays commands."""

    def __init__(self) -> None:
        hpc_host, hpc_port, hpc_user, hpc_env = HPC
        # Resolve the complete human-supplied prerequisite before opening a socket.
        passwords = {jump[5]: env_secret(jump[5]) for jump in JUMP_GATEWAYS}
        hpc_password = env_secret(hpc_env)
        self.connection_attempts: list[dict[str, str]] = []
        self.hpc: paramiko.SSHClient | None = None
        for name, label, host, port, user, password_env in JUMP_GATEWAYS:
            gateway = None
            tunnel = None
            hpc = None
            phase = "gateway_connection"
            try:
                gateway = connect_pinned_client(
                    host, port, user, passwords[password_env], label=label,
                )
                transport = gateway.get_transport()
                if transport is None or not transport.is_active():
                    raise paramiko.SSHException(f"{name} transport is inactive")
                transport.set_keepalive(30)
                phase = "tunnel_open"
                tunnel = transport.open_channel(
                    "direct-tcpip", (hpc_host, hpc_port), ("127.0.0.1", 0),
                    timeout=45,
                )
                phase = "hpc_connection"
                hpc = connect_pinned_client(
                    hpc_host, hpc_port, hpc_user, hpc_password, label="hpc", sock=tunnel,
                )
                transport = hpc.get_transport()
                if transport is None or not transport.is_active():
                    raise paramiko.SSHException("HPC transport is inactive")
                transport.set_keepalive(30)
            except Exception as exc:
                if hpc is not None:
                    hpc.close()
                if tunnel is not None:
                    tunnel.close()
                if gateway is not None:
                    gateway.close()
                terminal = isinstance(exc, (
                    paramiko.AuthenticationException, paramiko.BadHostKeyException,
                    TransportHostKeyMismatch, paramiko.ChannelException,
                ))
                unavailable = isinstance(exc, (OSError, EOFError, paramiko.SSHException))
                self.connection_attempts.append({
                    "gateway": name, "phase": phase, "error_type": type(exc).__name__,
                    "outcome": "STOP" if terminal or not unavailable else "UNAVAILABLE",
                })
                if terminal or not unavailable:
                    raise
                continue
            self.gateway = gateway
            self.hpc = hpc
            self.selected_gateway = name
            self.connection_attempts.append({
                "gateway": name, "phase": "connected", "error_type": "", "outcome": "CONNECTED",
            })
            return
        raise JumpChainUnavailable(self.connection_attempts)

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

    def start_node_interactive(
        self, node: str, command: str, timeout: int = 120
    ) -> tuple[paramiko.ChannelFile, paramiko.ChannelFile, paramiko.ChannelFile]:
        if self.hpc is None:
            raise SafetyError("HPC connection is closed")
        return self.hpc.exec_command(self.wrap_node(node, command), timeout=timeout)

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
    "legacy_orphan_block_exists": (
        root / ".direct_locks/stage1_v10k_orphan_block.json"
    ).exists(),
    "parallel_orphans": sorted(
        item.name
        for item in (root / ".direct_locks/stage1_v10k_orphans").glob("*.json")
    ) if (root / ".direct_locks/stage1_v10k_orphans").is_dir() else [],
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
        or "stage1_v10k_parallel_runner_v3.py" in command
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


GLOBAL_PARALLEL_INTENT_AUDIT = r"""
import base64, hashlib, json, sys
from pathlib import Path
root = Path(sys.argv[1])
expected_active = json.loads(base64.b64decode(sys.argv[2], validate=True))
legacy_run_id, legacy_prefix = sys.argv[3:5]
reconciled = json.loads(base64.b64decode(sys.argv[5], validate=True))
process_observation = json.loads(base64.b64decode(sys.argv[6], validate=True))
active = set(expected_active)
records = []
unresolved = []
seen_run_ids = set()
seen_prefixes = set()
reconciled_seen = 0
intent_root = root / ".direct_launch_intents/stage1_v10k"


def present(path):
    return path.exists() or path.is_symlink()


def digest(path):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, None, type(exc).__name__
    return len(raw), hashlib.sha256(raw).hexdigest(), None


def exact_logical_path(path):
    try:
        return str(path.resolve(strict=False)) == str(path)
    except OSError:
        return False


def reconcile_pre_science(path, raw, intent):
    errors = []
    prefix = reconciled.get("prefix")
    run_id = reconciled.get("run_id")
    expected_nodes = {"node%03d" % value for value in range(1, 8)}
    if (
        not isinstance(process_observation, dict)
        or set(process_observation) != expected_nodes
        or any(not isinstance(value, list) for value in process_observation.values())
        or any(value for value in process_observation.values())
    ):
        errors.append("reconciled_process_absence_not_proven")
    if (
        path.is_symlink()
        or not path.is_file()
        or path.name != str(prefix) + ".json"
        or not exact_logical_path(path)
    ):
        errors.append("reconciled_intent_path_or_type_mismatch")
    if (
        intent_root.is_symlink()
        or not intent_root.is_dir()
        or not exact_logical_path(intent_root)
    ):
        errors.append("reconciled_intent_root_mismatch")
    if (
        len(raw) != reconciled.get("intent_bytes")
        or hashlib.sha256(raw).hexdigest() != reconciled.get("intent_sha256")
    ):
        errors.append("reconciled_intent_sha256_mismatch")
    expected_identity = {
        "state": "LAUNCH_INTENT",
        "run_id": run_id,
        "prefix": prefix,
        "interval": reconciled.get("interval"),
        "node": reconciled.get("node"),
        "cpu_set": reconciled.get("cpu_set"),
        "automatic_retry_forbidden": True,
    }
    observed_identity = {key: intent.get(key) for key in expected_identity}
    if observed_identity != expected_identity:
        errors.append("reconciled_intent_identity_mismatch")
    dispatch_root = root / ".direct_dispatches/stage1_v10k"
    dispatch_dir = dispatch_root / str(run_id)
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    if (
        dispatch_root.is_symlink()
        or not dispatch_root.is_dir()
        or not exact_logical_path(dispatch_root)
    ):
        errors.append("reconciled_dispatch_root_mismatch")
    if (
        dispatch_dir.is_symlink()
        or not dispatch_dir.is_dir()
        or not exact_logical_path(dispatch_dir)
    ):
        errors.append("reconciled_dispatch_directory_mismatch")
    stdout_size, stdout_sha256, stdout_error = digest(stdout_path)
    stderr_size, stderr_sha256, stderr_error = digest(stderr_path)
    if (
        stdout_path.is_symlink()
        or not stdout_path.is_file()
        or not exact_logical_path(stdout_path)
        or stdout_error is not None
        or stdout_size != reconciled.get("stdout_bytes")
        or stdout_sha256 != reconciled.get("stdout_sha256")
    ):
        errors.append("reconciled_supervisor_stdout_mismatch")
    if (
        stderr_path.is_symlink()
        or not stderr_path.is_file()
        or not exact_logical_path(stderr_path)
        or stderr_error is not None
        or stderr_size != reconciled.get("stderr_bytes")
        or stderr_sha256 != reconciled.get("stderr_sha256")
    ):
        errors.append("reconciled_supervisor_stderr_mismatch")
    run_root = root / ".direct_runs/stage1_v10k"
    claim_root = root / ".direct_claims/stage1_v10k"
    run_dir = run_root / str(run_id)
    claim_dir = claim_root / str(prefix)
    if (
        run_root.is_symlink()
        or (run_root.exists() and not run_root.is_dir())
        or not exact_logical_path(run_root)
    ):
        errors.append("reconciled_run_root_mismatch")
    if (
        claim_root.is_symlink()
        or (claim_root.exists() and not claim_root.is_dir())
        or not exact_logical_path(claim_root)
    ):
        errors.append("reconciled_claim_root_mismatch")
    if present(run_dir) or not exact_logical_path(run_dir):
        errors.append("reconciled_run_directory_present")
    if present(claim_dir) or not exact_logical_path(claim_dir):
        errors.append("reconciled_prefix_claim_present")
    result_dir = (
        root / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
        "v10k_slepc_slices_r2"
    )
    canonical_matches = []
    if (
        result_dir.is_symlink()
        or not result_dir.is_dir()
        or not exact_logical_path(result_dir)
    ):
        errors.append("reconciled_result_directory_mismatch")
    else:
        try:
            canonical_matches = sorted(
                item.name for item in result_dir.iterdir()
                if item.name.startswith(str(prefix))
                or item.name.startswith("." + str(prefix))
            )
        except OSError as exc:
            errors.append("reconciled_result_directory_" + type(exc).__name__)
    if canonical_matches:
        errors.append("reconciled_canonical_artifact_present")
    return {
        "path": str(path),
        "run_id": run_id,
        "prefix": prefix,
        "state": "reconciled_pre_science_attempt" if not errors else "unresolved",
        "intent_sha256": hashlib.sha256(raw).hexdigest(),
        "stdout_sha256": stdout_sha256,
        "stderr_sha256": stderr_sha256,
        "run_dir_present": present(run_dir),
        "claim_dir_present": present(claim_dir),
        "canonical_matches": canonical_matches,
        "process_observation": process_observation,
        "errors": errors,
    }


for path in sorted(intent_root.glob("*.json")) if intent_root.is_dir() else []:
    try:
        raw = path.read_bytes()
        intent = json.loads(raw)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        unresolved.append({"path": str(path), "error": type(exc).__name__})
        continue
    if not isinstance(intent, dict):
        unresolved.append({"path": str(path), "error": "intent_not_object"})
        continue
    run_id = str(intent.get("run_id", ""))
    prefix = str(intent.get("prefix", ""))
    if run_id == legacy_run_id and prefix == legacy_prefix:
        continue
    if (
        path.name == str(reconciled.get("prefix")) + ".json"
        or run_id == reconciled.get("run_id")
        or prefix == reconciled.get("prefix")
    ):
        reconciled_seen += 1
        record = reconcile_pre_science(path, raw, intent)
        records.append(record)
        if record["state"] != "reconciled_pre_science_attempt":
            unresolved.append({
                "path": str(path), "run_id": run_id, "prefix": prefix,
                "error": "pre_science_attempt_reconciliation_failed",
                "details": record["errors"],
            })
        continue
    if (
        intent.get("execution_protocol") != "parallel_v3"
        or intent.get("execution_policy") != "bounded_parallel_v3_one_v10k_per_node"
    ):
        unresolved.append({
            "path": str(path), "run_id": run_id, "prefix": prefix,
            "error": "unknown_stage1_launch_intent_protocol",
        })
        continue
    if (
        not run_id or not prefix or path.stem != prefix
        or run_id in seen_run_ids or prefix in seen_prefixes
    ):
        unresolved.append({
            "path": str(path), "run_id": run_id, "prefix": prefix,
            "error": "invalid_or_duplicate_intent_identity",
        })
        continue
    seen_run_ids.add(run_id)
    seen_prefixes.add(prefix)
    if run_id in expected_active:
        expected = expected_active[run_id]
        fields = {
            "prefix": prefix,
            "node": intent.get("node"),
            "cpu_set": intent.get("cpu_set"),
            "interval": intent.get("interval"),
            "transition_id": intent.get("transition_id"),
            "transition_evidence_sha256": intent.get("transition_evidence_sha256"),
            "transition_generation": intent.get("transition_generation"),
            "transition_claim_path": intent.get("transition_claim_path"),
            "transition_claim_payload_sha256": intent.get(
                "transition_claim_payload_sha256"
            ),
            "maximum_concurrent_executions": intent.get(
                "maximum_concurrent_executions"
            ),
        }
        if fields != expected:
            unresolved.append({
                "path": str(path), "run_id": run_id, "prefix": prefix,
                "error": "active_intent_identity_mismatch",
                "observed": fields, "expected": expected,
            })
            continue
    exit_path = root / ".direct_runs/stage1_v10k" / run_id / "exit.json"
    exit_record = None
    exit_error = None
    if exit_path.is_file():
        try:
            exit_record = json.loads(exit_path.read_text())
        except (OSError, ValueError) as exc:
            exit_error = type(exc).__name__
        if not isinstance(exit_record, dict):
            exit_error = exit_error or "exit_not_object"
        elif (
            exit_record.get("run_id") != run_id
            or exit_record.get("execution_protocol") != "parallel_v3"
            or exit_record.get("resource_lock_protocol")
               != "one_v10k_per_node_plus_12_cpu_locks_v1"
            or not isinstance(exit_record.get("status"), str)
            or not isinstance(exit_record.get("finished_at"), str)
            or not isinstance(exit_record.get("exit_code"), int)
        ):
            exit_error = "exit_identity_or_schema_mismatch"
        elif (exit_record.get("status") == "complete") != (
            exit_record.get("exit_code") == 0
        ):
            exit_error = "terminal_status_exit_code_mismatch"
    if exit_error is not None or (run_id in active and exit_path.is_file()):
        state = "unresolved"
    elif run_id in active:
        state = "active"
    elif exit_record is not None and exit_error is None:
        state = "terminal"
    else:
        state = "unresolved"
    record = {
        "path": str(path), "run_id": run_id, "prefix": prefix,
        "state": state, "exit_exists": exit_path.is_file(),
        "exit_status": exit_record.get("status") if isinstance(exit_record, dict) else None,
        "exit_error": exit_error,
    }
    records.append(record)
    if state == "unresolved":
        unresolved.append(record)
for run_id in sorted(active - seen_run_ids):
    unresolved.append({
        "run_id": run_id, "error": "active_peer_without_launch_intent",
        "expected": expected_active[run_id],
    })
if reconciled_seen != 1:
    unresolved.append({
        "error": "reconciled_pre_science_intent_count_mismatch",
        "observed": reconciled_seen,
        "expected": 1,
        "prefix": reconciled.get("prefix"),
        "run_id": reconciled.get("run_id"),
    })
print(json.dumps({"records": records, "unresolved": unresolved}, sort_keys=True))
if unresolved:
    raise SystemExit(61)
"""


GLOBAL_TRANSITION_CLAIM_AUDIT = r"""
import base64, hashlib, json, re, sys
from decimal import Decimal, InvalidOperation
from pathlib import Path

root = Path(sys.argv[1])
expected = json.loads(base64.b64decode(sys.argv[2], validate=True))
allowed_current = json.loads(base64.b64decode(sys.argv[3], validate=True))
legacy_run_id, legacy_prefix = sys.argv[4:6]
reconciled = json.loads(base64.b64decode(sys.argv[6], validate=True))
process_observation = json.loads(base64.b64decode(sys.argv[7], validate=True))
if expected is not None and not isinstance(expected, dict):
    raise RuntimeError("expected transition-evidence run map is invalid")
if not isinstance(allowed_current, dict):
    raise RuntimeError("allowed-current run map is invalid")

hash_pattern = re.compile(r"[0-9a-f]{64}")
prefix_pattern = re.compile(
    r"all4_w10_([0-9]{8})_([0-9]{8})_recert_r([1-9][0-9]*)"
)
run_pattern = re.compile(
    r"pv3_[0-9]{8}_[0-9]{8}_[0-9]{8}T[0-9]{6}Z_[0-9a-f]{8}"
)
active_states = {
    "launch_intent_created", "running", "running_first_heartbeat_verified"
}
terminal_states = {"terminal_success", "terminal_failure"}
intent_root = root / ".direct_launch_intents/stage1_v10k"
claim_root = root / ".direct_transition_claims/stage1_v10k"
index_root = root / ".direct_transition_claims/stage1_v10k_by_prefix"
run_root = root / ".direct_runs/stage1_v10k"
records = []
unresolved = []
reconciled_seen = 0


def issue(error, **fields):
    unresolved.append({"error": error, **fields})


def files(directory, label):
    if directory.is_symlink():
        issue("audit_root_is_symlink", label=label, path=str(directory))
        return []
    if not directory.exists():
        return []
    if not directory.is_dir():
        issue("audit_root_is_not_directory", label=label, path=str(directory))
        return []
    try:
        children = sorted(directory.iterdir(), key=lambda value: value.name)
    except OSError as exc:
        issue("audit_root_unreadable", label=label, path=str(directory),
              detail=type(exc).__name__)
        return []
    result = []
    for path in children:
        if path.is_symlink() or not path.is_file() or path.suffix != ".json":
            issue("unexpected_or_unsafe_audit_entry", label=label, path=str(path))
            continue
        result.append(path)
    return result


def read_object(path, label):
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        issue("invalid_json_record", label=label, path=str(path),
              detail=type(exc).__name__)
        return None
    if not isinstance(value, dict):
        issue("json_record_not_object", label=label, path=str(path))
        return None
    return raw, hashlib.sha256(raw).hexdigest(), value


def valid_interval(prefix, interval):
    match = prefix_pattern.fullmatch(prefix)
    if match is None or not isinstance(interval, list) or len(interval) != 2:
        return False
    try:
        observed = tuple(Decimal(str(value)) for value in interval)
    except InvalidOperation:
        return False
    encoded = (
        Decimal(match.group(1)) / Decimal(10000000),
        Decimal(match.group(2)) / Decimal(10000000),
    )
    return observed == encoded and observed[0].is_finite() and observed[0] < observed[1]


def present(path):
    return path.exists() or path.is_symlink()


def digest(path):
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, None, type(exc).__name__
    return len(raw), hashlib.sha256(raw).hexdigest(), None


def exact_logical_path(path):
    try:
        return str(path.resolve(strict=False)) == str(path)
    except OSError:
        return False


def reconcile_pre_science(path, raw, intent):
    errors = []
    prefix = reconciled.get("prefix")
    run_id = reconciled.get("run_id")
    expected_nodes = {"node%03d" % value for value in range(1, 8)}
    if (
        not isinstance(process_observation, dict)
        or set(process_observation) != expected_nodes
        or any(not isinstance(value, list) for value in process_observation.values())
        or any(value for value in process_observation.values())
    ):
        errors.append("reconciled_process_absence_not_proven")
    if path.name != str(prefix) + ".json" or not exact_logical_path(path):
        errors.append("reconciled_intent_path_mismatch")
    if (
        intent_root.is_symlink()
        or not intent_root.is_dir()
        or not exact_logical_path(intent_root)
    ):
        errors.append("reconciled_intent_root_mismatch")
    if (
        len(raw) != reconciled.get("intent_bytes")
        or hashlib.sha256(raw).hexdigest() != reconciled.get("intent_sha256")
    ):
        errors.append("reconciled_intent_sha256_mismatch")
    expected_identity = {
        "state": "LAUNCH_INTENT",
        "run_id": run_id,
        "prefix": prefix,
        "interval": reconciled.get("interval"),
        "node": reconciled.get("node"),
        "cpu_set": reconciled.get("cpu_set"),
        "automatic_retry_forbidden": True,
    }
    if {key: intent.get(key) for key in expected_identity} != expected_identity:
        errors.append("reconciled_intent_identity_mismatch")
    dispatch_root = root / ".direct_dispatches/stage1_v10k"
    dispatch_dir = dispatch_root / str(run_id)
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    if (
        dispatch_root.is_symlink()
        or not dispatch_root.is_dir()
        or not exact_logical_path(dispatch_root)
    ):
        errors.append("reconciled_dispatch_root_mismatch")
    if (
        dispatch_dir.is_symlink()
        or not dispatch_dir.is_dir()
        or not exact_logical_path(dispatch_dir)
    ):
        errors.append("reconciled_dispatch_directory_mismatch")
    stdout_size, stdout_sha256, stdout_error = digest(stdout_path)
    stderr_size, stderr_sha256, stderr_error = digest(stderr_path)
    if (
        stdout_path.is_symlink()
        or not stdout_path.is_file()
        or not exact_logical_path(stdout_path)
        or stdout_error is not None
        or stdout_size != reconciled.get("stdout_bytes")
        or stdout_sha256 != reconciled.get("stdout_sha256")
    ):
        errors.append("reconciled_supervisor_stdout_mismatch")
    if (
        stderr_path.is_symlink()
        or not stderr_path.is_file()
        or not exact_logical_path(stderr_path)
        or stderr_error is not None
        or stderr_size != reconciled.get("stderr_bytes")
        or stderr_sha256 != reconciled.get("stderr_sha256")
    ):
        errors.append("reconciled_supervisor_stderr_mismatch")
    run_root = root / ".direct_runs/stage1_v10k"
    claim_root = root / ".direct_claims/stage1_v10k"
    run_dir = run_root / str(run_id)
    claim_dir = claim_root / str(prefix)
    if (
        run_root.is_symlink()
        or (run_root.exists() and not run_root.is_dir())
        or not exact_logical_path(run_root)
    ):
        errors.append("reconciled_run_root_mismatch")
    if (
        claim_root.is_symlink()
        or (claim_root.exists() and not claim_root.is_dir())
        or not exact_logical_path(claim_root)
    ):
        errors.append("reconciled_claim_root_mismatch")
    if present(run_dir) or not exact_logical_path(run_dir):
        errors.append("reconciled_run_directory_present")
    if present(claim_dir) or not exact_logical_path(claim_dir):
        errors.append("reconciled_prefix_claim_present")
    result_dir = (
        root / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
        "v10k_slepc_slices_r2"
    )
    canonical_matches = []
    if (
        result_dir.is_symlink()
        or not result_dir.is_dir()
        or not exact_logical_path(result_dir)
    ):
        errors.append("reconciled_result_directory_mismatch")
    else:
        try:
            canonical_matches = sorted(
                item.name for item in result_dir.iterdir()
                if item.name.startswith(str(prefix))
                or item.name.startswith("." + str(prefix))
            )
        except OSError as exc:
            errors.append("reconciled_result_directory_" + type(exc).__name__)
    if canonical_matches:
        errors.append("reconciled_canonical_artifact_present")
    return {
        "path": str(path),
        "run_id": run_id,
        "prefix": prefix,
        "state": "reconciled_pre_science_attempt" if not errors else "unresolved",
        "intent_sha256": hashlib.sha256(raw).hexdigest(),
        "stdout_sha256": stdout_sha256,
        "stderr_sha256": stderr_sha256,
        "run_dir_present": present(run_dir),
        "claim_dir_present": present(claim_dir),
        "canonical_matches": canonical_matches,
        "process_observation": process_observation,
        "errors": errors,
    }


intents = {}
transitions = {}
for path in files(intent_root, "launch_intent"):
    parsed = read_object(path, "launch_intent")
    if parsed is None:
        continue
    raw, intent_sha256, intent = parsed
    run_id = intent.get("run_id")
    prefix = intent.get("prefix")
    if run_id == legacy_run_id and prefix == legacy_prefix:
        continue
    if (
        path.name == str(reconciled.get("prefix")) + ".json"
        or run_id == reconciled.get("run_id")
        or prefix == reconciled.get("prefix")
    ):
        reconciled_seen += 1
        record = reconcile_pre_science(path, raw, intent)
        records.append(record)
        if record["state"] != "reconciled_pre_science_attempt":
            issue(
                "pre_science_attempt_reconciliation_failed",
                path=str(path), run_id=run_id, prefix=prefix,
                details=record["errors"],
            )
        continue
    cpu_set = intent.get("cpu_set")
    transition_id = intent.get("transition_id")
    claim_path = claim_root / (str(transition_id) + ".json")
    index_path = index_root / (str(prefix) + ".json")
    valid = bool(
        isinstance(prefix, str)
        and prefix_pattern.fullmatch(prefix)
        and path.name == prefix + ".json"
        and isinstance(run_id, str)
        and run_pattern.fullmatch(run_id)
        and intent.get("execution_protocol") == "parallel_v3"
        and intent.get("execution_policy")
            == "bounded_parallel_v3_one_v10k_per_node"
        and intent.get("resource_lock_protocol")
            == "one_v10k_per_node_plus_12_cpu_locks_v1"
        and intent.get("automatic_retry_forbidden") is True
        and intent.get("batch_id") == "stage1_v10k_parallel_v3_20260901"
        and intent.get("approved_batch_sha256")
            == "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
        and isinstance(transition_id, str)
        and hash_pattern.fullmatch(transition_id)
        and isinstance(intent.get("transition_evidence_sha256"), str)
        and hash_pattern.fullmatch(intent["transition_evidence_sha256"])
        and type(intent.get("transition_generation")) is int
        and intent["transition_generation"] > 0
        and isinstance(intent.get("transition_claim_payload_sha256"), str)
        and hash_pattern.fullmatch(intent["transition_claim_payload_sha256"])
        and intent.get("transition_claim_path") == str(claim_path)
        and intent.get("transition_claim_prefix_index_path") == str(index_path)
        and intent.get("node") in {
            "node001", "node002", "node003", "node004", "node005", "node006"
        }
        and isinstance(cpu_set, list)
        and len(cpu_set) == 12
        and all(type(cpu) is int and cpu >= 0 for cpu in cpu_set)
        and cpu_set == sorted(set(cpu_set))
        and intent.get("maximum_concurrent_executions") in {3, 6}
        and valid_interval(prefix, intent.get("interval"))
    )
    if not valid:
        issue("invalid_parallel_launch_intent", path=str(path),
              run_id=run_id, prefix=prefix)
        continue
    if prefix in intents or run_id in {value["run_id"] for value in intents.values()}:
        issue("duplicate_launch_intent_identity", path=str(path),
              run_id=run_id, prefix=prefix)
        continue
    if transition_id in transitions:
        issue("duplicate_transition_id", path=str(path),
              transition_id=transition_id, prefix=prefix)
        continue
    item = dict(intent)
    item["intent_path"] = str(path)
    item["intent_sha256"] = intent_sha256
    intents[prefix] = item
    transitions[transition_id] = prefix

if reconciled_seen != 1:
    issue(
        "reconciled_pre_science_intent_count_mismatch",
        observed=reconciled_seen, expected=1,
        prefix=reconciled.get("prefix"), run_id=reconciled.get("run_id"),
    )

claims = {}
for path in files(claim_root, "transition_claim"):
    parsed = read_object(path, "transition_claim")
    if parsed is None:
        continue
    raw, sha256, payload = parsed
    transition_id = payload.get("transition_id")
    if (
        not isinstance(transition_id, str)
        or not hash_pattern.fullmatch(transition_id)
        or path.name != transition_id + ".json"
        or transition_id in claims
    ):
        issue("invalid_or_duplicate_transition_claim_identity", path=str(path),
              transition_id=transition_id)
        continue
    claims[transition_id] = {"path": str(path), "raw": raw,
                             "sha256": sha256, "payload": payload}

indexes = {}
for path in files(index_root, "transition_prefix_index"):
    parsed = read_object(path, "transition_prefix_index")
    if parsed is None:
        continue
    raw, sha256, payload = parsed
    prefix = payload.get("prefix")
    if (
        not isinstance(prefix, str)
        or not prefix_pattern.fullmatch(prefix)
        or path.name != prefix + ".json"
        or prefix in indexes
    ):
        issue("invalid_or_duplicate_transition_prefix_index", path=str(path),
              prefix=prefix)
        continue
    indexes[prefix] = {"path": str(path), "raw": raw,
                       "sha256": sha256, "payload": payload}

if set(claims) != set(transitions):
    issue("intent_transition_claim_set_mismatch",
          intent_transition_ids=sorted(transitions), claim_transition_ids=sorted(claims))
if set(indexes) != set(intents):
    issue("intent_prefix_index_set_mismatch",
          intent_prefixes=sorted(intents), index_prefixes=sorted(indexes))

for prefix, intent in sorted(intents.items()):
    transition_id = intent["transition_id"]
    claim = claims.get(transition_id)
    index = indexes.get(prefix)
    if claim is None or index is None:
        continue
    expected_claim = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": transition_id,
        "transition_evidence_sha256": intent["transition_evidence_sha256"],
        "transition_generation": intent["transition_generation"],
        "batch_id": intent["batch_id"],
        "approved_batch_sha256": intent["approved_batch_sha256"],
        "prefix": prefix,
        "interval": intent["interval"],
        "run_id": intent["run_id"],
        "node": intent["node"],
        "cpu_set": intent["cpu_set"],
        "maximum_concurrent_executions": intent["maximum_concurrent_executions"],
        "execution_protocol": intent["execution_protocol"],
        "execution_policy": intent["execution_policy"],
        "resource_lock_protocol": intent["resource_lock_protocol"],
        "transition_claim_path": intent["transition_claim_path"],
        "transition_claim_prefix_index_path":
            intent["transition_claim_prefix_index_path"],
        "automatic_retry_forbidden": True,
    }
    payload = claim["payload"]
    mismatches = {
        key: {"claim": payload.get(key), "intent": value}
        for key, value in expected_claim.items()
        if payload.get(key) != value
    }
    if (
        claim["raw"] != index["raw"]
        or claim["sha256"] != index["sha256"]
        or claim["sha256"] != intent["transition_claim_payload_sha256"]
        or index["path"] != intent["transition_claim_prefix_index_path"]
        or claim["path"] != intent["transition_claim_path"]
        or not isinstance(payload.get("claimed_at_utc"), str)
        or not payload["claimed_at_utc"]
        or not isinstance(payload.get("transition_facts_sha256"), str)
        or not hash_pattern.fullmatch(payload["transition_facts_sha256"])
        or mismatches
    ):
        issue("claim_index_intent_identity_mismatch", prefix=prefix,
              run_id=intent["run_id"], transition_id=transition_id,
              mismatches=mismatches, claim_sha256=claim["sha256"],
              index_sha256=index["sha256"],
              expected_sha256=intent["transition_claim_payload_sha256"])

# Reverse-link every parallel-v3 run directory, including a run whose intent vanished.
run_directories = {}
if run_root.is_symlink():
    issue("audit_root_is_symlink", label="run_root", path=str(run_root))
elif run_root.exists() and not run_root.is_dir():
    issue("audit_root_is_not_directory", label="run_root", path=str(run_root))
elif run_root.is_dir():
    try:
        run_children = sorted(run_root.iterdir(), key=lambda value: value.name)
    except OSError as exc:
        issue("audit_root_unreadable", label="run_root", path=str(run_root),
              detail=type(exc).__name__)
        run_children = []
    for path in run_children:
        if run_pattern.fullmatch(path.name):
            if path.is_symlink() or not path.is_dir():
                issue("unsafe_parallel_run_directory", path=str(path))
            else:
                run_directories[path.name] = path

intent_run_ids = {intent["run_id"] for intent in intents.values()}
if set(run_directories) - intent_run_ids:
    issue("parallel_run_directory_without_intent",
          run_ids=sorted(set(run_directories) - intent_run_ids))

expected_prefixes = set(expected) if expected is not None else None
allowed_prefixes = set(allowed_current)
if expected_prefixes is not None:
    if expected_prefixes & allowed_prefixes:
        issue("evidence_and_allowed_current_overlap",
              prefixes=sorted(expected_prefixes & allowed_prefixes))
    if set(intents) != expected_prefixes | allowed_prefixes:
        issue("intent_evidence_set_mismatch", intent_prefixes=sorted(intents),
              evidence_prefixes=sorted(expected_prefixes),
              allowed_current_prefixes=sorted(allowed_prefixes))
elif allowed_prefixes:
    issue("allowed_current_requires_transition_evidence",
          allowed_current_prefixes=sorted(allowed_prefixes))

for prefix, intent in sorted(intents.items()):
    run_id = intent["run_id"]
    evidence_record = expected.get(prefix) if expected is not None else None
    if evidence_record is not None:
        if (
            not isinstance(evidence_record, dict)
            or evidence_record.get("run_id") != run_id
            or evidence_record.get("state") not in active_states | terminal_states
        ):
            issue("intent_evidence_identity_mismatch", prefix=prefix,
                  run_id=run_id, evidence=evidence_record)
            evidence_state = None
        else:
            evidence_state = evidence_record["state"]
    elif prefix in allowed_current:
        evidence_state = "allowed_current"
        if allowed_current.get(prefix) != run_id:
            issue("allowed_current_identity_mismatch", prefix=prefix,
                  run_id=run_id, allowed_run_id=allowed_current.get(prefix))
    else:
        evidence_state = None

    run_dir = run_directories.get(run_id)
    exit_path = (run_dir or (run_root / run_id)) / "exit.json"
    exit_record = None
    if exit_path.is_symlink():
        issue("terminal_exit_is_symlink", prefix=prefix, run_id=run_id,
              path=str(exit_path))
    elif exit_path.exists():
        if not exit_path.is_file():
            issue("terminal_exit_is_not_file", prefix=prefix, run_id=run_id,
                  path=str(exit_path))
        else:
            parsed = read_object(exit_path, "terminal_exit")
            if parsed is not None:
                _, _, exit_record = parsed
                if (
                    exit_record.get("run_id") != run_id
                    or exit_record.get("execution_protocol") != "parallel_v3"
                    or exit_record.get("resource_lock_protocol")
                        != "one_v10k_per_node_plus_12_cpu_locks_v1"
                    or not isinstance(exit_record.get("status"), str)
                    or type(exit_record.get("exit_code")) is not int
                    or not isinstance(exit_record.get("finished_at"), str)
                    or (exit_record.get("status") == "complete")
                        != (exit_record.get("exit_code") == 0)
                ):
                    issue("invalid_terminal_exit_identity", prefix=prefix,
                          run_id=run_id, path=str(exit_path))
                    exit_record = None
    if evidence_state in active_states or evidence_state == "allowed_current":
        if exit_path.exists() or exit_path.is_symlink():
            issue("active_evidence_has_terminal_exit", prefix=prefix, run_id=run_id,
                  state=evidence_state)
    elif evidence_state == "terminal_success":
        if exit_record is None or exit_record.get("status") != "complete":
            issue("terminal_success_exit_mismatch", prefix=prefix, run_id=run_id)
    elif evidence_state == "terminal_failure":
        if exit_record is None or exit_record.get("status") == "complete":
            issue("terminal_failure_exit_mismatch", prefix=prefix, run_id=run_id)
    records.append({
        "prefix": prefix, "run_id": run_id,
        "transition_id": intent["transition_id"],
        "intent_sha256": intent["intent_sha256"],
        "claim_sha256": claims.get(intent["transition_id"], {}).get("sha256"),
        "evidence_state": evidence_state,
        "exit_exists": exit_path.exists() or exit_path.is_symlink(),
    })

print(json.dumps({"records": records, "unresolved": unresolved}, sort_keys=True))
if unresolved:
    raise SystemExit(62)
"""


TRANSITION_REMOTE_TERMINAL_AUDIT = r"""
import base64, fcntl, hashlib, json, math, os, sys
from pathlib import Path
root = Path(sys.argv[1])
result_dir = Path(sys.argv[2])
legacy_lock = Path(sys.argv[3])
legacy_orphan = Path(sys.argv[4])
parallel_orphan_dir = Path(sys.argv[5])
records = json.loads(base64.b64decode(sys.argv[6], validate=True))
legacy_lock_expectation = sys.argv[7]

def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()

def read_json(path):
    try:
        value = json.loads(path.read_text())
    except (OSError, ValueError) as exc:
        raise RuntimeError("invalid JSON %s: %s" % (path, type(exc).__name__)) from exc
    if not isinstance(value, dict):
        raise RuntimeError("JSON is not an object: %s" % path)
    return value

if not legacy_lock.is_file():
    raise RuntimeError("legacy global lock path is absent")
fd = os.open(legacy_lock, os.O_WRONLY | os.O_APPEND)
try:
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        legacy_lock_available = False
    else:
        legacy_lock_available = True
finally:
    os.close(fd)
if legacy_lock_expectation not in {"available", "held"}:
    raise RuntimeError("legacy lock expectation is invalid")
if legacy_lock_available != (legacy_lock_expectation == "available"):
    raise RuntimeError(
        "legacy global lock state differs: expected %s available=%s"
        % (legacy_lock_expectation, legacy_lock_available)
    )
if legacy_orphan.exists():
    raise RuntimeError("legacy orphan block exists")
parallel_orphans = []
if parallel_orphan_dir.is_dir():
    parallel_orphans = sorted(str(path) for path in parallel_orphan_dir.glob("*.json"))
if parallel_orphans:
    raise RuntimeError("parallel orphan markers exist: %s" % parallel_orphans)

audited = []
for record in records:
    prefix = record["prefix"]
    run_id = record["run_id"]
    state = record["state"]
    run_dir = root / ".direct_runs/stage1_v10k" / run_id
    dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
    exit_path = run_dir / "exit.json"
    exit_record = read_json(exit_path)
    if exit_record.get("run_id") != run_id:
        raise RuntimeError("terminal run_id differs: %s" % run_id)
    exit_sha256 = digest(exit_path)
    if exit_sha256 != record["terminal_record_sha256"]:
        raise RuntimeError("terminal record SHA256 differs: %s" % run_id)
    if record.get("execution_protocol") == "parallel_v3" and (
        exit_record.get("execution_protocol") != "parallel_v3"
        or exit_record.get("resource_lock_protocol")
           != "one_v10k_per_node_plus_12_cpu_locks_v1"
    ):
        raise RuntimeError("parallel terminal protocol differs: %s" % run_id)
    paths = {
        "json": result_dir / (prefix + ".json"),
        "npz": result_dir / (prefix + ".npz"),
        "time": result_dir / (prefix + ".time.txt"),
        "log": dispatch_dir / "supervisor.stdout.log",
    }
    if state == "terminal_success":
        if exit_record.get("status") != "complete" or exit_record.get("exit_code") != 0:
            raise RuntimeError("success exit contract differs: %s" % run_id)
        metadata = read_json(paths["json"])
        interval = [float(value) for value in metadata.get("interval", [])]
        expected_interval = [float(value) for value in record["interval"]]
        residual = float(metadata.get("relative_residual_max", math.nan))
        if (
            interval != expected_interval
            or float(metadata.get("tol", math.nan)) != 1.0e-9
            or float(metadata.get("max_relative_residual_allowed", math.nan)) != 1.0e-7
            or not math.isfinite(residual)
            or residual > 1.0e-7
            or int(metadata.get("n_eigenpairs", 0)) <= 0
            or int(metadata.get("eps_converged_reason", 0)) <= 0
        ):
            raise RuntimeError("scientific terminal gate differs: %s" % run_id)
        hashes = {}
        for name, path in paths.items():
            if not path.is_file() or path.stat().st_size <= 0:
                raise RuntimeError("terminal artifact missing: %s" % path)
            hashes[name] = digest(path)
        if hashes != record["remote_sha256"]:
            raise RuntimeError("remote artifact SHA256 differs: %s" % run_id)
        for stderr_path in (
            run_dir / "solver.stderr.log",
            dispatch_dir / "supervisor.stderr.log",
        ):
            if not stderr_path.is_file() or stderr_path.stat().st_size != 0:
                raise RuntimeError("terminal stderr is absent or nonempty: %s" % stderr_path)
    elif state == "terminal_failure":
        if exit_record.get("status") == "complete" or exit_record.get("exit_code") in (None, 0):
            raise RuntimeError("failure exit contract differs: %s" % run_id)
        if any(path.is_file() for name, path in paths.items() if name != "log"):
            raise RuntimeError("failed run published canonical science: %s" % run_id)
        hashes = {}
    else:
        raise RuntimeError("invalid terminal state: %s" % state)
    audited.append({
        "prefix": prefix, "run_id": run_id, "state": state,
        "exit_sha256": exit_sha256, "artifact_sha256": hashes,
        "exit_status": exit_record.get("status"),
        "exit_code": exit_record.get("exit_code"),
    })
print(json.dumps({
    "legacy_lock_expectation": legacy_lock_expectation,
    "legacy_lock_available": legacy_lock_available,
    "legacy_orphan_absent": True,
    "parallel_orphans_absent": True,
    "records": audited,
}, sort_keys=True))
"""


TRANSITION_CLAIM = r"""
import base64, hashlib, json, os, sys
from pathlib import Path
claim_path = Path(sys.argv[1])
prefix_index_path = Path(sys.argv[2])
payload_bytes = base64.b64decode(sys.argv[3], validate=True)
expected_sha256 = sys.argv[4]
if hashlib.sha256(payload_bytes).hexdigest() != expected_sha256:
    raise RuntimeError("transition claim payload SHA256 differs")
payload = json.loads(payload_bytes)
if not isinstance(payload, dict) or payload.get("state") != "TRANSITION_CLAIMED":
    raise RuntimeError("transition claim payload is invalid")
if (
    payload.get("transition_claim_path") != str(claim_path)
    or payload.get("transition_claim_prefix_index_path") != str(prefix_index_path)
):
    raise RuntimeError("transition claim durable paths differ")

def create_exclusive(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.parent.is_symlink() or not path.parent.is_dir():
        raise RuntimeError("transition claim parent is unsafe: %s" % path.parent)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb", closefd=False) as stream:
            stream.write(payload_bytes)
            stream.flush()
            os.fsync(stream.fileno())
        parent_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    finally:
        os.close(fd)

# Prefix ownership is consumed first.  If the second O_EXCL operation fails,
# the surviving prefix index is intentionally a fail-closed orphan.
create_exclusive(prefix_index_path)
create_exclusive(claim_path)
claim_actual = claim_path.read_bytes()
index_actual = prefix_index_path.read_bytes()
print(json.dumps({
    "created": True, "path": str(claim_path),
    "prefix_index_path": str(prefix_index_path),
    "payload_sha256": hashlib.sha256(claim_actual).hexdigest(),
    "prefix_index_sha256": hashlib.sha256(index_actual).hexdigest(),
    "payload": json.loads(claim_actual),
    "prefix_index_payload": json.loads(index_actual),
}, sort_keys=True))
"""


TRANSITION_CLAIM_READ = r"""
import hashlib, json, sys
from pathlib import Path

def read(path):
    exists = path.exists() or path.is_symlink()
    payload = None
    error = None
    sha256 = None
    if path.is_symlink():
        error = "symlink"
    elif path.is_file():
        try:
            raw = path.read_bytes()
            payload = json.loads(raw)
            sha256 = hashlib.sha256(raw).hexdigest()
        except (OSError, ValueError) as exc:
            error = type(exc).__name__
    elif exists:
        error = "not_file"
    return {
        "path": str(path), "exists": exists, "sha256": sha256,
        "payload": payload, "error": error,
    }

claim = read(Path(sys.argv[1]))
prefix_index = read(Path(sys.argv[2]))
print(json.dumps({
    "claim": claim,
    "prefix_index": prefix_index,
    "any_exists": claim["exists"] or prefix_index["exists"],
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


LOCK_SET_HELD_AUDIT = r"""
import base64, fcntl, json, os, stat, sys
paths = json.loads(base64.b64decode(sys.argv[1], validate=True))
if not isinstance(paths, list) or len(paths) != 13 or len(set(paths)) != 13:
    raise RuntimeError("legacy lock-set path contract is invalid")
records = []
for path in paths:
    if not isinstance(path, str):
        raise RuntimeError("legacy lock path is invalid")
    info = os.lstat(path)
    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("legacy lock path is not a regular file: %s" % path)
    flags = os.O_WRONLY | os.O_APPEND
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(path, flags)
    try:
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise RuntimeError("legacy lock inode changed: %s" % path)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            held = True
        else:
            held = False
        records.append({
            "path": path, "held": held,
            "device": int(opened.st_dev), "inode": int(opened.st_ino),
        })
    finally:
        os.close(fd)
if any(not record["held"] for record in records):
    print(json.dumps({"records": records}, sort_keys=True))
    raise SystemExit(45)
print(json.dumps({"records": records}, sort_keys=True))
"""


ADMISSION_HOLDER = r"""
import fcntl, json, os, select, sys
path, token, seconds = sys.argv[1], sys.argv[2], int(sys.argv[3])
os.makedirs(os.path.dirname(path), exist_ok=True)
fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
try:
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print(json.dumps({"state": "blocked", "token": token}, sort_keys=True), flush=True)
    raise SystemExit(45)
info = os.fstat(fd)
print(json.dumps({
    "state": "held", "token": token, "inode": int(info.st_ino),
    "seconds": seconds,
}, sort_keys=True), flush=True)
ready, _, _ = select.select([sys.stdin], [], [], seconds)
reason = "timeout"
if ready:
    request = sys.stdin.readline().strip()
    if request != "release " + token:
        print(json.dumps({
            "state": "invalid_release", "token": token, "request": request,
        }, sort_keys=True), flush=True)
        os.close(fd)
        raise SystemExit(46)
    reason = "controller_release"
print(json.dumps({
    "state": "released", "token": token, "reason": reason,
}, sort_keys=True), flush=True)
os.close(fd)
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
import hashlib, json, os, sys
from pathlib import Path
root, run_id, supervisor_pid = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
run_dir = root / ".direct_runs/stage1_v10k" / run_id

def read_json(path):
    if not path.is_file():
        return None, {"path": str(path), "exists": False, "parse_error": None, "sha256": None}
    try:
        raw = path.read_bytes()
        value = json.loads(raw)
    except (OSError, ValueError) as exc:
        return None, {
            "path": str(path), "exists": True,
            "parse_error": type(exc).__name__, "sha256": None,
        }
    return value, {
        "path": str(path), "exists": True, "parse_error": None,
        "sha256": hashlib.sha256(raw).hexdigest(),
    }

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

receipt, receipt_status = read_json(run_dir / "receipt.json")
runner, runner_status = read_json(run_dir / "runner.json")
exit_record, exit_status = read_json(run_dir / "exit.json")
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
    "json_status": {
        "receipt": receipt_status, "runner": runner_status, "exit": exit_status,
    },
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
    if literals.get("EXECUTION_PROTOCOL") != EXECUTION_PROTOCOL:
        raise SafetyError("runner execution protocol changed")
    if literals.get("RESOURCE_LOCK_PROTOCOL") != RESOURCE_LOCK_PROTOCOL:
        raise SafetyError("runner resource-lock protocol changed")
    if literals.get("BATCH_ID") != APPROVED_BATCH_ID:
        raise SafetyError("runner batch identity changed")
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
    pattern = (
        r"([s]tage1_slepc_spectrum_slice[.]py|"
        r"[s]tage1_v10k_(direct|parallel)_runner(_v3)?[.]py)"
    )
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


def _process_argument(argv: list[str], name: str) -> str:
    try:
        index = argv.index(name)
        return argv[index + 1]
    except (ValueError, IndexError) as exc:
        raise SafetyError(f"peer runner misses {name}: {argv}") from exc


def _authorized_peer(
    session: Session,
    node: str,
    lines: list[str],
) -> dict[str, Any]:
    joined = "\n".join(lines)
    legacy = node == LEGACY_NODE and LEGACY_RUN_ID in joined
    runner_name = (
        "stage1_v10k_direct_runner.py" if legacy else RUNNER_REL.name
    )
    runner_lines = [line for line in lines if runner_name in line]
    if len(runner_lines) != 1:
        raise SafetyError(f"unknown or duplicate V10k runner on {node}: {lines}")
    fields = shlex.split(runner_lines[0])
    if not fields or not fields[0].isdigit():
        raise SafetyError(f"peer runner PID is invalid on {node}: {runner_lines[0]}")
    supervisor_pid = int(fields[0])
    argv = fields[1:]
    peer_run_id = _process_argument(argv, "--run-id")
    peer_prefix = _process_argument(argv, "--prefix")
    peer_node = _process_argument(argv, "--expected-node")
    cpu_spec = _process_argument(argv, "--cpu-set")
    peer_lower = float(_process_argument(argv, "--lower"))
    peer_upper = float(_process_argument(argv, "--upper"))
    cpus = tuple(sorted(int(value) for value in cpu_spec.split(",")))
    peer_transition_id: str | None = None
    peer_transition_evidence_sha256: str | None = None
    peer_transition_generation: int | None = None
    peer_transition_claim_path: str | None = None
    peer_transition_claim_payload_sha256: str | None = None
    peer_capacity: int | None = None
    if peer_node != node or len(cpus) != CPU_COUNT or len(set(cpus)) != CPU_COUNT:
        raise SafetyError(f"peer node/CPU contract is invalid: {runner_lines[0]}")
    if legacy:
        if peer_run_id != LEGACY_RUN_ID or peer_prefix != LEGACY_PREFIX:
            raise SafetyError(f"legacy peer identity differs: {runner_lines[0]}")
        expected_first_lock = LEGACY_GLOBAL_LOCK
    else:
        if not peer_run_id.startswith("pv3_") or PREFIX_PATTERN.fullmatch(peer_prefix) is None:
            raise SafetyError(f"parallel peer identity differs: {runner_lines[0]}")
        if _process_argument(argv, "--execution-protocol") != EXECUTION_PROTOCOL:
            raise SafetyError(f"parallel peer protocol differs: {runner_lines[0]}")
        peer_transition_id = _process_argument(argv, "--transition-id")
        peer_transition_evidence_sha256 = _process_argument(
            argv,
            "--transition-evidence-sha256",
        )
        peer_transition_generation = int(
            _process_argument(argv, "--transition-generation")
        )
        peer_transition_claim_path = _process_argument(argv, "--transition-claim-path")
        peer_transition_claim_payload_sha256 = _process_argument(
            argv,
            "--transition-claim-payload-sha256",
        )
        peer_capacity = int(_process_argument(argv, "--max-concurrent-executions"))
        if (
            re.fullmatch(r"[0-9a-f]{64}", peer_transition_id) is None
            or re.fullmatch(r"[0-9a-f]{64}", peer_transition_evidence_sha256) is None
            or re.fullmatch(r"[0-9a-f]{64}", peer_transition_claim_payload_sha256)
            is None
            or peer_transition_generation <= 0
            or peer_capacity not in {
                PILOT_MAX_CONCURRENT_EXECUTIONS,
                FULL_MAX_CONCURRENT_EXECUTIONS,
            }
            or _process_argument(argv, "--batch-id") != APPROVED_BATCH_ID
            or peer_transition_claim_path
            != posixpath.join(
                REMOTE_ROOT,
                ".direct_transition_claims/stage1_v10k",
                f"{peer_transition_id}.json",
            )
        ):
            raise SafetyError(f"parallel peer transition identity differs: {runner_lines[0]}")
        if node not in CPU_NODES:
            raise SafetyError(f"parallel peer is outside CPU nodes: {node}")
        expected_first_lock = posixpath.join(
            REMOTE_ROOT, ".direct_locks/resources", f"{node}.v10k.lock"
        )
    if any(peer_run_id not in line for line in lines):
        raise SafetyError(f"peer process group has mixed run IDs on {node}: {lines}")
    payload = live_probe(session, node, peer_run_id, supervisor_pid)
    json_status = payload.get("json_status") or {}
    for label in ("receipt", "runner"):
        status = json_status.get(label) or {}
        if status.get("exists") is not True or status.get("parse_error") is not None:
            raise SafetyError(f"peer {label} JSON is absent or invalid on {node}: {status}")
    exit_status = json_status.get("exit") or {}
    if exit_status.get("exists") is True or exit_status.get("parse_error") is not None:
        raise SafetyError(f"active peer has an exit record on {node}: {exit_status}")
    receipt = payload.get("receipt") or {}
    runner = payload.get("runner") or {}
    heartbeat = payload.get("heartbeat") or {}
    if payload.get("exit") is not None:
        raise SafetyError(f"peer already has a parsed exit record on {node}: {payload['exit']}")
    if not peer_lower < peer_upper:
        raise SafetyError(f"peer interval is invalid on {node}: {peer_lower}, {peer_upper}")
    if (
        float(receipt.get("lower", float("nan"))) != peer_lower
        or float(receipt.get("upper", float("nan"))) != peer_upper
    ):
        raise SafetyError(f"peer interval receipt differs on {node}: {receipt}")
    expected_runner_sha = (
        LEGACY_RUNNER_SHA256
        if legacy
        else hashlib.sha256((LOCAL_ROOT / RUNNER_REL).read_bytes()).hexdigest()
    )
    expected_solver_sha = (
        LEGACY_SOLVER_SHA256
        if legacy
        else hashlib.sha256((LOCAL_ROOT / SOLVER_REL).read_bytes()).hexdigest()
    )
    dependency_sha = receipt.get("dependency_sha256") or {}
    if (
        receipt.get("runner_sha256") != expected_runner_sha
        or dependency_sha.get(f"bundle/{SOLVER_REL.name}") != expected_solver_sha
    ):
        raise SafetyError(f"peer executable hashes differ on {node}: {receipt}")
    if not legacy and (
        receipt.get("execution_protocol") != EXECUTION_PROTOCOL
        or receipt.get("resource_lock_protocol") != RESOURCE_LOCK_PROTOCOL
        or runner.get("execution_protocol") != EXECUTION_PROTOCOL
        or runner.get("resource_lock_protocol") != RESOURCE_LOCK_PROTOCOL
        or heartbeat.get("execution_protocol") != EXECUTION_PROTOCOL
        or heartbeat.get("resource_lock_protocol") != RESOURCE_LOCK_PROTOCOL
        or receipt.get("transition_id") != peer_transition_id
        or runner.get("transition_id") != peer_transition_id
        or heartbeat.get("transition_id") != peer_transition_id
        or receipt.get("transition_evidence_sha256")
        != peer_transition_evidence_sha256
        or runner.get("transition_evidence_sha256")
        != peer_transition_evidence_sha256
        or heartbeat.get("transition_evidence_sha256")
        != peer_transition_evidence_sha256
        or int(receipt.get("transition_generation", -1))
        != peer_transition_generation
        or int(runner.get("transition_generation", -1))
        != peer_transition_generation
        or int(heartbeat.get("transition_generation", -1))
        != peer_transition_generation
        or receipt.get("transition_claim_path") != peer_transition_claim_path
        or runner.get("transition_claim_path") != peer_transition_claim_path
        or receipt.get("transition_claim_payload_sha256")
        != peer_transition_claim_payload_sha256
        or runner.get("transition_claim_payload_sha256")
        != peer_transition_claim_payload_sha256
        or int(receipt.get("maximum_concurrent_executions", -1)) != peer_capacity
        or int(runner.get("maximum_concurrent_executions", -1)) != peer_capacity
        or int(heartbeat.get("maximum_concurrent_executions", -1)) != peer_capacity
    ):
        raise SafetyError(f"parallel peer durable protocol differs on {node}: {payload}")
    if (
        receipt.get("run_id") != peer_run_id
        or receipt.get("node") != node
        or heartbeat.get("run_id") != peer_run_id
        or (not legacy and runner.get("run_id") != peer_run_id)
    ):
        raise SafetyError(f"peer durable identity is incomplete on {node}: {payload}")
    timestamp = str(heartbeat.get("timestamp_utc", ""))
    try:
        heartbeat_time = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SafetyError(f"peer heartbeat timestamp is invalid on {node}: {timestamp}") from exc
    heartbeat_age = (datetime.now(UTC) - heartbeat_time).total_seconds()
    if heartbeat_age < -120 or heartbeat_age > PEER_HEARTBEAT_MAX_AGE_SECONDS:
        raise SafetyError(f"peer heartbeat is stale on {node}: age={heartbeat_age}")
    supervisor = payload.get("supervisor") or {}
    if (
        supervisor.get("argv") != argv
        or int(supervisor.get("start_ticks", -1))
        != int(receipt.get("supervisor_start_ticks", -2))
        or payload.get("boot_id") != receipt.get("boot_id")
    ):
        raise SafetyError(f"peer supervisor identity differs on {node}: {supervisor}")
    if (
        int(runner.get("time_wrapper_pid", -1)) <= 0
        or int(runner.get("python_solver_pid", -1)) <= 0
        or int(runner.get("computation_pgid", -1))
        != int(runner.get("time_wrapper_pid", -2))
        or int(runner.get("computation_sid", -1))
        != int(runner.get("time_wrapper_pid", -2))
    ):
        raise SafetyError(f"peer runner process identity differs on {node}: {runner}")
    if int(receipt.get("supervisor_pid", -1)) != supervisor_pid:
        raise SafetyError(f"peer supervisor PID differs on {node}")
    if tuple(receipt.get("cpu_set", ())) != cpus:
        raise SafetyError(f"peer CPU receipt differs on {node}")
    locks = runner.get("inherited_lock_fds")
    expected_paths = [expected_first_lock] + [
        posixpath.join(
            REMOTE_ROOT,
            ".direct_locks/resources",
            f"{node}.cpu{cpu:03d}.lock",
        )
        for cpu in cpus
    ]
    if (
        not isinstance(locks, list)
        or len(locks) != 13
        or [str(item.get("path")) for item in locks] != expected_paths
    ):
        raise SafetyError(f"peer 13-lock contract differs on {node}: {locks}")
    lock_keys = {(int(item["device"]), int(item["inode"])) for item in locks}
    if len(lock_keys) != 13 or locks != receipt.get("inherited_lock_fds"):
        raise SafetyError(f"peer lock identities are not unique/durable on {node}")
    time_wrapper = payload.get("time_wrapper") or {}
    python_solver = payload.get("python_solver") or {}
    for label in ("supervisor", "time_wrapper", "python_solver"):
        process = payload.get(label) or {}
        if not process.get("alive") or tuple(process.get("affinity", ())) != cpus:
            raise SafetyError(f"peer {label} identity/affinity differs on {node}: {process}")
        evidence = process.get("lock_fds")
        if (
            not isinstance(evidence, list)
            or len(evidence) != 13
            or any(
                not item.get("matches") or not item.get("path_matches")
                for item in evidence
            )
        ):
            raise SafetyError(f"peer {label} lock evidence differs on {node}")
    wrapper_pid = int(runner["time_wrapper_pid"])
    solver_pid = int(runner["python_solver_pid"])
    scanned_pids: set[int] = set()
    for line in lines:
        parsed = shlex.split(line)
        if not parsed or not parsed[0].isdigit():
            raise SafetyError(f"peer process-scan PID is invalid on {node}: {line}")
        scanned_pids.add(int(parsed[0]))
    expected_pids = {supervisor_pid, wrapper_pid, solver_pid}
    if len(lines) != 3 or scanned_pids != expected_pids:
        raise SafetyError(
            f"peer process scan is not the exact three-process chain on {node}: "
            f"observed={sorted(scanned_pids)} expected={sorted(expected_pids)} "
            f"lines={lines}"
        )
    if (
        int(time_wrapper.get("pid", -1)) != wrapper_pid
        or int(time_wrapper.get("start_ticks", -1))
        != int(runner.get("time_wrapper_start_ticks", -2))
        or int(time_wrapper.get("ppid", -1)) != supervisor_pid
        or int(time_wrapper.get("pgid", -1)) != wrapper_pid
        or int(time_wrapper.get("sid", -1)) != wrapper_pid
        or time_wrapper.get("argv") != runner.get("time_wrapper_argv")
        or int(python_solver.get("pid", -1)) != solver_pid
        or int(python_solver.get("start_ticks", -1))
        != int(runner.get("python_solver_start_ticks", -2))
        or int(python_solver.get("ppid", -1)) != wrapper_pid
        or int(python_solver.get("pgid", -1)) != wrapper_pid
        or int(python_solver.get("sid", -1)) != wrapper_pid
        or python_solver.get("argv") != runner.get("python_solver_argv")
    ):
        raise SafetyError(f"peer compute-chain identity differs on {node}: {payload}")
    members = payload.get("computation_group_members")
    if not isinstance(members, list) or {int(item["pid"]) for item in members} != {
        wrapper_pid,
        solver_pid,
    }:
        raise SafetyError(f"peer computation group differs on {node}: {members}")
    process_observation = {
        label: {
            "pid": process["pid"],
            "start_ticks": process["start_ticks"],
            "affinity": process["affinity"],
            "argv": process.get("argv"),
            "lock_fds": process.get("lock_fds"),
        }
        for label, process in (
            ("supervisor", supervisor),
            ("time_wrapper", time_wrapper),
            ("python_solver", python_solver),
        )
    }
    return {
        "node": node,
        "run_id": peer_run_id,
        "prefix": peer_prefix,
        "cpu_set": list(cpus),
        "legacy": legacy,
        "supervisor_pid": supervisor_pid,
        "supervisor_start_ticks": int(supervisor["start_ticks"]),
        "time_wrapper_pid": wrapper_pid,
        "time_wrapper_start_ticks": int(time_wrapper["start_ticks"]),
        "python_solver_pid": solver_pid,
        "python_solver_start_ticks": int(python_solver["start_ticks"]),
        "boot_id": payload.get("boot_id"),
        "heartbeat_utc": heartbeat.get("timestamp_utc"),
        "lower": peer_lower,
        "upper": peer_upper,
        "execution_protocol": "legacy_global_singleton" if legacy else EXECUTION_PROTOCOL,
        "transition_id": peer_transition_id,
        "transition_evidence_sha256": peer_transition_evidence_sha256,
        "transition_generation": peer_transition_generation,
        "transition_claim_path": peer_transition_claim_path,
        "transition_claim_payload_sha256": peer_transition_claim_payload_sha256,
        "maximum_concurrent_executions": peer_capacity,
        "heartbeat_age_seconds": heartbeat_age,
        "remote_process_observation": process_observation,
        "remote_heartbeat_observation": heartbeat,
    }


def singleton_audit(
    session: Session,
    phase: str,
    *,
    node: str | None = None,
    run_id: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    if phase not in {"pre", "post"}:
        raise SafetyError(f"invalid peer-audit phase: {phase}")
    queue, per_node = queue_snapshot(session)
    v10k_jobs = []
    for line in queue:
        fields = line.split("|", 5)
        if len(fields) >= 3 and V10K_PATTERN.search(fields[2]):
            v10k_jobs.append(line)
    if v10k_jobs:
        raise SafetyError(f"cluster-wide V10k queue conflict: {v10k_jobs}")
    processes = {candidate: process_scan(session, candidate) for candidate in ALL_NODES}
    peers = [
        _authorized_peer(session, candidate, lines)
        for candidate, lines in processes.items()
        if lines
    ]
    peer_nodes = [str(peer["node"]) for peer in peers]
    peer_run_ids = [str(peer["run_id"]) for peer in peers]
    peer_prefixes = [str(peer["prefix"]) for peer in peers]
    parallel_peers = [peer for peer in peers if peer.get("legacy") is not True]
    if (
        len(peer_nodes) != len(set(peer_nodes))
        or len(peer_run_ids) != len(set(peer_run_ids))
        or len(peer_prefixes) != len(set(peer_prefixes))
    ):
        raise SafetyError(f"duplicate peer node/run/prefix identity: {peers}")
    overlapping = [
        peer
        for peer in peers
        if (phase != "post" or peer["run_id"] != run_id)
        and max(float(peer["lower"]), LOWER) < min(float(peer["upper"]), UPPER)
    ]
    if overlapping:
        raise SafetyError(f"active peer interval overlaps target [{LOWER}, {UPPER}]: "
                          f"{overlapping}")
    reconciled_processes = reconciled_pre_science_process_observation(processes)
    intent_audit = global_parallel_intent_audit(
        session,
        peers,
        reconciled_process_observation=reconciled_processes,
    )
    transition_claim_audit = global_transition_claim_audit(
        session,
        allow_current_run_id=run_id if phase == "post" else None,
        reconciled_process_observation=reconciled_processes,
    )
    if phase == "pre" and len(parallel_peers) >= MAX_CONCURRENT_EXECUTIONS:
        raise SafetyError(
            f"parallel V10k capacity is full: {len(parallel_peers)} >= "
            f"{MAX_CONCURRENT_EXECUTIONS}"
        )
    if phase == "post":
        if node is None or run_id is None or bundle_dir is None:
            raise SafetyError("postlaunch peer identity is incomplete")
        matches = [
            peer for peer in peers
            if peer["node"] == node and peer["run_id"] == run_id
        ]
        if len(matches) != 1:
            raise SafetyError(f"launched peer is not uniquely registered: {peers}")
        if len(parallel_peers) > MAX_CONCURRENT_EXECUTIONS:
            raise SafetyError(f"parallel V10k capacity exceeded: {parallel_peers}")
    return {
        "queue": queue,
        "node_queues": per_node,
        "processes": processes,
        "peers": peers,
        "parallel_peers": parallel_peers,
        "occupied_nodes": peer_nodes,
        "parallel_intents": intent_audit,
        "transition_claims": transition_claim_audit,
    }


def reconciled_pre_science_spec() -> dict[str, Any]:
    """Return the one immutable, non-scientific predecessor reconciliation."""

    spec = {
        "prefix": RECONCILED_PRE_SCIENCE_PREFIX,
        "run_id": RECONCILED_PRE_SCIENCE_RUN_ID,
        "node": RECONCILED_PRE_SCIENCE_NODE,
        "interval": list(RECONCILED_PRE_SCIENCE_INTERVAL),
        "cpu_set": list(RECONCILED_PRE_SCIENCE_CPU_SET),
        "intent_sha256": RECONCILED_PRE_SCIENCE_INTENT_SHA256,
        "intent_bytes": RECONCILED_PRE_SCIENCE_INTENT_BYTES,
        "stdout_sha256": RECONCILED_PRE_SCIENCE_STDOUT_SHA256,
        "stderr_sha256": RECONCILED_PRE_SCIENCE_STDERR_SHA256,
        "stdout_bytes": RECONCILED_PRE_SCIENCE_STDOUT_BYTES,
        "stderr_bytes": RECONCILED_PRE_SCIENCE_STDERR_BYTES,
    }
    if (
        PREFIX_PATTERN.fullmatch(spec["prefix"]) is None
        or spec["run_id"]
        != "p0_10437500_10468750_20260831T215742Z_6983d277"
        or spec["node"] not in ALL_NODES
        or len(spec["cpu_set"]) != CPU_COUNT
        or spec["cpu_set"] != sorted(set(spec["cpu_set"]))
        or any(
            re.fullmatch(r"[0-9a-f]{64}", str(spec[key])) is None
            for key in ("intent_sha256", "stdout_sha256", "stderr_sha256")
        )
        or spec["intent_bytes"] != 950
        or spec["stdout_bytes"] != 1114
        or spec["stderr_bytes"] != 0
    ):
        raise SafetyError(f"pre-science reconciliation constants are invalid: {spec}")
    return spec


def reconciled_pre_science_process_observation(
    processes: dict[str, list[str]],
) -> dict[str, list[str]]:
    """Bind reconciliation to an all-node exact-identity process scan."""

    if set(processes) != set(ALL_NODES) or any(
        not isinstance(lines, list)
        or any(not isinstance(line, str) for line in lines)
        for lines in processes.values()
    ):
        raise SafetyError("pre-science all-node process observation is incomplete")
    matches = {
        node: [
            line
            for line in processes[node]
            if RECONCILED_PRE_SCIENCE_RUN_ID in line
            or RECONCILED_PRE_SCIENCE_PREFIX in line
        ]
        for node in ALL_NODES
    }
    if any(matches.values()):
        raise SafetyError(f"reconciled pre-science process identity is still live: {matches}")
    return matches


def global_parallel_intent_audit(
    session: Session,
    peers: list[dict[str, Any]],
    *,
    reconciled_process_observation: dict[str, list[str]],
) -> dict[str, Any]:
    expected_active = {
        str(peer["run_id"]): {
            "prefix": str(peer["prefix"]),
            "node": str(peer["node"]),
            "cpu_set": list(peer["cpu_set"]),
            "interval": [float(peer["lower"]), float(peer["upper"])],
            "transition_id": peer.get("transition_id"),
            "transition_evidence_sha256": peer.get("transition_evidence_sha256"),
            "transition_generation": peer.get("transition_generation"),
            "transition_claim_path": peer.get("transition_claim_path"),
            "transition_claim_payload_sha256": peer.get(
                "transition_claim_payload_sha256"
            ),
            "maximum_concurrent_executions": peer.get(
                "maximum_concurrent_executions"
            ),
        }
        for peer in peers
        if peer.get("legacy") is not True
    }
    encoded = base64.b64encode(
        json.dumps(expected_active, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    reconciled_encoded = base64.b64encode(
        json.dumps(
            reconciled_pre_science_spec(),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).decode("ascii")
    process_encoded = base64.b64encode(
        json.dumps(
            reconciled_process_observation,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).decode("ascii")
    result = session.login(
        python_command(
            GLOBAL_PARALLEL_INTENT_AUDIT,
            REMOTE_ROOT,
            encoded,
            LEGACY_RUN_ID,
            LEGACY_PREFIX,
            reconciled_encoded,
            process_encoded,
        ),
        timeout=60,
    ).require("global parallel-v3 launch-intent audit")
    return json_output(result.stdout, "global parallel-v3 launch-intent audit")


def transition_evidence_run_map() -> dict[str, dict[str, str]] | None:
    """Return the exact claimed-run set represented by immutable launch evidence."""

    if not TRANSITION_EVIDENCE:
        return None
    runs = TRANSITION_EVIDENCE.get("runs")
    if not isinstance(runs, dict):
        raise SafetyError("transition run evidence is not an object")
    allowed_states = {
        "launch_intent_created",
        "running",
        "running_first_heartbeat_verified",
        "terminal_success",
        "terminal_failure",
    }
    result: dict[str, dict[str, str]] = {}
    for prefix, record in runs.items():
        if not isinstance(prefix, str) or PREFIX_PATTERN.fullmatch(prefix) is None:
            raise SafetyError(f"transition evidence prefix is invalid: {prefix!r}")
        if not isinstance(record, dict):
            raise SafetyError(f"transition run evidence is invalid: {prefix}")
        state = record.get("state")
        if state not in allowed_states or record.get("unknown_active") is not False:
            raise SafetyError(
                f"transition run evidence is ambiguous for claim audit: {prefix}: {record}"
            )
        run_id = record.get("run_id")
        remote_identity = record.get("remote_identity")
        if not isinstance(run_id, str) and isinstance(remote_identity, dict):
            run_id = remote_identity.get("run_id")
        if (
            not isinstance(run_id, str)
            or re.fullmatch(
                r"pv3_[0-9]{8}_[0-9]{8}_[0-9]{8}T[0-9]{6}Z_[0-9a-f]{8}",
                run_id,
            )
            is None
        ):
            raise SafetyError(f"transition run ID is invalid for {prefix}: {run_id!r}")
        result[prefix] = {"run_id": run_id, "state": str(state)}
    return result


def global_transition_claim_audit(
    session: Session,
    *,
    allow_current_run_id: str | None = None,
    reconciled_process_observation: dict[str, list[str]],
) -> dict[str, Any]:
    """Audit intent/claim/prefix-index/exit/evidence links in both directions."""

    expected = transition_evidence_run_map()
    allowed_current: dict[str, str] = {}
    if allow_current_run_id is not None:
        if expected is None:
            raise SafetyError("postlaunch claim audit requires transition evidence")
        if (
            re.fullmatch(
                r"pv3_[0-9]{8}_[0-9]{8}_[0-9]{8}T[0-9]{6}Z_[0-9a-f]{8}",
                allow_current_run_id,
            )
            is None
        ):
            raise SafetyError(f"invalid current run ID for claim audit: {allow_current_run_id}")
        allowed_current[PREFIX] = allow_current_run_id
    expected_encoded = base64.b64encode(
        json.dumps(expected, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    current_encoded = base64.b64encode(
        json.dumps(allowed_current, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    reconciled_encoded = base64.b64encode(
        json.dumps(
            reconciled_pre_science_spec(),
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).decode("ascii")
    process_encoded = base64.b64encode(
        json.dumps(
            reconciled_process_observation,
            sort_keys=True,
            separators=(",", ":"),
        ).encode()
    ).decode("ascii")
    result = session.login(
        python_command(
            GLOBAL_TRANSITION_CLAIM_AUDIT,
            REMOTE_ROOT,
            expected_encoded,
            current_encoded,
            LEGACY_RUN_ID,
            LEGACY_PREFIX,
            reconciled_encoded,
            process_encoded,
        ),
        timeout=90,
    ).require("global transition-claim/intent/exit/evidence audit")
    return json_output(
        result.stdout,
        "global transition-claim/intent/exit/evidence audit",
    )


def validate_legacy_active_evidence(peers: list[dict[str, Any]]) -> dict[str, Any]:
    """Bind the one pinned legacy process chain to immutable transition evidence."""

    legacy_peers = [peer for peer in peers if peer.get("legacy") is True]
    if len(legacy_peers) != 1:
        raise SafetyError(f"active legacy peer is not unique: {legacy_peers}")
    peer = legacy_peers[0]
    if (
        peer.get("run_id") != LEGACY_RUN_ID
        or peer.get("prefix") != LEGACY_PREFIX
        or peer.get("node") != LEGACY_NODE
        or peer.get("execution_protocol") != "legacy_global_singleton"
        or [float(peer.get("lower", float("nan"))), float(peer.get("upper", float("nan")))]
        != list(LEGACY_INTERVAL)
    ):
        raise SafetyError(f"pinned active legacy identity differs: {peer}")
    cpu_set = peer.get("cpu_set")
    process_identity_keys = (
        "supervisor_pid",
        "supervisor_start_ticks",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
    )
    try:
        heartbeat_age = float(peer.get("heartbeat_age_seconds"))
    except (TypeError, ValueError) as exc:
        raise SafetyError("active legacy heartbeat age is absent") from exc
    if (
        not isinstance(cpu_set, list)
        or len(cpu_set) != CPU_COUNT
        or len(set(cpu_set)) != CPU_COUNT
        or any(type(cpu) is not int or cpu < 0 for cpu in cpu_set)
        or any(type(peer.get(key)) is not int or peer[key] <= 0 for key in process_identity_keys)
        or not isinstance(peer.get("boot_id"), str)
        or not peer["boot_id"]
        or heartbeat_age < -120
        or heartbeat_age > PEER_HEARTBEAT_MAX_AGE_SECONDS
        or any(
            peer.get(key) is not None
            for key in (
                "transition_id",
                "transition_evidence_sha256",
                "transition_generation",
                "transition_claim_path",
                "transition_claim_payload_sha256",
                "maximum_concurrent_executions",
            )
        )
    ):
        raise SafetyError(f"active legacy fixed process identity is invalid: {peer}")
    legacy = TRANSITION_EVIDENCE.get("legacy")
    if (
        not isinstance(legacy, dict)
        or legacy.get("prefix") != LEGACY_PREFIX
        or legacy.get("run_id") != LEGACY_RUN_ID
        or legacy.get("terminal_state") != "running_first_heartbeat_verified"
        or legacy.get("unknown_active") is not False
        or legacy.get("coexistence_verified") is not True
        or legacy.get("first_heartbeat_verified") is not True
        or legacy.get("double_sample_identity_verified") is not True
        or legacy.get("orphan_reconciled") is not True
    ):
        raise SafetyError(f"active legacy transition evidence is absent: {legacy}")
    interval = legacy.get("interval")
    try:
        evidence_interval = [float(value) for value in interval]
    except (TypeError, ValueError) as exc:
        raise SafetyError(f"legacy evidence interval is invalid: {interval}") from exc
    if evidence_interval != list(LEGACY_INTERVAL):
        raise SafetyError(f"legacy evidence interval differs: {interval}")
    identity = legacy.get("active_identity")
    if not isinstance(identity, dict):
        raise SafetyError("legacy active_identity evidence is absent")
    fixed_keys = (
        "run_id",
        "node",
        "cpu_set",
        "supervisor_pid",
        "supervisor_start_ticks",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
        "boot_id",
        "transition_id",
        "transition_evidence_sha256",
        "transition_generation",
        "transition_claim_path",
        "transition_claim_payload_sha256",
        "maximum_concurrent_executions",
    )
    if any(key not in identity for key in fixed_keys):
        raise SafetyError(f"legacy remote_identity fields are incomplete: {identity}")
    differences = {
        key: {"evidence": identity.get(key), "live": peer.get(key)}
        for key in fixed_keys
        if identity.get(key) != peer.get(key)
    }
    if differences:
        raise SafetyError(f"active legacy evidence differs from live peer: {differences}")
    evidence_processes = legacy.get("active_process_observation")
    if evidence_processes != peer.get("remote_process_observation"):
        raise SafetyError("active legacy process/lock evidence differs from live peer")
    evidence_heartbeat = identity.get("heartbeat_utc")
    live_heartbeat = peer.get("heartbeat_utc")
    if not isinstance(evidence_heartbeat, str) or not isinstance(live_heartbeat, str):
        raise SafetyError("active legacy heartbeat evidence is absent")
    try:
        evidence_time = datetime.fromisoformat(evidence_heartbeat.replace("Z", "+00:00"))
        live_time = datetime.fromisoformat(live_heartbeat.replace("Z", "+00:00"))
    except ValueError as exc:
        raise SafetyError("active legacy heartbeat evidence is invalid") from exc
    if live_time < evidence_time:
        raise SafetyError(
            f"active legacy heartbeat regressed: {live_heartbeat} < {evidence_heartbeat}"
        )
    evidence_heartbeat_record = legacy.get("active_heartbeat_observation")
    live_heartbeat_record = peer.get("remote_heartbeat_observation")
    heartbeat_keys = (
        "event",
        "run_id",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
    )
    if (
        not isinstance(evidence_heartbeat_record, dict)
        or not isinstance(live_heartbeat_record, dict)
        or evidence_heartbeat_record.get("timestamp_utc") != evidence_heartbeat
        or live_heartbeat_record.get("timestamp_utc") != live_heartbeat
        or any(
            evidence_heartbeat_record.get(key) != live_heartbeat_record.get(key)
            for key in heartbeat_keys
        )
        or evidence_heartbeat_record.get("event") != "heartbeat"
        or evidence_heartbeat_record.get("run_id") != LEGACY_RUN_ID
    ):
        raise SafetyError("active legacy heartbeat identity differs from live peer")
    return {
        "state": "active_legacy_exact_evidence_verified",
        "run_id": LEGACY_RUN_ID,
        "prefix": LEGACY_PREFIX,
        "node": LEGACY_NODE,
        "cpu_set": list(peer["cpu_set"]),
        "supervisor_pid": peer["supervisor_pid"],
        "supervisor_start_ticks": peer["supervisor_start_ticks"],
        "time_wrapper_pid": peer["time_wrapper_pid"],
        "time_wrapper_start_ticks": peer["time_wrapper_start_ticks"],
        "python_solver_pid": peer["python_solver_pid"],
        "python_solver_start_ticks": peer["python_solver_start_ticks"],
        "boot_id": peer["boot_id"],
        "evidence_heartbeat_utc": evidence_heartbeat,
        "live_heartbeat_utc": live_heartbeat,
    }


def legacy_lock_set_held_audit(
    session: Session,
    peer: dict[str, Any],
) -> dict[str, Any]:
    paths = [LEGACY_GLOBAL_LOCK] + [
        posixpath.join(
            REMOTE_ROOT,
            ".direct_locks/resources",
            f"{LEGACY_NODE}.cpu{int(cpu):03d}.lock",
        )
        for cpu in peer["cpu_set"]
    ]
    encoded = base64.b64encode(
        json.dumps(paths, separators=(",", ":")).encode()
    ).decode("ascii")
    result = session.node(
        LEGACY_NODE,
        python_command(LOCK_SET_HELD_AUDIT, encoded),
        timeout=60,
    ).require("active legacy 13-lock held audit")
    payload = json_output(result.stdout, "active legacy 13-lock held audit")
    records = payload.get("records")
    if (
        not isinstance(records, list)
        or len(records) != 13
        or [record.get("path") for record in records] != paths
        or any(record.get("held") is not True for record in records)
    ):
        raise SafetyError(f"active legacy 13-lock held audit differs: {payload}")
    return payload


def enforce_legacy_transition(
    session: Session,
    *,
    launch: bool,
    peers: list[dict[str, Any]],
) -> dict[str, Any]:
    legacy_peers = [peer for peer in peers if peer.get("legacy") is True]
    if not legacy_peers:
        legacy = TRANSITION_EVIDENCE.get("legacy")
        if (
            launch
            and isinstance(legacy, dict)
            and legacy.get("terminal_state") == "running_first_heartbeat_verified"
        ):
            raise SafetyError("legacy evidence is active but no live legacy peer exists")
        return {"state": "legacy_not_active"}
    if not launch:
        return {
            "state": "legacy_live_preflight_only",
            "run_id": legacy_peers[0].get("run_id") if len(legacy_peers) == 1 else None,
        }
    identity = validate_legacy_active_evidence(peers)
    locks = legacy_lock_set_held_audit(session, legacy_peers[0])
    return {**identity, "locks": locks}


def transition_terminal_records() -> list[dict[str, Any]]:
    """Extract only machine-verifiable terminal records from the launch evidence."""

    if not TRANSITION_EVIDENCE:
        raise SafetyError("transition evidence is absent")
    records: list[dict[str, Any]] = []
    legacy = TRANSITION_EVIDENCE.get("legacy")
    if not isinstance(legacy, dict):
        raise SafetyError("legacy transition evidence is absent")
    if legacy.get("terminal_state") == "success":
        legacy_record = dict(legacy)
        legacy_record["state"] = "terminal_success"
        legacy_record["execution_protocol"] = "legacy_global_singleton"
        records.append(legacy_record)
    elif not (
        legacy.get("terminal_state") == "running_first_heartbeat_verified"
        and legacy.get("unknown_active") is False
        and isinstance(legacy.get("active_identity"), dict)
    ):
        raise SafetyError("legacy evidence is neither terminal success nor exact active")
    runs = TRANSITION_EVIDENCE.get("runs")
    if not isinstance(runs, dict):
        raise SafetyError("transition run evidence is not an object")
    for prefix, record in sorted(runs.items()):
        if not isinstance(record, dict):
            raise SafetyError(f"transition run evidence is invalid: {prefix}")
        if record.get("state") not in {"terminal_success", "terminal_failure"}:
            continue
        item = dict(record)
        item.setdefault("prefix", prefix)
        item["execution_protocol"] = EXECUTION_PROTOCOL
        records.append(item)
    for record in records:
        prefix = record.get("prefix")
        run_id = record.get("run_id")
        interval = record.get("interval")
        terminal_sha = record.get("terminal_record_sha256")
        if (
            not isinstance(prefix, str)
            or PREFIX_PATTERN.fullmatch(prefix) is None
            or not isinstance(run_id, str)
            or not run_id
            or not isinstance(interval, list)
            or len(interval) != 2
            or not isinstance(terminal_sha, str)
            or re.fullmatch(r"[0-9a-f]{64}", terminal_sha) is None
        ):
            raise SafetyError(f"terminal evidence identity is incomplete: {record}")
        if record["state"] == "terminal_success":
            hashes = record.get("remote_sha256")
            if (
                not isinstance(hashes, dict)
                or set(hashes) != {"json", "npz", "time", "log"}
                or any(
                    not isinstance(value, str)
                    or re.fullmatch(r"[0-9a-f]{64}", value) is None
                    for value in hashes.values()
                )
            ):
                raise SafetyError(f"terminal remote hashes are incomplete: {record}")
    return records


def validate_local_terminal_collection(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result_root = (
        LOCAL_ROOT
        / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
        "v10k_slepc_slices_r2"
    ).resolve()
    log_root = (LOCAL_ROOT / "logs").resolve()
    audited: list[dict[str, Any]] = []
    for record in records:
        if record["state"] != "terminal_success":
            continue
        prefix = str(record["prefix"])
        local_paths = record.get("local_paths")
        local_hashes = record.get("local_sha256")
        remote_hashes = record.get("remote_sha256")
        if not isinstance(local_paths, dict) or not isinstance(local_hashes, dict):
            raise SafetyError(f"local collection paths/hashes are absent: {prefix}")
        expected_result_paths = {
            "json": result_root / f"{prefix}.json",
            "npz": result_root / f"{prefix}.npz",
            "time": result_root / f"{prefix}.time.txt",
        }
        actual_hashes: dict[str, str] = {}
        resolved_paths: dict[str, str] = {}
        for artifact in ("json", "npz", "time", "log"):
            raw_path = local_paths.get(artifact)
            if not isinstance(raw_path, str):
                raise SafetyError(f"local {artifact} path is absent for {prefix}")
            try:
                path = Path(raw_path).resolve(strict=True)
            except OSError as exc:
                raise SafetyError(f"local {artifact} is absent for {prefix}: {raw_path}") from exc
            if artifact == "log":
                try:
                    path.relative_to(log_root)
                except ValueError as exc:
                    raise SafetyError(f"local log is outside canonical logs/: {path}") from exc
            elif path != expected_result_paths[artifact]:
                raise SafetyError(
                    f"local {artifact} path is noncanonical for {prefix}: {path}"
                )
            if not path.is_file() or path.stat().st_size <= 0:
                raise SafetyError(f"local {artifact} is empty for {prefix}: {path}")
            actual_hashes[artifact] = hashlib.sha256(path.read_bytes()).hexdigest()
            resolved_paths[artifact] = str(path)
        if actual_hashes != local_hashes or actual_hashes != remote_hashes:
            raise SafetyError(
                f"local/remote terminal artifact SHA256 differs for {prefix}: "
                f"actual={actual_hashes} local={local_hashes} remote={remote_hashes}"
            )
        audited.append(
            {
                "prefix": prefix,
                "run_id": record["run_id"],
                "paths": resolved_paths,
                "sha256": actual_hashes,
            }
        )
    return audited


def validate_active_evidence_against_peers(peers: list[dict[str, Any]]) -> dict[str, Any]:
    runs = TRANSITION_EVIDENCE.get("runs")
    if not isinstance(runs, dict):
        raise SafetyError("transition run evidence is not an object")
    active_states = {
        "launch_intent_created",
        "running",
        "running_first_heartbeat_verified",
    }
    expected: dict[str, dict[str, Any]] = {}
    for prefix, record in runs.items():
        if not isinstance(record, dict) or record.get("state") not in active_states:
            continue
        identity = record.get("remote_identity")
        if not isinstance(identity, dict):
            raise SafetyError(f"active remote identity is absent: {prefix}")
        expected[prefix] = identity
    observed = {
        str(peer["prefix"]): peer for peer in peers if peer.get("legacy") is not True
    }
    if set(expected) != set(observed):
        raise SafetyError(
            "active evidence and live peers differ: "
            f"evidence={sorted(expected)} live={sorted(observed)}"
        )
    compared: list[dict[str, Any]] = []
    keys = (
        "run_id",
        "node",
        "cpu_set",
        "supervisor_pid",
        "supervisor_start_ticks",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
        "boot_id",
        "transition_id",
        "transition_evidence_sha256",
        "transition_generation",
        "transition_claim_path",
        "transition_claim_payload_sha256",
        "maximum_concurrent_executions",
    )
    for prefix, identity in expected.items():
        peer = observed[prefix]
        differences = {
            key: {"evidence": identity.get(key), "live": peer.get(key)}
            for key in keys
            if identity.get(key) != peer.get(key)
        }
        if differences:
            raise SafetyError(f"active peer evidence differs for {prefix}: {differences}")
        evidence_heartbeat = identity.get("heartbeat_utc")
        live_heartbeat = peer.get("heartbeat_utc")
        if not isinstance(evidence_heartbeat, str) or not isinstance(live_heartbeat, str):
            raise SafetyError(f"active heartbeat identity is absent for {prefix}")
        try:
            evidence_time = datetime.fromisoformat(
                evidence_heartbeat.replace("Z", "+00:00")
            )
            live_time = datetime.fromisoformat(live_heartbeat.replace("Z", "+00:00"))
        except ValueError as exc:
            raise SafetyError(f"active heartbeat timestamp is invalid for {prefix}") from exc
        if live_time < evidence_time:
            raise SafetyError(
                f"live heartbeat regressed for {prefix}: {live_heartbeat} < "
                f"{evidence_heartbeat}"
            )
        compared.append({"prefix": prefix, "run_id": peer["run_id"], "node": peer["node"]})
    return {"active_peer_count": len(compared), "active_peers": compared}


def validate_remote_terminal_evidence(
    session: Session,
    audit_node: str,
    records: list[dict[str, Any]],
) -> dict[str, Any]:
    legacy = TRANSITION_EVIDENCE.get("legacy")
    legacy_lock_expectation = (
        "held"
        if isinstance(legacy, dict)
        and legacy.get("terminal_state") == "running_first_heartbeat_verified"
        else "available"
    )
    remote_records = [
        {
            "prefix": record["prefix"],
            "run_id": record["run_id"],
            "state": record["state"],
            "interval": record["interval"],
            "terminal_record_sha256": record["terminal_record_sha256"],
            "remote_sha256": record.get("remote_sha256", {}),
            "execution_protocol": record["execution_protocol"],
        }
        for record in records
    ]
    encoded = base64.b64encode(
        json.dumps(remote_records, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    result = session.node(
        audit_node,
        python_command(
            TRANSITION_REMOTE_TERMINAL_AUDIT,
            REMOTE_ROOT,
            RESULT_DIR,
            LEGACY_GLOBAL_LOCK,
            LEGACY_ORPHAN_BLOCK,
            PARALLEL_ORPHAN_DIR,
            encoded,
            legacy_lock_expectation,
        ),
        timeout=600,
    ).require("remote transition terminal-evidence audit")
    payload = json_output(result.stdout, "remote transition terminal-evidence audit")
    if len(payload.get("records", ())) != len(records):
        raise SafetyError(f"remote terminal record count differs: {payload}")
    if payload.get("legacy_lock_expectation") != legacy_lock_expectation:
        raise SafetyError(f"remote legacy lock expectation differs: {payload}")
    return payload


def validate_transition_facts(
    session: Session,
    audit_node: str,
    peers: list[dict[str, Any]],
) -> dict[str, Any]:
    fresh = revalidate_transition_context()
    legacy_peers = [peer for peer in peers if peer.get("legacy") is True]
    if legacy_peers:
        legacy_state = validate_legacy_active_evidence(peers)
    else:
        legacy = TRANSITION_EVIDENCE.get("legacy")
        if not isinstance(legacy, dict) or legacy.get("terminal_state") != "success":
            raise SafetyError("legacy evidence/live state is inconsistent")
        legacy_state = {"state": "legacy_terminal_success"}
    records = transition_terminal_records()
    local_collection = validate_local_terminal_collection(records)
    active = validate_active_evidence_against_peers(peers)
    remote_terminal = validate_remote_terminal_evidence(session, audit_node, records)
    return {
        "transition_id": fresh["transition_id"],
        "evidence_sha256": fresh["sha256"],
        "generation": fresh["generation"],
        "capacity": fresh["capacity"],
        "legacy": legacy_state,
        "active": active,
        "local_collection": local_collection,
        "remote_terminal": remote_terminal,
    }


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
    for candidate in ALL_NODES:
        if candidate != node:
            return candidate
    raise SafetyError("cross-node flock proof needs a distinct approved node")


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
    if payload.get("legacy_orphan_block_exists"):
        raise SafetyError(f"unresolved legacy orphan block exists: {LEGACY_ORPHAN_BLOCK}")
    if payload.get("parallel_orphans"):
        raise SafetyError(f"unresolved parallel orphan markers exist: {payload}")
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
    ).require(f"node-lock audit expected {expected}")
    return json_output(result.stdout, "node-lock audit")


def resource_lock_audit(
    session: Session,
    audit_node: str,
    compute_node: str,
    cpus: tuple[int, ...],
    *,
    expected_available: bool,
) -> list[dict[str, Any]]:
    expected = "available" if expected_available else "held"
    paths = [GLOBAL_LOCK] + [
        posixpath.join(
            REMOTE_ROOT,
            ".direct_locks/resources",
            f"{compute_node}.cpu{cpu:03d}.lock",
        )
        for cpu in cpus
    ]
    if len(paths) != 13 or len(set(paths)) != 13:
        raise SafetyError(f"invalid 13-lock preflight set: {paths}")
    states: list[dict[str, Any]] = []
    for path in paths:
        result = session.node(
            audit_node,
            python_command(GLOBAL_LOCK_AUDIT, path, expected),
            timeout=60,
        ).require(f"resource-lock audit expected {expected}: {path}")
        payload = json_output(result.stdout, f"resource-lock audit: {path}")
        payload["path"] = path
        states.append(payload)
    return states
def admission_lock_audit(
    session: Session,
    node: str,
    *,
    expected_available: bool = True,
) -> dict[str, Any]:
    expected = "available" if expected_available else "held"
    result = session.node(
        node,
        python_command(GLOBAL_LOCK_AUDIT, ADMISSION_LOCK, expected),
        timeout=60,
    ).require(f"parallel admission-lock expected {expected}")
    return json_output(result.stdout, f"parallel admission-lock expected {expected}")


def acquire_admission(
    session: Session,
    node: str,
) -> tuple[
    paramiko.ChannelFile,
    paramiko.ChannelFile,
    paramiko.ChannelFile,
    dict[str, Any],
]:
    token = secrets.token_hex(16)
    stdin, stdout, stderr = session.start_node_interactive(
        node,
        python_command(
            ADMISSION_HOLDER,
            ADMISSION_LOCK,
            token,
            str(ADMISSION_HOLD_SECONDS),
        ),
        timeout=ADMISSION_HOLD_SECONDS + 120,
    )
    stdout.channel.settimeout(30)
    first_line = channel_text(stdout.readline(), "admission holder first line")
    held = json_output(first_line, "parallel admission holder")
    if held.get("state") != "held" or held.get("token") != token:
        stdin.close()
        raise SafetyError(f"parallel admission lock was not acquired: {held}")
    return stdin, stdout, stderr, held


def finish_admission(
    holder: tuple[
        paramiko.ChannelFile,
        paramiko.ChannelFile,
        paramiko.ChannelFile,
        dict[str, Any],
    ],
) -> dict[str, Any]:
    stdin, stdout, stderr, held = holder
    stdin.write(f"release {held['token']}\n")
    stdin.flush()
    stdin.close()
    stdout.channel.settimeout(ADMISSION_HOLD_SECONDS + 60)
    tail = channel_text(stdout.read(), "admission holder tail")
    error = channel_text(stderr.read(), "admission holder stderr")
    return_code = stdout.channel.recv_exit_status()
    if return_code or error:
        raise SafetyError(
            f"admission holder failed rc={return_code}: tail={tail!r} stderr={error!r}"
        )
    released = json_output(tail, "parallel admission release")
    if (
        released.get("state") != "released"
        or released.get("token") != held.get("token")
        or released.get("reason") != "controller_release"
    ):
        raise SafetyError(f"parallel admission release identity differs: {released}")
    return {"held": held, "released": released}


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


def transition_claim_payload(
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    transition_facts: dict[str, Any],
) -> dict[str, Any]:
    claim_path = posixpath.join(
        TRANSITION_CLAIM_ROOT,
        f"{TRANSITION_ID}.json",
    )
    prefix_index_path = posixpath.join(
        TRANSITION_PREFIX_INDEX_ROOT,
        f"{PREFIX}.json",
    )
    return {
        "state": "TRANSITION_CLAIMED",
        "claimed_at_utc": now(),
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "batch_id": BATCH_ID,
        "approved_batch_sha256": APPROVED_BATCH_SHA256,
        "prefix": PREFIX,
        "interval": [LOWER, UPPER],
        "run_id": run_id,
        "node": node,
        "cpu_set": list(cpus),
        "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
        "execution_protocol": EXECUTION_PROTOCOL,
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "transition_claim_path": claim_path,
        "transition_claim_prefix_index_path": prefix_index_path,
        "transition_facts_sha256": hashlib.sha256(
            json.dumps(
                transition_facts,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest(),
        "automatic_retry_forbidden": True,
    }


def create_transition_claim(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    transition_facts: dict[str, Any],
) -> dict[str, Any]:
    payload = transition_claim_payload(node, cpus, run_id, transition_facts)
    path = str(payload["transition_claim_path"])
    prefix_index_path = str(payload["transition_claim_prefix_index_path"])
    payload_bytes = (json.dumps(payload, sort_keys=True) + "\n").encode()
    payload_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    encoded = base64.b64encode(payload_bytes).decode("ascii")
    try:
        result = session.node(
            node,
            python_command(
                TRANSITION_CLAIM,
                path,
                prefix_index_path,
                encoded,
                payload_sha256,
            ),
            timeout=60,
        )
    except (Exception, KeyboardInterrupt) as exc:
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE while atomically consuming the single-use transition; "
            f"automatic retry is forbidden; transition_id={TRANSITION_ID}"
        ) from exc
    if result.returncode:
        try:
            observed_result = session.node(
                node,
                python_command(TRANSITION_CLAIM_READ, path, prefix_index_path),
                timeout=60,
            ).require("transition-claim reconciliation")
            observed = json_output(
                observed_result.stdout,
                "transition-claim reconciliation",
            )
        except Exception as exc:
            raise UnknownActiveError(
                "UNKNOWN_ACTIVE after transition-claim creation failure; automatic retry "
                f"is forbidden; transition_id={TRANSITION_ID}"
            ) from exc
        if observed.get("any_exists") is True:
            raise UnknownActiveError(
                "UNKNOWN_ACTIVE because the transition ID and/or prefix ownership is "
                "already consumed; automatic retry is forbidden: "
                f"{observed}"
            )
        raise SafetyError(
            "transition claim was not created and is absent; a new evidence generation is "
            f"required: rc={result.returncode} stderr={result.stderr!r}"
        )
    try:
        created = json_output(result.stdout, "exclusive transition-claim creation")
    except Exception as exc:
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE because transition claims may exist but their creation "
            f"receipt is unreadable; automatic retry is forbidden; transition_id="
            f"{TRANSITION_ID}"
        ) from exc
    if (
        created.get("created") is not True
        or created.get("path") != path
        or created.get("prefix_index_path") != prefix_index_path
        or created.get("payload_sha256") != payload_sha256
        or created.get("prefix_index_sha256") != payload_sha256
        or created.get("payload") != payload
        or created.get("prefix_index_payload") != payload
    ):
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE because the transition-claim receipt differs; automatic retry "
            f"is forbidden; created={created}"
        )
    return {
        "path": path,
        "prefix_index_path": prefix_index_path,
        "payload": payload,
        "payload_sha256": payload_sha256,
    }


def create_launch_intent(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    launch_script_sha256: str,
    preintent_cpu_state: dict[str, Any],
    preintent_lock_state: list[dict[str, Any]],
    transition_claim: dict[str, Any],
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
        "batch_id": BATCH_ID,
        "approved_batch_sha256": APPROVED_BATCH_SHA256,
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "transition_claim_path": transition_claim["path"],
        "transition_claim_prefix_index_path": transition_claim[
            "prefix_index_path"
        ],
        "transition_claim_payload_sha256": transition_claim["payload_sha256"],
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "execution_protocol": EXECUTION_PROTOCOL,
        "resource_lock_protocol": RESOURCE_LOCK_PROTOCOL,
        "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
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
        "preintent_lock_state": preintent_lock_state,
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


def build_runner_arguments(
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    runner_path: str,
    runner_sha256: str,
    transition_claim_path: str,
    transition_claim_payload_sha256: str,
) -> list[str]:
    return [
        REMOTE_PYTHON,
        "-u",
        runner_path,
        "--execution-protocol",
        EXECUTION_PROTOCOL,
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
        ",".join(map(str, cpus)),
        "--expected-runner-sha256",
        runner_sha256,
        "--batch-id",
        BATCH_ID,
        "--transition-id",
        TRANSITION_ID,
        "--transition-evidence-sha256",
        TRANSITION_EVIDENCE_SHA256,
        "--transition-generation",
        str(TRANSITION_GENERATION),
        "--transition-claim-path",
        transition_claim_path,
        "--transition-claim-payload-sha256",
        transition_claim_payload_sha256,
        "--max-concurrent-executions",
        str(MAX_CONCURRENT_EXECUTIONS),
    ]


def launch_direct(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    bundle_dir: str,
    transition_claim: dict[str, Any],
) -> dict[str, Any]:
    cpu_set = ",".join(map(str, cpus))
    dispatch_dir = posixpath.join(REMOTE_ROOT, ".direct_dispatches/stage1_v10k", run_id)
    stdout_path = posixpath.join(dispatch_dir, "supervisor.stdout.log")
    stderr_path = posixpath.join(dispatch_dir, "supervisor.stderr.log")
    runner_path = posixpath.join(bundle_dir, RUNNER_REL.name)
    arguments = build_runner_arguments(
        node,
        cpus,
        run_id,
        runner_path,
        bundle.runner_sha256,
        str(transition_claim["path"]),
        str(transition_claim["payload_sha256"]),
    )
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
    preintent_lock_state = resource_lock_audit(
        session,
        node,
        node,
        cpus,
        expected_available=True,
    )
    try:
        intent = create_launch_intent(
            session,
            node,
            cpus,
            run_id,
            bundle,
            launch_script_sha256,
            preintent_cpu_state,
            preintent_lock_state,
            transition_claim,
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
        "preintent_lock_state": preintent_lock_state,
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "transition_claim": transition_claim,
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
    for label, record in (("receipt", durable), ("runner", runner)):
        transition_claim = receipt.get("transition_claim") or {}
        if (
            record.get("transition_id") != TRANSITION_ID
            or record.get("transition_evidence_sha256")
            != TRANSITION_EVIDENCE_SHA256
            or int(record.get("transition_generation", -1)) != TRANSITION_GENERATION
            or record.get("batch_id") != BATCH_ID
            or int(record.get("maximum_concurrent_executions", -1))
            != MAX_CONCURRENT_EXECUTIONS
            or record.get("transition_claim_path") != transition_claim.get("path")
            or record.get("transition_claim_payload_sha256")
            != transition_claim.get("payload_sha256")
        ):
            raise SafetyError(f"durable {label} transition identity differs")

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
            if (
                heartbeat.get("transition_id") != TRANSITION_ID
                or heartbeat.get("transition_evidence_sha256")
                != TRANSITION_EVIDENCE_SHA256
                or int(heartbeat.get("transition_generation", -1))
                != TRANSITION_GENERATION
                or heartbeat.get("batch_id") != BATCH_ID
                or int(heartbeat.get("maximum_concurrent_executions", -1))
                != MAX_CONCURRENT_EXECUTIONS
            ):
                raise SafetyError("heartbeat transition identity differs")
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
    global GLOBAL_LOCK
    bundle = local_bundle()
    lower_token, upper_token = PREFIX_PATTERN.fullmatch(PREFIX).groups()[:2]
    run_id = f"pv3_{lower_token}_{upper_token}_{now()}_{secrets.token_hex(4)}"
    emit(
        "local_contract_ok",
        launch_requested=launch,
        run_id=run_id,
        prefix=PREFIX,
        interval=[LOWER, UPPER],
        recovery_of_prefix=RECOVERY_OF_PREFIX,
        recovery_of_run_id=RECOVERY_OF_RUN_ID,
        batch_id=BATCH_ID,
        maximum_concurrent_executions=MAX_CONCURRENT_EXECUTIONS,
        selection_policy=SELECTION_POLICY,
        runner_sha256=bundle.runner_sha256,
        solver_sha256=bundle.solver_sha256,
        bundle_manifest_sha256=bundle.manifest_sha256,
        controller_python=str(Path(sys.executable).resolve()),
        paramiko_version=paramiko.__version__,
    )
    launched: dict[str, Any] | None = None
    transition_claimed: dict[str, Any] | None = None
    admission_holder: (
        tuple[
            paramiko.ChannelFile,
            paramiko.ChannelFile,
            paramiko.ChannelFile,
            dict[str, Any],
        ]
        | None
    ) = None
    try:
        with Session() as session:
            identity = session.login("id -u; id -un; hostname -s", timeout=60).require(
                "HPC login identity"
            )
            if identity.stdout.splitlines()[:2] != [str(EXPECTED_UID), HPC[2]]:
                raise SafetyError(f"unexpected HPC identity: {identity.stdout!r}")

            initial = singleton_audit(session, "pre")
            enforce_legacy_transition(
                session,
                launch=launch,
                peers=initial["peers"],
            )
            available_nodes = tuple(
                candidate
                for candidate in CPU_NODES
                if candidate not in set(initial["occupied_nodes"])
            )
            if not available_nodes:
                raise SafetyError("no unoccupied CPU node remains")
            _, _, audits = audit_cpu_nodes(
                session,
                initial["node_queues"],
                candidates=available_nodes,
            )
            node, cpus, initial_stability_attempts = choose_stable_cpu_node(
                session,
                audits,
            )
            GLOBAL_LOCK = posixpath.join(
                REMOTE_ROOT, ".direct_locks/resources", f"{node}.v10k.lock"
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
            admission_available = admission_lock_audit(session, contender)
            if launch:
                admission_holder = acquire_admission(session, contender)
                emit(
                    "parallel_admission_acquired",
                    lock=ADMISSION_LOCK,
                    holder=admission_holder[3],
                )
            else:
                emit(
                    "parallel_admission_preflight_ok",
                    lock=ADMISSION_LOCK,
                    audit=admission_available,
                )

            late_cpu_attempts: list[dict[str, Any]] = []
            for attempt in range(1, LATE_CPU_SELECTION_ATTEMPTS + 1):
                final_cluster = singleton_audit(session, "pre")
                enforce_legacy_transition(
                    session,
                    launch=launch,
                    peers=final_cluster["peers"],
                )
                if node in set(final_cluster["occupied_nodes"]):
                    raise SafetyError(f"selected node became occupied by a peer: {node}")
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
                    resource_locks_state = resource_lock_audit(
                        session,
                        contender,
                        node,
                        cpus,
                        expected_available=True,
                    )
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
                        "resource_locks": resource_locks_state,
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
                resource_locks=resource_locks_state,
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
                    "batch_id": BATCH_ID,
                    "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
                    "maximum_concurrent_executions": MAX_CONCURRENT_EXECUTIONS,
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

            claim_cluster = singleton_audit(session, "pre")
            enforce_legacy_transition(
                session,
                launch=True,
                peers=claim_cluster["peers"],
            )
            if node in set(claim_cluster["occupied_nodes"]):
                raise SafetyError(f"selected node became occupied before claim: {node}")
            if claim_cluster["node_queues"][node]:
                raise SafetyError(
                    f"scheduler acquired selected node before claim: "
                    f"{claim_cluster['node_queues'][node]}"
                )
            claim_prefix_state = prefix_audit(session, node, run_id)
            claim_cpu_state = selected_cpu_recheck(session, node, cpus)
            claim_lock_state = resource_lock_audit(
                session,
                contender,
                node,
                cpus,
                expected_available=True,
            )
            transition_facts = validate_transition_facts(
                session,
                node,
                claim_cluster["peers"],
            )
            commit_cluster = singleton_audit(session, "pre")
            enforce_legacy_transition(
                session,
                launch=True,
                peers=commit_cluster["peers"],
            )
            if node in set(commit_cluster["occupied_nodes"]):
                raise SafetyError(f"selected node became occupied at commit recheck: {node}")
            if commit_cluster["node_queues"][node]:
                raise SafetyError(
                    f"scheduler acquired selected node at commit recheck: "
                    f"{commit_cluster['node_queues'][node]}"
                )
            commit_active = validate_active_evidence_against_peers(
                commit_cluster["peers"]
            )
            commit_transition = revalidate_transition_context()
            commit_prefix_state = prefix_audit(session, node, run_id)
            commit_cpu_state = selected_cpu_recheck(session, node, cpus)
            commit_lock_state = resource_lock_audit(
                session,
                contender,
                node,
                cpus,
                expected_available=True,
            )
            transition_facts["commit_recheck"] = {
                "active": commit_active,
                "transition_id": commit_transition["transition_id"],
                "evidence_sha256": commit_transition["sha256"],
                "prefix_state": commit_prefix_state,
                "cpu_state": commit_cpu_state,
                "resource_locks": commit_lock_state,
            }
            if (
                admission_holder is None
                or admission_holder[1].channel.exit_status_ready()
            ):
                raise SafetyError("parallel admission lease ended before transition claim")
            admission_commit_state = admission_lock_audit(
                session,
                contender,
                expected_available=False,
            )
            transition_facts["commit_recheck"]["admission_lock"] = (
                admission_commit_state
            )
            emit(
                "transition_facts_verified",
                prefix_state=claim_prefix_state,
                cpu_state=claim_cpu_state,
                resource_locks=claim_lock_state,
                transition_facts=transition_facts,
            )
            transition_claimed = create_transition_claim(
                session,
                node,
                cpus,
                run_id,
                transition_facts,
            )
            emit("single_use_transition_claimed", **transition_claimed)

            launched = launch_direct(
                session,
                node,
                cpus,
                run_id,
                bundle,
                bundle_dir,
                transition_claimed,
            )
            emit("direct_launch_accepted", **launched)
            if admission_holder is None:
                raise SafetyError("parallel admission holder disappeared after launch")
            admission_state = finish_admission(admission_holder)
            admission_holder = None
            emit("parallel_admission_released_after_launch", **admission_state)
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
                admission_state=admission_state,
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
    except KeyboardInterrupt as exc:
        if launched is not None or transition_claimed is not None:
            emit(
                "dispatch_unknown_active",
                state="UNKNOWN_ACTIVE",
                automatic_retry_forbidden=True,
                run_may_still_be_active=launched is not None,
                transition_claim=transition_claimed,
                launch_receipt=launched,
                error_type=type(exc).__name__,
                error="controller interrupted after launch receipt",
            )
            return 2
        raise
    except Exception as exc:
        if launched is not None or transition_claimed is not None:
            emit(
                "dispatch_unknown_active",
                state="UNKNOWN_ACTIVE",
                automatic_retry_forbidden=True,
                run_may_still_be_active=launched is not None,
                transition_claim=transition_claimed,
                launch_receipt=launched,
                error_type=type(exc).__name__,
                error=str(exc),
            )
            return 2
        fields: dict[str, object] = {
            "error_type": type(exc).__name__,
            "error": str(exc),
        }
        emit("dispatch_failed", **fields)
        return 1


def load_transition_context(
    evidence_path: Path,
    expected_sha256: str,
) -> dict[str, Any]:
    """Validate the same immutable evidence bytes and independently recompute the plan."""

    if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise SafetyError("transition evidence SHA256 must be 64 lowercase hexadecimal digits")
    try:
        resolved = evidence_path.resolve(strict=True)
        resolved.relative_to(LOCAL_ROOT.resolve(strict=True))
    except (OSError, ValueError) as exc:
        raise SafetyError(
            "transition evidence must be an existing file inside the canonical repository"
        ) from exc
    before = resolved.read_bytes()
    actual_sha256 = hashlib.sha256(before).hexdigest()
    if actual_sha256 != expected_sha256:
        raise SafetyError(
            f"transition evidence SHA256 differs: {actual_sha256} != {expected_sha256}"
        )
    try:
        parsed_same_bytes = json.loads(before)
    except (UnicodeDecodeError, ValueError) as exc:
        raise SafetyError("transition evidence is not valid UTF-8 JSON") from exc
    if not isinstance(parsed_same_bytes, dict):
        raise SafetyError("transition evidence JSON root must be an object")

    try:
        import run_stage1_v10k_parallel_batch_v3 as coordinator

        rows = coordinator.load_batch(APPROVED_BATCH)
        evidence = coordinator.load_evidence(resolved)
        plan = coordinator.make_plan(rows, evidence)
    except Exception as exc:
        raise SafetyError(f"coordinator rejected transition evidence: {exc}") from exc
    after = resolved.read_bytes()
    if before != after or hashlib.sha256(after).hexdigest() != expected_sha256:
        raise SafetyError("transition evidence changed while it was being validated")
    if evidence != parsed_same_bytes:
        raise SafetyError("coordinator did not parse the exact transition evidence bytes")
    if plan.selected is None:
        raise SafetyError("transition evidence does not release any batch row")
    selected = plan.selected
    if (
        selected.prefix != PREFIX
        or float(selected.lower) != LOWER
        or float(selected.upper) != UPPER
    ):
        raise SafetyError(
            "transition evidence selected a different row: "
            f"{selected.prefix} [{selected.lower}, {selected.upper}]"
        )
    try:
        transition_id = coordinator.validate_launch_transition(evidence, selected)
    except Exception as exc:
        raise SafetyError(f"coordinator rejected the single-use transition: {exc}") from exc
    capacity = int(plan.state.capacity)
    if capacity not in {
        PILOT_MAX_CONCURRENT_EXECUTIONS,
        FULL_MAX_CONCURRENT_EXECUTIONS,
    }:
        raise SafetyError(f"transition evidence selected an invalid capacity: {capacity}")
    return {
        "path": resolved,
        "sha256": expected_sha256,
        "transition_id": transition_id,
        "generation": int(evidence["generation"]),
        "capacity": capacity,
        "evidence": dict(evidence),
        "selected_sequence": int(selected.sequence),
    }


def configure_transition_context(context: dict[str, Any]) -> None:
    global MAX_CONCURRENT_EXECUTIONS
    global TRANSITION_EVIDENCE_PATH, TRANSITION_EVIDENCE_SHA256
    global TRANSITION_ID, TRANSITION_GENERATION, TRANSITION_EVIDENCE

    TRANSITION_EVIDENCE_PATH = Path(context["path"])
    TRANSITION_EVIDENCE_SHA256 = str(context["sha256"])
    TRANSITION_ID = str(context["transition_id"])
    TRANSITION_GENERATION = int(context["generation"])
    TRANSITION_EVIDENCE = dict(context["evidence"])
    MAX_CONCURRENT_EXECUTIONS = int(context["capacity"])


def revalidate_transition_context() -> dict[str, Any]:
    if TRANSITION_EVIDENCE_PATH is None or not TRANSITION_EVIDENCE_SHA256:
        raise SafetyError("launch transition context is absent")
    fresh = load_transition_context(
        TRANSITION_EVIDENCE_PATH,
        TRANSITION_EVIDENCE_SHA256,
    )
    identity = (
        fresh["transition_id"],
        fresh["generation"],
        fresh["capacity"],
        fresh["evidence"],
    )
    expected = (
        TRANSITION_ID,
        TRANSITION_GENERATION,
        MAX_CONCURRENT_EXECUTIONS,
        TRANSITION_EVIDENCE,
    )
    if identity != expected:
        raise SafetyError("launch transition identity changed after initial validation")
    return fresh


def approved_batch_row(prefix: str) -> dict[str, str]:
    if not APPROVED_BATCH.is_file():
        raise SafetyError(f"approved batch manifest is missing: {APPROVED_BATCH}")
    actual_sha256 = hashlib.sha256(APPROVED_BATCH.read_bytes()).hexdigest()
    if actual_sha256 != APPROVED_BATCH_SHA256:
        raise SafetyError(
            "approved batch manifest SHA256 differs: "
            f"{actual_sha256} != {APPROVED_BATCH_SHA256}"
        )
    with APPROVED_BATCH.open("r", encoding="utf-8", newline="") as stream:
        all_rows = list(csv.DictReader(stream))
    if len(all_rows) != 20 or [row.get("sequence") for row in all_rows] != [
        str(value) for value in range(1, 21)
    ]:
        raise SafetyError("approved batch manifest is not the canonical ordered 20-row batch")
    rows = [row for row in all_rows if row.get("proposed_prefix") == prefix]
    if len(rows) != 1:
        raise SafetyError(f"prefix is not unique in approved batch manifest: {prefix}")
    return rows[0]


def configure_contract(args: argparse.Namespace) -> None:
    global PREFIX, LOWER, UPPER, RECOVERY_OF_PREFIX, RECOVERY_OF_RUN_ID, BATCH_ID
    match = PREFIX_PATTERN.fullmatch(args.prefix)
    if match is None:
        raise SafetyError("prefix must be all4_w10_<lower>_<upper>_recert_rN")
    try:
        lower = Decimal(str(args.lower))
        upper = Decimal(str(args.upper))
    except InvalidOperation as exc:
        raise SafetyError("interval endpoints must be finite decimals") from exc
    if not lower.is_finite() or not upper.is_finite() or not lower < upper:
        raise SafetyError("lower must be less than upper")
    scale = Decimal(10_000_000)
    scaled = (lower * scale, upper * scale)
    if any(value != value.to_integral_value() for value in scaled):
        raise SafetyError("interval endpoints must lie exactly on the 1e-7 prefix grid")
    encoded = (
        f"{int(scaled[0]):08d}",
        f"{int(scaled[1]):08d}",
    )
    if match.groups()[:2] != encoded:
        raise SafetyError(f"prefix/interval mismatch: {match.groups()[:2]} != {encoded}")
    if args.batch_id != APPROVED_BATCH_ID:
        raise SafetyError(f"batch id is not approved: {args.batch_id}")
    row = approved_batch_row(args.prefix)
    if Decimal(row["lower"]) != lower or Decimal(row["upper"]) != upper:
        raise SafetyError(f"interval differs from approved batch manifest: {row}")
    required = {
        "cpu_count": "12",
        "memory_gib": "64",
        "watchdog_seconds": "82800",
        "heartbeat_seconds": "300",
        "tol": "1e-9",
        "residual_gate": "1e-7",
        "prefix_revision": "2",
        "max_jobs_per_node": "1",
        "eligible_nodes": "node001|node002|node003|node004|node005|node006",
        "result_status": "not_started",
        "parent_reconciliation_status": "pending",
        "submission_evidence_status": "provisional_excluded",
    }
    if any(row.get(key) != value for key, value in required.items()):
        raise SafetyError(f"approved batch scientific/resource contract differs: {row}")
    if row.get("execution_role") == "active_legacy":
        raise SafetyError("parallel-v3 dispatcher cannot target the active legacy row")
    if row.get("launch_status") not in {
        "planned_activation_blocked",
        "planned_dependency_blocked",
        "planned_pilot_blocked",
    }:
        raise SafetyError(f"approved batch launch-state contract differs: {row}")
    if Decimal(row["width"]) != upper - lower:
        raise SafetyError(f"approved batch width differs: {row}")
    PREFIX = args.prefix
    LOWER = float(lower)
    UPPER = float(upper)
    RECOVERY_OF_PREFIX = args.recovery_of_prefix
    RECOVERY_OF_RUN_ID = args.recovery_of_run_id
    BATCH_ID = args.batch_id


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--lower", required=True, type=float)
    parser.add_argument("--upper", required=True, type=float)
    parser.add_argument(
        "--batch-id",
        default="stage1_v10k_parallel_v3_20260901",
    )
    parser.add_argument("--recovery-of-prefix", default="")
    parser.add_argument("--recovery-of-run-id", default="")
    parser.add_argument(
        "--transition-evidence-json",
        type=Path,
        help="Fresh coordinator evidence inside the canonical repository; required by --launch.",
    )
    parser.add_argument(
        "--transition-evidence-sha256",
        default="",
        help="SHA256 of the exact transition evidence bytes; required by --launch.",
    )
    parser.add_argument(
        "--launch",
        action="store_true",
        help=(
            "Launch this immutable interval only after every preflight passes, then "
            "wait for its first 300-second heartbeat. The default does not launch."
        ),
    )
    args = parser.parse_args()
    configure_contract(args)
    evidence_arguments_present = bool(
        args.transition_evidence_json or args.transition_evidence_sha256
    )
    if args.launch and not (
        args.transition_evidence_json and args.transition_evidence_sha256
    ):
        raise SafetyError(
            "--launch requires --transition-evidence-json and "
            "--transition-evidence-sha256"
        )
    if evidence_arguments_present:
        if not (args.transition_evidence_json and args.transition_evidence_sha256):
            raise SafetyError("transition evidence path and SHA256 must be supplied together")
        configure_transition_context(
            load_transition_context(
                args.transition_evidence_json,
                args.transition_evidence_sha256,
            )
        )
    return execute(launch=args.launch)


if __name__ == "__main__":
    sys.exit(main())
