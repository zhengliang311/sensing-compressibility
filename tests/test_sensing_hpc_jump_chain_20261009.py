"""Authorized jump establishment only: all credentials, clients and I/O are fake."""

from __future__ import annotations

import hashlib
import importlib
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
transport = importlib.import_module("dispatch_stage1_v10k_parallel_v3_via_gpu2")
paramiko = transport.paramiko
SECRET_NAMES = ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD")
PIN_LABELS = ("gateway", "gpu1", "linux311")


class FakeStream:
    def __init__(self, payload=b""):
        self.payload = payload
        self.closed = False
        self.channel = SimpleNamespace(recv_exit_status=lambda: 7)

    def read(self):
        return self.payload

    def close(self):
        self.closed = True


class FakeTunnel:
    def __init__(self, gateway):
        self.gateway = gateway
        self.closed = False

    def close(self):
        self.closed = True


class FakeTransport:
    def __init__(self, client):
        self.client = client
        self.keepalives = []
        self.channels = []

    def is_active(self):
        return self.client.route.get(self.client.phase + "_active", True)

    def set_keepalive(self, seconds):
        self.keepalives.append(seconds)

    def open_channel(self, kind, destination, source, *, timeout):
        assert timeout == 45
        self.channels.append((kind, destination, source, timeout))
        self.client.chain.raise_at(self.client.gateway, "tunnel_open")
        tunnel = FakeTunnel(self.client.gateway)
        self.client.chain.tunnels.append(tunnel)
        return tunnel


class FakeClient:
    def __init__(self, chain):
        self.chain = chain
        self.policy = None
        self.closed = False
        self.commands = []
        self.streams = []
        self.command_error = None
        self.sftp_error = None
        self.sftp_handle = object()
        self.sftp_calls = 0
        self.transport = FakeTransport(self)

    def set_missing_host_key_policy(self, policy):
        self.policy = policy

    def connect(self, host, **kwargs):
        # No real env_secret or Paramiko connection is invoked by this fixture.
        assert self.chain.secret_names == list(SECRET_NAMES)
        assert isinstance(self.policy, transport.PinnedHostKeyPolicy)
        assert kwargs["look_for_keys"] is False and kwargs["allow_agent"] is False
        assert kwargs["timeout"] == kwargs["banner_timeout"] == kwargs["auth_timeout"] == 45
        self.gateway = self.policy.label if self.policy.label != "hpc" else kwargs["sock"].gateway
        self.phase = "hpc_connection" if self.policy.label == "hpc" else "gateway_connection"
        self.route = self.chain.routes.get(self.gateway, {})
        self.chain.connections.append((self, host, kwargs))
        self.chain.raise_at(self.gateway, self.phase)

    def get_transport(self):
        if self.route.get(self.phase + "_missing", False):
            return None
        return self.transport

    def close(self):
        self.closed = True

    def exec_command(self, command, *, timeout):
        self.commands.append((command, timeout))
        if self.command_error is not None:
            raise self.command_error
        streams = (FakeStream(), FakeStream(b"fake-out"), FakeStream(b"fake-err"))
        self.streams.append(streams)
        return streams

    def open_sftp(self):
        self.sftp_calls += 1
        if self.sftp_error is not None:
            raise self.sftp_error
        return self.sftp_handle


class FakeChain:
    def __init__(self, monkeypatch, routes=None, missing_secret=None):
        self.routes = routes or {}
        self.secret_names = []
        self.clients = []
        self.connections = []
        self.tunnels = []

        def fake_secret(name):
            self.secret_names.append(name)
            if name == missing_secret:
                raise RuntimeError("fake required credential missing: " + name)
            return "mock-only-secret-" + name

        def fake_client():
            client = FakeClient(self)
            self.clients.append(client)
            return client

        monkeypatch.setattr(transport, "env_secret", fake_secret)
        monkeypatch.setattr(paramiko, "SSHClient", fake_client)

    def raise_at(self, gateway, phase):
        failure = self.routes.get(gateway, {}).get(phase)
        if failure is not None:
            raise failure

    @property
    def labels(self):
        return [client.policy.label for client, _host, _kwargs in self.connections]

    def assert_failed_resources_closed(self, selected=None):
        assert all(client.closed for client in self.clients if client.gateway != selected)
        assert all(tunnel.closed for tunnel in self.tunnels if tunnel.gateway != selected)


def unavailable(gateway, phase, failure):
    return dict(gateway=gateway, phase=phase, error_type=type(failure).__name__, outcome="UNAVAILABLE")


def connected(gateway):
    return dict(gateway=gateway, phase="connected", error_type="", outcome="CONNECTED")


def test_fixed_authorized_order_endpoints_and_original_pins():
    assert transport.JUMP_GATEWAYS == (
        ("GPU2", "gateway", "tf290q6n.zjz-service.cn", 23035, "erzhu419", "GPU2_PASSWORD"),
        ("GPU1", "gpu1", "tf290q6n.zjz-service.cn", 22916, "erzhu419", "GPU1_PASSWORD"),
        ("311linux", "linux311", "tf290q6n.zjz-service.cn", 24856, "zhengliang", "LINUX311_PASSWORD"),
    )
    assert transport.HPC == ("202.197.46.16", 22, "zhengliang01", "HPC_PASSWORD")
    assert transport.EXPECTED_TRANSPORT_HOST_KEY_SHA256["gateway"] == "257b961fc4fe419da51800831827dd024f529c5ecb2e91f6537bfaee5bbaa2e5"
    assert transport.EXPECTED_TRANSPORT_HOST_KEY_SHA256["hpc"] == "9c461d38cbaa1213f500ae78f504e236942eec6fa6af7663d4538526370d4a01"
    assert issubclass(transport.TransportHostKeyMismatch, paramiko.SSHException)
    assert issubclass(transport.JumpChainUnavailable, paramiko.SSHException)


def test_primary_success_reads_all_credentials_first_and_skips_backups(monkeypatch):
    chain = FakeChain(monkeypatch)
    with transport.Session() as session:
        assert session.selected_gateway == "GPU2"
        assert session.connection_attempts == [connected("GPU2")]
        assert chain.labels == ["gateway", "hpc"]
        for (client, host, kwargs), endpoint in zip(chain.connections, (transport.GATEWAY, transport.HPC), strict=True):
            assert (host, kwargs["port"], kwargs["username"]) == endpoint[:3]
            assert kwargs["password"] == "mock-only-secret-" + endpoint[3]
            assert client.transport.keepalives == [30]
        assert chain.connections[0][2]["sock"] is None
        assert chain.connections[1][2]["sock"] is chain.tunnels[0]
        assert session.gateway.transport.channels == [("direct-tcpip", transport.HPC[:2], ("127.0.0.1", 0), 45)]
    assert chain.secret_names == list(SECRET_NAMES)
    assert all(client.closed for client in chain.clients)


@pytest.mark.parametrize("backup", ["GPU1", "311linux"])
def test_falls_back_once_in_authorized_order_to_second_or_third(monkeypatch, backup):
    first, second = OSError("fake first unavailable"), EOFError("fake second unavailable")
    routes = {"gateway": {"gateway_connection": first}}
    if backup == "311linux":
        routes["gpu1"] = {"gateway_connection": second}
    chain = FakeChain(monkeypatch, routes)
    with transport.Session() as session:
        assert session.selected_gateway == backup
        expected = [unavailable("GPU2", "gateway_connection", first)]
        labels = ["gateway", "gpu1", "hpc"]
        if backup == "311linux":
            expected.append(unavailable("GPU1", "gateway_connection", second))
            labels = ["gateway", "gpu1", "linux311", "hpc"]
        assert session.connection_attempts == expected + [connected(backup)]
        assert chain.labels == labels
        chain.assert_failed_resources_closed(selected={"GPU1": "gpu1", "311linux": "linux311"}[backup])
    assert all(client.closed for client in chain.clients)


@pytest.mark.parametrize("phase,exception_type", [
    ("gateway_connection", OSError), ("tunnel_open", EOFError),
    ("hpc_connection", paramiko.SSHException),
])
def test_precommand_availability_failure_at_each_phase_can_fallback(monkeypatch, phase, exception_type):
    failure = exception_type("fake pre-command unavailable")
    chain = FakeChain(monkeypatch, {"gateway": {phase: failure}})
    with transport.Session() as session:
        assert session.selected_gateway == "GPU1"
        assert session.connection_attempts == [unavailable("GPU2", phase, failure), connected("GPU1")]
        assert not any(client.commands for client in chain.clients)
        assert chain.labels == (["gateway", "gpu1", "hpc"] if phase != "hpc_connection" else ["gateway", "hpc", "gpu1", "hpc"])
        chain.assert_failed_resources_closed(selected="gpu1")


@pytest.mark.parametrize("phase", ["gateway_connection", "hpc_connection"])
@pytest.mark.parametrize("missing", [False, True])
def test_missing_or_inactive_transport_is_availability_not_terminal(monkeypatch, phase, missing):
    field = phase + ("_missing" if missing else "_active")
    chain = FakeChain(monkeypatch, {"gateway": {field: missing}})
    with transport.Session() as session:
        assert session.selected_gateway == "GPU1"
        assert session.connection_attempts == [
            dict(gateway="GPU2", phase=phase, error_type="SSHException", outcome="UNAVAILABLE"),
            connected("GPU1"),
        ]
        chain.assert_failed_resources_closed(selected="gpu1")


def terminal_failure(kind):
    if kind == "authentication":
        return paramiko.AuthenticationException("fake rejected credentials")
    if kind == "bad_host_key":
        key = SimpleNamespace(get_base64=lambda: "fake-key")
        return paramiko.BadHostKeyException("fake-host", key, key)
    if kind == "pin_mismatch":
        return transport.TransportHostKeyMismatch("fake pin mismatch")
    if kind == "channel":
        return paramiko.ChannelException(1, "fake channel rejected")
    return ValueError("fake protocol error")


@pytest.mark.parametrize("phase,kind", [
    ("gateway_connection", "authentication"), ("hpc_connection", "bad_host_key"),
    ("gateway_connection", "pin_mismatch"),
    ("tunnel_open", "channel"),
    ("hpc_connection", "protocol"),
])
def test_auth_identity_channel_and_unknown_errors_stop_without_backup(monkeypatch, phase, kind):
    failure = terminal_failure(kind)
    chain = FakeChain(monkeypatch, {"gateway": {phase: failure}})
    with pytest.raises(type(failure)) as observed:
        transport.Session()
    assert observed.value is failure
    assert chain.labels == (["gateway", "hpc"] if phase == "hpc_connection" else ["gateway"])
    chain.assert_failed_resources_closed()
    assert not any(client.commands for client in chain.clients)


@pytest.mark.parametrize("missing_secret", SECRET_NAMES)
def test_any_missing_required_credential_stops_before_client_or_socket(monkeypatch, missing_secret):
    chain = FakeChain(monkeypatch, missing_secret=missing_secret)
    with pytest.raises(RuntimeError, match="fake required credential missing"):
        transport.Session()
    assert chain.secret_names == list(SECRET_NAMES[:SECRET_NAMES.index(missing_secret) + 1])
    assert chain.clients == chain.connections == chain.tunnels == []


def test_exhaustion_is_bounded_typed_and_secret_free_with_phase_evidence(monkeypatch):
    failures = (OSError("mock-only-secret-GPU2_PASSWORD"), EOFError("mock-only-secret-GPU1_PASSWORD"), paramiko.SSHException("mock-only-secret-HPC_PASSWORD"))
    phases = ("gateway_connection", "tunnel_open", "hpc_connection")
    chain = FakeChain(monkeypatch, {label: {phase: failure} for label, phase, failure in zip(PIN_LABELS, phases, failures, strict=True)})
    with pytest.raises(transport.JumpChainUnavailable) as observed:
        transport.Session()
    assert isinstance(observed.value.attempts, tuple)
    assert observed.value.attempts == tuple(unavailable(name, phase, failure) for name, phase, failure in zip(("GPU2", "GPU1", "311linux"), phases, failures, strict=True))
    assert chain.labels == ["gateway", "gpu1", "linux311", "hpc"]
    assert "mock-only-secret" not in str(observed.value)
    assert "mock-only-secret" not in repr(observed.value.attempts)
    assert all(name in str(observed.value) for name in ("GPU2", "GPU1", "311linux"))
    chain.assert_failed_resources_closed()


@pytest.mark.parametrize("label,key_case", [
    ("gateway", "matching"), ("gpu1", "matching"), ("linux311", "matching"),
    ("hpc", "matching"), ("gateway", "wrong_digest"), ("hpc", "wrong_type"),
])
def test_pinned_helper_accepts_only_matching_key_and_closes_mismatch_before_auth(monkeypatch, label, key_case):
    key_bytes = b"mock-ed25519-public-key"
    monkeypatch.setitem(transport.EXPECTED_TRANSPORT_HOST_KEY_SHA256, label, hashlib.sha256(key_bytes).hexdigest())
    key = SimpleNamespace(
        get_name=lambda: "ssh-rsa" if key_case == "wrong_type" else "ssh-ed25519",
        asbytes=lambda: b"wrong-mock-key" if key_case == "wrong_digest" else key_bytes,
    )
    events = []

    class PolicyClient:
        def set_missing_host_key_policy(self, policy):
            self.policy = policy
            events.append("policy")

        def connect(self, host, **kwargs):
            events.append("key")
            assert self.policy.label == label
            assert not kwargs["look_for_keys"] and not kwargs["allow_agent"]
            self.policy.missing_host_key(self, host, key)
            events.append("authentication")

        def close(self):
            events.append("close")

    client = PolicyClient()
    monkeypatch.setattr(paramiko, "SSHClient", lambda: client)
    if key_case == "matching":
        assert transport.connect_pinned_client("mock-host", 22, "mock-user", "mock-only-secret", label=label) is client
        assert events == ["policy", "key", "authentication"]
    else:
        with pytest.raises(transport.TransportHostKeyMismatch, match="pinned SSH host key mismatch"):
            transport.connect_pinned_client("mock-host", 22, "mock-user", "mock-only-secret", label=label)
        assert events == ["policy", "key", "close"]


def test_selected_session_preserves_login_node_start_interactive_and_sftp_methods(monkeypatch):
    chain = FakeChain(monkeypatch)
    with transport.Session() as session:
        assert session.login("mock-login", timeout=11) == transport.Result("fake-out", "fake-err", 7)
        assert session.node("node004", "mock-node", timeout=12).returncode == 7
        expected_node = "sudo -n /usr/bin/ssh node004 'runuser -u zhengliang01 -- bash -lc mock-node'"
        assert session.hpc.commands == [("mock-login", 11), (expected_node, 12)]
        out, err = session.start_node("node005", "mock-start", timeout=13)
        assert out.read() == b"fake-out" and err.read() == b"fake-err"
        interactive = session.start_node_interactive("node006", "mock-interactive", timeout=14)
        assert len(interactive) == 3 and not interactive[0].closed
        assert all(streams[0].closed for streams in session.hpc.streams[:-1])
        assert session.sftp() is session.hpc.sftp_handle
        assert session.hpc.sftp_calls == 1
        assert chain.labels == ["gateway", "hpc"]
        with pytest.raises(transport.SafetyError, match="unapproved node"):
            session.node("node008", "never-executed")
        assert len(session.hpc.commands) == 4


@pytest.mark.parametrize("method", ["login", "sftp"])
def test_established_command_or_sftp_failure_propagates_without_retry_or_jump_replay(monkeypatch, method):
    chain = FakeChain(monkeypatch)
    failure = paramiko.SSHException("fake established connection lost")
    with transport.Session() as session:
        session.hpc.command_error = session.hpc.sftp_error = failure
        arguments = () if method == "sftp" else (("mock-command",) if method == "login" else ("node004", "mock-command"))
        with pytest.raises(paramiko.SSHException) as observed:
            getattr(session, method)(*arguments)
        assert observed.value is failure
        assert chain.labels == ["gateway", "hpc"]
        assert session.connection_attempts == [connected("GPU2")]
        assert len(session.hpc.commands) == (0 if method == "sftp" else 1)
        assert session.hpc.sftp_calls == (1 if method == "sftp" else 0)
    assert all(client.closed for client in chain.clients)
