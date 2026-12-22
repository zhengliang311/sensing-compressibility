"""Read-only evidence collector for the Stage 1 V10k parallel-v3 coordinator.

The default command samples the live GPU2 -> HPC state and prints a plan.  It
does not launch, copy, delete, or modify any remote object.  A transition file
is written only when both ``--write-selected-prefix`` and ``--output`` are
provided, the requested prefix is exactly the coordinator's current
``plan.selected``, and every fact needed by that transition is machine-verified.
The output is created with ``O_EXCL`` and is never overwritten.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
import re
import stat
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Protocol

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts" / "revision"
COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v3.py"
DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
COLLECTION_LEDGER_SCHEMA = "stage1_v10k_nonoverwriting_collection_v1"
BOUNDARY_REVIEW_LEDGER_SCHEMA = "stage1_v10k_boundary_review_v1"
BOUNDARY_REVIEW_METHOD = "verified_boundary_reconciliation_v1"
BOUNDARY_REVIEW_CONCLUSIONS = {
    True: "sibling_release_approved",
    False: "sibling_release_withheld",
}
HOST_KEY_PINS_SCHEMA = "stage1_v10k_transport_host_key_pins_v1"
REMOTE_SNAPSHOT_SCHEMA = "stage1_v10k_remote_snapshot_v1"
COLLECTOR_SCHEMA = "stage1_v10k_parallel_v3_collector_v1"
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
RUN_ID_PATTERN = re.compile(r"[A-Za-z0-9_.-]{1,200}")
ARTIFACTS = ("json", "npz", "time", "log")
LEGACY_NODE = "node007"
HEARTBEAT_MAX_AGE_SECONDS = 600.0
SNAPSHOT_MAX_AGE = timedelta(minutes=5)
SNAPSHOT_FUTURE_SKEW = timedelta(minutes=1)
ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
CPU_NODES = tuple(f"node{number:03d}" for number in range(1, 7))
EXPECTED_REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
EXPECTED_RESULT_DIR = (
    EXPECTED_REMOTE_ROOT + "/figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
    "v10k_slepc_slices_r2"
)
RECONCILED_PRE_SCIENCE_PREFIX = "all4_w10_10437500_10468750_recert_r1"
RECONCILED_PRE_SCIENCE_RUN_ID = "p0_10437500_10468750_20260831T215742Z_6983d277"
RECONCILED_PRE_SCIENCE_INTENT_SHA256 = (
    "7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000"
)
RECONCILED_PRE_SCIENCE_INTENT_SIZE = 950
RECONCILED_PRE_SCIENCE_STDOUT_SHA256 = (
    "30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392"
)
RECONCILED_PRE_SCIENCE_STDERR_SHA256 = (
    "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
)
RECONCILED_PRE_SCIENCE_PATHS = {
    "intent": (
        EXPECTED_REMOTE_ROOT
        + "/.direct_launch_intents/stage1_v10k/"
        + RECONCILED_PRE_SCIENCE_PREFIX
        + ".json"
    ),
    "dispatch_dir": (
        EXPECTED_REMOTE_ROOT + "/.direct_dispatches/stage1_v10k/" + RECONCILED_PRE_SCIENCE_RUN_ID
    ),
    "supervisor_stdout": (
        EXPECTED_REMOTE_ROOT
        + "/.direct_dispatches/stage1_v10k/"
        + RECONCILED_PRE_SCIENCE_RUN_ID
        + "/supervisor.stdout.log"
    ),
    "supervisor_stderr": (
        EXPECTED_REMOTE_ROOT
        + "/.direct_dispatches/stage1_v10k/"
        + RECONCILED_PRE_SCIENCE_RUN_ID
        + "/supervisor.stderr.log"
    ),
    "run_dir": (
        EXPECTED_REMOTE_ROOT + "/.direct_runs/stage1_v10k/" + RECONCILED_PRE_SCIENCE_RUN_ID
    ),
    "claim_dir": (
        EXPECTED_REMOTE_ROOT + "/.direct_claims/stage1_v10k/" + RECONCILED_PRE_SCIENCE_PREFIX
    ),
    "result_dir": EXPECTED_RESULT_DIR,
    "json": EXPECTED_RESULT_DIR + "/" + RECONCILED_PRE_SCIENCE_PREFIX + ".json",
    "npz": EXPECTED_RESULT_DIR + "/" + RECONCILED_PRE_SCIENCE_PREFIX + ".npz",
    "time": (EXPECTED_RESULT_DIR + "/" + RECONCILED_PRE_SCIENCE_PREFIX + ".time.txt"),
}
TRANSPORT_HOST_IDENTITIES = {
    "gateway": {
        "host": "tf290q6n.zjz-service.cn",
        "port": 23035,
        "username": "erzhu419",
    },
    "hpc": {
        "host": "202.197.46.16",
        "port": 22,
        "username": "zhengliang01",
    },
}
EXPECTED_TRANSPORT_HOST_KEY_SHA256 = {
    # OpenSSH SHA256:JXuWH8T+QZ2lGACDGCfdAk9SnF7LLpH2U3v67lu6ouU
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    # OpenSSH SHA256:nEYdOMuqEhP1AK549QTiNpQu7G+mr3Zj1FOFJjcNSgE
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
}


class CollectionError(RuntimeError):
    """A fail-closed evidence collection or validation error."""


def _sealed_source_bytes(path: Path) -> tuple[Path, bytes]:
    """Return reviewed source bytes without ever consulting a bytecode cache."""

    if path.is_symlink():
        raise CollectionError(f"project dependency is a symlink: {path}")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise CollectionError(f"project dependency traverses a symlink: {path}")
    marker = sys.modules.get("stage1_v5_secure_runtime")
    if marker is not None:
        sources = getattr(marker, "project_sources", None)
        source = sources.get(resolved) if isinstance(sources, Mapping) else None
        if not isinstance(source, bytes):
            raise CollectionError(f"sealed project source is missing: {path.name}")
        return resolved, source
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CollectionError(f"project dependency is not regular: {path}")
        chunks: list[bytes] = []
        while chunk := os.read(descriptor, 1024 * 1024):
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    source = b"".join(chunks)
    if (after.st_dev, after.st_ino, after.st_size) != (
        before.st_dev,
        before.st_ino,
        before.st_size,
    ) or len(source) != before.st_size:
        raise CollectionError(f"project dependency changed while reading: {path}")
    return resolved, source


def _load_module(name: str, path: Path) -> ModuleType:
    resolved, source = _sealed_source_bytes(path)
    previous = sys.modules.pop(name, None)
    module = ModuleType(name)
    module.__file__ = str(resolved)
    module.__package__ = ""
    sys.modules[name] = module
    try:
        exec(compile(source, str(resolved), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        if previous is not None:
            sys.modules[name] = previous
        raise
    return module


COORDINATOR = _load_module("stage1_v10k_parallel_coordinator_for_collector", COORDINATOR_PATH)


def load_dispatcher() -> ModuleType:
    """Load the dispatcher lazily so unit tests never initialize SSH code."""

    return _load_module("stage1_v10k_parallel_dispatcher_for_collector", DISPATCHER_PATH)


def utc_now() -> datetime:
    return datetime.now(UTC)


def utc_text(value: datetime) -> str:
    """Return the one canonical, second-resolution UTC representation."""

    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_utc_text(value: object, label: str) -> datetime:
    if (
        not isinstance(value, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            value,
        )
        is None
    ):
        raise CollectionError(f"{label} must be a canonical UTC timestamp")
    try:
        parsed = datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    except ValueError as exc:
        raise CollectionError(f"{label} is not a valid canonical UTC timestamp") from exc
    return parsed


def canonical_json_bytes(value: object) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CollectionError("evidence is not canonical-JSON serializable") from exc


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_digest(value: object) -> str:
    return sha256_bytes(canonical_json_bytes(value))


def _require_hash(value: object, label: str) -> str:
    if not isinstance(value, str) or HASH_PATTERN.fullmatch(value) is None:
        raise CollectionError(f"{label} is not a lowercase SHA256")
    return value


def _require_dict(value: object, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise CollectionError(f"{label} must be an object")
    return value


def _float_equal(value: object, expected: object) -> bool:
    try:
        return float(value) == float(expected)
    except (TypeError, ValueError):
        return False


def _inside_root(path: Path, root: Path, label: str) -> Path:
    resolved_root = root.resolve(strict=True)
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise CollectionError(f"{label} is outside the canonical repository: {resolved}") from exc
    return resolved


@dataclass(frozen=True)
class LedgerSnapshot:
    path: Path
    sha256: str
    value: Mapping[str, Any]


@dataclass(frozen=True)
class HostKeyPins:
    path: Path
    sha256: str
    values: Mapping[str, str]


@dataclass(frozen=True)
class BoundaryReviewLedger:
    path: Path
    sha256: str
    value: Mapping[str, Any]


class SnapshotProvider(Protocol):
    def collect(self) -> Mapping[str, Any]: ...


TERMINAL_PROBE = r"""
import hashlib, json, os, re, stat, sys
from pathlib import Path

root = Path(sys.argv[1])
result_dir = Path(sys.argv[2])
legacy_prefix, legacy_run_id = sys.argv[3], sys.argv[4]
(
    reconciled_prefix,
    reconciled_run_id,
    reconciled_intent_sha256,
    reconciled_stdout_sha256,
    reconciled_stderr_sha256,
) = sys.argv[5:10]
prefix_pattern = re.compile(r"all4_w10_[0-9]{8}_[0-9]{8}_recert_r[0-9]+")
run_pattern = re.compile(r"[A-Za-z0-9_.-]{1,200}")

def file_info(path):
    result = {"path": str(path), "realpath": None,
              "exists": False, "is_file": False,
              "is_dir": False,
              "is_symlink": False, "size": None, "mtime_ns": None,
              "sha256": None}
    try:
        result["realpath"] = str(path.resolve(strict=False))
        status = path.lstat()
    except OSError:
        return result
    result["exists"] = True
    result["is_symlink"] = stat.S_ISLNK(status.st_mode)
    result["is_file"] = stat.S_ISREG(status.st_mode)
    result["is_dir"] = stat.S_ISDIR(status.st_mode)
    result["size"] = int(status.st_size)
    result["mtime_ns"] = int(status.st_mtime_ns)
    if result["is_file"] and not result["is_symlink"]:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        result["sha256"] = digest.hexdigest()
    return result

def json_record(path):
    info = file_info(path)
    value, error = None, None
    if info["is_file"] and not info["is_symlink"]:
        try:
            payload = path.read_bytes()
            if hashlib.sha256(payload).hexdigest() != info["sha256"]:
                raise RuntimeError("file_changed_during_bound_json_read")
            value = json.loads(payload.decode("utf-8"))
        except (OSError, UnicodeDecodeError, ValueError, RuntimeError) as exc:
            error = type(exc).__name__
    return {"file": info, "value": value, "error": error}

def record(prefix, run_id, intent_path=None):
    run_dir = root / ".direct_runs/stage1_v10k" / run_id
    claim_dir = root / ".direct_claims/stage1_v10k" / prefix
    dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
    canonical = result_dir / prefix
    artifact_paths = {
        "json": canonical.with_suffix(".json"),
        "npz": canonical.with_suffix(".npz"),
        "time": Path(str(canonical) + ".time.txt"),
        "log": dispatch_dir / "supervisor.stdout.log",
    }
    component_paths = {
        "solver_stdout": run_dir / "solver.stdout.log",
        "solver_stderr": run_dir / "solver.stderr.log",
        "supervisor_stderr": dispatch_dir / "supervisor.stderr.log",
    }
    return {
        "prefix": prefix,
        "run_id": run_id,
        "intent": json_record(intent_path) if intent_path is not None else None,
        "receipt": json_record(run_dir / "receipt.json"),
        "runner": json_record(run_dir / "runner.json"),
        "exit": json_record(run_dir / "exit.json"),
        "published": json_record(run_dir / "published.json"),
        "complete": json_record(claim_dir / "complete.json"),
        "remote_paths": {key: str(path) for key, path in artifact_paths.items()},
        "remote_files": {key: file_info(path) for key, path in artifact_paths.items()},
        "log_components": {
            key: file_info(path) for key, path in component_paths.items()
        },
        "run_dir": str(run_dir),
        "claim_dir": str(claim_dir),
        "dispatch_dir": str(dispatch_dir),
    }

def exact_reconciled_attempt(intent_path, intent):
    expected_intent_path = (
        root / ".direct_launch_intents/stage1_v10k" / (reconciled_prefix + ".json")
    )
    run_dir = root / ".direct_runs/stage1_v10k" / reconciled_run_id
    claim_dir = root / ".direct_claims/stage1_v10k" / reconciled_prefix
    dispatch_dir = root / ".direct_dispatches/stage1_v10k" / reconciled_run_id
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    canonical_paths = {
        "json": result_dir / (reconciled_prefix + ".json"),
        "npz": result_dir / (reconciled_prefix + ".npz"),
        "time": result_dir / (reconciled_prefix + ".time.txt"),
    }
    observations = {
        "intent": intent,
        "dispatch_dir": file_info(dispatch_dir),
        "supervisor_stdout": file_info(stdout_path),
        "supervisor_stderr": file_info(stderr_path),
        "run_dir": file_info(run_dir),
        "claim_dir": file_info(claim_dir),
        "result_dir": file_info(result_dir),
        "canonical_files": {
            label: file_info(path) for label, path in canonical_paths.items()
        },
        "unexpected_result_paths": [
            file_info(path)
            for path in sorted(result_dir.iterdir())
            if reconciled_prefix in path.name
        ] if result_dir.is_dir() else None,
    }
    value = intent.get("value")
    reasons = []
    if intent_path != expected_intent_path:
        reasons.append("intent_path_mismatch")
    if (
        intent.get("error") is not None
        or not isinstance(value, dict)
        or value.get("prefix") != reconciled_prefix
        or value.get("run_id") != reconciled_run_id
    ):
        reasons.append("intent_identity_mismatch")
    intent_file = intent.get("file", {})
    if (
        intent_file.get("path") != str(expected_intent_path)
        or intent_file.get("realpath") != str(expected_intent_path)
        or intent_file.get("exists") is not True
        or intent_file.get("is_file") is not True
        or intent_file.get("is_symlink") is not False
        or intent_file.get("size") != 950
        or intent_file.get("sha256") != reconciled_intent_sha256
    ):
        reasons.append("intent_file_mismatch")
    for label, expected_path, expected_hash, expected_size in (
        ("supervisor_stdout", stdout_path, reconciled_stdout_sha256, 1114),
        ("supervisor_stderr", stderr_path, reconciled_stderr_sha256, 0),
    ):
        info = observations[label]
        if (
            info.get("path") != str(expected_path)
            or info.get("realpath") != str(expected_path)
            or info.get("exists") is not True
            or info.get("is_file") is not True
            or info.get("is_symlink") is not False
            or info.get("size") != expected_size
            or info.get("sha256") != expected_hash
        ):
            reasons.append(label + "_mismatch")
    dispatch_info = observations["dispatch_dir"]
    if (
        dispatch_info.get("path") != str(dispatch_dir)
        or dispatch_info.get("realpath") != str(dispatch_dir)
        or dispatch_info.get("exists") is not True
        or dispatch_info.get("is_dir") is not True
        or dispatch_info.get("is_symlink") is not False
    ):
        reasons.append("dispatch_dir_mismatch")
    result_info = observations["result_dir"]
    if (
        result_info.get("path") != str(result_dir)
        or result_info.get("realpath") != str(result_dir)
        or result_info.get("exists") is not True
        or result_info.get("is_dir") is not True
        or result_info.get("is_symlink") is not False
    ):
        reasons.append("result_dir_mismatch")
    for label, expected_path in (("run_dir", run_dir), ("claim_dir", claim_dir)):
        info = observations[label]
        if (
            info.get("path") != str(expected_path)
            or info.get("realpath") != str(expected_path)
            or info.get("exists") is not False
        ):
            reasons.append(label + "_present_or_mismatched")
    for label, expected_path in canonical_paths.items():
        info = observations["canonical_files"][label]
        if (
            info.get("path") != str(expected_path)
            or info.get("realpath") != str(expected_path)
            or info.get("exists") is not False
        ):
            reasons.append("canonical_" + label + "_present_or_mismatched")
    if observations["unexpected_result_paths"] != []:
        reasons.append("target_prefix_result_path_present")
    return {
        "prefix": reconciled_prefix,
        "run_id": reconciled_run_id,
        "state": (
            "nonprocess_evidence_verified"
            if not reasons
            else "nonprocess_evidence_mismatch"
        ),
        "nonprocess_reconciliation_verified": not reasons,
        "diagnostics": reasons,
        **observations,
    }

records = {}
reconciled_candidates = []
intent_root = root / ".direct_launch_intents/stage1_v10k"
for path in sorted(intent_root.glob("*.json")) if intent_root.is_dir() else []:
    intent = json_record(path)
    value = intent.get("value")
    if (
        path.stem == reconciled_prefix
        or (
            isinstance(value, dict)
            and (
                value.get("prefix") == reconciled_prefix
                or value.get("run_id") == reconciled_run_id
            )
        )
    ):
        reconciled_candidates.append(exact_reconciled_attempt(path, intent))
        continue
    if not isinstance(value, dict):
        records["__invalid_intent__:" + path.name] = {
            "intent": intent, "prefix": None, "run_id": None,
        }
        continue
    prefix, run_id = str(value.get("prefix", "")), str(value.get("run_id", ""))
    if (
        prefix_pattern.fullmatch(prefix) is None
        or run_pattern.fullmatch(run_id) is None
        or path.stem != prefix
        or prefix in records
    ):
        records["__invalid_intent__:" + path.name] = {
            "intent": intent, "prefix": prefix, "run_id": run_id,
        }
        continue
    records[prefix] = record(prefix, run_id, path)

if legacy_prefix not in records:
    records[legacy_prefix] = record(legacy_prefix, legacy_run_id)

if len(reconciled_candidates) == 1:
    reconciled_attempt = reconciled_candidates[0]
else:
    reconciled_attempt = {
        "prefix": reconciled_prefix,
        "run_id": reconciled_run_id,
        "state": "missing_or_duplicate",
        "nonprocess_reconciliation_verified": False,
        "diagnostics": ["expected_exactly_one_reconciled_intent"],
        "candidate_count": len(reconciled_candidates),
        "candidates": reconciled_candidates,
    }

legacy_orphan = root / ".direct_locks/stage1_v10k.orphan.json"
parallel_orphan_root = root / ".direct_locks/stage1_v10k_orphans"
orphans = [file_info(legacy_orphan)] if legacy_orphan.exists() else []
if parallel_orphan_root.is_dir():
    orphans.extend(file_info(path) for path in sorted(parallel_orphan_root.glob("*.json")))

print(json.dumps({
    "records": records,
    "reconciled_pre_science_attempt": reconciled_attempt,
    "orphan_markers": orphans,
    "root_realpath": str(root.resolve()),
    "result_dir_realpath": str(result_dir.resolve()),
}, sort_keys=True))
"""


LOCK_HOLDER_PROBE = r"""
import json, os, sys
from pathlib import Path

paths = [Path(value) for value in sys.argv[1:]]
targets = {}
for path in paths:
    try:
        status = path.stat()
        targets[str(path)] = {"device": int(status.st_dev), "inode": int(status.st_ino),
                              "exists": True, "holders": []}
    except OSError:
        targets[str(path)] = {"device": None, "inode": None, "exists": False,
                              "holders": []}
uid = os.getuid()
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit():
        continue
    try:
        status_text = (entry / "status").read_text(errors="replace")
        uid_line = next(line for line in status_text.splitlines() if line.startswith("Uid:"))
        if int(uid_line.split()[1]) != uid:
            continue
        fd_root = entry / "fd"
        for fd_path in fd_root.iterdir():
            try:
                fd_status = fd_path.stat()
            except OSError:
                continue
            key = (int(fd_status.st_dev), int(fd_status.st_ino))
            for path, target in targets.items():
                if target["exists"] and key == (target["device"], target["inode"]):
                    target["holders"].append({"pid": int(entry.name), "fd": int(fd_path.name)})
    except (OSError, StopIteration, ValueError):
        continue
print(json.dumps({"uid": uid, "targets": targets}, sort_keys=True))
"""


IDENTITY_PROCESS_PROBE = r"""
import base64, json, os, sys
from pathlib import Path

identifiers = json.loads(base64.b64decode(sys.argv[1], validate=True))
if not isinstance(identifiers, list) or any(
    not isinstance(value, str) or not value for value in identifiers
):
    raise SystemExit(71)
matches = []
uid = os.getuid()
for entry in Path("/proc").iterdir():
    if not entry.name.isdigit() or int(entry.name) == os.getpid():
        continue
    pid = int(entry.name)
    try:
        if entry.stat().st_uid != uid:
            continue
        raw = (entry / "cmdline").read_bytes()
        argv = [
            item.decode("utf-8", "surrogateescape")
            for item in raw.split(b"\0") if item
        ]
        found = sorted(value for value in identifiers if value.encode() in raw)
        if not found:
            continue
        stat_raw = (entry / "stat").read_text()
        closing = stat_raw.rfind(")")
        fields = stat_raw[closing + 2:].split()
        matches.append({
            "pid": pid,
            "start_ticks": int(fields[19]),
            "affinity": sorted(os.sched_getaffinity(pid)),
            "argv": argv,
            "matched_identifiers": found,
        })
    except (OSError, ValueError):
        continue
print(json.dumps({"identifiers": identifiers, "matches": matches}, sort_keys=True))
"""


class LiveSnapshotProvider:
    """Collect a read-only, fail-closed snapshot through the approved dispatcher transport."""

    def __init__(self, dispatcher_loader: Callable[[], ModuleType] = load_dispatcher) -> None:
        self._dispatcher_loader = dispatcher_loader

    @staticmethod
    def _server_key_sha256(client: Any) -> str:
        transport = client.get_transport()
        if transport is None or not transport.is_active():
            raise CollectionError("SSH transport is not active")
        return hashlib.sha256(transport.get_remote_server_key().asbytes()).hexdigest()

    @staticmethod
    def _terminal_projection(probe: Mapping[str, Any], active_run_ids: set[str]) -> dict[str, Any]:
        records = _require_dict(probe.get("records"), "terminal probe records")
        return {
            "records": {
                key: value
                for key, value in records.items()
                if not isinstance(value, dict) or str(value.get("run_id", "")) not in active_run_ids
            },
            "reconciled_pre_science_attempt": probe.get("reconciled_pre_science_attempt"),
        }

    def collect(self) -> Mapping[str, Any]:
        dispatcher = self._dispatcher_loader()
        try:
            with dispatcher.Session() as session:
                queue, node_queues = dispatcher.queue_snapshot(session)
                process_scans = {
                    node: dispatcher.process_scan(session, node) for node in dispatcher.ALL_NODES
                }
                peers: list[dict[str, Any]] = []
                for node, lines in process_scans.items():
                    if not lines:
                        continue
                    summary = dispatcher._authorized_peer(session, node, lines)
                    live = dispatcher.live_probe(
                        session,
                        node,
                        str(summary["run_id"]),
                        int(summary["supervisor_pid"]),
                    )
                    peers.append({"summary": summary, "live": live})

                active_run_ids = {str(item["summary"]["run_id"]) for item in peers}
                terminal_command = dispatcher.python_command(
                    TERMINAL_PROBE,
                    dispatcher.REMOTE_ROOT,
                    dispatcher.RESULT_DIR,
                    COORDINATOR.LEGACY_PREFIX,
                    COORDINATOR.LEGACY_RUN_ID,
                    RECONCILED_PRE_SCIENCE_PREFIX,
                    RECONCILED_PRE_SCIENCE_RUN_ID,
                    RECONCILED_PRE_SCIENCE_INTENT_SHA256,
                    RECONCILED_PRE_SCIENCE_STDOUT_SHA256,
                    RECONCILED_PRE_SCIENCE_STDERR_SHA256,
                )
                first = dispatcher.json_output(
                    session.login(terminal_command, timeout=300)
                    .require("first read-only terminal evidence probe")
                    .stdout,
                    "first read-only terminal evidence probe",
                )
                first_records = _require_dict(first.get("records"), "first terminal records")
                identifiers = sorted(
                    {
                        RECONCILED_PRE_SCIENCE_PREFIX,
                        RECONCILED_PRE_SCIENCE_RUN_ID,
                    }
                    | {
                        str(value)
                        for record in first_records.values()
                        if isinstance(record, dict)
                        for value in (record.get("prefix"), record.get("run_id"))
                        if isinstance(value, str) and value
                    }
                )
                encoded_identifiers = base64.b64encode(canonical_json_bytes(identifiers)).decode(
                    "ascii"
                )

                def identity_process_sample(label: str) -> dict[str, Any]:
                    sample: dict[str, Any] = {}
                    command = dispatcher.python_command(
                        IDENTITY_PROCESS_PROBE,
                        encoded_identifiers,
                    )
                    for node in dispatcher.ALL_NODES:
                        result = session.node(node, command, timeout=120).require(
                            f"{label} broad process-identity probe on {node}"
                        )
                        sample[node] = dispatcher.json_output(
                            result.stdout,
                            f"{label} broad process-identity probe on {node}",
                        )
                    return sample

                identity_process_before = identity_process_sample("first")
                time.sleep(1.0)
                second = dispatcher.json_output(
                    session.login(terminal_command, timeout=300)
                    .require("second read-only terminal evidence probe")
                    .stdout,
                    "second read-only terminal evidence probe",
                )
                identity_process_after = identity_process_sample("second")
                if self._terminal_projection(first, active_run_ids) != self._terminal_projection(
                    second, active_run_ids
                ):
                    raise CollectionError("terminal evidence changed across the stability sample")

                lock_paths = [dispatcher.LEGACY_GLOBAL_LOCK]
                lock_holders: dict[str, Any] = {}
                for node in dispatcher.ALL_NODES:
                    result = session.node(
                        node,
                        dispatcher.python_command(LOCK_HOLDER_PROBE, *lock_paths),
                        timeout=120,
                    ).require(f"read-only lock-holder probe on {node}")
                    lock_holders[node] = dispatcher.json_output(
                        result.stdout,
                        f"read-only lock-holder probe on {node}",
                    )

                v10k_queue = []
                for line in queue:
                    fields = line.split("|", 5)
                    if len(fields) >= 3 and dispatcher.V10K_PATTERN.search(fields[2]):
                        v10k_queue.append(line)

                records = _require_dict(second.get("records"), "terminal records")
                active_by_run = {str(item["summary"]["run_id"]): item for item in peers}
                all_process_lines = [line for lines in process_scans.values() for line in lines]

                def identity_match_present(identifier: str) -> bool:
                    for sample in (identity_process_before, identity_process_after):
                        for node_payload in sample.values():
                            matches = _require_dict(
                                node_payload,
                                "broad process-identity node result",
                            ).get("matches")
                            if not isinstance(matches, list):
                                return True
                            if any(
                                isinstance(match, dict)
                                and identifier in match.get("matched_identifiers", [])
                                for match in matches
                            ):
                                return True
                    return False

                reconciled_attempt = _require_dict(
                    second.get("reconciled_pre_science_attempt"),
                    "reconciled pre-science attempt",
                )
                process_scan_absent = bool(
                    set(process_scans) == set(ALL_NODES)
                    and all(
                        isinstance(lines, list)
                        and all(
                            isinstance(line, str)
                            and RECONCILED_PRE_SCIENCE_PREFIX not in line
                            and RECONCILED_PRE_SCIENCE_RUN_ID not in line
                            for line in lines
                        )
                        for lines in process_scans.values()
                    )
                )
                double_sample_complete = bool(
                    all(
                        isinstance(sample, dict)
                        and set(sample) == set(ALL_NODES)
                        and all(
                            isinstance(node_payload, dict)
                            and RECONCILED_PRE_SCIENCE_PREFIX in node_payload.get("identifiers", [])
                            and RECONCILED_PRE_SCIENCE_RUN_ID in node_payload.get("identifiers", [])
                            and isinstance(node_payload.get("matches"), list)
                            for node_payload in sample.values()
                        )
                        for sample in (
                            identity_process_before,
                            identity_process_after,
                        )
                    )
                )
                reconciled_attempt["seven_node_double_sample_process_absence_verified"] = bool(
                    process_scan_absent
                    and double_sample_complete
                    and not identity_match_present(RECONCILED_PRE_SCIENCE_PREFIX)
                    and not identity_match_present(RECONCILED_PRE_SCIENCE_RUN_ID)
                )
                reconciled_attempt["state"] = (
                    "reconciled_pre_science_attempt"
                    if reconciled_attempt.get("nonprocess_reconciliation_verified") is True
                    and reconciled_attempt["seven_node_double_sample_process_absence_verified"]
                    is True
                    else "unresolved"
                )

                for key, record in records.items():
                    if not isinstance(record, dict) or key.startswith("__invalid_intent__"):
                        continue
                    run_id = str(record.get("run_id", ""))
                    record["active_identity"] = active_by_run.get(run_id)
                    record["process_absence_verified"] = bool(
                        run_id
                        and run_id not in active_by_run
                        and all(run_id not in line for line in all_process_lines)
                        and not identity_match_present(run_id)
                        and not identity_match_present(str(record.get("prefix", "")))
                    )

                host_key_method = getattr(session, "transport_host_key_sha256", None)
                if callable(host_key_method):
                    transport_host_keys = host_key_method()
                    if (
                        not isinstance(transport_host_keys, dict)
                        or set(transport_host_keys) != {"gateway", "hpc"}
                        or any(
                            not isinstance(value, str)
                            or re.fullmatch(r"[0-9a-f]{64}", value) is None
                            for value in transport_host_keys.values()
                        )
                    ):
                        raise CollectionError("least-capability transport host-key digest differs")
                else:
                    transport_host_keys = {
                        "gateway": self._server_key_sha256(session.gateway),
                        "hpc": self._server_key_sha256(session.hpc),
                    }

                return {
                    "schema": REMOTE_SNAPSHOT_SCHEMA,
                    "collected_at_utc": utc_text(utc_now()),
                    "queue": queue,
                    "node_queues": node_queues,
                    "v10k_queue": v10k_queue,
                    "process_scans": process_scans,
                    "identity_process_scans": {
                        "before_terminal_stability": identity_process_before,
                        "after_terminal_stability": identity_process_after,
                    },
                    "peers": peers,
                    "records": records,
                    "reconciled_pre_science_attempt": reconciled_attempt,
                    "orphan_markers": second.get("orphan_markers", []),
                    "lock_holders": lock_holders,
                    "remote_root_realpath": second.get("root_realpath"),
                    "result_dir_realpath": second.get("result_dir_realpath"),
                    "transport_host_key_sha256": transport_host_keys,
                }
        except CollectionError:
            raise
        except Exception as exc:
            message = f"live read-only snapshot failed: {type(exc).__name__}: {exc}"
            raise CollectionError(message) from exc


def load_collection_ledger(
    path: Path | None,
    *,
    root: Path = LOCAL_ROOT,
) -> LedgerSnapshot | None:
    if path is None:
        return None
    resolved = _inside_root(path, root, "collection ledger")
    if resolved.is_symlink() or not resolved.is_file():
        raise CollectionError("collection ledger must be a regular non-symlink file")
    payload = resolved.read_bytes()
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError("collection ledger is not valid UTF-8 JSON") from exc
    ledger = _require_dict(value, "collection ledger")
    if ledger.get("schema") != COLLECTION_LEDGER_SCHEMA:
        raise CollectionError(f"collection ledger schema must be {COLLECTION_LEDGER_SCHEMA}")
    if ledger.get("batch_id") != COORDINATOR.BATCH_ID:
        raise CollectionError("collection ledger batch_id differs")
    if ledger.get("batch_csv_sha256") != COORDINATOR.BATCH_CSV_SHA256:
        raise CollectionError("collection ledger batch fingerprint differs")
    parse_utc_text(ledger.get("generated_at_utc"), "collection ledger generated_at_utc")
    if type(ledger.get("generation")) is not int or ledger["generation"] <= 0:
        raise CollectionError("collection ledger generation must be a positive integer")
    if ledger.get("collection_method") != "remote_to_local_o_excl_v1":
        raise CollectionError("collection ledger method is not the pinned O_EXCL method")
    if ledger.get("overwrite_allowed") is not False:
        raise CollectionError("collection ledger must explicitly forbid overwrite")
    records = _require_dict(ledger.get("records"), "collection ledger records")
    for prefix, record in records.items():
        if COORDINATOR.PREFIX_PATTERN.fullmatch(prefix) is None:
            raise CollectionError(f"invalid collection ledger prefix: {prefix}")
        item = _require_dict(record, f"collection record {prefix}")
        if item.get("destination_creation_mode") != "O_CREAT|O_EXCL":
            raise CollectionError(f"collection record {prefix} lacks O_EXCL provenance")
        if item.get("overwrite_performed") is not False:
            raise CollectionError(f"collection record {prefix} reports overwrite ambiguity")
        if not isinstance(item.get("run_id"), str) or not item["run_id"]:
            raise CollectionError(f"collection record {prefix} lacks a run ID")
        artifacts = _require_dict(item.get("artifacts"), f"collection artifacts {prefix}")
        if set(artifacts) != set(ARTIFACTS):
            raise CollectionError(f"collection record {prefix} must contain {ARTIFACTS}")
        for label, artifact in artifacts.items():
            details = _require_dict(artifact, f"collection artifact {prefix}/{label}")
            for path_field in ("remote_path", "local_path"):
                if not isinstance(details.get(path_field), str) or not details[path_field]:
                    raise CollectionError(
                        f"collection artifact {prefix}/{label} lacks {path_field}"
                    )
            remote_hash = _require_hash(
                details.get("remote_sha256"),
                f"collection artifact {prefix}/{label} remote hash",
            )
            local_hash = _require_hash(
                details.get("local_sha256"),
                f"collection artifact {prefix}/{label} local hash",
            )
            if remote_hash != local_hash:
                raise CollectionError(f"collection artifact {prefix}/{label} byte identity differs")
            if (
                type(details.get("remote_size")) is not int
                or type(details.get("local_size")) is not int
                or details["remote_size"] <= 0
                or details["remote_size"] != details["local_size"]
            ):
                raise CollectionError(f"collection artifact {prefix}/{label} size identity differs")
    return LedgerSnapshot(resolved, sha256_bytes(payload), ledger)


def load_boundary_review_ledger(
    path: Path | None,
    *,
    root: Path = LOCAL_ROOT,
) -> BoundaryReviewLedger | None:
    """Load immutable, evidence-backed sibling-release decisions.

    A review record is advisory until its child prefix, run ID and terminal
    record hash match a freshly verified terminal result.  Structural defects
    in a supplied ledger are rejected; an absent record or an identity mismatch
    is handled later as a non-passing review so first-child work remains usable.
    """

    if path is None:
        return None
    resolved = _inside_root(path, root, "boundary-review ledger")
    if resolved.is_symlink() or not resolved.is_file():
        raise CollectionError("boundary-review ledger must be a regular non-symlink file")
    payload = resolved.read_bytes()
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError("boundary-review ledger is not valid UTF-8 JSON") from exc
    ledger = _require_dict(value, "boundary-review ledger")
    required_top = {
        "schema",
        "batch_id",
        "batch_csv_sha256",
        "generated_at_utc",
        "generation",
        "review_method",
        "creation_mode",
        "overwrite_performed",
        "records",
    }
    if set(ledger) != required_top:
        raise CollectionError("boundary-review ledger fields are not the exact v1 schema")
    if ledger.get("schema") != BOUNDARY_REVIEW_LEDGER_SCHEMA:
        raise CollectionError(
            f"boundary-review ledger schema must be {BOUNDARY_REVIEW_LEDGER_SCHEMA}"
        )
    if ledger.get("batch_id") != COORDINATOR.BATCH_ID:
        raise CollectionError("boundary-review ledger batch_id differs")
    if ledger.get("batch_csv_sha256") != COORDINATOR.BATCH_CSV_SHA256:
        raise CollectionError("boundary-review ledger batch fingerprint differs")
    generated_at = parse_utc_text(
        ledger.get("generated_at_utc"),
        "boundary-review ledger generated_at_utc",
    )
    if type(ledger.get("generation")) is not int or ledger["generation"] <= 0:
        raise CollectionError("boundary-review ledger generation must be a positive integer")
    if ledger.get("review_method") != BOUNDARY_REVIEW_METHOD:
        raise CollectionError("boundary-review ledger method differs")
    if (
        ledger.get("creation_mode") != "O_CREAT|O_EXCL"
        or ledger.get("overwrite_performed") is not False
    ):
        raise CollectionError("boundary-review ledger lacks non-overwriting provenance")
    records = _require_dict(ledger.get("records"), "boundary-review ledger records")
    required_record = {
        "dependency_child_prefix",
        "run_id",
        "terminal_record_sha256",
        "reviewed_at_utc",
        "boundary_review_passed",
        "review_conclusion",
        "review_evidence_path",
        "review_evidence_sha256",
    }
    for prefix, raw_record in records.items():
        if not isinstance(prefix, str) or COORDINATOR.PREFIX_PATTERN.fullmatch(prefix) is None:
            raise CollectionError(f"invalid boundary-review child prefix: {prefix!r}")
        record = _require_dict(raw_record, f"boundary-review record {prefix}")
        if set(record) != required_record:
            raise CollectionError(f"boundary-review record {prefix} fields differ from v1")
        if record.get("dependency_child_prefix") != prefix:
            raise CollectionError(f"boundary-review record key/prefix differs for {prefix}")
        run_id = record.get("run_id")
        if not isinstance(run_id, str) or RUN_ID_PATTERN.fullmatch(run_id) is None:
            raise CollectionError(f"boundary-review run ID is invalid for {prefix}")
        _require_hash(
            record.get("terminal_record_sha256"),
            f"boundary-review terminal record hash {prefix}",
        )
        reviewed_at = parse_utc_text(
            record.get("reviewed_at_utc"),
            f"boundary-review reviewed_at_utc {prefix}",
        )
        if reviewed_at > generated_at + SNAPSHOT_FUTURE_SKEW:
            raise CollectionError(f"boundary-review record is newer than its ledger: {prefix}")
        passed = record.get("boundary_review_passed")
        if type(passed) is not bool:
            raise CollectionError(f"boundary-review decision is not Boolean for {prefix}")
        if record.get("review_conclusion") != BOUNDARY_REVIEW_CONCLUSIONS[passed]:
            raise CollectionError(f"boundary-review conclusion differs for {prefix}")
        expected_evidence_hash = _require_hash(
            record.get("review_evidence_sha256"),
            f"boundary-review evidence hash {prefix}",
        )
        evidence_text = record.get("review_evidence_path")
        if not isinstance(evidence_text, str) or not evidence_text:
            raise CollectionError(f"boundary-review evidence path is absent for {prefix}")
        evidence_path = Path(evidence_text)
        if not evidence_path.is_absolute():
            evidence_path = root.resolve(strict=True) / evidence_path
        evidence_path = _inside_root(
            evidence_path,
            root,
            f"boundary-review evidence {prefix}",
        )
        if (
            evidence_path == resolved
            or evidence_path.is_symlink()
            or not evidence_path.is_file()
            or evidence_path.stat().st_size <= 0
            or sha256_file(evidence_path) != expected_evidence_hash
        ):
            raise CollectionError(f"boundary-review evidence file differs for {prefix}")
    return BoundaryReviewLedger(resolved, sha256_bytes(payload), ledger)


def load_host_key_pins(
    path: Path | None,
    *,
    root: Path = LOCAL_ROOT,
) -> HostKeyPins | None:
    """Load immutable expected gateway/HPC public-key digests.

    The collector always enforces built-in, independently observed pins.  This
    optional file can add immutable on-disk provenance, but must repeat those
    exact values.
    """

    if path is None:
        return None
    resolved = _inside_root(path, root, "transport host-key pins")
    if resolved.is_symlink() or not resolved.is_file():
        raise CollectionError("transport host-key pins must be a regular non-symlink file")
    payload = resolved.read_bytes()
    try:
        value = json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError("transport host-key pins are not valid UTF-8 JSON") from exc
    pins = _require_dict(value, "transport host-key pins")
    if pins.get("schema") != HOST_KEY_PINS_SCHEMA:
        raise CollectionError(f"transport pin schema must be {HOST_KEY_PINS_SCHEMA}")
    if pins.get("batch_id") != COORDINATOR.BATCH_ID:
        raise CollectionError("transport pin batch identity differs")
    hosts = _require_dict(pins.get("hosts"), "transport host-key pin records")
    if set(hosts) != set(TRANSPORT_HOST_IDENTITIES):
        raise CollectionError("transport pin records must contain exactly gateway and hpc")
    values: dict[str, str] = {}
    for label, identity in TRANSPORT_HOST_IDENTITIES.items():
        record = _require_dict(hosts.get(label), f"transport pin {label}")
        if any(record.get(key) != expected for key, expected in identity.items()):
            raise CollectionError(f"transport pin endpoint identity differs for {label}")
        values[label] = _require_hash(
            record.get("server_public_key_sha256"),
            f"transport pin {label} server public-key hash",
        )
        if values[label] != EXPECTED_TRANSPORT_HOST_KEY_SHA256[label]:
            raise CollectionError(f"transport pin differs from the built-in key for {label}")
    return HostKeyPins(resolved, sha256_bytes(payload), values)


def _remote_file(record: Mapping[str, Any], label: str) -> dict[str, Any]:
    files = _require_dict(record.get("remote_files"), "remote file observations")
    info = _require_dict(files.get(label), f"remote {label} observation")
    if (
        info.get("exists") is not True
        or info.get("is_file") is not True
        or info.get("is_symlink") is not False
        or type(info.get("size")) is not int
        or int(info["size"]) <= 0
    ):
        raise CollectionError(f"remote {label} is missing, empty, or unsafe: {info}")
    _require_hash(info.get("sha256"), f"remote {label} hash")
    return info


def _json_value(record: Mapping[str, Any], label: str) -> dict[str, Any]:
    container = _require_dict(record.get(label), f"remote {label} record")
    file_info = _require_dict(container.get("file"), f"remote {label} file")
    if (
        file_info.get("exists") is not True
        or file_info.get("is_file") is not True
        or file_info.get("is_symlink") is not False
        or container.get("error") is not None
    ):
        raise CollectionError(f"remote {label} record is absent or invalid")
    _require_hash(file_info.get("sha256"), f"remote {label} record hash")
    return _require_dict(container.get("value"), f"remote {label} payload")


def _expected_local_artifact_path(root: Path, prefix: str, label: str) -> Path:
    base = (
        root
        / "figures"
        / "revision"
        / "stage1_parseval_v2"
        / "tamu_resolution_20260714"
        / "v10k_slepc_slices_r2"
        / prefix
    )
    if label == "json":
        return base.with_suffix(".json")
    if label == "npz":
        return base.with_suffix(".npz")
    if label == "time":
        return Path(f"{base}.time.txt")
    if label == "log":
        return root / "logs" / f"{prefix}.supervisor.stdout.log"
    raise CollectionError(f"unknown local artifact label: {label}")


def _validate_local_science(
    paths: Mapping[str, Path],
    row: Any,
) -> dict[str, Any]:
    try:
        metadata = json.loads(paths["json"].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CollectionError("local scientific JSON is invalid") from exc
    if not isinstance(metadata, dict) or metadata.get("status") != "complete":
        raise CollectionError("local scientific JSON is not complete")
    try:
        interval = [float(value) for value in metadata["interval"]]
        tolerance = float(metadata["tol"])
        gate = float(metadata["max_relative_residual_allowed"])
        recorded_residual = float(metadata["relative_residual_max"])
        count = int(metadata["n_eigenpairs"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CollectionError("local scientific JSON contract is incomplete") from exc
    if interval != [float(row.lower), float(row.upper)] or tolerance != 1e-9 or gate != 1e-7:
        raise CollectionError("local scientific JSON interval/tolerance contract differs")
    if count <= 0 or not math.isfinite(recorded_residual):
        raise CollectionError("local scientific JSON has invalid convergence evidence")

    try:
        import numpy as np

        with np.load(paths["npz"], allow_pickle=False) as arrays:
            required = ("eigenvalues", "modal_energy", "relative_residual")
            if any(name not in arrays for name in required):
                raise CollectionError("local NPZ is missing a required array")
            eigenvalues = np.asarray(arrays["eigenvalues"], dtype=np.float64)
            modal_energy = np.asarray(arrays["modal_energy"], dtype=np.float64)
            residual = np.asarray(arrays["relative_residual"], dtype=np.float64)
    except CollectionError:
        raise
    except Exception as exc:
        raise CollectionError("local NPZ cannot be validated") from exc
    for values in (eigenvalues, modal_energy, residual):
        if values.shape != (count,) or not np.all(np.isfinite(values)):
            raise CollectionError("local NPZ array shape or finiteness differs")
    if np.any(np.diff(eigenvalues) < 0) or np.any(modal_energy < -1e-12) or np.any(residual < 0):
        raise CollectionError("local NPZ ordering or sign contract differs")
    residual_max = float(np.max(residual))
    if residual_max > 1e-7 or not math.isclose(
        residual_max,
        recorded_residual,
        rel_tol=1e-12,
        abs_tol=1e-15,
    ):
        raise CollectionError("local NPZ residual gate or JSON agreement failed")
    if "Exit status: 0" not in paths["time"].read_text(encoding="utf-8", errors="replace"):
        raise CollectionError("local GNU time record does not report Exit status: 0")
    return {
        "n_eigenpairs": count,
        "eigenvalue_min": float(eigenvalues[0]),
        "eigenvalue_max": float(eigenvalues[-1]),
        "relative_residual_max": residual_max,
    }


def validate_terminal_collection(
    record: Mapping[str, Any],
    row: Any,
    ledger: LedgerSnapshot | None,
    *,
    root: Path = LOCAL_ROOT,
) -> dict[str, Any]:
    """Prove terminal science and a non-overwriting local collection."""

    if ledger is None:
        raise CollectionError("non-overwriting collection ledger is missing")
    records = _require_dict(ledger.value.get("records"), "collection ledger records")
    receipt = _require_dict(records.get(row.prefix), f"collection receipt {row.prefix}")
    if receipt.get("run_id") != record.get("run_id"):
        raise CollectionError(f"collection receipt run ID differs for {row.prefix}")
    if receipt.get("destination_creation_mode") != "O_CREAT|O_EXCL":
        raise CollectionError(f"collection receipt for {row.prefix} is not O_EXCL")

    exit_payload = _json_value(record, "exit")
    published = _json_value(record, "published")
    complete = _json_value(record, "complete")
    if not (
        record.get("process_absence_verified") is True
        and exit_payload.get("status") == "complete"
        and exit_payload.get("exit_code") == 0
        and exit_payload.get("solver_returncode") == 0
        and isinstance(exit_payload.get("finished_at"), str)
        and published.get("json_published_last") is True
        and complete.get("state") == "COMPLETED"
        and complete.get("run_id") == record.get("run_id")
    ):
        raise CollectionError(f"terminal process/exit/publication evidence failed for {row.prefix}")

    component_files = _require_dict(record.get("log_components"), "remote log components")
    if set(component_files) != {
        "solver_stdout",
        "solver_stderr",
        "supervisor_stderr",
    }:
        raise CollectionError("remote log component inventory is incomplete")
    solver_stdout = _require_dict(
        component_files.get("solver_stdout"),
        "remote solver_stdout",
    )
    if (
        solver_stdout.get("exists") is not True
        or solver_stdout.get("is_file") is not True
        or solver_stdout.get("is_symlink") is not False
        or type(solver_stdout.get("size")) is not int
        or solver_stdout["size"] < 0
    ):
        raise CollectionError("remote solver_stdout is absent or unsafe")
    _require_hash(solver_stdout.get("sha256"), "remote solver_stdout hash")
    for label in ("solver_stderr", "supervisor_stderr"):
        component = _require_dict(component_files.get(label), f"remote {label}")
        if (
            component.get("exists") is not True
            or component.get("is_file") is not True
            or component.get("is_symlink") is not False
            or component.get("size") != 0
        ):
            raise CollectionError(f"remote {label} is absent, unsafe, or nonempty")
        _require_hash(component.get("sha256"), f"remote {label} hash")

    artifacts = _require_dict(receipt.get("artifacts"), f"collection artifacts {row.prefix}")
    remote_paths = _require_dict(record.get("remote_paths"), "remote artifact paths")
    local_paths: dict[str, str] = {}
    remote_hashes: dict[str, str] = {}
    local_hashes: dict[str, str] = {}
    local_objects: dict[str, Path] = {}
    for label in ARTIFACTS:
        remote = _remote_file(record, label)
        item = _require_dict(artifacts.get(label), f"collection artifact {label}")
        if item.get("remote_path") != remote_paths.get(label):
            raise CollectionError(f"collection remote path differs for {label}")
        if item.get("remote_sha256") != remote.get("sha256"):
            raise CollectionError(f"collection remote hash differs for {label}")
        if item.get("remote_size") != remote.get("size"):
            raise CollectionError(f"collection remote size differs for {label}")
        local_text = item.get("local_path")
        if not isinstance(local_text, str):
            raise CollectionError(f"collection local path is absent for {label}")
        local = _inside_root(Path(local_text), root, f"local {label}")
        if local.is_symlink() or not local.is_file() or local.stat().st_size <= 0:
            raise CollectionError(f"local {label} is missing, empty, or unsafe")
        expected = _expected_local_artifact_path(root, row.prefix, label)
        if local != expected.resolve(strict=True):
            raise CollectionError(f"local canonical result path differs for {label}")
        actual_hash = sha256_file(local)
        if (
            item.get("local_sha256") != actual_hash
            or item.get("local_size") != local.stat().st_size
            or actual_hash != remote.get("sha256")
        ):
            raise CollectionError(f"local/remote byte identity differs for {label}")
        local_objects[label] = local
        local_paths[label] = str(local)
        remote_hashes[label] = str(remote["sha256"])
        local_hashes[label] = actual_hash

    scientific = _validate_local_science(local_objects, row)
    published_hashes = _require_dict(published.get("sha256"), "published result hashes")
    if any(
        published_hashes.get(label) != remote_hashes[label] for label in ("json", "npz", "time")
    ):
        raise CollectionError("published result hashes differ from canonical remote files")
    exit_hash = _require_hash(
        _require_dict(record["exit"].get("file"), "exit file").get("sha256"),
        "terminal record hash",
    )
    return {
        "terminal_record_sha256": exit_hash,
        "remote_paths": dict(remote_paths),
        "local_paths": local_paths,
        "remote_sha256": remote_hashes,
        "local_sha256": local_hashes,
        "scientific_validation": scientific,
        "collection_ledger_path": str(ledger.path),
        "collection_ledger_sha256": ledger.sha256,
        "log_components": component_files,
    }


def _validate_record_identity(record: Mapping[str, Any], row: Any, *, legacy: bool) -> None:
    if record.get("prefix") != row.prefix or not isinstance(record.get("run_id"), str):
        raise CollectionError(f"remote run identity differs for {row.prefix}")
    if legacy and record.get("run_id") != COORDINATOR.LEGACY_RUN_ID:
        raise CollectionError("legacy run ID differs from the pinned active legacy identity")
    receipt = _json_value(record, "receipt")
    if (
        receipt.get("run_id") != record.get("run_id")
        or not _float_equal(receipt.get("lower"), row.lower)
        or not _float_equal(receipt.get("upper"), row.upper)
        or not isinstance(receipt.get("node"), str)
        or receipt.get("canonical_prefix")
        != str(_require_dict(record.get("remote_paths"), "remote paths")["json"]).removesuffix(
            ".json"
        )
    ):
        raise CollectionError(f"remote receipt identity differs for {row.prefix}")
    if not legacy:
        intent = _json_value(record, "intent")
        runner = _json_value(record, "runner")
        transition_keys = (
            "batch_id",
            "transition_id",
            "transition_evidence_sha256",
            "transition_generation",
            "transition_claim_path",
            "transition_claim_payload_sha256",
            "maximum_concurrent_executions",
            "execution_protocol",
            "resource_lock_protocol",
            "automatic_retry_forbidden",
        )
        expected_interval = [float(row.lower), float(row.upper)]
        if (
            intent.get("state") != "LAUNCH_INTENT"
            or intent.get("prefix") != row.prefix
            or intent.get("run_id") != record.get("run_id")
            or intent.get("interval") != expected_interval
            or intent.get("node") != receipt.get("node")
            or intent.get("batch_id") != COORDINATOR.BATCH_ID
            or intent.get("execution_policy") != "bounded_parallel_v3_one_v10k_per_node"
            or intent.get("execution_protocol") != "parallel_v3"
            or intent.get("resource_lock_protocol") != "one_v10k_per_node_plus_12_cpu_locks_v1"
            or intent.get("automatic_retry_forbidden") is not True
            or intent.get("maximum_concurrent_executions") not in {3, 6}
            or not isinstance(intent.get("cpu_set"), list)
            or len(intent["cpu_set"]) != 12
            or any(type(cpu) is not int or cpu < 0 for cpu in intent["cpu_set"])
            or len(set(intent["cpu_set"])) != 12
        ):
            raise CollectionError(f"parallel launch intent differs for {row.prefix}")
        for label in ("transition_id", "transition_evidence_sha256"):
            _require_hash(intent.get(label), f"parallel launch intent {label}")
        if (
            type(intent.get("transition_generation")) is not int
            or intent["transition_generation"] <= 0
            or not isinstance(intent.get("transition_claim_path"), str)
            or not intent["transition_claim_path"].endswith(f"/{intent['transition_id']}.json")
        ):
            raise CollectionError(f"parallel transition identity differs for {row.prefix}")
        _require_hash(
            intent.get("transition_claim_payload_sha256"),
            "parallel transition claim payload hash",
        )
        if (
            receipt.get("prefix") != row.prefix
            or runner.get("prefix") != row.prefix
            or receipt.get("interval") != expected_interval
            or runner.get("interval") != expected_interval
            or receipt.get("cpu_set") != intent.get("cpu_set")
            or runner.get("cpu_set") != intent.get("cpu_set")
            or receipt.get("node") != intent.get("node")
            or runner.get("node") != intent.get("node")
            or any(receipt.get(key) != intent.get(key) for key in transition_keys)
            or any(runner.get(key) != intent.get(key) for key in transition_keys)
        ):
            raise CollectionError(
                f"parallel intent/receipt/runner transition identity differs for {row.prefix}"
            )
    remote_paths = _require_dict(record.get("remote_paths"), "remote paths")
    suffixes = {
        "json": f"/{row.prefix}.json",
        "npz": f"/{row.prefix}.npz",
        "time": f"/{row.prefix}.time.txt",
        "log": f"/{record['run_id']}/supervisor.stdout.log",
    }
    for label, suffix in suffixes.items():
        path = remote_paths.get(label)
        if not isinstance(path, str) or not path.endswith(suffix):
            raise CollectionError(f"remote canonical {label} path differs for {row.prefix}")


def _active_evidence(record: Mapping[str, Any], row: Any, *, legacy: bool) -> dict[str, Any]:
    _validate_record_identity(record, row, legacy=legacy)
    identity = _require_dict(record.get("active_identity"), "active process identity")
    summary = _require_dict(identity.get("summary"), "active peer summary")
    live = _require_dict(identity.get("live"), "active live probe")
    cpus = summary.get("cpu_set")
    receipt = _json_value(record, "receipt")
    runner = _json_value(record, "runner")
    if (
        summary.get("run_id") != record.get("run_id")
        or summary.get("prefix") != row.prefix
        or not _float_equal(summary.get("lower"), row.lower)
        or not _float_equal(summary.get("upper"), row.upper)
        or not isinstance(cpus, list)
        or len(cpus) != 12
        or any(type(cpu) is not int or cpu < 0 for cpu in cpus)
        or len(set(cpus)) != 12
        or summary.get("node") != receipt.get("node")
        or summary.get("legacy") is not legacy
        or live.get("boot_id") != summary.get("boot_id")
        or live.get("receipt") != receipt
        or live.get("runner") != runner
    ):
        raise CollectionError(f"active peer summary differs for {row.prefix}")
    if legacy and summary.get("node") != LEGACY_NODE:
        raise CollectionError("the pinned active legacy run is not on node007")
    if not legacy and summary.get("node") not in CPU_NODES:
        raise CollectionError("parallel-v3 V10k activity is outside node001-node006")
    if not legacy:
        intent = _json_value(record, "intent")
        summary_transition = {
            "transition_id": summary.get("transition_id"),
            "transition_evidence_sha256": summary.get("transition_evidence_sha256"),
            "transition_generation": summary.get("transition_generation"),
            "transition_claim_path": summary.get("transition_claim_path"),
            "transition_claim_payload_sha256": summary.get("transition_claim_payload_sha256"),
            "maximum_concurrent_executions": summary.get("maximum_concurrent_executions"),
        }
        if any(intent.get(key) != value for key, value in summary_transition.items()):
            raise CollectionError(f"active transition provenance differs for {row.prefix}")
    processes: dict[str, Any] = {}
    for label in ("supervisor", "time_wrapper", "python_solver"):
        process = _require_dict(live.get(label), f"active {label}")
        locks = process.get("lock_fds")
        if (
            process.get("alive") is not True
            or process.get("affinity") != cpus
            or not isinstance(process.get("pid"), int)
            or not isinstance(process.get("start_ticks"), int)
            or not isinstance(locks, list)
            or len(locks) != 13
            or any(not isinstance(item, dict) for item in locks)
            or any(
                item.get("matches") is not True or item.get("path_matches") is not True
                for item in locks
            )
        ):
            raise CollectionError(f"active {label} process/lock identity differs")
        expected_pid = summary.get(f"{label}_pid")
        expected_ticks = summary.get(f"{label}_start_ticks")
        if process.get("pid") != expected_pid or process.get("start_ticks") != expected_ticks:
            raise CollectionError(f"active {label} PID/start ticks differ")
        processes[label] = {
            "pid": process["pid"],
            "start_ticks": process["start_ticks"],
            "affinity": process["affinity"],
            "argv": process.get("argv"),
            "lock_fds": locks,
        }
    heartbeat = live.get("heartbeat")
    heartbeat_verified = isinstance(heartbeat, dict)
    if heartbeat_verified:
        try:
            age = float(summary.get("heartbeat_age_seconds", math.inf))
        except (TypeError, ValueError) as exc:
            raise CollectionError(f"active heartbeat age is invalid for {row.prefix}") from exc
        if (
            age < -120
            or age > HEARTBEAT_MAX_AGE_SECONDS
            or heartbeat.get("run_id") != record.get("run_id")
            or heartbeat.get("timestamp_utc") != summary.get("heartbeat_utc")
        ):
            raise CollectionError(f"active heartbeat is stale for {row.prefix}")
    if not heartbeat_verified:
        raise CollectionError(f"active first heartbeat is absent for {row.prefix}")
    return {
        "state": ("running_first_heartbeat_verified" if heartbeat_verified else "running"),
        "unknown_active": False,
        "interval": [str(row.lower), str(row.upper)],
        "run_id": record["run_id"],
        "node": summary.get("node"),
        "cpu_set": cpus,
        "first_heartbeat_verified": heartbeat_verified,
        "remote_identity": {
            "run_id": record["run_id"],
            "node": summary.get("node"),
            "cpu_set": cpus,
            "supervisor_pid": summary.get("supervisor_pid"),
            "supervisor_start_ticks": summary.get("supervisor_start_ticks"),
            "time_wrapper_pid": summary.get("time_wrapper_pid"),
            "time_wrapper_start_ticks": summary.get("time_wrapper_start_ticks"),
            "python_solver_pid": summary.get("python_solver_pid"),
            "python_solver_start_ticks": summary.get("python_solver_start_ticks"),
            "boot_id": live.get("boot_id"),
            "heartbeat_utc": summary.get("heartbeat_utc"),
            "transition_id": summary.get("transition_id"),
            "transition_evidence_sha256": summary.get("transition_evidence_sha256"),
            "transition_generation": summary.get("transition_generation"),
            "transition_claim_path": summary.get("transition_claim_path"),
            "transition_claim_payload_sha256": summary.get("transition_claim_payload_sha256"),
            "maximum_concurrent_executions": summary.get("maximum_concurrent_executions"),
        },
        "remote_process_observation": processes,
        "remote_heartbeat_observation": heartbeat,
    }


def _known_terminal_failure(record: Mapping[str, Any]) -> bool:
    if record.get("process_absence_verified") is not True:
        return False
    try:
        exit_payload = _json_value(record, "exit")
    except CollectionError:
        return False
    return bool(
        isinstance(exit_payload.get("exit_code"), int)
        and (exit_payload.get("exit_code") != 0 or exit_payload.get("status") != "complete")
    )


def _snapshot_process_absence(
    snapshot: Mapping[str, Any],
    record: Mapping[str, Any],
) -> bool:
    run_id = record.get("run_id")
    prefix = record.get("prefix")
    if not isinstance(run_id, str) or not run_id or not isinstance(prefix, str):
        return False
    process_scans = snapshot.get("process_scans")
    identity_scans = snapshot.get("identity_process_scans")
    if not isinstance(process_scans, dict) or not isinstance(identity_scans, dict):
        return False
    if any(
        not isinstance(lines, list)
        or any(not isinstance(line, str) or run_id in line or prefix in line for line in lines)
        for lines in process_scans.values()
    ):
        return False
    for sample in identity_scans.values():
        if not isinstance(sample, dict):
            return False
        for node_payload in sample.values():
            if not isinstance(node_payload, dict):
                return False
            identifiers = node_payload.get("identifiers")
            matches = node_payload.get("matches")
            if (
                not isinstance(identifiers, list)
                or run_id not in identifiers
                or prefix not in identifiers
                or not isinstance(matches, list)
            ):
                return False
            for match in matches:
                if not isinstance(match, dict):
                    return False
                matched = match.get("matched_identifiers")
                if not isinstance(matched, list) or run_id in matched or prefix in matched:
                    return False
    return record.get("process_absence_verified") is True


def _active_double_sample_verified(
    snapshot: Mapping[str, Any],
    record: Mapping[str, Any],
    active: Mapping[str, Any],
) -> bool:
    identity = active.get("remote_identity")
    scans = snapshot.get("identity_process_scans")
    if not isinstance(identity, dict) or not isinstance(scans, dict):
        return False
    run_id = identity.get("run_id")
    prefix = record.get("prefix")
    cpus = identity.get("cpu_set")
    node = identity.get("node")
    if (
        not isinstance(run_id, str)
        or not isinstance(prefix, str)
        or not isinstance(cpus, list)
        or node not in ALL_NODES
    ):
        return False
    expected = {
        (
            identity.get(f"{label}_pid"),
            identity.get(f"{label}_start_ticks"),
            tuple(cpus),
        )
        for label in ("supervisor", "time_wrapper", "python_solver")
    }
    if len(expected) != 3:
        return False
    try:
        heartbeat_at = parse_utc_text(
            identity.get("heartbeat_utc"),
            "active identity heartbeat_utc",
        )
        snapshot_at = parse_utc_text(
            snapshot.get("collected_at_utc"),
            "remote snapshot collected_at_utc",
        )
    except CollectionError:
        return False
    if (
        heartbeat_at > snapshot_at + timedelta(seconds=120)
        or (snapshot_at - heartbeat_at).total_seconds() > HEARTBEAT_MAX_AGE_SECONDS
    ):
        return False
    for sample in scans.values():
        if not isinstance(sample, dict):
            return False
        observed: set[tuple[object, object, tuple[object, ...]]] = set()
        for observed_node, node_payload in sample.items():
            if not isinstance(node_payload, dict):
                return False
            for match in node_payload.get("matches", []):
                if not isinstance(match, dict):
                    return False
                matched = match.get("matched_identifiers")
                affinity = match.get("affinity")
                if (
                    not isinstance(matched, list)
                    or any(not isinstance(value, str) for value in matched)
                    or not ({run_id, prefix} & set(matched))
                ):
                    continue
                if observed_node != node or not isinstance(affinity, list):
                    return False
                observed.add(
                    (
                        match.get("pid"),
                        match.get("start_ticks"),
                        tuple(affinity),
                    )
                )
        if not expected.issubset(observed):
            return False
    return True


def boundary_review_for_terminal(
    row: Any,
    run_id: object,
    terminal_record_sha256: str,
    ledger: BoundaryReviewLedger | None,
    *,
    root: Path,
) -> dict[str, Any]:
    """Return a fail-closed review decision bound to one verified child."""

    result: dict[str, Any] = {
        "dependency_child_prefix": row.prefix,
        "run_id": run_id,
        "terminal_record_sha256": terminal_record_sha256,
        "boundary_review_passed": False,
        "status": "boundary_review_ledger_missing",
        "ledger_path": str(ledger.path) if ledger else None,
        "ledger_sha256": ledger.sha256 if ledger else None,
    }
    if ledger is None:
        return result
    if (
        ledger.path.is_symlink()
        or not ledger.path.is_file()
        or sha256_file(ledger.path) != ledger.sha256
    ):
        result["status"] = "boundary_review_ledger_changed"
        return result
    records = ledger.value.get("records")
    if not isinstance(records, dict):
        result["status"] = "boundary_review_records_invalid"
        return result
    raw_record = records.get(row.prefix)
    if not isinstance(raw_record, dict):
        result["status"] = "boundary_review_record_missing"
        return result
    result["review_conclusion"] = raw_record.get("review_conclusion")
    result["reviewed_at_utc"] = raw_record.get("reviewed_at_utc")
    result["review_evidence_path"] = raw_record.get("review_evidence_path")
    result["review_evidence_sha256"] = raw_record.get("review_evidence_sha256")
    if (
        raw_record.get("dependency_child_prefix") != row.prefix
        or raw_record.get("run_id") != run_id
        or raw_record.get("terminal_record_sha256") != terminal_record_sha256
    ):
        result["status"] = "boundary_review_terminal_identity_mismatch"
        return result
    evidence_text = raw_record.get("review_evidence_path")
    expected_hash = raw_record.get("review_evidence_sha256")
    if not isinstance(evidence_text, str) or not isinstance(expected_hash, str):
        result["status"] = "boundary_review_evidence_identity_invalid"
        return result
    evidence_path = Path(evidence_text)
    if not evidence_path.is_absolute():
        evidence_path = root.resolve(strict=True) / evidence_path
    try:
        evidence_path = _inside_root(
            evidence_path,
            root,
            f"boundary-review evidence {row.prefix}",
        )
    except (CollectionError, OSError):
        result["status"] = "boundary_review_evidence_path_invalid"
        return result
    if (
        evidence_path.is_symlink()
        or not evidence_path.is_file()
        or evidence_path.stat().st_size <= 0
        or sha256_file(evidence_path) != expected_hash
    ):
        result["status"] = "boundary_review_evidence_changed"
        return result
    passed = raw_record.get("boundary_review_passed") is True
    conclusion_matches = raw_record.get("review_conclusion") == BOUNDARY_REVIEW_CONCLUSIONS[passed]
    if not passed or not conclusion_matches:
        result["status"] = "boundary_review_release_withheld"
        return result
    result["boundary_review_passed"] = True
    result["status"] = "boundary_review_verified"
    result["verified_review_evidence_path"] = str(evidence_path)
    return result


def _terminal_success_record(
    record: Mapping[str, Any],
    row: Any,
    ledger: LedgerSnapshot | None,
    boundary_reviews: BoundaryReviewLedger | None,
    *,
    root: Path,
) -> dict[str, Any]:
    _validate_record_identity(record, row, legacy=row.prefix == COORDINATOR.LEGACY_PREFIX)
    collection = validate_terminal_collection(record, row, ledger, root=root)
    review = boundary_review_for_terminal(
        row,
        record["run_id"],
        collection["terminal_record_sha256"],
        boundary_reviews,
        root=root,
    )
    return {
        "state": "terminal_success",
        "unknown_active": False,
        "interval": [str(row.lower), str(row.upper)],
        "run_id": record["run_id"],
        "node": _json_value(record, "receipt").get("node"),
        "terminal_evidence_complete": True,
        "scientific_gate_passed": True,
        "nonoverwriting_local_collection": True,
        "boundary_review_passed": review["boundary_review_passed"],
        "boundary_review": review,
        "boundary_review_ledger_path": str(boundary_reviews.path) if boundary_reviews else None,
        "boundary_review_ledger_sha256": boundary_reviews.sha256 if boundary_reviews else None,
        "remote_process_absence_verified": True,
        **collection,
    }


def _legacy_lock_released(snapshot: Mapping[str, Any]) -> bool:
    locks = snapshot.get("lock_holders")
    if not isinstance(locks, dict) or set(locks) != {f"node{number:03d}" for number in range(1, 8)}:
        return False
    for node_payload in locks.values():
        if not isinstance(node_payload, dict):
            return False
        targets = node_payload.get("targets")
        if not isinstance(targets, dict) or len(targets) != 1:
            return False
        target = next(iter(targets.values()))
        if not isinstance(target, dict) or target.get("exists") is not True:
            return False
        if target.get("holders") != []:
            return False
    return True


def _reconciled_pre_science_attempt_unknown(
    snapshot: Mapping[str, Any],
) -> list[str]:
    """Validate only the one immutable, historically reconciled r1 attempt."""

    reason = "reconciled_pre_science_attempt_evidence_mismatch"
    attempt = snapshot.get("reconciled_pre_science_attempt")
    if not isinstance(attempt, dict):
        return [reason]
    if (
        attempt.get("prefix") != RECONCILED_PRE_SCIENCE_PREFIX
        or attempt.get("run_id") != RECONCILED_PRE_SCIENCE_RUN_ID
        or attempt.get("state") != "reconciled_pre_science_attempt"
        or attempt.get("nonprocess_reconciliation_verified") is not True
        or attempt.get("diagnostics") != []
    ):
        return [reason]

    def regular_file(
        observation: object,
        expected_path: str,
        expected_sha256: str,
        expected_size: int,
    ) -> bool:
        return bool(
            isinstance(observation, dict)
            and observation.get("path") == expected_path
            and observation.get("realpath") == expected_path
            and observation.get("exists") is True
            and observation.get("is_file") is True
            and observation.get("is_dir") is False
            and observation.get("is_symlink") is False
            and observation.get("size") == expected_size
            and observation.get("sha256") == expected_sha256
        )

    def regular_directory(observation: object, expected_path: str) -> bool:
        return bool(
            isinstance(observation, dict)
            and observation.get("path") == expected_path
            and observation.get("realpath") == expected_path
            and observation.get("exists") is True
            and observation.get("is_file") is False
            and observation.get("is_dir") is True
            and observation.get("is_symlink") is False
        )

    def absent_path(observation: object, expected_path: str) -> bool:
        return bool(
            isinstance(observation, dict)
            and observation.get("path") == expected_path
            and observation.get("realpath") == expected_path
            and observation.get("exists") is False
            and observation.get("is_file") is False
            and observation.get("is_dir") is False
            and observation.get("is_symlink") is False
            and observation.get("size") is None
            and observation.get("mtime_ns") is None
            and observation.get("sha256") is None
        )

    intent = attempt.get("intent")
    if not isinstance(intent, dict):
        return [reason]
    intent_value = intent.get("value")
    intent_file = intent.get("file")
    if (
        not isinstance(intent_file, dict)
        or type(intent_file.get("size")) is not int
        or intent_file["size"] != RECONCILED_PRE_SCIENCE_INTENT_SIZE
    ):
        return [reason]
    if (
        intent.get("error") is not None
        or not isinstance(intent_value, dict)
        or intent_value.get("prefix") != RECONCILED_PRE_SCIENCE_PREFIX
        or intent_value.get("run_id") != RECONCILED_PRE_SCIENCE_RUN_ID
        or not regular_file(
            intent.get("file"),
            RECONCILED_PRE_SCIENCE_PATHS["intent"],
            RECONCILED_PRE_SCIENCE_INTENT_SHA256,
            intent_file["size"],
        )
    ):
        return [reason]
    if not regular_file(
        attempt.get("supervisor_stdout"),
        RECONCILED_PRE_SCIENCE_PATHS["supervisor_stdout"],
        RECONCILED_PRE_SCIENCE_STDOUT_SHA256,
        1114,
    ) or not regular_file(
        attempt.get("supervisor_stderr"),
        RECONCILED_PRE_SCIENCE_PATHS["supervisor_stderr"],
        RECONCILED_PRE_SCIENCE_STDERR_SHA256,
        0,
    ):
        return [reason]
    if not regular_directory(
        attempt.get("dispatch_dir"),
        RECONCILED_PRE_SCIENCE_PATHS["dispatch_dir"],
    ) or not regular_directory(
        attempt.get("result_dir"),
        RECONCILED_PRE_SCIENCE_PATHS["result_dir"],
    ):
        return [reason]
    if not absent_path(
        attempt.get("run_dir"),
        RECONCILED_PRE_SCIENCE_PATHS["run_dir"],
    ) or not absent_path(
        attempt.get("claim_dir"),
        RECONCILED_PRE_SCIENCE_PATHS["claim_dir"],
    ):
        return [reason]
    canonical_files = attempt.get("canonical_files")
    if not isinstance(canonical_files, dict) or set(canonical_files) != {
        "json",
        "npz",
        "time",
    }:
        return [reason]
    if (
        any(
            not absent_path(canonical_files[label], RECONCILED_PRE_SCIENCE_PATHS[label])
            for label in ("json", "npz", "time")
        )
        or attempt.get("unexpected_result_paths") != []
    ):
        return [reason]

    process_scans = snapshot.get("process_scans")
    if (
        not isinstance(process_scans, dict)
        or set(process_scans) != set(ALL_NODES)
        or any(
            not isinstance(lines, list)
            or any(
                not isinstance(line, str)
                or RECONCILED_PRE_SCIENCE_PREFIX in line
                or RECONCILED_PRE_SCIENCE_RUN_ID in line
                for line in lines
            )
            for lines in process_scans.values()
        )
    ):
        return [reason]
    identity_scans = snapshot.get("identity_process_scans")
    if not isinstance(identity_scans, dict) or set(identity_scans) != {
        "before_terminal_stability",
        "after_terminal_stability",
    }:
        return [reason]
    for sample in identity_scans.values():
        if not isinstance(sample, dict) or set(sample) != set(ALL_NODES):
            return [reason]
        for node_payload in sample.values():
            if not isinstance(node_payload, dict):
                return [reason]
            identifiers = node_payload.get("identifiers")
            matches = node_payload.get("matches")
            if (
                not isinstance(identifiers, list)
                or any(not isinstance(value, str) for value in identifiers)
                or RECONCILED_PRE_SCIENCE_PREFIX not in identifiers
                or RECONCILED_PRE_SCIENCE_RUN_ID not in identifiers
                or not isinstance(matches, list)
            ):
                return [reason]
            for match in matches:
                if not isinstance(match, dict):
                    return [reason]
                matched = match.get("matched_identifiers")
                if (
                    not isinstance(matched, list)
                    or any(not isinstance(value, str) for value in matched)
                    or RECONCILED_PRE_SCIENCE_PREFIX in matched
                    or RECONCILED_PRE_SCIENCE_RUN_ID in matched
                ):
                    return [reason]
    if attempt.get("seven_node_double_sample_process_absence_verified") is not True:
        return [reason]
    return []


def _global_snapshot_unknown(
    snapshot: Mapping[str, Any],
    *,
    generated_at: datetime,
    host_key_pins: HostKeyPins | None,
) -> list[str]:
    reasons: list[str] = []
    reasons.extend(_reconciled_pre_science_attempt_unknown(snapshot))
    if snapshot.get("schema") != REMOTE_SNAPSHOT_SCHEMA:
        reasons.append("remote_snapshot_schema_mismatch")
    try:
        collected_at = parse_utc_text(
            snapshot.get("collected_at_utc"),
            "remote snapshot collected_at_utc",
        )
    except CollectionError:
        reasons.append("remote_snapshot_timestamp_invalid")
    else:
        if collected_at > generated_at + SNAPSHOT_FUTURE_SKEW:
            reasons.append("remote_snapshot_timestamp_in_future")
        if generated_at - collected_at > SNAPSHOT_MAX_AGE:
            reasons.append("remote_snapshot_stale")
    v10k_queue = snapshot.get("v10k_queue")
    if not isinstance(v10k_queue, list):
        reasons.append("v10k_queue_evidence_invalid")
    elif v10k_queue:
        reasons.append("v10k_queue_nonempty")
    orphan_markers = snapshot.get("orphan_markers")
    if not isinstance(orphan_markers, list):
        reasons.append("orphan_marker_evidence_invalid")
    elif orphan_markers:
        reasons.append("orphan_markers_present")
    records = snapshot.get("records")
    if not isinstance(records, dict):
        reasons.append("remote_records_invalid")
    elif any(str(key).startswith("__invalid_intent__") for key in records):
        reasons.append("invalid_launch_intent_present")
    elif any(
        key != COORDINATOR.LEGACY_PREFIX
        and (not isinstance(key, str) or COORDINATOR.PREFIX_PATTERN.fullmatch(key) is None)
        for key in records
    ):
        reasons.append("foreign_or_unrecognized_launch_intent_present")
    host_keys = snapshot.get("transport_host_key_sha256")
    if (
        not isinstance(host_keys, dict)
        or set(host_keys) != {"gateway", "hpc"}
        or any(
            not isinstance(value, str) or HASH_PATTERN.fullmatch(value) is None
            for value in host_keys.values()
        )
    ):
        reasons.append("transport_host_key_evidence_invalid")
    elif dict(host_keys) != EXPECTED_TRANSPORT_HOST_KEY_SHA256:
        reasons.append("transport_host_key_pin_mismatch")
    elif host_key_pins is not None and dict(host_key_pins.values) != dict(host_keys):
        reasons.append("transport_host_key_pin_file_mismatch")
    process_scans = snapshot.get("process_scans")
    if (
        not isinstance(process_scans, dict)
        or set(process_scans) != set(ALL_NODES)
        or any(not isinstance(lines, list) for lines in process_scans.values())
    ):
        reasons.append("all_node_process_scan_evidence_incomplete")
    identity_scans = snapshot.get("identity_process_scans")
    if (
        not isinstance(identity_scans, dict)
        or set(identity_scans) != {"before_terminal_stability", "after_terminal_stability"}
        or any(
            not isinstance(sample, dict)
            or set(sample) != set(ALL_NODES)
            or any(
                not isinstance(node_payload, dict)
                or not isinstance(node_payload.get("identifiers"), list)
                or not isinstance(node_payload.get("matches"), list)
                for node_payload in sample.values()
            )
            for sample in identity_scans.values()
        )
    ):
        reasons.append("broad_process_identity_evidence_incomplete")
    lock_holders = snapshot.get("lock_holders")
    if not isinstance(lock_holders, dict) or set(lock_holders) != set(ALL_NODES):
        reasons.append("all_node_lock_holder_evidence_incomplete")
    if snapshot.get("remote_root_realpath") != EXPECTED_REMOTE_ROOT:
        reasons.append("remote_root_identity_mismatch")
    if snapshot.get("result_dir_realpath") != EXPECTED_RESULT_DIR:
        reasons.append("remote_result_dir_identity_mismatch")
    return reasons


def build_evidence(
    snapshot: Mapping[str, Any],
    rows: Sequence[Any],
    ledger: LedgerSnapshot | None,
    *,
    root: Path = LOCAL_ROOT,
    host_key_pins: HostKeyPins | None = None,
    boundary_reviews: BoundaryReviewLedger | None = None,
    generated_at: datetime | None = None,
    generation: int | None = None,
) -> dict[str, Any]:
    """Transform actual observations into the coordinator v1 evidence schema."""

    when = generated_at or utc_now()
    if when.tzinfo is None:
        raise CollectionError("generated_at must be timezone-aware")
    generation_value = generation if generation is not None else time.time_ns()
    if type(generation_value) is not int or generation_value <= 0:
        raise CollectionError("generation must be a positive integer")
    snapshot_digest = canonical_digest(snapshot)
    row_by_prefix = {row.prefix: row for row in rows}
    records = snapshot.get("records") if isinstance(snapshot.get("records"), dict) else {}
    pre_science_reconciliation_reasons = _reconciled_pre_science_attempt_unknown(snapshot)
    global_unknown_reasons = _global_snapshot_unknown(
        snapshot,
        generated_at=when.astimezone(UTC),
        host_key_pins=host_key_pins,
    )
    foreign_prefixes = sorted(
        str(prefix)
        for prefix in records
        if prefix != COORDINATOR.LEGACY_PREFIX and prefix not in row_by_prefix
    )
    if foreign_prefixes:
        global_unknown_reasons.append(
            "remote_intent_not_in_pinned_batch:" + ",".join(foreign_prefixes)
        )
    peers = snapshot.get("peers")
    if not isinstance(peers, list) or any(not isinstance(peer, dict) for peer in peers):
        global_unknown_reasons.append("active_peer_evidence_invalid")
    else:
        peer_run_ids = [
            str(_require_dict(peer.get("summary"), "active peer summary").get("run_id", ""))
            for peer in peers
        ]
        active_run_ids = [
            str(remote.get("run_id", ""))
            for remote in records.values()
            if isinstance(remote, dict) and remote.get("active_identity") is not None
        ]
        if (
            any(not run_id for run_id in peer_run_ids)
            or len(set(peer_run_ids)) != len(peer_run_ids)
            or sorted(peer_run_ids) != sorted(active_run_ids)
        ):
            global_unknown_reasons.append("active_peer_record_mapping_mismatch")

    legacy_row = row_by_prefix[COORDINATOR.LEGACY_PREFIX]
    legacy_remote = records.get(COORDINATOR.LEGACY_PREFIX)
    legacy: dict[str, Any] = {
        "prefix": COORDINATOR.LEGACY_PREFIX,
        "run_id": COORDINATOR.LEGACY_RUN_ID,
        "interval": [str(legacy_row.lower), str(legacy_row.upper)],
        "terminal_state": "unknown",
        "unknown_active": True,
        "terminal_evidence_complete": False,
        "supervisor_exit_known": False,
        "remote_process_absence_verified": False,
        "legacy_global_lock_released": False,
        "orphan_reconciled": not bool(snapshot.get("orphan_markers")),
        "scientific_gate_passed": False,
        "nonoverwriting_local_collection": False,
        "boundary_review_passed": False,
    }
    if isinstance(legacy_remote, dict) and not global_unknown_reasons:
        try:
            if legacy_remote.get("active_identity") is not None:
                active = _active_evidence(legacy_remote, legacy_row, legacy=True)
                if not _active_double_sample_verified(snapshot, legacy_remote, active):
                    raise CollectionError(
                        "legacy three-process identity is not stable across both samples"
                    )
                legacy.update(
                    terminal_state="running_first_heartbeat_verified",
                    unknown_active=False,
                    coexistence_verified=True,
                    first_heartbeat_verified=True,
                    active_identity=active["remote_identity"],
                    active_process_observation=active["remote_process_observation"],
                    active_heartbeat_observation=active["remote_heartbeat_observation"],
                    double_sample_identity_verified=True,
                )
            elif _known_terminal_failure(legacy_remote) and _snapshot_process_absence(
                snapshot,
                legacy_remote,
            ):
                _validate_record_identity(legacy_remote, legacy_row, legacy=True)
                exit_container = _require_dict(legacy_remote.get("exit"), "legacy exit")
                legacy.update(
                    terminal_state="failure",
                    unknown_active=False,
                    supervisor_exit_known=True,
                    remote_process_absence_verified=True,
                    terminal_record_sha256=_require_hash(
                        _require_dict(exit_container.get("file"), "legacy exit file").get("sha256"),
                        "legacy terminal record hash",
                    ),
                    remote_observation=legacy_remote,
                )
            elif _snapshot_process_absence(snapshot, legacy_remote):
                _validate_record_identity(legacy_remote, legacy_row, legacy=True)
                try:
                    complete = _terminal_success_record(
                        legacy_remote,
                        legacy_row,
                        ledger,
                        boundary_reviews,
                        root=root,
                    )
                except CollectionError as exc:
                    legacy.update(
                        terminal_state="success_pending_verified_collection",
                        unknown_active=False,
                        supervisor_exit_known=True,
                        remote_process_absence_verified=True,
                        diagnostic=str(exc),
                    )
                else:
                    legacy.update(
                        terminal_state="success",
                        unknown_active=False,
                        terminal_evidence_complete=True,
                        supervisor_exit_known=True,
                        remote_process_absence_verified=True,
                        legacy_global_lock_released=_legacy_lock_released(snapshot),
                        scientific_gate_passed=True,
                        nonoverwriting_local_collection=True,
                        terminal_record_sha256=complete["terminal_record_sha256"],
                        remote_sha256=complete["remote_sha256"],
                        local_sha256=complete["local_sha256"],
                        remote_paths=complete["remote_paths"],
                        local_paths=complete["local_paths"],
                        scientific_validation=complete["scientific_validation"],
                        collection_ledger_path=complete["collection_ledger_path"],
                        collection_ledger_sha256=complete["collection_ledger_sha256"],
                        log_components=complete["log_components"],
                        boundary_review_passed=complete["boundary_review_passed"],
                        boundary_review=complete["boundary_review"],
                        boundary_review_ledger_path=complete["boundary_review_ledger_path"],
                        boundary_review_ledger_sha256=complete["boundary_review_ledger_sha256"],
                        remote_observation=legacy_remote,
                    )
                    if not legacy["legacy_global_lock_released"]:
                        legacy["terminal_evidence_complete"] = False
            else:
                legacy["diagnostic"] = "legacy process absence is not proven"
        except CollectionError as exc:
            legacy["terminal_state"] = "unknown"
            legacy["unknown_active"] = True
            legacy["diagnostic"] = str(exc)

    if global_unknown_reasons:
        legacy["unknown_active"] = True
        legacy["terminal_state"] = "unknown"
        legacy["diagnostic"] = global_unknown_reasons

    run_evidence: dict[str, dict[str, Any]] = {}
    for prefix, remote in records.items():
        if prefix == COORDINATOR.LEGACY_PREFIX or prefix not in row_by_prefix:
            continue
        row = row_by_prefix[prefix]
        if not isinstance(remote, dict):
            run_evidence[prefix] = {
                "state": "unknown_active",
                "unknown_active": True,
                "interval": [str(row.lower), str(row.upper)],
                "diagnostic": "remote record is not an object",
            }
            continue
        try:
            if remote.get("active_identity") is not None:
                record = _active_evidence(remote, row, legacy=False)
                if not _active_double_sample_verified(snapshot, remote, record):
                    raise CollectionError(
                        "parallel-v3 three-process identity is not stable across both samples"
                    )
            elif _known_terminal_failure(remote) and _snapshot_process_absence(
                snapshot,
                remote,
            ):
                _validate_record_identity(remote, row, legacy=False)
                exit_container = _require_dict(remote.get("exit"), "terminal exit")
                record = {
                    "state": "terminal_failure",
                    "unknown_active": False,
                    "interval": [str(row.lower), str(row.upper)],
                    "run_id": remote.get("run_id"),
                    "terminal_record_sha256": _require_hash(
                        _require_dict(exit_container.get("file"), "exit file").get("sha256"),
                        "terminal failure record hash",
                    ),
                    "remote_process_absence_verified": True,
                    "remote_observation": remote,
                }
            elif _snapshot_process_absence(snapshot, remote):
                try:
                    record = _terminal_success_record(
                        remote,
                        row,
                        ledger,
                        boundary_reviews,
                        root=root,
                    )
                except CollectionError as exc:
                    _validate_record_identity(remote, row, legacy=False)
                    record = {
                        "state": "unknown_active",
                        "unknown_active": True,
                        "interval": [str(row.lower), str(row.upper)],
                        "run_id": remote.get("run_id"),
                        "observed_state": "terminal_success_pending_verified_collection",
                        "diagnostic": str(exc),
                        "remote_observation": remote,
                    }
            else:
                raise CollectionError("neither active identity nor terminal absence is proven")
        except CollectionError as exc:
            record = {
                "state": "unknown_active",
                "unknown_active": True,
                "interval": [str(row.lower), str(row.upper)],
                "run_id": remote.get("run_id"),
                "diagnostic": str(exc),
                "remote_observation": remote,
            }
        run_evidence[prefix] = record

    evidence: dict[str, Any] = {
        "schema": COORDINATOR.EVIDENCE_SCHEMA,
        "batch_id": COORDINATOR.BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
        "generated_at_utc": utc_text(when),
        "generation": generation_value,
        "collector": {
            "schema": COLLECTOR_SCHEMA,
            "script_path": str(Path(__file__).resolve()),
            "script_sha256": sha256_file(Path(__file__).resolve()),
            "cwd": str(Path.cwd().resolve()),
            "snapshot_sha256": snapshot_digest,
            "collection_ledger_path": str(ledger.path) if ledger else None,
            "collection_ledger_sha256": ledger.sha256 if ledger else None,
            "boundary_review_ledger_path": (
                str(boundary_reviews.path) if boundary_reviews else None
            ),
            "boundary_review_ledger_sha256": (
                boundary_reviews.sha256 if boundary_reviews else None
            ),
            "transport_host_key_pins_path": (str(host_key_pins.path) if host_key_pins else None),
            "transport_host_key_pins_sha256": (host_key_pins.sha256 if host_key_pins else None),
            "remote_read_only": True,
            "global_unknown_reasons": global_unknown_reasons,
            "transport_host_key_sha256": snapshot.get("transport_host_key_sha256"),
            "reconciled_pre_science_attempt": {
                "state": (
                    "reconciled_pre_science_attempt"
                    if not pre_science_reconciliation_reasons
                    else "unknown"
                ),
                "prefix": RECONCILED_PRE_SCIENCE_PREFIX,
                "run_id": RECONCILED_PRE_SCIENCE_RUN_ID,
                "intent_path": RECONCILED_PRE_SCIENCE_PATHS["intent"],
                "intent_sha256": RECONCILED_PRE_SCIENCE_INTENT_SHA256,
                "supervisor_stdout_path": RECONCILED_PRE_SCIENCE_PATHS["supervisor_stdout"],
                "supervisor_stdout_sha256": (RECONCILED_PRE_SCIENCE_STDOUT_SHA256),
                "supervisor_stderr_path": RECONCILED_PRE_SCIENCE_PATHS["supervisor_stderr"],
                "supervisor_stderr_sha256": (RECONCILED_PRE_SCIENCE_STDERR_SHA256),
                "run_dir_absent": not pre_science_reconciliation_reasons,
                "claim_dir_absent": not pre_science_reconciliation_reasons,
                "canonical_prefix_absent": not pre_science_reconciliation_reasons,
                "seven_node_double_sample_process_absence_verified": (
                    not pre_science_reconciliation_reasons
                ),
                "diagnostics": pre_science_reconciliation_reasons,
            },
        },
        "legacy": legacy,
        "runs": run_evidence,
    }
    pilot_complete = all(
        prefix in run_evidence
        and COORDINATOR._terminal_success_complete(
            run_evidence[prefix],
            row_by_prefix[prefix],
        )
        for prefix in COORDINATOR.PILOT_PREFIXES
    )
    if pilot_complete:
        evidence["pilot_release"] = {
            "approved": True,
            "all_three_terminal_success": True,
            "serialized_collection_complete": True,
            "basis": [
                {
                    "prefix": prefix,
                    "terminal_record_sha256": run_evidence[prefix]["terminal_record_sha256"],
                    "collection_ledger_sha256": run_evidence[prefix]["collection_ledger_sha256"],
                }
                for prefix in COORDINATOR.PILOT_PREFIXES
            ],
        }
    return evidence


def authorize_selected_transition(
    evidence: Mapping[str, Any],
    rows: Sequence[Any],
    selected_prefix: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Any]:
    """Bind one fresh single-use transition to exactly ``plan.selected``."""

    plan = COORDINATOR.make_plan(rows, evidence)
    if plan.selected is None:
        raise CollectionError("coordinator has no eligible selected row")
    if plan.selected.prefix != selected_prefix:
        raise CollectionError(
            f"requested prefix {selected_prefix} is not plan.selected {plan.selected.prefix}"
        )
    collector = _require_dict(evidence.get("collector"), "collector evidence")
    snapshot_sha256 = _require_hash(
        collector.get("snapshot_sha256"),
        "collector snapshot hash",
    )
    generation = evidence.get("generation")
    if type(generation) is not int or generation <= 0:
        raise CollectionError("evidence generation is invalid")
    transition_material = {
        "snapshot_sha256": snapshot_sha256,
        "generation": generation,
        "prefix": plan.selected.prefix,
        "interval": [str(plan.selected.lower), str(plan.selected.upper)],
        "batch_id": COORDINATOR.BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
    }
    transition_id = canonical_digest(transition_material)
    authorized = deepcopy(dict(evidence))
    authorized["transition"] = {
        "transition_id": transition_id,
        "state": COORDINATOR.TRANSITION_STATE,
        "batch_id": COORDINATOR.BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
        "evidence_generation": generation,
        "prefix": plan.selected.prefix,
        "interval": [str(plan.selected.lower), str(plan.selected.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "derivation": transition_material,
    }
    try:
        COORDINATOR.validate_launch_transition(
            authorized,
            plan.selected,
            now=now,
        )
    except COORDINATOR.CoordinationError as exc:
        raise CollectionError(f"coordinator rejected generated transition: {exc}") from exc
    return authorized, plan.selected


def write_o_excl_json(
    path: Path,
    value: Mapping[str, Any],
    *,
    root: Path = LOCAL_ROOT,
) -> tuple[Path, str]:
    """Write one immutable JSON file inside ``root``; never replace a target."""

    canonical_root = root.resolve(strict=True)
    if not path.is_absolute():
        path = canonical_root / path
    parent = path.parent.resolve(strict=True)
    try:
        parent.relative_to(canonical_root)
    except ValueError as exc:
        raise CollectionError("evidence output parent is outside the canonical repo") from exc
    if path.parent.absolute() != parent:
        raise CollectionError("evidence output parent traverses a symlink")
    target = parent / path.name
    if target.suffix.lower() != ".json":
        raise CollectionError("evidence output must have a .json suffix")
    if target.exists() or target.is_symlink():
        raise CollectionError(f"evidence output already exists: {target}")
    payload = (
        json.dumps(
            value,
            sort_keys=True,
            indent=2,
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        + b"\n"
    )
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    descriptor = os.open(target, flags, 0o440)
    try:
        offset = 0
        while offset < len(payload):
            offset += os.write(descriptor, payload[offset:])
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    try:
        os.chmod(target, 0o440)
    except OSError as exc:
        raise CollectionError(f"cannot make evidence read-only: {target}") from exc
    if os.name != "nt":
        parent_fd = os.open(parent, os.O_RDONLY)
        try:
            os.fsync(parent_fd)
        finally:
            os.close(parent_fd)
    return target, sha256_file(target)


def plan_payload(evidence: Mapping[str, Any], plan: Any) -> dict[str, Any]:
    selected = None
    if plan.selected is not None:
        selected = {
            "prefix": plan.selected.prefix,
            "interval": [str(plan.selected.lower), str(plan.selected.upper)],
            "sequence": plan.selected.sequence,
        }
    return {
        "event": "stage1_v10k_parallel_evidence_plan",
        "read_only": True,
        "write_performed": False,
        "batch_id": COORDINATOR.BATCH_ID,
        "generation": evidence.get("generation"),
        "snapshot_sha256": _require_dict(evidence.get("collector"), "collector").get(
            "snapshot_sha256"
        ),
        "legacy_state": plan.state.legacy_state,
        "legacy_terminal": plan.state.legacy_terminal,
        "legacy_coexistence_verified": plan.state.legacy_coexistence_verified,
        "legacy_ready": plan.state.legacy_ready,
        "active_count": plan.state.active_count,
        "capacity": plan.state.capacity,
        "pilot_released": plan.state.pilot_released,
        "selected": selected,
        "eligible": [row.prefix for row in plan.eligible],
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--collection-ledger",
        type=Path,
        help=(
            "Optional strict stage1_v10k_nonoverwriting_collection_v1 ledger "
            "inside the canonical repository. Missing ledger means no local "
            "collection can be certified."
        ),
    )
    parser.add_argument(
        "--boundary-review-ledger",
        type=Path,
        help=(
            "Optional strict stage1_v10k_boundary_review_v1 ledger inside the "
            "canonical repository. Only exact prefix/run/terminal-hash matches "
            "with verified review evidence can release a sibling child."
        ),
    )
    parser.add_argument(
        "--host-key-pins",
        type=Path,
        help=(
            "Optional strict stage1_v10k_transport_host_key_pins_v1 JSON inside "
            "the canonical repository; values must match the built-in pins."
        ),
    )
    parser.add_argument(
        "--write-selected-prefix",
        help="Write only if this exact prefix is coordinator plan.selected.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="Absent .json target inside an existing canonical-repo directory.",
    )
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    provider_factory: Callable[[], SnapshotProvider] = LiveSnapshotProvider,
) -> int:
    try:
        args = parse_args(argv)
        if (args.write_selected_prefix is None) != (args.output is None):
            raise CollectionError("--write-selected-prefix and --output must be provided together")
        COORDINATOR.verify_canonical_repo()
        rows = COORDINATOR.load_batch()
        ledger = load_collection_ledger(args.collection_ledger)
        boundary_reviews = load_boundary_review_ledger(args.boundary_review_ledger)
        host_key_pins = load_host_key_pins(args.host_key_pins)
        snapshot = provider_factory().collect()
        evidence = build_evidence(
            snapshot,
            rows,
            ledger,
            host_key_pins=host_key_pins,
            boundary_reviews=boundary_reviews,
        )
        plan = COORDINATOR.make_plan(rows, evidence)
        print(json.dumps(plan_payload(evidence, plan), sort_keys=True), flush=True)
        if args.write_selected_prefix is None:
            return 0
        authorized, selected = authorize_selected_transition(
            evidence,
            rows,
            args.write_selected_prefix,
        )
        output, digest = write_o_excl_json(args.output, authorized)
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_transition_evidence_written",
                    "write_performed": True,
                    "output": str(output),
                    "sha256": digest,
                    "prefix": selected.prefix,
                    "interval": [str(selected.lower), str(selected.upper)],
                    "transition_id": authorized["transition"]["transition_id"],
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 0
    except (CollectionError, COORDINATOR.CoordinationError) as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_evidence_blocked",
                    "error": str(exc),
                    "write_performed": False,
                    "launch_performed": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
