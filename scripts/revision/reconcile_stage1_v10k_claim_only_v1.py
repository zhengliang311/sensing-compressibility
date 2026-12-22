"""Read-only reconciliation for one consumed pre-intent Stage 1 V10k claim.

This program never launches a solver and never mutates the remote cluster.  It
binds an already-consumed transition claim to two independent all-node process
samples, the absence of launch/run/result state, lock-holder observations and
the pinned GPU2 -> HPC transport.  A ledger is written only with ``--write``
and ``--output``; creation is O_EXCL and an existing path is never replaced.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts" / "revision"
DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
COLLECTOR_PATH = REVISION_DIR / "collect_stage1_v10k_parallel_evidence_v1.py"
COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v3.py"
RUNNER_PATH = REVISION_DIR / "stage1_v10k_parallel_runner_v3.py"
SOLVER_PATH = REVISION_DIR / "stage1_slepc_spectrum_slice.py"
BATCH_PATH = LOCAL_ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv"
TRANSITION_EVIDENCE_PATH = (
    LOCAL_ROOT
    / "logs"
    / "stage1_v10k_transition_all4_w10_07500000_07750000_recert_r2_"
      "20260901T152230Z_b684d2e1.json"
)

REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
RESULT_DIR = (
    REMOTE_ROOT
    + "/figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
      "v10k_slepc_slices_r2"
)
ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
PREFIX = "all4_w10_07500000_07750000_recert_r2"
RUN_ID = "pv3_07500000_07750000_20260901T152801Z_1e962d78"
TRANSITION_ID = "11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01"
TRANSITION_EVIDENCE_SHA256 = (
    "12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621"
)
TRANSITION_GENERATION = 1788276273729849400
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
BATCH_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
CLAIM_SHA256 = "c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208"
INTERVAL = (0.75, 0.775)
NODE = "node003"
CPU_SET = (0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13)
SCHEMA = "stage1_v10k_claim_only_reconciliation_v1"
SNAPSHOT_SCHEMA = "stage1_v10k_claim_only_remote_snapshot_v1"
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
PROCESS_SAMPLE_MIN_SECONDS = 1.0
PROCESS_SAMPLE_MAX_SECONDS = 60.0
SNAPSHOT_MAX_AGE = timedelta(minutes=10)
SNAPSHOT_FUTURE_SKEW = timedelta(minutes=1)

EXPECTED_LOCAL_HASHES = {
    "dispatcher": "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3",
    "collector": "065c8b1031c6db5d073b4aa5dd796e23439286c670b78b25aefc3e245eb66bcc",
    "coordinator": "284948c1a3d540bd76511c8ee0072f698fd4f692b325ee8dcbe46a787399d0dd",
    "runner": "79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f",
    "solver": "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390",
    "batch_csv": BATCH_SHA256,
    "transition_evidence": TRANSITION_EVIDENCE_SHA256,
}
EXPECTED_LOCAL_PATHS = {
    "dispatcher": DISPATCHER_PATH,
    "collector": COLLECTOR_PATH,
    "coordinator": COORDINATOR_PATH,
    "runner": RUNNER_PATH,
    "solver": SOLVER_PATH,
    "batch_csv": BATCH_PATH,
    "transition_evidence": TRANSITION_EVIDENCE_PATH,
}


class ReconciliationError(RuntimeError):
    """Fail-closed reconciliation or identity error."""


class SnapshotProvider(Protocol):
    def collect(self) -> Mapping[str, Any]: ...


def canonical_json_bytes(value: object, *, pretty: bool = False) -> bytes:
    if pretty:
        text = json.dumps(
            value,
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        )
    else:
        text = json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    return text.encode("utf-8")


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def parse_utc(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise ReconciliationError(f"{label} is not an ISO-8601 UTC timestamp")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ReconciliationError(f"{label} is not an ISO-8601 UTC timestamp") from exc
    if result.tzinfo is None:
        raise ReconciliationError(f"{label} lacks a timezone")
    return result.astimezone(UTC)


def verify_canonical_repo(root: Path = LOCAL_ROOT) -> Path:
    expected = root.resolve(strict=True)
    current = Path.cwd().resolve(strict=True)
    if current != expected:
        raise ReconciliationError(f"cwd mismatch: {current} != {expected}")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=expected,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode:
        raise ReconciliationError(f"git root check failed: {result.stderr.strip()}")
    observed = Path(result.stdout.strip()).resolve(strict=True)
    if observed != expected:
        raise ReconciliationError(f"git root mismatch: {observed} != {expected}")
    return expected


def verify_local_identities() -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for label, path in EXPECTED_LOCAL_PATHS.items():
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(LOCAL_ROOT.resolve(strict=True))
        except ValueError as exc:
            raise ReconciliationError(f"{label} path is outside canonical repo") from exc
        observed = sha256_file(resolved)
        expected = EXPECTED_LOCAL_HASHES[label]
        if observed != expected:
            raise ReconciliationError(
                f"{label} SHA-256 mismatch: {observed} != {expected}"
            )
        result[label] = {"path": str(resolved), "sha256": observed}
    reconciler = Path(__file__).resolve(strict=True)
    result["reconciler"] = {
        "path": str(reconciler),
        "sha256": sha256_file(reconciler),
    }
    return result


def _load_dispatcher() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "stage1_v10k_parallel_v3_dispatcher_for_claim_reconciliation",
        DISPATCHER_PATH,
    )
    if spec is None or spec.loader is None:
        raise ReconciliationError(f"cannot load dispatcher: {DISPATCHER_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


LOGIN_PROBE = r"""
import base64, hashlib, json, os, stat, sys
from pathlib import Path

root = Path(sys.argv[1])
result_dir = Path(sys.argv[2])
prefix, run_id, transition_id = sys.argv[3:6]

def file_info(path, include_json=False, include_raw=False):
    result = {"path": str(path), "realpath": str(path.resolve(strict=False)),
              "exists": False, "is_file": False, "is_dir": False,
              "is_symlink": False, "size": None, "mtime_ns": None,
              "sha256": None, "json": None, "json_error": None,
              "raw_base64": None}
    try:
        status = path.lstat()
    except OSError:
        return result
    result.update({"exists": True, "is_file": stat.S_ISREG(status.st_mode),
                   "is_dir": stat.S_ISDIR(status.st_mode),
                   "is_symlink": stat.S_ISLNK(status.st_mode),
                   "size": int(status.st_size), "mtime_ns": int(status.st_mtime_ns)})
    if result["is_file"] and not result["is_symlink"]:
        try:
            payload = path.read_bytes()
        except OSError as exc:
            result["json_error"] = type(exc).__name__
            return result
        result["sha256"] = hashlib.sha256(payload).hexdigest()
        if include_raw:
            result["raw_base64"] = base64.b64encode(payload).decode("ascii")
        if include_json:
            try:
                result["json"] = json.loads(payload.decode("utf-8"))
            except (UnicodeDecodeError, ValueError) as exc:
                result["json_error"] = type(exc).__name__
    return result

claim_path = root / ".direct_transition_claims/stage1_v10k" / (transition_id + ".json")
index_path = root / ".direct_transition_claims/stage1_v10k_by_prefix" / (prefix + ".json")
intent_path = root / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
run_dir = root / ".direct_runs/stage1_v10k" / run_id
runtime_claim_dir = root / ".direct_claims/stage1_v10k" / prefix
canonical = result_dir / prefix

paths = {
    "transition_claim": file_info(claim_path, True, True),
    "prefix_index": file_info(index_path, True, True),
    "launch_intent": file_info(intent_path, True, False),
    "dispatch_directory": file_info(dispatch_dir),
    "supervisor_stdout": file_info(dispatch_dir / "supervisor.stdout.log"),
    "supervisor_stderr": file_info(dispatch_dir / "supervisor.stderr.log"),
    "run_directory": file_info(run_dir),
    "runtime_prefix_claim_directory": file_info(runtime_claim_dir),
    "receipt": file_info(run_dir / "receipt.json", True, False),
    "runner_record": file_info(run_dir / "runner.json", True, False),
    "exit_record": file_info(run_dir / "exit.json", True, False),
    "published_record": file_info(run_dir / "published.json", True, False),
    "complete_record": file_info(runtime_claim_dir / "complete.json", True, False),
    "canonical_json": file_info(canonical.with_suffix(".json"), True, False),
    "canonical_npz": file_info(canonical.with_suffix(".npz")),
    "canonical_time": file_info(Path(str(canonical) + ".time.txt")),
}

unexpected_results = []
if result_dir.is_dir():
    for path in sorted(result_dir.iterdir(), key=lambda item: item.name):
        if prefix in path.name:
            unexpected_results.append(file_info(path))

identity_related_paths = []
roots = (
    root / ".direct_transition_claims/stage1_v10k",
    root / ".direct_transition_claims/stage1_v10k_by_prefix",
    root / ".direct_launch_intents/stage1_v10k",
    root / ".direct_locks/stage1_v10k_orphans",
)
identifiers = (prefix, run_id, transition_id)
for directory in roots:
    if not directory.is_dir():
        continue
    for path in sorted(directory.glob("*.json"), key=lambda item: item.name):
        try:
            payload = path.read_bytes()
        except OSError:
            payload = b""
        if any(value.encode() in payload for value in identifiers) or any(
            value in path.name for value in identifiers
        ):
            identity_related_paths.append(file_info(path, True, False))

legacy_orphans = (
    root / ".direct_locks/stage1_v10k.orphan.json",
    root / ".direct_locks/stage1_v10k_orphan_block.json",
)
for path in legacy_orphans:
    if not path.exists():
        continue
    try:
        payload = path.read_bytes()
    except OSError:
        payload = b""
    if any(value.encode() in payload for value in identifiers):
        identity_related_paths.append(file_info(path, True, False))

print(json.dumps({
    "collected_at_utc": __import__("datetime").datetime.now(
        __import__("datetime").timezone.utc
    ).isoformat().replace("+00:00", "Z"),
    "remote_root_realpath": str(root.resolve()),
    "result_dir_realpath": str(result_dir.resolve()),
    "paths": paths,
    "unexpected_result_paths": unexpected_results,
    "identity_related_paths": identity_related_paths,
}, sort_keys=True))
"""


NODE_PROBE = r"""
import json, os, re, socket, sys
from datetime import datetime, timezone
from pathlib import Path

identifiers = json.loads(sys.argv[1])
lock_paths = [Path(value) for value in json.loads(sys.argv[2])]
v10k_pattern = re.compile(r"(?:slepc|v10k|s1.*slice|stage1.*slice)", re.I)

def proc_stat(pid):
    text = Path("/proc") .joinpath(str(pid), "stat").read_text(errors="replace")
    tail = text[text.rfind(")") + 2:].split()
    return {"state": tail[0], "ppid": int(tail[1]), "start_ticks": int(tail[19])}

ancestors = set()
cursor = os.getpid()
for _ in range(32):
    ancestors.add(cursor)
    try:
        cursor = proc_stat(cursor)["ppid"]
    except (OSError, ValueError, IndexError):
        break
    if cursor <= 1 or cursor in ancestors:
        ancestors.add(max(cursor, 1))
        break

def process_record(pid):
    try:
        raw = Path("/proc").joinpath(str(pid), "cmdline").read_bytes()
        argv = [part.decode("utf-8", "replace") for part in raw.split(b"\0") if part]
        stat_value = proc_stat(pid)
        affinity = sorted(os.sched_getaffinity(pid))
    except (OSError, PermissionError, ValueError, IndexError, ProcessLookupError):
        return None
    matched = [value for value in identifiers if any(value in arg for arg in argv)]
    broad = bool(v10k_pattern.search(" ".join(argv)))
    if not matched and not broad:
        return None
    return {"pid": pid, "start_ticks": stat_value["start_ticks"],
            "state": stat_value["state"], "argv": argv,
            "affinity": affinity, "matched_identifiers": matched,
            "broad_v10k_match": broad}

processes = []
for item in Path("/proc").iterdir():
    if not item.name.isdigit():
        continue
    pid = int(item.name)
    if pid in ancestors:
        continue
    record = process_record(pid)
    if record is not None:
        processes.append(record)

lock_objects = []
for path in lock_paths:
    value = {"path": str(path), "realpath": str(path.resolve(strict=False)),
             "exists": False, "is_file": False, "is_symlink": False,
             "device_major": None, "device_minor": None, "inode": None,
             "holders": [], "target_identity_holders": []}
    try:
        status = path.lstat()
    except OSError:
        lock_objects.append(value)
        continue
    value.update({"exists": True, "is_file": path.is_file(),
                  "is_symlink": path.is_symlink(),
                  "device_major": os.major(status.st_dev),
                  "device_minor": os.minor(status.st_dev),
                  "inode": int(status.st_ino)})
    try:
        lines = Path("/proc/locks").read_text(errors="replace").splitlines()
    except OSError:
        lines = []
    for line in lines:
        parts = line.split()
        if len(parts) < 6:
            continue
        device = parts[5].split(":")
        if len(device) != 3:
            continue
        try:
            major, minor, inode = int(device[0], 16), int(device[1], 16), int(device[2])
            pid = int(parts[4])
        except ValueError:
            continue
        if (major, minor, inode) != (
            value["device_major"], value["device_minor"], value["inode"]
        ):
            continue
        holder = {"pid": pid, "raw": line, "process": process_record(pid)}
        value["holders"].append(holder)
        process = holder["process"]
        if isinstance(process, dict) and process.get("matched_identifiers"):
            value["target_identity_holders"].append(holder)
    lock_objects.append(value)

print(json.dumps({
    "node": socket.gethostname().split(".")[0],
    "sampled_at_utc": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    "identifiers": identifiers,
    "target_matches": [item for item in processes if item["matched_identifiers"]],
    "broad_v10k_matches": [item for item in processes if item["broad_v10k_match"]],
    "locks": lock_objects,
}, sort_keys=True))
"""


def expected_remote_paths() -> dict[str, str]:
    run_dir = f"{REMOTE_ROOT}/.direct_runs/stage1_v10k/{RUN_ID}"
    dispatch = f"{REMOTE_ROOT}/.direct_dispatches/stage1_v10k/{RUN_ID}"
    runtime_claim = f"{REMOTE_ROOT}/.direct_claims/stage1_v10k/{PREFIX}"
    canonical = f"{RESULT_DIR}/{PREFIX}"
    return {
        "transition_claim": (
            f"{REMOTE_ROOT}/.direct_transition_claims/stage1_v10k/{TRANSITION_ID}.json"
        ),
        "prefix_index": (
            f"{REMOTE_ROOT}/.direct_transition_claims/stage1_v10k_by_prefix/{PREFIX}.json"
        ),
        "launch_intent": f"{REMOTE_ROOT}/.direct_launch_intents/stage1_v10k/{PREFIX}.json",
        "dispatch_directory": dispatch,
        "supervisor_stdout": f"{dispatch}/supervisor.stdout.log",
        "supervisor_stderr": f"{dispatch}/supervisor.stderr.log",
        "run_directory": run_dir,
        "runtime_prefix_claim_directory": runtime_claim,
        "receipt": f"{run_dir}/receipt.json",
        "runner_record": f"{run_dir}/runner.json",
        "exit_record": f"{run_dir}/exit.json",
        "published_record": f"{run_dir}/published.json",
        "complete_record": f"{runtime_claim}/complete.json",
        "canonical_json": f"{canonical}.json",
        "canonical_npz": f"{canonical}.npz",
        "canonical_time": f"{canonical}.time.txt",
    }


def target_lock_paths() -> list[str]:
    resource_root = f"{REMOTE_ROOT}/.direct_locks/resources"
    return [
        f"{REMOTE_ROOT}/.direct_locks/stage1_v10k_admission_v3.lock",
        f"{REMOTE_ROOT}/.direct_locks/stage1_v10k.lock",
        f"{resource_root}/{NODE}.v10k.lock",
        *(f"{resource_root}/{NODE}.cpu{cpu:03d}.lock" for cpu in CPU_SET),
    ]


class LiveSnapshotProvider:
    """Collect a read-only snapshot over the pinned dispatcher transport."""

    def collect(self) -> Mapping[str, Any]:
        dispatcher = _load_dispatcher()
        identifiers = [PREFIX, RUN_ID, TRANSITION_ID]
        encoded_identifiers = json.dumps(identifiers, separators=(",", ":"))
        encoded_locks = json.dumps(target_lock_paths(), separators=(",", ":"))
        with dispatcher.Session() as session:
            login_result = session.login(
                dispatcher.python_command(
                    LOGIN_PROBE,
                    REMOTE_ROOT,
                    RESULT_DIR,
                    PREFIX,
                    RUN_ID,
                    TRANSITION_ID,
                ),
                timeout=90,
            ).require("claim-only login-state probe")
            login = dispatcher.json_output(login_result.stdout, "claim-only login-state probe")
            process_samples: list[dict[str, Any]] = []
            for sample_index in range(2):
                nodes: dict[str, Any] = {}
                for node in ALL_NODES:
                    result = session.node(
                        node,
                        dispatcher.python_command(
                            NODE_PROBE,
                            encoded_identifiers,
                            encoded_locks,
                        ),
                        timeout=90,
                    ).require(f"claim-only node probe {node}")
                    nodes[node] = dispatcher.json_output(
                        result.stdout,
                        f"claim-only node probe {node}",
                    )
                process_samples.append(
                    {
                        "sample_index": sample_index,
                        "sampled_at_utc": utc_text(datetime.now(UTC)),
                        "nodes": nodes,
                    }
                )
                if sample_index == 0:
                    time.sleep(PROCESS_SAMPLE_MIN_SECONDS)
            queue, node_queues = dispatcher.queue_snapshot(session)
        queue_matches = [
            line
            for line in queue
            if any(identifier in line for identifier in identifiers)
            or re.search(r"(?:slepc|v10k|s1.*slice|stage1.*slice)", line, re.I)
        ]
        return {
            "schema": SNAPSHOT_SCHEMA,
            "collected_at_utc": utc_text(datetime.now(UTC)),
            "remote_read_only": True,
            "remote_mutation_performed": False,
            "login": login,
            "process_samples": process_samples,
            "sample_separation_seconds": PROCESS_SAMPLE_MIN_SECONDS,
            "queue": queue,
            "node_queues": node_queues,
            "target_queue_matches": queue_matches,
            "transport_host_key_sha256": dict(
                dispatcher.EXPECTED_TRANSPORT_HOST_KEY_SHA256
            ),
            "transport_host_key_type": dispatcher.EXPECTED_TRANSPORT_HOST_KEY_TYPE,
            "pins_verified_by_connection_policy": True,
        }


def _require_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ReconciliationError(f"{label} is not an object")
    return value


def _validate_file_info(
    value: object,
    *,
    label: str,
    expected_path: str,
    must_exist: bool,
) -> Mapping[str, Any]:
    info = _require_mapping(value, label)
    if info.get("path") != expected_path or info.get("realpath") != expected_path:
        raise ReconciliationError(f"{label} path/realpath mismatch")
    if info.get("exists") is not must_exist:
        raise ReconciliationError(f"{label} existence mismatch")
    if must_exist:
        if info.get("is_file") is not True or info.get("is_symlink") is not False:
            raise ReconciliationError(f"{label} is not a regular non-symlink file")
        if type(info.get("size")) is not int or info["size"] <= 0:
            raise ReconciliationError(f"{label} has invalid size")
        if type(info.get("mtime_ns")) is not int or info["mtime_ns"] <= 0:
            raise ReconciliationError(f"{label} has invalid mtime_ns")
        if not isinstance(info.get("sha256"), str) or HASH_PATTERN.fullmatch(
            str(info["sha256"])
        ) is None:
            raise ReconciliationError(f"{label} has invalid SHA-256")
    else:
        if any(
            info.get(key) not in (False, None)
            for key in ("is_file", "is_dir", "is_symlink", "size", "mtime_ns", "sha256")
        ):
            raise ReconciliationError(f"{label} absent-file metadata is inconsistent")
    return info


def _validate_claim_payload(value: object) -> Mapping[str, Any]:
    payload = _require_mapping(value, "transition claim payload")
    expected_keys = {
        "state", "claimed_at_utc", "transition_id", "transition_evidence_sha256",
        "transition_generation", "batch_id", "approved_batch_sha256", "prefix",
        "interval", "run_id", "node", "cpu_set", "maximum_concurrent_executions",
        "execution_protocol", "execution_policy", "resource_lock_protocol",
        "transition_claim_path", "transition_claim_prefix_index_path",
        "transition_facts_sha256", "automatic_retry_forbidden",
    }
    if set(payload) != expected_keys:
        raise ReconciliationError("transition claim field set differs")
    expected = {
        "state": "TRANSITION_CLAIMED",
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "batch_id": BATCH_ID,
        "approved_batch_sha256": BATCH_SHA256,
        "prefix": PREFIX,
        "interval": list(INTERVAL),
        "run_id": RUN_ID,
        "node": NODE,
        "cpu_set": list(CPU_SET),
        "maximum_concurrent_executions": 3,
        "execution_protocol": "parallel_v3",
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "resource_lock_protocol": "one_v10k_per_node_plus_12_cpu_locks_v1",
        "transition_claim_path": expected_remote_paths()["transition_claim"],
        "transition_claim_prefix_index_path": expected_remote_paths()["prefix_index"],
        "automatic_retry_forbidden": True,
    }
    differences = {
        key: {"expected": wanted, "observed": payload.get(key)}
        for key, wanted in expected.items()
        if payload.get(key) != wanted
    }
    if differences:
        raise ReconciliationError(f"transition claim identity differs: {differences}")
    parse_utc(payload.get("claimed_at_utc"), "transition claim claimed_at_utc")
    facts_hash = payload.get("transition_facts_sha256")
    if not isinstance(facts_hash, str) or HASH_PATTERN.fullmatch(facts_hash) is None:
        raise ReconciliationError("transition_facts_sha256 is invalid")
    return payload


def validate_snapshot(
    snapshot: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    observed_now = (now or datetime.now(UTC)).astimezone(UTC)
    if snapshot.get("schema") != SNAPSHOT_SCHEMA:
        raise ReconciliationError("remote snapshot schema mismatch")
    if snapshot.get("remote_read_only") is not True:
        raise ReconciliationError("remote snapshot is not marked read-only")
    if snapshot.get("remote_mutation_performed") is not False:
        raise ReconciliationError("remote mutation was reported")
    collected_at = parse_utc(snapshot.get("collected_at_utc"), "snapshot collected_at_utc")
    if collected_at > observed_now + SNAPSHOT_FUTURE_SKEW:
        raise ReconciliationError("remote snapshot timestamp is in the future")
    if observed_now - collected_at > SNAPSHOT_MAX_AGE:
        raise ReconciliationError("remote snapshot is stale")

    login = _require_mapping(snapshot.get("login"), "login snapshot")
    if login.get("remote_root_realpath") != REMOTE_ROOT:
        raise ReconciliationError("remote root identity mismatch")
    if login.get("result_dir_realpath") != RESULT_DIR:
        raise ReconciliationError("remote result directory identity mismatch")
    paths = _require_mapping(login.get("paths"), "remote paths")
    expected_paths = expected_remote_paths()
    if set(paths) != set(expected_paths):
        raise ReconciliationError("remote path observation set differs")
    claim = _validate_file_info(
        paths["transition_claim"],
        label="transition claim",
        expected_path=expected_paths["transition_claim"],
        must_exist=True,
    )
    index = _validate_file_info(
        paths["prefix_index"],
        label="prefix index",
        expected_path=expected_paths["prefix_index"],
        must_exist=True,
    )
    if claim.get("sha256") != CLAIM_SHA256 or index.get("sha256") != CLAIM_SHA256:
        raise ReconciliationError("claim or prefix-index SHA-256 differs")
    if claim.get("size") != index.get("size"):
        raise ReconciliationError("claim and prefix-index sizes differ")
    if claim.get("raw_base64") != index.get("raw_base64"):
        raise ReconciliationError("claim and prefix-index bytes differ")
    if claim.get("json_error") is not None or index.get("json_error") is not None:
        raise ReconciliationError("claim or prefix-index JSON is unreadable")
    if claim.get("json") != index.get("json"):
        raise ReconciliationError("claim and prefix-index payloads differ")
    claim_payload = _validate_claim_payload(claim.get("json"))

    absent_labels = set(expected_paths) - {"transition_claim", "prefix_index"}
    for label in sorted(absent_labels):
        _validate_file_info(
            paths[label],
            label=label,
            expected_path=expected_paths[label],
            must_exist=False,
        )
    if login.get("unexpected_result_paths") != []:
        raise ReconciliationError("target-prefix result path is present")
    related = login.get("identity_related_paths")
    if not isinstance(related, list):
        raise ReconciliationError("identity-related path inventory is invalid")
    related_paths = {item.get("path") for item in related if isinstance(item, Mapping)}
    if related_paths != {
        expected_paths["transition_claim"],
        expected_paths["prefix_index"],
    } or len(related) != 2:
        raise ReconciliationError(f"unexpected identity-related paths: {related_paths}")

    samples = snapshot.get("process_samples")
    if not isinstance(samples, list) or len(samples) != 2:
        raise ReconciliationError("exactly two process samples are required")
    sample_times: list[datetime] = []
    lock_path_set = set(target_lock_paths())
    for sample_index, sample_value in enumerate(samples):
        sample = _require_mapping(sample_value, f"process sample {sample_index}")
        if sample.get("sample_index") != sample_index:
            raise ReconciliationError("process sample index mismatch")
        sample_times.append(
            parse_utc(sample.get("sampled_at_utc"), f"process sample {sample_index} timestamp")
        )
        nodes = _require_mapping(sample.get("nodes"), f"process sample {sample_index} nodes")
        if set(nodes) != set(ALL_NODES):
            raise ReconciliationError("all seven node observations are required")
        for node, node_value in nodes.items():
            payload = _require_mapping(node_value, f"{node} process observation")
            if payload.get("node") != node:
                raise ReconciliationError(f"node identity mismatch for {node}")
            if payload.get("identifiers") != [PREFIX, RUN_ID, TRANSITION_ID]:
                raise ReconciliationError(f"identifier set mismatch for {node}")
            if payload.get("target_matches") != []:
                raise ReconciliationError(f"target process exists on {node}")
            if payload.get("broad_v10k_matches") != []:
                raise ReconciliationError(f"V10k-like process exists on {node}")
            locks = payload.get("locks")
            if not isinstance(locks, list) or {
                item.get("path") for item in locks if isinstance(item, Mapping)
            } != lock_path_set:
                raise ReconciliationError(f"lock observation set differs on {node}")
            for lock in locks:
                lock_value = _require_mapping(lock, f"{node} lock observation")
                if lock_value.get("target_identity_holders") != []:
                    raise ReconciliationError(
                        f"target identity holds a protected lock on {node}"
                    )
                if lock_value.get("exists") is True and (
                    lock_value.get("is_file") is not True
                    or lock_value.get("is_symlink") is not False
                    or type(lock_value.get("inode")) is not int
                    or lock_value["inode"] <= 0
                ):
                    raise ReconciliationError(f"invalid protected lock object on {node}")
    separation = (sample_times[1] - sample_times[0]).total_seconds()
    declared_separation = snapshot.get("sample_separation_seconds")
    if not isinstance(declared_separation, (int, float)):
        raise ReconciliationError("declared process-sample separation is invalid")
    if separation < PROCESS_SAMPLE_MIN_SECONDS or separation > PROCESS_SAMPLE_MAX_SECONDS:
        raise ReconciliationError(f"process samples have invalid separation: {separation}")

    if snapshot.get("target_queue_matches") != []:
        raise ReconciliationError("target V10k queue match is present")
    node_queues = snapshot.get("node_queues")
    if not isinstance(node_queues, Mapping) or set(node_queues) != set(ALL_NODES):
        raise ReconciliationError("all-node queue evidence is incomplete")
    pins = snapshot.get("transport_host_key_sha256")
    if pins != {
        "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
        "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
    }:
        raise ReconciliationError("transport host-key pins differ")
    if snapshot.get("transport_host_key_type") != "ssh-ed25519":
        raise ReconciliationError("transport host-key type differs")
    if snapshot.get("pins_verified_by_connection_policy") is not True:
        raise ReconciliationError("transport pins were not verified by connection policy")

    return {
        "claim": dict(claim),
        "prefix_index": dict(index),
        "claim_payload": dict(claim_payload),
        "process_sample_separation_seconds": separation,
    }


def build_ledger(
    snapshot: Mapping[str, Any],
    implementation_identity: Mapping[str, Any],
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    generated = (now or datetime.now(UTC)).astimezone(UTC)
    validated = validate_snapshot(snapshot, now=generated)
    observations_sha256 = sha256_bytes(canonical_json_bytes(snapshot))
    claim = validated["claim"]
    index = validated["prefix_index"]
    ledger: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at_utc": utc_text(generated),
        "canonical_local_root": str(LOCAL_ROOT.resolve(strict=True)),
        "remote_root": REMOTE_ROOT,
        "read_only_reconciliation": True,
        "remote_mutation_performed": False,
        "reconciliation_conclusion": "pre_intent_claim_consumed_no_scientific_run",
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "identity": {
            "batch_id": BATCH_ID,
            "approved_batch_sha256": BATCH_SHA256,
            "prefix": PREFIX,
            "interval": [str(value) for value in INTERVAL],
            "run_id": RUN_ID,
            "transition_id": TRANSITION_ID,
            "transition_evidence_path": str(TRANSITION_EVIDENCE_PATH.resolve(strict=True)),
            "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
            "transition_generation": TRANSITION_GENERATION,
            "claimed_node": NODE,
            "claimed_cpu_set": list(CPU_SET),
        },
        "claim_evidence": {
            "claim": claim,
            "prefix_index": index,
            "byte_identical": True,
            "payload_identical": True,
            "payload_identity_verified": True,
            "claim_created_at_utc": validated["claim_payload"]["claimed_at_utc"],
            "automatic_retry_forbidden": True,
        },
        "absence_evidence": {
            "paths": {
                key: value
                for key, value in _require_mapping(
                    _require_mapping(snapshot["login"], "login snapshot").get("paths"),
                    "remote paths",
                ).items()
                if key not in {"transition_claim", "prefix_index"}
            },
            "unexpected_result_paths": [],
            "identity_related_paths": _require_mapping(
                snapshot["login"], "login snapshot"
            )["identity_related_paths"],
            "process_samples": snapshot["process_samples"],
            "sample_separation_seconds": validated[
                "process_sample_separation_seconds"
            ],
            "all_seven_nodes_complete": True,
            "double_sample_process_absence_verified": True,
            "all_nonprocess_paths_absent_verified": True,
            "target_queue_matches": [],
            "queue_snapshot": snapshot["queue"],
            "node_queue_snapshot": snapshot["node_queues"],
            "target_lock_holder_absence_verified": True,
        },
        "transport_evidence": {
            "host_key_type": snapshot["transport_host_key_type"],
            "host_key_sha256": snapshot["transport_host_key_sha256"],
            "pins_verified": True,
        },
        "implementation_identity": dict(implementation_identity),
        "observations_sha256": observations_sha256,
    }
    ledger["ledger_payload_sha256"] = sha256_bytes(canonical_json_bytes(ledger))
    return ledger


def write_o_excl_json(path: Path, value: Mapping[str, Any]) -> tuple[Path, str]:
    root = LOCAL_ROOT.resolve(strict=True)
    candidate = path if path.is_absolute() else root / path
    parent = candidate.parent.resolve(strict=True)
    try:
        parent.relative_to(root)
    except ValueError as exc:
        raise ReconciliationError("ledger output parent is outside canonical repo") from exc
    if candidate.parent.absolute() != parent:
        raise ReconciliationError("ledger output parent traverses a symlink")
    target = parent / candidate.name
    if target.suffix.lower() != ".json":
        raise ReconciliationError("ledger output must have a .json suffix")
    if target.exists() or target.is_symlink():
        raise ReconciliationError(f"ledger output already exists: {target}")
    payload = canonical_json_bytes(value, pretty=True) + b"\n"
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o440)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(descriptor, payload[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    os.chmod(target, 0o440)
    return target, sha256_file(target)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true", help="Write one O_EXCL ledger.")
    parser.add_argument(
        "--output",
        type=Path,
        help="Absent .json target inside the canonical repository.",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    provider_factory: Callable[[], SnapshotProvider] = LiveSnapshotProvider,
) -> int:
    try:
        args = parse_args(argv)
        if args.write != (args.output is not None):
            raise ReconciliationError("--write and --output must be supplied together")
        verify_canonical_repo()
        implementation = verify_local_identities()
        snapshot = provider_factory().collect()
        ledger = build_ledger(snapshot, implementation)
        summary = {
            "event": "stage1_v10k_claim_only_reconciliation_verified",
            "write_performed": False,
            "remote_read_only": True,
            "remote_mutation_performed": False,
            "prefix": PREFIX,
            "run_id": RUN_ID,
            "transition_id": TRANSITION_ID,
            "reconciliation_conclusion": ledger["reconciliation_conclusion"],
            "observations_sha256": ledger["observations_sha256"],
            "ledger_payload_sha256": ledger["ledger_payload_sha256"],
        }
        print(json.dumps(summary, sort_keys=True), flush=True)
        if not args.write:
            return 0
        output, digest = write_o_excl_json(args.output, ledger)
        print(
            json.dumps(
                {
                    **summary,
                    "event": "stage1_v10k_claim_only_reconciliation_written",
                    "write_performed": True,
                    "output": str(output),
                    "sha256": digest,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 0
    except ReconciliationError as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_claim_only_reconciliation_blocked",
                    "write_performed": False,
                    "remote_mutation_performed": False,
                    "launch_performed": False,
                    "error": str(exc),
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
