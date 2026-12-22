from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
if str(REVISION) not in sys.path:
    sys.path.insert(0, str(REVISION))

import run_stage1_v10k_parallel_batch_v5 as coordinator  # noqa: E402


def terminal_remote_record() -> dict[str, object]:
    return {
        "state": "terminal_failure",
        "unknown_active": False,
        "interval": ["1.05", "1.053125"],
        "run_id": coordinator.FAILED_RUN_ID,
        "terminal_record_sha256": coordinator.FAILED_TERMINAL_RECORD_SHA256,
        "remote_process_absence_verified": True,
        "remote_observation": {
            "prefix": coordinator.FAILED_PREFIX,
            "run_id": coordinator.FAILED_RUN_ID,
            "process_absence_verified": True,
            "intent": {
                "value": {
                    "transition_id": coordinator.FAILED_TRANSITION_ID,
                    "transition_evidence_sha256": (coordinator.FAILED_TRANSITION_EVIDENCE_SHA256),
                    "node": "node001",
                    "cpu_set": [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13],
                }
            },
            "receipt": {
                "value": {
                    "transition_id": coordinator.FAILED_TRANSITION_ID,
                    "transition_evidence_sha256": (coordinator.FAILED_TRANSITION_EVIDENCE_SHA256),
                    "node": "node001",
                    "cpu_set": [1, 2, 3, 4, 6, 7, 8, 9, 10, 11, 12, 13],
                }
            },
            "exit": {
                "file": {"sha256": coordinator.FAILED_TERMINAL_RECORD_SHA256},
                "value": {
                    "status": "terminated",
                    "exit_code": 90,
                    "solver_returncode": -15,
                },
            },
        },
    }


def evidence() -> dict[str, object]:
    return {
        "schema": coordinator.EVIDENCE_SCHEMA,
        "v5_recovery_amendment_sha256": coordinator.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": coordinator.TERMINAL_LEDGER_SHA256,
        "terminal_reconciliation_ledger_payload_sha256": (
            coordinator.TERMINAL_LEDGER_PAYLOAD_SHA256
        ),
        "v5_dispatcher_sha256": coordinator.DISPATCHER_SHA256,
        "collector": {
            "boundary_review_ledger_sha256": "b" * 64,
            "collection_ledger_sha256": "c" * 64,
        },
        "terminal_failure_reconciliations": {
            coordinator.FAILED_PREFIX: coordinator.expected_terminal_failure_closure()
        },
        "legacy": {
            "unknown_active": False,
            "boundary_review_passed": True,
            "boundary_review": {
                "boundary_review_passed": True,
                "status": "boundary_review_verified",
            },
            "boundary_review_ledger_sha256": "b" * 64,
            "collection_ledger_sha256": "c" * 64,
        },
        "runs": {coordinator.FAILED_PREFIX: terminal_remote_record()},
    }


@pytest.fixture(autouse=True)
def accepted_base_controls(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        coordinator.V4,
        "validate_claim_only_reconciliation",
        lambda _evidence: (True, "pre_intent_claim_consumption_verified"),
    )
    monkeypatch.setattr(
        coordinator.V4, "_legacy_terminal", lambda _evidence: (True, "legacy_terminal_success")
    )
    monkeypatch.setattr(
        coordinator.V4, "_legacy_active_coexistence", lambda _evidence: (False, "unused")
    )


def heartbeat(prefix: str, row: object, node: str) -> dict[str, object]:
    return {
        "state": "running_first_heartbeat_verified",
        "unknown_active": False,
        "first_heartbeat_verified": True,
        "interval": [str(row.lower), str(row.upper)],
        "run_id": f"run_{prefix}",
        "node": node,
        "remote_identity": {
            "node": node,
            "maximum_concurrent_executions": coordinator.PILOT_CAPACITY,
        },
    }


def terminal_success(row: object) -> dict[str, object]:
    hashes = {name: "a" * 64 for name in coordinator.V4.HASH_ARTIFACTS}
    return {
        "state": "terminal_success",
        "unknown_active": False,
        "terminal_evidence_complete": True,
        "scientific_gate_passed": True,
        "nonoverwriting_local_collection": True,
        "boundary_review_passed": True,
        "interval": [str(row.lower), str(row.upper)],
        "remote_sha256": hashes,
        "local_sha256": copy.deepcopy(hashes),
    }


def test_fixed_graph_replaces_only_sequence3_and_rebinds_dependencies() -> None:
    rows = coordinator.load_batch()
    assert rows[2].prefix == coordinator.RECOVERY_PREFIX
    assert rows[3].depends_on == f"{coordinator.RECOVERY_PREFIX}:child_pass_and_boundary_review"
    assert rows[4].depends_on.endswith(f"{coordinator.RECOVERY_PREFIX}:first_heartbeat_verified")
    assert rows[5].depends_on == f"{coordinator.SLOT2_PREFIX}:child_pass_and_boundary_review"
    assert rows[6].depends_on.endswith(f"{coordinator.SLOT2_PREFIX}:first_heartbeat_verified")


def test_exact_terminal_ledger_and_amendment_are_bound() -> None:
    assert coordinator._sha256(coordinator.TERMINAL_LEDGER) == coordinator.TERMINAL_LEDGER_SHA256
    assert coordinator._sha256(coordinator.V5_AMENDMENT) == coordinator.V5_AMENDMENT_SHA256
    assert coordinator._validate_terminal_ledger()["ledger_payload_sha256"] == (
        coordinator.TERMINAL_LEDGER_PAYLOAD_SHA256
    )


def test_pilot_first_heartbeat_release_order_and_capacity() -> None:
    rows = coordinator.load_batch()
    by_prefix = {row.prefix: row for row in rows}
    value = evidence()
    assert coordinator.make_plan(rows, value).selected.prefix == coordinator.RECOVERY_PREFIX

    value["runs"][coordinator.RECOVERY_PREFIX] = heartbeat(
        coordinator.RECOVERY_PREFIX, by_prefix[coordinator.RECOVERY_PREFIX], "node001"
    )
    plan = coordinator.make_plan(rows, value)
    assert plan.selected.prefix == coordinator.SLOT2_PREFIX
    assert plan.state.capacity == 3

    value["runs"][coordinator.SLOT2_PREFIX] = heartbeat(
        coordinator.SLOT2_PREFIX, by_prefix[coordinator.SLOT2_PREFIX], "node002"
    )
    plan = coordinator.make_plan(rows, value)
    assert plan.selected.prefix == coordinator.SLOT3_PREFIX
    assert plan.state.active_count == 2
    assert plan.state.capacity == 3


def test_post_pilot_expansion_requires_all_terminal_boundary_evidence() -> None:
    rows = coordinator.load_batch()
    by_prefix = {row.prefix: row for row in rows}
    value = evidence()
    for prefix in coordinator.PILOT_PREFIXES:
        value["runs"][prefix] = terminal_success(by_prefix[prefix])
    value["pilot_release"] = {
        "approved": True,
        "all_three_terminal_success": True,
        "serialized_collection_complete": True,
    }
    state = coordinator.build_state(rows, value)
    assert state.pilot_released is True
    assert state.capacity == 6
    plan = coordinator.make_plan(rows, value)
    # Sequence 2 is the first ordinary row and depends directly on the now
    # strictly projected legacy terminal evidence.  It must not be masked by
    # the later sequence-4 child.
    assert plan.selected.sequence == 2
    command = coordinator.dispatcher_command(plan.selected, coordinator.TERMINAL_LEDGER, "c" * 64)
    assert command[command.index("--recovery-disposition") + 1] == "fresh_base_child"
    assert command[command.index("--recovery-of-prefix") + 1] == (
        f"fresh_parent:{plan.selected.parent_prefix}"
    )
    value["runs"][coordinator.SLOT2_PREFIX]["boundary_review_passed"] = False
    assert coordinator.build_state(rows, value).capacity == 3


def test_dispatcher_invocation_is_pinned_isolated_bootstrap() -> None:
    row = coordinator.load_batch()[2]
    command = coordinator.dispatcher_command(row, coordinator.TERMINAL_LEDGER, "c" * 64)
    assert command[:5] == [
        str(coordinator.CONTROLLER_PYTHON),
        "-I",
        "-B",
        "-S",
        "-c",
    ]
    assert coordinator.BOOTSTRAP_MEMORY_LOADER in command
    assert str(coordinator.BOOTSTRAP) in command
    assert command[command.index("--expected-bootstrap-sha256") + 1] == (
        coordinator.BOOTSTRAP_SHA256
    )
    assert command[command.index("--expected-payload-sha256") + 1] == (
        coordinator.DISPATCHER_SHA256
    )
    assert command[command.index("--payload") + 1] == str(coordinator.DISPATCHER)
    assert command.count("--") == 1


def released_evidence_for(target_sequence: int) -> dict[str, object]:
    rows = coordinator.load_batch()
    by_prefix = {row.prefix: row for row in rows}
    value = evidence()
    if target_sequence == 3:
        return value
    if target_sequence == 5:
        value["runs"][coordinator.RECOVERY_PREFIX] = heartbeat(
            coordinator.RECOVERY_PREFIX,
            by_prefix[coordinator.RECOVERY_PREFIX],
            "node001",
        )
        return value
    if target_sequence == 7:
        value["runs"][coordinator.RECOVERY_PREFIX] = heartbeat(
            coordinator.RECOVERY_PREFIX,
            by_prefix[coordinator.RECOVERY_PREFIX],
            "node001",
        )
        value["runs"][coordinator.SLOT2_PREFIX] = heartbeat(
            coordinator.SLOT2_PREFIX,
            by_prefix[coordinator.SLOT2_PREFIX],
            "node002",
        )
        return value
    for prefix in coordinator.PILOT_PREFIXES:
        value["runs"][prefix] = terminal_success(by_prefix[prefix])
    for row in rows:
        if row.sequence != 1 and row.sequence < target_sequence:
            value["runs"][row.prefix] = terminal_success(row)
    value["pilot_release"] = {
        "approved": True,
        "all_three_terminal_success": True,
        "serialized_collection_complete": True,
    }
    return value


@pytest.mark.parametrize("target_sequence", range(2, 21))
def test_every_sequence_2_through_20_is_reachable_and_dispatchable(
    target_sequence: int,
) -> None:
    rows = coordinator.load_batch()
    value = released_evidence_for(target_sequence)
    plan = coordinator.make_plan(rows, value)
    assert plan.selected is not None, (target_sequence, plan.blocked)
    assert plan.selected.sequence == target_sequence
    command = coordinator.dispatcher_command(plan.selected, coordinator.TERMINAL_LEDGER, "d" * 64)
    assert command.count("--launch") == 1
    assert not any("force" in token.lower() for token in command)


def transition_evidence_for(target_sequence: int) -> tuple[dict[str, object], object]:
    value = released_evidence_for(target_sequence)
    rows = coordinator.load_batch()
    plan = coordinator.make_plan(rows, value)
    assert plan.selected is not None
    row = plan.selected
    generated = datetime.now(UTC)
    value["generated_at_utc"] = generated.strftime("%Y-%m-%dT%H:%M:%SZ")
    value["generation"] = 17
    value["collector"]["snapshot_sha256"] = "e" * 64
    derivation = coordinator.CONTRACT.transition_derivation(
        snapshot_sha256="e" * 64,
        generation=17,
        row=row,
    )
    value["transition"] = {
        "transition_id": coordinator.CONTRACT.transition_id_for(derivation),
        "state": coordinator.TRANSITION_STATE,
        "batch_id": coordinator.BATCH_ID,
        "base_batch_id": coordinator.BASE_BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "v5_recovery_amendment_sha256": coordinator.V5_AMENDMENT_SHA256,
        "terminal_reconciliation_ledger_sha256": coordinator.TERMINAL_LEDGER_SHA256,
        "evidence_generation": 17,
        "prefix": row.prefix,
        "interval": [str(row.lower), str(row.upper)],
        "unknown_active": False,
        "single_use": True,
        "consumed": False,
        "launch_attempts": 0,
        "automatic_retry": False,
        "supersedes": coordinator.expected_lineage_for(row),
        "maximum_concurrent_executions": plan.state.capacity,
        "runtime_lineage": coordinator.CONTRACT.runtime_lineage_for(row, plan.state.capacity),
        "derivation": derivation,
    }
    return value, row


def test_transition_id_is_recomputed_from_canonical_derivation() -> None:
    value, row = transition_evidence_for(2)
    transition_id = coordinator.validate_launch_transition(value, row)
    assert transition_id == value["transition"]["transition_id"]
    value["transition"]["transition_id"] = "0" * 64
    with pytest.raises(coordinator.CoordinationError, match="canonical|identity"):
        coordinator.validate_launch_transition(value, row)


@pytest.mark.parametrize("field", ["derivation", "runtime_lineage", "maximum"])
def test_transition_derivation_lineage_and_capacity_fail_closed(field: str) -> None:
    value, row = transition_evidence_for(2)
    if field == "derivation":
        value["transition"]["derivation"]["generation"] = 99
    elif field == "runtime_lineage":
        value["transition"]["runtime_lineage"]["recovery_depth"] = 99
    else:
        value["transition"]["maximum_concurrent_executions"] = 3
    with pytest.raises(coordinator.CoordinationError, match="canonical|identity"):
        coordinator.validate_launch_transition(value, row)


def test_fresh_remote_active_identities_must_use_distinct_cpu_nodes() -> None:
    rows = coordinator.load_batch()
    by_prefix = {row.prefix: row for row in rows}
    value = evidence()
    value["runs"][coordinator.RECOVERY_PREFIX] = heartbeat(
        coordinator.RECOVERY_PREFIX, by_prefix[coordinator.RECOVERY_PREFIX], "node002"
    )
    value["runs"][coordinator.SLOT2_PREFIX] = heartbeat(
        coordinator.SLOT2_PREFIX, by_prefix[coordinator.SLOT2_PREFIX], "node002"
    )
    valid, reason = coordinator.validate_control_evidence(value)
    assert valid is False
    assert reason == "active_v10k_nodes_are_not_distinct"


def test_active_capacity_is_exactly_three_before_release_and_six_after() -> None:
    rows = coordinator.load_batch()
    by_prefix = {row.prefix: row for row in rows}
    value = evidence()
    value["runs"][coordinator.RECOVERY_PREFIX] = heartbeat(
        coordinator.RECOVERY_PREFIX,
        by_prefix[coordinator.RECOVERY_PREFIX],
        "node001",
    )
    value["runs"][coordinator.RECOVERY_PREFIX]["remote_identity"][
        "maximum_concurrent_executions"
    ] = 6
    valid, reason = coordinator.validate_control_evidence(value)
    assert valid is False
    assert reason == "active_remote_node_or_capacity_identity_differs"

    value = evidence()
    for node, row in zip(
        ("node001", "node002", "node003", "node004"),
        (rows[2], rows[4], rows[6], rows[1]),
        strict=True,
    ):
        value["runs"][row.prefix] = heartbeat(row.prefix, row, node)
    valid, reason = coordinator.validate_control_evidence(value)
    assert valid is False
    assert reason == "active_v10k_count_exceeds_current_capacity"

    value = released_evidence_for(2)
    value["runs"][rows[1].prefix] = heartbeat(rows[1].prefix, rows[1], "node001")
    valid, reason = coordinator.validate_control_evidence(value)
    assert valid is False
    assert reason == "active_remote_node_or_capacity_identity_differs"


def test_legacy_terminal_projection_requires_review_and_collection_bindings() -> None:
    value = evidence()
    valid, state = coordinator._legacy_terminal_boundary(value)
    assert valid is True
    assert state == "legacy_terminal_success_and_boundary_review"
    value["legacy"]["collection_ledger_sha256"] = "f" * 64
    valid, state = coordinator._legacy_terminal_boundary(value)
    assert valid is False
    assert state == "legacy_terminal_boundary_projection_incomplete"


@pytest.mark.parametrize(
    "mutation",
    ["ledger", "payload", "dispatcher", "closure", "old_run", "replacement_reappears"],
)
def test_every_stale_or_tampered_identity_fails_closed(mutation: str) -> None:
    value = evidence()
    if mutation == "ledger":
        value["terminal_reconciliation_ledger_sha256"] = "0" * 64
    elif mutation == "payload":
        value["terminal_reconciliation_ledger_payload_sha256"] = "0" * 64
    elif mutation == "dispatcher":
        value["v5_dispatcher_sha256"] = "0" * 64
    elif mutation == "closure":
        value["terminal_failure_reconciliations"][coordinator.FAILED_PREFIX]["prefix_reusable"] = (
            True
        )
    elif mutation == "old_run":
        value["runs"][coordinator.FAILED_PREFIX]["unknown_active"] = True
    else:
        value["runs"][coordinator.RECOVERY_PREFIX] = {"unknown_active": True}
    valid, _reason = coordinator.validate_control_evidence(value)
    assert valid is False


def test_dispatch_command_is_single_launch_and_has_no_force() -> None:
    rows = coordinator.load_batch()
    expected = {
        3: coordinator.FAILED_PREFIX,
        5: coordinator.V4.CONSUMED_PREFIX,
        7: f"fresh_parent:{rows[6].parent_prefix}",
    }
    for index in (2, 4, 6):
        row = rows[index]
        command = coordinator.dispatcher_command(row, coordinator.TERMINAL_LEDGER, "b" * 64)
        assert command.count("--launch") == 1
        assert not any("force" in token.lower() for token in command)
        assert command[command.index("--recovery-of-prefix") + 1] == expected[row.sequence]


def test_default_cli_is_read_only(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(coordinator, "verify_canonical_repo", lambda: None)
    assert coordinator.main([]) == 0
    output = capsys.readouterr().out
    assert '"launch_performed": false' in output


def _invocation_test_directory(monkeypatch: pytest.MonkeyPatch) -> tuple[Path, list[int]]:
    directory = (
        REVISION.parents[1] / "output" / f"test_stage1_v5_invocation_claim_{uuid.uuid4().hex}"
    )
    directory.mkdir(parents=True)
    closed: list[int] = []
    monkeypatch.setattr(
        coordinator,
        "_secure_invocation_claim_directory",
        lambda: (directory, (76, 77)),
    )
    monkeypatch.setattr(coordinator, "_verify_windows_directory_seal", lambda _handle: None)
    monkeypatch.setattr(coordinator, "_close_windows_handle", lambda handle: closed.append(handle))
    return directory, closed


def test_launch_invocation_claim_binds_full_row_lineage_capacity_and_argv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory, closed = _invocation_test_directory(monkeypatch)
    row = coordinator.load_batch()[2]
    command = ["fixed-python", "--", "--launch", row.prefix]
    claim = coordinator.consume_launch_invocation(
        row=row,
        transition_id="a" * 64,
        transition_evidence_sha256="b" * 64,
        capacity=coordinator.PILOT_CAPACITY,
        command=command,
    )
    payload = json.loads((directory / f"{'a' * 64}.json").read_bytes())
    assert payload["selected_row"]["sequence"] == row.sequence
    assert payload["selected_row"]["interval"] == [str(row.lower), str(row.upper)]
    assert payload["supersedes"] == coordinator.expected_lineage_for(row)
    assert payload["runtime_lineage"] == coordinator.CONTRACT.runtime_lineage_for(row, 3)
    assert payload["maximum_concurrent_executions"] == 3
    assert (
        payload["canonical_argv_sha256"]
        == hashlib.sha256(coordinator.CONTRACT.canonical_bytes(command)).hexdigest()
    )
    assert (
        payload["dispatcher_payload_argv_sha256"]
        == hashlib.sha256(
            coordinator.CONTRACT.canonical_bytes(command[command.index("--") + 1 :])
        ).hexdigest()
    )
    for handle in reversed(claim["directory_handles"]):
        coordinator._close_windows_handle(handle)
    assert closed == [77, 76]


def test_canonical_transition_to_invocation_claim_end_to_end(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory, closed = _invocation_test_directory(monkeypatch)
    evidence_value, row = transition_evidence_for(2)
    transition_id = coordinator.validate_launch_transition(evidence_value, row)
    encoded_evidence = coordinator.CONTRACT.canonical_bytes(evidence_value)
    evidence_sha256 = hashlib.sha256(encoded_evidence).hexdigest()
    command = coordinator.dispatcher_command(
        row,
        coordinator.TERMINAL_LEDGER,
        evidence_sha256,
    )
    claim = coordinator.consume_launch_invocation(
        row=row,
        transition_id=transition_id,
        transition_evidence_sha256=evidence_sha256,
        capacity=coordinator.POST_PILOT_CAPACITY,
        command=command,
    )
    payload = json.loads((directory / f"{transition_id}.json").read_bytes())
    assert payload["transition_id"] == evidence_value["transition"]["transition_id"]
    assert payload["runtime_lineage"] == evidence_value["transition"]["runtime_lineage"]
    assert (
        payload["dispatcher_payload_argv_sha256"]
        == hashlib.sha256(
            coordinator.CONTRACT.canonical_bytes(command[command.index("--") + 1 :])
        ).hexdigest()
    )
    datetime.strptime(evidence_value["generated_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    datetime.strptime(payload["created_at_utc"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)
    for handle in reversed(claim["directory_handles"]):
        coordinator._close_windows_handle(handle)
    assert closed == [77, 76]


def test_concurrent_double_invocation_consumes_transition_exactly_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _directory, _closed = _invocation_test_directory(monkeypatch)
    row = coordinator.load_batch()[2]

    def attempt():
        return coordinator.consume_launch_invocation(
            row=row,
            transition_id="c" * 64,
            transition_evidence_sha256="d" * 64,
            capacity=3,
            command=["fixed", "--", "--launch"],
        )

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = (pool.submit(attempt), pool.submit(attempt))
        outcomes = [future.exception() or future.result() for future in futures]
    successes = [value for value in outcomes if isinstance(value, dict)]
    failures = [value for value in outcomes if isinstance(value, coordinator.CoordinationError)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert "fresh collection" in str(failures[0])
    for handle in reversed(successes[0]["directory_handles"]):
        coordinator._close_windows_handle(handle)


def _launch_evidence_file(row, transition_id: str) -> tuple[Path, str]:
    path = (
        REVISION.parents[1] / "output" / f"test_stage1_v5_launch_evidence_{uuid.uuid4().hex}.json"
    )
    payload = {
        "transition": {
            "transition_id": transition_id,
            "prefix": row.prefix,
            "maximum_concurrent_executions": 3,
        }
    }
    path.write_bytes(coordinator.CONTRACT.canonical_bytes(payload))
    return path, hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("spawn_exception", [False, True])
def test_spawn_failure_or_nonzero_dispatcher_permanently_consumes_transition(
    monkeypatch: pytest.MonkeyPatch, spawn_exception: bool
) -> None:
    directory, closed = _invocation_test_directory(monkeypatch)
    row = coordinator.load_batch()[2]
    transition_id = ("e" if spawn_exception else "f") * 64
    evidence_path, evidence_sha256 = _launch_evidence_file(row, transition_id)
    monkeypatch.setattr(
        coordinator,
        "dispatcher_command",
        lambda *_a, **_k: ["fixed", "--", "--launch"],
    )
    original_stable = coordinator._stable_source
    monkeypatch.setattr(
        coordinator,
        "_stable_source",
        lambda path, sha: (
            (path.resolve(strict=True), path.read_bytes())
            if path in {coordinator.DISPATCHER, coordinator.BOOTSTRAP}
            else original_stable(path, sha)
        ),
    )

    def fake_runner(*_args, **_kwargs):
        if spawn_exception:
            raise OSError("spawn ambiguity")
        return SimpleNamespace(returncode=2)

    if spawn_exception:
        with pytest.raises(OSError, match="spawn ambiguity"):
            coordinator.launch_one(
                row,
                transition_evidence_json=evidence_path,
                transition_evidence_sha256=evidence_sha256,
                transition_id=transition_id,
                runner=fake_runner,
            )
    else:
        assert (
            coordinator.launch_one(
                row,
                transition_evidence_json=evidence_path,
                transition_evidence_sha256=evidence_sha256,
                transition_id=transition_id,
                runner=fake_runner,
            )
            == 2
        )
    assert (directory / f"{transition_id}.json").is_file()
    outcome = next(directory.glob(f"{transition_id}.*.outcome.json"))
    assert json.loads(outcome.read_bytes())["state"] == "UNKNOWN_ACTIVE"
    assert closed[-2:] == [77, 76]


def test_existing_tampered_or_stale_claim_blocks_but_different_transition_is_fresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    directory, _closed = _invocation_test_directory(monkeypatch)
    row = coordinator.load_batch()[2]
    stale = "1" * 64
    (directory / f"{stale}.json").write_text("tampered and expired", encoding="utf-8")
    with pytest.raises(coordinator.CoordinationError, match="fresh collection"):
        coordinator.consume_launch_invocation(
            row=row,
            transition_id=stale,
            transition_evidence_sha256="2" * 64,
            capacity=3,
            command=["fixed", "--", "--launch"],
        )
    fresh = coordinator.consume_launch_invocation(
        row=row,
        transition_id="3" * 64,
        transition_evidence_sha256="4" * 64,
        capacity=3,
        command=["fixed", "--", "--launch"],
    )
    assert Path(fresh["claim_path"]).is_file()
    for handle in reversed(fresh["directory_handles"]):
        coordinator._close_windows_handle(handle)


@pytest.mark.skipif(os.name != "nt", reason="Windows directory sealing contract")
def test_windows_directory_seal_is_really_reachable(tmp_path: Path) -> None:
    handle = coordinator._open_windows_directory_seal(tmp_path)
    try:
        coordinator._verify_windows_directory_seal(handle)
    finally:
        coordinator._close_windows_handle(handle)


@pytest.mark.skipif(os.name != "nt", reason="Windows directory sealing contract")
def test_claim_directory_failure_after_child_open_releases_both_real_handles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    child = logs / "claims"
    monkeypatch.setattr(coordinator, "LOCAL_ROOT", tmp_path)
    monkeypatch.setattr(coordinator, "INVOCATION_CLAIM_DIR", child)
    original_verify = coordinator._verify_windows_directory_seal
    calls = 0

    def fail_after_child_open(handle: int) -> None:
        nonlocal calls
        calls += 1
        original_verify(handle)
        if calls == 3:
            raise coordinator.CoordinationError("injected after child open")

    monkeypatch.setattr(coordinator, "_verify_windows_directory_seal", fail_after_child_open)
    with pytest.raises(coordinator.CoordinationError, match="injected"):
        coordinator._secure_invocation_claim_directory()
    moved_child = logs / "claims_moved"
    child.rename(moved_child)
    moved_child.rename(child)
    moved_logs = tmp_path / "logs_moved"
    logs.rename(moved_logs)
    moved_logs.rename(logs)


@pytest.mark.skipif(os.name != "nt", reason="Windows directory sealing contract")
@pytest.mark.parametrize("stage", ["self_read", "stable", "payload", "argv", "write"])
def test_claim_construction_failure_releases_real_parent_and_child_handles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    logs = tmp_path / "logs"
    logs.mkdir()
    child = logs / "claims"
    row = coordinator.load_batch()[2]
    monkeypatch.setattr(coordinator, "LOCAL_ROOT", tmp_path)
    monkeypatch.setattr(coordinator, "INVOCATION_CLAIM_DIR", child)
    command = ["fixed", "--", "--launch"]
    if stage == "self_read":
        original_read = Path.read_bytes

        def fail_self(path: Path) -> bytes:
            if path.resolve(strict=True) == Path(coordinator.__file__).resolve(strict=True):
                raise OSError("injected self read")
            return original_read(path)

        monkeypatch.setattr(Path, "read_bytes", fail_self)
    elif stage == "stable":
        monkeypatch.setattr(
            coordinator,
            "_stable_source",
            lambda *_a, **_k: (_ for _ in ()).throw(OSError("injected stable")),
        )
    elif stage == "payload":
        monkeypatch.setattr(
            coordinator,
            "expected_lineage_for",
            lambda *_a, **_k: (_ for _ in ()).throw(ValueError("injected payload")),
        )
    elif stage == "argv":
        command = ["fixed-without-boundary"]
    else:
        monkeypatch.setattr(
            coordinator,
            "_write_o_excl_json",
            lambda *_a, **_k: (_ for _ in ()).throw(OSError("injected write")),
        )
    with pytest.raises((OSError, ValueError, coordinator.CoordinationError)):
        coordinator.consume_launch_invocation(
            row=row,
            transition_id="9" * 64,
            transition_evidence_sha256="8" * 64,
            capacity=3,
            command=command,
        )
    moved_child = logs / "claims_moved"
    child.rename(moved_child)
    moved_child.rename(child)
    moved_logs = tmp_path / "logs_moved"
    logs.rename(moved_logs)
    moved_logs.rename(logs)


def test_parent_reparse_is_rejected_before_invocation_record_creation(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(coordinator, "_path_is_reparse", lambda _path: True)
    with pytest.raises(coordinator.CoordinationError, match="parent path is unsafe"):
        coordinator._secure_invocation_claim_directory()
