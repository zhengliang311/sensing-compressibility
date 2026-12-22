from __future__ import annotations

import copy
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "revision" / "collect_stage1_v10k_parallel_evidence_v2.py"
SPEC = importlib.util.spec_from_file_location("stage1_v10k_parallel_collector_v2", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
collector = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = collector
SPEC.loader.exec_module(collector)
coordinator = collector.COORDINATOR
NOW = datetime(2026, 9, 8, 8, 0, tzinfo=UTC)
NOW_TEXT = NOW.strftime("%Y-%m-%dT%H:%M:%SZ")


def claim_audit() -> dict[str, object]:
    empty_nodes = {node: [] for node in collector.BASE.ALL_NODES}
    record = {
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
            "sample_0": copy.deepcopy(empty_nodes),
            "sample_1": copy.deepcopy(empty_nodes),
        },
        "scientific_run_started": False,
        "scientific_result_published": False,
        "automatic_retry_forbidden": True,
        "original_prefix_reusable": False,
        "errors": [],
    }
    return {"records": [record], "unresolved": []}


def snapshot() -> dict[str, object]:
    audit = claim_audit()
    return {
        "claim_only_transition_audit": audit,
        "claim_only_transition_audit_sha256": collector.canonical_digest(audit),
        "claim_only_transition_audit_collected_at_utc": NOW_TEXT,
    }


def legacy_success() -> dict[str, object]:
    hashes = {artifact: "1" * 64 for artifact in coordinator.HASH_ARTIFACTS}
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
        "terminal_record_sha256": "2" * 64,
        "scientific_gate_passed": True,
        "nonoverwriting_local_collection": True,
        "boundary_review_passed": True,
        "remote_sha256": hashes,
        "local_sha256": dict(hashes),
    }


def fake_base_evidence(rows) -> dict[str, object]:
    slot1 = coordinator.PILOT_PREFIXES[0]
    slot1_row = next(row for row in rows if row.prefix == slot1)
    return {
        "schema": coordinator.EVIDENCE_SCHEMA,
        "batch_id": coordinator.BATCH_ID,
        "batch_csv_sha256": coordinator.BATCH_CSV_SHA256,
        "generated_at_utc": NOW_TEXT,
        "generation": 11,
        "collector": {"snapshot_sha256": "3" * 64},
        "legacy": legacy_success(),
        "runs": {
            slot1: {
                "state": "running_first_heartbeat_verified",
                "unknown_active": False,
                "first_heartbeat_verified": True,
                "interval": [str(slot1_row.lower), str(slot1_row.upper)],
            }
        },
    }


@pytest.fixture(scope="module")
def rows():
    return coordinator.load_batch()


def test_exact_live_claim_audit_is_accepted() -> None:
    record = collector.validate_claim_only_live_audit(snapshot())
    assert record["prefix"] == coordinator.CONSUMED_PREFIX
    assert record["classification"] == "certified_pre_intent_claim_consumed"


def test_all_transitive_dependencies_are_pinned_before_execution() -> None:
    assert set(collector.DEPENDENCY_PATHS) == {
        "base_collector",
        "base_coordinator",
        "base_dispatcher",
        "coordinator",
        "dispatcher",
    }
    assert collector.verify_dependency_identities() == dict(collector.EXPECTED_DEPENDENCY_SHA256)


def test_dependency_drift_blocks_before_any_provider_or_session(monkeypatch) -> None:
    calls: list[str] = []

    class NeverProvider:
        def collect(self):
            calls.append("base_provider")
            return {}

    def never_dispatcher():
        calls.append("dispatcher")
        raise AssertionError("dispatcher must not load after dependency drift")

    monkeypatch.setitem(
        collector.EXPECTED_DEPENDENCY_SHA256,
        "dispatcher",
        "0" * 64,
    )
    provider = collector.LiveSnapshotProvider(
        base_provider_factory=lambda: NeverProvider(),
        dispatcher_loader=never_dispatcher,
    )
    with pytest.raises(collector.DependencyIdentityError, match="fingerprint differs"):
        provider.collect()
    assert calls == []


def test_lazy_dispatcher_revalidates_before_module_execution(monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setitem(
        collector.EXPECTED_DEPENDENCY_SHA256,
        "dispatcher",
        "0" * 64,
    )

    def never_load(*_args, **_kwargs):
        calls.append("module")
        raise AssertionError("module must not execute after dependency drift")

    monkeypatch.setattr(collector, "_load_module", never_load)
    with pytest.raises(collector.DependencyIdentityError, match="fingerprint differs"):
        collector.load_dispatcher()
    assert calls == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("classification", "unresolved"),
        ("launch_intent_present", True),
        ("run_directory_present", True),
        ("result_matches", ["old.json"]),
        ("scientific_run_started", True),
        ("original_prefix_reusable", True),
    ],
)
def test_any_old_identity_or_scientific_state_blocks(field: str, value: object) -> None:
    value_snapshot = snapshot()
    audit = value_snapshot["claim_only_transition_audit"]
    audit["records"][0][field] = value
    value_snapshot["claim_only_transition_audit_sha256"] = collector.canonical_digest(audit)
    with pytest.raises(collector.CollectionError, match="record differs"):
        collector.validate_claim_only_live_audit(value_snapshot)


def test_any_old_identity_process_blocks() -> None:
    value = snapshot()
    audit = value["claim_only_transition_audit"]
    audit["records"][0]["process_samples"]["sample_1"]["node003"] = [
        {"pid": 123, "argv": ["old identity"]}
    ]
    value["claim_only_transition_audit_sha256"] = collector.canonical_digest(audit)
    with pytest.raises(collector.CollectionError, match="old-identity process"):
        collector.validate_claim_only_live_audit(value)


def test_live_audit_digest_is_bound() -> None:
    value = snapshot()
    value["claim_only_transition_audit_sha256"] = "0" * 64
    with pytest.raises(collector.CollectionError, match="digest differs"):
        collector.validate_claim_only_live_audit(value)


def test_live_provider_adds_claim_audit_without_launching() -> None:
    calls: list[str] = []

    class BaseProvider:
        def collect(self):
            calls.append("base_inventory")
            return {"base_inventory": True}

    class SessionContext:
        def __enter__(self):
            calls.append("session_enter")
            return self

        def __exit__(self, *_args):
            calls.append("session_exit")

    class V3:
        @staticmethod
        def process_scan(_session, node):
            calls.append(f"scan:{node}")
            return []

        @staticmethod
        def reconciled_pre_science_process_observation(processes):
            assert set(processes) == set(collector.BASE.ALL_NODES)
            return processes

    class Dispatcher:
        RECOVERY_CONTRACT = {}
        RECOVERY_AMENDMENT = coordinator.RECOVERY_AMENDMENT
        RECOVERY_AMENDMENT_SHA256 = coordinator.RECOVERY_AMENDMENT_SHA256
        CLAIM_ONLY_RECONCILIATION = coordinator.CLAIM_RECONCILIATION_LEDGER
        CLAIM_ONLY_RECONCILIATION_SHA256 = coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
        ALL_NODES = collector.BASE.ALL_NODES
        Session = SessionContext
        _v3 = V3

        @staticmethod
        def load_recovery_contract(*_args):
            calls.append("local_recovery_contract")
            return {"fixed": True}

        @staticmethod
        def global_transition_claim_audit(
            _session,
            *,
            reconciled_process_observation,
        ):
            assert set(reconciled_process_observation) == set(collector.BASE.ALL_NODES)
            calls.append("claim_audit")
            return claim_audit()

    provider = collector.LiveSnapshotProvider(
        base_provider_factory=BaseProvider,
        dispatcher_loader=lambda: Dispatcher,
    )
    observed = provider.collect()
    collector.validate_claim_only_live_audit(observed)
    assert calls[0] == "base_inventory"
    assert calls[-1] == "session_exit"
    assert calls.count("claim_audit") == 1
    assert len([value for value in calls if value.startswith("scan:")]) == 7


def test_build_evidence_adds_only_exact_recovery_contract(monkeypatch, rows) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    evidence = collector.build_evidence(snapshot(), rows, None, generated_at=NOW)

    assert evidence["base_batch_id"] == coordinator.BASE_BATCH_ID
    assert evidence["recovery_amendment_sha256"] == (coordinator.RECOVERY_AMENDMENT_SHA256)
    assert evidence["claim_only_reconciliation_ledger_sha256"] == (
        coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
    )
    consumed = evidence["consumed_pre_intent_claims"]
    assert consumed == {
        coordinator.CONSUMED_PREFIX: coordinator.expected_consumed_pre_intent_claim()
    }
    assert len(consumed[coordinator.CONSUMED_PREFIX]) == 13
    assert (
        evidence["collector"]["claim_only_live_audit"]
        == (snapshot()["claim_only_transition_audit"])
    )
    plan = coordinator.make_plan(rows, evidence)
    assert plan.selected is not None
    assert plan.selected.prefix == coordinator.RECOVERY_PREFIX
    assert plan.state.active_count == 1


def test_complete_multi_record_live_audit_is_bound_by_its_full_digest(
    monkeypatch,
    rows,
) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    value = snapshot()
    audit = value["claim_only_transition_audit"]
    audit["records"].insert(
        0,
        {
            "state": "reconciled_pre_science_attempt",
            "prefix": "all4_w10_10437500_10468750_recert_r1",
            "errors": [],
        },
    )
    value["claim_only_transition_audit_sha256"] = collector.canonical_digest(audit)
    evidence = collector.build_evidence(value, rows, None, generated_at=NOW)

    assert evidence["collector"]["claim_only_live_audit"] == audit
    assert evidence["collector"]["claim_only_live_audit_sha256"] == (
        collector.canonical_digest(audit)
    )
    assert coordinator.validate_claim_only_live_audit_binding(evidence) == (
        True,
        "claim_only_live_audit_verified",
    )


def test_read_only_plan_payload_reports_every_blocked_reason(monkeypatch, rows) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    evidence = collector.build_evidence(snapshot(), rows, None, generated_at=NOW)
    slot1 = coordinator.PILOT_PREFIXES[0]
    evidence["runs"][slot1]["remote_observation"] = {
        "exit": {"value": {"status": "complete", "exit_code": 0}},
        "complete": {"value": None},
        "published": {"value": None},
        "log_components": {
            "solver_stderr": {"size": 0, "sha256": "0" * 64},
            "supervisor_stderr": {"size": 0, "sha256": "0" * 64},
        },
    }
    plan = coordinator.make_plan(rows, evidence)
    payload = collector.plan_payload(evidence, plan)

    assert payload["read_only"] is True
    assert payload["write_performed"] is False
    assert payload["blocked"] == list(plan.blocked)
    assert payload["run_diagnostics"][slot1]["state"] == ("running_first_heartbeat_verified")
    assert payload["run_diagnostics"][slot1]["exit"]["exit_code"] == 0
    assert payload["run_diagnostics"][slot1]["stderr_files"]["solver_stderr"]["size"] == 0


def test_authorized_transition_has_exact_supersession(monkeypatch, rows) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    evidence = collector.build_evidence(snapshot(), rows, None, generated_at=NOW)
    authorized, selected = collector.authorize_selected_transition(
        evidence,
        rows,
        coordinator.RECOVERY_PREFIX,
        now=NOW,
    )
    transition = authorized["transition"]
    assert selected.sequence == 5
    assert transition["supersedes"] == coordinator.expected_transition_supersedes()
    assert transition["recovery_amendment_sha256"] == (coordinator.RECOVERY_AMENDMENT_SHA256)
    assert transition["claim_only_reconciliation_ledger_sha256"] == (
        coordinator.CLAIM_RECONCILIATION_LEDGER_SHA256
    )
    assert (
        coordinator.validate_launch_transition(authorized, selected, now=NOW)
        == (transition["transition_id"])
    )


def test_authorization_never_accepts_old_or_unselected_prefix(monkeypatch, rows) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    evidence = collector.build_evidence(snapshot(), rows, None, generated_at=NOW)
    with pytest.raises(collector.CollectionError, match="exact selected r3"):
        collector.authorize_selected_transition(
            evidence,
            rows,
            coordinator.CONSUMED_PREFIX,
            now=NOW,
        )


def test_cli_contains_no_launch_or_force_action() -> None:
    source = MODULE_PATH.read_text(encoding="utf-8")
    assert 'add_argument("--launch"' not in source
    assert 'add_argument("--force"' not in source
    args = collector.parse_args([])
    assert args.write_selected_prefix is None
    assert args.output is None


def test_read_only_main_writes_nothing(monkeypatch, rows, capsys) -> None:
    base = fake_base_evidence(rows)
    monkeypatch.setattr(
        collector.BASE,
        "build_evidence",
        lambda *args, **kwargs: copy.deepcopy(base),
    )
    monkeypatch.setattr(collector.COORDINATOR, "load_batch", lambda: rows)

    class Provider:
        def collect(self):
            return snapshot()

    assert collector.main([], provider_factory=Provider) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["read_only"] is True
    assert payload["write_performed"] is False
    assert payload["selected"]["prefix"] == coordinator.RECOVERY_PREFIX
