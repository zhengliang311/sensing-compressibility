# ruff: noqa: E501
from __future__ import annotations

import ast
import base64
import builtins
import hashlib
import hmac
import importlib.util
import json
import stat
import subprocess
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
SOURCE = ROOT / "scripts/revision/census_hpc_internal_group_identity_v1.py"


def _load():
    spec = importlib.util.spec_from_file_location("group_identity_census_candidate", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_embedded_without_main(source: str) -> dict[str, object]:
    tree = ast.parse(source)
    assert isinstance(tree.body[-1], ast.Expr)
    assert isinstance(tree.body[-1].value, ast.Call)
    assert isinstance(tree.body[-1].value.func, ast.Name)
    assert tree.body[-1].value.func.id == "main"
    tree.body.pop()
    namespace: dict[str, object] = {"__name__": "embedded_contract_test"}
    exec(compile(tree, "<embedded-contract-test>", "exec"), namespace)
    return namespace


def _ssh_string(value: bytes) -> bytes:
    return len(value).to_bytes(4, "big") + value


def _ecdsa_blob(seed: bytes = b"review-fixture") -> bytes:
    point = b"\x04" + hashlib.sha512(seed).digest()
    return _ssh_string(b"ecdsa-sha2-nistp256") + _ssh_string(b"nistp256") + _ssh_string(point)


@pytest.fixture
def census(monkeypatch):
    module = _load()
    blob_b64 = base64.b64encode(_ecdsa_blob()).decode("ascii")
    fingerprint = module.ecdsa_fingerprint(blob_b64)
    monkeypatch.setattr(module, "EXPECTED_ECDSA_FINGERPRINT", fingerprint)
    module.TEST_ECDSA_BLOB_B64 = blob_b64
    return module


def _hash(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def _snapshot(census, *, changed: bool = False) -> dict[str, object]:
    return {
        "device": 2052,
        "ecdsa_alias_bindings": {
            node: {"entry_count": 1, "fingerprint": census.EXPECTED_ECDSA_FINGERPRINT}
            for node in census.NODES
        },
        "gid": 0,
        "inode": 7701,
        "mode": stat.S_IFREG | 0o600,
        "mtime_ns": 1_756_000_000_000_000_000 + int(changed),
        "sha256": census.EXPECTED_KNOWN_HOSTS_SHA256,
        "size": census.EXPECTED_KNOWN_HOSTS_BYTES,
        "uid": 0,
    }


def _stream(raw: bytes) -> dict[str, object]:
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _raw(census, value: object) -> bytes:
    return census._canonical_bytes(value) + b"\n"


def _remote(
    census,
    node: str,
    ip: str,
    operation_challenge: str,
    *,
    operation_index: int,
    round_index: int,
) -> dict[str, object]:
    return {
        "boot_id_sha256": _hash("boot:" + node),
        "credential_scope": census.GROUP_CREDENTIAL_SCOPE,
        "dmi_uuid_sha256": _hash("dmi:" + node),
        "ecdsa_key_type": "ecdsa-sha2-nistp256",
        "ecdsa_public_blob_b64": census.TEST_ECDSA_BLOB_B64,
        "effective_uid": 1001,
        "expected_hostname": node,
        "expected_server_ip": ip,
        "hostname_short": node,
        "machine_id_sha256": _hash("machine:" + node),
        "operation_challenge": operation_challenge,
        "operation_index": operation_index,
        "physical_identity_verified": False,
        "raw_dmi_machine_boot_values_emitted": False,
        "remote_payload_sha256": census.REMOTE_SOURCE_SHA256,
        "round": round_index,
        "schema": census.REMOTE_SCHEMA,
        "scientific_process_started": False,
        "ssh_connection_server_ip": ip,
        "writes_performed": False,
    }


def _payload(census, challenge: str = "a" * 64) -> dict[str, object]:
    operations: list[dict[str, object]] = []
    for (
        index,
        round_index,
        node,
        ip,
        operation_challenge,
        argv_sha256,
    ) in census._expected_operations(challenge):
        remote = _remote(
            census,
            node,
            ip,
            operation_challenge,
            operation_index=index,
            round_index=round_index,
        )
        operations.append(
            {
                "argv_sha256": argv_sha256,
                "child_exit_confirmed": True,
                "child_started": True,
                "cleanup_attempted": False,
                "expected_ip": ip,
                "failure_kind": None,
                "index": index,
                "node": node,
                "operation_challenge": operation_challenge,
                "returncode": 0,
                "round": round_index,
                "stderr": _stream(b""),
                "stdout": _stream(_raw(census, remote)),
            }
        )
    return {
        "automatic_retry_allowed": False,
        "automatic_retry_performed": False,
        "challenge": challenge,
        "completed_operation_count": 14,
        "credential_scope": census.GROUP_CREDENTIAL_SCOPE,
        "ecdsa_expected_fingerprint": census.EXPECTED_ECDSA_FINGERPRINT,
        "ed25519_accepted": False,
        "effective_uid": 0,
        "expected_operation_count": 14,
        "failure_kind": None,
        "helper_sha256": census.ROOT_HELPER_SOURCE_SHA256,
        "infrastructure_logging_side_effects_excluded": False,
        "internal_authenticated_ssh_invocation_count": 14,
        "known_hosts_after": _snapshot(census),
        "known_hosts_before": _snapshot(census),
        "known_hosts_update_allowed": False,
        "operations": operations,
        "physical_identity_verified": False,
        "raw_dmi_machine_boot_values_emitted": False,
        "remote_project_file_write_performed": False,
        "reviewed_inventory_written": False,
        "root_known_hosts_read_only": True,
        "schema": census.HELPER_SCHEMA,
        "scientific_process_started": False,
        "scientific_use": False,
        "status": "completed",
    }


def _remote_record(census, operation: dict[str, object]) -> dict[str, object]:
    raw = base64.b64decode(operation["stdout"]["content_b64"], validate=True)
    return json.loads(raw)


def _replace_remote(census, operation: dict[str, object], **changes: object) -> None:
    remote = _remote_record(census, operation)
    remote.update(changes)
    operation["stdout"] = _stream(_raw(census, remote))


def _result(census, payload: dict[str, object], challenge: str = "a" * 64):
    return census.interpret_helper_result(
        _raw(census, payload), b"", 0, expected_challenge=challenge
    )


def test_frozen_outer_transport_dependency_matches(census):
    assert census.BASE_DIAGNOSTIC_PATH == census.REVISION / census.BASE_DIAGNOSTIC_PATH.name
    assert (
        hashlib.sha256(census.BASE_DIAGNOSTIC_PATH.read_bytes()).hexdigest()
        == census.BASE_DIAGNOSTIC_SHA256
    )
    for path, expected in (
        (census.SCOPE_OBSERVER_PATH, census.SCOPE_OBSERVER_SHA256),
        (census.SCOPE_OBSERVER_TEST_PATH, census.SCOPE_OBSERVER_TEST_SHA256),
        (census.MAPPING_OBSERVER_PATH, census.MAPPING_OBSERVER_SHA256),
        (census.MAPPING_OBSERVER_TEST_PATH, census.MAPPING_OBSERVER_TEST_SHA256),
    ):
        assert hashlib.sha256(path.read_bytes()).hexdigest() == expected


def test_embedded_sources_compile_are_bounded_and_read_only(census):
    compile(census.ROOT_HELPER_SOURCE_BYTES, "<group-census-root-helper>", "exec")
    compile(census.REMOTE_SOURCE_BYTES, "<group-census-node-helper>", "exec")
    assert len(census.ROOT_HELPER_SOURCE_BYTES) <= 32_768
    assert len(census.REMOTE_SOURCE_BYTES) <= 32_768
    assert "os.O_RDONLY" in census.ROOT_HELPER_SOURCE
    assert "os.O_RDONLY" in census.REMOTE_SOURCE
    assert 'scientific_process_started": False' in census.ROOT_HELPER_SOURCE
    assert 'writes_performed": False' in census.REMOTE_SOURCE
    assert all(
        token not in census.ROOT_HELPER_SOURCE for token in ("scp ", "rsync ", "ssh-keyscan")
    )


def test_fixed_plan_is_two_sequential_rounds_over_literal_node_ips(census):
    challenge = "b" * 64
    operations = census._expected_operations(challenge)
    assert len(operations) == 14
    assert [item[1] for item in operations] == [1] * 7 + [2] * 7
    assert [item[2] for item in operations[:7]] == list(census.NODES)
    assert [item[2] for item in operations[7:]] == list(census.NODES)
    assert [item[3] for item in operations[:7]] == [f"10.141.0.{i}" for i in range(1, 8)]
    operation_challenges = [item[4] for item in operations]
    assert len(set(operation_challenges)) == 14
    assert all(census.CHALLENGE_RE.fullmatch(item) for item in operation_challenges)
    assert operations[0][4] != operations[7][4]


def test_operation_challenges_are_master_round_index_node_ip_domain_bound(census):
    first = census._expected_operations("1" * 64)
    second = census._expected_operations("2" * 64)
    assert [item[4] for item in first] != [item[4] for item in second]
    for index, round_index, node, ip, operation_challenge, _ in first:
        assert operation_challenge == census._operation_challenge(
            "1" * 64,
            operation_index=index,
            round_index=round_index,
            node=node,
            ip=ip,
        )


def test_embedded_root_helper_and_local_plan_have_identical_argv(census):
    helper = _load_embedded_without_main(census.ROOT_HELPER_SOURCE)
    helper.update(
        {
            "__remote_source_b64__": census.REMOTE_SOURCE_B64,
            "__remote_source_sha256__": census.REMOTE_SOURCE_SHA256,
            "__remote_verifier__": census.REMOTE_VERIFIER,
        }
    )
    master = "3" * 64
    for index, round_index, node, ip, operation_challenge, _ in census._expected_operations(master):
        assert (
            helper["_operation_challenge"](master, index, round_index, node, ip)
            == operation_challenge
        )
        assert helper["_ssh_argv"](
            index, round_index, node, ip, master
        ) == census.expected_ssh_argv(
            node,
            ip,
            master,
            operation_index=index,
            round_index=round_index,
        )


def test_internal_ssh_argv_locks_group_ecdsa_and_blocks_ambient_features(census):
    challenge = "c" * 64
    for node, ip in census.NODE_IPS.items():
        index = int(node[-3:])
        argv = census.expected_ssh_argv(node, ip, challenge, operation_index=index, round_index=1)
        assert argv[:5] == ("/usr/bin/ssh", "-n", "-T", "-F", "/dev/null")
        assert f"HostKeyAlias={node}" in argv
        assert f"{census.INTERNAL_USER}@{ip}" in argv
        options = set(argv)
        assert "StrictHostKeyChecking=yes" in options
        assert "HostKeyAlgorithms=ecdsa-sha2-nistp256" in options
        assert "UserKnownHostsFile=/root/.ssh/known_hosts" in options
        assert "GlobalKnownHostsFile=/dev/null" in options
        assert "KnownHostsCommand=none" in options
        assert "UpdateHostKeys=no" in options
        assert "ConnectionAttempts=1" in options
        assert "ClearAllForwardings=yes" in options
        assert "PermitLocalCommand=no" in options
        assert "ForwardAgent=no" in options
        assert "ForwardX11=no" in options
        assert all("ed25519" not in item.lower() for item in argv)


@pytest.mark.parametrize(
    ("node", "ip", "challenge"),
    [
        (True, "10.141.0.1", "a" * 64),
        ("node001", 1, "a" * 64),
        ("node001", "10.141.0.1", True),
        ("node001", "10.141.0.01", "a" * 64),
        ("node008", "10.141.0.8", "a" * 64),
    ],
)
def test_internal_ssh_target_rejects_type_confusion_and_nonplan_values(census, node, ip, challenge):
    with pytest.raises(census.CensusError):
        census.expected_ssh_argv(node, ip, challenge, operation_index=1, round_index=1)


def test_outer_command_is_dynamic_challenge_bound_and_single_sudo_helper(census):
    first = census.expected_outer_command_argv("1" * 64)
    second = census.expected_outer_command_argv("2" * 64)
    assert first != second
    assert first[:4] == ("/usr/bin/sudo", "-S", "-p", "")
    assert first.count("/usr/bin/sudo") == 1
    assert first[-1] == "1" * 64
    assert census._argv_sha256(first) != census._argv_sha256(second)


def test_complete_census_is_only_group_scoped_corroboration(census):
    result = _result(census, _payload(census))
    assert result["result_kind"] == "diagnostic_result"
    assert result["classification"] == "group_scoped_self_identity_corroborated"
    assert result["census_completed"] is True
    assert result["group_scoped_corroboration"] is True
    assert result["credential_scope"] == census.GROUP_CREDENTIAL_SCOPE
    assert result["shared_group_credential"] is True
    assert result["physical_identity_verified"] is False
    assert result["independent_trust_root"] is False
    assert result["formal_inventory_written"] is False
    assert result["scientific_launch_authorized"] is False


def test_complete_census_recomputes_public_key_fingerprint_locally(census):
    result = _result(census, _payload(census))
    assert {item["ecdsa_fingerprint"] for item in result["node_summaries"].values()} == {
        census.EXPECTED_ECDSA_FINGERPRINT
    }


def _exercise_embedded_known_hosts_parser(census, raw: bytes):
    helper = _load_embedded_without_main(census.ROOT_HELPER_SOURCE)
    helper["EXPECTED_FINGERPRINT"] = census.EXPECTED_ECDSA_FINGERPRINT
    helper["EXPECTED_KNOWN_HOSTS_BYTES"] = len(raw)
    helper["EXPECTED_KNOWN_HOSTS_SHA256"] = hashlib.sha256(raw).hexdigest()
    return helper["_known_hosts_bindings"](raw)


def _plain_known_hosts(census) -> bytes:
    return b"".join(
        f"{node} ecdsa-sha2-nistp256 {census.TEST_ECDSA_BLOB_B64}\n".encode("ascii")
        for node in census.NODES
    )


def test_embedded_known_hosts_parser_proves_one_unmarked_expected_key_per_alias(census):
    bindings = _exercise_embedded_known_hosts_parser(census, _plain_known_hosts(census))
    assert set(bindings) == set(census.NODES)
    assert all(
        value == {"entry_count": 1, "fingerprint": census.EXPECTED_ECDSA_FINGERPRINT}
        for value in bindings.values()
    )


def test_embedded_known_hosts_parser_supports_exact_hashed_aliases(census):
    lines = []
    for index, node in enumerate(census.NODES, start=1):
        salt = hashlib.sha256(f"salt:{index}".encode("ascii")).digest()[:20]
        digest = hmac.new(salt, node.encode("ascii"), hashlib.sha1).digest()
        host = "|1|{}|{}".format(
            base64.b64encode(salt).decode("ascii"),
            base64.b64encode(digest).decode("ascii"),
        )
        lines.append(f"{host} ecdsa-sha2-nistp256 {census.TEST_ECDSA_BLOB_B64}\n".encode("ascii"))
    bindings = _exercise_embedded_known_hosts_parser(census, b"".join(lines))
    assert all(value["entry_count"] == 1 for value in bindings.values())


def test_embedded_known_hosts_parser_rejects_duplicate_alias_entry(census):
    raw = _plain_known_hosts(census)
    raw += f"node001 ecdsa-sha2-nistp256 {census.TEST_ECDSA_BLOB_B64}\n".encode("ascii")
    with pytest.raises(ValueError, match="cardinality"):
        _exercise_embedded_known_hosts_parser(census, raw)


def test_embedded_known_hosts_parser_rejects_marked_alias_entry(census):
    raw = _plain_known_hosts(census).replace(
        b"node001 ecdsa-sha2-nistp256",
        b"@revoked node001 ecdsa-sha2-nistp256",
        1,
    )
    with pytest.raises(ValueError, match="marked"):
        _exercise_embedded_known_hosts_parser(census, raw)


def test_embedded_known_hosts_parser_rejects_wrong_alias_key(census):
    wrong = base64.b64encode(_ecdsa_blob(b"wrong-known-hosts-key")).decode("ascii")
    raw = _plain_known_hosts(census).replace(
        census.TEST_ECDSA_BLOB_B64.encode("ascii"), wrong.encode("ascii"), 1
    )
    with pytest.raises(ValueError, match="fingerprint"):
        _exercise_embedded_known_hosts_parser(census, raw)


@pytest.mark.parametrize("field", ["dmi_uuid_sha256", "machine_id_sha256", "boot_id_sha256"])
def test_duplicate_identity_field_prevents_corroboration(census, field):
    payload = _payload(census)
    node001 = _remote_record(census, payload["operations"][0])[field]
    _replace_remote(census, payload["operations"][1], **{field: node001})
    _replace_remote(census, payload["operations"][8], **{field: node001})
    result = _result(census, payload)
    assert result["result_kind"] == "diagnostic_result"
    assert result["classification"] == "group_scoped_self_identity_not_corroborated"
    assert result["group_scoped_corroboration"] is False


def test_fully_cloned_node_identifiers_prevent_corroboration(census):
    payload = _payload(census)
    source = _remote_record(census, payload["operations"][0])
    cloned = {
        field: source[field] for field in ("dmi_uuid_sha256", "machine_id_sha256", "boot_id_sha256")
    }
    for index in (1, 8):
        _replace_remote(census, payload["operations"][index], **cloned)
    result = _result(census, payload)
    assert result["group_scoped_corroboration"] is False
    assert result["physical_identity_verified"] is False


def test_identity_change_between_rounds_prevents_corroboration(census):
    payload = _payload(census)
    _replace_remote(census, payload["operations"][7], boot_id_sha256=_hash("changed-boot"))
    result = _result(census, payload)
    assert result["classification"] == "group_scoped_self_identity_not_corroborated"
    assert result["node_summaries"]["node001"]["rounds_stable"] is False


def test_cross_round_stdout_replay_is_rejected_as_unknown(census):
    payload = _payload(census)
    payload["operations"][7]["stdout"] = payload["operations"][0]["stdout"]
    result = _result(census, payload)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_protocol_or_identity_ambiguous"


def test_cross_node_stdout_swap_is_rejected_as_unknown(census):
    payload = _payload(census)
    payload["operations"][0]["stdout"], payload["operations"][1]["stdout"] = (
        payload["operations"][1]["stdout"],
        payload["operations"][0]["stdout"],
    )
    assert _result(census, payload)["result_kind"] == "unknown_active"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("operation_challenge", "b" * 64),
        ("expected_hostname", "node002"),
        ("hostname_short", "node002"),
        ("expected_server_ip", "10.141.0.2"),
        ("ssh_connection_server_ip", "10.141.0.2"),
        ("ecdsa_key_type", "ssh-ed25519"),
        ("remote_payload_sha256", "0" * 64),
    ],
)
def test_wrong_remote_identity_binding_is_unknown(census, field, value):
    payload = _payload(census)
    _replace_remote(census, payload["operations"][0], **{field: value})
    result = _result(census, payload)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_protocol_or_identity_ambiguous"


def test_wrong_remote_ecdsa_blob_is_unknown(census):
    payload = _payload(census)
    other = base64.b64encode(_ecdsa_blob(b"other-key")).decode("ascii")
    _replace_remote(census, payload["operations"][0], ecdsa_public_blob_b64=other)
    assert _result(census, payload)["result_kind"] == "unknown_active"


@pytest.mark.parametrize(
    "blob",
    [
        "not-base64",
        base64.b64encode(_ssh_string(b"ssh-ed25519") + _ssh_string(b"x" * 32)).decode("ascii"),
        base64.b64encode(_ssh_string(b"ecdsa-sha2-nistp256") + _ssh_string(b"nistp256")).decode(
            "ascii"
        ),
        base64.b64encode(
            _ssh_string(b"ecdsa-sha2-nistp256")
            + _ssh_string(b"nistp256")
            + _ssh_string(b"\x03" + b"x" * 64)
        ).decode("ascii"),
    ],
)
def test_ecdsa_wire_parser_rejects_malformed_or_wrong_type(census, blob):
    with pytest.raises(census.CensusError):
        census.ecdsa_fingerprint(blob)


def test_changed_known_hosts_is_unknown_and_never_inventory_evidence(census):
    payload = _payload(census)
    payload["known_hosts_after"] = _snapshot(census, changed=True)
    payload["status"] = "known_hosts_changed"
    result = _result(census, payload)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "partial_failure_or_trust_state_changed"


@pytest.mark.parametrize(
    "mutator",
    [
        lambda snapshot: snapshot.update(mode=stat.S_IFREG | 0o620),
        lambda snapshot: snapshot.update(mode=stat.S_IFREG | 0o602),
        lambda snapshot: snapshot.update(gid=1),
        lambda snapshot: snapshot.update(sha256="0" * 64),
        lambda snapshot: snapshot.update(size=4012),
        lambda snapshot: snapshot["ecdsa_alias_bindings"]["node001"].update(entry_count=2),
        lambda snapshot: snapshot["ecdsa_alias_bindings"]["node001"].update(entry_count=True),
        lambda snapshot: snapshot["ecdsa_alias_bindings"]["node001"].update(
            fingerprint="SHA256:wrong"
        ),
    ],
)
def test_untrusted_known_hosts_state_is_rejected(census, mutator):
    payload = _payload(census)
    mutator(payload["known_hosts_before"])
    with pytest.raises(census.CensusError):
        census._parse_helper(_raw(census, payload), expected_challenge="a" * 64)


def test_partial_operation_failure_is_unknown_and_never_retried(census):
    payload = _payload(census)
    failed = payload["operations"][2]
    failed.update(
        {
            "child_exit_confirmed": False,
            "cleanup_attempted": True,
            "failure_kind": "timeout",
            "returncode": None,
            "stderr": _stream(b""),
            "stdout": _stream(b""),
        }
    )
    payload["operations"] = payload["operations"][:3]
    payload["completed_operation_count"] = 3
    payload["internal_authenticated_ssh_invocation_count"] = 3
    payload["failure_kind"] = "timeout"
    payload["status"] = "operation_failure"
    result = _result(census, payload)
    assert result["result_kind"] == "unknown_active"
    assert result["observation"]["automatic_retry_allowed"] is False
    assert result["observation"]["automatic_retry_performed"] is False


def test_confirmed_stream_close_failure_is_still_unknown(census):
    payload = _payload(census)
    failed = payload["operations"][0]
    failed.update(cleanup_attempted=True, failure_kind="stream_close_failure")
    payload["operations"] = [failed]
    payload["completed_operation_count"] = 1
    payload["internal_authenticated_ssh_invocation_count"] = 1
    payload["failure_kind"] = "stream_close_failure"
    payload["status"] = "operation_failure"
    result = _result(census, payload)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "partial_failure_or_trust_state_changed"


@pytest.mark.parametrize(
    ("stdout", "stderr", "returncode"),
    [
        (b"{}\n", b"outer error\n", 0),
        (b"{}\n", b"", 72),
        ("not-bytes", b"", 0),
        (b"{}\n", "not-bytes", 0),
        (b"{}\n", b"", True),
        (b"{}\n", b"", 0.0),
    ],
)
def test_outer_failure_or_type_confusion_is_unknown(census, stdout, stderr, returncode):
    result = census.interpret_helper_result(stdout, stderr, returncode, expected_challenge="a" * 64)
    assert result["result_kind"] == "unknown_active"


@pytest.mark.parametrize(
    "mutator",
    [
        lambda payload: payload.update(effective_uid=True),
        lambda payload: payload.update(effective_uid=0.0),
        lambda payload: payload.update(expected_operation_count=14.0),
        lambda payload: payload.update(completed_operation_count=True),
        lambda payload: payload.update(internal_authenticated_ssh_invocation_count=14.0),
        lambda payload: payload["operations"][0].update(index=True),
        lambda payload: payload["operations"][0].update(round=1.0),
        lambda payload: payload["operations"][0].update(operation_challenge=True),
        lambda payload: payload["known_hosts_before"].update(mode=float(stat.S_IFREG | 0o600)),
    ],
)
def test_helper_integer_fields_reject_bool_float_confusion(census, mutator):
    payload = _payload(census)
    mutator(payload)
    with pytest.raises(census.CensusError):
        census._parse_helper(_raw(census, payload), expected_challenge="a" * 64)


@pytest.mark.parametrize(
    "changes",
    [
        {"effective_uid": True},
        {"effective_uid": 1001.0},
        {"operation_index": True},
        {"operation_index": 1.0},
        {"round": True},
        {"round": 1.0},
        {"physical_identity_verified": 0},
        {"writes_performed": 0},
        {"scientific_process_started": 0},
        {"raw_dmi_machine_boot_values_emitted": 0},
    ],
)
def test_remote_fields_reject_bool_integer_float_confusion(census, changes):
    payload = _payload(census)
    _replace_remote(census, payload["operations"][0], **changes)
    assert _result(census, payload)["result_kind"] == "unknown_active"


def test_operation_reordering_is_rejected(census):
    payload = _payload(census)
    payload["operations"][0], payload["operations"][1] = (
        payload["operations"][1],
        payload["operations"][0],
    )
    with pytest.raises(census.CensusError, match="fixed plan"):
        census._parse_helper(_raw(census, payload), expected_challenge="a" * 64)


@pytest.mark.parametrize("raw", [b"{}", b'{"a":1,"a":2}\n', b'{"x":NaN}\n', b"x\n", b"{}\n{}\n"])
def test_noncanonical_or_ambiguous_json_is_rejected(census, raw):
    with pytest.raises(census.CensusError):
        census._strict_json_line(raw, limit=1024, label="test")


def test_stable_dependency_rejects_unapproved_path(census, tmp_path):
    candidate = tmp_path / "copy.py"
    candidate.write_bytes(census.BASE_DIAGNOSTIC_PATH.read_bytes())
    with pytest.raises(census.CensusError, match="path differs"):
        census._stable_file(
            candidate,
            census.BASE_DIAGNOSTIC_SHA256,
            approved_path=census.BASE_DIAGNOSTIC_PATH,
        )


def test_stable_dependency_rejects_fstat_toctou(census, monkeypatch, tmp_path):
    candidate = tmp_path / "reviewed.py"
    content = b"print('fixed')\n"
    candidate.write_bytes(content)
    real_fstat = census.os.fstat
    calls = 0

    def changing_fstat(descriptor):
        nonlocal calls
        calls += 1
        observed = real_fstat(descriptor)
        if calls == 1:
            return observed
        return types.SimpleNamespace(
            st_dev=observed.st_dev,
            st_ino=observed.st_ino,
            st_mode=observed.st_mode,
            st_size=observed.st_size,
            st_mtime_ns=observed.st_mtime_ns + 1,
        )

    monkeypatch.setattr(census.os, "fstat", changing_fstat)
    with pytest.raises(census.CensusError, match="identity differs"):
        census._stable_file(
            candidate,
            hashlib.sha256(content).hexdigest(),
            approved_path=candidate,
        )


def test_fake_sys_modules_dependency_is_not_executed(census, monkeypatch):
    fake = types.ModuleType("hashlib")
    fake.sha256 = lambda _value=b"": (_ for _ in ()).throw(AssertionError("fake hashlib used"))
    monkeypatch.setitem(sys.modules, "hashlib", fake)
    loaded = census._load_base()
    assert loaded.hashlib is census.hashlib
    assert sys.modules["hashlib"] is fake


def test_import_hook_pollution_fails_closed(census, monkeypatch):
    original = builtins.__import__

    def poisoned_import(*args, **kwargs):
        return original(*args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", poisoned_import)
    with pytest.raises(census.CensusError, match="import hook"):
        census._load_base()


def test_collections_package_attribute_pollution_cannot_replace_binding(census, monkeypatch):
    fake = types.ModuleType("collections.abc")
    fake.Sequence = object
    monkeypatch.setattr(census.collections, "abc", fake)
    loaded = census._load_base()
    assert loaded.Sequence is census.Sequence


def test_runtime_rebinds_only_diagnostic_contract(census):
    challenge = "d" * 64
    runtime = census._prepare_runtime(challenge)
    payload = runtime._base_payload("0" * 64)
    assert runtime.DIAGNOSTIC_PATH == census.CENSUS_PATH
    assert runtime.EXPECTED_COMMAND_ARGV == census.expected_outer_command_argv(challenge)
    assert payload["census_completed"] is False
    assert payload["physical_identity_verified"] is False
    assert payload["shared_group_credential"] is True
    assert payload["scientific_launch_authorized"] is False
    assert payload["formal_inventory_written"] is False


def test_reviewed_transport_secret_scanner_detects_nested_secret(census):
    runtime = census._prepare_runtime("e" * 64)
    secrets = {
        "GPU2_PASSWORD": bytearray(b"gateway-fixture-secret"),
        "HPC_PASSWORD": bytearray(b"hpc-fixture-secret"),
    }
    lengths = {name: len(value) for name, value in secrets.items()}
    clean = _raw(census, _payload(census, challenge="e" * 64))
    assert runtime._scan_helper_envelope_for_secrets(clean, b"", secrets, lengths) is False
    contaminated = (
        census._canonical_bytes(
            {"content_b64": base64.b64encode(b"hpc-fixture-secret").decode("ascii")}
        )
        + b"\n"
    )
    assert runtime._scan_helper_envelope_for_secrets(contaminated, b"", secrets, lengths) is True


def test_source_has_no_embedded_credentials_or_formal_inventory_write(census):
    source = SOURCE.read_text(encoding="utf-8")
    assert "GPU2_PASSWORD=" not in source
    assert "HPC_PASSWORD=" not in source
    assert 'formal_inventory_written": True' not in source
    assert 'reviewed_inventory_written": True' not in source
    assert 'scientific_launch_authorized": True' not in source


def test_default_invocation_is_zero_action_local_plan(census):
    completed = subprocess.run(
        [sys.executable, "-B", str(SOURCE)],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0
    assert completed.stderr == ""
    payload = json.loads(completed.stdout)
    assert payload["event"] == census.EVENT + "_local_plan"
    assert payload["connection_attempted"] is False
    assert payload["privilege_elevation_attempted"] is False
    assert payload["writes_performed"] is False
    assert payload["scientific_computation_started"] is False
    assert payload["physical_identity_verified"] is False


def test_expected_hash_without_explicit_census_remains_zero_action(census):
    completed = subprocess.run(
        [sys.executable, "-B", str(SOURCE), "--expected-census-sha256", "0" * 64],
        cwd=ROOT,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 2
    payload = json.loads(completed.stdout)
    assert payload["connection_attempted"] is False
    assert payload["writes_performed"] is False


def test_wrong_self_hash_blocks_before_connection(census):
    completed = subprocess.run(
        [
            sys.executable,
            "-B",
            str(SOURCE),
            "--census",
            "--expected-census-sha256",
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
    assert payload["retry_allowed"] is False
    assert payload["retry_performed"] is False
    assert payload["census_completed"] is False
    assert payload["scientific_launch_authorized"] is False
