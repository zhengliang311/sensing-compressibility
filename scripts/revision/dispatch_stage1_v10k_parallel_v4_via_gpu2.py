"""Fail-closed v4 recovery dispatcher for the one certified claim-only interval.

This control-plane wrapper deliberately reuses the immutable parallel-v3 runner
and scientific contract.  It adds exactly one recovery identity, verifies its
immutable local amendment and claim-only ledger, reconciles the corresponding
remote pre-intent claim on every global audit, and moves all late script/CPU/
resource checks before a new transition claim can be created.

The default is a pure preflight.  ``--launch`` retains the v3 rule that any
ambiguity after a claim is consumed is ``UNKNOWN_ACTIVE`` and is never retried.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import posixpath
import re
import shlex
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import dispatch_stage1_v10k_parallel_v3_via_gpu2 as _v3

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
BASE_DISPATCHER = LOCAL_ROOT / "scripts/revision/dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
BASE_DISPATCHER_SHA256 = (
    "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3"
)
APPROVED_BATCH = LOCAL_ROOT / "configs/stage1_v10k_parallel_batch_20260901.csv"
APPROVED_BATCH_SHA256 = (
    "42787f0051b204355e8fc87db6c4bdf0fe8831222031f3b58a331656256ae632"
)
APPROVED_BATCH_ID = "stage1_v10k_parallel_v3_20260901"
RECOVERY_AMENDMENT = (
    LOCAL_ROOT / "configs/stage1_v10k_parallel_recovery_amendment_20260908.json"
)
RECOVERY_AMENDMENT_SHA256 = (
    "e42fe942dfa40bd61d404050e34bb41edb9e2047d2115bdb2a0e7d8a755e4e6f"
)
CLAIM_ONLY_RECONCILIATION = (
    LOCAL_ROOT
    / "logs/stage1_v10k_claim_only_reconciliation_"
    "all4_w10_07500000_07750000_recert_r2_v1.json"
)
CLAIM_ONLY_RECONCILIATION_SHA256 = (
    "bc77eced7d85ea22ad12e02adefd3e9178a8ca4f21e0b7c11094926413b1d33e"
)
CLAIM_ONLY_LEDGER_PAYLOAD_SHA256 = (
    "72f40182bbff3a57249bb113b95a1d77581caf05564f7915f480443c78974a37"
)

TARGET_PREFIX = "all4_w10_07500000_07750000_recert_r3"
TARGET_INTERVAL = (Decimal("0.75"), Decimal("0.775"))
SUPERSEDES_PREFIX = "all4_w10_07500000_07750000_recert_r2"
SUPERSEDES_RUN_ID = "pv3_07500000_07750000_20260901T152801Z_1e962d78"
SUPERSEDES_TRANSITION_ID = (
    "11583e40e4b1796629df96661df8ba1738714885c5c251f0e22f081099281a01"
)
SUPERSEDES_TRANSITION_EVIDENCE_SHA256 = (
    "12a725c2a83ac13423c42d2215df7d66c0efc25ce12b145cfa15b51cbbfde621"
)
SUPERSEDES_TRANSITION_CLAIM_SHA256 = (
    "c5658c876e3f8197b69ad557196d796ea9498071d0262a2dc12c98033cd03208"
)
RECOVERY_DISPOSITION = "pre_intent_claim_consumed_no_scientific_run"
RECOVERY_DEPTH = 1
EVIDENCE_SCHEMA = "stage1_v10k_parallel_v4_evidence_v1"
DISPATCHER_CONTROL_PROTOCOL = "parallel_v4_claim_aware_recovery"

# The runner and all durable runtime records retain their frozen v3 identities.
EXECUTION_PROTOCOL = _v3.EXECUTION_PROTOCOL
RESOURCE_LOCK_PROTOCOL = _v3.RESOURCE_LOCK_PROTOCOL
EXECUTION_POLICY = "bounded_parallel_v3_one_v10k_per_node"

SafetyError = _v3.SafetyError
TransientCpuBusyError = _v3.TransientCpuBusyError
UnknownActiveError = _v3.UnknownActiveError
Result = _v3.Result
Bundle = _v3.Bundle
Session = _v3.Session
ALL_NODES = _v3.ALL_NODES
CPU_NODES = _v3.CPU_NODES
CPU_COUNT = _v3.CPU_COUNT
REMOTE_ROOT = _v3.REMOTE_ROOT
RESULT_DIR = _v3.RESULT_DIR
RUNNER_REL = _v3.RUNNER_REL
REMOTE_PYTHON = _v3.REMOTE_PYTHON
PREFIX_PATTERN = _v3.PREFIX_PATTERN

PREFIX = ""
LOWER = 0.0
UPPER = 0.0
RECOVERY_OF_PREFIX = ""
RECOVERY_OF_RUN_ID = ""
RECOVERY_OF_TRANSITION_ID = ""
BATCH_ID = APPROVED_BATCH_ID
MAX_CONCURRENT_EXECUTIONS = _v3.PILOT_MAX_CONCURRENT_EXECUTIONS
TRANSITION_EVIDENCE_PATH: Path | None = None
TRANSITION_EVIDENCE_SHA256 = ""
TRANSITION_ID = ""
TRANSITION_GENERATION = 0
TRANSITION_EVIDENCE: dict[str, Any] = {}
RECOVERY_CONTRACT: dict[str, Any] = {}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")


def _canonical_repo_file(path: Path, *, label: str) -> Path:
    if path.is_symlink():
        raise SafetyError(f"{label} must not be a symlink")
    try:
        root = LOCAL_ROOT.resolve(strict=True)
        resolved = path.resolve(strict=True)
        resolved.relative_to(root)
    except (OSError, ValueError) as exc:
        raise SafetyError(f"{label} must be an existing file inside the canonical repo") from exc
    if not resolved.is_file():
        raise SafetyError(f"{label} is not a regular file: {resolved}")
    return resolved


def _load_pinned_json(path: Path, expected_sha256: str, *, label: str) -> dict[str, Any]:
    resolved = _canonical_repo_file(path, label=label)
    before = resolved.read_bytes()
    actual = hashlib.sha256(before).hexdigest()
    if actual != expected_sha256:
        raise SafetyError(f"{label} SHA256 differs: {actual} != {expected_sha256}")
    try:
        value = json.loads(before)
    except (UnicodeDecodeError, ValueError) as exc:
        raise SafetyError(f"{label} is not valid UTF-8 JSON") from exc
    if not isinstance(value, dict):
        raise SafetyError(f"{label} JSON root must be an object")
    after = resolved.read_bytes()
    if before != after:
        raise SafetyError(f"{label} changed while being validated")
    return value


def verify_immutable_base() -> None:
    if _sha256(_canonical_repo_file(BASE_DISPATCHER, label="v3 dispatcher")) != (
        BASE_DISPATCHER_SHA256
    ):
        raise SafetyError("immutable v3 dispatcher SHA256 differs")
    if _sha256(_canonical_repo_file(APPROVED_BATCH, label="base batch")) != (
        APPROVED_BATCH_SHA256
    ):
        raise SafetyError("immutable base batch SHA256 differs")


def load_recovery_contract(
    amendment_path: Path,
    amendment_sha256: str,
    ledger_path: Path,
    ledger_sha256: str,
) -> dict[str, Any]:
    """Load and cross-bind the only approved r2-claim -> r3 recovery."""

    verify_immutable_base()
    if amendment_path.resolve(strict=False) != RECOVERY_AMENDMENT.resolve(strict=False):
        raise SafetyError("recovery amendment path is not the pinned path")
    if amendment_sha256 != RECOVERY_AMENDMENT_SHA256:
        raise SafetyError("recovery amendment SHA256 is not approved")
    if ledger_path.resolve(strict=False) != CLAIM_ONLY_RECONCILIATION.resolve(strict=False):
        raise SafetyError("claim-only reconciliation path is not the pinned path")
    if ledger_sha256 != CLAIM_ONLY_RECONCILIATION_SHA256:
        raise SafetyError("claim-only reconciliation SHA256 is not approved")
    amendment = _load_pinned_json(
        amendment_path,
        amendment_sha256,
        label="recovery amendment",
    )
    ledger = _load_pinned_json(
        ledger_path,
        ledger_sha256,
        label="claim-only reconciliation",
    )

    payload_copy = dict(ledger)
    declared_payload_sha256 = payload_copy.pop("ledger_payload_sha256", None)
    recomputed_payload_sha256 = hashlib.sha256(
        _canonical_json_bytes(payload_copy)
    ).hexdigest()
    if (
        declared_payload_sha256 != CLAIM_ONLY_LEDGER_PAYLOAD_SHA256
        or recomputed_payload_sha256 != CLAIM_ONLY_LEDGER_PAYLOAD_SHA256
    ):
        raise SafetyError("claim-only reconciliation payload integrity differs")

    identity = ledger.get("identity")
    claim_evidence = ledger.get("claim_evidence")
    if not isinstance(identity, dict) or not isinstance(claim_evidence, dict):
        raise SafetyError("claim-only reconciliation identity is incomplete")
    expected_identity = {
        "batch_id": APPROVED_BATCH_ID,
        "approved_batch_sha256": APPROVED_BATCH_SHA256,
        "prefix": SUPERSEDES_PREFIX,
        "interval": ["0.75", "0.775"],
        "run_id": SUPERSEDES_RUN_ID,
        "transition_id": SUPERSEDES_TRANSITION_ID,
        "transition_evidence_sha256": SUPERSEDES_TRANSITION_EVIDENCE_SHA256,
        "transition_generation": 1788276273729849400,
        "claimed_node": "node003",
        "claimed_cpu_set": [0, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13],
    }
    if any(identity.get(key) != value for key, value in expected_identity.items()):
        raise SafetyError("claim-only reconciliation identity differs")
    if (
        ledger.get("schema") != "stage1_v10k_claim_only_reconciliation_v1"
        or ledger.get("reconciliation_conclusion") != RECOVERY_DISPOSITION
        or ledger.get("read_only_reconciliation") is not True
        or ledger.get("remote_mutation_performed") is not False
        or ledger.get("automatic_retry_forbidden") is not True
        or ledger.get("original_prefix_reusable") is not False
        or ledger.get("scientific_run_started") is not False
        or ledger.get("scientific_result_published") is not False
        or claim_evidence.get("byte_identical") is not True
        or claim_evidence.get("payload_identical") is not True
        or claim_evidence.get("payload_identity_verified") is not True
    ):
        raise SafetyError("claim-only reconciliation conclusion differs")
    claim = claim_evidence.get("claim")
    index = claim_evidence.get("prefix_index")
    if not isinstance(claim, dict) or not isinstance(index, dict):
        raise SafetyError("claim-only reconciliation durable claim evidence is absent")
    if (
        claim.get("sha256") != SUPERSEDES_TRANSITION_CLAIM_SHA256
        or index.get("sha256") != SUPERSEDES_TRANSITION_CLAIM_SHA256
        or claim.get("raw_base64") != index.get("raw_base64")
        or claim.get("json") != index.get("json")
    ):
        raise SafetyError("claim-only reconciliation claim/index identity differs")

    replacements = amendment.get("logical_replacements")
    if not isinstance(replacements, list) or len(replacements) != 1:
        raise SafetyError("recovery amendment must contain exactly one replacement")
    replacement = replacements[0]
    effective = replacement.get("effective_row") if isinstance(replacement, dict) else None
    supersedes = replacement.get("supersedes") if isinstance(replacement, dict) else None
    if not isinstance(effective, dict) or not isinstance(supersedes, dict):
        raise SafetyError("recovery amendment replacement is incomplete")
    if (
        replacement.get("logical_sequence") != 5
        or effective.get("proposed_prefix") != TARGET_PREFIX
        or effective.get("prefix_revision") != "3"
        or effective.get("lower") != "0.75"
        or effective.get("upper") != "0.775"
        or effective.get("width") != "0.025"
        or effective.get("launch_status") != "planned_recovery_blocked"
        or effective.get("result_status") != "not_started"
        or effective.get("submission_evidence_status") != "provisional_excluded"
        or supersedes.get("prefix") != SUPERSEDES_PREFIX
        or supersedes.get("run_id") != SUPERSEDES_RUN_ID
        or supersedes.get("transition_id") != SUPERSEDES_TRANSITION_ID
        or supersedes.get("transition_evidence_sha256")
        != SUPERSEDES_TRANSITION_EVIDENCE_SHA256
        or supersedes.get("transition_claim_sha256")
        != SUPERSEDES_TRANSITION_CLAIM_SHA256
        or supersedes.get("disposition") != RECOVERY_DISPOSITION
        or supersedes.get("scientific_run_started") is not False
        or supersedes.get("scientific_result_published") is not False
        or supersedes.get("recovery_depth") != RECOVERY_DEPTH
        or amendment.get("base_prefix_permanently_consumed") is not True
        or amendment.get("base_prefix_can_satisfy_scientific_dependencies") is not False
        or amendment.get("scientific_contract_unchanged") is not True
    ):
        raise SafetyError("recovery amendment exact replacement identity differs")

    return {
        "amendment": amendment,
        "ledger": ledger,
        "effective_row": dict(effective),
        "supersedes": dict(supersedes),
        "claim_payload": dict(claim["json"]),
        "claim_path": str(claim["path"]),
        "prefix_index_path": str(index["path"]),
        "claim_size": int(claim["size"]),
    }


def _supersedes_lineage() -> dict[str, Any]:
    if not RECOVERY_CONTRACT:
        raise SafetyError("fixed claim-only recovery contract is not configured")
    return {
        "prefix": SUPERSEDES_PREFIX,
        "run_id": SUPERSEDES_RUN_ID,
        "transition_id": SUPERSEDES_TRANSITION_ID,
        "transition_evidence_sha256": SUPERSEDES_TRANSITION_EVIDENCE_SHA256,
        "transition_claim_sha256": SUPERSEDES_TRANSITION_CLAIM_SHA256,
        "disposition": RECOVERY_DISPOSITION,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "recovery_depth": RECOVERY_DEPTH,
        "reconciliation_ledger_sha256": CLAIM_ONLY_RECONCILIATION_SHA256,
        "recovery_amendment_sha256": RECOVERY_AMENDMENT_SHA256,
    }


def _sync_v3_contract() -> None:
    _v3.PREFIX = PREFIX
    _v3.LOWER = LOWER
    _v3.UPPER = UPPER
    _v3.RECOVERY_OF_PREFIX = RECOVERY_OF_PREFIX
    _v3.RECOVERY_OF_RUN_ID = RECOVERY_OF_RUN_ID
    _v3.BATCH_ID = BATCH_ID
    _v3.MAX_CONCURRENT_EXECUTIONS = MAX_CONCURRENT_EXECUTIONS
    _v3.TRANSITION_EVIDENCE_PATH = TRANSITION_EVIDENCE_PATH
    _v3.TRANSITION_EVIDENCE_SHA256 = TRANSITION_EVIDENCE_SHA256
    _v3.TRANSITION_ID = TRANSITION_ID
    _v3.TRANSITION_GENERATION = TRANSITION_GENERATION
    _v3.TRANSITION_EVIDENCE = dict(TRANSITION_EVIDENCE)


def configure_contract(args: argparse.Namespace) -> None:
    global PREFIX, LOWER, UPPER, RECOVERY_OF_PREFIX, RECOVERY_OF_RUN_ID
    global RECOVERY_OF_TRANSITION_ID, BATCH_ID, RECOVERY_CONTRACT
    global TRANSITION_EVIDENCE_PATH, TRANSITION_EVIDENCE_SHA256
    global TRANSITION_ID, TRANSITION_GENERATION, TRANSITION_EVIDENCE

    RECOVERY_CONTRACT = {}
    TRANSITION_EVIDENCE_PATH = None
    TRANSITION_EVIDENCE_SHA256 = ""
    TRANSITION_ID = ""
    TRANSITION_GENERATION = 0
    TRANSITION_EVIDENCE = {}
    match = PREFIX_PATTERN.fullmatch(args.prefix)
    if match is None:
        raise SafetyError("prefix must be all4_w10_<lower>_<upper>_recert_rN")
    try:
        lower = Decimal(str(args.lower))
        upper = Decimal(str(args.upper))
    except InvalidOperation as exc:
        raise SafetyError("interval endpoints must be finite decimals") from exc
    if (
        args.prefix != TARGET_PREFIX
        or match.group(3) != "3"
        or (lower, upper) != TARGET_INTERVAL
    ):
        raise SafetyError("v4 dispatcher only accepts the exact certified r3 replacement")
    exact_cli = {
        "batch_id": APPROVED_BATCH_ID,
        "recovery_of_prefix": SUPERSEDES_PREFIX,
        "recovery_of_run_id": SUPERSEDES_RUN_ID,
        "recovery_of_transition_id": SUPERSEDES_TRANSITION_ID,
        "recovery_disposition": RECOVERY_DISPOSITION,
        "recovery_depth": RECOVERY_DEPTH,
    }
    if any(getattr(args, key, None) != value for key, value in exact_cli.items()):
        raise SafetyError("r3 supersedes identity is not exact")
    recovery = load_recovery_contract(
        args.recovery_amendment_json,
        args.recovery_amendment_sha256,
        args.claim_only_reconciliation_ledger,
        args.claim_only_reconciliation_ledger_sha256,
    )
    row = recovery["effective_row"]
    required = {
        "cpu_count": "12",
        "memory_gib": "64",
        "watchdog_seconds": "82800",
        "heartbeat_seconds": "300",
        "tol": "1e-9",
        "residual_gate": "1e-7",
        "max_jobs_per_node": "1",
        "eligible_nodes": "node001|node002|node003|node004|node005|node006",
        "parent_reconciliation_status": "pending",
    }
    if any(row.get(key) != value for key, value in required.items()):
        raise SafetyError("r3 scientific/resource contract differs")
    PREFIX = args.prefix
    LOWER = float(lower)
    UPPER = float(upper)
    RECOVERY_OF_PREFIX = args.recovery_of_prefix
    RECOVERY_OF_RUN_ID = args.recovery_of_run_id
    RECOVERY_OF_TRANSITION_ID = args.recovery_of_transition_id
    BATCH_ID = args.batch_id
    RECOVERY_CONTRACT = recovery
    _sync_v3_contract()


_CLAIM_AUDIT_PROCESS_LINE = (
    "process_observation = json.loads(base64.b64decode(sys.argv[7], validate=True))"
)
_CLAIM_AUDIT_PARSE_NEEDLE = _CLAIM_AUDIT_PROCESS_LINE + """
if expected is not None and not isinstance(expected, dict):"""
_CLAIM_AUDIT_PARSE_REPLACEMENT = _CLAIM_AUDIT_PROCESS_LINE + """
consumed = json.loads(base64.b64decode(sys.argv[8], validate=True))
consumed_process_samples = json.loads(base64.b64decode(sys.argv[9], validate=True))
if expected is not None and not isinstance(expected, dict):"""
_CLAIM_AUDIT_SET_NEEDLE = """if set(claims) != set(transitions):
    issue("intent_transition_claim_set_mismatch",
          intent_transition_ids=sorted(transitions), claim_transition_ids=sorted(claims))
if set(indexes) != set(intents):"""
_CLAIM_AUDIT_SET_REPLACEMENT = r"""# One immutable r2 claim/index pair is
# certified as consumed before launch intent.
consumed_errors = []
consumed_transition_id = consumed.get("transition_id")
consumed_prefix = consumed.get("prefix")
consumed_run_id = consumed.get("run_id")
consumed_claim = claims.get(consumed_transition_id)
consumed_index = indexes.get(consumed_prefix)
expected_nodes = {"node%03d" % value for value in range(1, 8)}
if (
    consumed.get("classification") != "certified_pre_intent_claim_consumed"
    or consumed.get("automatic_retry_forbidden") is not True
    or consumed.get("original_prefix_reusable") is not False
    or consumed.get("scientific_run_started") is not False
    or consumed.get("scientific_result_published") is not False
    or not isinstance(consumed_transition_id, str)
    or not hash_pattern.fullmatch(consumed_transition_id)
    or not isinstance(consumed_prefix, str)
    or not prefix_pattern.fullmatch(consumed_prefix)
    or not isinstance(consumed_run_id, str)
    or not run_pattern.fullmatch(consumed_run_id)
):
    consumed_errors.append("certified_consumed_spec_invalid")
if set(consumed_process_samples) != {"sample_0", "sample_1"}:
    consumed_errors.append("consumed_process_samples_incomplete")
else:
    for sample_name in ("sample_0", "sample_1"):
        sample = consumed_process_samples.get(sample_name)
        if (
            not isinstance(sample, dict)
            or set(sample) != expected_nodes
            or any(not isinstance(value, list) for value in sample.values())
            or any(value for value in sample.values())
        ):
            consumed_errors.append("consumed_process_identity_present_" + sample_name)
claim_path = claim_root / (str(consumed_transition_id) + ".json")
index_path = index_root / (str(consumed_prefix) + ".json")
expected_claim_payload = consumed.get("claim_payload")
if (
    consumed_claim is None
    or consumed_index is None
    or consumed_claim.get("path") != str(claim_path)
    or consumed_index.get("path") != str(index_path)
    or consumed_claim.get("sha256") != consumed.get("claim_sha256")
    or consumed_index.get("sha256") != consumed.get("claim_sha256")
    or consumed_claim.get("raw") != consumed_index.get("raw")
    or len(consumed_claim.get("raw", b"")) != consumed.get("claim_size")
    or consumed_claim.get("payload") != expected_claim_payload
    or consumed_index.get("payload") != expected_claim_payload
):
    consumed_errors.append("certified_consumed_claim_index_mismatch")
intent_path = intent_root / (str(consumed_prefix) + ".json")
dispatch_dir = root / ".direct_dispatches/stage1_v10k" / str(consumed_run_id)
run_dir = run_root / str(consumed_run_id)
runtime_claim_dir = root / ".direct_claims/stage1_v10k" / str(consumed_prefix)
if present(intent_path):
    consumed_errors.append("certified_consumed_launch_intent_present")
if present(dispatch_dir):
    consumed_errors.append("certified_consumed_dispatch_directory_present")
if present(run_dir):
    consumed_errors.append("certified_consumed_run_directory_present")
if present(runtime_claim_dir):
    consumed_errors.append("certified_consumed_runtime_claim_present")
result_dir = (
    root / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
    "v10k_slepc_slices_r2"
)
result_matches = []
if result_dir.is_symlink() or not result_dir.is_dir() or not exact_logical_path(result_dir):
    consumed_errors.append("certified_consumed_result_root_invalid")
else:
    try:
        result_matches = sorted(
            item.name for item in result_dir.iterdir()
            if item.name.startswith(str(consumed_prefix))
            or item.name.startswith("." + str(consumed_prefix))
        )
    except OSError as exc:
        consumed_errors.append("certified_consumed_result_root_" + type(exc).__name__)
if result_matches:
    consumed_errors.append("certified_consumed_result_present")
record = {
    "classification": (
        "certified_pre_intent_claim_consumed" if not consumed_errors else "unresolved"
    ),
    "prefix": consumed_prefix,
    "run_id": consumed_run_id,
    "transition_id": consumed_transition_id,
    "claim_sha256": (
        consumed_claim.get("sha256") if isinstance(consumed_claim, dict) else None
    ),
    "launch_intent_present": present(intent_path),
    "dispatch_directory_present": present(dispatch_dir),
    "run_directory_present": present(run_dir),
    "runtime_claim_present": present(runtime_claim_dir),
    "result_matches": result_matches,
    "process_samples": consumed_process_samples,
    "scientific_run_started": False,
    "scientific_result_published": False,
    "automatic_retry_forbidden": True,
    "original_prefix_reusable": False,
    "errors": consumed_errors,
}
records.append(record)
if consumed_errors:
    issue(
        "certified_pre_intent_claim_reconciliation_failed",
        prefix=consumed_prefix,
        run_id=consumed_run_id,
        transition_id=consumed_transition_id,
        details=consumed_errors,
    )
else:
    # Remove only the exact certified pair before enforcing ordinary intent bijection.
    claims.pop(consumed_transition_id)
    indexes.pop(consumed_prefix)

if set(claims) != set(transitions):
    issue("intent_transition_claim_set_mismatch",
          intent_transition_ids=sorted(transitions), claim_transition_ids=sorted(claims))
if set(indexes) != set(intents):"""


def _build_claim_audit_driver() -> str:
    verify_immutable_base()
    driver = _v3.GLOBAL_TRANSITION_CLAIM_AUDIT
    if driver.count(_CLAIM_AUDIT_PARSE_NEEDLE) != 1:
        raise SafetyError("v3 claim-audit argv splice point differs")
    if driver.count(_CLAIM_AUDIT_SET_NEEDLE) != 1:
        raise SafetyError("v3 claim-audit set-closure splice point differs")
    driver = driver.replace(
        _CLAIM_AUDIT_PARSE_NEEDLE,
        _CLAIM_AUDIT_PARSE_REPLACEMENT,
    )
    return driver.replace(
        _CLAIM_AUDIT_SET_NEEDLE,
        _CLAIM_AUDIT_SET_REPLACEMENT,
    )


GLOBAL_TRANSITION_CLAIM_AUDIT = _build_claim_audit_driver()

OLD_IDENTITY_PROCESS_SCAN = r"""
import base64, json, os, sys
identifiers = json.loads(base64.b64decode(sys.argv[1], validate=True))
if (
    not isinstance(identifiers, list)
    or len(identifiers) != 3
    or any(not isinstance(value, str) or not value for value in identifiers)
):
    raise RuntimeError("target identity list is invalid")
matches = []
for entry in os.scandir("/proc"):
    if not entry.name.isdigit():
        continue
    try:
        raw = open(entry.path + "/cmdline", "rb").read()
        argv = [item.decode("utf-8", "replace") for item in raw.split(b"\\0") if item]
    except (FileNotFoundError, PermissionError, ProcessLookupError, OSError):
        continue
    if int(entry.name) != os.getpid() and any(
        identifier in argument for identifier in identifiers for argument in argv
    ):
        matches.append({"pid": int(entry.name), "argv": argv})
print(json.dumps(sorted(matches, key=lambda value: value["pid"]), sort_keys=True))
"""


def claim_only_process_samples(session: Session) -> dict[str, dict[str, list[Any]]]:
    """Take two all-node exact-identity samples for the consumed r2 attempt."""

    encoded = base64.b64encode(
        json.dumps(
            [SUPERSEDES_PREFIX, SUPERSEDES_RUN_ID, SUPERSEDES_TRANSITION_ID],
            separators=(",", ":"),
        ).encode("utf-8")
    ).decode("ascii")
    samples: dict[str, dict[str, list[Any]]] = {}
    for sample_index in range(2):
        sample: dict[str, list[Any]] = {}
        for node in ALL_NODES:
            result = session.node(
                node,
                _v3.python_command(OLD_IDENTITY_PROCESS_SCAN, encoded),
                timeout=60,
            ).require(f"claim-only process sample {sample_index} on {node}")
            try:
                payload = json.loads(result.stdout)
            except (TypeError, ValueError) as exc:
                raise SafetyError(
                    f"claim-only process sample is unreadable on {node}"
                ) from exc
            if not isinstance(payload, list):
                raise SafetyError(f"claim-only process sample is invalid on {node}")
            sample[node] = payload
        samples[f"sample_{sample_index}"] = sample
    return samples


def _consumed_claim_spec() -> dict[str, Any]:
    if not RECOVERY_CONTRACT:
        raise SafetyError("claim-only reconciliation is not configured")
    return {
        "classification": "certified_pre_intent_claim_consumed",
        "prefix": SUPERSEDES_PREFIX,
        "run_id": SUPERSEDES_RUN_ID,
        "transition_id": SUPERSEDES_TRANSITION_ID,
        "claim_sha256": SUPERSEDES_TRANSITION_CLAIM_SHA256,
        "claim_size": RECOVERY_CONTRACT["claim_size"],
        "claim_payload": RECOVERY_CONTRACT["claim_payload"],
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "scientific_run_started": False,
        "scientific_result_published": False,
    }


def global_transition_claim_audit(
    session: Session,
    *,
    allow_current_run_id: str | None = None,
    reconciled_process_observation: dict[str, list[str]],
) -> dict[str, Any]:
    """Close ordinary claims plus the exact certified pre-intent r2 claim."""

    expected = _v3.transition_evidence_run_map()
    if expected is not None and SUPERSEDES_PREFIX in expected:
        raise SafetyError("consumed r2 prefix cannot satisfy current scientific evidence")
    allowed_current: dict[str, str] = {}
    if allow_current_run_id is not None:
        if expected is None:
            raise SafetyError("postlaunch claim audit requires transition evidence")
        if re.fullmatch(
            r"pv3_[0-9]{8}_[0-9]{8}_[0-9]{8}T[0-9]{6}Z_[0-9a-f]{8}",
            allow_current_run_id,
        ) is None:
            raise SafetyError("invalid current run ID for claim audit")
        allowed_current[PREFIX] = allow_current_run_id
    encode = lambda value: base64.b64encode(  # noqa: E731
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).decode("ascii")
    samples = claim_only_process_samples(session)
    result = session.login(
        _v3.python_command(
            GLOBAL_TRANSITION_CLAIM_AUDIT,
            REMOTE_ROOT,
            encode(expected),
            encode(allowed_current),
            _v3.LEGACY_RUN_ID,
            _v3.LEGACY_PREFIX,
            encode(_v3.reconciled_pre_science_spec()),
            encode(reconciled_process_observation),
            encode(_consumed_claim_spec()),
            encode(samples),
        ),
        timeout=90,
    ).require("global transition-claim audit with certified pre-intent claim")
    return _v3.json_output(
        result.stdout,
        "global transition-claim audit with certified pre-intent claim",
    )


def singleton_audit(
    session: Session,
    phase: str,
    *,
    node: str | None = None,
    run_id: str | None = None,
    bundle_dir: str | None = None,
) -> dict[str, Any]:
    """v3 singleton audit with an exact additional claim-only closure."""

    if phase not in {"pre", "post"}:
        raise SafetyError(f"invalid peer-audit phase: {phase}")
    queue, per_node = _v3.queue_snapshot(session)
    v10k_jobs = []
    for line in queue:
        fields = line.split("|", 5)
        if len(fields) >= 3 and _v3.V10K_PATTERN.search(fields[2]):
            v10k_jobs.append(line)
    if v10k_jobs:
        raise SafetyError(f"cluster-wide V10k queue conflict: {v10k_jobs}")
    processes = {candidate: _v3.process_scan(session, candidate) for candidate in ALL_NODES}
    peers = [
        _v3._authorized_peer(session, candidate, lines)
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
        raise SafetyError(f"active peer interval overlaps target [{LOWER}, {UPPER}]: {overlapping}")
    reconciled_processes = _v3.reconciled_pre_science_process_observation(processes)
    intent_audit = _v3.global_parallel_intent_audit(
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
            peer for peer in peers if peer["node"] == node and peer["run_id"] == run_id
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


@dataclass(frozen=True)
class PreparedLaunch:
    run_id: str
    node: str
    cpu_set: tuple[int, ...]
    bundle_dir: str
    runner_sha256: str
    transition_claim_path: str
    transition_claim_payload_sha256: str
    arguments: tuple[str, ...]
    script: str
    script_sha256: str
    script_audit: dict[str, Any]
    preclaim_cpu_state: dict[str, Any]
    preclaim_lock_state: list[dict[str, Any]]
    dispatch_dir: str
    stdout_path: str
    stderr_path: str


_CAPTURED_BUNDLES: dict[int, tuple[Bundle, str]] = {}
_PREPARED_LAUNCHES: dict[str, PreparedLaunch] = {}
install_bundle = _v3.install_bundle


def transition_claim_payload(
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    transition_facts: dict[str, Any],
) -> dict[str, Any]:
    payload = _v3_transition_claim_payload(
        node,
        cpus,
        run_id,
        transition_facts,
    )
    payload["dispatcher_control_protocol"] = DISPATCHER_CONTROL_PROTOCOL
    payload["supersedes"] = _supersedes_lineage()
    return payload


_v3_transition_claim_payload = _v3.transition_claim_payload


def _capture_install_bundle(
    session: Session,
    bundle: Bundle,
) -> tuple[str, dict[str, str]]:
    bundle_dir, installed = install_bundle(session, bundle)
    _CAPTURED_BUNDLES[id(session)] = (bundle, bundle_dir)
    return bundle_dir, installed


def prepare_launch_commit(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    bundle_dir: str,
    transition_claim_path: str,
    transition_claim_payload_sha256: str,
) -> PreparedLaunch:
    """Finish every fallible late audit before any new claim is consumed."""

    cpu_set = ",".join(map(str, cpus))
    dispatch_dir = posixpath.join(
        REMOTE_ROOT,
        ".direct_dispatches/stage1_v10k",
        run_id,
    )
    stdout_path = posixpath.join(dispatch_dir, "supervisor.stdout.log")
    stderr_path = posixpath.join(dispatch_dir, "supervisor.stderr.log")
    runner_path = posixpath.join(bundle_dir, RUNNER_REL.name)
    arguments = _v3.build_runner_arguments(
        node,
        cpus,
        run_id,
        runner_path,
        bundle.runner_sha256,
        transition_claim_path,
        transition_claim_payload_sha256,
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
    script_sha256 = hashlib.sha256(script.encode("utf-8")).hexdigest()
    if "--force" in arguments or "--force" in script:
        raise SafetyError("forbidden --force token appeared in launch contract")
    encoded_script = base64.b64encode(script.encode("utf-8")).decode("ascii")
    result = session.node(
        node,
        _v3.python_command(
            _v3.LAUNCH_SCRIPT_AUDIT,
            encoded_script,
            script_sha256,
        ),
        timeout=60,
    ).require("pre-claim remote launch-script byte-hash and syntax audit")
    script_audit = _v3.json_output(
        result.stdout,
        "pre-claim remote launch-script byte-hash and syntax audit",
    )
    if (
        script_audit.get("sha256") != script_sha256
        or int(script_audit.get("syntax_returncode", -1)) != 0
    ):
        raise SafetyError(f"pre-claim remote launch-script audit differs: {script_audit}")
    cpu_state = _v3.selected_cpu_recheck(session, node, cpus)
    lock_state = _v3.resource_lock_audit(
        session,
        node,
        node,
        cpus,
        expected_available=True,
    )
    return PreparedLaunch(
        run_id=run_id,
        node=node,
        cpu_set=cpus,
        bundle_dir=bundle_dir,
        runner_sha256=bundle.runner_sha256,
        transition_claim_path=transition_claim_path,
        transition_claim_payload_sha256=transition_claim_payload_sha256,
        arguments=tuple(arguments),
        script=script,
        script_sha256=script_sha256,
        script_audit=script_audit,
        preclaim_cpu_state=cpu_state,
        preclaim_lock_state=lock_state,
        dispatch_dir=dispatch_dir,
        stdout_path=stdout_path,
        stderr_path=stderr_path,
    )


def _create_precomputed_transition_claim(
    session: Session,
    node: str,
    payload: dict[str, Any],
    payload_bytes: bytes,
    payload_sha256: str,
) -> dict[str, Any]:
    """Consume the exact claim bytes whose final launch script was pre-audited."""

    path = str(payload["transition_claim_path"])
    prefix_index_path = str(payload["transition_claim_prefix_index_path"])
    if hashlib.sha256(payload_bytes).hexdigest() != payload_sha256:
        raise SafetyError("precomputed transition-claim SHA256 differs")
    encoded = base64.b64encode(payload_bytes).decode("ascii")
    try:
        result = session.node(
            node,
            _v3.python_command(
                _v3.TRANSITION_CLAIM,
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
                _v3.python_command(
                    _v3.TRANSITION_CLAIM_READ,
                    path,
                    prefix_index_path,
                ),
                timeout=60,
            ).require("transition-claim reconciliation")
            observed = _v3.json_output(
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
                f"already consumed; automatic retry is forbidden: {observed}"
            )
        raise SafetyError(
            "transition claim was not created and is absent; a new evidence generation is "
            f"required: rc={result.returncode} stderr={result.stderr!r}"
        )
    try:
        created = _v3.json_output(result.stdout, "exclusive transition-claim creation")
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


def _create_transition_claim_after_preparation(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    transition_facts: dict[str, Any],
) -> dict[str, Any]:
    captured = _CAPTURED_BUNDLES.get(id(session))
    if captured is None:
        raise SafetyError("installed bundle identity is unavailable before transition claim")
    bundle, bundle_dir = captured
    payload = transition_claim_payload(node, cpus, run_id, transition_facts)
    payload_bytes = (json.dumps(payload, sort_keys=True) + "\n").encode("utf-8")
    payload_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    prepared = prepare_launch_commit(
        session,
        node,
        cpus,
        run_id,
        bundle,
        bundle_dir,
        str(payload["transition_claim_path"]),
        payload_sha256,
    )
    # This is the first durable mutation in this function.  Any failure above
    # leaves both the transition-ID claim and prefix index absent.
    claim = _create_precomputed_transition_claim(
        session,
        node,
        payload,
        payload_bytes,
        payload_sha256,
    )
    _PREPARED_LAUNCHES[run_id] = prepared
    return claim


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
    """Create the ordinary v3 intent with exact v4 recovery lineage attached."""

    claim_payload = transition_claim.get("payload")
    if (
        not isinstance(claim_payload, dict)
        or claim_payload.get("supersedes") != _supersedes_lineage()
        or claim_payload.get("dispatcher_control_protocol")
        != DISPATCHER_CONTROL_PROTOCOL
    ):
        raise SafetyError("transition claim does not carry exact v4 supersedes lineage")
    path = posixpath.join(
        REMOTE_ROOT,
        ".direct_launch_intents/stage1_v10k",
        f"{PREFIX}.json",
    )
    payload = {
        "state": "LAUNCH_INTENT",
        "created_at_utc": _v3.now(),
        "run_id": run_id,
        "recovery_of_prefix": RECOVERY_OF_PREFIX,
        "recovery_of_run_id": RECOVERY_OF_RUN_ID,
        "recovery_of_transition_id": RECOVERY_OF_TRANSITION_ID,
        "recovery_disposition": RECOVERY_DISPOSITION,
        "recovery_depth": RECOVERY_DEPTH,
        "recovery_amendment_sha256": RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (
            CLAIM_ONLY_RECONCILIATION_SHA256
        ),
        "dispatcher_control_protocol": DISPATCHER_CONTROL_PROTOCOL,
        "supersedes": _supersedes_lineage(),
        "batch_id": BATCH_ID,
        "approved_batch_sha256": APPROVED_BATCH_SHA256,
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "transition_claim_path": transition_claim["path"],
        "transition_claim_prefix_index_path": transition_claim["prefix_index_path"],
        "transition_claim_payload_sha256": transition_claim["payload_sha256"],
        "execution_policy": EXECUTION_POLICY,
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
        "selection_policy": _v3.SELECTION_POLICY,
    }
    encoded = base64.b64encode(
        (json.dumps(payload, sort_keys=True) + "\n").encode("utf-8")
    ).decode("ascii")
    result = session.node(
        node,
        _v3.python_command(_v3.LAUNCH_INTENT, path, encoded),
        timeout=60,
    ).require("exclusive v4 recovery launch-intent creation")
    created = _v3.json_output(
        result.stdout,
        "exclusive v4 recovery launch-intent creation",
    )
    if created.get("created") is not True or created.get("payload") != payload:
        raise SafetyError(f"v4 recovery launch-intent identity differs: {created}")
    return {"path": path, "payload": payload}


def _launch_direct_from_prepared(
    session: Session,
    node: str,
    cpus: tuple[int, ...],
    run_id: str,
    bundle: Bundle,
    bundle_dir: str,
    transition_claim: dict[str, Any],
) -> dict[str, Any]:
    prepared = _PREPARED_LAUNCHES.get(run_id)
    if (
        prepared is None
        or prepared.node != node
        or prepared.cpu_set != cpus
        or prepared.bundle_dir != bundle_dir
        or prepared.runner_sha256 != bundle.runner_sha256
        or prepared.transition_claim_path != transition_claim.get("path")
        or prepared.transition_claim_payload_sha256
        != transition_claim.get("payload_sha256")
    ):
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE because pre-claim launch preparation identity differs; "
            "automatic retry is forbidden"
        )
    arguments = list(prepared.arguments)
    script = prepared.script
    launch_script_sha256 = prepared.script_sha256
    try:
        intent = create_launch_intent(
            session,
            node,
            cpus,
            run_id,
            bundle,
            launch_script_sha256,
            prepared.preclaim_cpu_state,
            prepared.preclaim_lock_state,
            transition_claim,
        )
    except (Exception, KeyboardInterrupt) as exc:
        reconciliation = _v3.reconcile_unknown_launch(session, node, run_id)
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
        reconciliation = _v3.reconcile_unknown_launch(session, node, run_id)
        raise UnknownActiveError(
            "UNKNOWN_ACTIVE after exclusive launch intent; automatic retry is forbidden; "
            f"run_id={run_id}; reconciliation={reconciliation}"
        ) from exc
    _PREPARED_LAUNCHES.pop(run_id, None)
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
        "dispatch_dir": prepared.dispatch_dir,
        "bundle_dir": bundle_dir,
        "launch_script_sha256": launch_script_sha256,
        "remote_launch_script_audit": prepared.script_audit,
        "preintent_cpu_state": prepared.preclaim_cpu_state,
        "preintent_lock_state": prepared.preclaim_lock_state,
        "transition_id": TRANSITION_ID,
        "transition_evidence_sha256": TRANSITION_EVIDENCE_SHA256,
        "transition_generation": TRANSITION_GENERATION,
        "transition_claim": transition_claim,
        "launch_intent": intent,
        "supersedes": _supersedes_lineage(),
        "late_checks_completed_before_claim": True,
    }


def load_transition_context(
    evidence_path: Path,
    expected_sha256: str,
) -> dict[str, Any]:
    """Recompute the amendment-aware v4 plan from the exact evidence bytes."""

    if re.fullmatch(r"[0-9a-f]{64}", expected_sha256) is None:
        raise SafetyError("transition evidence SHA256 must be lowercase hexadecimal")
    resolved = _canonical_repo_file(evidence_path, label="transition evidence")
    before = resolved.read_bytes()
    if hashlib.sha256(before).hexdigest() != expected_sha256:
        raise SafetyError("transition evidence SHA256 differs")
    try:
        parsed = json.loads(before)
    except (UnicodeDecodeError, ValueError) as exc:
        raise SafetyError("transition evidence is not valid UTF-8 JSON") from exc
    if not isinstance(parsed, dict) or parsed.get("schema") != EVIDENCE_SCHEMA:
        raise SafetyError("transition evidence is not the v4 evidence schema")
    if (
        parsed.get("recovery_amendment_sha256") != RECOVERY_AMENDMENT_SHA256
        or parsed.get("claim_only_reconciliation_ledger_sha256")
        != CLAIM_ONLY_RECONCILIATION_SHA256
    ):
        raise SafetyError("transition evidence recovery fingerprints differ")
    try:
        import run_stage1_v10k_parallel_batch_v4 as coordinator

        rows = coordinator.load_batch(
            APPROVED_BATCH,
            amendment_path=RECOVERY_AMENDMENT,
            ledger_path=CLAIM_ONLY_RECONCILIATION,
        )
        evidence = coordinator.load_evidence(resolved)
        plan = coordinator.make_plan(rows, evidence)
    except Exception as exc:
        raise SafetyError(f"v4 coordinator rejected transition evidence: {exc}") from exc
    after = resolved.read_bytes()
    if before != after or hashlib.sha256(after).hexdigest() != expected_sha256:
        raise SafetyError("transition evidence changed while being validated")
    if evidence != parsed:
        raise SafetyError("v4 coordinator did not parse the exact evidence bytes")
    selected = plan.selected
    if (
        selected is None
        or selected.prefix != TARGET_PREFIX
        or (selected.lower, selected.upper) != TARGET_INTERVAL
        or int(selected.sequence) != 5
    ):
        raise SafetyError("v4 evidence did not select the exact r3 replacement")
    try:
        transition_id = coordinator.validate_launch_transition(evidence, selected)
    except Exception as exc:
        raise SafetyError(f"v4 coordinator rejected the single-use transition: {exc}") from exc
    expected_supersedes = _supersedes_lineage()
    transition = evidence.get("transition")
    observed_supersedes = (
        transition.get("supersedes") if isinstance(transition, dict) else None
    )
    if (
        not isinstance(transition, dict)
        or not isinstance(observed_supersedes, dict)
        or set(observed_supersedes) != set(expected_supersedes)
        or observed_supersedes != expected_supersedes
    ):
        raise SafetyError("v4 transition supersedes lineage differs")
    capacity = int(plan.state.capacity)
    if capacity != _v3.PILOT_MAX_CONCURRENT_EXECUTIONS:
        raise SafetyError("r3 recovery must remain in three-slot pilot capacity")
    generation = evidence.get("generation")
    if type(generation) is not int or generation <= 0:
        raise SafetyError("transition evidence generation is invalid")
    return {
        "path": resolved,
        "sha256": expected_sha256,
        "transition_id": transition_id,
        "generation": generation,
        "capacity": capacity,
        "evidence": dict(evidence),
        "selected_sequence": 5,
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
    _sync_v3_contract()


def revalidate_transition_context() -> dict[str, Any]:
    if TRANSITION_EVIDENCE_PATH is None or not TRANSITION_EVIDENCE_SHA256:
        raise SafetyError("launch transition context is absent")
    fresh = load_transition_context(
        TRANSITION_EVIDENCE_PATH,
        TRANSITION_EVIDENCE_SHA256,
    )
    if (
        fresh["transition_id"],
        fresh["generation"],
        fresh["capacity"],
        fresh["evidence"],
    ) != (
        TRANSITION_ID,
        TRANSITION_GENERATION,
        MAX_CONCURRENT_EXECUTIONS,
        TRANSITION_EVIDENCE,
    ):
        raise SafetyError("launch transition identity changed after initial validation")
    return fresh


@contextmanager
def _patched_v3_runtime() -> Iterator[None]:
    replacements = {
        "singleton_audit": singleton_audit,
        "global_transition_claim_audit": global_transition_claim_audit,
        "install_bundle": _capture_install_bundle,
        "transition_claim_payload": transition_claim_payload,
        "create_transition_claim": _create_transition_claim_after_preparation,
        "launch_direct": _launch_direct_from_prepared,
        "revalidate_transition_context": revalidate_transition_context,
    }
    originals = {name: getattr(_v3, name) for name in replacements}
    try:
        for name, value in replacements.items():
            setattr(_v3, name, value)
        yield
    finally:
        for name, value in originals.items():
            setattr(_v3, name, value)


def execute(launch: bool) -> int:
    """Run the pinned v3 engine with only the reviewed v4 safety substitutions."""

    verify_immutable_base()
    if not RECOVERY_CONTRACT:
        raise SafetyError("r3 recovery contract is not configured")
    _CAPTURED_BUNDLES.clear()
    _PREPARED_LAUNCHES.clear()
    _sync_v3_contract()
    _v3.emit(
        "claim_only_recovery_control_ok",
        dispatcher_control_protocol=DISPATCHER_CONTROL_PROTOCOL,
        target_prefix=TARGET_PREFIX,
        target_interval=[str(value) for value in TARGET_INTERVAL],
        supersedes=_supersedes_lineage(),
        launch_requested=launch,
    )
    try:
        with _patched_v3_runtime():
            return int(_v3.execute(launch))
    finally:
        _CAPTURED_BUNDLES.clear()
        _PREPARED_LAUNCHES.clear()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--lower", required=True, type=float)
    parser.add_argument("--upper", required=True, type=float)
    parser.add_argument("--batch-id", default=APPROVED_BATCH_ID)
    parser.add_argument("--recovery-of-prefix", default=SUPERSEDES_PREFIX)
    parser.add_argument("--recovery-of-run-id", default=SUPERSEDES_RUN_ID)
    parser.add_argument(
        "--recovery-of-transition-id",
        default=SUPERSEDES_TRANSITION_ID,
    )
    parser.add_argument("--recovery-disposition", default=RECOVERY_DISPOSITION)
    parser.add_argument("--recovery-depth", default=RECOVERY_DEPTH, type=int)
    parser.add_argument(
        "--recovery-amendment-json",
        type=Path,
        default=RECOVERY_AMENDMENT,
    )
    parser.add_argument(
        "--recovery-amendment-sha256",
        default=RECOVERY_AMENDMENT_SHA256,
    )
    parser.add_argument(
        "--claim-only-reconciliation-ledger",
        type=Path,
        default=CLAIM_ONLY_RECONCILIATION,
    )
    parser.add_argument(
        "--claim-only-reconciliation-ledger-sha256",
        default=CLAIM_ONLY_RECONCILIATION_SHA256,
    )
    parser.add_argument("--transition-evidence-json", type=Path)
    parser.add_argument("--transition-evidence-sha256", default="")
    parser.add_argument(
        "--launch",
        action="store_true",
        help="Launch once after all preflight and pre-claim commit checks pass.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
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
