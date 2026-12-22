from __future__ import annotations

import importlib.util
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "revision" / "run_stage1_v10k_parallel_batch_v3.py"
SPEC = importlib.util.spec_from_file_location("stage1_v10k_parallel_batch_v3", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
coordinator = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = coordinator
SPEC.loader.exec_module(coordinator)

NOW = datetime(2026, 9, 1, 2, 0, tzinfo=UTC)


def hash_value(character: str = "a") -> str:
    return character * 64


def legacy_evidence(state: str = "success") -> dict[str, object]:
    hashes = {artifact: hash_value("1") for artifact in coordinator.HASH_ARTIFACTS}
    value = {
        "prefix": coordinator.LEGACY_PREFIX,
        "run_id": coordinator.LEGACY_RUN_ID,
        "terminal_state": state,
        "terminal_evidence_complete": True,
        "supervisor_exit_known": True,
        "unknown_active": False,
        "remote_process_absence_verified": True,
        "legacy_global_lock_released": True,
        "orphan_reconciled": True,
        "terminal_record_sha256": hash_value("1"),
        "scientific_gate_passed": state == "success",
        "nonoverwriting_local_collection": state == "success",
        "boundary_review_passed": state == "success",
    }
    if state == "success":
        value["remote_sha256"] = hashes
        value["local_sha256"] = dict(hashes)
    return value


def active_legacy_evidence() -> dict[str, object]:
    cpus = list(range(12))
    identity = {
        "run_id": coordinator.LEGACY_RUN_ID,
        "node": coordinator.LEGACY_NODE,
        "cpu_set": cpus,
        "supervisor_pid": 101,
        "supervisor_start_ticks": 1001,
        "time_wrapper_pid": 102,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 103,
        "python_solver_start_ticks": 1003,
        "boot_id": "legacy-boot-id",
        "heartbeat_utc": NOW.isoformat(),
        "transition_id": None,
        "transition_evidence_sha256": None,
        "transition_generation": None,
        "transition_claim_path": None,
        "transition_claim_payload_sha256": None,
        "maximum_concurrent_executions": None,
    }
    processes = {}
    for label, pid, ticks in (
        ("supervisor", 101, 1001),
        ("time_wrapper", 102, 1002),
        ("python_solver", 103, 1003),
    ):
        processes[label] = {
            "pid": pid,
            "start_ticks": ticks,
            "affinity": cpus,
            "argv": [label],
            "lock_fds": [
                {
                    "fd": fd,
                    "path": f"/lock/{fd}",
                    "matches": True,
                    "path_matches": True,
                }
                for fd in range(13)
            ],
        }
    return {
        "prefix": coordinator.LEGACY_PREFIX,
        "run_id": coordinator.LEGACY_RUN_ID,
        "terminal_state": "running_first_heartbeat_verified",
        "unknown_active": False,
        "coexistence_verified": True,
        "first_heartbeat_verified": True,
        "double_sample_identity_verified": True,
        "orphan_reconciled": True,
        "active_identity": identity,
        "active_process_observation": processes,
        "active_heartbeat_observation": {
            "event": "heartbeat",
            "run_id": coordinator.LEGACY_RUN_ID,
            "timestamp_utc": NOW.isoformat(),
        },
    }


def run_record(row, state: str = "running_first_heartbeat_verified") -> dict[str, object]:
    record: dict[str, object] = {
        "state": state,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
    }
    if state == "running_first_heartbeat_verified":
        record["first_heartbeat_verified"] = True
    if state == "terminal_success":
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


@pytest.fixture(scope="module")
def rows():
    return coordinator.load_batch(ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv")


def evidence(runs=None, *, legacy_state="success", legacy=None, release=None):
    value = {
        "schema": coordinator.EVIDENCE_SCHEMA,
        "batch_id": coordinator.BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "generated_at_utc": NOW.isoformat(),
        "generation": 1,
        "legacy": legacy if legacy is not None else legacy_evidence(legacy_state),
        "runs": runs or {},
    }
    if release is not None:
        value["pilot_release"] = release
    return value


def add_transition(value, row, transition_id: str | None = None):
    value["transition"] = {
        "transition_id": transition_id or hash_value("c"),
        "state": coordinator.TRANSITION_STATE,
        "batch_id": coordinator.BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "evidence_generation": value["generation"],
        "prefix": row.prefix,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
    }
    return value


def test_batch_has_exact_unique_intervals_and_pilot_order(rows):
    assert len(rows) == 20
    assert len({row.prefix for row in rows}) == 20
    assert (
        tuple(row.prefix for row in rows if row.execution_role.startswith("parallel_v3_pilot_slot"))
        == coordinator.PILOT_PREFIXES
    )
    grouped = {}
    for row in rows:
        grouped.setdefault(row.parent_prefix, []).append(row)
    assert set(grouped) == set(coordinator.EXPECTED_PARENT_INTERVALS)
    for parent, children in grouped.items():
        ordered = sorted(children, key=lambda child: child.child_index)
        assert [child.child_index for child in ordered] == [1, 2]
        assert (ordered[0].lower, ordered[1].upper) == coordinator.EXPECTED_PARENT_INTERVALS[parent]
        assert ordered[0].upper == ordered[1].lower


def test_batch_fingerprint_and_row_identity_are_fail_closed(rows, tmp_path):
    changed = list(rows)
    changed[8] = replace(
        changed[8],
        lower=coordinator.Decimal("1.2"),
        upper=coordinator.Decimal("1.203125"),
        width=coordinator.Decimal("0.003125"),
        prefix="all4_w10_12000000_12031250_recert_r2",
    )
    with pytest.raises(coordinator.CoordinationError, match="immutable batch row identity"):
        coordinator.validate_batch(changed)

    csv_copy = tmp_path / "batch.csv"
    payload = (ROOT / "configs" / "stage1_v10k_parallel_batch_20260901.csv").read_bytes()
    csv_copy.write_bytes(payload.replace(b"planned_pilot_blocked", b"planned_pilot_change", 1))
    with pytest.raises(coordinator.CoordinationError, match="fingerprint mismatch"):
        coordinator.load_batch(csv_copy)


def test_no_legacy_terminal_evidence_means_no_eligible_launch(rows):
    plan = coordinator.make_plan(rows, {})
    assert plan.selected is None
    assert plan.state.legacy_terminal is False
    assert plan.state.capacity == 3


def test_legacy_terminal_allows_only_first_pilot(rows):
    plan = coordinator.make_plan(rows, evidence())
    assert plan.selected is not None
    assert plan.selected.prefix == coordinator.PILOT_PREFIXES[0]
    assert [row.prefix for row in plan.eligible] == [coordinator.PILOT_PREFIXES[0]]


def test_exact_active_legacy_coexists_with_three_slot_parallel_pilot(rows):
    value = evidence(legacy=active_legacy_evidence())
    plan = coordinator.make_plan(rows, value)
    assert plan.state.legacy_terminal is False
    assert plan.state.legacy_coexistence_verified is True
    assert plan.state.legacy_ready is True
    assert plan.state.legacy_state == "legacy_active_coexistence_verified"
    assert plan.state.active_count == 0
    assert plan.state.capacity == 3
    assert plan.selected is not None
    assert plan.selected.prefix == coordinator.PILOT_PREFIXES[0]
    assert [row.prefix for row in plan.eligible] == [coordinator.PILOT_PREFIXES[0]]


@pytest.mark.parametrize(
    ("mutation", "expected_state"),
    [
        ("wrong_node", "legacy_active_remote_identity_invalid"),
        ("missing_lock", "legacy_active_supervisor_identity_or_locks_invalid"),
        ("unknown_active", "unknown_active_run_present"),
        ("duplicate_pid", "legacy_active_process_ids_not_distinct"),
        ("stale_heartbeat", "legacy_active_heartbeat_stale"),
        ("parallel_transition", "legacy_active_parallel_transition_contamination"),
    ],
)
def test_active_legacy_coexistence_is_fail_closed(rows, mutation, expected_state):
    legacy = active_legacy_evidence()
    if mutation == "wrong_node":
        legacy["active_identity"]["node"] = "node006"
    elif mutation == "missing_lock":
        legacy["active_process_observation"]["supervisor"]["lock_fds"].pop()
    elif mutation == "unknown_active":
        legacy["unknown_active"] = True
    elif mutation == "duplicate_pid":
        legacy["active_identity"]["python_solver_pid"] = 102
        legacy["active_process_observation"]["python_solver"]["pid"] = 102
    elif mutation == "stale_heartbeat":
        stale = datetime(2026, 9, 1, 1, 0, tzinfo=UTC).isoformat()
        legacy["active_identity"]["heartbeat_utc"] = stale
        legacy["active_heartbeat_observation"]["timestamp_utc"] = stale
    elif mutation == "parallel_transition":
        legacy["active_identity"]["transition_id"] = hash_value("e")
    plan = coordinator.make_plan(rows, evidence(legacy=legacy))
    assert plan.selected is None
    assert plan.state.legacy_ready is False
    assert plan.state.legacy_coexistence_verified is False
    assert plan.state.legacy_state == expected_state


def test_legacy_terminal_failure_never_releases_parallel_launch(rows):
    plan = coordinator.make_plan(rows, evidence(legacy_state="failure"))
    assert plan.selected is None
    assert plan.state.legacy_terminal is False
    assert plan.state.legacy_state == "legacy_terminal_failure_requires_manual_resolution"


def test_pilots_are_staggered_by_verified_first_heartbeat(rows):
    by_prefix = {row.prefix: row for row in rows}
    first = coordinator.PILOT_PREFIXES[0]
    plan = coordinator.make_plan(rows, evidence({first: run_record(by_prefix[first])}))
    assert plan.selected is not None
    assert plan.selected.prefix == coordinator.PILOT_PREFIXES[1]
    assert plan.state.active_count == 1


def test_unknown_active_blocks_every_new_launch(rows):
    unknown = {
        "all4_w10_11000000_11031250_recert_r9": {
            "state": "unknown_active",
            "interval": ["1.1", "1.103125"],
            "unknown_active": True,
        }
    }
    plan = coordinator.make_plan(rows, evidence(unknown))
    assert plan.selected is None
    assert plan.state.legacy_state == "unknown_active_run_present"


def test_contradictory_terminal_success_unknown_active_blocks(rows):
    by_prefix = {row.prefix: row for row in rows}
    first = coordinator.PILOT_PREFIXES[0]
    record = run_record(by_prefix[first], "terminal_success")
    record["unknown_active"] = True
    plan = coordinator.make_plan(rows, evidence({first: record}))
    assert plan.selected is None
    assert plan.state.legacy_state == "unknown_active_run_present"
    assert coordinator._terminal_success_complete(record, by_prefix[first]) is False


def test_any_prior_pilot_failure_blocks_later_pilot(rows):
    by_prefix = {row.prefix: row for row in rows}
    first, second, _third = coordinator.PILOT_PREFIXES
    runs = {
        first: run_record(by_prefix[first], "terminal_failure"),
        second: run_record(by_prefix[second]),
    }
    plan = coordinator.make_plan(rows, evidence(runs))
    assert plan.selected is None
    assert plan.state.pilot_failure_present is True
    assert all(
        item["reason"] == "pilot_terminal_failure_requires_manual_resolution"
        for item in plan.blocked
        if item["sequence"] != 1
    )


def test_capacity_three_blocks_a_fourth_active_run(rows):
    active = {}
    by_prefix = {row.prefix: row for row in rows}
    for prefix in coordinator.PILOT_PREFIXES:
        active[prefix] = run_record(by_prefix[prefix])
    plan = coordinator.make_plan(rows, evidence(active))
    assert plan.selected is None
    assert plan.state.active_count == 3
    assert plan.state.capacity == 3


def test_pilot_release_requires_complete_terminal_hash_evidence(rows):
    by_prefix = {row.prefix: row for row in rows}
    complete = {
        prefix: run_record(by_prefix[prefix], "terminal_success")
        for prefix in coordinator.PILOT_PREFIXES
    }
    release = {
        "approved": True,
        "all_three_terminal_success": True,
        "serialized_collection_complete": True,
    }
    incomplete = {key: dict(value) for key, value in complete.items()}
    incomplete[coordinator.PILOT_PREFIXES[2]].pop("local_sha256")
    blocked = coordinator.make_plan(rows, evidence(incomplete, release=release))
    assert blocked.state.pilot_released is False
    assert blocked.state.capacity == 3
    assert blocked.selected is None

    released = coordinator.make_plan(rows, evidence(complete, release=release))
    assert released.state.pilot_released is True
    assert released.state.capacity == 6
    assert released.selected is not None
    assert released.selected.prefix not in coordinator.PILOT_PREFIXES


def test_dispatcher_command_invoked_exactly_once_without_retry(rows, tmp_path):
    controller = tmp_path / "python.exe"
    dispatcher = tmp_path / "dispatcher.py"
    controller.write_bytes(b"")
    dispatcher.write_text("# test placeholder\n", encoding="utf-8")
    transition_evidence = tmp_path / "transition.json"
    transition_evidence.write_text("{}\n", encoding="utf-8")
    transition_sha256 = coordinator._file_sha256(transition_evidence)
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 7)

    row = next(row for row in rows if row.prefix == coordinator.PILOT_PREFIXES[0])
    result = coordinator.launch_one(
        row,
        transition_evidence_json=transition_evidence,
        transition_evidence_sha256=transition_sha256,
        root=tmp_path,
        controller_python=controller,
        dispatcher=dispatcher,
        runner=fake_runner,
    )
    assert result == 7
    assert len(calls) == 1
    command, kwargs = calls[0]
    assert command.count("--launch") == 1
    assert command[command.index("--prefix") + 1] == row.prefix
    assert command[command.index("--lower") + 1] == "1.05"
    assert command[command.index("--upper") + 1] == "1.053125"
    assert command[command.index("--transition-evidence-json") + 1] == str(
        transition_evidence.resolve()
    )
    assert command[command.index("--transition-evidence-sha256") + 1] == transition_sha256
    assert kwargs == {"cwd": tmp_path, "check": False}


def test_launch_transition_is_fresh_bound_and_single_use(rows):
    row = next(row for row in rows if row.prefix == coordinator.PILOT_PREFIXES[0])
    value = add_transition(evidence(), row)
    assert coordinator.validate_launch_transition(value, row, now=NOW) == hash_value("c")

    value["transition"]["consumed"] = True
    with pytest.raises(coordinator.CoordinationError, match="unused fail-closed"):
        coordinator.validate_launch_transition(value, row, now=NOW)


def test_launch_one_rejects_changed_transition_without_invocation(rows, tmp_path):
    controller = tmp_path / "python.exe"
    dispatcher = tmp_path / "dispatcher.py"
    transition_evidence = tmp_path / "transition.json"
    controller.write_bytes(b"")
    dispatcher.write_text("# test placeholder\n", encoding="utf-8")
    transition_evidence.write_text("{}\n", encoding="utf-8")
    original_sha256 = coordinator._file_sha256(transition_evidence)
    transition_evidence.write_text('{"changed": true}\n', encoding="utf-8")
    calls = []

    def fake_runner(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    row = next(row for row in rows if row.prefix == coordinator.PILOT_PREFIXES[0])
    with pytest.raises(coordinator.CoordinationError, match="changed before dispatcher"):
        coordinator.launch_one(
            row,
            transition_evidence_json=transition_evidence,
            transition_evidence_sha256=original_sha256,
            root=tmp_path,
            controller_python=controller,
            dispatcher=dispatcher,
            runner=fake_runner,
        )
    assert calls == []
