"""Fail-closed coordinator for the Stage 1 V10k claim-aware recovery graph.

The immutable parallel-v3 CSV remains the base scientific/scheduling contract.
A separately hashed recovery amendment replaces exactly one consumed
pre-intent r2 identity with r3 in memory.  The default command is read-only;
``--launch-next`` may invoke the v4 dispatcher once and never retries.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
BATCH_CSV = LOCAL_ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv"
RECOVERY_AMENDMENT = (
    LOCAL_ROOT / "configs" / "stage1_v10k_parallel_recovery_amendment_20260908.json"
)
CLAIM_RECONCILIATION_LEDGER = (
    LOCAL_ROOT
    / "logs"
    / "stage1_v10k_claim_only_reconciliation_all4_w10_07500000_07750000_recert_r2_v1.json"
)
DISPATCHER = (
    LOCAL_ROOT / "scripts" / "revision" / "dispatch_stage1_v10k_parallel_v4_via_gpu2.py"
)
DISPATCHER_SHA256 = "d38ff6c0c2f3f62bcf5b668b14a3cc3bdc81b98870a9e27f9a69444efaa9cf3c"
CONTROLLER_PYTHON = Path(r"D:\miniconda3\python.exe")
BATCH_ID = "stage1_v10k_parallel_v3_20260901"
BASE_BATCH_ID = BATCH_ID
CONTROL_PROTOCOL = "parallel_v4_claim_aware_recovery"
EVIDENCE_SCHEMA = "stage1_v10k_parallel_v4_evidence_v1"
CLAIM_ONLY_LIVE_AUDIT_SCHEMA = "stage1_v10k_claim_only_live_audit_v1"
BATCH_CSV_SHA256 = "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
RECOVERY_AMENDMENT_SHA256 = (
    "e42fe942dfa40bd61d404050e34bb41edb9e2047d2115bdb2a0e7d8a755e4e6f"
)
CLAIM_RECONCILIATION_LEDGER_SHA256 = (
    "bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e"
)
CLAIM_RECONCILIATION_PAYLOAD_SHA256 = (
    "72f40182bbff3a57249bb113b95a1d77581caf05564f7915f480443c78974a37"
)
TRANSITION_STATE = "approved_once"
TRANSITION_MAX_AGE = timedelta(minutes=15)
TRANSITION_FUTURE_SKEW = timedelta(minutes=1)

LEGACY_PREFIX = "all4_w10_10437500_10468750_recert_r2"
LEGACY_RUN_ID = "p0_10437500_10468750_recert_r2_20260901T001715Z_b255e45b"
LEGACY_NODE = "node007"
LEGACY_HEARTBEAT_MAX_AGE = timedelta(minutes=10)
BASE_PILOT_PREFIXES = (
    "all4_w10_10500000_10531250_recert_r2",
    "all4_w10_07500000_07750000_recert_r2",
    "all4_w10_09750000_09875000_recert_r2",
)
CONSUMED_PREFIX = "all4_w10_07500000_07750000_recert_r2"
RECOVERY_PREFIX = "all4_w10_07500000_07750000_recert_r3"
CONSUMED_RUN_ID = "pv3_07500000_07750000_20260901T152801Z_1e962d78"
CONSUMED_TRANSITION_ID = (
    "11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01"
)
CONSUMED_CLAIM_SHA256 = (
    "c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208"
)
CONSUMED_TRANSITION_EVIDENCE_SHA256 = (
    "12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621"
)
CONSUMED_DISPOSITION = "pre_intent_claim_consumed_no_scientific_run"
BASE_RECOVERY_ROLE = "parallel_v3_pilot_slot2"
RECOVERY_ROLE = "parallel_v3_pilot_slot2_recovery"
BASE_RECOVERY_LAUNCH_STATUS = "planned_activation_blocked"
RECOVERY_LAUNCH_STATUS = "planned_recovery_blocked"
BASE_ROW6_DEPENDENCY = f"{CONSUMED_PREFIX}:child_pass_and_boundary_review"
RECOVERY_ROW6_DEPENDENCY = f"{RECOVERY_PREFIX}:child_pass_and_boundary_review"
BASE_ROW7_DEPENDENCY = (
    f"active_legacy_terminal_evidence|{CONSUMED_PREFIX}:first_heartbeat_verified"
)
RECOVERY_ROW7_DEPENDENCY = (
    f"active_legacy_terminal_evidence|{RECOVERY_PREFIX}:first_heartbeat_verified"
)
EXPECTED_HOST_KEY_SHA256 = {
    "gateway": "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5",
    "hpc": "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01",
}
PILOT_PREFIXES = (
    BASE_PILOT_PREFIXES[0],
    RECOVERY_PREFIX,
    BASE_PILOT_PREFIXES[2],
)
CPU_NODES = tuple(f"node{number:03d}" for number in range(1, 7))
ALL_NODES = tuple(f"node{number:03d}" for number in range(1, 8))
ACTIVE_STATES = frozenset(
    {
        "launch_intent_created",
        "unknown_active",
        "running",
        "running_first_heartbeat_verified",
    }
)
KNOWN_STATES = ACTIVE_STATES | {
    "terminal_success",
    "terminal_failure",
}
HASH_ARTIFACTS = ("json", "npz", "time", "log")
HASH_PATTERN = re.compile(r"[0-9a-f]{64}")
PREFIX_PATTERN = re.compile(r"all4_w10_([0-9]{8})_([0-9]{8})_recert_r([0-9]+)")

EXPECTED_PARENT_INTERVALS = {
    "all4_w10_104375_105000": (Decimal("1.04375"), Decimal("1.05")),
    "all4_w10_105000_105625": (Decimal("1.05"), Decimal("1.05625")),
    "all4_w10_075_080": (Decimal("0.75"), Decimal("0.8")),
    "all4_w10_0975_1000": (Decimal("0.975"), Decimal("1.0")),
    "all4_w10_10125_10250": (Decimal("1.0125"), Decimal("1.025")),
    "all4_w10_10250_10375": (Decimal("1.025"), Decimal("1.0375")),
    "all4_w10_0900_0925": (Decimal("0.9"), Decimal("0.925")),
    "all4_w10_080_0825": (Decimal("0.8"), Decimal("0.825")),
    "all4_w10_0950_0975": (Decimal("0.95"), Decimal("0.975")),
    "all4_w10_10000_10125": (Decimal("1.0"), Decimal("1.0125")),
}

# Immutable scientific/scheduling identity.  The byte-level CSV fingerprint
# additionally pins every resource and provenance column not repeated here.
EXPECTED_ROW_IDENTITIES = (
    (
        1,
        "P0",
        "all4_w10_104375_105000",
        1,
        "1.04375",
        "1.046875",
        "0.003125",
        "all4_w10_10437500_10468750_recert_r2",
        "active_legacy",
        "none",
        1,
    ),
    (
        2,
        "P0",
        "all4_w10_104375_105000",
        2,
        "1.046875",
        "1.05",
        "0.003125",
        "all4_w10_10468750_10500000_recert_r2",
        "post_pilot_sibling",
        "all4_w10_10437500_10468750_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        3,
        "P0",
        "all4_w10_105000_105625",
        1,
        "1.05",
        "1.053125",
        "0.003125",
        "all4_w10_10500000_10531250_recert_r2",
        "parallel_v3_pilot_slot1",
        "active_legacy_terminal_evidence_and_parallel_v3_activation",
        3,
    ),
    (
        4,
        "P0",
        "all4_w10_105000_105625",
        2,
        "1.053125",
        "1.05625",
        "0.003125",
        "all4_w10_10531250_10562500_recert_r2",
        "post_pilot_sibling",
        "all4_w10_10500000_10531250_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        5,
        "P1",
        "all4_w10_075_080",
        1,
        "0.75",
        "0.775",
        "0.025",
        "all4_w10_07500000_07750000_recert_r2",
        "parallel_v3_pilot_slot2",
        "active_legacy_terminal_evidence|all4_w10_10500000_10531250_recert_r2:first_heartbeat_verified",
        3,
    ),
    (
        6,
        "P1",
        "all4_w10_075_080",
        2,
        "0.775",
        "0.8",
        "0.025",
        "all4_w10_07750000_08000000_recert_r2",
        "post_pilot_sibling",
        "all4_w10_07500000_07750000_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        7,
        "P1",
        "all4_w10_0975_1000",
        1,
        "0.975",
        "0.9875",
        "0.0125",
        "all4_w10_09750000_09875000_recert_r2",
        "parallel_v3_pilot_slot3",
        "active_legacy_terminal_evidence|all4_w10_07500000_07750000_recert_r2:first_heartbeat_verified",
        3,
    ),
    (
        8,
        "P1",
        "all4_w10_0975_1000",
        2,
        "0.9875",
        "1.0",
        "0.0125",
        "all4_w10_09875000_10000000_recert_r2",
        "post_pilot_sibling",
        "all4_w10_09750000_09875000_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        9,
        "P1",
        "all4_w10_10125_10250",
        1,
        "1.0125",
        "1.01875",
        "0.00625",
        "all4_w10_10125000_10187500_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        10,
        "P1",
        "all4_w10_10125_10250",
        2,
        "1.01875",
        "1.025",
        "0.00625",
        "all4_w10_10187500_10250000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_10125000_10187500_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        11,
        "P1",
        "all4_w10_10250_10375",
        1,
        "1.025",
        "1.03125",
        "0.00625",
        "all4_w10_10250000_10312500_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        12,
        "P1",
        "all4_w10_10250_10375",
        2,
        "1.03125",
        "1.0375",
        "0.00625",
        "all4_w10_10312500_10375000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_10250000_10312500_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        13,
        "P2",
        "all4_w10_0900_0925",
        1,
        "0.9",
        "0.9125",
        "0.0125",
        "all4_w10_09000000_09125000_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        14,
        "P2",
        "all4_w10_0900_0925",
        2,
        "0.9125",
        "0.925",
        "0.0125",
        "all4_w10_09125000_09250000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_09000000_09125000_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        15,
        "P2",
        "all4_w10_080_0825",
        1,
        "0.8",
        "0.8125",
        "0.0125",
        "all4_w10_08000000_08125000_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        16,
        "P2",
        "all4_w10_080_0825",
        2,
        "0.8125",
        "0.825",
        "0.0125",
        "all4_w10_08125000_08250000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_08000000_08125000_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        17,
        "P2",
        "all4_w10_0950_0975",
        1,
        "0.95",
        "0.9625",
        "0.0125",
        "all4_w10_09500000_09625000_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        18,
        "P2",
        "all4_w10_0950_0975",
        2,
        "0.9625",
        "0.975",
        "0.0125",
        "all4_w10_09625000_09750000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_09500000_09625000_recert_r2:child_pass_and_boundary_review",
        6,
    ),
    (
        19,
        "P2",
        "all4_w10_10000_10125",
        1,
        "1.0",
        "1.00625",
        "0.00625",
        "all4_w10_10000000_10062500_recert_r2",
        "parallel_v3_regular",
        "parallel_v3_three_way_pilot_terminal_pass",
        6,
    ),
    (
        20,
        "P2",
        "all4_w10_10000_10125",
        2,
        "1.00625",
        "1.0125",
        "0.00625",
        "all4_w10_10062500_10125000_recert_r2",
        "parallel_v3_sibling",
        "all4_w10_10000000_10062500_recert_r2:child_pass_and_boundary_review",
        6,
    ),
)


class CoordinationError(RuntimeError):
    """A fail-closed local validation or release-gate failure."""


@dataclass(frozen=True)
class BatchRow:
    sequence: int
    phase: str
    parent_prefix: str
    parent_lower: Decimal
    parent_upper: Decimal
    parent_json_sha256: str
    child_index: int
    lower: Decimal
    upper: Decimal
    width: Decimal
    prefix: str
    execution_role: str
    depends_on: str
    eligible_nodes: tuple[str, ...]
    max_parallel_jobs: int
    cpu_count: int
    tol: Decimal
    residual_gate: Decimal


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
    claim_only_reconciliation_verified: bool
    claim_only_reconciliation_state: str


@dataclass(frozen=True)
class Plan:
    selected: BatchRow | None
    eligible: tuple[BatchRow, ...]
    blocked: tuple[dict[str, Any], ...]
    state: BatchState


def _resolved(path: Path) -> Path:
    return path.resolve(strict=True)


def verify_canonical_repo(root: Path = LOCAL_ROOT) -> None:
    """Prove both cwd and git root are the canonical D-drive repository."""

    expected = _resolved(root)
    current = _resolved(Path.cwd())
    if current != expected:
        raise CoordinationError(f"cwd mismatch: {current} != {expected}")
    result = subprocess.run(
        ["git", "rev-parse", "--show-toplevel"],
        cwd=expected,
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise CoordinationError(f"git root check failed: {result.stderr.strip()}")
    git_root = Path(result.stdout.strip()).resolve(strict=True)
    if git_root != expected:
        raise CoordinationError(f"git root mismatch: {git_root} != {expected}")


def _decimal(value: str, field: str, sequence: int) -> Decimal:
    try:
        parsed = Decimal(value)
    except InvalidOperation as exc:
        raise CoordinationError(f"row {sequence} has invalid decimal {field}={value!r}") from exc
    if not parsed.is_finite():
        raise CoordinationError(f"row {sequence} has non-finite {field}")
    return parsed


def _generated_at_utc(evidence: Mapping[str, Any]) -> datetime:
    value = evidence.get("generated_at_utc")
    if not isinstance(value, str):
        raise CoordinationError("evidence generated_at_utc is missing")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CoordinationError("evidence generated_at_utc is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != timedelta(0):
        raise CoordinationError("evidence generated_at_utc must have an explicit UTC offset")
    return parsed.astimezone(UTC)


def _parse_row(raw: Mapping[str, str]) -> BatchRow:
    try:
        sequence = int(raw["sequence"])
        child_index = int(raw["child_index"])
        max_parallel_jobs = int(raw["max_parallel_jobs"])
        cpu_count = int(raw["cpu_count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise CoordinationError(f"invalid integer field in row: {raw}") from exc
    parent_lower = _decimal(raw["parent_lower"], "parent_lower", sequence)
    parent_upper = _decimal(raw["parent_upper"], "parent_upper", sequence)
    lower = _decimal(raw["lower"], "lower", sequence)
    upper = _decimal(raw["upper"], "upper", sequence)
    width = _decimal(raw["width"], "width", sequence)
    tol = _decimal(raw["tol"], "tol", sequence)
    residual_gate = _decimal(raw["residual_gate"], "residual_gate", sequence)
    return BatchRow(
        sequence=sequence,
        phase=raw["phase"],
        parent_prefix=raw["parent_prefix"],
        parent_lower=parent_lower,
        parent_upper=parent_upper,
        parent_json_sha256=raw["parent_json_sha256"],
        child_index=child_index,
        lower=lower,
        upper=upper,
        width=width,
        prefix=raw["proposed_prefix"],
        execution_role=raw["execution_role"],
        depends_on=raw["depends_on"],
        eligible_nodes=tuple(raw["eligible_nodes"].split("|")),
        max_parallel_jobs=max_parallel_jobs,
        cpu_count=cpu_count,
        tol=tol,
        residual_gate=residual_gate,
    )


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
        raise CoordinationError("fixed evidence is not canonical-JSON serializable") from exc


def _load_fixed_json(path: Path, expected_sha256: str, label: str) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise CoordinationError(f"{label} must be a regular, non-symlink file: {path}")
    resolved = path.resolve(strict=True)
    try:
        resolved.relative_to(LOCAL_ROOT.resolve(strict=True))
    except ValueError as exc:
        raise CoordinationError(f"{label} must be inside the canonical D-drive repo") from exc
    try:
        payload = resolved.read_bytes()
    except OSError as exc:
        raise CoordinationError(f"{label} cannot be read: {path}") from exc
    actual_sha256 = hashlib.sha256(payload).hexdigest()
    if actual_sha256 != expected_sha256:
        raise CoordinationError(
            f"{label} fingerprint mismatch: {actual_sha256} != {expected_sha256}"
        )
    try:
        value = json.loads(payload)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CoordinationError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise CoordinationError(f"{label} root must be an object")
    if resolved.read_bytes() != payload:
        raise CoordinationError(f"{label} changed while being read")
    return value


def _validate_claim_reconciliation_ledger(
    path: Path = CLAIM_RECONCILIATION_LEDGER,
) -> dict[str, Any]:
    ledger = _load_fixed_json(
        path,
        CLAIM_RECONCILIATION_LEDGER_SHA256,
        "claim-only reconciliation ledger",
    )
    payload_digest = ledger.get("ledger_payload_sha256")
    payload_without_digest = dict(ledger)
    payload_without_digest.pop("ledger_payload_sha256", None)
    recomputed = hashlib.sha256(_canonical_json_bytes(payload_without_digest)).hexdigest()
    if payload_digest != CLAIM_RECONCILIATION_PAYLOAD_SHA256 or recomputed != payload_digest:
        raise CoordinationError("claim-only reconciliation payload fingerprint differs")
    identity = ledger.get("identity")
    claim_evidence = ledger.get("claim_evidence")
    absence = ledger.get("absence_evidence")
    transport = ledger.get("transport_evidence")
    if not isinstance(identity, dict):
        raise CoordinationError("claim-only reconciliation identity is missing")
    expected_identity = {
        "batch_id": BASE_BATCH_ID,
        "approved_batch_sha256": BATCH_CSV_SHA256,
        "prefix": CONSUMED_PREFIX,
        "interval": ["0.75", "0.775"],
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "transition_evidence_sha256": CONSUMED_TRANSITION_EVIDENCE_SHA256,
        "claimed_node": "node003",
        "claimed_cpu_set": [0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
    }
    if any(identity.get(key) != value for key, value in expected_identity.items()):
        raise CoordinationError("claim-only reconciliation identity differs")
    if not isinstance(claim_evidence, dict):
        raise CoordinationError("claim-only reconciliation claim evidence is missing")
    claim = claim_evidence.get("claim")
    prefix_index = claim_evidence.get("prefix_index")
    if not isinstance(claim, dict) or not isinstance(prefix_index, dict):
        raise CoordinationError("claim-only reconciliation claim objects are missing")
    if not (
        claim_evidence.get("byte_identical") is True
        and claim_evidence.get("payload_identical") is True
        and claim_evidence.get("payload_identity_verified") is True
        and claim_evidence.get("automatic_retry_forbidden") is True
        and claim.get("sha256") == CONSUMED_CLAIM_SHA256
        and prefix_index.get("sha256") == CONSUMED_CLAIM_SHA256
    ):
        raise CoordinationError("claim-only reconciliation claim identity differs")
    if not isinstance(absence, dict) or not all(
        absence.get(key) is True
        for key in (
            "all_seven_nodes_complete",
            "double_sample_process_absence_verified",
            "all_nonprocess_paths_absent_verified",
            "target_lock_holder_absence_verified",
        )
    ):
        raise CoordinationError("claim-only reconciliation absence evidence is incomplete")
    if not (
        absence.get("unexpected_result_paths") == []
        and absence.get("target_queue_matches") == []
        and isinstance(absence.get("process_samples"), list)
        and len(absence["process_samples"]) == 2
    ):
        raise CoordinationError("claim-only reconciliation target absence differs")
    if not isinstance(transport, dict) or not (
        transport.get("pins_verified") is True
        and transport.get("host_key_type") == "ssh-ed25519"
        and transport.get("host_key_sha256") == EXPECTED_HOST_KEY_SHA256
    ):
        raise CoordinationError("claim-only reconciliation transport identity differs")
    if not (
        ledger.get("schema") == "stage1_v10k_claim_only_reconciliation_v1"
        and ledger.get("read_only_reconciliation") is True
        and ledger.get("remote_mutation_performed") is False
        and ledger.get("reconciliation_conclusion") == CONSUMED_DISPOSITION
        and ledger.get("automatic_retry_forbidden") is True
        and ledger.get("original_prefix_reusable") is False
        and ledger.get("scientific_run_started") is False
        and ledger.get("scientific_result_published") is False
    ):
        raise CoordinationError("claim-only reconciliation conclusion differs")
    return ledger


def _validate_recovery_amendment(
    raw_rows: Sequence[Mapping[str, str]],
    path: Path = RECOVERY_AMENDMENT,
) -> dict[str, Any]:
    amendment = _load_fixed_json(
        path,
        RECOVERY_AMENDMENT_SHA256,
        "parallel recovery amendment",
    )
    base = amendment.get("base_batch")
    claim = amendment.get("claim_only_reconciliation")
    replacements = amendment.get("logical_replacements")
    if not isinstance(base, dict) or base != {
        "batch_id": BASE_BATCH_ID,
        "path": "configs/stage1_v10k_parallel_batch_20260901.csv",
        "sha256": BATCH_CSV_SHA256,
        "row_count": 20,
        "mutated": False,
    }:
        raise CoordinationError("parallel recovery amendment base identity differs")
    if not isinstance(claim, dict) or not (
        claim.get("path")
        == "logs/stage1_v10k_claim_only_reconciliation_all4_w10_07500000_07750000_recert_r2_v1.json"
        and claim.get("sha256") == CLAIM_RECONCILIATION_LEDGER_SHA256
        and claim.get("ledger_payload_sha256") == CLAIM_RECONCILIATION_PAYLOAD_SHA256
        and claim.get("conclusion") == CONSUMED_DISPOSITION
        and claim.get("scientific_run_started") is False
        and claim.get("scientific_result_published") is False
        and claim.get("original_prefix_reusable") is False
        and claim.get("automatic_retry_forbidden") is True
    ):
        raise CoordinationError("parallel recovery amendment claim binding differs")
    if not isinstance(replacements, list) or len(replacements) != 1:
        raise CoordinationError("parallel recovery amendment replacement count differs")
    replacement = replacements[0]
    if not isinstance(replacement, dict) or replacement.get("logical_sequence") != 5:
        raise CoordinationError("parallel recovery amendment logical sequence differs")
    base_row = replacement.get("base_row")
    effective_row = replacement.get("effective_row")
    if not isinstance(base_row, dict) or not isinstance(effective_row, dict):
        raise CoordinationError("parallel recovery amendment rows are missing")
    if len(raw_rows) != 20 or dict(raw_rows[4]) != base_row:
        raise CoordinationError("parallel recovery amendment base row differs from frozen CSV")
    expected_effective = dict(base_row)
    expected_effective.update(
        {
            "proposed_prefix": RECOVERY_PREFIX,
            "prefix_revision": "3",
            "execution_role": RECOVERY_ROLE,
            "launch_status": RECOVERY_LAUNCH_STATUS,
        }
    )
    if effective_row != expected_effective:
        raise CoordinationError("parallel recovery amendment changes non-authorized row fields")
    expected_supersedes = {
        "prefix": CONSUMED_PREFIX,
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "transition_evidence_sha256": CONSUMED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": CONSUMED_CLAIM_SHA256,
        "disposition": CONSUMED_DISPOSITION,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "recovery_depth": 1,
    }
    if replacement.get("supersedes") != expected_supersedes:
        raise CoordinationError("parallel recovery amendment supersession identity differs")
    expected_rebindings = [
        {
            "logical_sequence": 6,
            "field": "depends_on",
            "base_value": BASE_ROW6_DEPENDENCY,
            "effective_value": RECOVERY_ROW6_DEPENDENCY,
        },
        {
            "logical_sequence": 7,
            "field": "depends_on",
            "base_value": BASE_ROW7_DEPENDENCY,
            "effective_value": RECOVERY_ROW7_DEPENDENCY,
        },
    ]
    if amendment.get("dependency_rebindings") != expected_rebindings:
        raise CoordinationError("parallel recovery amendment dependency rebindings differ")
    if not (
        amendment.get("schema") == "stage1_v10k_parallel_recovery_amendment_v1"
        and amendment.get("immutable") is True
        and amendment.get("effective_pilot_prefixes") == list(PILOT_PREFIXES)
        and amendment.get("scientific_contract_unchanged") is True
        and amendment.get("base_prefix_permanently_consumed") is True
        and amendment.get("base_prefix_can_satisfy_scientific_dependencies") is False
        and amendment.get("submission_evidence_status") == "provisional_excluded"
    ):
        raise CoordinationError("parallel recovery amendment conclusion differs")
    return amendment


def load_batch(
    path: Path = BATCH_CSV,
    *,
    amendment_path: Path = RECOVERY_AMENDMENT,
    ledger_path: Path = CLAIM_RECONCILIATION_LEDGER,
) -> tuple[BatchRow, ...]:
    base_payload = path.read_bytes()
    actual_sha256 = hashlib.sha256(base_payload).hexdigest()
    if actual_sha256 != BATCH_CSV_SHA256:
        raise CoordinationError(
            f"batch CSV fingerprint mismatch: {actual_sha256} != {BATCH_CSV_SHA256}"
        )
    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {
            "sequence",
            "phase",
            "parent_prefix",
            "parent_lower",
            "parent_upper",
            "parent_json_sha256",
            "child_index",
            "lower",
            "upper",
            "width",
            "proposed_prefix",
            "execution_role",
            "depends_on",
            "eligible_nodes",
            "max_parallel_jobs",
            "cpu_count",
            "tol",
            "residual_gate",
        }
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise CoordinationError(f"batch CSV missing columns: {sorted(missing)}")
        raw_rows = tuple(dict(raw) for raw in reader)
    if path.read_bytes() != base_payload:
        raise CoordinationError("batch CSV changed while being read")
    base_rows = tuple(_parse_row(raw) for raw in raw_rows)
    validate_base_batch(base_rows)
    _validate_claim_reconciliation_ledger(ledger_path)
    _validate_recovery_amendment(raw_rows, amendment_path)
    effective = list(base_rows)
    effective[4] = replace(
        effective[4],
        prefix=RECOVERY_PREFIX,
        execution_role=RECOVERY_ROLE,
    )
    effective[5] = replace(effective[5], depends_on=RECOVERY_ROW6_DEPENDENCY)
    effective[6] = replace(effective[6], depends_on=RECOVERY_ROW7_DEPENDENCY)
    rows = tuple(effective)
    validate_batch(rows)
    return rows


def validate_base_batch(rows: Sequence[BatchRow]) -> None:
    if len(rows) != 20:
        raise CoordinationError(f"expected 20 immutable child rows, found {len(rows)}")
    if [row.sequence for row in rows] != list(range(1, 21)):
        raise CoordinationError("batch sequence must be exactly 1..20 in order")
    prefixes = [row.prefix for row in rows]
    if len(prefixes) != len(set(prefixes)):
        raise CoordinationError("batch prefixes are not unique")

    actual_identities = tuple(
        (
            row.sequence,
            row.phase,
            row.parent_prefix,
            row.child_index,
            str(row.lower),
            str(row.upper),
            str(row.width),
            row.prefix,
            row.execution_role,
            row.depends_on,
            row.max_parallel_jobs,
        )
        for row in rows
    )
    if actual_identities != EXPECTED_ROW_IDENTITIES:
        mismatch = next(
            (
                (index, actual, expected)
                for index, (actual, expected) in enumerate(
                    zip(actual_identities, EXPECTED_ROW_IDENTITIES, strict=True),
                    start=1,
                )
                if actual != expected
            ),
            None,
        )
        raise CoordinationError(f"immutable batch row identity changed: {mismatch}")

    scale = Decimal(10_000_000)
    for row in rows:
        match = PREFIX_PATTERN.fullmatch(row.prefix)
        if match is None:
            raise CoordinationError(f"row {row.sequence} has invalid prefix {row.prefix}")
        encoded = (Decimal(match.group(1)) / scale, Decimal(match.group(2)) / scale)
        if encoded != (row.lower, row.upper):
            raise CoordinationError(
                f"row {row.sequence} prefix/interval mismatch: {encoded} != "
                f"{(row.lower, row.upper)}"
            )
        if row.lower >= row.upper or row.upper - row.lower != row.width:
            raise CoordinationError(f"row {row.sequence} has inconsistent interval/width")
        expected_parent = EXPECTED_PARENT_INTERVALS.get(row.parent_prefix)
        if expected_parent != (row.parent_lower, row.parent_upper):
            raise CoordinationError(f"row {row.sequence} changed its canonical parent interval")
        if HASH_PATTERN.fullmatch(row.parent_json_sha256) is None:
            raise CoordinationError(f"row {row.sequence} has invalid parent JSON hash")
        if row.cpu_count != 12 or row.tol != Decimal("1e-9"):
            raise CoordinationError(f"row {row.sequence} changed the CPU/tolerance contract")
        if row.residual_gate != Decimal("1e-7"):
            raise CoordinationError(f"row {row.sequence} changed the residual gate")
        if row.sequence == 1:
            if row.prefix != LEGACY_PREFIX or row.eligible_nodes != ("node007",):
                raise CoordinationError("legacy row identity changed")
        elif row.eligible_nodes != CPU_NODES:
            raise CoordinationError(f"row {row.sequence} has noncanonical CPU nodes")

    grouped: dict[str, list[BatchRow]] = {}
    for row in rows:
        grouped.setdefault(row.parent_prefix, []).append(row)
    if set(grouped) != set(EXPECTED_PARENT_INTERVALS):
        raise CoordinationError("canonical parent set changed")
    for parent_prefix, children in grouped.items():
        ordered = sorted(children, key=lambda child: child.child_index)
        parent_lower, parent_upper = EXPECTED_PARENT_INTERVALS[parent_prefix]
        if (
            [child.child_index for child in ordered] != [1, 2]
            or ordered[0].lower != parent_lower
            or ordered[0].upper != ordered[1].lower
            or ordered[1].upper != parent_upper
            or len({child.parent_json_sha256 for child in ordered}) != 1
        ):
            raise CoordinationError(
                f"parent {parent_prefix} is not covered by two canonical children"
            )

    actual_pilots = tuple(
        row.prefix for row in rows if row.execution_role.startswith("parallel_v3_pilot_slot")
    )
    if actual_pilots != BASE_PILOT_PREFIXES:
        raise CoordinationError(f"pilot identity/order changed: {actual_pilots}")


def validate_batch(rows: Sequence[BatchRow]) -> None:
    """Validate the exact in-memory graph produced by the fixed amendment."""

    if len(rows) != 20:
        raise CoordinationError(f"expected 20 effective child rows, found {len(rows)}")
    if not (
        rows[4].prefix == RECOVERY_PREFIX
        and rows[4].execution_role == RECOVERY_ROLE
        and rows[5].depends_on == RECOVERY_ROW6_DEPENDENCY
        and rows[6].depends_on == RECOVERY_ROW7_DEPENDENCY
    ):
        raise CoordinationError("effective recovery graph differs from the fixed amendment")
    base_rows = list(rows)
    base_rows[4] = replace(
        base_rows[4],
        prefix=CONSUMED_PREFIX,
        execution_role=BASE_RECOVERY_ROLE,
    )
    base_rows[5] = replace(base_rows[5], depends_on=BASE_ROW6_DEPENDENCY)
    base_rows[6] = replace(base_rows[6], depends_on=BASE_ROW7_DEPENDENCY)
    validate_base_batch(tuple(base_rows))
    actual_pilots = tuple(
        row.prefix for row in rows if row.execution_role.startswith("parallel_v3_pilot_slot")
    )
    if actual_pilots != PILOT_PREFIXES:
        raise CoordinationError(f"effective pilot identity/order changed: {actual_pilots}")


def expected_consumed_pre_intent_claim() -> dict[str, Any]:
    return {
        "state": "pre_intent_claim_consumed",
        "unknown_active": False,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "prefix_reusable": False,
        "automatic_retry_forbidden": True,
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "transition_claim_sha256": CONSUMED_CLAIM_SHA256,
        "reconciliation_ledger_path": str(CLAIM_RECONCILIATION_LEDGER.resolve(strict=True)),
        "reconciliation_ledger_sha256": CLAIM_RECONCILIATION_LEDGER_SHA256,
        "reconciliation_ledger_payload_sha256": CLAIM_RECONCILIATION_PAYLOAD_SHA256,
        "disposition": CONSUMED_DISPOSITION,
    }


def expected_claim_only_live_audit_record() -> dict[str, Any]:
    """Return the only live old-r2 closure accepted by this coordinator."""

    return {
        "classification": "certified_pre_intent_claim_consumed",
        "prefix": CONSUMED_PREFIX,
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "claim_sha256": CONSUMED_CLAIM_SHA256,
        "launch_intent_present": False,
        "dispatch_directory_present": False,
        "run_directory_present": False,
        "runtime_claim_present": False,
        "result_matches": [],
        "process_samples": {
            "sample_0": {node: [] for node in ALL_NODES},
            "sample_1": {node: [] for node in ALL_NODES},
        },
        "scientific_run_started": False,
        "scientific_result_published": False,
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "errors": [],
    }


def validate_claim_only_live_audit_binding(
    evidence: Mapping[str, Any],
) -> tuple[bool, str]:
    """Bind planning to the complete canonical audit and exact old-r2 record."""

    collector = evidence.get("collector")
    if not isinstance(collector, dict):
        return False, "claim_only_live_audit_collector_missing"
    if collector.get("claim_only_live_audit_schema") != CLAIM_ONLY_LIVE_AUDIT_SCHEMA:
        return False, "claim_only_live_audit_schema_differs"
    audit = collector.get("claim_only_live_audit")
    if not isinstance(audit, dict):
        return False, "claim_only_live_audit_missing"
    if audit.get("unresolved") != []:
        return False, "claim_only_live_audit_unresolved"
    records = audit.get("records")
    if not isinstance(records, list):
        return False, "claim_only_live_audit_records_invalid"
    record = collector.get("claim_only_live_audit_record")
    expected_record = expected_claim_only_live_audit_record()
    if record != expected_record:
        return False, "claim_only_live_audit_record_differs"
    matching_records = [
        item
        for item in records
        if isinstance(item, dict) and item.get("prefix") == CONSUMED_PREFIX
    ]
    if matching_records != [expected_record]:
        return False, "claim_only_live_audit_record_binding_differs"
    declared_sha256 = collector.get("claim_only_live_audit_sha256")
    if not isinstance(declared_sha256, str) or HASH_PATTERN.fullmatch(
        declared_sha256
    ) is None:
        return False, "claim_only_live_audit_sha256_invalid"
    recomputed_sha256 = hashlib.sha256(_canonical_json_bytes(audit)).hexdigest()
    if declared_sha256 != recomputed_sha256:
        return False, "claim_only_live_audit_sha256_differs"
    return True, "claim_only_live_audit_verified"


def validate_claim_only_reconciliation(
    evidence: Mapping[str, Any],
) -> tuple[bool, str]:
    if not evidence:
        return False, "claim_only_reconciliation_evidence_missing"
    required_top = {
        "base_batch_id": BASE_BATCH_ID,
        "batch_csv_sha256": BATCH_CSV_SHA256,
        "recovery_amendment_sha256": RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (
            CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "claim_only_reconciliation_ledger_payload_sha256": (
            CLAIM_RECONCILIATION_PAYLOAD_SHA256
        ),
        "dispatcher_sha256": DISPATCHER_SHA256,
    }
    for key, expected in required_top.items():
        if evidence.get(key) != expected:
            return False, f"claim_only_reconciliation_{key}_differs"
    live_verified, live_state = validate_claim_only_live_audit_binding(evidence)
    if not live_verified:
        return False, live_state
    consumed = evidence.get("consumed_pre_intent_claims")
    if not isinstance(consumed, dict):
        return False, "consumed_pre_intent_claim_map_missing"
    expected_map = {CONSUMED_PREFIX: expected_consumed_pre_intent_claim()}
    if consumed != expected_map:
        return False, "consumed_pre_intent_claim_map_differs"
    runs = evidence.get("runs", {})
    if not isinstance(runs, dict):
        return False, "evidence_runs_invalid"
    if CONSUMED_PREFIX in runs:
        return False, "consumed_pre_intent_prefix_reappeared_in_runs"
    if any(
        isinstance(record, dict) and record.get("run_id") == CONSUMED_RUN_ID
        for record in runs.values()
    ):
        return False, "consumed_pre_intent_run_reappeared_in_runs"
    return True, "pre_intent_claim_consumption_verified"


def load_evidence(path: Path | None, root: Path = LOCAL_ROOT) -> Mapping[str, Any]:
    if path is None:
        return {}
    resolved = path.resolve(strict=True)
    canonical = root.resolve(strict=True)
    try:
        resolved.relative_to(canonical)
    except ValueError as exc:
        raise CoordinationError("evidence JSON must be inside the canonical D-drive repo") from exc
    with resolved.open("r", encoding="utf-8") as handle:
        value = json.load(handle)
    if not isinstance(value, dict):
        raise CoordinationError("evidence JSON root must be an object")
    if value.get("schema") != EVIDENCE_SCHEMA:
        raise CoordinationError(f"evidence schema must be {EVIDENCE_SCHEMA}")
    if value.get("batch_id") != BATCH_ID:
        raise CoordinationError(f"evidence batch_id must be {BATCH_ID}")
    if value.get("base_batch_id") != BASE_BATCH_ID:
        raise CoordinationError(f"evidence base_batch_id must be {BASE_BATCH_ID}")
    if value.get("batch_csv_sha256") != BATCH_CSV_SHA256:
        raise CoordinationError("evidence batch CSV fingerprint differs")
    if value.get("recovery_amendment_sha256") != RECOVERY_AMENDMENT_SHA256:
        raise CoordinationError("evidence recovery amendment fingerprint differs")
    if (
        value.get("claim_only_reconciliation_ledger_sha256")
        != CLAIM_RECONCILIATION_LEDGER_SHA256
    ):
        raise CoordinationError("evidence reconciliation ledger fingerprint differs")
    if (
        value.get("claim_only_reconciliation_ledger_payload_sha256")
        != CLAIM_RECONCILIATION_PAYLOAD_SHA256
    ):
        raise CoordinationError("evidence reconciliation payload fingerprint differs")
    _generated_at_utc(value)
    generation = value.get("generation")
    if type(generation) is not int or generation <= 0:
        raise CoordinationError("evidence generation must be a positive integer")
    runs = value.get("runs", {})
    if not isinstance(runs, dict):
        raise CoordinationError("evidence runs must be an object")
    for prefix, record in runs.items():
        if PREFIX_PATTERN.fullmatch(prefix) is None or not isinstance(record, dict):
            raise CoordinationError(f"invalid evidence run record: {prefix!r}")
        state = record.get("state")
        if state not in KNOWN_STATES:
            raise CoordinationError(f"invalid evidence state for {prefix}: {state!r}")
        if not isinstance(record.get("unknown_active"), bool):
            raise CoordinationError(f"invalid unknown_active flag for {prefix}")
    legacy = value.get("legacy")
    if isinstance(legacy, dict) and "unknown_active" in legacy:
        if not isinstance(legacy["unknown_active"], bool):
            raise CoordinationError("invalid legacy unknown_active flag")
    claim_verified, claim_state = validate_claim_only_reconciliation(value)
    if not claim_verified:
        raise CoordinationError(claim_state)
    return value


def _matching_hashes(record: Mapping[str, Any]) -> bool:
    remote = record.get("remote_sha256")
    local = record.get("local_sha256")
    if not isinstance(remote, dict) or not isinstance(local, dict):
        return False
    for artifact in HASH_ARTIFACTS:
        remote_hash = remote.get(artifact)
        local_hash = local.get(artifact)
        if (
            not isinstance(remote_hash, str)
            or HASH_PATTERN.fullmatch(remote_hash) is None
            or remote_hash != local_hash
        ):
            return False
    return True


def _record_interval_matches(record: Mapping[str, Any], row: BatchRow) -> bool:
    interval = record.get("interval")
    if not isinstance(interval, list) or len(interval) != 2:
        return False
    try:
        lower, upper = (Decimal(str(value)) for value in interval)
    except InvalidOperation:
        return False
    return (lower, upper) == (row.lower, row.upper)


def _terminal_success_complete(record: Mapping[str, Any], row: BatchRow) -> bool:
    return bool(
        record.get("state") == "terminal_success"
        and record.get("unknown_active") is False
        and record.get("terminal_evidence_complete") is True
        and record.get("scientific_gate_passed") is True
        and record.get("nonoverwriting_local_collection") is True
        and _record_interval_matches(record, row)
        and _matching_hashes(record)
    )


def _first_heartbeat_verified(record: Mapping[str, Any], row: BatchRow) -> bool:
    if _terminal_success_complete(record, row):
        return True
    return bool(
        record.get("state") == "running_first_heartbeat_verified"
        and record.get("unknown_active") is False
        and record.get("first_heartbeat_verified") is True
        and _record_interval_matches(record, row)
    )


def _legacy_terminal(evidence: Mapping[str, Any]) -> tuple[bool, str]:
    legacy = evidence.get("legacy")
    if not isinstance(legacy, dict):
        return False, "legacy_terminal_evidence_missing"
    if legacy.get("prefix") != LEGACY_PREFIX or legacy.get("run_id") != LEGACY_RUN_ID:
        return False, "legacy_identity_mismatch"
    terminal_state = legacy.get("terminal_state")
    if terminal_state == "failure":
        return False, "legacy_terminal_failure_requires_manual_resolution"
    if terminal_state != "success":
        return False, "legacy_not_terminal"
    if (
        legacy.get("terminal_evidence_complete") is not True
        or legacy.get("supervisor_exit_known") is not True
        or legacy.get("unknown_active") is not False
        or legacy.get("remote_process_absence_verified") is not True
        or legacy.get("legacy_global_lock_released") is not True
        or legacy.get("orphan_reconciled") is not True
    ):
        return False, "legacy_terminal_evidence_incomplete"
    terminal_hash = legacy.get("terminal_record_sha256")
    if not isinstance(terminal_hash, str) or HASH_PATTERN.fullmatch(terminal_hash) is None:
        return False, "legacy_terminal_record_hash_missing"
    if not (
        legacy.get("scientific_gate_passed") is True
        and legacy.get("nonoverwriting_local_collection") is True
        and _matching_hashes(legacy)
    ):
        return False, "legacy_success_artifact_evidence_incomplete"
    return True, "legacy_terminal_success"


def _legacy_active_coexistence(evidence: Mapping[str, Any]) -> tuple[bool, str]:
    """Validate the exact healthy node007 legacy identity allowed to coexist.

    This is a scheduling exception only: it never represents the legacy child
    as terminal scientific evidence and never satisfies a terminal dependency.
    """

    legacy = evidence.get("legacy")
    if not isinstance(legacy, dict):
        return False, "legacy_active_evidence_missing"
    if legacy.get("prefix") != LEGACY_PREFIX or legacy.get("run_id") != LEGACY_RUN_ID:
        return False, "legacy_active_identity_mismatch"
    if not (
        legacy.get("terminal_state") == "running_first_heartbeat_verified"
        and legacy.get("unknown_active") is False
        and legacy.get("coexistence_verified") is True
        and legacy.get("first_heartbeat_verified") is True
        and legacy.get("double_sample_identity_verified") is True
        and legacy.get("orphan_reconciled") is True
    ):
        return False, "legacy_active_coexistence_incomplete"
    identity = legacy.get("active_identity")
    processes = legacy.get("active_process_observation")
    heartbeat = legacy.get("active_heartbeat_observation")
    if not isinstance(identity, dict) or not isinstance(processes, dict):
        return False, "legacy_active_process_evidence_missing"
    cpus = identity.get("cpu_set")
    if (
        identity.get("run_id") != LEGACY_RUN_ID
        or identity.get("node") != LEGACY_NODE
        or not isinstance(cpus, list)
        or len(cpus) != 12
        or any(type(cpu) is not int or cpu < 0 for cpu in cpus)
        or len(set(cpus)) != 12
        or not isinstance(identity.get("boot_id"), str)
        or not identity["boot_id"]
    ):
        return False, "legacy_active_remote_identity_invalid"
    if any(
        identity.get(key) is not None
        for key in (
            "transition_id",
            "transition_evidence_sha256",
            "transition_generation",
            "transition_claim_path",
            "transition_claim_payload_sha256",
            "maximum_concurrent_executions",
        )
    ):
        return False, "legacy_active_parallel_transition_contamination"
    if set(processes) != {"supervisor", "time_wrapper", "python_solver"}:
        return False, "legacy_active_process_inventory_invalid"
    process_ids: set[int] = set()
    for label in ("supervisor", "time_wrapper", "python_solver"):
        process = processes.get(label)
        if not isinstance(process, dict):
            return False, f"legacy_active_{label}_evidence_invalid"
        pid = identity.get(f"{label}_pid")
        ticks = identity.get(f"{label}_start_ticks")
        locks = process.get("lock_fds")
        if (
            type(pid) is not int
            or pid <= 0
            or type(ticks) is not int
            or ticks <= 0
            or process.get("pid") != pid
            or process.get("start_ticks") != ticks
            or process.get("affinity") != cpus
            or not isinstance(locks, list)
            or len(locks) != 13
            or any(
                not isinstance(lock, dict)
                or lock.get("matches") is not True
                or lock.get("path_matches") is not True
                for lock in locks
            )
        ):
            return False, f"legacy_active_{label}_identity_or_locks_invalid"
        process_ids.add(pid)
    if len(process_ids) != 3:
        return False, "legacy_active_process_ids_not_distinct"
    if not isinstance(heartbeat, dict) or not (
        heartbeat.get("event") == "heartbeat"
        and heartbeat.get("run_id") == LEGACY_RUN_ID
        and heartbeat.get("timestamp_utc") == identity.get("heartbeat_utc")
    ):
        return False, "legacy_active_heartbeat_identity_invalid"
    try:
        heartbeat_at = datetime.fromisoformat(
            str(identity["heartbeat_utc"]).replace("Z", "+00:00")
        )
        if heartbeat_at.tzinfo is None:
            raise ValueError("heartbeat timezone absent")
        heartbeat_at = heartbeat_at.astimezone(UTC)
        generated_at = _generated_at_utc(evidence)
    except (KeyError, TypeError, ValueError, CoordinationError):
        return False, "legacy_active_heartbeat_timestamp_invalid"
    if (
        heartbeat_at > generated_at + TRANSITION_FUTURE_SKEW
        or generated_at - heartbeat_at > LEGACY_HEARTBEAT_MAX_AGE
    ):
        return False, "legacy_active_heartbeat_stale"
    return True, "legacy_active_coexistence_verified"


def _pilot_release(
    evidence: Mapping[str, Any],
    rows_by_prefix: Mapping[str, BatchRow],
    runs: Mapping[str, Mapping[str, Any]],
) -> bool:
    release = evidence.get("pilot_release")
    if not isinstance(release, dict):
        return False
    if not (
        release.get("approved") is True
        and release.get("all_three_terminal_success") is True
        and release.get("serialized_collection_complete") is True
    ):
        return False
    return all(
        prefix in runs and _terminal_success_complete(runs[prefix], rows_by_prefix[prefix])
        for prefix in PILOT_PREFIXES
    )


def build_state(rows: Sequence[BatchRow], evidence: Mapping[str, Any]) -> BatchState:
    raw_runs = evidence.get("runs", {}) if evidence else {}
    runs: dict[str, Mapping[str, Any]] = {}
    if isinstance(raw_runs, dict):
        runs = {key: value for key, value in raw_runs.items() if isinstance(value, dict)}
    legacy_terminal, legacy_state = _legacy_terminal(evidence)
    legacy_coexistence_verified, coexistence_state = _legacy_active_coexistence(evidence)
    legacy_ready = legacy_terminal or legacy_coexistence_verified
    legacy_record = evidence.get("legacy", {}) if evidence else {}
    if (
        not legacy_terminal
        and isinstance(legacy_record, dict)
        and legacy_record.get("terminal_state")
        == "running_first_heartbeat_verified"
    ):
        legacy_state = coexistence_state
    unknown_active_present = bool(
        isinstance(legacy_record, dict) and legacy_record.get("unknown_active") is True
    ) or any(
        record.get("state") == "unknown_active" or record.get("unknown_active") is True
        for record in runs.values()
    )
    if unknown_active_present:
        legacy_state = "unknown_active_run_present"
    pilot_failure_present = any(
        runs.get(prefix, {}).get("state") == "terminal_failure" for prefix in PILOT_PREFIXES
    )
    active_count = sum(record.get("state") in ACTIVE_STATES for record in runs.values())
    rows_by_prefix = {row.prefix: row for row in rows}
    pilot_released = _pilot_release(evidence, rows_by_prefix, runs)
    claim_verified, claim_state = validate_claim_only_reconciliation(evidence)
    return BatchState(
        evidence=evidence,
        runs=runs,
        legacy_terminal=legacy_terminal,
        legacy_coexistence_verified=legacy_coexistence_verified,
        legacy_ready=legacy_ready,
        legacy_state=legacy_state,
        active_count=active_count,
        capacity=6 if pilot_released else 3,
        pilot_released=pilot_released,
        pilot_failure_present=pilot_failure_present,
        claim_only_reconciliation_verified=claim_verified,
        claim_only_reconciliation_state=claim_state,
    )


def _dependency_record_complete(
    dependency_prefix: str,
    rows_by_prefix: Mapping[str, BatchRow],
    state: BatchState,
) -> bool:
    if dependency_prefix == LEGACY_PREFIX:
        legacy = state.evidence.get("legacy", {})
        return bool(
            state.legacy_terminal
            and legacy.get("terminal_state") == "success"
            and legacy.get("scientific_gate_passed") is True
            and legacy.get("nonoverwriting_local_collection") is True
            and legacy.get("boundary_review_passed") is True
        )
    record = state.runs.get(dependency_prefix, {})
    row = rows_by_prefix.get(dependency_prefix)
    return bool(
        row is not None
        and _terminal_success_complete(record, row)
        and record.get("boundary_review_passed") is True
    )


def _eligibility_reason(
    row: BatchRow,
    rows_by_prefix: Mapping[str, BatchRow],
    state: BatchState,
) -> str:
    if row.execution_role == "active_legacy":
        return "legacy_row_not_dispatched_by_claim_aware_recovery"
    if not state.claim_only_reconciliation_verified:
        return state.claim_only_reconciliation_state
    if row.prefix != RECOVERY_PREFIX:
        return "v4_recovery_controller_exact_r3_only"
    if not state.legacy_ready:
        return state.legacy_state
    if state.legacy_state == "unknown_active_run_present":
        return state.legacy_state
    if state.pilot_failure_present:
        return "pilot_terminal_failure_requires_manual_resolution"
    if row.prefix in state.runs:
        return "immutable_prefix_already_consumed_or_active"
    if state.active_count >= state.capacity:
        return f"parallel_capacity_exhausted_{state.capacity}"

    if row.prefix == PILOT_PREFIXES[0]:
        return "eligible"
    if row.prefix == PILOT_PREFIXES[1]:
        predecessor = PILOT_PREFIXES[0]
        record = state.runs.get(predecessor, {})
        if _first_heartbeat_verified(record, rows_by_prefix[predecessor]):
            return "eligible"
        return "pilot_slot1_first_heartbeat_not_verified"
    if row.prefix == PILOT_PREFIXES[2]:
        predecessor = PILOT_PREFIXES[1]
        record = state.runs.get(predecessor, {})
        if _first_heartbeat_verified(record, rows_by_prefix[predecessor]):
            return "eligible"
        return "pilot_slot2_first_heartbeat_not_verified"

    if not state.pilot_released:
        return "three_way_pilot_terminal_release_missing"
    if row.child_index == 1:
        return "eligible"

    dependency_prefix = row.depends_on.split(":", 1)[0]
    if _dependency_record_complete(dependency_prefix, rows_by_prefix, state):
        return "eligible"
    return f"dependency_not_reconciled:{dependency_prefix}"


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


def _decimal_cli(value: Decimal) -> str:
    rendered = format(value, "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def expected_transition_supersedes() -> dict[str, Any]:
    return {
        "prefix": CONSUMED_PREFIX,
        "run_id": CONSUMED_RUN_ID,
        "transition_id": CONSUMED_TRANSITION_ID,
        "transition_evidence_sha256": CONSUMED_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": CONSUMED_CLAIM_SHA256,
        "disposition": CONSUMED_DISPOSITION,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "recovery_depth": 1,
        "reconciliation_ledger_sha256": CLAIM_RECONCILIATION_LEDGER_SHA256,
        "recovery_amendment_sha256": RECOVERY_AMENDMENT_SHA256,
    }


def validate_launch_transition(
    evidence: Mapping[str, Any],
    row: BatchRow,
    *,
    now: datetime | None = None,
) -> str:
    """Validate a fresh, single-use transition bound to exactly one batch row."""

    if evidence.get("schema") != EVIDENCE_SCHEMA:
        raise CoordinationError("launch evidence schema differs")
    if evidence.get("batch_id") != BATCH_ID:
        raise CoordinationError("launch evidence batch differs")
    if evidence.get("base_batch_id") != BASE_BATCH_ID:
        raise CoordinationError("launch evidence base batch differs")
    if evidence.get("batch_csv_sha256") != BATCH_CSV_SHA256:
        raise CoordinationError("launch evidence batch CSV fingerprint differs")
    if evidence.get("recovery_amendment_sha256") != RECOVERY_AMENDMENT_SHA256:
        raise CoordinationError("launch evidence recovery amendment fingerprint differs")
    if (
        evidence.get("claim_only_reconciliation_ledger_sha256")
        != CLAIM_RECONCILIATION_LEDGER_SHA256
    ):
        raise CoordinationError("launch evidence reconciliation ledger fingerprint differs")
    if (
        evidence.get("claim_only_reconciliation_ledger_payload_sha256")
        != CLAIM_RECONCILIATION_PAYLOAD_SHA256
    ):
        raise CoordinationError("launch evidence reconciliation payload fingerprint differs")
    claim_verified, claim_state = validate_claim_only_reconciliation(evidence)
    if not claim_verified:
        raise CoordinationError(claim_state)
    if not (
        row.sequence == 5
        and row.prefix == RECOVERY_PREFIX
        and row.execution_role == RECOVERY_ROLE
        and (row.lower, row.upper) == (Decimal("0.75"), Decimal("0.775"))
    ):
        raise CoordinationError("v4 launch target must be the exact r3 recovery row")
    generation = evidence.get("generation")
    if type(generation) is not int or generation <= 0:
        raise CoordinationError("launch evidence generation is invalid")

    generated_at = _generated_at_utc(evidence)
    current = now or datetime.now(UTC)
    if current.tzinfo is None:
        raise CoordinationError("launch validation time must be timezone-aware")
    current = current.astimezone(UTC)
    if generated_at > current + TRANSITION_FUTURE_SKEW:
        raise CoordinationError("transition evidence is dated in the future")
    if current - generated_at > TRANSITION_MAX_AGE:
        raise CoordinationError("transition evidence is stale")

    runs = evidence.get("runs", {})
    legacy = evidence.get("legacy", {})
    if not isinstance(runs, dict) or not isinstance(legacy, dict):
        raise CoordinationError("transition evidence run maps are invalid")
    if legacy.get("unknown_active") is not False:
        raise CoordinationError("legacy unknown_active must be explicitly false")
    if any(
        record.get("state") == "unknown_active" or record.get("unknown_active") is not False
        for record in runs.values()
        if isinstance(record, dict)
    ):
        raise CoordinationError("transition evidence contains unknown or ambiguous activity")
    if row.prefix in runs:
        raise CoordinationError("selected prefix is already consumed or active")

    transition = evidence.get("transition")
    if not isinstance(transition, dict):
        raise CoordinationError("single-use transition evidence is missing")
    transition_id = transition.get("transition_id")
    if not isinstance(transition_id, str) or HASH_PATTERN.fullmatch(transition_id) is None:
        raise CoordinationError("transition_id must be 64 lowercase hexadecimal characters")
    if transition.get("state") != TRANSITION_STATE:
        raise CoordinationError(f"transition state must be {TRANSITION_STATE}")
    if transition.get("batch_id") != BATCH_ID:
        raise CoordinationError("transition batch differs")
    if transition.get("base_batch_id") != BASE_BATCH_ID:
        raise CoordinationError("transition base batch differs")
    if transition.get("batch_csv_sha256") != BATCH_CSV_SHA256:
        raise CoordinationError("transition batch CSV fingerprint differs")
    if transition.get("recovery_amendment_sha256") != RECOVERY_AMENDMENT_SHA256:
        raise CoordinationError("transition recovery amendment fingerprint differs")
    if (
        transition.get("claim_only_reconciliation_ledger_sha256")
        != CLAIM_RECONCILIATION_LEDGER_SHA256
    ):
        raise CoordinationError("transition reconciliation ledger fingerprint differs")
    if transition.get("evidence_generation") != generation:
        raise CoordinationError("transition evidence generation differs")
    if transition.get("prefix") != row.prefix or not _record_interval_matches(transition, row):
        raise CoordinationError("transition target differs from selected row")
    if not (
        transition.get("unknown_active") is False
        and transition.get("single_use") is True
        and transition.get("consumed") is False
        and type(transition.get("launch_attempts")) is int
        and transition.get("launch_attempts") == 0
        and transition.get("automatic_retry") is False
    ):
        raise CoordinationError("transition is not an unused fail-closed launch approval")
    if transition.get("supersedes") != expected_transition_supersedes():
        raise CoordinationError("transition supersedes lineage differs")
    return transition_id


def dispatcher_command(
    row: BatchRow,
    transition_evidence_json: Path,
    transition_evidence_sha256: str,
    controller_python: Path = CONTROLLER_PYTHON,
    dispatcher: Path = DISPATCHER,
) -> list[str]:
    if not (
        row.sequence == 5
        and row.prefix == RECOVERY_PREFIX
        and row.execution_role == RECOVERY_ROLE
        and (row.lower, row.upper) == (Decimal("0.75"), Decimal("0.775"))
    ):
        raise CoordinationError("v4 dispatcher accepts only the exact r3 recovery row")
    return [
        str(controller_python),
        "-B",
        str(dispatcher),
        "--prefix",
        row.prefix,
        "--lower",
        _decimal_cli(row.lower),
        "--upper",
        _decimal_cli(row.upper),
        "--batch-id",
        BATCH_ID,
        "--recovery-of-prefix",
        CONSUMED_PREFIX,
        "--recovery-of-run-id",
        CONSUMED_RUN_ID,
        "--recovery-of-transition-id",
        CONSUMED_TRANSITION_ID,
        "--recovery-disposition",
        CONSUMED_DISPOSITION,
        "--recovery-depth",
        "1",
        "--recovery-amendment-json",
        str(RECOVERY_AMENDMENT.resolve(strict=True)),
        "--recovery-amendment-sha256",
        RECOVERY_AMENDMENT_SHA256,
        "--claim-only-reconciliation-ledger",
        str(CLAIM_RECONCILIATION_LEDGER.resolve(strict=True)),
        "--claim-only-reconciliation-ledger-sha256",
        CLAIM_RECONCILIATION_LEDGER_SHA256,
        "--transition-evidence-json",
        str(transition_evidence_json),
        "--transition-evidence-sha256",
        transition_evidence_sha256,
        "--launch",
    ]


def launch_one(
    row: BatchRow,
    *,
    transition_evidence_json: Path,
    transition_evidence_sha256: str,
    root: Path = LOCAL_ROOT,
    controller_python: Path = CONTROLLER_PYTHON,
    dispatcher: Path = DISPATCHER,
    runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
) -> int:
    canonical = root.resolve(strict=True)
    evidence_path = transition_evidence_json.resolve(strict=True)
    try:
        evidence_path.relative_to(canonical)
    except ValueError as exc:
        raise CoordinationError("transition evidence must be inside the canonical repo") from exc
    if HASH_PATTERN.fullmatch(transition_evidence_sha256) is None:
        raise CoordinationError("transition evidence SHA256 is invalid")
    if _file_sha256(evidence_path) != transition_evidence_sha256:
        raise CoordinationError("transition evidence changed before dispatcher invocation")
    if not controller_python.is_file():
        raise CoordinationError(f"controller Python is absent: {controller_python}")
    if not dispatcher.is_file():
        raise CoordinationError(f"claim-aware recovery dispatcher is absent: {dispatcher}")
    fixed_rows = load_batch(
        BATCH_CSV,
        amendment_path=RECOVERY_AMENDMENT,
        ledger_path=CLAIM_RECONCILIATION_LEDGER,
    )
    if fixed_rows[4] != row:
        raise CoordinationError("selected row changed before dispatcher invocation")
    evidence_before = evidence_path.read_bytes()
    if hashlib.sha256(evidence_before).hexdigest() != transition_evidence_sha256:
        raise CoordinationError("transition evidence changed before final invocation")
    command = dispatcher_command(
        row,
        evidence_path,
        transition_evidence_sha256,
        controller_python,
        dispatcher,
    )
    evidence_after = evidence_path.read_bytes()
    if evidence_after != evidence_before:
        raise CoordinationError("transition evidence changed during final invocation checks")
    result = runner(command, cwd=root, check=False)
    return int(result.returncode)


def plan_payload(plan: Plan, *, read_only: bool = True) -> dict[str, Any]:
    selected = None
    if plan.selected is not None:
        selected = {
            "sequence": plan.selected.sequence,
            "prefix": plan.selected.prefix,
            "interval": [str(plan.selected.lower), str(plan.selected.upper)],
            "role": plan.selected.execution_role,
        }
    return {
        "event": "stage1_v10k_parallel_batch_plan",
        "schema": EVIDENCE_SCHEMA,
        "batch_id": BATCH_ID,
        "base_batch_id": BASE_BATCH_ID,
        "control_protocol": CONTROL_PROTOCOL,
        "batch_csv_sha256": BATCH_CSV_SHA256,
        "recovery_amendment_sha256": RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (
            CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "claim_only_reconciliation_ledger_payload_sha256": (
            CLAIM_RECONCILIATION_PAYLOAD_SHA256
        ),
        "dispatcher_sha256": DISPATCHER_SHA256,
        "consumed_pre_intent_prefix": CONSUMED_PREFIX,
        "read_only": read_only,
        "legacy_terminal": plan.state.legacy_terminal,
        "legacy_coexistence_verified": plan.state.legacy_coexistence_verified,
        "legacy_ready": plan.state.legacy_ready,
        "legacy_state": plan.state.legacy_state,
        "active_count": plan.state.active_count,
        "capacity": plan.state.capacity,
        "pilot_released": plan.state.pilot_released,
        "pilot_failure_present": plan.state.pilot_failure_present,
        "claim_only_reconciliation_verified": (
            plan.state.claim_only_reconciliation_verified
        ),
        "claim_only_reconciliation_state": plan.state.claim_only_reconciliation_state,
        "selected": selected,
        "eligible": [row.prefix for row in plan.eligible],
        "blocked": list(plan.blocked),
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--evidence-json",
        type=Path,
        help=(
            "Collector-owned evidence JSON inside the canonical repository. "
            "It is mandatory for --launch-next."
        ),
    )
    parser.add_argument(
        "--launch-next",
        action="store_true",
        help="Invoke the dispatcher once for at most one eligible immutable row.",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        args = parse_args(argv)
        verify_canonical_repo()
        rows = load_batch()
        evidence = load_evidence(args.evidence_json)
        plan = make_plan(rows, evidence)
        payload = plan_payload(plan, read_only=not args.launch_next)
        print(json.dumps(payload, sort_keys=True), flush=True)
        if not args.launch_next:
            return 0
        if args.evidence_json is None:
            raise CoordinationError("--launch-next requires --evidence-json")
        if plan.selected is None:
            raise CoordinationError("no row is currently eligible for a one-shot launch")
        if _file_sha256(DISPATCHER) != DISPATCHER_SHA256:
            raise CoordinationError("claim-aware recovery dispatcher fingerprint differs")
        evidence_path = args.evidence_json.resolve(strict=True)
        fresh_evidence = load_evidence(evidence_path)
        if fresh_evidence != evidence:
            raise CoordinationError("transition evidence changed while the launch was planned")
        transition_id = validate_launch_transition(fresh_evidence, plan.selected)
        evidence_sha256 = _file_sha256(evidence_path)
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_launch_selected",
                    "sequence": plan.selected.sequence,
                    "prefix": plan.selected.prefix,
                    "interval": [str(plan.selected.lower), str(plan.selected.upper)],
                    "automatic_retry": False,
                    "maximum_dispatcher_invocations": 1,
                    "transition_id": transition_id,
                    "transition_evidence_sha256": evidence_sha256,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return launch_one(
            plan.selected,
            transition_evidence_json=evidence_path,
            transition_evidence_sha256=evidence_sha256,
        )
    except CoordinationError as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_coordination_blocked",
                    "error": str(exc),
                    "launch_performed": False,
                    "automatic_retry": False,
                },
                sort_keys=True,
            ),
            flush=True,
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
