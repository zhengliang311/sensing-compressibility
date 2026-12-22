"""Mocked baseline transport only: no SSH, submission or scientific execution."""

from __future__ import annotations

import importlib
from types import SimpleNamespace

import pytest

from scripts.revision import submit_stage2_pems_l1_transformer_baseline_seed_extension_20260930_via_gpu2 as baseline

# The submitter uses the existing top-level revision-module import convention.
pinned = importlib.import_module("dispatch_stage1_v10k_parallel_v3_via_gpu2")


class FakeTransport:
    def __init__(self, *, active=True):
        self.active = active
        self.keepalives = []
        self.channels = []
        self.tunnel = object()

    def is_active(self):
        return self.active

    def set_keepalive(self, seconds):
        self.keepalives.append(seconds)

    def open_channel(self, kind, destination, source):
        self.channels.append((kind, destination, source))
        return self.tunnel


class FakeStream:
    def __init__(self, payload=b""):
        self.payload = payload
        self.closed = False
        self.channel = SimpleNamespace(recv_exit_status=lambda: 0)

    def read(self):
        return self.payload

    def close(self):
        self.closed = True


class FakeClient:
    def __init__(self, *, active=True):
        self.transport = FakeTransport(active=active)
        self.closed = False
        self.commands = []
        self.stdin_streams = []
        self.command_error = None

    def get_transport(self):
        return self.transport

    def close(self):
        self.closed = True

    def exec_command(self, command, *, timeout):
        self.commands.append((command, timeout))
        if self.command_error is not None:
            raise self.command_error
        stdin = FakeStream()
        self.stdin_streams.append(stdin)
        return stdin, FakeStream(b"mock-response"), FakeStream()


def mocked_session_connections(monkeypatch, *, hpc_connect_error=None, hpc_active=True):
    gateway, hpc = FakeClient(), FakeClient(active=hpc_active)
    connections, secret_names = [], []

    def fake_secret(name):
        secret_names.append(name)
        return "fake-credential-" + name

    def fake_connect(host, port, user, password, *, label, sock=None):
        connections.append(dict(host=host, port=port, user=user, password=password, label=label, sock=sock))
        if label == "hpc" and hpc_connect_error is not None:
            raise hpc_connect_error
        return {"gateway": gateway, "hpc": hpc}[label]

    monkeypatch.setattr(pinned, "env_secret", fake_secret)
    monkeypatch.setattr(pinned, "connect_pinned_client", fake_connect)
    return gateway, hpc, connections, secret_names


def test_baseline_uses_existing_pinned_session_without_old_transport_alias():
    assert baseline.pinned_transport is pinned
    assert baseline.Session is pinned.Session


def test_one_gateway_and_hpc_connection_with_pinned_labels_tunnel_and_reuse(monkeypatch):
    gateway, hpc, connections, secrets = mocked_session_connections(monkeypatch)
    with baseline.Session() as session:
        assert session.login("mock-command-1", timeout=30).stdout == "mock-response"
        assert session.login("mock-command-2", timeout=40).returncode == 0
        assert len(connections) == 2
        assert not gateway.closed and not hpc.closed
    assert [row["label"] for row in connections] == ["gateway", "hpc"]
    for row, endpoint in zip(connections, (pinned.GATEWAY, pinned.HPC), strict=True):
        assert (row["host"], row["port"], row["user"]) == endpoint[:3]
        assert row["password"] == "fake-credential-" + endpoint[3]
    assert secrets == [pinned.GATEWAY[3], pinned.HPC[3]]
    assert connections[0]["sock"] is None
    assert connections[1]["sock"] is gateway.transport.tunnel
    assert gateway.transport.channels == [("direct-tcpip", pinned.HPC[:2], ("127.0.0.1", 0))]
    assert gateway.transport.keepalives == hpc.transport.keepalives == [30]
    assert hpc.commands == [("mock-command-1", 30), ("mock-command-2", 40)]
    assert all(stream.closed for stream in hpc.stdin_streams)
    assert gateway.closed and hpc.closed


def test_hpc_connect_failure_closes_gateway_and_does_not_reconnect(monkeypatch):
    failure = RuntimeError("mock HPC setup failure")
    gateway, _hpc, connections, _secrets = mocked_session_connections(monkeypatch, hpc_connect_error=failure)
    with pytest.raises(RuntimeError, match="mock HPC setup failure"):
        baseline.Session()
    assert gateway.closed
    assert [row["label"] for row in connections] == ["gateway", "hpc"]


def test_inactive_hpc_transport_closes_both_clients(monkeypatch):
    gateway, hpc, connections, _secrets = mocked_session_connections(monkeypatch, hpc_active=False)
    with pytest.raises(pinned.SafetyError, match="HPC transport is inactive"):
        baseline.Session()
    assert gateway.closed and hpc.closed
    assert len(connections) == 2


def test_command_transport_failure_propagates_without_reconnect(monkeypatch):
    gateway, hpc, connections, _secrets = mocked_session_connections(monkeypatch)
    failure = pinned.paramiko.SSHException("mock command transport failure")
    with baseline.Session() as session:
        hpc.command_error = failure
        with pytest.raises(pinned.paramiko.SSHException, match="mock command transport failure"):
            session.login("mock-command", timeout=30)
        assert len(connections) == 2
        assert hpc.commands == [("mock-command", 30)]
    assert gateway.closed and hpc.closed


@pytest.mark.parametrize("label", ["gateway", "hpc"])
def test_existing_pinned_helper_rejects_host_key_before_mock_authentication(monkeypatch, label):
    events = []

    class MockSSHClient:
        def __init__(self):
            self.policy = None
            self.closed = False

        def set_missing_host_key_policy(self, policy):
            self.policy = policy
            events.append("policy-installed")

        def connect(self, host, **kwargs):
            assert isinstance(self.policy, pinned.PinnedHostKeyPolicy)
            assert self.policy.label == label
            assert kwargs["look_for_keys"] is False and kwargs["allow_agent"] is False
            assert kwargs["password"] == "fake-credential"
            assert kwargs["timeout"] == kwargs["banner_timeout"] == kwargs["auth_timeout"] == 45
            events.append("host-key-negotiation")
            # Model Paramiko's host-key policy callback before its authentication phase.
            key = SimpleNamespace(get_name=lambda: "ssh-ed25519", asbytes=lambda: b"mock-mismatched-host-key")
            self.policy.missing_host_key(self, host, key)
            events.append("credential-authentication")

        def close(self):
            self.closed = True
            events.append("client-closed")

    client = MockSSHClient()
    monkeypatch.setattr(pinned.paramiko, "SSHClient", lambda: client)
    with pytest.raises(pinned.paramiko.SSHException, match="pinned SSH host key mismatch"):
        pinned.connect_pinned_client("mock-host", 22, "mock-user", "fake-credential", label=label, sock=object())
    assert events == ["policy-installed", "host-key-negotiation", "client-closed"]
    assert client.closed
