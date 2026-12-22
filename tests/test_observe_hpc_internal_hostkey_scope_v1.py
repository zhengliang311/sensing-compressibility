from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
SOURCE = ROOT / "scripts/revision/observe_hpc_internal_hostkey_scope_v1.py"


def _load():
    spec = importlib.util.spec_from_file_location("hostkey_scope_observer", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def observer():
    return _load()


def _stream(raw: bytes) -> dict[str, object]:
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _file_identity(seed: bytes, *, inode: int = 41) -> dict[str, object]:
    return {
        "device": 2052,
        "gid": 0,
        "inode": inode,
        "mode": stat.S_IFREG | 0o644,
        "mtime_ns": 1_751_798_334_000_000_000,
        "sha256": hashlib.sha256(seed).hexdigest(),
        "size": len(seed),
        "uid": 0,
    }


def _ssh_string(value: bytes) -> bytes:
    return len(value).to_bytes(4, "big") + value


def _ed25519_blob(seed: str) -> bytes:
    key = hashlib.sha256(seed.encode()).digest()
    return _ssh_string(b"ssh-ed25519") + _ssh_string(key)


def _ecdsa_blob(seed: str) -> bytes:
    point = b"\x04" + hashlib.sha512(seed.encode()).digest()
    return _ssh_string(b"ecdsa-sha2-nistp256") + _ssh_string(b"nistp256") + _ssh_string(point)


def _key_line(host: str, key_type: str, blob: bytes) -> bytes:
    encoded = base64.b64encode(blob).decode("ascii")
    return f"{host} {key_type} {encoded}\n".encode()


def _helper_payload(observer, *, mismatch_node: str | None = None) -> dict[str, object]:
    known = _file_identity(b"known-hosts", inode=807_829_040)
    keygen_tool = _file_identity(b"ssh-keygen", inode=11)
    keyscan_tool = _file_identity(b"ssh-keyscan", inode=12)
    tools = {
        "/usr/bin/ssh-keygen": keygen_tool,
        "/usr/bin/ssh-keyscan": keyscan_tool,
    }
    operations = []
    for index, round_index, node, operation, argv in observer.EXPECTED_OPERATIONS:
        offered_blob = _ed25519_blob("offered-" + node)
        stored_blob = offered_blob
        key_type = "ssh-ed25519"
        if node == mismatch_node:
            stored_blob = _ecdsa_blob("legacy-" + node)
            key_type = "ecdsa-sha2-nistp256"
        if operation == "ssh_keygen":
            stdout = _key_line(node, key_type, stored_blob)
        else:
            stdout = _key_line(node, "ssh-ed25519", offered_blob)
        operations.append(
            {
                "argv_sha256": observer._argv_sha256(argv),
                "child_exit_confirmed": True,
                "child_started": True,
                "cleanup_attempted": False,
                "failure_kind": None,
                "index": index,
                "node": node,
                "operation": operation,
                "returncode": 0,
                "round": round_index,
                "stderr": _stream(b""),
                "stdout": _stream(stdout),
            }
        )
    return {
        "command_count": 28,
        "completed_operation_count": 28,
        "failure": None,
        "helper_sha256": observer.ROOT_HELPER_SOURCE_SHA256,
        "internal_authenticated_ssh_or_remote_command_attempted": False,
        "internal_keyscan_invocation_count": 14,
        "internal_keyscan_network_connection_count_observed": False,
        "internal_keyscan_network_connections_may_have_occurred": True,
        "operations": operations,
        "direct_known_hosts_or_project_file_write_performed": False,
        "infrastructure_logging_side_effects_excluded": False,
        "observation_payload_targets_read_only": True,
        "preexisting_process_control_performed": False,
        "rounds": [
            {"index": 1, "known_hosts_after": known, "known_hosts_before": known},
            {"index": 2, "known_hosts_after": known, "known_hosts_before": known},
        ],
        "schema": observer.HELPER_SCHEMA,
        "scientific_process_started": False,
        "scientific_use": False,
        "status": "observation_completed",
        "sudo_credential_cache_side_effects_excluded": False,
        "tools_after": {path: dict(value) for path, value in tools.items()},
        "tools_before": {path: dict(value) for path, value in tools.items()},
        "trust_approval_performed": False,
    }


def _raw(observer, value: object) -> bytes:
    return observer._canonical_bytes(value) + b"\n"


def test_frozen_base_dependency_matches(observer):
    assert hashlib.sha256(observer.BASE_DIAGNOSTIC_PATH.read_bytes()).hexdigest() == (
        observer.BASE_DIAGNOSTIC_SHA256
    )


def test_preconnection_blocked_predecessor_is_explicit(observer):
    assert observer.PRECONNECTION_BLOCKED_PREDECESSOR_SHA256 == (
        "da665923d20397559b922d0b408baa2c007f9742ef3c3fba4936e6464d8eae3b"
    )
    assert observer.PRECONNECTION_BLOCKED_STDOUT_SHA256 == (
        "049f34b90924d4da57ed9977e0f65abff0997df636887afd97cabb7aeaf3dc76"
    )


def test_embedded_helper_is_small_and_compiles(observer):
    assert len(observer.ROOT_HELPER_SOURCE_BYTES) < 32_768
    compile(observer.ROOT_HELPER_SOURCE_BYTES, "<helper>", "exec")
    assert hashlib.sha256(observer.ROOT_HELPER_SOURCE_BYTES).hexdigest() == (
        observer.ROOT_HELPER_SOURCE_SHA256
    )


def test_helper_has_only_read_only_scope_observation_commands(observer):
    source = observer.ROOT_HELPER_SOURCE
    assert 'KEYGEN = "/usr/bin/ssh-keygen"' in source
    assert 'KEYSCAN = "/usr/bin/ssh-keyscan"' in source
    assert '"/usr/bin/ssh"' not in source
    assert "StrictHostKeyChecking=no" not in source
    assert "StrictHostKeyChecking=accept-new" not in source
    assert "O_WRONLY" not in source
    assert "O_RDWR" not in source
    assert '"internal_keyscan_invocation_count": sum(' in source
    assert '"internal_keyscan_network_connection_count_observed": False' in source
    assert '"internal_authenticated_ssh_or_remote_command_attempted": False' in source
    assert 'direct_known_hosts_or_project_file_write_performed": False' in source
    assert 'infrastructure_logging_side_effects_excluded": False' in source
    assert 'sudo_credential_cache_side_effects_excluded": False' in source
    assert 'scientific_process_started": False' in source


def test_command_identity_is_derived_from_fixed_helper(observer):
    assert observer.EXPECTED_COMMAND_ARGV[-2] == observer.ROOT_HELPER_SOURCE_B64
    assert observer.EXPECTED_COMMAND_ARGV[-1] == observer.ROOT_HELPER_SOURCE_SHA256
    assert observer.EXPECTED_COMMAND.startswith("/usr/bin/sudo -S")
    assert hashlib.sha256(observer.EXPECTED_COMMAND.encode()).hexdigest() == (
        observer.EXPECTED_COMMAND_SHA256
    )
    assert "GPU2_PASSWORD" not in observer.EXPECTED_COMMAND
    assert "HPC_PASSWORD" not in observer.EXPECTED_COMMAND


def test_expected_operation_order_is_exact(observer):
    assert len(observer.EXPECTED_OPERATIONS) == 28
    assert observer.EXPECTED_OPERATIONS[0][1:4] == (1, "node001", "ssh_keygen")
    assert observer.EXPECTED_OPERATIONS[1][1:4] == (1, "node001", "ssh_keyscan")
    assert observer.EXPECTED_OPERATIONS[-2][1:4] == (2, "node007", "ssh_keygen")
    assert observer.EXPECTED_OPERATIONS[-1][1:4] == (2, "node007", "ssh_keyscan")


def test_complete_matching_observation_remains_non_authoritative(observer):
    payload = _helper_payload(observer)
    parsed = observer._parse_completed_helper(_raw(observer, payload))
    assert parsed["diagnostic_complete"] is True
    assert parsed["known_hosts_stable"] is True
    assert all(
        value["relation"] == "presented_ed25519_matches_stored_ed25519"
        for value in parsed["nodes"].values()
    )
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["formal_hostkey_evidence"] is False
    assert result["internal_keyscan_invocation_count"] == 14
    assert result["internal_keyscan_network_connection_count_observed"] is False
    assert result["internal_keyscan_network_connections_may_have_occurred"] is True
    assert result["internal_authenticated_ssh_or_remote_command_attempted"] is False
    assert result["independent_trust_root"] is False
    assert result["trust_approval_performed"] is False


def test_stable_mismatch_is_reported_but_not_approved(observer):
    payload = _helper_payload(observer, mismatch_node="node001")
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["classification"] == "stable_scope_observation_with_differences"
    node = result["observation"]["nodes"]["node001"]
    assert node["relation"] == "stored_entry_has_no_unmarked_matching_ed25519"
    assert len(node["offered_ed25519_fingerprints"]) == 1
    assert result["formal_hostkey_evidence"] is False


def test_hashed_host_field_is_not_disclosed(observer):
    blob = _ed25519_blob("public-key")
    raw = _key_line("|1|salt|digest", "ssh-ed25519", blob)
    entry = observer._public_key_entries(raw, "stored")[0]
    assert set(entry) == {"fingerprint", "host_field_sha256", "key_type", "marker"}
    assert "|1|salt|digest" not in json.dumps(entry)


def test_revoked_stored_key_never_counts_as_a_match(observer):
    payload = _helper_payload(observer)
    offered_blob = _ed25519_blob("offered-node001")
    encoded = base64.b64encode(offered_blob).decode("ascii")
    revoked = f"@revoked node001 ssh-ed25519 {encoded}\n".encode()
    for operation in payload["operations"]:
        if operation["node"] == "node001" and operation["operation"] == "ssh_keygen":
            operation["stdout"] = _stream(revoked)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    node = result["observation"]["nodes"]["node001"]
    assert node["relation"] == "presented_ed25519_is_revoked_by_stored_entry"
    assert result["classification"] == "stable_scope_observation_with_differences"
    assert result["formal_hostkey_evidence"] is False


def test_revoked_marker_overrides_duplicate_unmarked_match(observer):
    payload = _helper_payload(observer)
    offered_blob = _ed25519_blob("offered-node001")
    encoded = base64.b64encode(offered_blob).decode("ascii")
    stored = (f"node001 ssh-ed25519 {encoded}\n@revoked node001 ssh-ed25519 {encoded}\n").encode()
    for operation in payload["operations"]:
        if operation["node"] == "node001" and operation["operation"] == "ssh_keygen":
            operation["stdout"] = _stream(stored)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert (
        result["observation"]["nodes"]["node001"]["relation"]
        == "presented_ed25519_is_revoked_by_stored_entry"
    )


def test_keygen_rc_one_with_output_cannot_be_diagnostic_complete(observer):
    payload = _helper_payload(observer)
    for operation in payload["operations"]:
        if operation["node"] == "node002" and operation["operation"] == "ssh_keygen":
            operation["returncode"] = 1
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["observation"]["diagnostic_complete"] is False
    assert result["formal_hostkey_evidence"] is False


def test_duplicate_keyscan_hosts_with_one_fingerprint_are_diagnostically_complete(observer):
    payload = _helper_payload(observer)
    blob = _ed25519_blob("offered-node003")
    stdout = _key_line("node003", "ssh-ed25519", blob) + _key_line("10.0.0.3", "ssh-ed25519", blob)
    for operation in payload["operations"]:
        if operation["node"] == "node003" and operation["operation"] == "ssh_keyscan":
            operation["stdout"] = _stream(stdout)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["observation"]["diagnostic_complete"] is True
    assert result["formal_hostkey_evidence"] is False


def test_two_distinct_presented_fingerprints_are_not_diagnostically_complete(observer):
    payload = _helper_payload(observer)
    stdout = _key_line("node003", "ssh-ed25519", _ed25519_blob("offered-node003")) + _key_line(
        "10.0.0.3", "ssh-ed25519", _ed25519_blob("different-node003")
    )
    for operation in payload["operations"]:
        if operation["node"] == "node003" and operation["operation"] == "ssh_keyscan":
            operation["stdout"] = _stream(stdout)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["observation"]["diagnostic_complete"] is False
    assert result["formal_hostkey_evidence"] is False


@pytest.mark.parametrize(
    "mutator",
    [
        lambda payload: payload.update(
            {"direct_known_hosts_or_project_file_write_performed": True}
        ),
        lambda payload: payload.update({"infrastructure_logging_side_effects_excluded": True}),
        lambda payload: payload.update({"sudo_credential_cache_side_effects_excluded": True}),
        lambda payload: payload.update({"observation_payload_targets_read_only": False}),
        lambda payload: payload.update(
            {"internal_authenticated_ssh_or_remote_command_attempted": True}
        ),
        lambda payload: payload.update({"internal_keyscan_invocation_count": 13}),
        lambda payload: payload.update(
            {"internal_keyscan_network_connection_count_observed": True}
        ),
        lambda payload: payload.update(
            {"internal_keyscan_network_connections_may_have_occurred": False}
        ),
        lambda payload: payload.update({"scientific_process_started": True}),
        lambda payload: payload.update({"trust_approval_performed": True}),
        lambda payload: payload.update({"helper_sha256": "0" * 64}),
    ],
)
def test_contract_claim_mutations_are_rejected(observer, mutator):
    payload = _helper_payload(observer)
    mutator(payload)
    with pytest.raises(observer.ScopeObservationError):
        observer._parse_completed_helper(_raw(observer, payload))


def test_known_hosts_change_is_rejected(observer):
    payload = _helper_payload(observer)
    payload["rounds"][0]["known_hosts_after"] = _file_identity(b"changed", inode=42)
    with pytest.raises(observer.ScopeObservationError, match="known_hosts changed"):
        observer._parse_completed_helper(_raw(observer, payload))


def test_tool_change_is_rejected(observer):
    payload = _helper_payload(observer)
    payload["tools_after"]["/usr/bin/ssh-keyscan"] = _file_identity(b"changed", inode=12)
    with pytest.raises(observer.ScopeObservationError, match="tool changed"):
        observer._parse_completed_helper(_raw(observer, payload))


def test_operation_reordering_is_rejected(observer):
    payload = _helper_payload(observer)
    payload["operations"][0], payload["operations"][1] = (
        payload["operations"][1],
        payload["operations"][0],
    )
    with pytest.raises(observer.ScopeObservationError, match="operation identity"):
        observer._parse_completed_helper(_raw(observer, payload))


def test_unconfirmed_child_is_unknown_active(observer):
    payload = _helper_payload(observer)
    payload["operations"][-1]["child_exit_confirmed"] = False
    payload["operations"][-1]["returncode"] = None
    payload["operations"][-1]["failure_kind"] = "timeout"
    payload["operations"][-1]["cleanup_attempted"] = True
    payload["status"] = "operation_failure"
    payload["failure"] = dict(payload["operations"][-1])
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_child_exit_unconfirmed"


def test_nonzero_outer_return_is_unknown_active(observer):
    payload = _helper_payload(observer)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 70)
    assert result["result_kind"] == "unknown_active"
    assert result["observation"] is None


def test_partial_keyscan_is_diagnostic_not_trust_evidence(observer):
    payload = _helper_payload(observer)
    for operation in payload["operations"]:
        if operation["node"] == "node003" and operation["operation"] == "ssh_keyscan":
            operation["returncode"] = 1
            operation["stdout"] = _stream(b"")
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["classification"] == "partial_scope_observation_without_unconfirmed_child"
    assert result["formal_hostkey_evidence"] is False


@pytest.mark.parametrize(
    "raw",
    [
        b"{}",
        b'{"a":1,"a":2}\n',
        b'{"x":NaN}\n',
        b"not-json\n",
        b"{}\n{}\n",
    ],
)
def test_noncanonical_helper_output_is_rejected(observer, raw):
    with pytest.raises(observer.ScopeObservationError):
        observer._strict_json_line(raw)


@pytest.mark.parametrize(
    "raw",
    [
        b"node001 ssh-ed25519 !!!\n",
        b"node001\n",
        b"node001 unknown AAAA\n",
        b"\xff\n",
    ],
)
def test_malformed_public_keys_are_rejected(observer, raw):
    with pytest.raises(observer.ScopeObservationError):
        observer._public_key_entries(raw, "keys")


def test_text_and_wire_key_types_must_match(observer):
    raw = _key_line("node001", "ssh-ed25519", _ecdsa_blob("wrong-wire-type"))
    with pytest.raises(observer.ScopeObservationError, match="embedded key type differs"):
        observer._public_key_entries(raw, "keys")


def test_failure_record_must_equal_last_operation(observer):
    payload = _helper_payload(observer)
    payload["status"] = "operation_failure"
    payload["operations"][-1]["failure_kind"] = "timeout"
    payload["operations"][-1]["cleanup_attempted"] = True
    payload["failure"] = dict(payload["operations"][-2])
    with pytest.raises(observer.ScopeObservationError, match="failed helper record"):
        observer._parse_completed_helper(_raw(observer, payload))


def test_runtime_rebinds_self_identity_and_new_helper(observer):
    runtime = observer._prepare_runtime()
    assert runtime.DIAGNOSTIC_PATH == observer.OBSERVER_PATH
    assert runtime.ROOT_HELPER_SOURCE_SHA256 == observer.ROOT_HELPER_SOURCE_SHA256
    assert runtime.EXPECTED_COMMAND_SHA256 == observer.EXPECTED_COMMAND_SHA256
    assert runtime.EVENT == observer.EVENT
    assert runtime.interpret_helper_result is observer.interpret_helper_result


def test_default_invocation_is_local_only(observer):
    completed = subprocess.run(
        [sys.executable, str(SOURCE)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0
    assert completed.stderr == ""
    payload = json.loads(completed.stdout)
    assert payload["event"] == observer.EVENT + "_local_plan"
    assert payload["connection_attempted"] is False
    assert payload["scope_observation_collected"] is False
    assert payload["formal_hostkey_evidence"] is False
    assert payload["scientific_use"] is False


def test_wrong_self_hash_blocks_before_connection(observer):
    completed = subprocess.run(
        [
            sys.executable,
            str(SOURCE),
            "--diagnose",
            "--expected-diagnostic-sha256",
            "0" * 64,
        ],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 2
    assert completed.stderr == ""
    payload = json.loads(completed.stdout)
    assert payload["connection_attempted"] is False
    assert payload["scope_observation_collected"] is False
    assert payload["retry_allowed"] is False
    assert payload["scientific_use"] is False
