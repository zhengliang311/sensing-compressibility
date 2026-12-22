from __future__ import annotations

import argparse
import base64
import hashlib
import importlib.util
import json
import shlex
import subprocess
import sys
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path

import paramiko
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT_DIR = ROOT / "scripts" / "revision"
SCRIPT = SCRIPT_DIR / "dispatch_stage1_v10k_parallel_v3_via_gpu2.py"
sys.path.insert(0, str(SCRIPT_DIR))
SPEC = importlib.util.spec_from_file_location("stage1_parallel_dispatcher_v3", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
dispatcher = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = dispatcher
SPEC.loader.exec_module(dispatcher)


class FakeHostKey:
    def __init__(self, key_type: str, payload: bytes) -> None:
        self._key_type = key_type
        self._payload = payload

    def get_name(self) -> str:
        return self._key_type

    def asbytes(self) -> bytes:
        return self._payload


def test_pinned_host_key_policy_accepts_only_exact_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b"exact-gateway-public-key"
    monkeypatch.setitem(
        dispatcher.EXPECTED_TRANSPORT_HOST_KEY_SHA256,
        "gateway",
        hashlib.sha256(payload).hexdigest(),
    )
    policy = dispatcher.PinnedHostKeyPolicy("gateway")
    policy.missing_host_key(
        object(),
        "tf290q6n.zjz-service.cn",
        FakeHostKey("ssh-ed25519", payload),
    )
    with pytest.raises(paramiko.SSHException, match="pinned SSH host key mismatch"):
        policy.missing_host_key(
            object(),
            "tf290q6n.zjz-service.cn",
            FakeHostKey("ssh-ed25519", b"different-key"),
        )
    with pytest.raises(paramiko.SSHException, match="pinned SSH host key mismatch"):
        policy.missing_host_key(
            object(),
            "tf290q6n.zjz-service.cn",
            FakeHostKey("ssh-rsa", payload),
        )


def contract(**overrides: object) -> argparse.Namespace:
    values: dict[str, object] = {
        "prefix": "all4_w10_10468750_10500000_recert_r2",
        "lower": 1.046875,
        "upper": 1.05,
        "batch_id": "stage1_v10k_parallel_v3_20260901",
        "recovery_of_prefix": "",
        "recovery_of_run_id": "",
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def test_configure_contract_requires_prefix_interval_identity() -> None:
    dispatcher.configure_contract(contract())
    assert dispatcher.PREFIX == "all4_w10_10468750_10500000_recert_r2"
    assert dispatcher.LOWER == 1.046875
    assert dispatcher.UPPER == 1.05
    with pytest.raises(dispatcher.SafetyError, match="prefix/interval mismatch"):
        dispatcher.configure_contract(contract(upper=1.051))


def test_configure_contract_rejects_non_recert_prefix() -> None:
    with pytest.raises(dispatcher.SafetyError, match="prefix must be"):
        dispatcher.configure_contract(contract(prefix="unsafe_prefix"))


def install_peer_stubs(
    monkeypatch: pytest.MonkeyPatch,
    peers_by_node: dict[str, dict[str, object]],
) -> None:
    monkeypatch.setattr(
        dispatcher,
        "queue_snapshot",
        lambda _session: ([], {node: [] for node in dispatcher.ALL_NODES}),
    )
    monkeypatch.setattr(
        dispatcher,
        "process_scan",
        lambda _session, node: ["peer"] if node in peers_by_node else [],
    )
    monkeypatch.setattr(
        dispatcher,
        "_authorized_peer",
        lambda _session, node, _lines: peers_by_node[node],
    )
    monkeypatch.setattr(
        dispatcher,
        "global_parallel_intent_audit",
        lambda _session, _active, **_kwargs: {"records": [], "unresolved": []},
    )
    monkeypatch.setattr(
        dispatcher,
        "global_transition_claim_audit",
        lambda _session, **_kwargs: {"records": [], "unresolved": []},
    )


def peer(
    node: str,
    run_id: str,
    prefix: str,
    lower: float,
    upper: float,
) -> dict[str, object]:
    return {
        "node": node,
        "run_id": run_id,
        "prefix": prefix,
        "cpu_set": list(range(12)),
        "legacy": node == "node007",
        "supervisor_pid": 100,
        "heartbeat_utc": "2026-09-01T00:00:00Z",
        "lower": lower,
        "upper": upper,
    }


def test_pre_audit_allows_registered_peers_below_capacity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatcher.configure_contract(contract())
    peers = {
        "node007": peer(
            "node007",
            dispatcher.LEGACY_RUN_ID,
            dispatcher.LEGACY_PREFIX,
            1.04375,
            1.046875,
        ),
        "node005": peer(
            "node005",
            "pv3_10500000_10531250_20260901T020000Z_deadbeef",
            "all4_w10_10500000_10531250_recert_r2",
            1.05,
            1.053125,
        ),
    }
    install_peer_stubs(monkeypatch, peers)
    result = dispatcher.singleton_audit(object(), "pre")
    assert result["occupied_nodes"] == ["node005", "node007"]
    assert len(result["peers"]) == 2
    assert len(result["parallel_peers"]) == 1


def test_pre_audit_rejects_capacity_exhaustion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatcher.configure_contract(contract())
    peers = {
        "node007": peer(
            "node007",
            dispatcher.LEGACY_RUN_ID,
            dispatcher.LEGACY_PREFIX,
            1.04375,
            1.046875,
        ),
        "node005": peer(
            "node005",
            "pv3_10500000_10531250_20260901T020000Z_deadbeef",
            "all4_w10_10500000_10531250_recert_r2",
            1.05,
            1.053125,
        ),
        "node002": peer(
            "node002",
            "pv3_07500000_07750000_20260901T021500Z_feedface",
            "all4_w10_07500000_07750000_recert_r2",
            0.75,
            0.775,
        ),
        "node004": peer(
            "node004",
            "pv3_09000000_09250000_20260901T022000Z_cafebabe",
            "all4_w10_09000000_09250000_recert_r2",
            0.9,
            0.925,
        ),
    }
    install_peer_stubs(monkeypatch, peers)
    with pytest.raises(dispatcher.SafetyError, match="capacity is full"):
        dispatcher.singleton_audit(object(), "pre")


def test_peer_audit_rejects_duplicate_prefix(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    dispatcher.configure_contract(contract())
    duplicated = "all4_w10_10500000_10531250_recert_r2"
    peers = {
        "node005": peer(
            "node005",
            "pv3_10500000_10531250_20260901T020000Z_deadbeef",
            duplicated,
            1.05,
            1.053125,
        ),
        "node002": peer(
            "node002",
            "pv3_10500000_10531250_20260901T021500Z_feedface",
            duplicated,
            1.05,
            1.053125,
        ),
    }
    install_peer_stubs(monkeypatch, peers)
    with pytest.raises(dispatcher.SafetyError, match="duplicate peer"):
        dispatcher.singleton_audit(object(), "pre")


def test_unknown_runner_is_fail_closed() -> None:
    with pytest.raises(dispatcher.SafetyError, match="unknown or duplicate"):
        dispatcher._authorized_peer(object(), "node003", ["123 /tmp/unregistered.py"])


def test_legacy_runner_json_need_not_repeat_run_id_but_receipt_and_heartbeat_do(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cpus = [6, 9, 11, 12, 13, 14, 15, 16, 24, 27, 30, 31]
    cpu_text = ",".join(map(str, cpus))
    runner_line = (
        "123 /remote/stage1_v10k_direct_runner.py "
        f"--run-id {dispatcher.LEGACY_RUN_ID} --prefix {dispatcher.LEGACY_PREFIX} "
        f"--expected-node {dispatcher.LEGACY_NODE} --cpu-set {cpu_text} "
        f"--lower {dispatcher.LEGACY_INTERVAL[0]} --upper {dispatcher.LEGACY_INTERVAL[1]}"
    )
    runner_argv = shlex.split(runner_line)[1:]
    lines = [
        runner_line,
        (
            f"124 /usr/bin/time --run-id {dispatcher.LEGACY_RUN_ID} "
            "stage1_slepc_spectrum_slice.py"
        ),
        (
            f"125 python stage1_slepc_spectrum_slice.py --run-id "
            f"{dispatcher.LEGACY_RUN_ID}"
        ),
    ]
    lock_paths = [dispatcher.LEGACY_GLOBAL_LOCK] + [
        (
            f"{dispatcher.REMOTE_ROOT}/.direct_locks/resources/"
            f"{dispatcher.LEGACY_NODE}.cpu{cpu:03d}.lock"
        )
        for cpu in cpus
    ]
    inherited_locks = [
        {"fd": index + 10, "path": path, "device": 1, "inode": index + 100}
        for index, path in enumerate(lock_paths)
    ]
    live_locks = [
        {**item, "matches": True, "path_matches": True} for item in inherited_locks
    ]
    timestamp = datetime.now(UTC).isoformat()
    receipt = {
        "run_id": dispatcher.LEGACY_RUN_ID,
        "node": dispatcher.LEGACY_NODE,
        "lower": dispatcher.LEGACY_INTERVAL[0],
        "upper": dispatcher.LEGACY_INTERVAL[1],
        "runner_sha256": dispatcher.LEGACY_RUNNER_SHA256,
        "dependency_sha256": {
            f"bundle/{dispatcher.SOLVER_REL.name}": dispatcher.LEGACY_SOLVER_SHA256
        },
        "supervisor_start_ticks": 1001,
        "boot_id": "legacy-boot",
        "supervisor_pid": 123,
        "cpu_set": cpus,
        "inherited_lock_fds": inherited_locks,
    }
    # The deployed legacy runner.json predates durable run/node/prefix fields.
    runner = {
        "time_wrapper_pid": 124,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 125,
        "python_solver_start_ticks": 1003,
        "computation_pgid": 124,
        "computation_sid": 124,
        "time_wrapper_argv": ["/usr/bin/time"],
        "python_solver_argv": ["python", "stage1_slepc_spectrum_slice.py"],
        "inherited_lock_fds": inherited_locks,
    }
    heartbeat = {
        "event": "heartbeat",
        "run_id": dispatcher.LEGACY_RUN_ID,
        "timestamp_utc": timestamp,
    }

    def process(
        pid: int,
        ticks: int,
        argv: list[str],
        *,
        ppid: int = 0,
        pgid: int = 0,
        sid: int = 0,
    ) -> dict[str, object]:
        return {
            "alive": True,
            "pid": pid,
            "start_ticks": ticks,
            "ppid": ppid,
            "pgid": pgid,
            "sid": sid,
            "argv": argv,
            "affinity": cpus,
            "lock_fds": deepcopy(live_locks),
        }

    payload = {
        "json_status": {
            "receipt": {"exists": True, "parse_error": None},
            "runner": {"exists": True, "parse_error": None},
            "exit": {"exists": False, "parse_error": None},
        },
        "receipt": receipt,
        "runner": runner,
        "heartbeat": heartbeat,
        "exit": None,
        "boot_id": "legacy-boot",
        "supervisor": process(123, 1001, runner_argv),
        "time_wrapper": process(
            124,
            1002,
            runner["time_wrapper_argv"],
            ppid=123,
            pgid=124,
            sid=124,
        ),
        "python_solver": process(
            125,
            1003,
            runner["python_solver_argv"],
            ppid=124,
            pgid=124,
            sid=124,
        ),
        "computation_group_members": [{"pid": 124}, {"pid": 125}],
    }
    current = {"payload": payload}
    monkeypatch.setattr(
        dispatcher,
        "live_probe",
        lambda *_args, **_kwargs: deepcopy(current["payload"]),
    )
    observed = dispatcher._authorized_peer(
        object(),
        dispatcher.LEGACY_NODE,
        lines,
    )
    assert observed["run_id"] == dispatcher.LEGACY_RUN_ID
    assert "run_id" not in runner

    missing_receipt_run = deepcopy(payload)
    missing_receipt_run["receipt"].pop("run_id")
    current["payload"] = missing_receipt_run
    with pytest.raises(dispatcher.SafetyError, match="durable identity is incomplete"):
        dispatcher._authorized_peer(object(), dispatcher.LEGACY_NODE, lines)

    missing_heartbeat_run = deepcopy(payload)
    missing_heartbeat_run["heartbeat"].pop("run_id")
    current["payload"] = missing_heartbeat_run
    with pytest.raises(dispatcher.SafetyError, match="durable identity is incomplete"):
        dispatcher._authorized_peer(object(), dispatcher.LEGACY_NODE, lines)


def test_legacy_solver_and_manifest_hashes_are_not_conflated() -> None:
    assert (
        dispatcher.LEGACY_SOLVER_SHA256
        == "450459815d115f22a819183c1c8420529ab4c75b51083eea831d62e787d81390"
    )
    assert (
        dispatcher.LEGACY_MANIFEST_SHA256
        == "112b76081153935c95a8c63ddd0dad0fc2b96fbfd25c786aa87be4bd00c0fcfc"
    )
    assert dispatcher.LEGACY_SOLVER_SHA256 != dispatcher.LEGACY_MANIFEST_SHA256


def test_process_scan_uses_posix_ere_without_python_noncapturing_group() -> None:
    commands: list[str] = []

    class FakeSession:
        def node(self, node: str, command: str, timeout: int) -> object:
            assert node == "node003"
            assert timeout == 60
            commands.append(command)
            return dispatcher.Result("", "", 1)

    assert dispatcher.process_scan(FakeSession(), "node003") == []
    assert len(commands) == 1
    assert "(?:" not in commands[0]
    assert "(direct|parallel)" in commands[0]


def test_configure_contract_rejects_off_grid_and_unapproved_prefix() -> None:
    with pytest.raises(dispatcher.SafetyError, match="1e-7 prefix grid"):
        dispatcher.configure_contract(contract(lower=1.04687501))
    with pytest.raises(dispatcher.SafetyError, match="approved batch"):
        dispatcher.configure_contract(
            contract(prefix="all4_w10_10468750_10500000_recert_r3")
        )


def test_pre_audit_rejects_overlapping_peer(monkeypatch: pytest.MonkeyPatch) -> None:
    dispatcher.configure_contract(contract())
    peers = {
        "node005": peer(
            "node005",
            "pv3_10468750_10500000_20260901T020000Z_deadbeef",
            "all4_w10_10468750_10500000_recert_r2",
            1.046875,
            1.05,
        )
    }
    install_peer_stubs(monkeypatch, peers)
    with pytest.raises(dispatcher.SafetyError, match="overlaps target"):
        dispatcher.singleton_audit(object(), "pre")


def test_active_legacy_requires_exact_evidence_identity() -> None:
    legacy = {
        "legacy": True,
        "run_id": dispatcher.LEGACY_RUN_ID,
        "prefix": dispatcher.LEGACY_PREFIX,
        "node": dispatcher.LEGACY_NODE,
        "execution_protocol": "legacy_global_singleton",
        "lower": dispatcher.LEGACY_INTERVAL[0],
        "upper": dispatcher.LEGACY_INTERVAL[1],
        "cpu_set": [6, 9, 11, 12, 13, 14, 15, 16, 24, 27, 30, 31],
        "supervisor_pid": 187479,
        "supervisor_start_ticks": 1001,
        "time_wrapper_pid": 187531,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 187533,
        "python_solver_start_ticks": 1003,
        "boot_id": "fixed-boot-id",
        "heartbeat_utc": "2026-09-01T02:05:00Z",
        "heartbeat_age_seconds": 30.0,
        "transition_id": None,
        "transition_evidence_sha256": None,
        "transition_generation": None,
        "transition_claim_path": None,
        "transition_claim_payload_sha256": None,
        "maximum_concurrent_executions": None,
    }
    identity_keys = (
        "run_id",
        "node",
        "cpu_set",
        "supervisor_pid",
        "supervisor_start_ticks",
        "time_wrapper_pid",
        "time_wrapper_start_ticks",
        "python_solver_pid",
        "python_solver_start_ticks",
        "boot_id",
        "transition_id",
        "transition_evidence_sha256",
        "transition_generation",
        "transition_claim_path",
        "transition_claim_payload_sha256",
        "maximum_concurrent_executions",
    )
    remote_identity = {key: legacy[key] for key in identity_keys}
    remote_identity["heartbeat_utc"] = "2026-09-01T02:00:00Z"
    process_observation = {
        "supervisor": {"pid": 187479, "start_ticks": 1001, "locks": 13},
        "time_wrapper": {"pid": 187531, "start_ticks": 1002, "locks": 13},
        "python_solver": {"pid": 187533, "start_ticks": 1003, "locks": 13},
    }
    heartbeat_identity = {
        "event": "heartbeat",
        "run_id": dispatcher.LEGACY_RUN_ID,
        "time_wrapper_pid": 187531,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 187533,
        "python_solver_start_ticks": 1003,
    }
    legacy["remote_process_observation"] = process_observation
    legacy["remote_heartbeat_observation"] = {
        **heartbeat_identity,
        "timestamp_utc": legacy["heartbeat_utc"],
    }
    dispatcher.TRANSITION_EVIDENCE = {
        "legacy": {
            "prefix": dispatcher.LEGACY_PREFIX,
            "run_id": dispatcher.LEGACY_RUN_ID,
            "interval": [str(value) for value in dispatcher.LEGACY_INTERVAL],
            "terminal_state": "running_first_heartbeat_verified",
            "unknown_active": False,
            "coexistence_verified": True,
            "first_heartbeat_verified": True,
            "double_sample_identity_verified": True,
            "orphan_reconciled": True,
            "active_identity": remote_identity,
            "active_process_observation": process_observation,
            "active_heartbeat_observation": {
                **heartbeat_identity,
                "timestamp_utc": remote_identity["heartbeat_utc"],
            },
        },
        "runs": {},
    }
    result = dispatcher.validate_legacy_active_evidence([legacy])
    assert result["state"] == "active_legacy_exact_evidence_verified"
    assert dispatcher.transition_terminal_records() == []

    changed = deepcopy(legacy)
    changed["python_solver_start_ticks"] = 9999
    with pytest.raises(dispatcher.SafetyError, match="active legacy evidence differs"):
        dispatcher.validate_legacy_active_evidence([changed])

    missing_double_sample = deepcopy(dispatcher.TRANSITION_EVIDENCE)
    missing_double_sample["legacy"]["double_sample_identity_verified"] = False
    dispatcher.TRANSITION_EVIDENCE = missing_double_sample
    with pytest.raises(dispatcher.SafetyError, match="transition evidence is absent"):
        dispatcher.validate_legacy_active_evidence([legacy])

    old_nested_schema = deepcopy(missing_double_sample)
    old_nested_schema["legacy"]["double_sample_identity_verified"] = True
    old_nested_schema["legacy"]["terminal_state"] = "running"
    dispatcher.TRANSITION_EVIDENCE = old_nested_schema
    with pytest.raises(dispatcher.SafetyError, match="transition evidence is absent"):
        dispatcher.validate_legacy_active_evidence([legacy])


def test_runner_arguments_match_parallel_runner_cli() -> None:
    dispatcher.configure_contract(contract())
    dispatcher.TRANSITION_ID = "c" * 64
    dispatcher.TRANSITION_EVIDENCE_SHA256 = "d" * 64
    dispatcher.TRANSITION_GENERATION = 9
    dispatcher.MAX_CONCURRENT_EXECUTIONS = 3
    claim_path = (
        f"{dispatcher.REMOTE_ROOT}/.direct_transition_claims/stage1_v10k/"
        f"{dispatcher.TRANSITION_ID}.json"
    )
    arguments = dispatcher.build_runner_arguments(
        "node003",
        tuple(range(12)),
        "pv3_10468750_10500000_20260901T020000Z_deadbeef",
        "/bundle/stage1_v10k_parallel_runner_v3.py",
        "a" * 64,
        claim_path,
        "e" * 64,
    )
    assert arguments[arguments.index("--execution-protocol") + 1] == "parallel_v3"
    assert (
        arguments[arguments.index("--run-id") + 1]
        == "pv3_10468750_10500000_20260901T020000Z_deadbeef"
    )
    assert arguments[arguments.index("--prefix") + 1] == contract().prefix
    assert arguments[arguments.index("--transition-id") + 1] == "c" * 64
    assert arguments[arguments.index("--transition-evidence-sha256") + 1] == "d" * 64
    assert arguments[arguments.index("--transition-generation") + 1] == "9"
    assert arguments[arguments.index("--transition-claim-path") + 1] == claim_path
    assert arguments[arguments.index("--transition-claim-payload-sha256") + 1] == "e" * 64


def test_resource_lock_audit_checks_node_plus_twelve_cpu_locks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []

    class FakeSession:
        def node(self, _node: str, command: str, timeout: int) -> object:
            assert timeout == 60
            calls.append(command)
            return dispatcher.Result('{"available": true, "expected": true}\n', "", 0)

    monkeypatch.setattr(
        dispatcher,
        "python_command",
        lambda _driver, path, _expected: path,
    )
    dispatcher.GLOBAL_LOCK = "/root/.direct_locks/resources/node003.v10k.lock"
    states = dispatcher.resource_lock_audit(
        FakeSession(),
        "node006",
        "node003",
        tuple(range(12)),
        expected_available=True,
    )
    assert len(states) == 13
    assert len(calls) == 13
    assert calls[0].endswith("node003.v10k.lock")
    assert calls[-1].endswith("node003.cpu011.lock")


def test_active_evidence_requires_exact_identity_but_allows_newer_heartbeat() -> None:
    prefix = "all4_w10_10500000_10531250_recert_r2"
    identity = {
        "run_id": "pv3_10500000_10531250_20260901T020000Z_deadbeef",
        "node": "node003",
        "cpu_set": list(range(12)),
        "supervisor_pid": 101,
        "supervisor_start_ticks": 1001,
        "time_wrapper_pid": 102,
        "time_wrapper_start_ticks": 1002,
        "python_solver_pid": 103,
        "python_solver_start_ticks": 1003,
        "boot_id": "boot",
        "heartbeat_utc": "2026-09-01T02:00:00Z",
        "transition_id": "c" * 64,
        "transition_evidence_sha256": "d" * 64,
        "transition_generation": 1,
        "transition_claim_path": "/claim/c.json",
        "transition_claim_payload_sha256": "e" * 64,
        "maximum_concurrent_executions": 3,
    }
    dispatcher.TRANSITION_EVIDENCE = {
        "runs": {
            prefix: {
                "state": "running_first_heartbeat_verified",
                "remote_identity": identity,
            }
        }
    }
    live = {"prefix": prefix, **deepcopy(identity)}
    live["heartbeat_utc"] = "2026-09-01T02:05:00Z"
    result = dispatcher.validate_active_evidence_against_peers([live])
    assert result["active_peer_count"] == 1

    live["python_solver_start_ticks"] = 9999
    with pytest.raises(dispatcher.SafetyError, match="active peer evidence differs"):
        dispatcher.validate_active_evidence_against_peers([live])


def test_transition_claim_payload_binds_run_node_cpu_and_capacity() -> None:
    dispatcher.configure_contract(contract())
    dispatcher.TRANSITION_ID = "c" * 64
    dispatcher.TRANSITION_EVIDENCE_SHA256 = "d" * 64
    dispatcher.TRANSITION_GENERATION = 11
    dispatcher.MAX_CONCURRENT_EXECUTIONS = 3
    payload = dispatcher.transition_claim_payload(
        "node003",
        tuple(range(12)),
        "pv3_10468750_10500000_20260901T020000Z_deadbeef",
        {"verified": True},
    )
    assert payload["run_id"].endswith("deadbeef")
    assert payload["node"] == "node003"
    assert payload["cpu_set"] == list(range(12))
    assert payload["maximum_concurrent_executions"] == 3
    assert payload["automatic_retry_forbidden"] is True
    assert payload["approved_batch_sha256"] == dispatcher.APPROVED_BATCH_SHA256
    assert payload["transition_claim_path"].endswith(f"/{'c' * 64}.json")
    assert payload["transition_claim_prefix_index_path"].endswith(
        f"/{contract().prefix}.json"
    )


def _claim_audit_fixture(root: Path) -> tuple[str, str, dict[str, object]]:
    prefix = "all4_w10_10468750_10500000_recert_r2"
    run_id = "pv3_10468750_10500000_20260901T020000Z_deadbeef"
    transition_id = "c" * 64
    claim_path = root / ".direct_transition_claims/stage1_v10k" / (
        transition_id + ".json"
    )
    prefix_index_path = (
        root / ".direct_transition_claims/stage1_v10k_by_prefix" / (prefix + ".json")
    )
    payload: dict[str, object] = {
        "state": "TRANSITION_CLAIMED",
        "claimed_at_utc": "20260901T020000Z",
        "transition_id": transition_id,
        "transition_evidence_sha256": "d" * 64,
        "transition_generation": 7,
        "batch_id": dispatcher.APPROVED_BATCH_ID,
        "approved_batch_sha256": dispatcher.APPROVED_BATCH_SHA256,
        "prefix": prefix,
        "interval": [1.046875, 1.05],
        "run_id": run_id,
        "node": "node003",
        "cpu_set": list(range(12)),
        "maximum_concurrent_executions": 3,
        "execution_protocol": "parallel_v3",
        "execution_policy": "bounded_parallel_v3_one_v10k_per_node",
        "resource_lock_protocol": "one_v10k_per_node_plus_12_cpu_locks_v1",
        "transition_claim_path": str(claim_path),
        "transition_claim_prefix_index_path": str(prefix_index_path),
        "transition_facts_sha256": "f" * 64,
        "automatic_retry_forbidden": True,
    }
    raw = (json.dumps(payload, sort_keys=True) + "\n").encode()
    claim_path.parent.mkdir(parents=True)
    prefix_index_path.parent.mkdir(parents=True)
    claim_path.write_bytes(raw)
    prefix_index_path.write_bytes(raw)
    intent = {
        **{
            key: payload[key]
            for key in (
                "transition_id",
                "transition_evidence_sha256",
                "transition_generation",
                "batch_id",
                "approved_batch_sha256",
                "prefix",
                "interval",
                "run_id",
                "node",
                "cpu_set",
                "maximum_concurrent_executions",
                "execution_protocol",
                "execution_policy",
                "resource_lock_protocol",
                "transition_claim_path",
                "transition_claim_prefix_index_path",
                "automatic_retry_forbidden",
            )
        },
        "transition_claim_payload_sha256": hashlib.sha256(raw).hexdigest(),
    }
    intent_path = root / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
    intent_path.parent.mkdir(parents=True)
    intent_path.write_text(json.dumps(intent), encoding="utf-8")
    return prefix, run_id, payload


def _reconciled_attempt_fixture(root: Path) -> dict[str, object]:
    prefix = dispatcher.RECONCILED_PRE_SCIENCE_PREFIX
    run_id = dispatcher.RECONCILED_PRE_SCIENCE_RUN_ID
    intent: dict[str, object] = {
        "state": "LAUNCH_INTENT",
        "created_at_utc": "2026-08-31T21:57:42Z",
        "run_id": run_id,
        "prefix": prefix,
        "interval": list(dispatcher.RECONCILED_PRE_SCIENCE_INTERVAL),
        "node": dispatcher.RECONCILED_PRE_SCIENCE_NODE,
        "cpu_set": list(dispatcher.RECONCILED_PRE_SCIENCE_CPU_SET),
        "automatic_retry_forbidden": True,
    }
    intent_raw = (json.dumps(intent, sort_keys=True) + "\n").encode()
    intent_path = root / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
    intent_path.parent.mkdir(parents=True, exist_ok=True)
    if not intent_path.exists():
        intent_path.write_bytes(intent_raw)
    else:
        intent_raw = intent_path.read_bytes()
    dispatch_dir = root / ".direct_dispatches/stage1_v10k" / run_id
    dispatch_dir.mkdir(parents=True, exist_ok=True)
    stdout_path = dispatch_dir / "supervisor.stdout.log"
    stderr_path = dispatch_dir / "supervisor.stderr.log"
    if not stdout_path.exists():
        stdout_path.write_bytes(b"pre-science runner rejected a busy selected CPU\n")
    if not stderr_path.exists():
        stderr_path.write_bytes(b"")
    (
        root
        / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
        "v10k_slepc_slices_r2"
    ).mkdir(parents=True, exist_ok=True)
    return {
        "prefix": prefix,
        "run_id": run_id,
        "node": dispatcher.RECONCILED_PRE_SCIENCE_NODE,
        "interval": list(dispatcher.RECONCILED_PRE_SCIENCE_INTERVAL),
        "cpu_set": list(dispatcher.RECONCILED_PRE_SCIENCE_CPU_SET),
        "intent_sha256": hashlib.sha256(intent_raw).hexdigest(),
        "intent_bytes": len(intent_raw),
        "stdout_sha256": hashlib.sha256(stdout_path.read_bytes()).hexdigest(),
        "stderr_sha256": hashlib.sha256(stderr_path.read_bytes()).hexdigest(),
        "stdout_bytes": stdout_path.stat().st_size,
        "stderr_bytes": stderr_path.stat().st_size,
    }


def _empty_reconciled_process_observation() -> dict[str, list[str]]:
    return {node: [] for node in dispatcher.ALL_NODES}


def _run_claim_audit(
    root: Path,
    expected: dict[str, object] | None,
    allowed_current: dict[str, str] | None = None,
    *,
    reconciled: dict[str, object] | None = None,
    process_observation: dict[str, list[str]] | None = None,
) -> subprocess.CompletedProcess[str]:
    encode = lambda value: base64.b64encode(  # noqa: E731 - compact argv encoder
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    reconciled = reconciled or _reconciled_attempt_fixture(root)
    process_observation = (
        process_observation or _empty_reconciled_process_observation()
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            dispatcher.GLOBAL_TRANSITION_CLAIM_AUDIT,
            str(root),
            encode(expected),
            encode(allowed_current or {}),
            dispatcher.LEGACY_RUN_ID,
            dispatcher.LEGACY_PREFIX,
            encode(reconciled),
            encode(process_observation),
        ],
        text=True,
        capture_output=True,
        check=False,
    )


def _run_intent_audit(
    root: Path,
    *,
    reconciled: dict[str, object] | None = None,
    process_observation: dict[str, list[str]] | None = None,
) -> subprocess.CompletedProcess[str]:
    encode = lambda value: base64.b64encode(  # noqa: E731 - compact argv encoder
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).decode("ascii")
    reconciled = reconciled or _reconciled_attempt_fixture(root)
    process_observation = (
        process_observation or _empty_reconciled_process_observation()
    )
    return subprocess.run(
        [
            sys.executable,
            "-c",
            dispatcher.GLOBAL_PARALLEL_INTENT_AUDIT,
            str(root),
            encode({}),
            dispatcher.LEGACY_RUN_ID,
            dispatcher.LEGACY_PREFIX,
            encode(reconciled),
            encode(process_observation),
        ],
        text=True,
        capture_output=True,
        check=False,
    )


def test_global_intent_audit_accepts_only_exact_reconciled_pre_science_attempt(
    tmp_path: Path,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    result = _run_intent_audit(tmp_path, reconciled=reconciled)
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    record = next(
        item
        for item in payload["records"]
        if item["prefix"] == dispatcher.RECONCILED_PRE_SCIENCE_PREFIX
    )
    assert record["state"] == "reconciled_pre_science_attempt"
    assert record["intent_sha256"] == reconciled["intent_sha256"]
    assert record["run_dir_present"] is False
    assert record["claim_dir_present"] is False
    assert record["canonical_matches"] == []


def test_reconciled_pre_science_constants_and_process_absence_are_exact() -> None:
    spec = dispatcher.reconciled_pre_science_spec()
    assert spec["intent_sha256"] == (
        "7e5f2b65f1481775cc967b30fc1e39a6107ef7ca970ad12d1dc752119536f000"
    )
    assert spec["stdout_sha256"] == (
        "30d1b9d0cc99d9c70bebf22bcef3c40468821f130289809058b837c01711f392"
    )
    assert spec["stderr_sha256"] == hashlib.sha256(b"").hexdigest()
    assert spec["intent_bytes"] == 950
    processes = _empty_reconciled_process_observation()
    assert dispatcher.reconciled_pre_science_process_observation(processes) == processes
    processes["node004"] = [
        "123 stage1_v10k_direct_runner.py --run-id "
        + dispatcher.RECONCILED_PRE_SCIENCE_RUN_ID
    ]
    with pytest.raises(dispatcher.SafetyError, match="still live"):
        dispatcher.reconciled_pre_science_process_observation(processes)


@pytest.mark.parametrize(
    "mutation",
    ["intent", "stdout", "run_dir", "claim_dir", "canonical", "process"],
)
def test_global_intent_audit_blocks_any_reconciled_attempt_mismatch(
    tmp_path: Path,
    mutation: str,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    prefix = str(reconciled["prefix"])
    run_id = str(reconciled["run_id"])
    process_observation = _empty_reconciled_process_observation()
    if mutation == "intent":
        path = tmp_path / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
        path.write_bytes(path.read_bytes() + b" ")
    elif mutation == "stdout":
        path = (
            tmp_path
            / ".direct_dispatches/stage1_v10k"
            / run_id
            / "supervisor.stdout.log"
        )
        path.write_bytes(path.read_bytes() + b"tampered")
    elif mutation == "run_dir":
        (tmp_path / ".direct_runs/stage1_v10k" / run_id).mkdir(parents=True)
    elif mutation == "claim_dir":
        (tmp_path / ".direct_claims/stage1_v10k" / prefix).mkdir(parents=True)
    elif mutation == "canonical":
        result_dir = (
            tmp_path
            / "figures/revision/stage1_parseval_v2/tamu_resolution_20260714/"
            "v10k_slepc_slices_r2"
        )
        (result_dir / f"{prefix}.json").write_text("{}", encoding="utf-8")
    else:
        process_observation["node004"] = [f"123 runner --run-id {run_id}"]
    result = _run_intent_audit(
        tmp_path,
        reconciled=reconciled,
        process_observation=process_observation,
    )
    assert result.returncode == 61
    payload = json.loads(result.stdout)
    assert any(
        item["error"] == "pre_science_attempt_reconciliation_failed"
        for item in payload["unresolved"]
    )


def test_global_intent_audit_does_not_exempt_other_legacy_intent(
    tmp_path: Path,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    unknown = {
        "state": "LAUNCH_INTENT",
        "run_id": "some_other_legacy_run",
        "prefix": "all4_w10_10500000_10531250_recert_r9",
    }
    unknown_path = (
        tmp_path
        / ".direct_launch_intents/stage1_v10k"
        / (str(unknown["prefix"]) + ".json")
    )
    unknown_path.write_text(json.dumps(unknown), encoding="utf-8")
    result = _run_intent_audit(tmp_path, reconciled=reconciled)
    assert result.returncode == 61
    payload = json.loads(result.stdout)
    assert any(
        item["error"] == "unknown_stage1_launch_intent_protocol"
        and item["run_id"] == unknown["run_id"]
        for item in payload["unresolved"]
    )


def test_global_transition_claim_audit_accepts_closed_bijection(tmp_path: Path) -> None:
    prefix, run_id, _ = _claim_audit_fixture(tmp_path)
    result = _run_claim_audit(
        tmp_path,
        {prefix: {"run_id": run_id, "state": "running"}},
    )
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    assert payload["unresolved"] == []
    assert any(item["prefix"] == prefix for item in payload["records"])


def test_global_transition_claim_audit_reconciles_exact_pre_science_attempt(
    tmp_path: Path,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    result = _run_claim_audit(tmp_path, {}, reconciled=reconciled)
    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(result.stdout)
    record = next(
        item
        for item in payload["records"]
        if item["prefix"] == dispatcher.RECONCILED_PRE_SCIENCE_PREFIX
    )
    assert record["state"] == "reconciled_pre_science_attempt"
    assert record["intent_sha256"] == reconciled["intent_sha256"]


def test_global_transition_claim_audit_blocks_changed_reconciled_log(
    tmp_path: Path,
) -> None:
    reconciled = _reconciled_attempt_fixture(tmp_path)
    stdout = (
        tmp_path
        / ".direct_dispatches/stage1_v10k"
        / dispatcher.RECONCILED_PRE_SCIENCE_RUN_ID
        / "supervisor.stdout.log"
    )
    stdout.write_bytes(stdout.read_bytes() + b"changed")
    result = _run_claim_audit(tmp_path, {}, reconciled=reconciled)
    assert result.returncode == 62
    payload = json.loads(result.stdout)
    assert any(
        item["error"] == "pre_science_attempt_reconciliation_failed"
        for item in payload["unresolved"]
    )


def test_global_transition_claim_audit_blocks_orphan_prefix_index(tmp_path: Path) -> None:
    prefix, _, _ = _claim_audit_fixture(tmp_path)
    intent = tmp_path / ".direct_launch_intents/stage1_v10k" / (prefix + ".json")
    claim = next((tmp_path / ".direct_transition_claims/stage1_v10k").iterdir())
    intent.unlink()
    claim.unlink()
    result = _run_claim_audit(tmp_path, {})
    assert result.returncode == 62
    payload = json.loads(result.stdout)
    assert any(
        item["error"] == "intent_prefix_index_set_mismatch"
        for item in payload["unresolved"]
    )


def test_transition_evidence_run_map_rejects_unknown_active() -> None:
    dispatcher.TRANSITION_EVIDENCE = {
        "runs": {
            contract().prefix: {
                "state": "unknown_active",
                "unknown_active": True,
                "run_id": "pv3_10468750_10500000_20260901T020000Z_deadbeef",
            }
        }
    }
    with pytest.raises(dispatcher.SafetyError, match="ambiguous for claim audit"):
        dispatcher.transition_evidence_run_map()
