from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import os
import sys
import traceback
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "scripts" / "revision" / "reconcile_stage1_v10k_terminal_failure_v1.py"
SPEC = importlib.util.spec_from_file_location("stage1_terminal_failure_reconciler", MODULE_PATH)
assert SPEC is not None and SPEC.loader is not None
reconciler = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = reconciler
SPEC.loader.exec_module(reconciler)


def _file_info(*, exists: bool, sha256: str | None = None, size: int | None = None):
    return {
        "path": "/remote/object",
        "realpath": "/remote/object",
        "exists": exists,
        "is_file": exists,
        "is_dir": False,
        "is_symlink": False,
        "size": size if exists else None,
        "mtime_ns": 1 if exists else None,
        "sha256": sha256 if exists else None,
    }


def _json_observation(payload, sha256: str, size: int = 100):
    return {
        "file": _file_info(exists=True, sha256=sha256, size=size),
        "value": payload,
        "error": None,
    }


def _absent_json():
    return {"file": _file_info(exists=False), "value": None, "error": None}


def _lock_observation():
    return {
        "uid": 1004,
        "records": [
            {"path": path, "held": False, "device": 42, "inode": 100 + index}
            for index, path in enumerate(reconciler.resource_lock_paths())
        ],
        "absence_records": [
            {"path": path, "state": "absent_enoent", "errno": 2}
            for path in reconciler.publication_absence_paths()
        ],
        "process_samples": {
            "before_lock_probe": [],
            "while_free_locks_held": [],
            "after_lock_probe": [],
        },
        "errors": [],
    }


def _raw_observation(stamp: str = "2026-09-08T01:00:00Z"):
    intent_sha = reconciler.INTENT_SHA256
    common = {
        "prefix": reconciler.PREFIX,
        "run_id": reconciler.RUN_ID,
        "interval": [1.05, 1.053125],
        "node": reconciler.NODE,
        "cpu_set": list(reconciler.CPU_SET),
        "batch_id": reconciler.BATCH_ID,
        "transition_id": reconciler.TRANSITION_ID,
        "transition_generation": reconciler.TRANSITION_GENERATION,
        "transition_evidence_sha256": reconciler.TRANSITION_EVIDENCE_SHA256,
        "transition_claim_path": (
            f"{reconciler.REMOTE_ROOT}/.direct_transition_claims/stage1_v10k/"
            f"{reconciler.TRANSITION_ID}.json"
        ),
        "transition_claim_payload_sha256": reconciler.TRANSITION_CLAIM_SHA256,
        "maximum_concurrent_executions": 3,
        "execution_protocol": "parallel_v3",
        "resource_lock_protocol": "one_v10k_per_node_plus_12_cpu_locks_v1",
        "automatic_retry_forbidden": True,
    }
    intent = {
        **common,
        "state": "LAUNCH_INTENT",
        "approved_batch_sha256": reconciler.APPROVED_BATCH_SHA256,
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "runner_sha256": reconciler.RUNNER_SHA256,
        "solver_sha256": reconciler.SOLVER_SHA256,
        "bundle_manifest_sha256": reconciler.BUNDLE_MANIFEST_SHA256,
        "launch_script_sha256": reconciler.LAUNCH_SCRIPT_SHA256,
        "selection_policy": reconciler.SELECTION_POLICY,
        "recovery_of_prefix": "",
        "recovery_of_run_id": "",
    }
    receipt = {
        **common,
        "state": "TRANSITION_CLAIMED",
        "runner_sha256": reconciler.RUNNER_SHA256,
        "dependency_sha256": dict(reconciler.EXPECTED_DEPENDENCY_SHA256),
    }
    runner = {**common, "state": "TRANSITION_CLAIMED"}
    exit_payload = {
        "status": "terminated",
        "exit_code": 90,
        "solver_returncode": -15,
        "finished_at": reconciler.FINISHED_AT,
        "reason": reconciler.TERMINATION_REASON,
    }
    remote = {
        "prefix": reconciler.PREFIX,
        "run_id": reconciler.RUN_ID,
        "intent": _json_observation(intent, intent_sha, reconciler.INTENT_SIZE),
        "receipt": _json_observation(receipt, reconciler.RECEIPT_SHA256, reconciler.RECEIPT_SIZE),
        "runner": _json_observation(
            runner, reconciler.RUNNER_RECORD_SHA256, reconciler.RUNNER_RECORD_SIZE
        ),
        "exit": _json_observation(
            exit_payload,
            reconciler.TERMINAL_RECORD_SHA256,
            reconciler.TERMINAL_RECORD_SIZE,
        ),
        "published": _absent_json(),
        "complete": _absent_json(),
        "remote_paths": {},
        "remote_files": {
            "json": _file_info(exists=False),
            "npz": _file_info(exists=False),
            "time": _file_info(exists=False),
            "log": _file_info(exists=True, sha256="d" * 64, size=1),
        },
        "log_components": {
            "solver_stdout": _file_info(exists=True, sha256="e" * 64, size=1),
            "solver_stderr": _file_info(
                exists=True,
                sha256=reconciler.SOLVER_STDERR_SHA256,
                size=reconciler.SOLVER_STDERR_SIZE,
            ),
            "supervisor_stderr": _file_info(exists=True, sha256=reconciler.EMPTY_SHA256, size=0),
        },
        "active_identity": None,
        "process_absence_verified": True,
    }
    audit = {
        "records": [
            {
                "prefix": reconciler.PREFIX,
                "run_id": reconciler.RUN_ID,
                "transition_id": reconciler.TRANSITION_ID,
                "intent_sha256": intent_sha,
                "claim_sha256": reconciler.TRANSITION_CLAIM_SHA256,
                "evidence_state": None,
                "exit_exists": True,
            }
        ],
        "unresolved": [],
    }
    snapshot = {
        "collected_at_utc": stamp,
        "queue": [],
        "v10k_queue": [],
        "process_scans": {node: [] for node in reconciler.ALL_NODES},
        "identity_process_scans": {
            phase: {
                node: {
                    "identifiers": [reconciler.PREFIX, reconciler.RUN_ID],
                    "matches": [],
                }
                for node in reconciler.ALL_NODES
            }
            for phase in ("before_terminal_stability", "after_terminal_stability")
        },
        "peers": [],
        "records": {reconciler.PREFIX: remote},
        "claim_only_transition_audit": audit,
        "claim_only_transition_audit_sha256": reconciler.canonical_digest(audit),
    }
    evidence = {
        "collector": {"snapshot_sha256": reconciler.canonical_digest(snapshot)},
        "runs": {
            reconciler.PREFIX: {
                "state": "terminal_failure",
                "unknown_active": False,
                "interval": list(reconciler.INTERVAL),
                "run_id": reconciler.RUN_ID,
                "terminal_record_sha256": reconciler.TERMINAL_RECORD_SHA256,
                "remote_process_absence_verified": True,
                "remote_observation": remote,
            }
        },
    }
    return snapshot, evidence, _lock_observation()


def _validated(stamp: str):
    return reconciler.validate_observation(*_raw_observation(stamp))


def test_happy_path_collects_exactly_twice_and_builds_non_scientific_ledger():
    values = iter((_validated("2026-09-08T01:00:00Z"), _validated("2026-09-08T01:01:00Z")))
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        return next(values)

    observations, discarded = reconciler.collect_two_observations(factory)
    assert calls == 2
    assert discarded == ()
    ledger = reconciler.build_ledger(
        observations,
        discarded_transport_failures=discarded,
        created_at=datetime(2026, 9, 8, 1, 2, tzinfo=UTC),
    )
    assert ledger["scientific_run_started"] is True
    assert ledger["scientific_result_published"] is False
    assert ledger["scientific_dependency_eligible"] is False
    assert ledger["original_prefix_reusable"] is False
    assert ledger["replacement_requires_fresh_prefix"] is True
    absence = ledger["process_and_lock_absence_evidence"]
    assert absence["independent_transport_session_count"] == 2
    assert absence["one_transport_session_per_observation"] is True
    assert absence["base_claim_and_lock_probes_share_observation_session"] is True
    transport = ledger["transport_diagnostics"]
    assert transport["whole_observation_attempt_count"] == 2
    assert transport["discarded_incomplete_observation_count"] == 0
    assert transport["command_level_retry_performed"] is False
    assert transport["incomplete_observation_used_as_evidence"] is False
    payload = dict(ledger)
    declared = payload.pop("ledger_payload_sha256")
    assert declared == reconciler.canonical_digest(payload)


@pytest.mark.parametrize(
    "mutation",
    [
        lambda s, e, _l: s["records"][reconciler.PREFIX]["exit"]["value"].__setitem__(
            "exit_code", 0
        ),
        lambda s, e, _l: s["records"][reconciler.PREFIX]["exit"]["value"].__setitem__(
            "reason", "watchdog_timeout"
        ),
        lambda s, e, _l: s["records"][reconciler.PREFIX]["published"]["file"].update(
            {"exists": True, "is_file": True, "sha256": "f" * 64}
        ),
        lambda s, e, _l: s["records"][reconciler.PREFIX]["remote_files"]["npz"].update(
            {"exists": True, "is_file": True, "sha256": "f" * 64}
        ),
        lambda s, e, _l: s["identity_process_scans"]["after_terminal_stability"]["node007"][
            "matches"
        ].append({"matched_identifiers": [reconciler.RUN_ID]}),
        lambda s, e, _l: s["process_scans"].pop("node007"),
        lambda s, e, _l: s["claim_only_transition_audit"].__setitem__(
            "unresolved", ["claim_drift"]
        ),
        lambda s, e, _l: s["claim_only_transition_audit"]["records"][0].__setitem__(
            "claim_sha256", "0" * 64
        ),
        lambda _s, _e, locks: locks["records"][0].__setitem__("held", True),
        lambda _s, _e, locks: locks["absence_records"][0].update({"state": "error", "errno": 13}),
        lambda s, _e, _l: s["records"][reconciler.PREFIX]["intent"]["value"].__setitem__(
            "launch_script_sha256", "0" * 64
        ),
        lambda s, _e, _l: s["records"][reconciler.PREFIX]["receipt"]["value"][
            "dependency_sha256"
        ].pop("sensingcompress/theory/gsp.py"),
        lambda s, _e, _l: s["records"][reconciler.PREFIX]["runner"]["file"].__setitem__(
            "sha256", "0" * 64
        ),
    ],
)
def test_any_terminal_identity_absence_or_lock_drift_blocks(mutation: Callable):
    snapshot, evidence, locks = _raw_observation()
    mutation(snapshot, evidence, locks)
    evidence["collector"]["snapshot_sha256"] = reconciler.canonical_digest(snapshot)
    with pytest.raises(reconciler.ReconciliationError):
        reconciler.validate_observation(snapshot, evidence, locks)


@pytest.mark.parametrize("unexpected_uid", [1005, 1004.0, True, "1004"])
def test_terminal_closure_probe_requires_historical_runner_uid(unexpected_uid):
    snapshot, evidence, locks = _raw_observation()
    locks["uid"] = unexpected_uid
    evidence["collector"]["snapshot_sha256"] = reconciler.canonical_digest(snapshot)
    with pytest.raises(reconciler.ReconciliationError, match="historical runner UID"):
        reconciler.validate_observation(snapshot, evidence, locks)


def test_two_observations_must_have_distinct_snapshots_and_stable_target():
    value = _validated("2026-09-08T01:00:00Z")
    with pytest.raises(reconciler.ReconciliationError, match="unexpectedly repeated"):
        reconciler.collect_two_observations(lambda: copy.deepcopy(value))
    second = _validated("2026-09-08T01:01:00Z")
    second["target_record_sha256"] = "0" * 64
    values = iter((value, second))
    with pytest.raises(reconciler.ReconciliationError, match="target_record_sha256"):
        reconciler.collect_two_observations(lambda: next(values))


def test_transport_only_failure_discards_whole_observation_then_accepts_two_complete():
    values = iter(
        (
            reconciler.TransientObservationTransportError(
                "transient_read_only_transport:operation_4_node_node004_EOFError"
            ),
            _validated("2026-09-08T01:00:00Z"),
            _validated("2026-09-08T01:01:00Z"),
        )
    )
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        value = next(values)
        if isinstance(value, BaseException):
            raise value
        return value

    observations, discarded = reconciler.collect_two_observations(factory)
    assert calls == 3
    assert len(observations) == 2
    assert discarded == (
        "transient_read_only_transport:operation_4_node_node004_EOFError",
    )
    ledger = reconciler.build_ledger(
        observations,
        discarded_transport_failures=discarded,
    )
    assert ledger["transport_diagnostics"] == {
        "whole_observation_attempt_limit": 4,
        "whole_observation_attempt_count": 3,
        "accepted_complete_observation_count": 2,
        "discarded_incomplete_observation_count": 1,
        "discarded_incomplete_observations": list(discarded),
        "command_level_retry_performed": False,
        "incomplete_observation_used_as_evidence": False,
    }


def test_transport_attempt_limit_blocks_without_accepting_partial_evidence():
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        raise reconciler.TransientObservationTransportError(
            "transient_read_only_transport:empty_result_node002"
        )

    with pytest.raises(reconciler.ReconciliationError, match="within 4") as raised:
        reconciler.collect_two_observations(factory)
    assert calls == 4
    assert "discarded_transport_failure_count=4" in str(raised.value)


def test_substantive_observation_failure_is_never_retried():
    calls = 0

    def factory():
        nonlocal calls
        calls += 1
        raise reconciler.ReconciliationError("identity drift")

    with pytest.raises(reconciler.ReconciliationError, match="identity drift"):
        reconciler.collect_two_observations(factory)
    assert calls == 1


def test_ledger_rejects_transport_diagnostic_outside_closed_vocabulary():
    observations = (
        _validated("2026-09-08T01:00:00Z"),
        _validated("2026-09-08T01:01:00Z"),
    )
    with pytest.raises(reconciler.ReconciliationError, match="safe vocabulary"):
        reconciler.build_ledger(
            observations,
            discarded_transport_failures=("secret-bearing arbitrary failure",),
        )


def test_o_excl_output_never_overwrites():
    destination = ROOT / "output" / f"pytest_terminal_oexcl_{uuid.uuid4().hex}.json"
    try:
        target, digest = reconciler.write_o_excl_json(destination, {"ok": True})
        assert target == destination
        assert digest == hashlib.sha256(destination.read_bytes()).hexdigest()
        before = destination.read_bytes()
        with pytest.raises(reconciler.ReconciliationError, match="already exists"):
            reconciler.write_o_excl_json(destination, {"ok": False})
        assert destination.read_bytes() == before
    finally:
        if destination.exists():
            os.chmod(destination, 0o660)
            destination.unlink()


def test_post_create_write_failure_is_reported_unknown_and_never_retried(monkeypatch):
    destination = ROOT / "output" / f"pytest_terminal_partial_{uuid.uuid4().hex}.json"
    original_chmod = os.chmod
    monkeypatch.setattr(reconciler.os, "write", lambda *_args: (_ for _ in ()).throw(OSError("x")))
    try:
        with pytest.raises(reconciler.UnknownLocalWriteError, match="UNKNOWN_OR_PARTIAL"):
            reconciler.write_o_excl_json(destination, {"ok": True})
        assert destination.exists()
        with pytest.raises(reconciler.ReconciliationError, match="already exists"):
            reconciler.write_o_excl_json(destination, {"ok": True})
    finally:
        if destination.exists():
            original_chmod(destination, 0o660)
            destination.unlink()


def test_remote_closure_probe_has_no_persistent_write_or_create_path():
    source = reconciler.REMOTE_TERMINAL_CLOSURE_AUDIT
    assert "O_CREAT" not in source
    assert "os.write" not in source
    assert "before_lock_probe" in source
    assert "while_free_locks_held" in source
    assert "after_lock_probe" in source


def test_live_observations_use_one_distinct_owned_session_each(monkeypatch):
    events: list[tuple[str, int]] = []
    sessions: list[SimpleNamespace] = []

    def new_session():
        session = SimpleNamespace(identifier=len(sessions), entered=False, closed=False)
        sessions.append(session)

        class OwnedContext:
            def __enter__(self):
                session.entered = True
                events.append(("owned_enter", session.identifier))
                return session

            def __exit__(self, *_args):
                session.closed = True
                events.append(("owned_close", session.identifier))

        return OwnedContext()

    base_dispatcher = SimpleNamespace(Session=new_session)
    recovery_dispatcher = SimpleNamespace(verify_immutable_base=lambda: None)

    class BaseProvider:
        def __init__(self, dispatcher_loader):
            self.dispatcher_loader = dispatcher_loader

        def collect(self):
            dispatcher = self.dispatcher_loader()
            with dispatcher.Session() as session:
                assert session.entered and not session.closed
                events.append(("base", session.identifier))
                return {"session": session.identifier}

    class RecoveryProvider:
        def __init__(self, base_provider_factory, dispatcher_loader):
            self.base_provider_factory = base_provider_factory
            self.dispatcher_loader = dispatcher_loader

        def collect(self):
            snapshot = dict(self.base_provider_factory().collect())
            dispatcher = self.dispatcher_loader()
            with dispatcher.Session() as session:
                assert session.entered and not session.closed
                assert session.identifier == snapshot["session"]
                events.append(("claim", session.identifier))
            return snapshot

    collector = SimpleNamespace(
        verify_dependency_identities=lambda: None,
        load_base_dispatcher=lambda: base_dispatcher,
        load_dispatcher=lambda: recovery_dispatcher,
        BASE=SimpleNamespace(LiveSnapshotProvider=BaseProvider),
        LiveSnapshotProvider=RecoveryProvider,
        COORDINATOR=SimpleNamespace(load_batch=lambda: []),
        build_evidence=lambda snapshot, _rows, _ledger: {"session": snapshot["session"]},
    )

    def fake_probe(dispatcher, session):
        assert dispatcher._dispatcher is recovery_dispatcher
        assert session.entered and not session.closed
        events.append(("lock", session.identifier))
        return {"session": session.identifier}

    def fake_validate(snapshot, evidence, locks):
        assert snapshot["session"] == evidence["session"] == locks["session"]
        return {"session": snapshot["session"]}

    monkeypatch.setattr(reconciler, "probe_resource_locks", fake_probe)
    monkeypatch.setattr(reconciler, "validate_observation", fake_validate)

    first = reconciler.collect_live_observation(collector)
    second = reconciler.collect_live_observation(collector)

    assert first == {"session": 0}
    assert second == {"session": 1}
    assert len(sessions) == 2
    assert all(session.closed for session in sessions)
    assert events == [
        ("owned_enter", 0),
        ("base", 0),
        ("claim", 0),
        ("lock", 0),
        ("owned_close", 0),
        ("owned_enter", 1),
        ("base", 1),
        ("claim", 1),
        ("lock", 1),
        ("owned_close", 1),
    ]


def test_live_observation_failure_closes_only_owned_session(monkeypatch):
    state = {"constructed": 0, "closed": 0}

    class OwnedContext:
        def __enter__(self):
            state["constructed"] += 1
            return SimpleNamespace()

        def __exit__(self, *_args):
            state["closed"] += 1

    class FailingBaseProvider:
        def __init__(self, dispatcher_loader):
            self.dispatcher_loader = dispatcher_loader

        def collect(self):
            with self.dispatcher_loader().Session():
                raise RuntimeError("injected collection failure")

    class RecoveryProvider:
        def __init__(self, base_provider_factory, dispatcher_loader):
            self.base_provider_factory = base_provider_factory
            self.dispatcher_loader = dispatcher_loader

        def collect(self):
            return self.base_provider_factory().collect()

    collector = SimpleNamespace(
        verify_dependency_identities=lambda: None,
        load_base_dispatcher=lambda: SimpleNamespace(Session=OwnedContext),
        load_dispatcher=lambda: SimpleNamespace(verify_immutable_base=lambda: None),
        BASE=SimpleNamespace(LiveSnapshotProvider=FailingBaseProvider),
        LiveSnapshotProvider=RecoveryProvider,
    )
    monkeypatch.setattr(
        reconciler,
        "probe_resource_locks",
        lambda *_args: pytest.fail("lock probe must not be reached"),
    )

    with pytest.raises(RuntimeError, match="injected collection failure"):
        reconciler.collect_live_observation(collector)
    assert state == {"constructed": 1, "closed": 1}


@pytest.mark.parametrize(
    ("method", "node", "expected"),
    [
        (
            "login",
            None,
            "transient_read_only_transport:operation_1_login_login_EOFError",
        ),
        (
            "node",
            "node004",
            "transient_read_only_transport:operation_1_node_node004_EOFError",
        ),
    ],
)
def test_contextual_session_reports_safe_operation_without_command(method, node, expected):
    secret_command = "command-containing-sensitive-arguments"

    class FailingSession:
        def login(self, _command, timeout=120):
            raise EOFError

        def node(self, _node, _command, timeout=120):
            raise EOFError

    session = reconciler._ContextualReadOnlySession(FailingSession())
    with pytest.raises(reconciler.ReconciliationError, match=expected) as raised:
        if method == "login":
            session.login(secret_command)
        else:
            session.node(node, secret_command)
    assert secret_command not in str(raised.value)


@pytest.mark.parametrize("method", ["login", "node"])
def test_contextual_session_classifies_empty_minus_one_result(method):
    class EmptyResultSession:
        def login(self, _command, timeout=120):
            return SimpleNamespace(returncode=-1, stdout="", stderr="")

        def node(self, _node, _command, timeout=120):
            return SimpleNamespace(returncode=-1, stdout=b"", stderr=b"")

    session = reconciler._ContextualReadOnlySession(EmptyResultSession())
    with pytest.raises(
        reconciler.TransientObservationTransportError,
        match="transient_read_only_transport:operation_1_",
    ):
        if method == "login":
            session.login("opaque-command")
        else:
            session.node("node002", "opaque-command")


def test_transport_classifier_extracts_only_safe_diagnostic_and_scopes_connect_types():
    sentinel = "sensitive-command-text"
    wrapped = reconciler.TransientObservationTransportError(
        "transient_read_only_transport:operation_9_node_node006_EOFError"
    )
    assert reconciler.classify_transient_transport_exception(wrapped) == (
        "transient_read_only_transport:operation_9_node_node006_EOFError"
    )
    forged = RuntimeError(
        sentinel
        + " transient_read_only_transport:operation_9_node_node006_EOFError trailing"
    )
    assert reconciler.classify_transient_transport_exception(forged) is None
    suffixed = reconciler.TransientObservationTransportError(
        "transient_read_only_transport:operation_9_node_node006_EOFError_SECRET123"
    )
    assert reconciler.classify_transient_transport_exception(suffixed) is None
    mismatched_target = reconciler.TransientObservationTransportError(
        "transient_read_only_transport:operation_9_login_node006_EOFError"
    )
    assert reconciler.classify_transient_transport_exception(mismatched_target) is None
    connect_error = EOFError(sentinel)
    assert reconciler.classify_transient_transport_exception(connect_error) is None
    assert reconciler.classify_transient_transport_exception(
        connect_error,
        during_connect=True,
    ) == "transient_read_only_transport:connect_EOFError"
    legacy = RuntimeError(
        "first broad process-identity probe on node002 failed rc=-1; "
        "stdout=''; stderr=''"
    )
    assert reconciler.classify_transient_transport_exception(legacy) is None
    assert reconciler.classify_transient_transport_exception(
        legacy,
        during_connect=True,
    ) == (
        "transient_read_only_transport:empty_result_node002"
    )


def test_spoofed_transport_exception_name_is_substantive_and_sanitized():
    sentinel = "SECRET_SUFFIX_MUST_NOT_ESCAPE"
    spoofed_eof_type = type("EOFError", (Exception,), {})
    spoofed_paramiko_type = type(
        "SSHException",
        (Exception,),
        {"__module__": "paramiko.ssh_exception"},
    )
    assert reconciler._transport_exception_name(spoofed_paramiko_type(sentinel)) is None

    class FailingSession:
        def node(self, _node, _command, timeout=120):
            raise spoofed_eof_type(sentinel)

    session = reconciler._ContextualReadOnlySession(FailingSession())
    sensitive_command = "sensitive-command"
    with pytest.raises(reconciler.ReconciliationError) as raised:
        session.node("node002", sensitive_command)
    assert not isinstance(raised.value, reconciler.TransientObservationTransportError)
    assert reconciler.classify_transient_transport_exception(raised.value) is None
    rendered = "".join(
        traceback.format_exception(
            type(raised.value),
            raised.value,
            raised.value.__traceback__,
        )
    )
    assert sentinel not in rendered
    assert sensitive_command not in rendered


def test_invalid_transient_diagnostic_is_sanitized_and_never_retried():
    calls = 0
    sentinel = "SECRET_SUFFIX_MUST_NOT_ESCAPE"

    def factory():
        nonlocal calls
        calls += 1
        raise reconciler.TransientObservationTransportError(
            "transient_read_only_transport:operation_1_node_node001_" + sentinel
        )

    with pytest.raises(reconciler.ReconciliationError) as raised:
        reconciler.collect_two_observations(factory)
    assert calls == 1
    assert not isinstance(raised.value, reconciler.TransientObservationTransportError)
    assert sentinel not in str(raised.value)


def test_contextual_session_suppresses_a_sensitive_underlying_exception_chain():
    sentinel = "underlying-transport-echoed-sensitive-command"

    class FailingSession:
        def login(self, _command, timeout=120):
            raise RuntimeError(sentinel)

    session = reconciler._ContextualReadOnlySession(FailingSession())
    with pytest.raises(reconciler.ReconciliationError) as raised:
        session.login("opaque-command")
    rendered = "".join(
        traceback.format_exception(
            type(raised.value),
            raised.value,
            raised.value.__traceback__,
        )
    )
    assert sentinel not in rendered
    assert raised.value.__cause__ is None


def test_cli_has_no_launch_or_force_and_write_arguments_are_paired():
    text = MODULE_PATH.read_text(encoding="utf-8")
    assert 'add_argument("--launch"' not in text
    assert 'add_argument("--force"' not in text
    assert reconciler.main(["--write"], observation_factory=lambda: {}) == 2
    assert reconciler.main(["--output", "logs/x.json"], observation_factory=lambda: {}) == 2


def test_cli_exhausted_transport_never_calls_writer(monkeypatch, capsys):
    calls = {"factory": 0, "writer": 0}

    def factory():
        calls["factory"] += 1
        raise reconciler.TransientObservationTransportError(
            "transient_read_only_transport:connect_SSHException"
        )

    def writer(*_args, **_kwargs):
        calls["writer"] += 1
        pytest.fail("writer must not be reached")

    monkeypatch.setattr(reconciler, "write_o_excl_json", writer)
    result = reconciler.main(
        ["--write", "--output", "logs/transport-exhausted-must-not-exist.json"],
        observation_factory=factory,
    )
    assert result == 2
    assert calls == {"factory": 4, "writer": 0}
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] is False
    assert report["launch_performed"] is False


def test_cli_substantive_or_forged_transport_failure_never_retries_or_writes(
    monkeypatch, capsys
):
    calls = {"factory": 0, "writer": 0}

    def factory():
        calls["factory"] += 1
        raise RuntimeError(
            "substantive failure containing a forged retry token "
            "transient_read_only_transport:operation_1_node_node001_EOFError"
        )

    def writer(*_args, **_kwargs):
        calls["writer"] += 1
        pytest.fail("writer must not be reached")

    monkeypatch.setattr(reconciler, "write_o_excl_json", writer)
    result = reconciler.main(
        ["--write", "--output", "logs/substantive-must-not-exist.json"],
        observation_factory=factory,
    )
    assert result == 2
    assert calls == {"factory": 1, "writer": 0}
    report = json.loads(capsys.readouterr().out)
    assert report["write_performed"] is False
    assert report["launch_performed"] is False


def test_post_write_print_failure_never_reports_write_false(monkeypatch, capsys):
    values = iter(
        (
            _validated("2026-09-08T01:00:00Z"),
            _validated("2026-09-08T01:01:00Z"),
        )
    )
    destination = ROOT / "logs" / "unused-test-ledger.json"
    monkeypatch.setattr(
        reconciler,
        "write_o_excl_json",
        lambda path, _value: (Path(path), "f" * 64),
    )
    original_print = __builtins__["print"] if isinstance(__builtins__, dict) else __builtins__.print
    calls = 0

    def fail_first_print(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise BrokenPipeError("closed stdout")
        return original_print(*args, **kwargs)

    monkeypatch.setattr("builtins.print", fail_first_print)
    result = reconciler.main(
        ["--write", "--output", str(destination)],
        observation_factory=lambda: next(values),
    )
    assert result == 4
    report = json.loads(capsys.readouterr().err)
    assert report["write_performed"] is True
    assert report["automatic_retry_forbidden"] is True
    assert report["output"] == str(destination)
