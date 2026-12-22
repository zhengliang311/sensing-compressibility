# ruff: noqa: E501
from __future__ import annotations

import base64
import hashlib
import importlib.util
import ipaddress
import json
import stat
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(r"D:\FFFFFFFFFFFFFFF\NaturePaper_SensorCompress\sensing-compressibility")
SOURCE = ROOT / "scripts/revision/observe_hpc_internal_node_mapping_v1.py"


def _load():
    spec = importlib.util.spec_from_file_location("node_mapping_observer", SOURCE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def observer():
    return _load()


def _stat(seed: bytes, inode: int, mode: int = stat.S_IFREG | 0o644) -> dict[str, int]:
    return {
        "device": 2052,
        "gid": 0,
        "inode": inode,
        "mode": mode,
        "mtime_ns": 1_751_798_334_000_000_000,
        "size": len(seed),
        "uid": 0,
    }


def _file(seed: bytes, inode: int) -> dict[str, object]:
    identity = _stat(seed, inode)
    return {
        "content_sha256": hashlib.sha256(seed).hexdigest(),
        "opened": dict(identity),
        "path": dict(identity),
        "symlink_target_sha256": None,
    }


def _snapshot(observer, *, changed: bool = False) -> dict[str, object]:
    suffix = b"-changed" if changed else b""
    return {
        "etc_hosts_nodes": {node: [] for node in observer.NODES},
        "files": {
            "/etc/hosts": _file(b"hosts" + suffix, 101),
            "/etc/nsswitch.conf": _file(b"nsswitch" + suffix, 102),
            "/etc/resolv.conf": _file(b"resolv" + suffix, 103),
        },
        "nsswitch_hosts_order": ["files", "dns"],
    }


def _stream(raw: bytes) -> dict[str, object]:
    return {
        "bytes": len(raw),
        "content_b64": base64.b64encode(raw).decode("ascii"),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }


def _ssh_string(value: bytes) -> bytes:
    return len(value).to_bytes(4, "big") + value


def _ed25519(seed: str) -> bytes:
    return _ssh_string(b"ssh-ed25519") + _ssh_string(hashlib.sha256(seed.encode()).digest())


def _ecdsa(seed: str) -> bytes:
    point = b"\x04" + hashlib.sha512(seed.encode()).digest()
    return _ssh_string(b"ecdsa-sha2-nistp256") + _ssh_string(b"nistp256") + _ssh_string(point)


def _keyscan(target: str, seed: str) -> bytes:
    ecdsa = base64.b64encode(_ecdsa(seed)).decode("ascii")
    ed25519 = base64.b64encode(_ed25519(seed)).decode("ascii")
    return (f"{target} ecdsa-sha2-nistp256 {ecdsa}\n{target} ssh-ed25519 {ed25519}\n").encode()


def _default_mappings(observer, *, shared: bool) -> dict[str, tuple[list[str], list[str]]]:
    result = {}
    for index, node in enumerate(observer.NODES, start=1):
        address = "10.0.0.1" if shared else f"10.0.0.{index}"
        result[node] = ([address], [address])
    return result


def _payload(
    observer,
    *,
    mappings: dict[str, tuple[list[str], list[str]]] | None = None,
    shared_keys: bool = False,
    files_changed: bool = False,
) -> dict[str, object]:
    if mappings is None:
        mappings = _default_mappings(observer, shared=True)
    stable = all(values[0] == values[1] and values[0] for values in mappings.values())
    unique = sorted(
        {
            address
            for values in mappings.values()
            for round_values in values
            for address in round_values
        },
        key=lambda item: (ipaddress.ip_address(item).version, int(ipaddress.ip_address(item))),
    )
    admissible = stable and 0 < len(unique) <= observer.MAX_UNIQUE_IPS
    descriptors = observer._expected_operations(unique)
    if not admissible:
        descriptors = descriptors[:14]
    operations = []
    for index, phase, round_index, target_kind, target, family, argv in descriptors:
        if phase == "mapping":
            ips = mappings[target][round_index - 1]
            stdout = b"".join(f"{address} STREAM {target}\n".encode() for address in ips)
        else:
            seed = "shared-key" if shared_keys else target
            stdout = _keyscan(target, seed)
        operations.append(
            {
                "address_family": family,
                "argv_sha256": observer._argv_sha256(argv),
                "child_exit_confirmed": True,
                "child_started": True,
                "cleanup_attempted": False,
                "failure_kind": None,
                "index": index,
                "phase": phase,
                "returncode": 0,
                "round": round_index,
                "stderr": _stream(b""),
                "stdout": _stream(stdout),
                "target": target,
                "target_kind": target_kind,
            }
        )
    tools = {
        "/usr/bin/getent": _file(b"getent", 201),
        "/usr/bin/ssh-keyscan": _file(b"ssh-keyscan", 202),
    }
    keyscan_count = sum(item["phase"] == "keyscan" for item in operations)
    return {
        "direct_known_hosts_or_project_file_write_performed": False,
        "dns_or_nss_network_connections_may_have_occurred": True,
        "effective_uid": 1001,
        "failure": None,
        "files_after": _snapshot(observer, changed=files_changed),
        "files_before": _snapshot(observer),
        "helper_sha256": observer.ROOT_HELPER_SOURCE_SHA256,
        "infrastructure_logging_side_effects_excluded": False,
        "internal_authenticated_ssh_or_remote_command_attempted": False,
        "internal_keyscan_invocation_count": keyscan_count,
        "internal_keyscan_network_connection_count_observed": False,
        "internal_keyscan_network_connections_may_have_occurred": keyscan_count > 0,
        "mapping_admissible": admissible,
        "mapping_network_connection_count_observed": False,
        "max_unique_ips": observer.MAX_UNIQUE_IPS,
        "operations": operations,
        "preexisting_process_control_performed": False,
        "privilege_elevation_attempted": False,
        "resolved_unique_ips": unique,
        "schema": observer.HELPER_SCHEMA,
        "scientific_process_started": False,
        "scientific_use": False,
        "status": "observation_completed" if admissible else "mapping_not_admissible",
        "tools_after": {path: dict(value) for path, value in tools.items()},
        "tools_before": {path: dict(value) for path, value in tools.items()},
        "trust_approval_performed": False,
    }


def _raw(observer, payload: object) -> bytes:
    return observer._canonical_bytes(payload) + b"\n"


def test_frozen_outer_transport_dependency_matches(observer):
    assert (
        hashlib.sha256(observer.BASE_DIAGNOSTIC_PATH.read_bytes()).hexdigest()
        == observer.BASE_DIAGNOSTIC_SHA256
    )


def test_helper_compiles_is_bounded_and_unprivileged(observer):
    assert len(observer.ROOT_HELPER_SOURCE_BYTES) < 32_768
    compile(observer.ROOT_HELPER_SOURCE_BYTES, "<mapping-helper>", "exec")
    source = observer.ROOT_HELPER_SOURCE
    assert "os.geteuid() == 0" in source
    assert '"/usr/bin/getent"' in source
    assert '"/usr/bin/ssh-keyscan"' in source
    assert '"/usr/bin/ssh"' not in source
    assert "/usr/bin/sudo" not in source
    assert 'scientific_process_started": False' in source


def test_command_is_non_sudo_and_identity_derived(observer):
    assert observer.EXPECTED_COMMAND_ARGV[0] == "/usr/bin/env"
    assert "/usr/bin/sudo" not in observer.EXPECTED_COMMAND_ARGV
    assert observer.EXPECTED_COMMAND_ARGV[-2] == observer.ROOT_HELPER_SOURCE_B64
    assert observer.EXPECTED_COMMAND_ARGV[-1] == observer.ROOT_HELPER_SOURCE_SHA256
    assert (
        hashlib.sha256(observer.EXPECTED_COMMAND.encode()).hexdigest()
        == observer.EXPECTED_COMMAND_SHA256
    )


def test_expected_operations_scan_names_and_deduplicated_ipv4_ipv6(observer):
    operations = observer._expected_operations(["10.0.0.1", "2001:db8::1"])
    assert len(operations) == 32
    assert sum(item[1] == "mapping" for item in operations) == 14
    assert sum(item[1] == "keyscan" and item[3] == "node_name" for item in operations) == 14
    ip_commands = [item[-1] for item in operations if item[3] == "numeric_ip"]
    assert len(ip_commands) == 4
    assert all("ecdsa,ed25519" in command for command in ip_commands)
    assert sum("-4" in command for command in ip_commands) == 2
    assert sum("-6" in command for command in ip_commands) == 2


def test_complete_shared_endpoint_remains_non_authoritative(observer):
    result = observer.interpret_helper_result(_raw(observer, _payload(observer)), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["classification"] == "stable_mapping_shared_numeric_endpoint"
    assert result["observation"]["diagnostic_complete"] is True
    assert result["formal_hostkey_evidence"] is False
    assert result["independent_trust_root"] is False
    assert result["fingerprint_approval_performed"] is False
    assert result["remote_secret_forwarded"] is False


def test_distinct_ips_with_shared_presented_keys_are_distinguished(observer):
    payload = _payload(
        observer,
        mappings=_default_mappings(observer, shared=False),
        shared_keys=True,
    )
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["classification"] == "stable_distinct_mapping_with_shared_presented_keys"
    assert len(result["observation"]["resolved_unique_ips"]) == 7
    assert result["formal_hostkey_evidence"] is False


def test_distinct_ips_with_distinct_presented_keys_are_distinguished(observer):
    payload = _payload(observer, mappings=_default_mappings(observer, shared=False))
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["classification"] == "stable_distinct_mapping_and_key_presentations"
    assert result["observation"]["diagnostic_complete"] is True


def test_unstable_mapping_is_diagnostic_not_keyscan_or_trust_evidence(observer):
    mappings = _default_mappings(observer, shared=True)
    mappings["node001"] = (["10.0.0.1"], ["10.0.0.2"])
    payload = _payload(observer, mappings=mappings)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["classification"] == "partial_or_unstable_mapping_observation"
    assert result["observation"]["mapping_stable"] is False
    assert payload["internal_keyscan_invocation_count"] == 0
    assert result["formal_hostkey_evidence"] is False


def test_mapping_above_unique_ip_cap_never_schedules_keyscan(observer):
    mappings = {
        node: (
            [f"10.{index}.0.1", f"10.{index}.0.2", f"10.{index}.0.3"],
            [f"10.{index}.0.1", f"10.{index}.0.2", f"10.{index}.0.3"],
        )
        for index, node in enumerate(observer.NODES, start=1)
    }
    payload = _payload(observer, mappings=mappings)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert len(payload["resolved_unique_ips"]) == 21
    assert payload["internal_keyscan_invocation_count"] == 0
    assert result["observation"]["diagnostic_complete"] is False
    assert result["formal_hostkey_evidence"] is False


def test_file_change_makes_observation_incomplete(observer):
    payload = _payload(observer, files_changed=True)
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "diagnostic_result"
    assert result["observation"]["files_stable"] is False
    assert result["observation"]["diagnostic_complete"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("effective_uid", 0),
        ("privilege_elevation_attempted", True),
        ("internal_authenticated_ssh_or_remote_command_attempted", True),
        ("direct_known_hosts_or_project_file_write_performed", True),
        ("scientific_process_started", True),
        ("scientific_use", True),
        ("trust_approval_performed", True),
        ("internal_keyscan_network_connection_count_observed", True),
        ("mapping_network_connection_count_observed", True),
    ],
)
def test_safety_claim_mutations_are_rejected(observer, field, value):
    payload = _payload(observer)
    payload[field] = value
    with pytest.raises(observer.MappingObservationError):
        observer._parse_helper(_raw(observer, payload))


def test_keyscan_invocation_accounting_is_verified(observer):
    payload = _payload(observer)
    payload["internal_keyscan_invocation_count"] -= 1
    with pytest.raises(observer.MappingObservationError, match="network accounting"):
        observer._parse_helper(_raw(observer, payload))


@pytest.mark.parametrize(
    "mutator",
    [
        lambda payload: payload.update({"effective_uid": 1001.0}),
        lambda payload: payload.update({"max_unique_ips": 14.0}),
        lambda payload: payload.update(
            {
                "internal_keyscan_invocation_count": float(
                    payload["internal_keyscan_invocation_count"]
                )
            }
        ),
        lambda payload: payload["operations"][0].update(index=1.0),
        lambda payload: payload["operations"][0].update(round=True),
    ],
)
def test_security_critical_integer_fields_reject_json_type_confusion(observer, mutator):
    payload = _payload(observer)
    mutator(payload)
    with pytest.raises(observer.MappingObservationError):
        observer._parse_helper(_raw(observer, payload))


def test_dynamic_numeric_target_cannot_be_non_ip(observer):
    with pytest.raises(observer.MappingObservationError, match="nonnumeric"):
        observer._canonical_ips(["10.0.0.1;touch /tmp/x"], "IPs")


def test_noncanonical_ip_is_rejected(observer):
    with pytest.raises(observer.MappingObservationError, match="canonical"):
        observer._canonical_ips(["2001:0db8::1"], "IPs")


def test_wrong_ssh_wire_type_is_rejected(observer):
    encoded = base64.b64encode(_ecdsa("wrong")).decode("ascii")
    with pytest.raises(observer.MappingObservationError, match="embedded type"):
        observer._keyscan(f"node001 ssh-ed25519 {encoded}\n".encode(), "keyscan", "node001")


def test_keyscan_host_field_must_match_fixed_target(observer):
    raw = _keyscan("node002", "shared")
    with pytest.raises(observer.MappingObservationError, match="key line"):
        observer._keyscan(raw, "node001", "node001")


def test_operation_reordering_is_rejected(observer):
    payload = _payload(observer)
    payload["operations"][0], payload["operations"][1] = (
        payload["operations"][1],
        payload["operations"][0],
    )
    with pytest.raises(observer.MappingObservationError, match="operation identity"):
        observer._parse_helper(_raw(observer, payload))


def test_unconfirmed_helper_child_is_unknown_active(observer):
    payload = _payload(observer)
    last = payload["operations"][-1]
    last["child_exit_confirmed"] = False
    last["returncode"] = None
    last["failure_kind"] = "timeout"
    last["cleanup_attempted"] = True
    payload["failure"] = dict(last)
    payload["status"] = "operation_failure"
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_child_exit_unconfirmed"


def test_confirmed_helper_operation_failure_is_unknown_active(observer):
    payload = _payload(observer)
    last = payload["operations"][-1]
    last["failure_kind"] = "stream_too_large"
    last["cleanup_attempted"] = True
    payload["failure"] = dict(last)
    payload["status"] = "operation_failure"
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_operation_failure"
    assert result["trust_approval_performed"] is False


@pytest.mark.parametrize(
    ("failure_kind", "returncode", "stderr", "stdout"),
    [
        ("operation_nonzero", 2, b"", b""),
        ("unexpected_stderr", 0, b"resolver error\n", b""),
        ("mapping_parse_failure", 0, b"", b"not-an-address STREAM node001\n"),
    ],
)
def test_getent_semantic_failure_is_explicit_unknown_active(
    observer, failure_kind, returncode, stderr, stdout
):
    payload = _payload(observer)
    first = payload["operations"][0]
    first["failure_kind"] = failure_kind
    first["returncode"] = returncode
    first["stderr"] = _stream(stderr)
    first["stdout"] = _stream(stdout)
    payload["operations"] = [first]
    payload["failure"] = dict(first)
    payload["status"] = "operation_failure"
    payload["mapping_admissible"] = False
    payload["resolved_unique_ips"] = []
    payload["internal_keyscan_invocation_count"] = 0
    payload["internal_keyscan_network_connections_may_have_occurred"] = False
    result = observer.interpret_helper_result(_raw(observer, payload), b"", 0)
    assert result["result_kind"] == "unknown_active"
    assert result["classification"] == "helper_operation_failure"


def test_failure_record_rejects_bool_float_equality_confusion(observer):
    payload = _payload(observer)
    last = payload["operations"][-1]
    last["failure_kind"] = "timeout"
    last["cleanup_attempted"] = True
    payload["failure"] = dict(last)
    payload["failure"]["round"] = float(last["round"])
    payload["status"] = "operation_failure"
    with pytest.raises(observer.MappingObservationError, match="failure record"):
        observer._parse_helper(_raw(observer, payload))


def test_outer_nonzero_is_unknown_active(observer):
    result = observer.interpret_helper_result(_raw(observer, _payload(observer)), b"", 70)
    assert result["result_kind"] == "unknown_active"
    assert result["observation"] is None


@pytest.mark.parametrize("raw", [b"{}", b'{"a":1,"a":2}\n', b'{"x":NaN}\n', b"x\n", b"{}\n{}\n"])
def test_noncanonical_helper_output_is_rejected(observer, raw):
    with pytest.raises(observer.MappingObservationError):
        observer._strict_json_line(raw)


class _WrappedStdin:
    def __init__(self):
        self.channel = object()
        self.closed = False
        self.writes = []

    def write(self, value):
        self.writes.append(value)

    def close(self):
        self.closed = True


def test_stdin_adapter_suppresses_secret_locally(observer):
    wrapped = _WrappedStdin()
    lifecycle = {}
    adapter = observer._DiscardingStdin(wrapped, lifecycle)
    assert adapter.write(bytearray(b"secret\n")) is None
    assert wrapped.writes == []
    assert lifecycle == {"remote_secret_forwarded": False, "stdin_payload_suppressed_locally": True}
    adapter.close()
    assert adapter.closed is True


def test_runtime_rebinds_identity_and_suppresses_remote_secret(observer):
    runtime = observer._prepare_runtime()
    assert runtime.DIAGNOSTIC_PATH == observer.OBSERVER_PATH
    assert runtime.ROOT_HELPER_SOURCE_SHA256 == observer.ROOT_HELPER_SOURCE_SHA256
    assert runtime.EXPECTED_COMMAND_SHA256 == observer.EXPECTED_COMMAND_SHA256
    assert runtime.execute_single_helper is not None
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
    assert payload["mapping_observation_collected"] is False
    assert payload["formal_hostkey_evidence"] is False
    assert payload["privilege_elevation_attempted"] is False


def test_wrong_self_hash_blocks_before_connection(observer):
    completed = subprocess.run(
        [sys.executable, str(SOURCE), "--diagnose", "--expected-diagnostic-sha256", "0" * 64],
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
    assert payload["mapping_observation_collected"] is False
    assert payload["retry_allowed"] is False
    assert payload["scientific_use"] is False
