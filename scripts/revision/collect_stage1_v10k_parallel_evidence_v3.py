"""Read-only v5 evidence collector and exclusive transition materializer.

The live inventory and slot-2 claim audit are delegated to the frozen v2
collector.  This layer additionally requires the freshly observed, exact
terminal failure bound by the slot-1 reconciliation ledger.  No remote state
is changed.  A local transition file is written only by explicit paired
``--write-selected-prefix``/``--output`` arguments using O_EXCL.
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
REVISION_DIR = LOCAL_ROOT / "scripts/revision"
BASE_COLLECTOR_PATH = REVISION_DIR / "collect_stage1_v10k_parallel_evidence_v2.py"
BASE_COLLECTOR_SHA256 = "844a36d637274caa88652324055996f4f481f5e050430fd60a16c3f22ebe1134"
V3_DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
V3_DISPATCHER_SHA256 = "d6a145b9df56bab72171dceb1db9dcd105f1a82ea1a74e9d1556daffe2371ce3"
ENV_SECRET_HELPER_PATH = REVISION_DIR / "deploy_stage2_masked_st_transformer_unified_to_hpc.py"
ENV_SECRET_HELPER_SHA256 = "e5f61671a231c11fb3e2513a7c7cc17a8b656532ce3fa7cf44cf30223fa617bc"
COORDINATOR_PATH = REVISION_DIR / "run_stage1_v10k_parallel_batch_v5.py"
COORDINATOR_SHA256 = "4bca4a40e8bb7af4ce284df0a6c63e5262c6df0c8298df88f9236c8801e2608a"
V5_DISPATCHER_PATH = REVISION_DIR / "dispatch_stage1_v10k_parallel_v5_via_gpu2.py"


class DependencyIdentityError(RuntimeError):
    """A frozen local dependency fingerprint differs."""


def _stable_source(path: Path, sha256: str) -> tuple[Path, bytes]:
    if path.is_symlink():
        raise DependencyIdentityError(f"{path.name} must not be a symlink")
    resolved = path.resolve(strict=True)
    lexical = Path(os.path.abspath(path))
    if os.path.normcase(str(resolved)) != os.path.normcase(str(lexical)):
        raise DependencyIdentityError(f"{path.name} path traverses a symlink")
    try:
        resolved.relative_to(REVISION_DIR.resolve(strict=True))
    except ValueError as exc:
        raise DependencyIdentityError(f"{path.name} is outside revision directory") from exc
    marker = sys.modules.get("stage1_v5_secure_runtime")
    if marker is not None:
        sources = getattr(marker, "project_sources", None)
        source = sources.get(resolved) if isinstance(sources, Mapping) else None
        if not isinstance(source, bytes):
            raise DependencyIdentityError(f"{path.name} sealed source is missing")
        if hashlib.sha256(source).hexdigest() != sha256:
            raise DependencyIdentityError(f"{path.name} sealed fingerprint differs")
        return resolved, source
    descriptor = os.open(
        resolved,
        os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0),
    )
    try:
        before = os.fstat(descriptor)
        if not stat.S_ISREG(before.st_mode):
            raise DependencyIdentityError(f"{path.name} is not a regular file")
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
        or hashlib.sha256(source).hexdigest() != sha256
    ):
        raise DependencyIdentityError(f"{path.name} stable identity or fingerprint differs")
    return resolved, source


def _load(name: str, path: Path, sha256: str) -> ModuleType:
    resolved, source = _stable_source(path, sha256)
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


def _remove_repository_import_paths() -> None:
    repository = LOCAL_ROOT.resolve(strict=True)
    cleaned: list[str] = []
    for entry in sys.path:
        if entry in {"", "."}:
            continue
        resolved = Path(entry).resolve(strict=False)
        try:
            resolved.relative_to(repository)
        except ValueError:
            cleaned.append(entry)
    sys.path[:] = cleaned


BASE = _load("stage1_v10k_parallel_collector_v2_for_v3", BASE_COLLECTOR_PATH, BASE_COLLECTOR_SHA256)
COORDINATOR = _load(
    "stage1_v10k_parallel_coordinator_v5_for_collector",
    COORDINATOR_PATH,
    COORDINATOR_SHA256,
)
_remove_repository_import_paths()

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
utc_now = BASE.utc_now


def verify_dependency_identities() -> dict[str, str]:
    expected = {
        "base_collector": (BASE_COLLECTOR_PATH, BASE_COLLECTOR_SHA256),
        "v3_dispatcher": (V3_DISPATCHER_PATH, V3_DISPATCHER_SHA256),
        "secret_helper": (ENV_SECRET_HELPER_PATH, ENV_SECRET_HELPER_SHA256),
        "coordinator": (COORDINATOR_PATH, COORDINATOR_SHA256),
        "v5_dispatcher": (V5_DISPATCHER_PATH, COORDINATOR.DISPATCHER_SHA256),
    }
    observed: dict[str, str] = {}
    for label, (path, sha256) in expected.items():
        _resolved, payload = _stable_source(path, sha256)
        observed[label] = hashlib.sha256(payload).hexdigest()
    return observed


def _secure_runtime_marker() -> ModuleType:
    marker = sys.modules.get("stage1_v5_secure_runtime")
    if not isinstance(marker, ModuleType):
        raise CollectionError("live collection requires the Stage 1 sealed bootstrap")
    allowed = tuple(getattr(marker, "allowed_sys_path", ()))
    if not allowed or tuple(sys.path) != allowed:
        raise CollectionError("collector import path differs from the sealed clean set")
    repository = LOCAL_ROOT.resolve(strict=True)
    for entry in sys.path:
        try:
            Path(entry).resolve(strict=False).relative_to(repository)
        except ValueError:
            continue
        raise CollectionError("collector import path contains the repository")
    sources = getattr(marker, "project_sources", None)
    if not isinstance(sources, Mapping):
        raise CollectionError("sealed project source closure is missing")
    return marker


def _sealed_dispatcher_v3() -> ModuleType:
    marker = _secure_runtime_marker()
    module = sys.modules.get("dispatch_stage1_v10k_parallel_v3_via_gpu2")
    if not isinstance(module, ModuleType):
        raise CollectionError("sealed v3 dispatcher is missing")
    if Path(str(getattr(module, "__file__", ""))).resolve(
        strict=True
    ) != V3_DISPATCHER_PATH.resolve(strict=True) or getattr(
        module, "paramiko", None
    ) is not getattr(marker, "paramiko", None):
        raise CollectionError("sealed v3 dispatcher transport identity differs")
    return module


def _sealed_dispatcher_v4() -> ModuleType:
    marker = _secure_runtime_marker()
    v3 = _sealed_dispatcher_v3()
    path = BASE.DISPATCHER_PATH.resolve(strict=True)
    sources = marker.project_sources
    source = sources.get(path)
    if not isinstance(source, bytes):
        raise CollectionError("sealed v4 dispatcher source is missing")
    expected = BASE.EXPECTED_DEPENDENCY_SHA256["dispatcher"]
    if hashlib.sha256(source).hexdigest() != expected:
        raise CollectionError("sealed v4 dispatcher fingerprint differs")
    name = "stage1_v10k_parallel_dispatcher_v4_sealed_for_v5_collector"
    previous = sys.modules.pop(name, None)
    try:
        module = ModuleType(name)
        module.__file__ = str(path)
        module.__package__ = ""
        sys.modules[name] = module
        exec(compile(source, str(path), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        if previous is not None:
            sys.modules[name] = previous
        raise
    if (
        getattr(module, "_v3", None) is not v3
        or getattr(module._v3, "paramiko", None) is not marker.paramiko
    ):
        raise CollectionError("v4 dispatcher escaped the sealed Paramiko closure")
    return module


def _sealed_dispatcher_v5() -> ModuleType:
    marker = _secure_runtime_marker()
    v3 = _sealed_dispatcher_v3()
    path = V5_DISPATCHER_PATH.resolve(strict=True)
    source = marker.project_sources.get(path)
    expected = COORDINATOR.DISPATCHER_SHA256
    if not isinstance(source, bytes) or hashlib.sha256(source).hexdigest() != expected:
        raise CollectionError("sealed v5 dispatcher source identity differs")
    name = "stage1_v10k_parallel_dispatcher_v5_sealed_for_v5_collector"
    sys.modules.pop(name, None)
    module = ModuleType(name)
    module.__file__ = str(path)
    module.__package__ = ""
    sys.modules[name] = module
    try:
        exec(compile(source, str(path), "exec", dont_inherit=True), module.__dict__)
    except BaseException:
        sys.modules.pop(name, None)
        raise
    if (
        getattr(module.V4, "_v3", None) is not v3
        or getattr(module.V4._v3, "paramiko", None) is not marker.paramiko
    ):
        raise CollectionError("v5 dispatcher escaped the sealed Paramiko closure")
    # Fail locally before opening GPU2/HPC when the independently reviewed
    # internal-node inventory has not yet been pinned.
    module._node_hostkey_context()
    return module


def _validate_snapshot_run_lineages(snapshot: Mapping[str, Any], rows: Sequence[Any]) -> None:
    raw_records = snapshot.get("records")
    if not isinstance(raw_records, Mapping):
        raise CollectionError("snapshot run records are missing")
    rows_by_prefix = {row.prefix: row for row in rows}
    for prefix, record in raw_records.items():
        row = rows_by_prefix.get(prefix)
        if row is None or row.sequence == 1:
            continue
        if not isinstance(record, Mapping):
            raise CollectionError(f"v5 run record is invalid: {prefix}")
        observations: dict[str, Mapping[str, Any]] = {}
        for label in ("intent", "receipt", "runner"):
            observation = record.get(label)
            value = observation.get("value") if isinstance(observation, Mapping) else None
            if not isinstance(value, Mapping):
                raise CollectionError(f"v5 {label} lineage evidence is missing: {prefix}")
            observations[label] = value
        capacity = observations["intent"].get("maximum_concurrent_executions")
        try:
            expected = COORDINATOR.CONTRACT.runtime_lineage_for(row, capacity)
        except COORDINATOR.CONTRACT.ContractError as exc:
            raise CollectionError(f"v5 run capacity or row differs: {prefix}") from exc
        for label, value in observations.items():
            if value.get("lineage_contract") != expected:
                raise CollectionError(f"v5 {label} lineage differs: {prefix}")
            if value.get("maximum_concurrent_executions") != capacity:
                raise CollectionError(f"v5 {label} capacity differs: {prefix}")
        intent = observations["intent"]
        flattened = {
            "supersedes": intent.get("supersedes"),
            "recovery_of_prefix": intent.get("recovery_of_prefix"),
            "recovery_of_run_id": intent.get("recovery_of_run_id"),
            "recovery_of_transition_id": intent.get("recovery_of_transition_id"),
            "recovery_disposition": intent.get("recovery_disposition"),
            "recovery_depth": intent.get("recovery_depth"),
            "recovery_amendment_sha256": intent.get("recovery_amendment_sha256"),
            "reconciliation_ledger_sha256": intent.get("claim_only_reconciliation_ledger_sha256"),
            "dispatcher_control_protocol": intent.get("dispatcher_control_protocol"),
            "maximum_concurrent_executions": capacity,
        }
        if flattened != expected:
            raise CollectionError(f"v5 launch-intent flattened lineage differs: {prefix}")


def derive_pilot_release(evidence: Mapping[str, Any]) -> dict[str, Any]:
    """Materialize the post-pilot release solely from exact terminal evidence."""

    raw_runs = evidence.get("runs")
    runs = raw_runs if isinstance(raw_runs, Mapping) else {}
    rows_by_prefix = {row.prefix: row for row in COORDINATOR.load_batch()}
    passed: list[str] = []
    sources: dict[str, dict[str, Any]] = {}
    for prefix in COORDINATOR.PILOT_PREFIXES:
        row = rows_by_prefix[prefix]
        record = runs.get(prefix)
        if not isinstance(record, Mapping):
            continue
        if not (
            COORDINATOR.V4._terminal_success_complete(record, row)
            and record.get("boundary_review_passed") is True
        ):
            continue
        passed.append(prefix)
        sources[prefix] = {
            "run_id": record.get("run_id"),
            "terminal_record_sha256": record.get("terminal_record_sha256"),
            "boundary_review_passed": True,
            "nonoverwriting_local_collection": record.get("nonoverwriting_local_collection"),
        }
    complete = tuple(passed) == COORDINATOR.PILOT_PREFIXES
    return {
        "approved": complete,
        "all_three_terminal_success": complete,
        "serialized_collection_complete": complete,
        "derivation": "exact_collected_terminal_and_boundary_evidence",
        "pilot_prefixes": list(COORDINATOR.PILOT_PREFIXES),
        "verified_prefixes": passed,
        "sources": sources,
    }


def _secure_base_provider_factory() -> SnapshotProvider:
    verify_dependency_identities()
    _secure_runtime_marker()
    controls = _sealed_dispatcher_v5()
    v3 = _sealed_dispatcher_v3()
    v3.Session = controls._CollectorReadOnlySession
    v3.python_command = controls._read_only_python_command
    v3.queue_snapshot = controls._read_only_queue_snapshot
    v3.process_scan = controls._v5_process_scan
    return BASE.BASE.LiveSnapshotProvider(dispatcher_loader=_sealed_dispatcher_v3)


def _secure_claim_dispatcher_loader() -> ModuleType:
    verify_dependency_identities()
    controls = _sealed_dispatcher_v5()
    dispatcher = _sealed_dispatcher_v4()
    dispatcher.Session = controls._CollectorReadOnlySession
    dispatcher._v3.Session = controls._CollectorReadOnlySession
    dispatcher._v3.python_command = controls._read_only_python_command
    dispatcher._v3.queue_snapshot = controls._read_only_queue_snapshot
    dispatcher._v3.process_scan = controls._v5_process_scan
    return dispatcher


class LiveSnapshotProvider:
    """Re-pin outer and transitive dependencies before construction and collection."""

    def __init__(self) -> None:
        verify_dependency_identities()
        _secure_runtime_marker()
        self._provider = BASE.LiveSnapshotProvider(
            base_provider_factory=_secure_base_provider_factory,
            dispatcher_loader=_secure_claim_dispatcher_loader,
        )

    def collect(self) -> Mapping[str, Any]:
        verify_dependency_identities()
        _secure_runtime_marker()
        return self._provider.collect()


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
    dependency_sha256 = verify_dependency_identities()
    fixed_rows = COORDINATOR.load_batch()
    if tuple(rows) != fixed_rows:
        raise CollectionError("collector rows differ from the fixed v5 graph")
    _validate_snapshot_run_lineages(snapshot, rows)
    claim_record = BASE.validate_claim_only_live_audit(snapshot)
    # The live inventory may legitimately contain both the reconciled failed
    # r2 identity and its fresh r3 replacement.  Feed both exact rows into the
    # frozen parser so neither is hidden or misclassified as an unknown prefix.
    v4_rows = BASE.COORDINATOR.load_batch()
    inventory_rows = tuple(rows) + (v4_rows[2],)
    original_coordinator = BASE.BASE.COORDINATOR
    try:
        BASE.BASE.COORDINATOR = COORDINATOR
        evidence = BASE.BASE.build_evidence(
            snapshot,
            inventory_rows,
            ledger,
            root=root,
            host_key_pins=host_key_pins,
            boundary_reviews=boundary_reviews,
            generated_at=generated_at,
            generation=generation,
        )
    finally:
        BASE.BASE.COORDINATOR = original_coordinator
    evidence.update(
        {
            "schema": COORDINATOR.EVIDENCE_SCHEMA,
            "batch_id": COORDINATOR.BATCH_ID,
            "base_batch_id": COORDINATOR.BASE_BATCH_ID,
            "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
            "recovery_amendment_sha256": BASE.COORDINATOR.RECOVERY_AMENDMENT_SHA256,
            "claim_only_reconciliation_ledger_sha256": (
                BASE.COORDINATOR.CLAIM_RECONCILIATION_LEDGER_SHA256
            ),
            "claim_only_reconciliation_ledger_payload_sha256": (
                BASE.COORDINATOR.CLAIM_RECONCILIATION_PAYLOAD_SHA256
            ),
            "dispatcher_sha256": BASE.COORDINATOR.DISPATCHER_SHA256,
            "consumed_pre_intent_claims": {
                BASE.COORDINATOR.CONSUMED_PREFIX: (
                    BASE.COORDINATOR.expected_consumed_pre_intent_claim()
                )
            },
            "v5_recovery_amendment_sha256": COORDINATOR.V5_AMENDMENT_SHA256,
            "terminal_reconciliation_ledger_sha256": COORDINATOR.TERMINAL_LEDGER_SHA256,
            "terminal_reconciliation_ledger_payload_sha256": (
                COORDINATOR.TERMINAL_LEDGER_PAYLOAD_SHA256
            ),
            "v5_dispatcher_sha256": dependency_sha256["v5_dispatcher"],
            "terminal_failure_reconciliations": {
                COORDINATOR.FAILED_PREFIX: COORDINATOR.expected_terminal_failure_closure()
            },
        }
    )
    evidence["pilot_release"] = derive_pilot_release(evidence)
    collector = evidence.get("collector")
    if not isinstance(collector, dict):
        raise CollectionError("base collector evidence is missing")
    collector = copy.deepcopy(collector)
    collector.update(
        {
            "schema": BASE.COLLECTOR_SCHEMA,
            "claim_only_live_audit_schema": BASE.CLAIM_AUDIT_SCHEMA,
            "claim_only_live_audit": copy.deepcopy(dict(snapshot["claim_only_transition_audit"])),
            "claim_only_live_audit_sha256": snapshot["claim_only_transition_audit_sha256"],
            "claim_only_live_audit_record": copy.deepcopy(dict(claim_record)),
            "v5_collector_schema": COORDINATOR.COLLECTOR_SCHEMA,
            "v5_script_path": str(Path(__file__).resolve(strict=True)),
            "v5_script_sha256": sha256_file(Path(__file__).resolve(strict=True)),
            "v5_coordinator_sha256": COORDINATOR_SHA256,
            "terminal_reconciliation_ledger_sha256": COORDINATOR.TERMINAL_LEDGER_SHA256,
        }
    )
    evidence["collector"] = collector
    valid, state = COORDINATOR.validate_control_evidence(evidence)
    if not valid:
        raise CollectionError(state)
    return evidence


def authorize_selected_transition(
    evidence: Mapping[str, Any],
    rows: Sequence[Any],
    selected_prefix: str,
    *,
    now: datetime | None = None,
) -> tuple[dict[str, Any], Any]:
    plan = COORDINATOR.make_plan(rows, evidence)
    selected = plan.selected
    if selected is None or selected.prefix != selected_prefix:
        raise CollectionError("requested prefix is not the selected v5 row")
    if selected.sequence == 1:
        raise CollectionError("the legacy row cannot receive a v5 transition")
    collector = evidence.get("collector")
    if not isinstance(collector, Mapping):
        raise CollectionError("collector evidence is missing")
    snapshot_sha256 = collector.get("snapshot_sha256")
    if (
        not isinstance(snapshot_sha256, str)
        or COORDINATOR.HASH_PATTERN.fullmatch(snapshot_sha256) is None
    ):
        raise CollectionError("snapshot fingerprint is invalid")
    generation = evidence.get("generation")
    if type(generation) is not int or generation <= 0:
        raise CollectionError("evidence generation is invalid")
    supersedes = COORDINATOR.expected_lineage_for(selected)
    derivation = COORDINATOR.CONTRACT.transition_derivation(
        snapshot_sha256=snapshot_sha256,
        generation=generation,
        row=selected,
    )
    runtime_lineage = COORDINATOR.CONTRACT.runtime_lineage_for(selected, plan.state.capacity)
    authorized = copy.deepcopy(dict(evidence))
    authorized["transition"] = {
        "transition_id": COORDINATOR.CONTRACT.transition_id_for(derivation),
        "state": COORDINATOR.TRANSITION_STATE,
        "batch_id": COORDINATOR.BATCH_ID,
        "base_batch_id": COORDINATOR.BASE_BATCH_ID,
        "batch_csv_sha256": COORDINATOR.BATCH_CSV_SHA256,
        "v5_recovery_amendment_sha256": COORDINATOR.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": COORDINATOR.TERMINAL_LEDGER_SHA256,
        "evidence_generation": generation,
        "prefix": selected.prefix,
        "interval": [str(selected.lower), str(selected.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": supersedes,
        "maximum_concurrent_executions": plan.state.capacity,
        "runtime_lineage": runtime_lineage,
        "derivation": derivation,
    }
    try:
        COORDINATOR.validate_launch_transition(authorized, selected, now=now)
    except COORDINATOR.CoordinationError as exc:
        raise CollectionError(f"coordinator rejected generated transition: {exc}") from exc
    return authorized, selected


def plan_payload(evidence: Mapping[str, Any], plan: Any) -> dict[str, Any]:
    collector = evidence.get("collector")
    snapshot_sha256 = collector.get("snapshot_sha256") if isinstance(collector, Mapping) else None
    return {
        "event": "stage1_v10k_parallel_v5_evidence_plan",
        "read_only": True,
        "write_performed": False,
        "launch_performed": False,
        "snapshot_sha256": snapshot_sha256,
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
    if sys.modules.get("stage1_v5_secure_runtime") is None:
        print("error: isolated Stage1 v5 bootstrap is required", file=sys.stderr)
        return 2
    try:
        args = parse_args(argv)
        if (args.write_selected_prefix is None) != (args.output is None):
            raise CollectionError("--write-selected-prefix and --output are an inseparable pair")
        verify_dependency_identities()
        COORDINATOR.verify_canonical_repo()
        rows = COORDINATOR.load_batch()
        snapshot = provider_factory().collect()
        evidence = build_evidence(
            snapshot,
            rows,
            load_collection_ledger(args.collection_ledger),
            host_key_pins=load_host_key_pins(args.host_key_pins),
            boundary_reviews=load_boundary_review_ledger(args.boundary_review_ledger),
        )
        plan = COORDINATOR.make_plan(rows, evidence)
        print(json.dumps(plan_payload(evidence, plan), sort_keys=True), flush=True)
        if args.output is None:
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
                    "event": "stage1_v10k_parallel_v5_transition_written",
                    "write_performed": True,
                    "launch_performed": False,
                    "output": str(output),
                    "sha256": digest,
                    "prefix": selected.prefix,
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
        OSError,
        ValueError,
    ) as exc:
        print(
            json.dumps(
                {
                    "event": "stage1_v10k_parallel_v5_collection_blocked",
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
