from __future__ import annotations

import ast
import hashlib
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import pytest

from scripts.revision import hpc_same_session_node_guard_v1 as guard_contract

SOURCE = Path(guard_contract.__file__).resolve()
REPO = SOURCE.parents[2]

# P-256 parameters used only to sign formal test receipts.  d=1 is deliberately public
# and is not a deployable cluster group key.
P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
TEST_PRIVATE = 1


def digest(label: str) -> str:
    return hashlib.sha256(label.encode("ascii")).hexdigest()


def attestation_document(candidate: dict[str, Any]) -> bytes:
    return json.dumps(
        candidate,
        allow_nan=False,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("ascii")


def point_add(
    left: tuple[int, int] | None, right: tuple[int, int] | None
) -> tuple[int, int] | None:
    if left is None:
        return right
    if right is None:
        return left
    x1, y1 = left
    x2, y2 = right
    if x1 == x2 and (y1 + y2) % P == 0:
        return None
    if left == right:
        slope = ((3 * x1 * x1 + A) * pow(2 * y1, -1, P)) % P
    else:
        slope = ((y2 - y1) * pow((x2 - x1) % P, -1, P)) % P
    x3 = (slope * slope - x1 - x2) % P
    return x3, (slope * (x1 - x3) - y1) % P


def scalar_mult(scalar: int, point: tuple[int, int]) -> tuple[int, int] | None:
    result: tuple[int, int] | None = None
    addend: tuple[int, int] | None = point
    value = scalar
    while value:
        if value & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        value >>= 1
    return result


def sign(message: bytes, *, private: int = TEST_PRIVATE, force_high_s: bool = False) -> str:
    z = int.from_bytes(hashlib.sha256(message).digest(), "big")
    counter = 0
    while True:
        material = b"same-session-guard-formal-test-k\x00" + message + counter.to_bytes(4, "big")
        k = int.from_bytes(hashlib.sha256(material).digest(), "big") % (N - 1) + 1
        point = scalar_mult(k, (GX, GY))
        assert point is not None
        r = point[0] % N
        s = (pow(k, -1, N) * (z + r * private)) % N
        if r and s:
            break
        counter += 1
    if s > N // 2:
        s = N - s
    if force_high_s:
        s = N - s
        assert s > N // 2
    return f"{r:064x}{s:064x}"


def make_limits() -> guard_contract.ResourceLimits:
    return guard_contract.ResourceLimits(
        max_rss_bytes=64 * 1024**3,
        cpu_time_seconds=82_800,
        wall_time_seconds=86_400,
        max_file_bytes=512 * 1024**3,
        max_open_files=4096,
        max_processes=64,
        heartbeat_seconds=300,
    )


def make_target() -> guard_contract.ExecutionTarget:
    return guard_contract.ExecutionTarget(
        argv=(
            "/opt/sensing/.venv/bin/python",
            "-m",
            "scripts.revision.formal_worker",
            "--plan",
            "/opt/sensing/frozen-plan.json",
        ),
        environment=(("OMP_NUM_THREADS", "12"), ("PYTHONHASHSEED", "0")),
        cpu_affinity=tuple(range(12)),
        limits=make_limits(),
    )


def make_pins() -> guard_contract.AuthorityPins:
    return guard_contract.AuthorityPins(
        authority_epoch="formal-test-only-2026-09-11",
        node_registry=tuple(
            guard_contract.NodeEndpoint(
                hostname=f"node{index:03d}",
                ipv4=f"10.77.0.{index}",
                interface="eno1",
            )
            for index in range(1, 8)
        ),
        group_public_key=guard_contract.GroupPublicKey(GX, GY),
        runtime_sha256=digest("runtime"),
        plan_sha256=digest("plan"),
        science_source_sha256=digest("science-source"),
        guard_source_sha256=digest("guard-source-independently-stable-read"),
        verifier_abi_sha256=guard_contract.ECDSA_VERIFIER_ABI_SHA256,
        verifier_implementation_sha256=(guard_contract.ECDSA_VERIFIER_IMPLEMENTATION_SHA256),
        expected_uid=1007,
        expected_gid=1007,
        authorization_validity_ns=5_000_000_000,
        execution_target=make_target(),
    )


def make_trusted() -> guard_contract.TrustedAuthority:
    pins = make_pins()
    return guard_contract.TrustedAuthority(
        pins=pins,
        caller_asserted_authority_sha256=pins.identity_sha256,
        caller_asserted_guard_source_sha256=pins.guard_source_sha256,
        caller_asserted_verifier_implementation_sha256=(
            guard_contract.ECDSA_VERIFIER_IMPLEMENTATION_SHA256
        ),
        receipt_provenance=guard_contract.AuthorityReceiptProvenance(
            receipt_manifest_file_sha256=digest("authority-receipt-file"),
            receipt_manifest_identity_sha256=digest("authority-receipt-content"),
            receipt_verifier_source_sha256=digest("authority-receipt-verifier-source"),
            receipt_verifier_implementation_sha256=digest(
                "authority-receipt-verifier-implementation"
            ),
        ),
    )


def make_observation(
    trusted: guard_contract.TrustedAuthority,
    *,
    hostname: str = "node003",
    remote_observed_monotonic_ns: int = 91_100_000_000,
) -> guard_contract.SessionObservation:
    endpoint = trusted.pins.endpoint(hostname)
    return guard_contract.SessionObservation(
        hostname=endpoint.hostname,
        ipv4=endpoint.ipv4,
        interface=endpoint.interface,
        boot_id="123e4567-e89b-12d3-a456-426614174000",
        machine_id_sha256=digest("machine-node003"),
        dmi_available=True,
        dmi_sha256=digest("dmi-node003"),
        net_namespace="net:[4026531993]",
        mount_namespace="mnt:[4026531841]",
        uid=1007,
        gid=1007,
        sshd_pid=4100,
        sshd_start_ticks=100_001,
        shell_pid=4107,
        shell_parent_pid=4100,
        shell_start_ticks=100_101,
        guard_pid=4112,
        guard_parent_pid=4107,
        guard_start_ticks=100_151,
        ssh_channel_binding_sha256=digest("one-persistent-ssh-channel"),
        runtime_sha256=trusted.pins.runtime_sha256,
        plan_sha256=trusted.pins.plan_sha256,
        science_source_sha256=trusted.pins.science_source_sha256,
        guard_source_sha256=trusted.pins.guard_source_sha256,
        verifier_abi_sha256=trusted.pins.verifier_abi_sha256,
        verifier_implementation_sha256=trusted.pins.verifier_implementation_sha256,
        cpu_affinity=trusted.pins.execution_target.cpu_affinity,
        resource_limits=trusted.pins.execution_target.limits,
        remote_observed_monotonic_ns=remote_observed_monotonic_ns,
    )


def make_attestation(
    trusted: guard_contract.TrustedAuthority,
    challenge: guard_contract.Challenge,
    observation: guard_contract.SessionObservation,
    *,
    private: int = TEST_PRIVATE,
    high_s: bool = False,
) -> dict[str, Any]:
    challenge_mapping = challenge.to_mapping()
    observation_mapping = observation.to_mapping()
    target_mapping = trusted.pins.execution_target.to_mapping()
    signing_bytes = guard_contract.attestation_signing_bytes(
        challenge=challenge_mapping,
        observation=observation_mapping,
        authority_sha256=trusted.caller_asserted_authority_sha256,
        execution_target=target_mapping,
    )
    return {
        "authority_sha256": trusted.caller_asserted_authority_sha256,
        "challenge": challenge_mapping,
        "execution_target": target_mapping,
        "observation": observation_mapping,
        "schema": guard_contract.ATTESTATION_SCHEMA,
        "signature_hex": sign(signing_bytes, private=private, force_high_s=high_s),
    }


def resign(candidate: dict[str, Any], *, private: int = TEST_PRIVATE) -> None:
    candidate["signature_hex"] = sign(
        guard_contract.attestation_signing_bytes(
            challenge=candidate["challenge"],
            observation=candidate["observation"],
            authority_sha256=candidate["authority_sha256"],
            execution_target=candidate["execution_target"],
        ),
        private=private,
    )


def identity_grant() -> tuple[
    guard_contract.SameSessionNodeGuard,
    guard_contract.TrustedAuthority,
    guard_contract.CapabilityGrant,
]:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    capability = protocol.accept_identity(
        attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
    )
    return protocol, trusted, capability


def pre_exec_grant() -> tuple[
    guard_contract.SameSessionNodeGuard,
    guard_contract.TrustedAuthority,
    guard_contract.PreExecAuthorization,
]:
    protocol, trusted, _capability = identity_grant()
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=2_000_000_000,
        controller_deadline_monotonic_ns=3_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=91_200_000_000),
    )
    authorization = protocol.authorize_pre_exec(
        attestation_document(candidate), controller_received_monotonic_ns=2_200_000_000
    )
    return protocol, trusted, authorization


def assert_no_science(error: pytest.ExceptionInfo[guard_contract.GuardRejected]) -> None:
    assert error.value.disposition is guard_contract.Disposition.NO_SCIENCE
    assert error.value.retry_permitted is True


def assert_unknown_active(error: pytest.ExceptionInfo[guard_contract.GuardRejected]) -> None:
    assert error.value.disposition is guard_contract.Disposition.UNKNOWN_ACTIVE
    assert error.value.retry_permitted is False


def assert_caller_asserted_receipt(
    mapping: dict[str, Any], trusted: guard_contract.TrustedAuthority
) -> None:
    assert mapping["authority_authentication"] == "caller_asserted"
    assert mapping["authority_receipt_provenance_identity_sha256"] == (
        trusted.receipt_provenance.identity_sha256
    )
    assert mapping["authenticated"] is False
    assert mapping["submission_eligible"] is False


def test_trust_model_and_all_execution_surfaces_are_explicitly_disabled() -> None:
    assert guard_contract.REQUIRED_NODE_NAMES == tuple(f"node{i:03d}" for i in range(1, 8))
    assert guard_contract.PRODUCTION_EXECUTION_ENABLED is False
    assert guard_contract.NETWORK_ACCESS_ENABLED is False
    assert guard_contract.SCIENCE_LAUNCH_ENABLED is False
    assert guard_contract.FORMAL_AUTHORITY_LOADING_ENABLED is False
    trusted = make_trusted()
    assert trusted.authentication is guard_contract.AuthorityAuthentication.CALLER_ASSERTED
    assert trusted.authenticated is False
    assert trusted.submission_eligible is False
    assert len(trusted.receipt_provenance.identity_sha256) == 64
    with pytest.raises(guard_contract.ProductionDisabled):
        guard_contract.load_formally_authenticated_authority(
            trusted.pins,
            trusted.pins.identity_sha256,
        )
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    for method in (protocol.connect, protocol.execute, protocol.launch):
        with pytest.raises(guard_contract.ProductionDisabled):
            method()
    assert protocol.disposition is guard_contract.Disposition.NO_SCIENCE


def test_valid_two_phase_grant_and_periodic_revalidation_remain_nonexecuting() -> None:
    protocol, trusted, authorization = pre_exec_grant()
    assert protocol.disposition is guard_contract.Disposition.CAPABILITY_GRANTED
    assert protocol.capability is not None
    assert protocol.capability.local_execution_enabled is False
    assert protocol.capability.authenticated is False
    assert authorization.local_execution_enabled is False
    assert authorization.next_operation == guard_contract.NEXT_OPERATION
    assert authorization.runtime_handoff.guard_pid == 4112
    assert authorization.controller_round_trip_ns == 200_000_000
    assert authorization.remote_observed_monotonic_ns == 91_200_000_000
    assert authorization.is_valid_at(authorization.authorized_controller_received_monotonic_ns)
    assert authorization.valid_until_controller_monotonic_ns == 7_200_000_000
    assert authorization.is_valid_at(7_200_000_000)
    assert not authorization.is_valid_at(7_200_000_001)
    assert protocol.capability is not None
    assert_caller_asserted_receipt(protocol.capability.to_mapping(), trusted)
    authorization_mapping = authorization.to_mapping()
    assert_caller_asserted_receipt(authorization_mapping, trusted)
    assert_caller_asserted_receipt(authorization_mapping["runtime_handoff"], trusted)
    assert authorization_mapping["next_operation"] == guard_contract.NEXT_OPERATION
    assert authorization_mapping["runtime_handoff"]["expected_plan_sha256"] == (
        trusted.pins.plan_sha256
    )
    assert authorization_mapping["runtime_handoff"]["required_pid_continuity"].startswith(
        "runtime-pid"
    )
    assert (
        authorization.runtime_handoff.first_periodic_receive_deadline_controller_monotonic_ns
        == 2_200_000_000 + make_limits().heartbeat_seconds * 10**9
    )

    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PERIODIC,
        controller_issued_monotonic_ns=3_000_000_000,
        controller_deadline_monotonic_ns=4_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=91_300_000_000),
    )
    receipt = protocol.accept_periodic_revalidation(
        attestation_document(candidate), controller_received_monotonic_ns=3_200_000_000
    )
    assert len(receipt.identity_sha256) == 64
    assert receipt.controller_round_trip_ns == 200_000_000
    assert receipt.remote_observed_monotonic_ns == 91_300_000_000
    assert_caller_asserted_receipt(receipt.to_mapping(), trusted)
    assert protocol.disposition is guard_contract.Disposition.CAPABILITY_GRANTED


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("observation", "hostname"), "node004"),
        (("observation", "ipv4"), "10.77.0.4"),
        (("observation", "interface"), "eno2"),
        (("observation", "runtime_sha256"), "b" * 64),
        (("observation", "plan_sha256"), "b" * 64),
        (("observation", "science_source_sha256"), "b" * 64),
        (("observation", "guard_source_sha256"), "b" * 64),
        (("observation", "verifier_abi_sha256"), "b" * 64),
        (("observation", "verifier_implementation_sha256"), "b" * 64),
        (("observation", "uid"), 1008),
        (("observation", "gid"), 1008),
        (("observation", "cpu_affinity"), list(range(1, 13))),
        (("observation", "resource_limits", "max_rss_bytes"), 64 * 1024**3 + 1),
        (("execution_target", "argv", 2), "scripts.revision.attacker"),
        (("execution_target", "environment", 0, 1), "96"),
        (("execution_target", "cpu_affinity"), list(range(1, 13))),
        (("execution_target", "resource_limits", "max_processes"), 65),
    ],
)
def test_independently_signed_pregrant_tampering_is_no_science(
    path: tuple[object, ...], replacement: object
) -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    target: Any = candidate
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = replacement
    resign(candidate)
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(error)
    assert protocol.capability is None


@pytest.mark.parametrize(
    ("path", "replacement"),
    [
        (("observation", "hostname"), "node004"),
        (("observation", "ipv4"), "10.77.0.4"),
        (("observation", "interface"), "eno2"),
        (("observation", "boot_id"), "123e4567-e89b-12d3-a456-426614174001"),
        (("observation", "machine_id_sha256"), "b" * 64),
        (("observation", "dmi_sha256"), "b" * 64),
        (("observation", "net_namespace"), "net:[4026532001]"),
        (("observation", "mount_namespace"), "mnt:[4026532002]"),
        (("observation", "uid"), 1008),
        (("observation", "gid"), 1008),
        (("observation", "sshd_start_ticks"), 100_002),
        (("observation", "shell_start_ticks"), 100_102),
        (("observation", "guard_start_ticks"), 100_152),
        (("observation", "ssh_channel_binding_sha256"), "b" * 64),
        (("observation", "runtime_sha256"), "b" * 64),
        (("observation", "plan_sha256"), "b" * 64),
        (("observation", "science_source_sha256"), "b" * 64),
        (("observation", "guard_source_sha256"), "b" * 64),
        (("observation", "verifier_abi_sha256"), "b" * 64),
        (("observation", "verifier_implementation_sha256"), "b" * 64),
        (("observation", "cpu_affinity"), list(range(1, 13))),
        (("observation", "resource_limits", "max_rss_bytes"), 64 * 1024**3 + 1),
        (("execution_target", "argv", 2), "scripts.revision.attacker"),
        (("execution_target", "environment", 0, 1), "96"),
        (("execution_target", "cpu_affinity"), list(range(1, 13))),
        (("execution_target", "resource_limits", "max_processes"), 65),
    ],
)
def test_independently_signed_postgrant_tampering_is_unknown_active(
    path: tuple[object, ...], replacement: object
) -> None:
    protocol, trusted, _capability = identity_grant()
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=2_000_000_000,
        controller_deadline_monotonic_ns=3_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=91_200_000_000),
    )
    target: Any = candidate
    for part in path[:-1]:
        target = target[part]
    target[path[-1]] = replacement
    resign(candidate)
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.authorize_pre_exec(
            attestation_document(candidate), controller_received_monotonic_ns=2_200_000_000
        )
    assert_unknown_active(error)


def test_dmi_unavailable_is_explicitly_bound_and_can_be_valid() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    mapping = make_observation(trusted).to_mapping()
    mapping["dmi_available"] = False
    mapping["dmi_sha256"] = None
    observation = guard_contract.SessionObservation.from_mapping(mapping)
    candidate = make_attestation(trusted, challenge, observation)
    protocol.accept_identity(
        attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
    )
    assert protocol.disposition is guard_contract.Disposition.CAPABILITY_GRANTED


def test_shared_group_signature_does_not_allow_cross_node_attestation() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    # This is a valid signature under the same group key, but from another pinned endpoint.
    other = make_observation(trusted, hostname="node004")
    candidate = make_attestation(trusted, challenge, other)
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(error)


def test_postgrant_identity_change_is_unknown_active_and_never_retryable() -> None:
    protocol, trusted, _capability = identity_grant()
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=2_000_000_000,
        controller_deadline_monotonic_ns=3_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=91_200_000_000),
    )
    candidate["observation"]["guard_start_ticks"] += 1
    resign(candidate)
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.authorize_pre_exec(
            attestation_document(candidate), controller_received_monotonic_ns=2_200_000_000
        )
    assert_unknown_active(error)
    assert protocol.retry_permitted is False
    with pytest.raises(guard_contract.GuardRejected) as repeated:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=3_000_000_000,
            controller_deadline_monotonic_ns=4_000_000_000,
        )
    assert_unknown_active(repeated)


def test_mapping_transport_after_capability_is_rejected_unknown_active() -> None:
    protocol, _trusted, _capability = identity_grant()
    protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=2_000_000_000,
        controller_deadline_monotonic_ns=3_000_000_000,
    )
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.authorize_pre_exec({}, controller_received_monotonic_ns=2_200_000_000)
    assert_unknown_active(error)
    assert isinstance(error.value.__cause__, ValueError)


def test_csprng_baseexception_after_capability_marks_unknown_active() -> None:
    trusted = make_trusted()
    calls = 0

    def entropy_source(size: int) -> bytes:
        nonlocal calls
        calls += 1
        assert size == 32
        if calls == 3:
            raise SystemExit("synthetic entropy failure")
        return hashlib.sha256(f"guard-entropy-{calls}".encode("ascii")).digest()

    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted,
        requested_hostname="node003",
        _entropy_source=entropy_source,
    )
    identity = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    protocol.accept_identity(
        attestation_document(make_attestation(trusted, identity, make_observation(trusted))),
        controller_received_monotonic_ns=1_200_000_000,
    )
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=2_000_000_000,
            controller_deadline_monotonic_ns=3_000_000_000,
        )
    assert_unknown_active(error)


def test_nonincreasing_periodic_clock_is_unknown_active() -> None:
    protocol, trusted, _authorization = pre_exec_grant()
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PERIODIC,
        controller_issued_monotonic_ns=3_000_000_000,
        controller_deadline_monotonic_ns=4_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=91_200_000_000),
    )
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_periodic_revalidation(
            attestation_document(candidate), controller_received_monotonic_ns=3_200_000_000
        )
    assert_unknown_active(error)


def test_pregrant_timeout_is_no_science_but_postgrant_timeout_is_unknown_active() -> None:
    trusted = make_trusted()
    before = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = before.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    with pytest.raises(guard_contract.GuardRejected) as pre_error:
        before.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=2_000_000_001
        )
    assert_no_science(pre_error)

    after, _trusted, _capability = identity_grant()
    with pytest.raises(guard_contract.GuardRejected) as post_error:
        after.report_timeout_or_ambiguity("heartbeat deadline passed")
    assert_unknown_active(post_error)


def test_remote_observation_clock_is_not_compared_to_controller_clock() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    independent_remote_clock = make_observation(trusted, remote_observed_monotonic_ns=10)
    candidate = make_attestation(trusted, challenge, independent_remote_clock)
    capability = protocol.accept_identity(
        attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
    )
    assert capability.remote_observed_monotonic_ns == 10


def test_postgrant_challenge_time_must_advance() -> None:
    protocol, _trusted, _capability = identity_grant()
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=1_100_000_000,
            controller_deadline_monotonic_ns=1_200_000_000,
        )
    assert_unknown_active(error)


def test_challenge_purposes_follow_identity_preexec_periodic_order() -> None:
    trusted = make_trusted()
    before_identity = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    with pytest.raises(guard_contract.GuardRejected) as pregrant_preexec:
        before_identity.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=1_000_000_000,
            controller_deadline_monotonic_ns=2_000_000_000,
        )
    assert_no_science(pregrant_preexec)

    before_preexec, _trusted, _capability = identity_grant()
    with pytest.raises(guard_contract.GuardRejected) as premature_periodic:
        before_preexec.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PERIODIC,
            controller_issued_monotonic_ns=2_000_000_000,
            controller_deadline_monotonic_ns=3_000_000_000,
        )
    assert_unknown_active(premature_periodic)

    after_preexec, _trusted, _authorization = pre_exec_grant()
    with pytest.raises(guard_contract.GuardRejected) as duplicate_preexec:
        after_preexec.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=3_000_000_000,
            controller_deadline_monotonic_ns=4_000_000_000,
        )
    assert_unknown_active(duplicate_preexec)


def test_disconnect_disposition_changes_exactly_at_capability_grant() -> None:
    trusted = make_trusted()
    before = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    with pytest.raises(guard_contract.GuardRejected) as pre_error:
        before.report_connection_loss()
    assert_no_science(pre_error)

    after, _trusted, _capability = identity_grant()
    with pytest.raises(guard_contract.GuardRejected) as post_error:
        after.report_connection_loss()
    assert_unknown_active(post_error)


def test_pregrant_connection_loss_closes_that_instance_permanently() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    document = attestation_document(make_attestation(trusted, challenge, make_observation(trusted)))
    with pytest.raises(guard_contract.GuardRejected) as lost:
        protocol.report_connection_loss()
    assert_no_science(lost)
    with pytest.raises(guard_contract.GuardRejected) as issue_again:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=2_000_000_000,
            controller_deadline_monotonic_ns=3_000_000_000,
        )
    assert_no_science(issue_again)
    with pytest.raises(guard_contract.GuardRejected) as accept_old:
        protocol.accept_identity(document, controller_received_monotonic_ns=1_200_000_000)
    assert_no_science(accept_old)
    assert protocol.capability is None


@pytest.mark.parametrize("method_name", ["connect", "execute", "launch"])
def test_disabled_surface_failure_after_capability_marks_unknown_active(
    method_name: str,
) -> None:
    protocol, _trusted, _capability = identity_grant()
    with pytest.raises(guard_contract.ProductionDisabled):
        getattr(protocol, method_name)()
    assert protocol.disposition is guard_contract.Disposition.UNKNOWN_ACTIVE
    assert protocol.retry_permitted is False


@pytest.mark.parametrize("method_name", ["connect", "execute", "launch"])
def test_disabled_surface_consumes_outstanding_challenge_and_cannot_be_overwritten(
    method_name: str,
) -> None:
    protocol, trusted, _capability = identity_grant()
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=2_000_000_000,
        controller_deadline_monotonic_ns=3_000_000_000,
    )
    document = attestation_document(
        make_attestation(
            trusted,
            challenge,
            make_observation(trusted, remote_observed_monotonic_ns=91_200_000_000),
        )
    )
    with pytest.raises(guard_contract.ProductionDisabled):
        getattr(protocol, method_name)()
    with pytest.raises(guard_contract.GuardRejected) as rejected:
        protocol.authorize_pre_exec(document, controller_received_monotonic_ns=2_200_000_000)
    assert_unknown_active(rejected)
    assert protocol.pre_exec_authorization is None


def test_connection_loss_and_identity_acceptance_are_serialized() -> None:
    trusted = make_trusted()

    def run_one_race() -> None:
        protocol = guard_contract.SameSessionNodeGuard(
            trusted_authority=trusted, requested_hostname="node003"
        )
        challenge = protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=1_000_000_000,
            controller_deadline_monotonic_ns=2_000_000_000,
        )
        document = attestation_document(
            make_attestation(trusted, challenge, make_observation(trusted))
        )
        barrier = threading.Barrier(3)
        outcomes: list[object] = []

        def accept() -> None:
            barrier.wait()
            try:
                outcomes.append(
                    protocol.accept_identity(
                        document, controller_received_monotonic_ns=1_200_000_000
                    )
                )
            except BaseException as exc:  # test captures both serialized outcomes
                outcomes.append(exc)

        def disconnect() -> None:
            barrier.wait()
            try:
                protocol.report_connection_loss()
            except BaseException as exc:  # expected GuardRejected terminal transition
                outcomes.append(exc)

        workers = [threading.Thread(target=accept), threading.Thread(target=disconnect)]
        for worker_thread in workers:
            worker_thread.start()
        barrier.wait()
        for worker_thread in workers:
            worker_thread.join(timeout=5)
            assert not worker_thread.is_alive()
        assert len(outcomes) == 2
        assert protocol.disposition in {
            guard_contract.Disposition.NO_SCIENCE,
            guard_contract.Disposition.UNKNOWN_ACTIVE,
        }
        with pytest.raises(guard_contract.GuardRejected):
            protocol.issue_challenge(
                purpose=guard_contract.ChallengePurpose.IDENTITY,
                controller_issued_monotonic_ns=2_000_000_000,
                controller_deadline_monotonic_ns=3_000_000_000,
            )

    for _attempt in range(16):
        run_one_race()


def test_challenge_response_replay_after_grant_is_unknown_active() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    candidate_document = attestation_document(candidate)
    protocol.accept_identity(candidate_document, controller_received_monotonic_ns=1_200_000_000)
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity(candidate_document, controller_received_monotonic_ns=1_300_000_000)
    assert_unknown_active(error)


def test_cross_instance_replay_is_rejected_by_connection_session_binding() -> None:
    trusted = make_trusted()
    first = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    second = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    assert first.connection_session_id != second.connection_session_id
    first_challenge = first.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    second.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    replay = make_attestation(trusted, first_challenge, make_observation(trusted))
    with pytest.raises(guard_contract.GuardRejected) as error:
        second.accept_identity(
            attestation_document(replay), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(error)


def test_challenge_budget_is_bounded_before_any_preallocation() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    for index in range(guard_contract.MAX_CHALLENGES):
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=index * 2 + 1,
            controller_deadline_monotonic_ns=index * 2 + 2,
        )
        with pytest.raises(guard_contract.GuardRejected) as consumed:
            protocol.accept_identity({}, controller_received_monotonic_ns=index * 2 + 1)
        assert_no_science(consumed)
    with pytest.raises(guard_contract.GuardRejected, match="maximum challenges") as exhausted:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=10_000,
            controller_deadline_monotonic_ns=10_001,
        )
    assert_no_science(exhausted)


def test_repeating_injected_entropy_is_rejected_before_capability() -> None:
    trusted = make_trusted()
    blocks = iter([b"s" * 32, *(b"n" * 32 for _ in range(9))])

    def repeating_source(size: int) -> bytes:
        assert size == 32
        return next(blocks)

    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted,
        requested_hostname="node003",
        _entropy_source=repeating_source,
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    candidate["signature_hex"] = "00" * 64
    with pytest.raises(guard_contract.GuardRejected) as first_error:
        protocol.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(first_error)
    with pytest.raises(guard_contract.GuardRejected) as reuse_error:
        protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=2_000_000_000,
            controller_deadline_monotonic_ns=3_000_000_000,
        )
    assert_no_science(reuse_error)


def test_zero_csprng_output_is_rejected_and_postgrant_issue_gap_is_unknown_active() -> None:
    trusted = make_trusted()
    with pytest.raises(ValueError, match="CSPRNG output"):
        guard_contract.SameSessionNodeGuard(
            trusted_authority=trusted,
            requested_hostname="node003",
            _entropy_source=lambda _size: b"\x00" * 32,
        )

    after, _trusted, _capability = identity_grant()
    too_late = 1_200_000_000 + make_limits().heartbeat_seconds * 10**9 + 1
    with pytest.raises(guard_contract.GuardRejected) as late_error:
        after.issue_challenge(
            purpose=guard_contract.ChallengePurpose.PRE_EXEC,
            controller_issued_monotonic_ns=too_late,
            controller_deadline_monotonic_ns=too_late + 1_000_000_000,
        )
    assert_unknown_active(late_error)


def test_postgrant_receive_gap_uses_controller_heartbeat_not_remote_clock() -> None:
    protocol, trusted, _capability = identity_grant()
    heartbeat_ns = make_limits().heartbeat_seconds * 10**9
    issue = 1_200_000_000 + heartbeat_ns - 10
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.PRE_EXEC,
        controller_issued_monotonic_ns=issue,
        controller_deadline_monotonic_ns=issue + 1_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted, remote_observed_monotonic_ns=10**15),
    )
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.authorize_pre_exec(
            attestation_document(candidate),
            controller_received_monotonic_ns=1_200_000_000 + heartbeat_ns + 1,
        )
    assert_unknown_active(error)


@pytest.mark.parametrize("mode", ["wrong-key", "high-s", "bit-flip"])
def test_signature_attacks_are_rejected(mode: str) -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(
        trusted,
        challenge,
        make_observation(trusted),
        private=2 if mode == "wrong-key" else 1,
        high_s=mode == "high-s",
    )
    if mode == "bit-flip":
        candidate["signature_hex"] = (
            "0" if candidate["signature_hex"][0] != "0" else "1"
        ) + candidate["signature_hex"][1:]
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(error)


def test_self_pin_and_raw_machine_id_members_are_not_in_candidate_schema() -> None:
    for extra_key, extra_value in (
        ("caller_asserted_authority_sha256", digest("attacker-self-pin")),
        ("machine_id", "raw-machine-id-must-never-appear"),
    ):
        trusted = make_trusted()
        protocol = guard_contract.SameSessionNodeGuard(
            trusted_authority=trusted, requested_hostname="node003"
        )
        challenge = protocol.issue_challenge(
            purpose=guard_contract.ChallengePurpose.IDENTITY,
            controller_issued_monotonic_ns=1_000_000_000,
            controller_deadline_monotonic_ns=2_000_000_000,
        )
        candidate = make_attestation(trusted, challenge, make_observation(trusted))
        if extra_key == "machine_id":
            candidate["observation"][extra_key] = extra_value
        else:
            candidate[extra_key] = extra_value
        with pytest.raises(guard_contract.GuardRejected) as error:
            protocol.accept_identity(
                attestation_document(candidate),
                controller_received_monotonic_ns=1_200_000_000,
            )
        assert_no_science(error)


def test_caller_asserted_authority_mismatches_fail_at_construction() -> None:
    pins = make_pins()
    provenance = make_trusted().receipt_provenance
    with pytest.raises(ValueError, match="caller assertion"):
        guard_contract.TrustedAuthority(
            pins=pins,
            caller_asserted_authority_sha256=digest("candidate-derived-wrong"),
            caller_asserted_guard_source_sha256=pins.guard_source_sha256,
            caller_asserted_verifier_implementation_sha256=(
                guard_contract.ECDSA_VERIFIER_IMPLEMENTATION_SHA256
            ),
            receipt_provenance=provenance,
        )
    with pytest.raises(ValueError, match="guard source"):
        guard_contract.TrustedAuthority(
            pins=pins,
            caller_asserted_authority_sha256=pins.identity_sha256,
            caller_asserted_guard_source_sha256=digest("wrong-guard"),
            caller_asserted_verifier_implementation_sha256=(
                guard_contract.ECDSA_VERIFIER_IMPLEMENTATION_SHA256
            ),
            receipt_provenance=provenance,
        )


def test_registry_requires_all_seven_unique_fixed_endpoints() -> None:
    pins = make_pins()
    values = dict(pins.__dict__)
    values["node_registry"] = pins.node_registry[:-1]
    with pytest.raises(ValueError, match="node001--node007"):
        guard_contract.AuthorityPins(**values)
    values["node_registry"] = tuple(
        guard_contract.NodeEndpoint(endpoint.hostname, "10.88.0.1", endpoint.interface)
        for endpoint in pins.node_registry
    )
    with pytest.raises(ValueError, match="unique"):
        guard_contract.AuthorityPins(**values)


@pytest.mark.parametrize(
    "authority_epoch",
    ["x" * 129, "ok\nnot-a-single-epoch", "界" * 43],
)
def test_authority_epoch_has_utf8_byte_and_control_character_policy(
    authority_epoch: str,
) -> None:
    values = dict(make_pins().__dict__)
    values["authority_epoch"] = authority_epoch
    with pytest.raises(ValueError, match="authority_epoch"):
        guard_contract.AuthorityPins(**values)


@pytest.mark.parametrize(
    "argv",
    [
        ("ssh", "node001"),
        ("/usr/bin/renice", "5", "99"),
        ("/opt/python", "worker.py", "--force"),
        ("/opt/python", "worker.py", "-o", "StrictHostKeyChecking=no"),
        ("/opt/python", "worker.py", "-o", "UserKnownHostsFile=/dev/null"),
        ("/opt/python", "worker.py", "--known_hosts", "/tmp/new"),
    ],
)
def test_target_rejects_control_plane_and_host_key_downgrades(argv: tuple[str, ...]) -> None:
    with pytest.raises(ValueError, match="forbidden"):
        guard_contract.ExecutionTarget(
            argv=argv,
            environment=(),
            cpu_affinity=(0,),
            limits=make_limits(),
        )


@pytest.mark.parametrize("key", ["PASSWORD", "API_TOKEN", "LD_PRELOAD", "PYTHONPATH"])
def test_target_rejects_secret_or_loader_environment(key: str) -> None:
    with pytest.raises(ValueError, match="forbidden"):
        guard_contract.ExecutionTarget(
            argv=("/opt/python", "worker.py"),
            environment=((key, "candidate-value"),),
            cpu_affinity=(0,),
            limits=make_limits(),
        )


def test_target_enforces_per_item_and_total_argv_utf8_byte_limits() -> None:
    with pytest.raises(ValueError, match="UTF-8 byte limit"):
        guard_contract.ExecutionTarget(
            argv=("/opt/python", "界" * (guard_contract.MAX_ARGV_ITEM_BYTES // 3 + 1)),
            environment=(),
            cpu_affinity=(0,),
            limits=make_limits(),
        )
    large_items = tuple("x" * 4_000 for _ in range(33))
    with pytest.raises(ValueError, match="total UTF-8 byte limit"):
        guard_contract.ExecutionTarget(
            argv=("/opt/python", *large_items),
            environment=(),
            cpu_affinity=(0,),
            limits=make_limits(),
        )


def test_target_enforces_environment_value_and_total_utf8_byte_limits() -> None:
    with pytest.raises(ValueError, match="UTF-8 byte limit"):
        guard_contract.ExecutionTarget(
            argv=("/opt/python",),
            environment=(("A", "界" * (guard_contract.MAX_ENVIRONMENT_VALUE_BYTES // 3 + 1)),),
            cpu_affinity=(0,),
            limits=make_limits(),
        )
    large_environment = tuple((f"SAFE_{index:03d}", "x" * 4_000) for index in range(33))
    with pytest.raises(ValueError, match="total UTF-8 byte limit"):
        guard_contract.ExecutionTarget(
            argv=("/opt/python",),
            environment=large_environment,
            cpu_affinity=(0,),
            limits=make_limits(),
        )


def test_direct_mappings_and_json_containers_are_bounded_before_tuple_conversion() -> None:
    target = make_target().to_mapping()
    target["argv"] = ["/opt/python"] * (guard_contract.MAX_ARGV_ITEMS + 1)
    with pytest.raises(ValueError, match="item limit"):
        guard_contract.ExecutionTarget.from_mapping(target)

    class OversizedMapping(dict[str, Any]):
        def __len__(self) -> int:
            return guard_contract.MAX_MAPPING_ITEMS + 1

    with pytest.raises(ValueError, match="mapping member limit"):
        guard_contract.Challenge.from_mapping(OversizedMapping())

    oversized = b"[" + b"0," * guard_contract.MAX_JSON_CONTAINER_ITEMS + b"0]"
    with pytest.raises(ValueError, match="root must be an object"):
        guard_contract.parse_attestation_json(oversized)
    oversized_object = b'{"x":[' + b"0," * guard_contract.MAX_JSON_CONTAINER_ITEMS + b"0]}"
    with pytest.raises(ValueError, match="array exceeds"):
        guard_contract.parse_attestation_json(oversized_object)


def test_strict_canonical_json_rejects_duplicates_extras_and_nan() -> None:
    with pytest.raises(ValueError, match="strict canonical"):
        guard_contract.parse_attestation_json(b'{"schema":"a","schema":"b"}')
    with pytest.raises(ValueError, match="strict canonical"):
        guard_contract.parse_attestation_json(b'{"x":NaN}')
    with pytest.raises(ValueError, match="canonical"):
        guard_contract.parse_attestation_json(b'{ "x": 1 }')
    deeply_nested = (
        b'{"x":' * (guard_contract.MAX_JSON_DEPTH + 2)
        + b"0"
        + b"}" * (guard_contract.MAX_JSON_DEPTH + 2)
    )
    with pytest.raises(ValueError, match="nesting|strict canonical"):
        guard_contract.parse_attestation_json(deeply_nested)


def test_public_acceptance_rejects_mapping_transport_before_parsing() -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity({}, controller_received_monotonic_ns=1_200_000_000)
    assert_no_science(error)


def test_boolean_cannot_cross_integer_fields() -> None:
    trusted = make_trusted()
    observation = make_observation(trusted).to_mapping()
    observation["guard_start_ticks"] = True
    with pytest.raises(ValueError, match="integer range"):
        guard_contract.SessionObservation.from_mapping(observation)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shell_parent_pid", 9999),
        ("guard_parent_pid", 4100),
        ("shell_start_ticks", 99_999),
        ("guard_start_ticks", 100_000),
    ],
)
def test_observation_enforces_sshd_shell_guard_parentage_and_start_order(
    field: str, value: int
) -> None:
    mapping = make_observation(make_trusted()).to_mapping()
    mapping[field] = value
    with pytest.raises(ValueError, match="topology"):
        guard_contract.SessionObservation.from_mapping(mapping)


def test_ambient_stdlib_monkeypatch_after_import_does_not_change_bound_verifier(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trusted = make_trusted()
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    candidate_document = attestation_document(candidate)
    monkeypatch.setattr(hashlib, "sha256", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(json, "dumps", lambda *_args, **_kwargs: "attacker")
    capability = protocol.accept_identity(
        candidate_document, controller_received_monotonic_ns=1_200_000_000
    )
    assert capability.authority_sha256 == trusted.caller_asserted_authority_sha256


def test_ambient_verifier_name_replacement_does_not_accept_bad_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trusted = make_trusted()
    monkeypatch.setattr(guard_contract, "_verify_ecdsa_p256", lambda *_args: True)
    monkeypatch.setattr(guard_contract, "_scalar_mult", lambda *_args: (1, 1))
    monkeypatch.setattr(guard_contract, "_point_add", lambda *_args: (1, 1))
    monkeypatch.setattr(guard_contract, "_FIXED_ECDSA_VERIFIER", lambda *_args: True)
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=trusted, requested_hostname="node003"
    )
    challenge = protocol.issue_challenge(
        purpose=guard_contract.ChallengePurpose.IDENTITY,
        controller_issued_monotonic_ns=1_000_000_000,
        controller_deadline_monotonic_ns=2_000_000_000,
    )
    candidate = make_attestation(trusted, challenge, make_observation(trusted))
    candidate["signature_hex"] = f"{1:064x}{1:064x}"
    with pytest.raises(guard_contract.GuardRejected) as error:
        protocol.accept_identity(
            attestation_document(candidate), controller_received_monotonic_ns=1_200_000_000
        )
    assert_no_science(error)


def test_ambient_environment_cannot_enable_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HPC_GUARD_ENABLE_PRODUCTION", "1")
    monkeypatch.setenv("HPC_GUARD_LAUNCH", "1")
    assert guard_contract.main([]) == 0
    assert guard_contract.main(["--production"]) == 78
    assert guard_contract.main(["--network"]) == 78
    assert guard_contract.main(["--launch"]) == 78
    monkeypatch.setattr(guard_contract, "PRODUCTION_EXECUTION_ENABLED", True)
    protocol = guard_contract.SameSessionNodeGuard(
        trusted_authority=make_trusted(), requested_hostname="node003"
    )
    with pytest.raises(guard_contract.ProductionDisabled):
        protocol.execute()


def test_source_has_no_network_or_process_control_imports() -> None:
    tree = ast.parse(SOURCE.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module.split(".")[0])
    assert imported.isdisjoint({"asyncio", "os", "paramiko", "socket", "subprocess"})


@pytest.mark.parametrize("module_mode", [False, True])
def test_direct_and_module_entrypoints_are_silent_zero_action(module_mode: bool) -> None:
    command = [sys.executable, "-B"]
    if module_mode:
        command.extend(["-m", "scripts.revision.hpc_same_session_node_guard_v1"])
    else:
        command.append(str(SOURCE))
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        command,
        cwd=REPO,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0
    assert completed.stdout == ""
    assert completed.stderr == ""


def test_module_has_no_deployable_default_node_ips_or_group_private_key() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    assert "10.77.0." not in source
    assert "PRIVATE KEY" not in source
    assert "TEST_PRIVATE" not in source
