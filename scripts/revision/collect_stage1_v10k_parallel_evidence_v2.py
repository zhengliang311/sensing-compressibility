"""Read-only evidence collector for the Stage 1 claim-aware r3 recovery.

The scientific/run inventory is delegated to the frozen parallel-v3 collector.
This layer binds that inventory to the fixed recovery amendment, independently
rechecks the durable claim-only r2 state through the v4 dispatcher audit, and
emits the v4 coordinator schema.  The default command is read-only.  A
single-use transition JSON is created only with both ``--write-selected-prefix``
and ``--output``; the target is created with O_EXCL and is never overwritten.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import stat
import sys
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

LOCAL_ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
REVISION_DIR = LOCAL_ROOT / "scripts" / "revision"
BASE_COLLECTOR_PATH = REVISION_DIR / "collect_stage1_v10k_parallel_evidence_v1.py"
BASE_COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v3.py"
BASE_DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v4.py"
DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v4_via_gpu2.py"
COLLECTOR_SCHEMA = "stage1_v10k_parallel_v4_collector_v2"
CLAIM_AUDIT_SCHEMA = "stage1_v10k_claim_only_live_audit_v1"
EXPECTED_DEPENDENCY_SHA256 = {
    "base_collector": "21ee873a52a70e4191e9fac706556962af4b3467aaab6577e4b37f0762f3f606",
    "base_coordinator": "284948c1a3d540bd76511c8ee0072f698fd4f692b325ee8dcbe46a787399d0dd",
    "base_dispatcher": "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3",
    "coordinator": "4502adfc8225054dd01edf3ff4433ebba6d68140d39770d1eeaf5437638ed0da",
    "dispatcher": "d38ff6c0c2f3f62bcf5b668b14a3cc3bdc81b98870a9e27f9a69444efaa9cf3c",
}
DEPENDENCY_PATHS = {
    "base_collector": BASE_COLLECTOR_PATH,
    "base_coordinator": BASE_COORDINATOR_PATH,
    "base_dispatcher": BASE_DISPATCHER_PATH,
    "coordinator": COORDINATOR_PATH,
    "dispatcher": DISPATCHER_PATH,
}


class DependencyIdentityError(RuntimeError):
    """A local executable dependency differs before any untrusted import."""


def _dependency_source(label: str, path: Path) -> tuple[Path, bytes]:
    expected = EXPECTED_DEPENDENCY_SHA256[label]
    canonical_revision = REVISION_DIR.resolve(strict=True)
    if path.is_symlink():
        raise DependencyIdentityError(f"{label} dependency is a symlink")
    resolved = path.resolve(strict=True)
    if os.path.normcase(str(resolved)) != os.path.normcase(str(Path(os.path.abspath(path)))):
        raise DependencyIdentityError(f"{label} dependency traverses a symlink")
    try:
        resolved.relative_to(canonical_revision)
    except ValueError as exc:
        raise DependencyIdentityError(
            f"{label} dependency is outside the canonical revision directory"
        ) from exc
    marker = sys.modules.get("stage1_v5_secure_runtime")
    if marker is not None:
        sources = getattr(marker, "project_sources", None)
        payload = sources.get(resolved) if isinstance(sources, Mapping) else None
        if not isinstance(payload, bytes):
            raise DependencyIdentityError(f"{label} sealed source is missing")
    else:
        descriptor = os.open(
            resolved,
            os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
        )
        try:
            before = os.fstat(descriptor)
            if not stat.S_ISREG(before.st_mode):
                raise DependencyIdentityError(f"{label} dependency is not regular")
            chunks: list[bytes] = []
            while chunk := os.read(descriptor, 1024 * 1024):
                chunks.append(chunk)
            after = os.fstat(descriptor)
        finally:
            os.close(descriptor)
        payload = b"".join(chunks)
        if (after.st_dev, after.st_ino, after.st_size) != (
            before.st_dev,
            before.st_ino,
            before.st_size,
        ) or len(payload) != before.st_size:
            raise DependencyIdentityError(f"{label} dependency changed while reading")
    actual = hashlib.sha256(payload).hexdigest()
    if actual != expected:
        raise DependencyIdentityError(
            f"{label} dependency fingerprint differs: {actual} != {expected}"
        )
    return resolved, payload


def verify_dependency_identities() -> dict[str, str]:
    """Hash every transitive executable dependency before loading any of them."""

    observed: dict[str, str] = {}
    for label, path in DEPENDENCY_PATHS.items():
        _resolved, payload = _dependency_source(label, path)
        observed[label] = hashlib.sha256(payload).hexdigest()
    return observed


def _load_module(name: str, path: Path) -> ModuleType:
    labels = [label for label, candidate in DEPENDENCY_PATHS.items() if candidate == path]
    if len(labels) != 1:
        raise DependencyIdentityError(f"unreviewed project module path: {path}")
    resolved, source = _dependency_source(labels[0], path)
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


# This stdlib-only check runs before any project module is imported or executed.
DEPENDENCY_SHA256 = verify_dependency_identities()

BASE = _load_module("stage1_v10k_parallel_collector_v1_for_v2", BASE_COLLECTOR_PATH)
COORDINATOR = _load_module("stage1_v10k_parallel_coordinator_v4_for_collector", COORDINATOR_PATH)
BASE.COORDINATOR = COORDINATOR

CollectionError = BASE.CollectionError
SnapshotProvider = BASE.SnapshotProvider
LedgerSnapshot = BASE.LedgerSnapshot
BoundaryReviewLedger = BASE.BoundaryReviewLedger
HostKeyPins = BASE.HostKeyPins
load_collection_ledger = BASE.load_collection_ledger
load_boundary_review_ledger = BASE.load_boundary_review_ledger
load_host_key_pins = BASE.load_host_key_pins
write_o_excl_json = BASE.write_o_excl_json
canonical_digest = BASE.canonical_digest
sha256_file = BASE.sha256_file
utc_text = BASE.utc_text
utc_now = BASE.utc_now


def load_base_dispatcher() -> ModuleType:
    """Revalidate the frozen v3 dependency immediately before lazy execution."""

    verify_dependency_identities()
    return BASE._load_module(
        "stage1_v10k_parallel_dispatcher_for_collector",
        BASE_DISPATCHER_PATH,
    )


def base_provider_factory() -> SnapshotProvider:
    """Construct the base read-only provider with a verified dispatcher loader."""

    verify_dependency_identities()
    return BASE.LiveSnapshotProvider(dispatcher_loader=load_base_dispatcher)


def load_dispatcher() -> ModuleType:
    """Load the recovery dispatcher lazily; importing this collector opens no SSH session."""

    verify_dependency_identities()
    return _load_module("stage1_v10k_parallel_dispatcher_v4_for_collector", DISPATCHER_PATH)


def _require_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise CollectionError(f"{label} must be an object")
    return value


def _claim_only_audit_record(audit: Mapping[str, Any]) -> Mapping[str, Any]:
    if audit.get("unresolved") != []:
        raise CollectionError("claim-only live audit contains unresolved state")
    records = audit.get("records")
    if not isinstance(records, list):
        raise CollectionError("claim-only live audit records are invalid")
    matching = [
        record
        for record in records
        if isinstance(record, Mapping) and record.get("prefix") == COORDINATOR.CONSUMED_PREFIX
    ]
    if len(matching) != 1:
        raise CollectionError("claim-only live audit has no unique consumed-prefix record")
    record = matching[0]
    if not (
        record.get("classification") == "certified_pre_intent_claim_consumed"
        and record.get("run_id") == COORDINATOR.CONSUMED_RUN_ID
        and record.get("transition_id") == COORDINATOR.CONSUMED_TRANSITION_ID
        and record.get("claim_sha256") == COORDINATOR.CONSUMED_CLAIM_SHA256
        and record.get("launch_intent_present") is False
        and record.get("dispatch_directory_present") is False
        and record.get("run_directory_present") is False
        and record.get("runtime_claim_present") is False
        and record.get("result_matches") == []
        and record.get("scientific_run_started") is False
        and record.get("scientific_result_published") is False
        and record.get("automatic_retry_forbidden") is True
        and record.get("original_prefix_reusable") is False
        and record.get("errors") == []
    ):
        raise CollectionError("claim-only live audit record differs from the fixed closure")
    samples = record.get("process_samples")
    if not isinstance(samples, Mapping) or set(samples) != {"sample_0", "sample_1"}:
        raise CollectionError("claim-only live audit process samples are incomplete")
    for sample in samples.values():
        if not isinstance(sample, Mapping) or set(sample) != set(BASE.ALL_NODES):
            raise CollectionError("claim-only live audit does not cover all seven nodes")
        if any(value != [] for value in sample.values()):
            raise CollectionError("claim-only live audit found an old-identity process")
    return record


def validate_claim_only_live_audit(snapshot: Mapping[str, Any]) -> Mapping[str, Any]:
    audit = _require_mapping(
        snapshot.get("claim_only_transition_audit"),
        "claim-only live transition audit",
    )
    record = _claim_only_audit_record(audit)
    declared = snapshot.get("claim_only_transition_audit_sha256")
    actual = canonical_digest(audit)
    if declared != actual:
        raise CollectionError("claim-only live transition audit digest differs")
    return record


class LiveSnapshotProvider:
    """Add an exact live claim audit to the frozen read-only inventory."""

    def __init__(
        self,
        base_provider_factory: Callable[[], SnapshotProvider] = base_provider_factory,
        dispatcher_loader: Callable[[], ModuleType] = load_dispatcher,
    ) -> None:
        self._base_provider_factory = base_provider_factory
        self._dispatcher_loader = dispatcher_loader

    def collect(self) -> Mapping[str, Any]:
        # Recheck immediately before any provider construction or SSH session.
        verify_dependency_identities()
        snapshot = dict(self._base_provider_factory().collect())
        dispatcher = self._dispatcher_loader()
        try:
            dispatcher.RECOVERY_CONTRACT = dispatcher.load_recovery_contract(
                dispatcher.RECOVERY_AMENDMENT,
                dispatcher.RECOVERY_AMENDMENT_SHA256,
                dispatcher.CLAIM_ONLY_RECONCILIATION,
                dispatcher.CLAIM_ONLY_RECONCILIATION_SHA256,
            )
            with dispatcher.Session() as session:
                process_scans = {
                    node: dispatcher._v3.process_scan(session, node)
                    for node in dispatcher.ALL_NODES
                }
                reconciled = dispatcher._v3.reconciled_pre_science_process_observation(
                    process_scans
                )
                audit = dispatcher.global_transition_claim_audit(
                    session,
                    reconciled_process_observation=reconciled,
                )
        except CollectionError:
            raise
        except Exception as exc:
            raise CollectionError(
                f"claim-only live read-only audit failed: {type(exc).__name__}: {exc}"
            ) from exc
        snapshot["claim_only_transition_audit"] = audit
        snapshot["claim_only_transition_audit_sha256"] = canonical_digest(audit)
        snapshot["claim_only_transition_audit_collected_at_utc"] = utc_text(utc_now())
        validate_claim_only_live_audit(snapshot)
        return snapshot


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
    """Build strict v4 evidence from the read-only inventory and claim audit."""

    claim_record = validate_claim_only_live_audit(snapshot)
    fixed_rows = COORDINATOR.load_batch()
    if tuple(rows) != fixed_rows:
        raise CollectionError("collector rows differ from the fixed effective batch")
    evidence = BASE.build_evidence(
        snapshot,
        rows,
        ledger,
        root=root,
        host_key_pins=host_key_pins,
        boundary_reviews=boundary_reviews,
        generated_at=generated_at,
        generation=generation,
    )
    evidence.update(
        {
            "schema": COORDINATOR.EVIDENCE_SCHEMA,
            "batch_id": COORDINATOR.BATCH_ID,
            "base_batch_id": COORDINATOR.BASE_BATCH_ID,
            "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
            "recovery_amendment_sha256": COORDINATOR.RECOVERY_AMENDMENT_SHA256,
            "claim_only_reconciliation_ledger_sha256": (
                COORDINATOR.CLAIM_RECONCILIATION_LEDGER_SHA256
            ),
            "claim_only_reconciliation_ledger_payload_sha256": (
                COORDINATOR.CLAIM_RECONCILIATION_PAYLOAD_SHA256
            ),
            "dispatcher_sha256": COORDINATOR.DISPATCHER_SHA256,
            "consumed_pre_intent_claims": {
                COORDINATOR.CONSUMED_PREFIX: copy.deepcopy(
                    COORDINATOR.expected_consumed_pre_intent_claim()
                )
            },
        }
    )
    collector = dict(_require_mapping(evidence.get("collector"), "collector evidence"))
    collector.update(
        {
            "schema": COLLECTOR_SCHEMA,
            "script_path": str(Path(__file__).resolve(strict=True)),
            "script_sha256": sha256_file(Path(__file__).resolve(strict=True)),
            "claim_only_live_audit_schema": CLAIM_AUDIT_SCHEMA,
            "claim_only_live_audit": copy.deepcopy(
                dict(
                    _require_mapping(
                        snapshot["claim_only_transition_audit"],
                        "claim-only live transition audit",
                    )
                )
            ),
            "claim_only_live_audit_sha256": snapshot["claim_only_transition_audit_sha256"],
            "claim_only_live_audit_record": copy.deepcopy(dict(claim_record)),
        }
    )
    evidence["collector"] = collector
    verified, state = COORDINATOR.validate_claim_only_reconciliation(evidence)
    if not verified:
        raise CollectionError(state)
    return evidence


def authorize_selected_transition(
    evidence: Mapping[str, Any],
    rows: Sequence[Any],
    selected_prefix: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Any]:
    """Bind one fresh transition to the exact selected r3 recovery row."""

    plan = COORDINATOR.make_plan(rows, evidence)
    selected = plan.selected
    if selected is None:
        raise CollectionError("coordinator has no eligible selected row")
    if selected_prefix != selected.prefix or selected.prefix != COORDINATOR.RECOVERY_PREFIX:
        raise CollectionError("requested prefix is not the exact selected r3 recovery")
    collector = _require_mapping(evidence.get("collector"), "collector evidence")
    snapshot_sha256 = collector.get("snapshot_sha256")
    if (
        not isinstance(snapshot_sha256, str)
        or COORDINATOR.HASH_PATTERN.fullmatch(snapshot_sha256) is None
    ):
        raise CollectionError("collector snapshot hash is invalid")
    generation = evidence.get("generation")
    if type(generation) is not int or generation <= 0:
        raise CollectionError("evidence generation is invalid")
    supersedes = COORDINATOR.expected_transition_supersedes()
    transition_material = {
        "snapshot_sha256": snapshot_sha256,
        "generation": generation,
        "prefix": selected.prefix,
        "interval": [str(selected.lower), str(selected.upper)],
        "batch_id": COORDINATOR.BATCH_ID,
        "base_batch_id": COORDINATOR.BASE_BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
        "recovery_amendment_sha256": COORDINATOR.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (COORDINATOR.CLAIM_RECONCILIATION_LEDGER_SHA256),
        "supersedes": supersedes,
    }
    transition_id = canonical_digest(transition_material)
    authorized = copy.deepcopy(dict(evidence))
    authorized["transition"] = {
        "transition_id": transition_id,
        "state": COORDINATOR.TRANSITION_STATE,
        "batch_id": COORDINATOR.BATCH_ID,
        "base_batch_id": COORDINATOR.BASE_BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
        "recovery_amendment_sha256": COORDINATOR.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (COORDINATOR.CLAIM_RECONCILIATION_LEDGER_SHA256),
        "evidence_generation": generation,
        "prefix": selected.prefix,
        "interval": [str(selected.lower), str(selected.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": supersedes,
        "derivation": transition_material,
    }
    try:
        COORDINATOR.validate_launch_transition(authorized, selected, now=now)
    except COORDINATOR.CoordinationError as exc:
        raise CollectionError(f"coordinator rejected generated transition: {exc}") from exc
    return authorized, selected


def plan_payload(evidence: Mapping[str, Any], plan: Any) -> dict[str, Any]:
    selected = None
    if plan.selected is not None:
        selected = {
            "prefix": plan.selected.prefix,
            "interval": [str(plan.selected.lower), str(plan.selected.upper)],
            "sequence": plan.selected.sequence,
        }
    collector = _require_mapping(evidence.get("collector"), "collector evidence")
    run_diagnostics: dict[str, dict[str, Any]] = {}
    runs = evidence.get("runs")
    if isinstance(runs, Mapping):
        for prefix, raw_record in sorted(runs.items()):
            if not isinstance(prefix, str) or not isinstance(raw_record, Mapping):
                continue
            diagnostic: dict[str, Any] = {
                key: copy.deepcopy(raw_record.get(key))
                for key in (
                    "state",
                    "unknown_active",
                    "run_id",
                    "interval",
                    "observed_state",
                    "diagnostic",
                    "terminal_record_sha256",
                )
                if key in raw_record
            }
            remote = raw_record.get("remote_observation")
            if isinstance(remote, Mapping):
                for label in ("exit", "complete", "published"):
                    container = remote.get(label)
                    if isinstance(container, Mapping):
                        diagnostic[label] = copy.deepcopy(container.get("value"))
                log_components = remote.get("log_components")
                if isinstance(log_components, Mapping):
                    diagnostic["stderr_files"] = {
                        label: copy.deepcopy(log_components.get(label))
                        for label in ("solver_stderr", "supervisor_stderr")
                        if label in log_components
                    }
            run_diagnostics[prefix] = diagnostic
    return {
        "event": "stage1_v10k_claim_aware_evidence_plan",
        "read_only": True,
        "write_performed": False,
        "batch_id": COORDINATOR.BATCH_ID,
        "generation": evidence.get("generation"),
        "snapshot_sha256": collector.get("snapshot_sha256"),
        "claim_only_live_audit_sha256": collector.get("claim_only_live_audit_sha256"),
        "claim_only_reconciliation_verified": (plan.state.claim_only_reconciliation_verified),
        "claim_only_reconciliation_state": plan.state.claim_only_reconciliation_state,
        "legacy_state": plan.state.legacy_state,
        "legacy_ready": plan.state.legacy_ready,
        "active_count": plan.state.active_count,
        "capacity": plan.state.capacity,
        "pilot_released": plan.state.pilot_released,
        "selected": selected,
        "eligible": [row.prefix for row in plan.eligible],
        "blocked": list(plan.blocked),
        "run_diagnostics": run_diagnostics,
    }


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collection-ledger", type=Path)
    parser.add_argument("--boundary-review-ledger", type=Path)
    parser.add_argument("--host-key-pins", type=Path)
    parser.add_argument("--write-selected-prefix")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    *,
    provider_factory: Callable[[], SnapshotProvider] = LiveSnapshotProvider,
) -> int:
    try:
        args = parse_args(argv)
        if (args.write_selected_prefix is None) != (args.output is None):
            raise CollectionError("--write-selected-prefix and --output must be supplied together")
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
            now=datetime.now(UTC),
        )
        output, digest = write_o_excl_json(args.output, authorized)
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_claim_aware_transition_written",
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
    except (
        DependencyIdentityError,
        CollectionError,
        COORDINATOR.CoordinationError,
    ) as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_claim_aware_collection_blocked",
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
    raise SystemExit(main())
