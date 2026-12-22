"""Fail-closed coordinator for the two-lineage Stage 1 V10k recovery graph.

The frozen v4 graph is composed in memory.  This revision adds the exact
terminal-failure replacement for logical sequence 3 and never rewrites the
base CSV, the v4 amendment, or either reconciliation ledger.  The default
command is read-only; ``--launch-next`` invokes one dispatcher once.
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import hashlib
import json
import os
import re
import stat
import subprocess
import sys
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from types import ModuleType
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts/revision"
V4_COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v4.py"
V4_COORDINATOR_SHA256 = "4502adfc8225054dd01edf3ff4433ebba6d68140d39770d1eeaf5437638ed0da"
CONTRACT_PATH = REVISION_DIR / "stage1_v10k_parallel_v5_contract.py"
CONTRACT_SHA256 = "cf7238b17eccb59bf0648d3c3540cc993077644817c675c471308f8c54037863"
V5_AMENDMENT = LOCAL_ROOT / "configs/stage1_v10k_parallel_recovery_v5_amendment_20260908.json"
V5_AMENDMENT_SHA256 = "2d296cafedced54adbf7a58d6d687d6f88ee9ff5b7e890cb6768a1cbc4bba5d6"
TERMINAL_LEDGER = (
    LOCAL_ROOT / "logs/stage1_v10k_terminal_failure_reconciliation_"
    "all4_w10_10500000_10531250_recert_r2_v1.json"
)
TERMINAL_LEDGER_SHA256 = "c76ef64131bd7b6a704962ebc5dfa141785d2cdf191783d23b5b3ea21abd7713"
TERMINAL_LEDGER_PAYLOAD_SHA256 = "8b1bdeb6b901733205bad4ed4eb08bc03b12e5a8b6390b8d720fbc7d35ced51b"
DISPATCHER = REVISION_DIR / "dispatch_stage1_v10k_parallel_v5_via_gpu2.py"
DISPATCHER_SHA256 = "08e4d6b9bc00fdff9206cab42f2248a740bbdbc23b532becd3ac6df16bdb9ee4"
BOOTSTRAP = REVISION_DIR / "stage1_v10k_parallel_v5_bootstrap.py"
BOOTSTRAP_SHA256 = "ac43579c59066ce108ad74bf88af4a39172ddfa7aea58f61737bbeb1c7ccb603"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
CONTROLLER_PYTHON_SHA256 = "f77193cf0405ab440c39324bdb2f8864596321c1df888adbbe357f3d760f4716"
INVOCATION_CLAIM_DIR = LOCAL_ROOT / "logs/stage1_v10k_launch_invocation_claims"
BOOTSTRAP_MEMORY_LOADER = (
    "import base64,hashlib,sys;"
    "p=base64.b64decode(sys.argv[1],validate=True);e=sys.argv[2];"
    "h=hashlib.sha256(p).hexdigest();"
    "(_ for _ in ()).throw(RuntimeError('bootstrap fingerprint differs')) if h!=e else None;"
    "f=sys.argv[3];sys.argv=[f,*sys.argv[4:]];"
    "g={'__name__':'__main__','__file__':f,'__stage1_bootstrap_payload_sha256__':h};"
    "exec(compile(p,f,'exec',dont_inherit=True),g)"
)

CONTROL_PROTOCOL = "parallel_v5_terminal_and_claim_recovery"
EVIDENCE_SCHEMA = "stage1_v10k_parallel_v5_evidence_v1"
COLLECTOR_SCHEMA = "stage1_v10k_parallel_v5_collector_v1"
BASE_BATCH_ID = "stage1_v10k_parallel_v3_20260901"
BATCH_ID = BASE_BATCH_ID
BATCH_CSV = LOCAL_ROOT / "configs/stage1_v10k_parallel_batch_20260901.csv"
BATCH_CSV_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
TRANSITION_STATE = "approved_once"
TRANSITION_MAX_AGE = timedelta(minutes=15)
TRANSITION_FUTURE_SKEW = timedelta(minutes=1)

FAILED_PREFIX = "all4_w10_10500000_10531250_recert_r2"
RECOVERY_PREFIX = "all4_w10_10500000_10531250_recert_r3"
FAILED_RUN_ID = "pv3_10500000_10531250_20260901T130244Z_9f946a31"
FAILED_TRANSITION_ID = "e9277bcbc64ddf82e661d58a285a5ba347b89dac125911fe7af09cc2191887b7"
FAILED_TRANSITION_EVIDENCE_SHA256 = (
    "8bd3355bb8c25ea4042c31a343cf3605092d3fe35b1108c3a73ae0aee45fc328"
)
FAILED_TRANSITION_CLAIM_SHA256 = "4c8cf966755845cbbc4079d26d4181ea38c2c1709dfdcdbe142b490d3c19b558"
FAILED_TERMINAL_RECORD_SHA256 = "67a8642f7d252486f41e0d7516272d63042b66261d351efc87340c844ae76c68"
FAILED_DISPOSITION = "terminal_scheduler_conflict_no_scientific_publication"
RECOVERY_ROLE = "parallel_v5_pilot_slot1_recovery"
RECOVERY_INTERVAL = (Decimal("1.05"), Decimal("1.053125"))
SLOT2_PREFIX = "all4_w10_07500000_07750000_recert_r3"
SLOT3_PREFIX = "all4_w10_09750000_09875000_recert_r2"
PILOT_PREFIXES = (RECOVERY_PREFIX, SLOT2_PREFIX, SLOT3_PREFIX)
PILOT_CAPACITY = 3
POST_PILOT_CAPACITY = 6
HASH_PATTERN_TEXT = r"[0-9a-f]{64}"


class CoordinationError(RuntimeError):
    """A fail-closed local validation or release decision failed."""


def require_secure_controller_runtime() -> ModuleType:
    """Require the byte-sealed isolated bootstrap before formal launch."""

    marker = sys.modules.get("stage1_v5_secure_runtime")
    if not isinstance(marker, ModuleType):
        raise CoordinationError("--launch-next requires the Stage 1 sealed bootstrap")
    executable = Path(sys.executable).resolve(strict=True)
    expected = CONTROLLER_PYTHON.resolve(strict=True)
    if os.path.normcase(str(executable)) != os.path.normcase(str(expected)):
        raise CoordinationError("controller interpreter path differs")
    if hashlib.sha256(executable.read_bytes()).hexdigest() != CONTROLLER_PYTHON_SHA256:
        raise CoordinationError("controller interpreter fingerprint differs")
    if not (
        sys.flags.isolated == 1 and sys.flags.no_site == 1 and sys.flags.dont_write_bytecode == 1
    ):
        raise CoordinationError("controller requires -I -B -S")
    if "sitecustomize" in sys.modules or "usercustomize" in sys.modules:
        raise CoordinationError("controller customization module is loaded")
    if (
        getattr(marker, "controller_python", None) != str(expected)
        or getattr(marker, "controller_python_sha256", None) != CONTROLLER_PYTHON_SHA256
        or getattr(marker, "payload_sha256", None)
        != hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    ):
        raise CoordinationError("sealed controller marker identity differs")
    if tuple(sys.path) != tuple(getattr(marker, "allowed_sys_path", ())):
        raise CoordinationError("controller import path changed after bootstrap")
    return marker


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stable_source(path: Path, expected_sha256: str) -> tuple[Path, bytes]:
    if path.is_symlink():
        raise CoordinationError(f"{path.name} must not be a symlink")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise CoordinationError(f"{path.name} path traverses a symlink")
    try:
        resolved.relative_to(REVISION_DIR.resolve(strict=True))
    except ValueError as exc:
        raise CoordinationError(f"{path.name} is outside the revision directory") from exc
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise CoordinationError(f"{path.name} is not a regular file")
        chunks: list[bytes] = []
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(descriptor)
    finally:
        os.close(descriptor)
    final = os.lstat(resolved)
    identity = (before.st_dev, before.st_ino, before.st_size)
    source = b"".join(chunks)
    if (
        (after.st_dev, after.st_ino, after.st_size) != identity
        or (final.st_dev, final.st_ino, final.st_size) != identity
        or len(source) != before.st_size
        or hashlib.sha256(source).hexdigest() != expected_sha256
    ):
        raise CoordinationError(f"{path.name} stable identity or fingerprint differs")
    return resolved, source


def _exec_verified(name: str, path: Path, expected_sha256: str) -> ModuleType:
    resolved, source = _stable_source(path, expected_sha256)
    module = ModuleType(name)
    module.__file__ = str(resolved)
    module.__package__ = ""
    sys.modules[name] = module
    try:
        exec(compile(source, str(resolved), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        if sys.modules.get(name) is module:
            del sys.modules[name]
        raise
    return module


CONTRACT = _exec_verified(
    "stage1_v10k_parallel_v5_contract_for_coordinator", CONTRACT_PATH, CONTRACT_SHA256
)
V4 = _exec_verified(
    "stage1_v10k_parallel_coordinator_v4_for_v5",
    V4_COORDINATOR_PATH,
    V4_COORDINATOR_SHA256,
)
BatchRow = V4.BatchRow
HASH_PATTERN = V4.HASH_PATTERN
ACTIVE_STATES = V4.ACTIVE_STATES
CPU_NODES = V4.CPU_NODES
PREFIX_PATTERN = V4.PREFIX_PATTERN
LEGACY_PREFIX = V4.LEGACY_PREFIX
LEGACY_RUN_ID = V4.LEGACY_RUN_ID
_terminal_success_complete = V4._terminal_success_complete


@dataclass(frozen=True)
class BatchState:
    evidence: Mapping[str, Any]
    runs: Mapping[str, Mapping[str, Any]]
    legacy_terminal: bool
    legacy_coexistence_verified: bool
    legacy_ready: bool
    legacy_state: str
    active_count: int
    capacity: int
    pilot_released: bool
    pilot_failure_present: bool
    control_evidence_verified: bool
    control_evidence_state: str


@dataclass(frozen=True)
class Plan:
    selected: BatchRow | None
    eligible: tuple[BatchRow, ...]
    blocked: tuple[dict[str, Any], ...]
    state: BatchState


def verify_canonical_repo(root: Path = LOCAL_ROOT) -> None:
    V4.verify_canonical_repo(root)


def _canonical_json_bytes(value: object) -> bytes:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise CoordinationError("object is not canonical-JSON serializable") from exc


def _load_fixed_json(path: Path, sha256: str, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise CoordinationError(f"{label} must be a regular non-symlink file")
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(LOCAL_ROOT.resolve(strict=True))
    except ValueError as exc:
        raise CoordinationError(f"{label} is outside the canonical repo") from exc
    before = resolved.read_bytes()
    if hashlib.sha256(before).hexdigest() != sha256:
        raise CoordinationError(f"{label} fingerprint differs")
    try:
        value = json.loads(before)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CoordinationError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict) or resolved.read_bytes() != before:
        raise CoordinationError(f"{label} is invalid or changed while read")
    return value


def _validate_terminal_ledger() -> dict[str, Any]:
    ledger = _load_fixed_json(TERMINAL_LEDGER, TERMINAL_LEDGER_SHA256, "terminal ledger")
    payload = dict(ledger)
    declared = payload.pop("ledger_payload_sha256", None)
    recomputed = hashlib.sha256(_canonical_json_bytes(payload)).hexdigest()
    identity = ledger.get("identity")
    terminal = ledger.get("terminal_failure_evidence")
    publication = ledger.get("publication_absence_evidence")
    process = ledger.get("process_and_lock_absence_evidence")
    if declared != TERMINAL_LEDGER_PAYLOAD_SHA256 or recomputed != declared:
        raise CoordinationError("terminal ledger payload fingerprint differs")
    if not isinstance(identity, dict) or not isinstance(terminal, dict):
        raise CoordinationError("terminal ledger identity is incomplete")
    expected_identity = {
        "batch_id": BASE_BATCH_ID,
        "prefix": FAILED_PREFIX,
        "interval": ["1.05", "1.053125"],
        "run_id": FAILED_RUN_ID,
        "node": "node001",
        "cpu_set": [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13],
        "transition_id": FAILED_TRANSITION_ID,
        "transition_evidence_sha256": FAILED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": FAILED_TRANSITION_CLAIM_SHA256,
    }
    if any(identity.get(key) != value for key, value in expected_identity.items()):
        raise CoordinationError("terminal ledger exact identity differs")
    if not (
        ledger.get("schema") == "stage1_v10k_terminal_failure_reconciliation_v1"
        and ledger.get("reconciliation_conclusion") == FAILED_DISPOSITION
        and ledger.get("scientific_run_started") is True
        and ledger.get("scientific_result_published") is False
        and ledger.get("original_prefix_reusable") is False
        and ledger.get("replacement_requires_fresh_prefix") is True
        and ledger.get("scientific_dependency_eligible") is False
        and ledger.get("automatic_retry_forbidden") is True
        and terminal.get("status") == "terminated"
        and terminal.get("supervisor_exit_code") == 90
        and terminal.get("solver_returncode") == -15
        and terminal.get("terminal_record_sha256") == FAILED_TERMINAL_RECORD_SHA256
        and isinstance(publication, dict)
        and publication.get("canonical_json_absent_enoent") is True
        and publication.get("canonical_npz_absent_enoent") is True
        and publication.get("canonical_time_absent_enoent") is True
        and publication.get("complete_json_absent_enoent") is True
        and publication.get("published_json_absent_enoent") is True
        and publication.get("independent_enoent_probe_count") == 2
        and isinstance(process, dict)
        and process.get("all_seven_nodes_sampled_twice_per_snapshot") is True
        and process.get("all_thirteen_target_locks_observed_as_one_held_set") is True
        and process.get("all_thirteen_target_locks_released_in_both_probes") is True
        and process.get("base_claim_and_lock_probes_share_observation_session") is True
        and process.get("independent_snapshot_count") == 2
        and process.get("independent_transport_session_count") == 2
        and process.get("one_transport_session_per_observation") is True
        and process.get("target_absent_from_peer_and_queue_inventories") is True
        and process.get("target_process_absent_before_and_after_each_lock_probe") is True
        and process.get("target_process_absent_in_both_snapshots") is True
    ):
        raise CoordinationError("terminal ledger conclusion or absence evidence differs")
    return ledger


def _validate_amendment() -> dict[str, Any]:
    value = _load_fixed_json(V5_AMENDMENT, V5_AMENDMENT_SHA256, "v5 amendment")
    base = value.get("base_control")
    terminal = value.get("terminal_reconciliation")
    replacements = value.get("logical_replacements")
    expected_pins = {
        "base_batch_sha256": BATCH_CSV_SHA256,
        "v4_amendment_sha256": V4.RECOVERY_AMENDMENT_SHA256,
        "v4_coordinator_sha256": V4_COORDINATOR_SHA256,
        "v4_collector_sha256": "b92a294a644603f4011a0a988a90986b314ef6d4402b60984f7b970d5fdc3e9b",
        "v4_dispatcher_sha256": V4.DISPATCHER_SHA256,
        "mutated": False,
    }
    if not isinstance(base, dict) or any(base.get(k) != v for k, v in expected_pins.items()):
        raise CoordinationError("v5 amendment base-control identity differs")
    if not isinstance(terminal, dict) or not (
        terminal.get("sha256") == TERMINAL_LEDGER_SHA256
        and terminal.get("ledger_payload_sha256") == TERMINAL_LEDGER_PAYLOAD_SHA256
        and terminal.get("conclusion") == FAILED_DISPOSITION
        and terminal.get("scientific_run_started") is True
        and terminal.get("scientific_result_published") is False
        and terminal.get("scientific_dependency_eligible") is False
        and terminal.get("original_prefix_reusable") is False
        and terminal.get("replacement_requires_fresh_prefix") is True
    ):
        raise CoordinationError("v5 amendment terminal binding differs")
    if not isinstance(replacements, list) or len(replacements) != 1:
        raise CoordinationError("v5 amendment replacement count differs")
    replacement = replacements[0]
    if not isinstance(replacement, dict) or not (
        replacement.get("logical_sequence") == 3
        and replacement.get("base_prefix") == FAILED_PREFIX
        and replacement.get("effective_prefix") == RECOVERY_PREFIX
        and replacement.get("prefix_revision") == 3
        and replacement.get("effective_execution_role") == RECOVERY_ROLE
        and replacement.get("interval") == ["1.05", "1.053125"]
        and replacement.get("supersedes") == expected_transition_supersedes(include_amendment=False)
    ):
        raise CoordinationError("v5 amendment replacement identity differs")
    expected_rebindings = [
        {
            "logical_sequence": 4,
            "base_value": f"{FAILED_PREFIX}:child_pass_and_boundary_review",
            "effective_value": f"{RECOVERY_PREFIX}:child_pass_and_boundary_review",
        },
        {
            "logical_sequence": 5,
            "base_value": (
                f"active_legacy_terminal_evidence|{FAILED_PREFIX}:first_heartbeat_verified"
            ),
            "effective_value": (
                f"active_legacy_terminal_evidence|{RECOVERY_PREFIX}:first_heartbeat_verified"
            ),
        },
        {
            "logical_sequence": 6,
            "base_value": f"{V4.CONSUMED_PREFIX}:child_pass_and_boundary_review",
            "effective_value": f"{V4.RECOVERY_PREFIX}:child_pass_and_boundary_review",
        },
        {
            "logical_sequence": 7,
            "base_value": (
                f"active_legacy_terminal_evidence|{V4.CONSUMED_PREFIX}:first_heartbeat_verified"
            ),
            "effective_value": (
                f"active_legacy_terminal_evidence|{V4.RECOVERY_PREFIX}:first_heartbeat_verified"
            ),
        },
    ]
    resource = value.get("resource_contract")
    if not (
        value.get("schema") == "stage1_v10k_parallel_recovery_v5_amendment_v1"
        and value.get("immutable") is True
        and value.get("dependency_rebindings") == expected_rebindings
        and value.get("effective_pilot_prefixes") == list(PILOT_PREFIXES)
        and value.get("post_pilot_release_requires_all_three_terminal_success_and_boundary_review")
        is True
        and value.get("pilot_maximum_concurrent_v10k") == PILOT_CAPACITY
        and value.get("post_pilot_maximum_concurrent_v10k") == POST_PILOT_CAPACITY
        and value.get("distinct_node_per_active_v10k") is True
        and value.get("permanently_barred_prefixes") == [FAILED_PREFIX, V4.CONSUMED_PREFIX]
        and value.get("scientific_contract_unchanged") is True
        and value.get("submission_evidence_status") == "provisional_excluded"
        and resource
        == {
            "cpu_count": 12,
            "memory_gib": 64,
            "walltime_seconds": 86400,
            "watchdog_seconds": 82800,
            "heartbeat_seconds": 300,
            "tol": "1e-9",
            "residual_gate": "1e-7",
            "force_allowed": False,
        }
    ):
        raise CoordinationError("v5 amendment scheduling or resource contract differs")
    return value


def load_batch(
    path: Path = BATCH_CSV,
    *,
    amendment_path: Path = V5_AMENDMENT,
    terminal_ledger_path: Path = TERMINAL_LEDGER,
) -> tuple[BatchRow, ...]:
    if amendment_path.resolve(strict=False) != V5_AMENDMENT.resolve(strict=False):
        raise CoordinationError("only the pinned v5 amendment is accepted")
    if terminal_ledger_path.resolve(strict=False) != TERMINAL_LEDGER.resolve(strict=False):
        raise CoordinationError("only the pinned terminal ledger is accepted")
    if path.resolve(strict=False) != BATCH_CSV.resolve(strict=False):
        raise CoordinationError("only the frozen base batch is accepted")
    _validate_terminal_ledger()
    _validate_amendment()
    rows = list(V4.load_batch())
    rows[2] = replace(rows[2], prefix=RECOVERY_PREFIX, execution_role=RECOVERY_ROLE)
    rows[3] = replace(rows[3], depends_on=f"{RECOVERY_PREFIX}:child_pass_and_boundary_review")
    rows[4] = replace(
        rows[4],
        depends_on=f"active_legacy_terminal_evidence|{RECOVERY_PREFIX}:first_heartbeat_verified",
    )
    effective = tuple(rows)
    validate_batch(effective)
    return effective


def validate_batch(rows: Sequence[BatchRow]) -> None:
    if len(rows) != 20 or [row.sequence for row in rows] != list(range(1, 21)):
        raise CoordinationError("effective v5 batch must contain exact sequences 1..20")
    if not (
        rows[2].prefix == RECOVERY_PREFIX
        and rows[2].execution_role == RECOVERY_ROLE
        and (rows[2].lower, rows[2].upper) == RECOVERY_INTERVAL
        and rows[3].depends_on == f"{RECOVERY_PREFIX}:child_pass_and_boundary_review"
        and rows[4].prefix == SLOT2_PREFIX
        and rows[4].depends_on
        == f"active_legacy_terminal_evidence|{RECOVERY_PREFIX}:first_heartbeat_verified"
        and rows[5].depends_on == f"{SLOT2_PREFIX}:child_pass_and_boundary_review"
        and rows[6].depends_on
        == f"active_legacy_terminal_evidence|{SLOT2_PREFIX}:first_heartbeat_verified"
    ):
        raise CoordinationError("effective v5 recovery graph differs")
    base = list(rows)
    base[2] = replace(base[2], prefix=FAILED_PREFIX, execution_role="parallel_v3_pilot_slot1")
    base[3] = replace(base[3], depends_on=f"{FAILED_PREFIX}:child_pass_and_boundary_review")
    base[4] = replace(
        base[4],
        depends_on=f"active_legacy_terminal_evidence|{FAILED_PREFIX}:first_heartbeat_verified",
    )
    V4.validate_batch(tuple(base))
    if tuple(row.prefix for row in rows if row.prefix in PILOT_PREFIXES) != PILOT_PREFIXES:
        raise CoordinationError("effective pilot order differs")
    if any(
        row.cpu_count != 12 or row.tol != Decimal("1e-9") or row.residual_gate != Decimal("1e-7")
        for row in rows
    ):
        raise CoordinationError("scientific contract differs")


def expected_terminal_failure_closure() -> dict[str, Any]:
    return {
        "state": "terminal_failure_reconciled",
        "unknown_active": False,
        "prefix": FAILED_PREFIX,
        "interval": ["1.05", "1.053125"],
        "run_id": FAILED_RUN_ID,
        "transition_id": FAILED_TRANSITION_ID,
        "transition_evidence_sha256": FAILED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": FAILED_TRANSITION_CLAIM_SHA256,
        "terminal_record_sha256": FAILED_TERMINAL_RECORD_SHA256,
        "disposition": FAILED_DISPOSITION,
        "scientific_run_started": True,
        "scientific_result_published": False,
        "scientific_dependency_eligible": False,
        "prefix_reusable": False,
        "automatic_retry_forbidden": True,
        "replacement_requires_fresh_prefix": True,
        "reconciliation_ledger_path": str(TERMINAL_LEDGER.resolve(strict=True)),
        "reconciliation_ledger_sha256": TERMINAL_LEDGER_SHA256,
        "reconciliation_ledger_payload_sha256": TERMINAL_LEDGER_PAYLOAD_SHA256,
    }


def expected_transition_supersedes(*, include_amendment: bool = True) -> dict[str, Any]:
    value = CONTRACT.expected_terminal_supersedes()
    if not include_amendment:
        value.pop("reconciliation_ledger_sha256")
        value.pop("recovery_amendment_sha256")
    return value


def expected_claim_only_supersedes() -> dict[str, Any]:
    return CONTRACT.expected_claim_supersedes()


def expected_fresh_child_lineage(row: BatchRow) -> dict[str, Any]:
    try:
        return CONTRACT.expected_fresh_child_lineage(row)
    except CONTRACT.ContractError as exc:
        raise CoordinationError(str(exc)) from exc


def expected_lineage_for(row: BatchRow) -> dict[str, Any]:
    try:
        return CONTRACT.expected_lineage_for(row)
    except CONTRACT.ContractError as exc:
        raise CoordinationError(str(exc)) from exc


def _terminal_run_record_valid(record: object) -> bool:
    if not isinstance(record, Mapping):
        return False
    remote = record.get("remote_observation")
    if not isinstance(remote, Mapping):
        return False
    exit_record = remote.get("exit")
    exit_file = exit_record.get("file") if isinstance(exit_record, Mapping) else None
    exit_value = exit_record.get("value") if isinstance(exit_record, Mapping) else None
    intent_record = remote.get("intent")
    intent_value = intent_record.get("value") if isinstance(intent_record, Mapping) else None
    receipt_record = remote.get("receipt")
    receipt_value = receipt_record.get("value") if isinstance(receipt_record, Mapping) else None
    expected_cpus = [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13]
    return bool(
        record.get("state") == "terminal_failure"
        and record.get("unknown_active") is False
        and record.get("interval") == ["1.05", "1.053125"]
        and record.get("run_id") == FAILED_RUN_ID
        and record.get("terminal_record_sha256") == FAILED_TERMINAL_RECORD_SHA256
        and record.get("remote_process_absence_verified") is True
        and remote.get("prefix") == FAILED_PREFIX
        and remote.get("run_id") == FAILED_RUN_ID
        and remote.get("process_absence_verified") is True
        and isinstance(intent_value, Mapping)
        and intent_value.get("transition_id") == FAILED_TRANSITION_ID
        and intent_value.get("transition_evidence_sha256") == FAILED_TRANSITION_EVIDENCE_SHA256
        and intent_value.get("node") == "node001"
        and intent_value.get("cpu_set") == expected_cpus
        and isinstance(receipt_value, Mapping)
        and receipt_value.get("transition_id") == FAILED_TRANSITION_ID
        and receipt_value.get("transition_evidence_sha256") == FAILED_TRANSITION_EVIDENCE_SHA256
        and receipt_value.get("node") == "node001"
        and receipt_value.get("cpu_set") == expected_cpus
        and isinstance(exit_file, Mapping)
        and exit_file.get("sha256") == FAILED_TERMINAL_RECORD_SHA256
        and isinstance(exit_value, Mapping)
        and exit_value.get("status") == "terminated"
        and exit_value.get("exit_code") == 90
        and exit_value.get("solver_returncode") == -15
    )


def validate_control_evidence(evidence: Mapping[str, Any]) -> tuple[bool, str]:
    try:
        _validate_terminal_ledger()
        _validate_amendment()
    except CoordinationError:
        return False, "v5_fixed_control_identity_differs"
    v4_valid, v4_state = V4.validate_claim_only_reconciliation(evidence)
    if not v4_valid:
        return False, v4_state
    expected_top = {
        "schema": EVIDENCE_SCHEMA,
        "v5_recovery_amendment_sha256": V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": TERMINAL_LEDGER_SHA256,
        "terminal_reconciliation_ledger_payload_sha256": TERMINAL_LEDGER_PAYLOAD_SHA256,
        "v5_dispatcher_sha256": DISPATCHER_SHA256,
    }
    if any(evidence.get(key) != value for key, value in expected_top.items()):
        return False, "v5_evidence_fixed_identity_differs"
    closure = evidence.get("terminal_failure_reconciliations")
    if closure != {FAILED_PREFIX: expected_terminal_failure_closure()}:
        return False, "terminal_failure_reconciliation_binding_differs"
    runs = evidence.get("runs")
    if not isinstance(runs, Mapping) or not _terminal_run_record_valid(runs.get(FAILED_PREFIX)):
        return False, "fresh_terminal_failure_observation_differs"
    if any(
        record.get("state") == "unknown_active" or record.get("unknown_active") is not False
        for record in runs.values()
        if isinstance(record, Mapping)
    ):
        return False, "unknown_or_ambiguous_run_present"
    active_records = [record for record in runs.values() if record.get("state") in ACTIVE_STATES]
    rows = load_batch()
    rows_by_prefix = {row.prefix: row for row in rows}
    released = _pilot_release(evidence, rows_by_prefix, runs)
    expected_capacity = POST_PILOT_CAPACITY if released else PILOT_CAPACITY
    active_nodes: list[str] = []
    for record in active_records:
        node = record.get("node")
        identity = record.get("remote_identity")
        if (
            node not in CPU_NODES
            or not isinstance(identity, Mapping)
            or identity.get("node") != node
            or identity.get("maximum_concurrent_executions") != expected_capacity
        ):
            return False, "active_remote_node_or_capacity_identity_differs"
        active_nodes.append(str(node))
    if len(active_nodes) != len(set(active_nodes)):
        return False, "active_v10k_nodes_are_not_distinct"
    if len(active_nodes) > expected_capacity:
        return False, "active_v10k_count_exceeds_current_capacity"
    return True, "v5_control_evidence_verified"


def _terminal_success_boundary(
    prefix: str,
    rows_by_prefix: Mapping[str, BatchRow],
    runs: Mapping[str, Mapping[str, Any]],
) -> bool:
    row = rows_by_prefix.get(prefix)
    record = runs.get(prefix)
    return bool(
        row is not None
        and isinstance(record, Mapping)
        and V4._terminal_success_complete(record, row)
        and record.get("boundary_review_passed") is True
    )


def _pilot_release(
    evidence: Mapping[str, Any],
    rows_by_prefix: Mapping[str, BatchRow],
    runs: Mapping[str, Mapping[str, Any]],
) -> bool:
    release = evidence.get("pilot_release")
    return bool(
        isinstance(release, Mapping)
        and release.get("approved") is True
        and release.get("all_three_terminal_success") is True
        and release.get("serialized_collection_complete") is True
        and all(
            _terminal_success_boundary(prefix, rows_by_prefix, runs) for prefix in PILOT_PREFIXES
        )
    )


def _legacy_terminal_boundary(evidence: Mapping[str, Any]) -> tuple[bool, str]:
    terminal, state = V4._legacy_terminal(evidence)
    if not terminal:
        return False, state
    legacy = evidence.get("legacy")
    if not isinstance(legacy, Mapping):
        return False, "legacy_terminal_evidence_missing"
    review = legacy.get("boundary_review")
    ledger_sha256 = legacy.get("boundary_review_ledger_sha256")
    collection_sha256 = legacy.get("collection_ledger_sha256")
    collector = evidence.get("collector")
    if not (
        legacy.get("boundary_review_passed") is True
        and isinstance(review, Mapping)
        and review.get("boundary_review_passed") is True
        and review.get("status") == "boundary_review_verified"
        and isinstance(ledger_sha256, str)
        and HASH_PATTERN.fullmatch(ledger_sha256) is not None
        and isinstance(collection_sha256, str)
        and HASH_PATTERN.fullmatch(collection_sha256) is not None
        and isinstance(collector, Mapping)
        and collector.get("boundary_review_ledger_sha256") == ledger_sha256
        and collector.get("collection_ledger_sha256") == collection_sha256
    ):
        return False, "legacy_terminal_boundary_projection_incomplete"
    return True, "legacy_terminal_success_and_boundary_review"


def build_state(rows: Sequence[BatchRow], evidence: Mapping[str, Any]) -> BatchState:
    raw_runs = evidence.get("runs", {})
    runs = (
        {key: value for key, value in raw_runs.items() if isinstance(value, Mapping)}
        if isinstance(raw_runs, Mapping)
        else {}
    )
    legacy_terminal, legacy_state = _legacy_terminal_boundary(evidence)
    legacy_coexistence, coexistence_state = V4._legacy_active_coexistence(evidence)
    legacy_ready = legacy_terminal or legacy_coexistence
    if not legacy_terminal and legacy_coexistence:
        legacy_state = coexistence_state
    unknown = any(
        record.get("state") == "unknown_active" or record.get("unknown_active") is not False
        for record in runs.values()
    )
    legacy = evidence.get("legacy")
    if isinstance(legacy, Mapping) and legacy.get("unknown_active") is True:
        unknown = True
    if unknown:
        legacy_state = "unknown_active_run_present"
    rows_by_prefix = {row.prefix: row for row in rows}
    released = _pilot_release(evidence, rows_by_prefix, runs)
    control_ok, control_state = validate_control_evidence(evidence)
    pilot_failure = any(
        runs.get(prefix, {}).get("state") == "terminal_failure" for prefix in PILOT_PREFIXES
    )
    active_count = sum(record.get("state") in ACTIVE_STATES for record in runs.values())
    return BatchState(
        evidence=evidence,
        runs=runs,
        legacy_terminal=legacy_terminal,
        legacy_coexistence_verified=legacy_coexistence,
        legacy_ready=legacy_ready,
        legacy_state=legacy_state,
        active_count=active_count,
        capacity=POST_PILOT_CAPACITY if released else PILOT_CAPACITY,
        pilot_released=released,
        pilot_failure_present=pilot_failure,
        control_evidence_verified=control_ok,
        control_evidence_state=control_state,
    )


def _eligibility_reason(
    row: BatchRow,
    rows_by_prefix: Mapping[str, BatchRow],
    state: BatchState,
) -> str:
    if row.execution_role == "active_legacy":
        return "legacy_row_not_dispatched"
    if not state.control_evidence_verified:
        return state.control_evidence_state
    if not state.legacy_ready:
        return state.legacy_state
    if state.legacy_state == "unknown_active_run_present":
        return state.legacy_state
    if state.pilot_failure_present:
        return "effective_pilot_terminal_failure_requires_reconciliation"
    if row.prefix in state.runs:
        return "immutable_prefix_already_consumed_or_active"
    if state.active_count >= state.capacity:
        return f"parallel_capacity_exhausted_{state.capacity}"
    if row.prefix == RECOVERY_PREFIX:
        return "eligible"
    if row.prefix == SLOT2_PREFIX:
        predecessor = state.runs.get(RECOVERY_PREFIX, {})
        return (
            "eligible"
            if V4._first_heartbeat_verified(predecessor, rows_by_prefix[RECOVERY_PREFIX])
            else "pilot_slot1_r3_first_heartbeat_not_verified"
        )
    if row.prefix == SLOT3_PREFIX:
        predecessor = state.runs.get(SLOT2_PREFIX, {})
        return (
            "eligible"
            if V4._first_heartbeat_verified(predecessor, rows_by_prefix[SLOT2_PREFIX])
            else "pilot_slot2_r3_first_heartbeat_not_verified"
        )
    if not state.pilot_released:
        return "three_pilot_terminal_boundary_release_missing"
    if row.child_index == 1:
        return "eligible"
    dependency = row.depends_on.split(":", 1)[0]
    if dependency == LEGACY_PREFIX:
        return "eligible" if state.legacy_terminal else state.legacy_state
    if _terminal_success_boundary(dependency, rows_by_prefix, state.runs):
        return "eligible"
    return f"dependency_not_reconciled:{dependency}"


def make_plan(rows: Sequence[BatchRow], evidence: Mapping[str, Any]) -> Plan:
    state = build_state(rows, evidence)
    rows_by_prefix = {row.prefix: row for row in rows}
    eligible: list[BatchRow] = []
    blocked: list[dict[str, Any]] = []
    for row in rows:
        reason = _eligibility_reason(row, rows_by_prefix, state)
        if reason == "eligible":
            eligible.append(row)
        else:
            blocked.append({"sequence": row.sequence, "prefix": row.prefix, "reason": reason})
    return Plan(
        selected=eligible[0] if eligible else None,
        eligible=tuple(eligible),
        blocked=tuple(blocked),
        state=state,
    )


def load_evidence(path: Path | None, root: Path = LOCAL_ROOT) -> Mapping[str, Any]:
    if path is None:
        return {}
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(root.resolve(strict=True))
    except ValueError as exc:
        raise CoordinationError("evidence JSON must be inside the canonical repo") from exc
    before = resolved.read_bytes()
    try:
        value = json.loads(before)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CoordinationError("evidence JSON is invalid") from exc
    if not isinstance(value, dict) or resolved.read_bytes() != before:
        raise CoordinationError("evidence JSON changed or is not an object")
    return value


def validate_launch_transition(
    evidence: Mapping[str, Any], row: BatchRow, *, now: datetime | None = None
) -> str:
    valid, state = validate_control_evidence(evidence)
    if not valid:
        raise CoordinationError(state)
    rows = load_batch()
    plan = make_plan(rows, evidence)
    if plan.selected != row or row.sequence == 1:
        raise CoordinationError("v5 dispatcher target must be the selected nonlegacy row")
    generated_text = evidence.get("generated_at_utc")
    if (
        not isinstance(generated_text, str)
        or re.fullmatch(
            r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
            generated_text,
        )
        is None
    ):
        raise CoordinationError("transition evidence timestamp is not canonical UTC")
    generated = V4._generated_at_utc(evidence)
    current = (now or datetime.now(UTC)).astimezone(UTC)
    if generated > current + TRANSITION_FUTURE_SKEW or current - generated > TRANSITION_MAX_AGE:
        raise CoordinationError("transition evidence is future-dated or stale")
    transition = evidence.get("transition")
    if not isinstance(transition, Mapping):
        raise CoordinationError("single-use transition is missing")
    collector = evidence.get("collector")
    if not isinstance(collector, Mapping):
        raise CoordinationError("collector identity is missing")
    snapshot_sha256 = collector.get("snapshot_sha256")
    generation = evidence.get("generation")
    if (
        not isinstance(snapshot_sha256, str)
        or HASH_PATTERN.fullmatch(snapshot_sha256) is None
        or type(generation) is not int
        or generation <= 0
    ):
        raise CoordinationError("transition source snapshot identity is invalid")
    derivation = CONTRACT.transition_derivation(
        snapshot_sha256=snapshot_sha256,
        generation=generation,
        row=row,
    )
    transition_id = CONTRACT.transition_id_for(derivation)
    runtime_lineage = CONTRACT.runtime_lineage_for(row, plan.state.capacity)
    expected = {
        "transition_id": transition_id,
        "state": TRANSITION_STATE,
        "batch_id": BATCH_ID,
        "base_batch_id": BASE_BATCH_ID,
        "batch_csv_sha256": BATCH_CSV_SHA256,
        "v5_recovery_amendment_sha256": V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": TERMINAL_LEDGER_SHA256,
        "evidence_generation": evidence.get("generation"),
        "prefix": row.prefix,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": expected_lineage_for(row),
        "maximum_concurrent_executions": plan.state.capacity,
        "runtime_lineage": runtime_lineage,
        "derivation": derivation,
    }
    if dict(transition) != expected:
        raise CoordinationError("transition exact identity or unused state differs")
    return transition_id


def _decimal_cli(value: Decimal) -> str:
    return format(value, "f").rstrip("0").rstrip(".")


def dispatcher_command(
    row: BatchRow,
    transition_evidence_json: Path,
    transition_evidence_sha256: str,
    controller_python: Path = CONTROLLER_PYTHON,
    dispatcher: Path = DISPATCHER,
) -> list[str]:
    if row.sequence == 1 or row not in load_batch():
        raise CoordinationError("v5 dispatcher accepts only an exact effective nonlegacy row")
    _bootstrap_path, bootstrap_bytes = _stable_source(BOOTSTRAP, BOOTSTRAP_SHA256)
    command = [
        str(controller_python),
        "-I",
        "-B",
        "-S",
        "-c",
        BOOTSTRAP_MEMORY_LOADER,
        base64.b64encode(bootstrap_bytes).decode("ascii"),
        BOOTSTRAP_SHA256,
        str(BOOTSTRAP),
        "--expected-bootstrap-sha256",
        BOOTSTRAP_SHA256,
        "--payload",
        str(dispatcher),
        "--expected-payload-sha256",
        DISPATCHER_SHA256,
        "--",
        "--prefix",
        row.prefix,
        "--lower",
        _decimal_cli(row.lower),
        "--upper",
        _decimal_cli(row.upper),
        "--batch-id",
        BATCH_ID,
        "--recovery-amendment-json",
        str(V5_AMENDMENT.resolve(strict=True)),
        "--recovery-amendment-sha256",
        V5_AMENDMENT_SHA256,
        "--terminal-reconciliation-ledger",
        str(TERMINAL_LEDGER.resolve(strict=True)),
        "--terminal-reconciliation-ledger-sha256",
        TERMINAL_LEDGER_SHA256,
        "--transition-evidence-json",
        str(transition_evidence_json),
        "--transition-evidence-sha256",
        transition_evidence_sha256,
        "--launch",
    ]
    if row.sequence == 3:
        recovery = (FAILED_PREFIX, FAILED_RUN_ID, FAILED_TRANSITION_ID, FAILED_DISPOSITION, "1")
    elif row.sequence == 5:
        recovery = (
            V4.CONSUMED_PREFIX,
            V4.CONSUMED_RUN_ID,
            V4.CONSUMED_TRANSITION_ID,
            V4.CONSUMED_DISPOSITION,
            "1",
        )
    else:
        recovery = (
            f"fresh_parent:{row.parent_prefix}",
            "not_applicable_fresh_child",
            "not_applicable_fresh_child",
            "fresh_base_child",
            "0",
        )
    insertion = command.index("--recovery-amendment-json")
    command[insertion:insertion] = [
        "--recovery-of-prefix",
        recovery[0],
        "--recovery-of-run-id",
        recovery[1],
        "--recovery-of-transition-id",
        recovery[2],
        "--recovery-disposition",
        recovery[3],
        "--recovery-depth",
        recovery[4],
    ]
    return command


def launch_one(
    row: BatchRow,
    *,
    transition_evidence_json: Path,
    transition_evidence_sha256: str,
    transition_id: str,
    runner: Any = subprocess.run,
) -> int:
    evidence_path = transition_evidence_json.resolve(strict=True)
    evidence_path.relative_to(LOCAL_ROOT.resolve(strict=True))
    before = evidence_path.read_bytes()
    if hashlib.sha256(before).hexdigest() != transition_evidence_sha256:
        raise CoordinationError("transition evidence fingerprint differs before launch")
    _stable_source(DISPATCHER, DISPATCHER_SHA256)
    _stable_source(BOOTSTRAP, BOOTSTRAP_SHA256)
    command = dispatcher_command(row, evidence_path, transition_evidence_sha256)
    if evidence_path.read_bytes() != before:
        raise CoordinationError("transition evidence changed before invocation")
    try:
        evidence = json.loads(before)
        transition = evidence["transition"]
        capacity = transition["maximum_concurrent_executions"]
    except (KeyError, TypeError, ValueError):
        raise CoordinationError("transition evidence is invalid before invocation") from None
    if (
        not isinstance(transition, Mapping)
        or transition.get("transition_id") != transition_id
        or transition.get("prefix") != row.prefix
        or type(capacity) is not int
        or capacity not in {PILOT_CAPACITY, POST_PILOT_CAPACITY}
    ):
        raise CoordinationError("transition identity differs before invocation")
    claim = consume_launch_invocation(
        row=row,
        transition_id=transition_id,
        transition_evidence_sha256=transition_evidence_sha256,
        capacity=capacity,
        command=command,
    )
    try:
        try:
            result = runner(command, cwd=LOCAL_ROOT, check=False)
        except BaseException as exc:
            write_invocation_outcome(
                claim,
                state="UNKNOWN_ACTIVE",
                returncode=None,
                error_type=type(exc).__name__,
            )
            raise
        write_invocation_outcome(
            claim,
            state=("DISPATCHER_RETURNED" if int(result.returncode) == 0 else "UNKNOWN_ACTIVE"),
            returncode=int(result.returncode),
            error_type=None,
        )
        return int(result.returncode)
    finally:
        for handle in reversed(tuple(claim["directory_handles"])):
            _close_windows_handle(int(handle))


def _path_is_reparse(path: Path) -> bool:
    try:
        observed = os.lstat(path)
    except OSError:
        return True
    attributes = getattr(observed, "st_file_attributes", 0)
    return stat.S_ISLNK(observed.st_mode) or bool(attributes & 0x400)


def _open_windows_directory_seal(path: Path) -> int:
    if os.name != "nt":
        raise CoordinationError("launch invocation claims require the reviewed Windows host")
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    create_file = kernel32.CreateFileW
    create_file.argtypes = (
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    )
    create_file.restype = ctypes.c_void_p
    handle = create_file(
        str(path),
        0x00000080 | 0x00100000,  # FILE_READ_ATTRIBUTES | SYNCHRONIZE
        0x00000001,
        None,
        3,
        0x02000000 | 0x00200000,
        None,
    )
    if handle is None or handle == ctypes.c_void_p(-1).value:
        raise CoordinationError("invocation claim directory cannot be sealed")
    return int(handle)


def _close_windows_handle(handle: int) -> None:
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    if kernel32.CloseHandle(ctypes.c_void_p(handle)) == 0:
        raise CoordinationError("invocation claim directory seal could not be closed")


def _verify_windows_directory_seal(handle: int) -> None:
    """Prove the directory seal is live.

    Windows does not support ``FlushFileBuffers`` on directory handles.  The
    record itself is flushed with ``os.fsync``; this read/delete/write-denying
    handle is retained until the subprocess returns and is verified here using
    ``GetFileInformationByHandle``.
    """

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    buffer = ctypes.create_string_buffer(52)
    if kernel32.GetFileInformationByHandle(ctypes.c_void_p(handle), buffer) == 0:
        raise CoordinationError("invocation claim directory seal is no longer valid")


def _secure_invocation_claim_directory() -> tuple[Path, tuple[int, int]]:
    root = LOCAL_ROOT.resolve(strict=True)
    logs = (LOCAL_ROOT / "logs").resolve(strict=True)
    if logs.parent != root or _path_is_reparse(root) or _path_is_reparse(logs):
        raise CoordinationError("invocation claim parent path is unsafe")
    parent_handle = _open_windows_directory_seal(logs)
    child_handle: int | None = None
    try:
        _verify_windows_directory_seal(parent_handle)
        try:
            os.mkdir(INVOCATION_CLAIM_DIR, 0o750)
        except FileExistsError:
            pass
        expected = Path(os.path.abspath(INVOCATION_CLAIM_DIR))
        try:
            resolved = INVOCATION_CLAIM_DIR.resolve(strict=True)
        except OSError:
            raise CoordinationError("invocation claim directory cannot be resolved") from None
        if (
            resolved != expected
            or resolved.parent != logs
            or _path_is_reparse(resolved)
            or not resolved.is_dir()
            or logs.resolve(strict=True) != logs
        ):
            raise CoordinationError("launch invocation claim directory is unsafe")
        child_handle = _open_windows_directory_seal(resolved)
        if resolved.resolve(strict=True) != expected or _path_is_reparse(resolved):
            _close_windows_handle(child_handle)
            raise CoordinationError("launch invocation claim directory changed while sealing")
        _verify_windows_directory_seal(parent_handle)
        _verify_windows_directory_seal(child_handle)
        return resolved, (parent_handle, child_handle)
    except BaseException:
        for handle in (child_handle, parent_handle):
            if handle is None:
                continue
            try:
                _close_windows_handle(handle)
            except BaseException:
                pass
        raise


def _write_o_excl_json(
    directory: Path,
    directory_handles: Sequence[int],
    name: str,
    payload: Mapping[str, Any],
) -> Path:
    if Path(name).name != name or name in {"", ".", ".."}:
        raise CoordinationError("exclusive invocation record name is invalid")
    path = directory / name
    encoded = CONTRACT.canonical_bytes(dict(payload)) + b"\n"
    flags = (
        os.O_WRONLY
        | os.O_CREAT
        | os.O_EXCL
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
    )
    descriptor = os.open(path, flags, 0o440)
    try:
        offset = 0
        while offset < len(encoded):
            written = os.write(descriptor, encoded[offset:])
            if written <= 0:
                raise CoordinationError("exclusive invocation record write was incomplete")
            offset += written
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    observed = path.read_bytes()
    if (
        observed != encoded
        or hashlib.sha256(observed).hexdigest() != hashlib.sha256(encoded).hexdigest()
    ):
        raise CoordinationError("exclusive invocation record verification failed")
    for handle in directory_handles:
        _verify_windows_directory_seal(int(handle))
    return path


def consume_launch_invocation(
    *,
    row: BatchRow,
    transition_id: str,
    transition_evidence_sha256: str,
    capacity: int,
    command: Sequence[str],
) -> dict[str, Any]:
    """Permanently consume one transition before any dispatcher subprocess attempt."""

    if HASH_PATTERN.fullmatch(transition_id) is None:
        raise CoordinationError("invocation transition ID is invalid")
    if HASH_PATTERN.fullmatch(transition_evidence_sha256) is None:
        raise CoordinationError("invocation evidence SHA256 is invalid")
    if capacity not in {PILOT_CAPACITY, POST_PILOT_CAPACITY}:
        raise CoordinationError("invocation capacity is invalid")
    directory, directory_handles = _secure_invocation_claim_directory()
    try:
        claim_path = directory / f"{transition_id}.json"
        attempt_uuid = uuid.uuid4().hex
        outcome_path = directory / f"{transition_id}.{attempt_uuid}.outcome.json"
        coordinator_bytes = Path(__file__).read_bytes()
        coordinator_sha256 = hashlib.sha256(coordinator_bytes).hexdigest()
        _resolved, stable_coordinator = _stable_source(Path(__file__), coordinator_sha256)
        if stable_coordinator != coordinator_bytes:
            raise CoordinationError("coordinator changed before invocation claim")
        payload = {
            "schema": "stage1_v10k_parallel_v5_launch_invocation_claim_v1",
            "state": "INVOCATION_CLAIMED",
            "created_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "attempt_uuid": attempt_uuid,
            "transition_id": transition_id,
            "transition_evidence_sha256": transition_evidence_sha256,
            "prefix": row.prefix,
            "selected_row": {
                "sequence": row.sequence,
                "phase": row.phase,
                "parent_prefix": row.parent_prefix,
                "parent_interval": [str(row.parent_lower), str(row.parent_upper)],
                "parent_json_sha256": row.parent_json_sha256,
                "child_index": row.child_index,
                "interval": [str(row.lower), str(row.upper)],
                "width": str(row.width),
                "execution_role": row.execution_role,
                "depends_on": row.depends_on,
                "eligible_nodes": list(row.eligible_nodes),
                "max_parallel_jobs": row.max_parallel_jobs,
                "cpu_count": row.cpu_count,
                "tol": str(row.tol),
                "residual_gate": str(row.residual_gate),
            },
            "supersedes": expected_lineage_for(row),
            "runtime_lineage": CONTRACT.runtime_lineage_for(row, capacity),
            "maximum_concurrent_executions": capacity,
            "canonical_argv_sha256": hashlib.sha256(
                CONTRACT.canonical_bytes(list(command))
            ).hexdigest(),
            "dispatcher_payload_argv_sha256": hashlib.sha256(
                CONTRACT.canonical_bytes(list(command)[list(command).index("--") + 1 :])
            ).hexdigest(),
            "coordinator_sha256": coordinator_sha256,
            "bootstrap_sha256": BOOTSTRAP_SHA256,
            "dispatcher_sha256": DISPATCHER_SHA256,
            "automatic_retry_forbidden": True,
            "fresh_transition_required_after_any_outcome": True,
        }
        _write_o_excl_json(directory, directory_handles, claim_path.name, payload)
    except FileExistsError:
        for handle in reversed(directory_handles):
            try:
                _close_windows_handle(handle)
            except BaseException:
                pass
        raise CoordinationError(
            "transition already has a launch invocation claim; fresh collection and "
            "transition are required"
        ) from None
    except BaseException:
        for handle in reversed(directory_handles):
            try:
                _close_windows_handle(handle)
            except BaseException:
                pass
        raise
    return {
        **payload,
        "claim_path": str(claim_path),
        "outcome_path": str(outcome_path),
        "directory_handles": directory_handles,
    }


def write_invocation_outcome(
    claim: Mapping[str, Any],
    *,
    state: str,
    returncode: int | None,
    error_type: str | None,
) -> None:
    if state not in {"UNKNOWN_ACTIVE", "DISPATCHER_RETURNED"}:
        raise CoordinationError("invocation outcome state is invalid")
    payload = {
        "schema": "stage1_v10k_parallel_v5_launch_invocation_outcome_v1",
        "state": state,
        "recorded_at_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "attempt_uuid": claim["attempt_uuid"],
        "transition_id": claim["transition_id"],
        "transition_evidence_sha256": claim["transition_evidence_sha256"],
        "prefix": claim["prefix"],
        "coordinator_sha256": claim["coordinator_sha256"],
        "bootstrap_sha256": claim["bootstrap_sha256"],
        "dispatcher_sha256": claim["dispatcher_sha256"],
        "returncode": returncode,
        "error_type": error_type,
        "automatic_retry_forbidden": True,
        "fresh_transition_required": True,
    }
    try:
        outcome = Path(str(claim["outcome_path"]))
        _write_o_excl_json(
            outcome.parent,
            tuple(int(handle) for handle in claim["directory_handles"]),
            outcome.name,
            payload,
        )
    except FileExistsError:
        raise CoordinationError("invocation outcome already exists") from None


def plan_payload(plan: Plan) -> dict[str, Any]:
    return {
        "event": "stage1_v10k_parallel_v5_plan",
        "read_only": True,
        "launch_performed": False,
        "control_protocol": CONTROL_PROTOCOL,
        "control_evidence_state": plan.state.control_evidence_state,
        "active_count": plan.state.active_count,
        "capacity": plan.state.capacity,
        "pilot_released": plan.state.pilot_released,
        "selected": None
        if plan.selected is None
        else {
            "sequence": plan.selected.sequence,
            "prefix": plan.selected.prefix,
            "interval": [str(plan.selected.lower), str(plan.selected.upper)],
        },
        "eligible": [row.prefix for row in plan.eligible],
        "blocked": list(plan.blocked),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--launch-next", action="store_true")
    parser.add_argument("--transition-evidence-sha256")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        verify_canonical_repo()
        rows = load_batch()
        evidence = load_evidence(args.evidence)
        plan = make_plan(rows, evidence)
        print(json.dumps(plan_payload(plan), sort_keys=True), flush=True)
        if not args.launch_next:
            return 0
        require_secure_controller_runtime()
        if args.evidence is None or args.transition_evidence_sha256 is None:
            raise CoordinationError("--launch-next requires exact transition evidence and SHA256")
        if plan.selected is None:
            raise CoordinationError("no row is eligible")
        transition_id = validate_launch_transition(evidence, plan.selected)
        return launch_one(
            plan.selected,
            transition_evidence_json=args.evidence,
            transition_evidence_sha256=args.transition_evidence_sha256,
            transition_id=transition_id,
        )
    except (CoordinationError, OSError, ValueError) as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_v5_blocked",
                    "error": str(exc),
                    "launch_performed": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
