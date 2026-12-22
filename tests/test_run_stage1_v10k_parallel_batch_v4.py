from __future__ import annotations

import copy
import csv
import hashlib
import importlib.util
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "revision" / "run_stage1_v10k_parallel_batch_v4.py"
SPEC = importlib.util.spec_from_file_location("stage1_v10k_parallel_batch_v4", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
coordinator = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = coordinator
SPEC.loader.exec_module(coordinator)

NOW = datetime(2026, 9, 8, 8, 0, tzinfo=UTC)
BATCH_PATH = ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv"


def hash_value(character: str = "a") -> str:
    return character * 64


def legacy_evidence() -> dict[str, object]:
    hashes = {artifact: hash_value("1") for artifact in coordinator.HASH_ARTIFACTS}
    return {
        "prefix": coordinator.LEGACY_PREFIX,
        "run_id": coordinator.LEGACY_RUN_ID,
        "terminal_state": "success",
        "terminal_evidence_complete": True,
        "supervisor_exit_known": True,
        "unknown_active": False,
        "remote_process_absence_verified": True,
        "legacy_global_lock_released": True,
        "orphan_reconciled": True,
        "terminal_record_sha256": hash_value("2"),
        "scientific_gate_passed": True,
        "nonoverwriting_local_collection": True,
        "boundary_review_passed": True,
        "remote_sha256": hashes,
        "local_sha256": dict(hashes),
    }


def run_record(row, state: str = "running_first_heartbeat_verified") -> dict[str, object]:
    record: dict[str, object] = {
        "state": state,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
    }
    if state == "running_first_heartbeat_verified":
        record["first_heartbeat_verified"] = True
    elif state == "terminal_success":
        hashes = {artifact: hash_value("b") for artifact in coordinator.HASH_ARTIFACTS}
        record.update(
            {
                "terminal_evidence_complete": True,
                "scientific_gate_passed": True,
                "nonoverwriting_local_collection": True,
                "remote_sha256": hashes,
                "local_sha256": dict(hashes),
                "boundary_review_passed": True,
            }
        )
    return record


def exact_evidence(runs=None, *, release=None) -> dict[str, object]:
    live_record = coordinator.expected_claim_only_live_audit_record()
    live_audit = {
        "records": [
            {
                "state": "reconciled_pre_science_attempt",
                "prefix": "all4_w10_10437500_10468750_recert_r1",
                "errors": [],
            },
            live_record,
        ],
        "unresolved": [],
    }
    value: dict[str, object] = {
        "schema": coordinator.EVIDENCE_SCHEMA,
        "batch_id": coordinator.BATCH_ID,
        "base_batch_id": coordinator.BASE_BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "recovery_amendment_sha256": coordinator.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (
            coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "claim_only_reconciliation_ledger_payload_sha256": (
            coordinator.CLAIM_RECONCILIATION_PAYLOAD_SHA256
        ),
        "dispatcher_sha256": coordinator.DISPATCHER_SHA256,
        "collector": {
            "claim_only_live_audit_schema": (
                coordinator.CLAIM_ONLY_LIVE_AUDIT_SCHEMA
            ),
            "claim_only_live_audit": copy.deepcopy(live_audit),
            "claim_only_live_audit_sha256": hashlib.sha256(
                coordinator._canonical_json_bytes(live_audit)
            ).hexdigest(),
            "claim_only_live_audit_record": copy.deepcopy(live_record),
        },
        "consumed_pre_intent_claims": {
            coordinator.CONSUMED_PREFIX: copy.deepcopy(
                coordinator.expected_consumed_pre_intent_claim()
            )
        },
        "generated_at_utc": NOW.isoformat(),
        "generation": 1,
        "legacy": legacy_evidence(),
        "runs": runs or {},
    }
    if release is not None:
        value["pilot_release"] = release
    return value


def add_exact_transition(value, row, transition_id: str | None = None):
    value["transition"] = {
        "transition_id": transition_id or hash_value("c"),
        "state": coordinator.TRANSITION_STATE,
        "batch_id": coordinator.BATCH_ID,
        "base_batch_id": coordinator.BASE_BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "recovery_amendment_sha256": coordinator.RECOVERY_AMENDMENT_SHA256,
        "claim_only_reconciliation_ledger_sha256": (
            coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "evidence_generation": value["generation"],
        "prefix": row.prefix,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": coordinator.expected_transition_supersedes(),
    }
    return value


@pytest.fixture(scope="module")
def rows():
    return coordinator.load_batch(BATCH_PATH)


def test_frozen_base_is_unchanged_and_effective_graph_is_exact(rows):
    before = BATCH_PATH.read_bytes()
    with BATCH_PATH.open("r", encoding="utf-8", newline="") as handle:
        raw_rows = tuple(csv.DictReader(handle))

    assert hashlib.sha256(before).hexdigest() == coordinator.BATCH_CSV_SHA256
    assert BATCH_PATH.read_bytes() == before
    assert raw_rows[4]["proposed_prefix"] == coordinator.CONSUMED_PREFIX
    assert raw_rows[4]["prefix_revision"] == "2"
    assert raw_rows[4]["execution_role"] == coordinator.BASE_RECOVERY_ROLE
    assert raw_rows[5]["depends_on"] == coordinator.BASE_ROW6_DEPENDENCY
    assert raw_rows[6]["depends_on"] == coordinator.BASE_ROW7_DEPENDENCY

    assert len(rows) == 20
    assert rows[4].prefix == coordinator.RECOVERY_PREFIX
    assert rows[4].execution_role == coordinator.RECOVERY_ROLE
    assert rows[5].depends_on == coordinator.RECOVERY_ROW6_DEPENDENCY
    assert rows[6].depends_on == coordinator.RECOVERY_ROW7_DEPENDENCY
    assert coordinator.CONSUMED_PREFIX not in {row.prefix for row in rows}
    assert tuple(
        row.prefix
        for row in rows
        if row.execution_role.startswith("parallel_v3_pilot_slot")
    ) == coordinator.PILOT_PREFIXES


def test_consumed_claim_record_has_exact_thirteen_field_contract():
    record = coordinator.expected_consumed_pre_intent_claim()
    assert len(record) == 13
    assert record == {
        "state": "pre_intent_claim_consumed",
        "unknown_active": False,
        "scientific_run_started": False,
        "scientific_result_published": False,
        "prefix_reusable": False,
        "automatic_retry_forbidden": True,
        "run_id": coordinator.CONSUMED_RUN_ID,
        "transition_id": coordinator.CONSUMED_TRANSITION_ID,
        "transition_claim_sha256": coordinator.CONSUMED_CLAIM_SHA256,
        "reconciliation_ledger_path": str(
            coordinator.CLAIM_RECONCILIATION_LEDGER.resolve(strict=True)
        ),
        "reconciliation_ledger_sha256": (
            coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "reconciliation_ledger_payload_sha256": (
            coordinator.CLAIM_RECONCILIATION_PAYLOAD_SHA256
        ),
        "disposition": coordinator.CONSUMED_DISPOSITION,
    }


def test_exact_live_claim_audit_record_and_canonical_digest_are_required():
    record = coordinator.expected_claim_only_live_audit_record()
    assert record == {
        "classification": "certified_pre_intent_claim_consumed",
        "prefix": coordinator.CONSUMED_PREFIX,
        "run_id": coordinator.CONSUMED_RUN_ID,
        "transition_id": coordinator.CONSUMED_TRANSITION_ID,
        "claim_sha256": coordinator.CONSUMED_CLAIM_SHA256,
        "launch_intent_present": False,
        "dispatch_directory_present": False,
        "run_directory_present": False,
        "runtime_claim_present": False,
        "result_matches": [],
        "process_samples": {
            "sample_0": {node: [] for node in coordinator.ALL_NODES},
            "sample_1": {node: [] for node in coordinator.ALL_NODES},
        },
        "scientific_run_started": False,
        "scientific_result_published": False,
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "errors": [],
    }
    value = exact_evidence()
    verified, state = coordinator.validate_claim_only_live_audit_binding(value)
    assert verified is True
    assert state == "claim_only_live_audit_verified"


@pytest.mark.parametrize(
    ("mutation", "expected_state"),
    [
        ("collector_missing", "claim_only_live_audit_collector_missing"),
        ("schema_deleted", "claim_only_live_audit_schema_differs"),
        ("audit_deleted", "claim_only_live_audit_missing"),
        ("audit_unresolved", "claim_only_live_audit_unresolved"),
        ("audit_records_invalid", "claim_only_live_audit_records_invalid"),
        ("audit_record_deleted", "claim_only_live_audit_record_binding_differs"),
        ("audit_record_tampered", "claim_only_live_audit_record_binding_differs"),
        ("audit_extra_tampered", "claim_only_live_audit_sha256_differs"),
        ("sha_deleted", "claim_only_live_audit_sha256_invalid"),
        ("record_deleted", "claim_only_live_audit_record_differs"),
        ("record_tampered", "claim_only_live_audit_record_differs"),
        ("process_tampered", "claim_only_live_audit_record_differs"),
        ("digest_tampered", "claim_only_live_audit_sha256_differs"),
    ],
)
def test_missing_deleted_or_tampered_live_audit_blocks_plan_and_launch(
    rows,
    mutation,
    expected_state,
):
    value = exact_evidence()
    collector = value["collector"]
    if mutation == "collector_missing":
        value.pop("collector")
    elif mutation == "schema_deleted":
        collector.pop("claim_only_live_audit_schema")
    elif mutation == "audit_deleted":
        collector.pop("claim_only_live_audit")
    elif mutation == "audit_unresolved":
        collector["claim_only_live_audit"]["unresolved"] = [{"error": "ambiguous"}]
    elif mutation == "audit_records_invalid":
        collector["claim_only_live_audit"]["records"] = "invalid"
    elif mutation == "audit_record_deleted":
        collector["claim_only_live_audit"]["records"].pop()
    elif mutation == "audit_record_tampered":
        collector["claim_only_live_audit"]["records"][-1]["result_matches"] = [
            "old.json"
        ]
    elif mutation == "audit_extra_tampered":
        collector["claim_only_live_audit"]["records"][0]["errors"] = ["changed"]
    elif mutation == "sha_deleted":
        collector.pop("claim_only_live_audit_sha256")
    elif mutation == "record_deleted":
        collector.pop("claim_only_live_audit_record")
    elif mutation == "record_tampered":
        collector["claim_only_live_audit_record"]["result_matches"] = ["old.json"]
    elif mutation == "process_tampered":
        collector["claim_only_live_audit_record"]["process_samples"]["sample_1"][
            "node003"
        ] = [{"pid": 123}]
    elif mutation == "digest_tampered":
        collector["claim_only_live_audit_sha256"] = "0" * 64

    plan = coordinator.make_plan(rows, value)
    assert plan.selected is None
    assert plan.state.claim_only_reconciliation_verified is False
    assert plan.state.claim_only_reconciliation_state == expected_state

    authorized = add_exact_transition(value, rows[4])
    with pytest.raises(coordinator.CoordinationError, match=expected_state):
        coordinator.validate_launch_transition(authorized, rows[4], now=NOW)


def test_empty_malformed_and_reappearing_consumed_run_all_block(rows):
    empty = coordinator.make_plan(rows, {})
    assert empty.selected is None
    assert empty.state.claim_only_reconciliation_verified is False
    assert (
        empty.state.claim_only_reconciliation_state
        == "claim_only_reconciliation_evidence_missing"
    )

    malformed_value = exact_evidence()
    malformed_value["consumed_pre_intent_claims"][coordinator.CONSUMED_PREFIX][
        "prefix_reusable"
    ] = True
    malformed = coordinator.make_plan(rows, malformed_value)
    assert malformed.selected is None
    assert malformed.state.claim_only_reconciliation_verified is False
    assert (
        malformed.state.claim_only_reconciliation_state
        == "consumed_pre_intent_claim_map_differs"
    )

    by_prefix = {row.prefix: row for row in rows}
    old_record = run_record(by_prefix[coordinator.PILOT_PREFIXES[0]])
    old_record["interval"] = ["0.75", "0.775"]
    reappearing_value = exact_evidence({coordinator.CONSUMED_PREFIX: old_record})
    reappearing = coordinator.make_plan(rows, reappearing_value)
    assert reappearing.selected is None
    assert reappearing.state.claim_only_reconciliation_verified is False
    assert (
        reappearing.state.claim_only_reconciliation_state
        == "consumed_pre_intent_prefix_reappeared_in_runs"
    )


def test_slot1_heartbeat_selects_exact_r3_and_consumed_claim_is_not_active(rows):
    by_prefix = {row.prefix: row for row in rows}
    slot1 = coordinator.PILOT_PREFIXES[0]
    plan = coordinator.make_plan(
        rows,
        exact_evidence({slot1: run_record(by_prefix[slot1])}),
    )

    assert plan.state.claim_only_reconciliation_verified is True
    assert plan.state.active_count == 1
    assert plan.selected is not None
    assert plan.selected.prefix == coordinator.RECOVERY_PREFIX
    assert [row.prefix for row in plan.eligible] == [coordinator.RECOVERY_PREFIX]
    assert coordinator.CONSUMED_PREFIX not in plan.state.runs


def test_fake_old_r2_heartbeat_cannot_release_r3(rows):
    by_prefix = {row.prefix: row for row in rows}
    slot1 = coordinator.PILOT_PREFIXES[0]
    fake_old = run_record(by_prefix[coordinator.RECOVERY_PREFIX])
    value = exact_evidence(
        {
            slot1: run_record(by_prefix[slot1]),
            coordinator.CONSUMED_PREFIX: fake_old,
        }
    )
    plan = coordinator.make_plan(rows, value)

    assert plan.selected is None
    assert plan.state.claim_only_reconciliation_verified is False
    assert (
        plan.state.claim_only_reconciliation_state
        == "consumed_pre_intent_prefix_reappeared_in_runs"
    )


def test_r3_heartbeat_and_terminal_evidence_drive_only_effective_dependencies(rows):
    by_prefix = {row.prefix: row for row in rows}
    slot1, recovery, slot3 = coordinator.PILOT_PREFIXES
    heartbeat_runs = {
        slot1: run_record(by_prefix[slot1]),
        recovery: run_record(by_prefix[recovery]),
    }
    heartbeat_plan = coordinator.make_plan(rows, exact_evidence(heartbeat_runs))

    assert coordinator._first_heartbeat_verified(
        heartbeat_runs[recovery], by_prefix[recovery]
    )
    assert by_prefix[slot3].depends_on == coordinator.RECOVERY_ROW7_DEPENDENCY
    assert heartbeat_plan.state.active_count == 2
    assert heartbeat_plan.selected is None
    assert next(
        item["reason"] for item in heartbeat_plan.blocked if item["prefix"] == slot3
    ) == "v4_recovery_controller_exact_r3_only"

    complete = {
        prefix: run_record(by_prefix[prefix], "terminal_success")
        for prefix in coordinator.PILOT_PREFIXES
    }
    release = {
        "approved": True,
        "all_three_terminal_success": True,
        "serialized_collection_complete": True,
    }
    released = coordinator.make_plan(rows, exact_evidence(complete, release=release))
    assert released.state.pilot_released is True
    assert released.state.capacity == 6
    assert coordinator._dependency_record_complete(
        coordinator.RECOVERY_PREFIX,
        by_prefix,
        released.state,
    )
    assert not coordinator._dependency_record_complete(
        coordinator.CONSUMED_PREFIX,
        by_prefix,
        released.state,
    )
    assert by_prefix[rows[5].prefix].depends_on == coordinator.RECOVERY_ROW6_DEPENDENCY
    assert released.selected is None


def test_fresh_exact_transition_and_supersedes_are_accepted(rows):
    row = rows[4]
    value = add_exact_transition(exact_evidence(), row)

    assert value["transition"]["supersedes"] == coordinator.expected_transition_supersedes()
    assert coordinator.validate_launch_transition(value, row, now=NOW) == hash_value("c")


@pytest.mark.parametrize("field", tuple(coordinator.expected_transition_supersedes()))
def test_every_supersedes_field_mutation_is_rejected(rows, field):
    row = rows[4]
    value = add_exact_transition(exact_evidence(), row)
    value["transition"]["supersedes"][field] = "mutated"

    with pytest.raises(coordinator.CoordinationError, match="supersedes lineage differs"):
        coordinator.validate_launch_transition(value, row, now=NOW)


def test_dispatcher_invocation_has_exact_recovery_flags_and_runs_once(rows):
    controller = MODULE_PATH
    dispatcher = MODULE_PATH
    transition_evidence = Path(__file__).resolve(strict=True)
    transition_sha256 = coordinator._file_sha256(transition_evidence)
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 7)

    result = coordinator.launch_one(
        rows[4],
        transition_evidence_json=transition_evidence,
        transition_evidence_sha256=transition_sha256,
        root=ROOT,
        controller_python=controller,
        dispatcher=dispatcher,
        runner=fake_runner,
    )

    assert result == 7
    assert len(calls) == 1
    command, kwargs = calls[0]
    expected_flags = {
        "--prefix": coordinator.RECOVERY_PREFIX,
        "--lower": "0.75",
        "--upper": "0.775",
        "--batch-id": coordinator.BATCH_ID,
        "--recovery-of-prefix": coordinator.CONSUMED_PREFIX,
        "--recovery-of-run-id": coordinator.CONSUMED_RUN_ID,
        "--recovery-of-transition-id": coordinator.CONSUMED_TRANSITION_ID,
        "--recovery-disposition": coordinator.CONSUMED_DISPOSITION,
        "--recovery-depth": "1",
        "--recovery-amendment-json": str(
            coordinator.RECOVERY_AMENDMENT.resolve(strict=True)
        ),
        "--recovery-amendment-sha256": coordinator.RECOVERY_AMENDMENT_SHA256,
        "--claim-only-reconciliation-ledger": str(
            coordinator.CLAIM_RECONCILIATION_LEDGER.resolve(strict=True)
        ),
        "--claim-only-reconciliation-ledger-sha256": (
            coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
        ),
        "--transition-evidence-json": str(transition_evidence.resolve(strict=True)),
        "--transition-evidence-sha256": transition_sha256,
    }
    assert command[:3] == [str(controller), "-B", str(dispatcher)]
    for flag, expected in expected_flags.items():
        assert command.count(flag) == 1
        assert command[command.index(flag) + 1] == expected
    assert command.count("--launch") == 1
    assert "--force" not in command
    assert kwargs == {"cwd": ROOT, "check": False}


def test_changed_transition_evidence_makes_zero_runner_calls(rows):
    controller = MODULE_PATH
    dispatcher = MODULE_PATH
    transition_evidence = Path(__file__).resolve(strict=True)
    current_sha256 = coordinator._file_sha256(transition_evidence)
    replacement = "0" if current_sha256[0] != "0" else "1"
    original_sha256 = replacement + current_sha256[1:]
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    with pytest.raises(coordinator.CoordinationError, match="changed before dispatcher"):
        coordinator.launch_one(
            rows[4],
            transition_evidence_json=transition_evidence,
            transition_evidence_sha256=original_sha256,
            root=ROOT,
            controller_python=controller,
            dispatcher=dispatcher,
            runner=fake_runner,
        )
    assert calls == []
