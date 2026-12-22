"""Reconcile one immutable Stage 1 scheduler-conflict terminal failure.

The default command is read-only. It takes two independent live observations
through the frozen v4 collector and probes the existing node001 resource-lock
set. Each observation owns exactly one fresh GPU2-to-HPC transport and reuses
it for the base snapshot, claim audit, and terminal-closure probe; the second
accepted observation owns a different fresh transport. A transport-only
failure discards that whole observation, and at most four whole-observation
attempts may be made to obtain two complete observations. There is no
command-level retry and incomplete evidence is never reused. A local ledger is
created only with both ``--write`` and ``--output``; the destination uses
``O_EXCL`` and is never overwritten. This program has no launch, scientific-run
retry, termination, affinity, or priority-control action.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts" / "revision"
COLLECTOR_PATH = REVISION_DIR / "collect_stage1_v10k_parallel_evidence_v2.py"
COLLECTOR_SHA256 = "b92a294a644603f4011a0a988a90986b314ef6d4402b60984f7b970d5fdc3e9b"

SCHEMA = "stage1_v10k_terminal_failure_reconciliation_v1"
PREFIX = "all4_w10_10500000_10531250_recert_r2"
RUN_ID = "pv3_10500000_10531250_20260901T130244Z_9f946a31"
NODE = "node001"
EXPECTED_REMOTE_UID = 1004
CPU_SET = (1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13)
INTERVAL = ("1.05", "1.053125")
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
APPROVED_BATCH_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
TRANSITION_ID = "e9277bcbc64ddf82e661d58a285a5ba347b89dac125911fe7af09cc2191887b7"
TRANSITION_GENERATION = 1788267549955833000
TRANSITION_EVIDENCE_SHA256 = "8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328"
TRANSITION_CLAIM_SHA256 = "4c8cf966755845cbbc4079d26d4181ea38c2c1709dfdcdbe142b490d3c19b558"
TERMINAL_RECORD_SHA256 = "67a8642f7d252486f41e0d7516272d63042b66261d351efc87340c844ae76c68"
TERMINAL_RECORD_SIZE = 939
RUNNER_SHA256 = "79213ab96763aea48d267dae53d435a4810674d49800bf75946cbfadb7c9925f"
SOLVER_SHA256 = "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
BUNDLE_MANIFEST_SHA256 = "d894737d636734278cfaeba2969d8c1f343ca33944c4b79f0e168f8e9f578281"
LAUNCH_SCRIPT_SHA256 = "1495c92e831dab5c7f07c8060e215c3157d2613f20de81e2e577c087078098c1"
INTENT_SHA256 = "89f11e9bf683cad5c8a5527813e05fabf286f928c064fa20c696a6b308dea923"
INTENT_SIZE = 4239
RECEIPT_SHA256 = "d7ff55f1b90eeeae561320516b68ed3099aa1fe6776ca18cf7ba9e3d35658231"
RECEIPT_SIZE = 6705
RUNNER_RECORD_SHA256 = "dc6b1092add6d5dd1f32bac92d4d8b86f3c216fb0575ae19cd3cad339939732b"
RUNNER_RECORD_SIZE = 19777
SELECTION_POLICY = "parallel_v3_node001_node006_live_resource_rank"
EXPECTED_DEPENDENCY_SHA256 = {
    "bundle/stage1_slepc_spectrum_slice.py": SOLVER_SHA256,
    "configs/fullscale_systems_registry.csv": (
        "ad1622168d27a0a3673c39062155c2d9808e369294e7913a3604921cff517cb8"
    ),
    "data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl": (
        "23dd4c0181dba6e2de842699bd5d0fd3f0d8da9dda403b29dca0f6f8c591c1b6"
    ),
    "scripts/revision/stage1_fullscale_sweep.py": (
        "ed16b4ebdcdb947ef2ca952dbeed8dcd6c2eb0d56fa8aed58c1b26a27c9bde9d"
    ),
    "scripts/revision/stage2_temporal_split.py": (
        "8efcd75fd939bf91b37eed7f84043e04a59c209ed42e9e44e7e801496919446f"
    ),
    "sensingcompress/__init__.py": (
        "64a164971cf9c982ad4d8d46620885e139c3851bafe6af093052dda85f1e8f3b"
    ),
    "sensingcompress/theory/__init__.py": (
        "dd7033dae8d8e145842d5164cf991d1962db6d7b571bf08e5a940957cd721386"
    ),
    "sensingcompress/theory/directed_gsp.py": (
        "5e73e7af6f5849593bc2e62bf1388f37a8778b85d4e15e79f7ab0a97a007607f"
    ),
    "sensingcompress/theory/gsp.py": (
        "241c37c62ff0f047025b790f50e5aab9b5502e5ff32f5eeb2c8318e410370f49"
    ),
    "sensingcompress/theory/multilayer_gsp.py": (
        "38257159519d0890a9b7cd4416af99932ce0fbf818bb04254b64e4afdf7e713f"
    ),
}
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
SOLVER_STDERR_SHA256 = "b9a6380345975dfd5169f26dec8826c34bdb1c78d91bd3fd61f7e646c9438332"
SOLVER_STDERR_SIZE = 3035
FINISHED_AT = "2026-09-01T17:23:28Z"
TERMINATION_REASON = (
    "scheduler_conflict:19077|aiyw04|ning|CONFIGURING|node001|node001\n"
    "19078|aiyw05|ning|CONFIGURING|node001|node001"
)
REMOTE_ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007"
RESULT_DIR = (
    f"{REMOTE_ROOT}/figures/revision/stage1_parseval_v2/"
    "tamu_resolution_20260714/v10k_slepc_slices_r2"
)
ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
MAX_OBSERVATION_ATTEMPTS = 4
SAFE_TRANSPORT_DIAGNOSTIC_PATTERN = re.compile(
    r"^transient_read_only_transport:(?:operation_[0-9]+_(?:login_login|"
    r"node_node00[1-7])_(?:empty_result|EOFError|NoValidConnectionsError|"
    r"SSHException|TimeoutError)|empty_result_(?:login|node00[1-7]|unknown)|"
    r"connect_(?:EOFError|NoValidConnectionsError|SSHException|TimeoutError))$"
)
LEGACY_EMPTY_RESULT_PATTERN = re.compile(
    r"failed rc=-1; stdout=(?:''|b''); stderr=(?:''|b'')"
)
APPROVED_NODE_PATTERN = re.compile(r"\bnode00[1-7]\b")
CONNECT_TRANSPORT_EXCEPTION_NAMES = frozenset(
    {"EOFError", "NoValidConnectionsError", "SSHException", "TimeoutError"}
)


def _transport_exception_name(exc: BaseException) -> str | None:
    """Recognize actual closed-set transport exception types, not spoofed names."""

    exception_type = type(exc)
    if exception_type in {EOFError, TimeoutError}:
        return exception_type.__name__
    paramiko_exceptions = sys.modules.get("paramiko.ssh_exception")
    approved_paramiko_types = {
        getattr(paramiko_exceptions, name, None)
        for name in ("NoValidConnectionsError", "SSHException")
    }
    approved_paramiko_types.discard(None)
    if exception_type in approved_paramiko_types:
        return exception_type.__name__
    return None

REMOTE_TERMINAL_CLOSURE_AUDIT = r"""
import base64, fcntl, json, os, stat, sys

locks = json.loads(base64.b64decode(sys.argv[1], validate=True))
absent_paths = json.loads(base64.b64decode(sys.argv[2], validate=True))
identifiers = json.loads(base64.b64decode(sys.argv[3], validate=True))
if (
    not isinstance(locks, list) or len(locks) != 13 or len(set(locks)) != 13
    or not isinstance(absent_paths, list) or len(absent_paths) != 5
    or len(set(absent_paths)) != 5
    or not isinstance(identifiers, list) or len(identifiers) != 2
    or any(not isinstance(value, str) or not value for value in locks + absent_paths + identifiers)
):
    raise RuntimeError("terminal-closure probe arguments are invalid")

uid = os.getuid()
errors = []

def process_scan(phase):
    matches = []
    for name in os.listdir("/proc"):
        if not name.isdigit() or int(name) == os.getpid():
            continue
        root = "/proc/" + name
        try:
            if os.stat(root).st_uid != uid:
                continue
            raw = open(root + "/cmdline", "rb").read()
            found = sorted(value for value in identifiers if value.encode() in raw)
            if not found:
                continue
            argv = [
                value.decode("utf-8", "surrogateescape")
                for value in raw.split(b"\0") if value
            ]
            matches.append({"pid": int(name), "argv": argv, "matched_identifiers": found})
        except (FileNotFoundError, ProcessLookupError):
            continue
        except OSError as exc:
            if exc.errno in (2, 3):
                continue
            errors.append({
                "operation": "process_scan", "phase": phase,
                "pid": int(name), "errno": exc.errno,
            })
    return sorted(matches, key=lambda value: value["pid"])

before = process_scan("before_lock_probe")
absence_records = []
for path in absent_paths:
    try:
        info = os.lstat(path)
    except FileNotFoundError as exc:
        absence_records.append({"path": path, "state": "absent_enoent", "errno": exc.errno})
    except OSError as exc:
        absence_records.append({"path": path, "state": "error", "errno": exc.errno})
        errors.append({"path": path, "operation": "lstat", "errno": exc.errno})
    else:
        absence_records.append({
            "path": path,
            "state": "present",
            "device": int(info.st_dev),
            "inode": int(info.st_ino),
            "mode": int(info.st_mode),
        })

records = []
open_fds = []
for path in locks:
    fd = None
    try:
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode):
            raise RuntimeError("target lock is not a regular file")
        flags = os.O_WRONLY | os.O_APPEND
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(path, flags)
        opened = os.fstat(fd)
        if (opened.st_dev, opened.st_ino) != (info.st_dev, info.st_ino):
            raise RuntimeError("target lock inode changed")
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            held = True
        else:
            held = False
        records.append({
            "path": path,
            "held": held,
            "device": int(opened.st_dev),
            "inode": int(opened.st_ino),
        })
        open_fds.append(fd)
        fd = None
    except Exception as exc:
        if fd is not None:
            os.close(fd)
        records.append({"path": path, "held": None, "error": type(exc).__name__})
        errors.append({"path": path, "operation": "lock_probe", "error": type(exc).__name__})
during = process_scan("while_free_locks_held")
for fd in open_fds:
    os.close(fd)
after = process_scan("after_lock_probe")
print(json.dumps({
    "uid": uid,
    "records": records,
    "absence_records": absence_records,
    "process_samples": {
        "before_lock_probe": before,
        "while_free_locks_held": during,
        "after_lock_probe": after,
    },
    "errors": errors,
}, sort_keys=True))
"""


class ReconciliationError(RuntimeError):
    """A terminal-failure observation is incomplete or differs."""


class TransientObservationTransportError(ReconciliationError):
    """One whole read-only observation was incomplete due only to transport."""


class UnknownLocalWriteError(ReconciliationError):
    """An O_EXCL target was created but its final byte identity is uncertain."""

    def __init__(self, path: Path, cause: BaseException) -> None:
        super().__init__(
            f"local ledger write is UNKNOWN_OR_PARTIAL at {path}: "
            f"{type(cause).__name__}: {cause}; do not retry or replace"
        )
        self.path = path


class _BorrowedSessionContext:
    """Expose one owned Session to nested frozen collectors without closing it."""

    def __init__(self, session: Any) -> None:
        self._session = session

    def __enter__(self) -> Any:
        return self._session

    def __exit__(self, *_args: object) -> None:
        return None


class _DispatcherSessionView:
    """Delegate a dispatcher module while replacing only its Session factory."""

    def __init__(self, dispatcher: ModuleType, session: Any) -> None:
        object.__setattr__(self, "_dispatcher", dispatcher)
        object.__setattr__(self, "_session", session)

    def __getattr__(self, name: str) -> Any:
        if name == "Session":
            return lambda: _BorrowedSessionContext(self._session)
        return getattr(self._dispatcher, name)

    def __setattr__(self, name: str, value: Any) -> None:
        if name in {"_dispatcher", "_session"}:
            object.__setattr__(self, name, value)
            return
        if name == "Session":
            raise ReconciliationError("borrowed dispatcher Session cannot be replaced")
        setattr(self._dispatcher, name, value)


class _ContextualReadOnlySession:
    """Add non-sensitive operation context to transport failures."""

    def __init__(self, session: Any) -> None:
        self._session = session
        self._operation_count = 0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._session, name)

    def _next_operation(self) -> int:
        self._operation_count += 1
        return self._operation_count

    def login(self, command: str, timeout: int = 120) -> Any:
        number = self._next_operation()
        try:
            result = self._session.login(command, timeout=timeout)
            empty_result = (
                getattr(result, "returncode", None) == -1
                and getattr(result, "stdout", None) in {"", b""}
                and getattr(result, "stderr", None) in {"", b""}
            )
        except Exception as exc:
            exception_name = _transport_exception_name(exc)
            if exception_name is None:
                raise ReconciliationError(
                    f"read-only login operation {number} failed without a classified "
                    "transport signal"
                ) from None
            raise TransientObservationTransportError(
                "transient_read_only_transport:"
                f"operation_{number}_login_login_{exception_name}"
            ) from None
        if empty_result:
            raise TransientObservationTransportError(
                f"transient_read_only_transport:operation_{number}_login_login_empty_result"
            )
        return result

    def node(self, node: str, command: str, timeout: int = 120) -> Any:
        if node not in ALL_NODES:
            raise ReconciliationError("read-only node target is not approved")
        number = self._next_operation()
        try:
            result = self._session.node(node, command, timeout=timeout)
            empty_result = (
                getattr(result, "returncode", None) == -1
                and getattr(result, "stdout", None) in {"", b""}
                and getattr(result, "stderr", None) in {"", b""}
            )
        except Exception as exc:
            exception_name = _transport_exception_name(exc)
            if exception_name is None:
                raise ReconciliationError(
                    f"read-only node operation {number} on {node} failed without a "
                    "classified transport signal"
                ) from None
            raise TransientObservationTransportError(
                "transient_read_only_transport:"
                f"operation_{number}_node_{node}_{exception_name}"
            ) from None
        if empty_result:
            raise TransientObservationTransportError(
                f"transient_read_only_transport:operation_{number}_node_{node}_empty_result"
            )
        return result


def classify_transient_transport_exception(
    exc: BaseException,
    *,
    during_connect: bool = False,
) -> str | None:
    """Return only a closed-vocabulary transport diagnostic, never raw text."""

    if isinstance(exc, TransientObservationTransportError):
        diagnostic = str(exc)
        if SAFE_TRANSPORT_DIAGNOSTIC_PATTERN.fullmatch(diagnostic) is not None:
            return diagnostic
        return None
    message = str(exc)
    if during_connect and LEGACY_EMPTY_RESULT_PATTERN.search(message) is not None:
        nodes = sorted(set(APPROVED_NODE_PATTERN.findall(message)))
        target = nodes[0] if len(nodes) == 1 else "unknown"
        diagnostic = f"transient_read_only_transport:empty_result_{target}"
        if SAFE_TRANSPORT_DIAGNOSTIC_PATTERN.fullmatch(diagnostic) is not None:
            return diagnostic
    exception_name = _transport_exception_name(exc)
    if during_connect and exception_name in CONNECT_TRANSPORT_EXCEPTION_NAMES:
        diagnostic = f"transient_read_only_transport:connect_{exception_name}"
        if SAFE_TRANSPORT_DIAGNOSTIC_PATTERN.fullmatch(diagnostic) is not None:
            return diagnostic
    return None


def canonical_json_bytes(value: object, *, pretty: bool = False) -> bytes:
    try:
        options: dict[str, Any] = {
            "sort_keys": True,
            "ensure_ascii": False,
            "allow_nan": False,
        }
        if pretty:
            options["indent"] = 2
        else:
            options["separators"] = (",", ":")
        return json.dumps(value, **options).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ReconciliationError("reconciliation is not canonical-JSON serializable") from exc


def canonical_digest(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def utc_text(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise ReconciliationError(f"{label} must be an object")
    return value


def _hash(value: object, label: str) -> str:
    if not isinstance(value, str) or HASH_PATTERN.fullmatch(value) is None:
        raise ReconciliationError(f"{label} is not a lowercase SHA256")
    return value


def _float_pair(value: object) -> tuple[float, float] | None:
    if not isinstance(value, list) or len(value) != 2:
        return None
    try:
        return float(value[0]), float(value[1])
    except (TypeError, ValueError):
        return None


def verify_canonical_repo() -> Path:
    root = LOCAL_ROOT.resolve(strict=True)
    if Path.cwd().resolve(strict=True) != root:
        raise ReconciliationError(f"cwd must be canonical repository: {Path.cwd()}")
    completed = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"],
        text=True,
        capture_output=True,
        timeout=30,
        check=False,
    )
    if completed.returncode:
        raise ReconciliationError(f"git root query failed: {completed.stderr.strip()}")
    if Path(completed.stdout.strip()).resolve(strict=True) != root:
        raise ReconciliationError(f"git root differs: {completed.stdout.strip()}")
    return root


def load_collector() -> ModuleType:
    resolved = COLLECTOR_PATH.resolve(strict=True)
    if sha256_file(resolved) != COLLECTOR_SHA256:
        raise ReconciliationError("frozen v2 collector fingerprint differs")
    spec = importlib.util.spec_from_file_location(
        "stage1_v10k_terminal_reconciliation_collector_v2", resolved
    )
    if spec is None or spec.loader is None:
        raise ReconciliationError("cannot load frozen v2 collector")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    if sha256_file(resolved) != COLLECTOR_SHA256:
        raise ReconciliationError("frozen v2 collector changed during import")
    return module


def _json_payload(record: Mapping[str, Any], label: str) -> Mapping[str, Any]:
    container = _mapping(record.get(label), f"{label} observation")
    info = _mapping(container.get("file"), f"{label} file")
    if not (
        container.get("error") is None
        and info.get("exists") is True
        and info.get("is_file") is True
        and info.get("is_symlink") is False
    ):
        raise ReconciliationError(f"{label} is absent or unsafe")
    _hash(info.get("sha256"), f"{label} file hash")
    return _mapping(container.get("value"), f"{label} payload")


def _require_absent_json(record: Mapping[str, Any], label: str) -> None:
    container = _mapping(record.get(label), f"{label} observation")
    info = _mapping(container.get("file"), f"{label} file")
    if not (
        container.get("value") is None
        and container.get("error") is None
        and info.get("exists") is False
        and info.get("is_file") is False
        and info.get("is_symlink") is False
        and info.get("sha256") is None
    ):
        raise ReconciliationError(f"{label} publication is present or ambiguous")


def _require_absent_file(info: object, label: str) -> None:
    value = _mapping(info, label)
    if not (
        value.get("exists") is False
        and value.get("is_file") is False
        and value.get("is_symlink") is False
        and value.get("sha256") is None
    ):
        raise ReconciliationError(f"{label} is present or ambiguous")


def resource_lock_paths() -> tuple[str, ...]:
    base = f"{REMOTE_ROOT}/.direct_locks/resources"
    return (
        f"{base}/{NODE}.v10k.lock",
        *(f"{base}/{NODE}.cpu{cpu:03d}.lock" for cpu in CPU_SET),
    )


def publication_absence_paths() -> tuple[str, ...]:
    return (
        f"{REMOTE_ROOT}/.direct_runs/stage1_v10k/{RUN_ID}/published.json",
        f"{REMOTE_ROOT}/.direct_claims/stage1_v10k/{PREFIX}/complete.json",
        f"{RESULT_DIR}/{PREFIX}.json",
        f"{RESULT_DIR}/{PREFIX}.npz",
        f"{RESULT_DIR}/{PREFIX}.time.txt",
    )


def validate_lock_observation(value: object) -> dict[str, Any]:
    observation = _mapping(value, "terminal-closure observation")
    if observation.get("errors") != []:
        raise ReconciliationError("terminal-closure observation contains errors")
    records = observation.get("records")
    if not isinstance(records, list) or len(records) != 13:
        raise ReconciliationError("resource-lock observation is incomplete")
    expected = resource_lock_paths()
    observed_paths = tuple(
        item.get("path") if isinstance(item, Mapping) else None for item in records
    )
    if observed_paths != expected:
        raise ReconciliationError("resource-lock path order or identity differs")
    for item in records:
        record = _mapping(item, "resource-lock record")
        if (
            record.get("held") is not False
            or type(record.get("device")) is not int
            or type(record.get("inode")) is not int
        ):
            raise ReconciliationError("a target resource lock is held or ambiguous")
    absence = observation.get("absence_records")
    if not isinstance(absence, list) or len(absence) != 5:
        raise ReconciliationError("publication-absence observation is incomplete")
    absence_paths = tuple(
        item.get("path") if isinstance(item, Mapping) else None for item in absence
    )
    if absence_paths != publication_absence_paths():
        raise ReconciliationError("publication-absence path order or identity differs")
    for item in absence:
        record = _mapping(item, "publication-absence record")
        if record.get("state") != "absent_enoent" or record.get("errno") != 2:
            raise ReconciliationError("publication absence is not proven by ENOENT")
    samples = _mapping(observation.get("process_samples"), "lock-probe process samples")
    if set(samples) != {
        "before_lock_probe",
        "while_free_locks_held",
        "after_lock_probe",
    }:
        raise ReconciliationError("lock-probe process samples are incomplete")
    if any(value != [] for value in samples.values()):
        raise ReconciliationError("target process appeared around the resource-lock probe")
    if type(observation.get("uid")) is not int or observation.get("uid") != EXPECTED_REMOTE_UID:
        raise ReconciliationError(
            "terminal-closure probe UID differs from the historical runner UID"
        )
    return {
        "uid": observation["uid"],
        "records": [dict(_mapping(item, "resource-lock record")) for item in records],
        "absence_records": [dict(_mapping(item, "publication-absence record")) for item in absence],
        "process_samples": dict(samples),
        "errors": [],
    }


def _validate_process_absence(snapshot: Mapping[str, Any]) -> None:
    scans = _mapping(snapshot.get("process_scans"), "process scans")
    if set(scans) != set(ALL_NODES):
        raise ReconciliationError("process scans do not cover all seven nodes")
    for node, lines in scans.items():
        if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
            raise ReconciliationError(f"process scan is invalid on {node}")
        if any(PREFIX in line or RUN_ID in line for line in lines):
            raise ReconciliationError(f"target process remains visible on {node}")

    identity = _mapping(snapshot.get("identity_process_scans"), "identity scans")
    expected_phases = {"before_terminal_stability", "after_terminal_stability"}
    if set(identity) != expected_phases:
        raise ReconciliationError("identity process phases are incomplete")
    for phase, sample_value in identity.items():
        sample = _mapping(sample_value, f"{phase} identity sample")
        if set(sample) != set(ALL_NODES):
            raise ReconciliationError(f"{phase} does not cover all seven nodes")
        for node, payload_value in sample.items():
            payload = _mapping(payload_value, f"{phase} identity result on {node}")
            identifiers = payload.get("identifiers")
            matches = payload.get("matches")
            if (
                not isinstance(identifiers, list)
                or PREFIX not in identifiers
                or RUN_ID not in identifiers
                or not isinstance(matches, list)
            ):
                raise ReconciliationError(f"{phase} target identity coverage differs on {node}")
            for match_value in matches:
                match = _mapping(match_value, f"{phase} identity match on {node}")
                matched = match.get("matched_identifiers")
                if not isinstance(matched, list):
                    raise ReconciliationError(f"{phase} identity match is invalid on {node}")
                if PREFIX in matched or RUN_ID in matched:
                    raise ReconciliationError(f"{phase} found a target process on {node}")

    peers = snapshot.get("peers")
    if not isinstance(peers, list):
        raise ReconciliationError("active peer inventory is invalid")
    for peer_value in peers:
        peer = _mapping(peer_value, "active peer")
        summary = _mapping(peer.get("summary"), "active peer summary")
        if summary.get("prefix") == PREFIX or summary.get("run_id") == RUN_ID:
            raise ReconciliationError("target remains in the active peer inventory")
    for label in ("queue", "v10k_queue"):
        lines = snapshot.get(label)
        if not isinstance(lines, list) or any(not isinstance(line, str) for line in lines):
            raise ReconciliationError(f"{label} is invalid")
        if any(PREFIX in line or RUN_ID in line for line in lines):
            raise ReconciliationError(f"target remains in {label}")


def _validate_claim_audit(
    snapshot: Mapping[str, Any], intent_file_sha256: str
) -> Mapping[str, Any]:
    audit = _mapping(snapshot.get("claim_only_transition_audit"), "global transition-claim audit")
    if audit.get("unresolved") != []:
        raise ReconciliationError("global transition-claim audit is unresolved")
    if snapshot.get("claim_only_transition_audit_sha256") != canonical_digest(audit):
        raise ReconciliationError("global transition-claim audit digest differs")
    records = audit.get("records")
    if not isinstance(records, list):
        raise ReconciliationError("global transition-claim records are invalid")
    matching = [
        item for item in records if isinstance(item, Mapping) and item.get("prefix") == PREFIX
    ]
    if len(matching) != 1:
        raise ReconciliationError("target has no unique transition-claim record")
    record = matching[0]
    if not (
        record.get("run_id") == RUN_ID
        and record.get("transition_id") == TRANSITION_ID
        and record.get("intent_sha256") == intent_file_sha256
        and record.get("claim_sha256") == TRANSITION_CLAIM_SHA256
        and record.get("exit_exists") is True
    ):
        raise ReconciliationError("target transition-claim identity differs")
    return record


def _validate_run_identity(record: Mapping[str, Any]) -> dict[str, Any]:
    intent = _json_payload(record, "intent")
    receipt = _json_payload(record, "receipt")
    runner = _json_payload(record, "runner")
    json_file_expectations = {
        "intent": (INTENT_SHA256, INTENT_SIZE),
        "receipt": (RECEIPT_SHA256, RECEIPT_SIZE),
        "runner": (RUNNER_RECORD_SHA256, RUNNER_RECORD_SIZE),
    }
    for label, (expected_sha256, expected_size) in json_file_expectations.items():
        info = _mapping(_mapping(record.get(label), label).get("file"), f"{label} file")
        if info.get("sha256") != expected_sha256 or info.get("size") != expected_size:
            raise ReconciliationError(f"{label} byte identity differs")
    if not (
        intent.get("state") == "LAUNCH_INTENT"
        and intent.get("prefix") == PREFIX
        and intent.get("run_id") == RUN_ID
        and intent.get("node") == NODE
        and intent.get("cpu_set") == list(CPU_SET)
        and _float_pair(intent.get("interval")) == tuple(map(float, INTERVAL))
        and intent.get("batch_id") == BATCH_ID
        and intent.get("approved_batch_sha256") == APPROVED_BATCH_SHA256
        and intent.get("transition_id") == TRANSITION_ID
        and intent.get("transition_generation") == TRANSITION_GENERATION
        and intent.get("transition_evidence_sha256") == TRANSITION_EVIDENCE_SHA256
        and intent.get("transition_claim_payload_sha256") == TRANSITION_CLAIM_SHA256
        and intent.get("execution_policy") == "bounded_parallel_v3_one_v10k_per_node"
        and intent.get("execution_protocol") == "parallel_v3"
        and intent.get("resource_lock_protocol") == "one_v10k_per_node_plus_12_cpu_locks_v1"
        and intent.get("automatic_retry_forbidden") is True
        and intent.get("maximum_concurrent_executions") == 3
        and intent.get("runner_sha256") == RUNNER_SHA256
        and intent.get("solver_sha256") == SOLVER_SHA256
        and intent.get("bundle_manifest_sha256") == BUNDLE_MANIFEST_SHA256
        and intent.get("launch_script_sha256") == LAUNCH_SCRIPT_SHA256
        and intent.get("selection_policy") == SELECTION_POLICY
        and intent.get("recovery_of_prefix") == ""
        and intent.get("recovery_of_run_id") == ""
    ):
        raise ReconciliationError("launch intent identity differs")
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
    expected_interval = tuple(map(float, INTERVAL))
    for label, payload in (("receipt", receipt), ("runner", runner)):
        if not (
            payload.get("state") == "TRANSITION_CLAIMED"
            and payload.get("prefix") == PREFIX
            and payload.get("run_id") == RUN_ID
            and payload.get("node") == NODE
            and payload.get("cpu_set") == list(CPU_SET)
            and _float_pair(payload.get("interval")) == expected_interval
            and all(payload.get(key) == intent.get(key) for key in transition_keys)
        ):
            raise ReconciliationError(f"{label} transition identity differs")
    if not (
        receipt.get("runner_sha256") == RUNNER_SHA256
        and receipt.get("dependency_sha256") == EXPECTED_DEPENDENCY_SHA256
    ):
        raise ReconciliationError("receipt implementation identity differs")
    intent_info = _mapping(_mapping(record["intent"], "intent").get("file"), "intent file")
    return {
        "intent_sha256": _hash(intent_info.get("sha256"), "intent SHA256"),
        "transition_generation": intent.get("transition_generation"),
        "transition_claim_path": intent.get("transition_claim_path"),
        "runner_sha256": intent.get("runner_sha256"),
        "solver_sha256": intent.get("solver_sha256"),
        "bundle_manifest_sha256": intent.get("bundle_manifest_sha256"),
        "launch_script_sha256": intent.get("launch_script_sha256"),
        "intent_file_sha256": INTENT_SHA256,
        "receipt_file_sha256": RECEIPT_SHA256,
        "runner_record_file_sha256": RUNNER_RECORD_SHA256,
        "dependency_sha256": dict(EXPECTED_DEPENDENCY_SHA256),
    }


def validate_observation(
    snapshot: Mapping[str, Any],
    evidence: Mapping[str, Any],
    lock_observation: Mapping[str, Any],
) -> dict[str, Any]:
    collector = _mapping(evidence.get("collector"), "collector evidence")
    snapshot_sha256 = canonical_digest(snapshot)
    if collector.get("snapshot_sha256") != snapshot_sha256:
        raise ReconciliationError("collector snapshot digest differs")
    runs = _mapping(evidence.get("runs"), "run evidence")
    run = _mapping(runs.get(PREFIX), "target run evidence")
    if not (
        run.get("state") == "terminal_failure"
        and run.get("unknown_active") is False
        and run.get("run_id") == RUN_ID
        and _float_pair(run.get("interval")) == tuple(map(float, INTERVAL))
        and run.get("terminal_record_sha256") == TERMINAL_RECORD_SHA256
        and run.get("remote_process_absence_verified") is True
    ):
        raise ReconciliationError("target is not the exact terminal failure")
    remote = _mapping(run.get("remote_observation"), "target remote observation")
    snapshot_records = _mapping(snapshot.get("records"), "snapshot records")
    snapshot_record = _mapping(snapshot_records.get(PREFIX), "snapshot target record")
    if canonical_digest(remote) != canonical_digest(snapshot_record):
        raise ReconciliationError("evidence target record differs from its snapshot")
    if not (
        remote.get("prefix") == PREFIX
        and remote.get("run_id") == RUN_ID
        and remote.get("active_identity") is None
        and remote.get("process_absence_verified") is True
    ):
        raise ReconciliationError("target remote identity or liveness differs")

    implementation = _validate_run_identity(remote)
    exit_payload = _json_payload(remote, "exit")
    exit_info = _mapping(_mapping(remote["exit"], "exit").get("file"), "exit file")
    if not (
        exit_info.get("sha256") == TERMINAL_RECORD_SHA256
        and exit_info.get("size") == TERMINAL_RECORD_SIZE
        and exit_payload.get("status") == "terminated"
        and exit_payload.get("exit_code") == 90
        and exit_payload.get("solver_returncode") == -15
        and exit_payload.get("finished_at") == FINISHED_AT
        and exit_payload.get("reason") == TERMINATION_REASON
    ):
        raise ReconciliationError("terminal exit record differs")
    _require_absent_json(remote, "published")
    _require_absent_json(remote, "complete")
    files = _mapping(remote.get("remote_files"), "canonical remote files")
    for label in ("json", "npz", "time"):
        _require_absent_file(files.get(label), f"canonical {label}")
    components = _mapping(remote.get("log_components"), "log components")
    solver_stderr = _mapping(components.get("solver_stderr"), "solver stderr")
    supervisor_stderr = _mapping(components.get("supervisor_stderr"), "supervisor stderr")
    if not (
        solver_stderr.get("exists") is True
        and solver_stderr.get("is_file") is True
        and solver_stderr.get("is_symlink") is False
        and solver_stderr.get("size") == SOLVER_STDERR_SIZE
        and solver_stderr.get("sha256") == SOLVER_STDERR_SHA256
        and supervisor_stderr.get("exists") is True
        and supervisor_stderr.get("is_file") is True
        and supervisor_stderr.get("is_symlink") is False
        and supervisor_stderr.get("size") == 0
        and supervisor_stderr.get("sha256") == EMPTY_SHA256
    ):
        raise ReconciliationError("terminal stderr evidence differs")

    _validate_process_absence(snapshot)
    claim_record = _validate_claim_audit(snapshot, implementation["intent_sha256"])
    locks = validate_lock_observation(lock_observation)
    collected_at = snapshot.get("collected_at_utc")
    if not isinstance(collected_at, str):
        raise ReconciliationError("snapshot collection timestamp is absent")
    return {
        "collected_at_utc": collected_at,
        "snapshot_sha256": snapshot_sha256,
        "claim_audit_sha256": snapshot.get("claim_only_transition_audit_sha256"),
        "target_record_sha256": canonical_digest(remote),
        "claim_record_sha256": canonical_digest(claim_record),
        "lock_observation_sha256": canonical_digest(locks),
        "lock_observation": locks,
        "implementation_evidence": {
            "terminal_record_sha256": TERMINAL_RECORD_SHA256,
            "supervisor_stderr_sha256": EMPTY_SHA256,
            "solver_stderr_sha256": SOLVER_STDERR_SHA256,
            **implementation,
        },
    }


def probe_resource_locks(dispatcher: Any, session: Any) -> Mapping[str, Any]:
    """Bind ENOENT publication evidence to target process/lock absence."""

    dispatcher.verify_immutable_base()
    encode = lambda value: base64.b64encode(  # noqa: E731
        json.dumps(value, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    command = dispatcher._v3.python_command(  # noqa: SLF001
        REMOTE_TERMINAL_CLOSURE_AUDIT,
        encode(list(resource_lock_paths())),
        encode(list(publication_absence_paths())),
        encode([PREFIX, RUN_ID]),
    )
    result = session.node(NODE, command, timeout=120)
    if result.returncode != 0 or result.stderr:
        raise ReconciliationError("terminal-closure probe failed without a complete observation")
    try:
        payload = dispatcher._v3.json_output(  # noqa: SLF001
            result.stdout, "terminal resource-lock release probe"
        )
    except Exception as exc:
        raise ReconciliationError("resource-lock probe output is unreadable") from exc
    return validate_lock_observation(payload)


def collect_live_observation(collector: ModuleType) -> dict[str, Any]:
    """Take one complete observation through exactly one owned SSH Session."""

    phase = "setup"
    try:
        collector.verify_dependency_identities()
        base_dispatcher = collector.load_base_dispatcher()
        recovery_dispatcher = collector.load_dispatcher()
        recovery_dispatcher.verify_immutable_base()
        collector.verify_dependency_identities()

        # Only this outer context owns and closes the physical transport. The
        # frozen provider layers still execute their ordinary ``with Session()``
        # statements, but the views give them non-owning contexts for this same
        # session. A new outer Session is constructed on the next observation.
        phase = "connect"
        with base_dispatcher.Session() as owned_session:
            phase = "commands"
            session = _ContextualReadOnlySession(owned_session)
            base_view = _DispatcherSessionView(base_dispatcher, session)
            recovery_view = _DispatcherSessionView(recovery_dispatcher, session)
            base_provider = collector.BASE.LiveSnapshotProvider(
                dispatcher_loader=lambda: base_view
            )
            provider = collector.LiveSnapshotProvider(
                base_provider_factory=lambda: base_provider,
                dispatcher_loader=lambda: recovery_view,
            )
            snapshot = provider.collect()
            rows = collector.COORDINATOR.load_batch()
            evidence = collector.build_evidence(snapshot, rows, None)
            locks = probe_resource_locks(recovery_view, session)
            return validate_observation(snapshot, evidence, locks)
    except Exception as exc:
        diagnostic = classify_transient_transport_exception(
            exc,
            during_connect=phase == "connect",
        )
        if diagnostic is not None:
            raise TransientObservationTransportError(diagnostic) from None
        if isinstance(exc, TransientObservationTransportError):
            raise ReconciliationError(
                "observation produced an invalid transport diagnostic"
            ) from None
        raise


def collect_two_observations(
    observation_factory: Callable[[], Mapping[str, Any]],
) -> tuple[tuple[dict[str, Any], dict[str, Any]], tuple[str, ...]]:
    accepted: list[dict[str, Any]] = []
    discarded_transport_failures: list[str] = []
    for _attempt in range(MAX_OBSERVATION_ATTEMPTS):
        try:
            observation = dict(observation_factory())
        except Exception as exc:
            diagnostic = classify_transient_transport_exception(exc)
            if diagnostic is None:
                if isinstance(exc, TransientObservationTransportError):
                    raise ReconciliationError(
                        "observation produced an invalid transport diagnostic"
                    ) from None
                raise
            discarded_transport_failures.append(diagnostic)
            continue
        accepted.append(observation)
        if len(accepted) == 2:
            break
    if len(accepted) != 2:
        diagnostics = ",".join(discarded_transport_failures)
        raise ReconciliationError(
            "two complete observations were not obtained within "
            f"{MAX_OBSERVATION_ATTEMPTS} whole-observation attempts; "
            f"discarded_transport_failure_count={len(discarded_transport_failures)}; "
            f"diagnostics={diagnostics}"
        )
    first, second = accepted
    stable_fields = (
        "target_record_sha256",
        "claim_record_sha256",
        "lock_observation_sha256",
        "implementation_evidence",
    )
    for field in stable_fields:
        if first.get(field) != second.get(field):
            raise ReconciliationError(
                f"terminal reconciliation changed across independent samples: {field}"
            )
    if first.get("snapshot_sha256") == second.get("snapshot_sha256"):
        raise ReconciliationError("independent snapshot identity unexpectedly repeated")
    return (first, second), tuple(discarded_transport_failures)


def build_ledger(
    observations: Sequence[Mapping[str, Any]],
    *,
    discarded_transport_failures: Sequence[str] = (),
    created_at: datetime | None = None,
    script_path: Path | None = None,
) -> dict[str, Any]:
    if len(observations) != 2:
        raise ReconciliationError("exactly two independent observations are required")
    first, second = (dict(value) for value in observations)
    diagnostics = tuple(discarded_transport_failures)
    if len(diagnostics) > MAX_OBSERVATION_ATTEMPTS - 2:
        raise ReconciliationError("too many discarded transport-only observations")
    if any(
        not isinstance(value, str)
        or SAFE_TRANSPORT_DIAGNOSTIC_PATTERN.fullmatch(value) is None
        for value in diagnostics
    ):
        raise ReconciliationError("discarded transport diagnostic is outside safe vocabulary")
    for field in (
        "target_record_sha256",
        "claim_record_sha256",
        "lock_observation_sha256",
        "implementation_evidence",
    ):
        if first.get(field) != second.get(field):
            raise ReconciliationError(f"independent observations differ: {field}")
    implementation_path = (script_path or Path(__file__)).resolve(strict=True)
    generated = (created_at or datetime.now(UTC)).astimezone(UTC)
    ledger: dict[str, Any] = {
        "schema": SCHEMA,
        "created_at_utc": utc_text(generated),
        "canonical_local_root": str(LOCAL_ROOT.resolve(strict=True)),
        "remote_root": REMOTE_ROOT,
        "reconciliation_conclusion": ("terminal_scheduler_conflict_no_scientific_publication"),
        "failure_cause_classification": ("shared_cluster_scheduler_conflict_not_numerical_failure"),
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "replacement_requires_fresh_prefix": True,
        "scientific_run_started": True,
        "scientific_result_published": False,
        "scientific_dependency_eligible": False,
        "can_satisfy_scientific_dependencies": False,
        "remote_persistent_mutation_performed": False,
        "scientific_process_control_performed": False,
        "existing_lock_nonblocking_probe_performed": True,
        "transport_diagnostics": {
            "whole_observation_attempt_limit": MAX_OBSERVATION_ATTEMPTS,
            "whole_observation_attempt_count": 2 + len(diagnostics),
            "accepted_complete_observation_count": 2,
            "discarded_incomplete_observation_count": len(diagnostics),
            "discarded_incomplete_observations": list(diagnostics),
            "command_level_retry_performed": False,
            "incomplete_observation_used_as_evidence": False,
        },
        "identity": {
            "batch_id": BATCH_ID,
            "prefix": PREFIX,
            "interval": list(INTERVAL),
            "run_id": RUN_ID,
            "node": NODE,
            "cpu_set": list(CPU_SET),
            "transition_id": TRANSITION_ID,
            "transition_generation": TRANSITION_GENERATION,
            "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
            "transition_claim_sha256": TRANSITION_CLAIM_SHA256,
            "runner_sha256": RUNNER_SHA256,
            "solver_sha256": SOLVER_SHA256,
            "bundle_manifest_sha256": BUNDLE_MANIFEST_SHA256,
            "launch_script_sha256": LAUNCH_SCRIPT_SHA256,
            "intent_file_sha256": INTENT_SHA256,
            "receipt_file_sha256": RECEIPT_SHA256,
            "runner_record_file_sha256": RUNNER_RECORD_SHA256,
            "dependency_sha256": dict(EXPECTED_DEPENDENCY_SHA256),
        },
        "terminal_failure_evidence": {
            "status": "terminated",
            "supervisor_exit_code": 90,
            "solver_returncode": -15,
            "finished_at_utc": FINISHED_AT,
            "reason": TERMINATION_REASON,
            "terminal_record_sha256": TERMINAL_RECORD_SHA256,
            "supervisor_stderr_sha256": EMPTY_SHA256,
            "solver_stderr_size": SOLVER_STDERR_SIZE,
            "solver_stderr_sha256": SOLVER_STDERR_SHA256,
        },
        "publication_absence_evidence": {
            "published_json_absent_enoent": True,
            "complete_json_absent_enoent": True,
            "canonical_json_absent_enoent": True,
            "canonical_npz_absent_enoent": True,
            "canonical_time_absent_enoent": True,
            "independent_enoent_probe_count": 2,
        },
        "process_and_lock_absence_evidence": {
            "independent_snapshot_count": 2,
            "independent_transport_session_count": 2,
            "one_transport_session_per_observation": True,
            "base_claim_and_lock_probes_share_observation_session": True,
            "all_seven_nodes_sampled_twice_per_snapshot": True,
            "target_process_absent_in_both_snapshots": True,
            "target_absent_from_peer_and_queue_inventories": True,
            "target_process_absent_before_and_after_each_lock_probe": True,
            "all_thirteen_target_locks_released_in_both_probes": True,
            "all_thirteen_target_locks_observed_as_one_held_set": True,
            "lock_probe_mode": ("existing_regular_files_nonblocking_flock_no_create_no_write"),
        },
        "observations": [first, second],
        "implementation_identity": {
            "script_path": str(implementation_path),
            "script_sha256": sha256_file(implementation_path),
            "collector_path": str(COLLECTOR_PATH.resolve(strict=True)),
            "collector_sha256": COLLECTOR_SHA256,
        },
    }
    ledger["ledger_payload_sha256"] = canonical_digest(ledger)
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
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    try:
        descriptor = os.open(target, flags, 0o440)
    except FileExistsError as exc:
        raise ReconciliationError(f"ledger output already exists: {target}") from exc
    except OSError as exc:
        raise ReconciliationError(f"ledger output could not be created: {target}") from exc
    try:
        created = os.fstat(descriptor)
        offset = 0
        while offset < len(payload):
            written = os.write(descriptor, payload[offset:])
            if written <= 0:
                raise OSError("zero-length ledger write")
            offset += written
        os.fsync(descriptor)
        os.close(descriptor)
    except BaseException as exc:
        try:
            os.close(descriptor)
        except OSError:
            pass
        raise UnknownLocalWriteError(target, exc) from exc
    try:
        os.chmod(target, 0o440)
        path_info = os.lstat(target)
        if (
            (path_info.st_dev, path_info.st_ino) != (created.st_dev, created.st_ino)
            or not target.is_file()
            or target.is_symlink()
        ):
            raise OSError("ledger inode or regular-file identity changed")
        read_flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        if hasattr(os, "O_NOFOLLOW"):
            read_flags |= os.O_NOFOLLOW
        reader = os.open(target, read_flags)
        try:
            opened = os.fstat(reader)
            if (opened.st_dev, opened.st_ino) != (created.st_dev, created.st_ino):
                raise OSError("ledger inode changed during verification")
            chunks: list[bytes] = []
            while True:
                chunk = os.read(reader, 1024 * 1024)
                if not chunk:
                    break
                chunks.append(chunk)
        finally:
            os.close(reader)
        observed = b"".join(chunks)
        if observed != payload:
            raise OSError("ledger bytes differ after durable write")
    except BaseException as exc:
        raise UnknownLocalWriteError(target, exc) from exc
    return target, hashlib.sha256(observed).hexdigest()


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    observation_factory: Callable[[], Mapping[str, Any]] | None = None,
) -> int:
    verified_write_summary: dict[str, Any] | None = None
    try:
        args = parse_args(argv)
        if args.write != (args.output is not None):
            raise ReconciliationError("--write and --output must be supplied together")
        verify_canonical_repo()
        collector: ModuleType | None = None
        if observation_factory is None:
            collector = load_collector()
            factory = lambda: collect_live_observation(collector)  # noqa: E731
        else:
            factory = observation_factory
        observations, discarded_transport_failures = collect_two_observations(factory)
        ledger = build_ledger(
            observations,
            discarded_transport_failures=discarded_transport_failures,
        )
        summary = {
            "event": "stage1_v10k_terminal_failure_reconciled",
            "read_only": not args.write,
            "write_performed": False,
            "launch_performed": False,
            "prefix": PREFIX,
            "run_id": RUN_ID,
            "reconciliation_conclusion": ledger["reconciliation_conclusion"],
            "scientific_result_published": False,
            "scientific_dependency_eligible": False,
            "original_prefix_reusable": False,
            "discarded_transport_failure_count": len(discarded_transport_failures),
            "ledger_payload_sha256": ledger["ledger_payload_sha256"],
            "snapshot_sha256": [observation["snapshot_sha256"] for observation in observations],
        }
        if not args.write:
            print(json.dumps(summary, sort_keys=True), flush=True)
            return 0
        assert args.output is not None
        target, file_sha256 = write_o_excl_json(args.output, ledger)
        summary.update(
            {
                "read_only": False,
                "write_performed": True,
                "output": str(target),
                "file_sha256": file_sha256,
            }
        )
        verified_write_summary = dict(summary)
        print(json.dumps(summary, sort_keys=True), flush=True)
        return 0
    except UnknownLocalWriteError as exc:
        print(
            json.dumps(
                {
                    "event": ("stage1_v10k_terminal_failure_reconciliation_unknown_local_write"),
                    "error": str(exc),
                    "output": str(exc.path),
                    "write_attempted": True,
                    "write_performed": "UNKNOWN_OR_PARTIAL",
                    "automatic_retry_forbidden": True,
                    "launch_performed": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 3
    except Exception as exc:
        if verified_write_summary is not None:
            try:
                print(
                    json.dumps(
                        {
                            **verified_write_summary,
                            "event": (
                                "stage1_v10k_terminal_failure_reconciliation_"
                                "written_but_output_failed"
                            ),
                            "error": f"{type(exc).__name__}: {exc}",
                            "write_attempted": True,
                            "write_performed": True,
                            "automatic_retry_forbidden": True,
                        },
                        sort_keys=True,
                    ),
                    file=sys.stderr,
                    flush=True,
                )
            except Exception:
                pass
            return 4
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_terminal_failure_reconciliation_blocked",
                    "error": f"{type(exc).__name__}: {exc}",
                    "write_performed": False,
                    "launch_performed": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
