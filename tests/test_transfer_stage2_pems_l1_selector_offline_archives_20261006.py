"""Mocked software-only transfer contracts; no connections or real archive loads."""

from copy import deepcopy
import hashlib
import io
import json
from pathlib import Path
import shlex
from types import SimpleNamespace
from uuid import uuid4

import pytest

from scripts.revision import transfer_stage2_pems_l1_selector_offline_archives_20261006_via_gpu2 as entry


@pytest.fixture(scope="module")
def actual_metadata():
    plan = json.loads((entry.LOCAL_ROOT / entry.PLAN_REL).read_text(encoding="utf-8"))
    context = entry.download.load_local_preparation(plan)
    context["download_bindings"] = entry.load_local_download(context)
    return plan, context


@pytest.fixture
def toy_directory():
    path = Path(__file__).resolve().parents[1] / ".tmp" / ("selector_transfer_" + uuid4().hex)
    path.mkdir(parents=True)
    return path


def test_actual_small_copies_bind_successful_complete_closure(actual_metadata):
    plan, context = actual_metadata
    assert len(context["packages"]) == 31 and context["archive_total_bytes"] == 73242170
    assert set(context["download_bindings"]) == set(entry.DOWNLOAD_NAMES)
    assert context["target"]["glibc"] == "2.17"
    identity = entry.transfer_identity(context, plan)
    assert identity["hpc_runtime_installed"] is identity["runtime_verified"] is False
    assert identity["scientific_computation_performed"] is False
    assert entry.Session is entry.pinned_transport.Session


def test_exact_transfer_set_contains_no_cache_environment_or_project_data(actual_metadata):
    _plan, context = actual_metadata
    files = entry.expected_files(context)
    assert len(files) == 40
    assert len([item for item in files if item[1].startswith("archives/")]) == 31
    assert all(item[1] in (*entry.download.SOURCE_NAMES, *entry.DOWNLOAD_NAMES, entry.BOOTSTRAP_NAME)
               or item[1].startswith("archives/") for item in files)
    assert not any("download-prefix" in item[1] or "root/pkgs" in item[1] for item in files)


def test_remote_closures_compile_and_reuse_original_pinned_helper():
    compile(entry.remote_source(), "<gpu2-transfer>", "exec")
    compile(entry.remote_source(True), "<hpc-transfer>", "exec")
    compile(entry.helper_source(), "<download-readers>", "exec")
    source = entry.transport_source()
    compile(source, "<pinned-transfer>", "exec")
    assert "AutoAddPolicy" not in source and "PinnedHostKeyPolicy(label)" in source
    assert "GPU2_PASSWORD" not in source


def test_cloned_pinned_helper_rejects_host_key_before_authentication(monkeypatch):
    events = []
    class Client:
        def set_missing_host_key_policy(self, policy): self.policy = policy
        def connect(self, _host, **_kwargs):
            self.policy.missing_host_key(self, "mock-hpc", SimpleNamespace(
                get_name=lambda: "ssh-ed25519", asbytes=lambda: b"not-the-pinned-key"))
            events.append("authenticated")
        def close(self): events.append("closed")
    monkeypatch.setattr(entry.pinned_transport.paramiko, "SSHClient", Client)
    namespace = {}
    exec(compile(entry.transport_source(), "<mock-pinned-transfer>", "exec"), namespace)
    with pytest.raises(entry.pinned_transport.paramiko.SSHException, match="pinned SSH host key mismatch"):
        namespace["connect_pinned_client"]("mock", 22, "fake-user", "fake-password", label="hpc")
    assert events == ["closed"]


def test_gateway_password_uses_stdin_not_command():
    sent = []
    channel = SimpleNamespace(recv_exit_status=lambda: 0)
    class Input:
        def write(self, body): sent.append(body)
        def flush(self): pass
        def close(self): pass
    class Output(io.BytesIO): pass
    Output.channel = channel
    def execute(command, timeout):
        assert "fake-secret" not in command and timeout == 1500
        return Input(), Output(b'{"state":"mock"}\n'), Output(b"")
    reply = entry.gateway_call(SimpleNamespace(gateway=SimpleNamespace(exec_command=execute)),
                               "python3 -B -c fixed-code", 1500, password="fake-secret")
    assert reply.returncode == 0 and json.loads(sent[0]) == {"HPC_PASSWORD": "fake-secret"}


def mocked_main(monkeypatch, toy_directory, actual_metadata, *, target_state="READ_ONLY_TRANSFER_READY", loss=False):
    plan, context = deepcopy(actual_metadata)
    calls = []
    (toy_directory / "logs").mkdir()
    monkeypatch.setattr(entry, "LOCAL_ROOT", toy_directory)
    monkeypatch.setattr(Path, "read_text", lambda *_args, **_kwargs: json.dumps(plan))
    monkeypatch.setattr(entry.download, "load_local_preparation", lambda _plan: deepcopy(context))
    monkeypatch.setattr(entry, "load_local_download", lambda _context: context["download_bindings"])
    class Session:
        def __enter__(self): calls.append("session"); return self
        def __exit__(self, *_args): calls.append("closed")
        def login(self, command):
            calls.append("hpc_observe")
            assert "/home/zhengliang01/" in command and "fake-secret" not in command
            return entry.pinned_transport.Result(json.dumps(dict(state=target_state,
                write_performed=False, scientific_computation_performed=False, runtime_verified=False,
                automatic_retry_forbidden=True)), "", 0)
    def gateway(_session, command, timeout, password=None):
        request = json.loads(shlex.split(command)[4])
        calls.append(("gpu", request["execute"], timeout, password))
        assert "fake-secret" not in command
        if request["execute"]:
            if loss: raise EOFError("mock transport loss after dispatch")
            return entry.pinned_transport.Result(json.dumps(dict(state="HPC_FROZEN_ARCHIVES_READY",
                hpc_runtime_installed=False, runtime_verified=False, scientific_computation_performed=False)), "", 0)
        return entry.pinned_transport.Result(json.dumps(dict(download_bindings=context["download_bindings"],
            paramiko_version="2.12.0", state="GPU2_TRANSFER_SOURCE_READY")), "", 0)
    monkeypatch.setattr(entry, "Session", Session)
    monkeypatch.setattr(entry, "gateway_call", gateway)
    monkeypatch.setattr(entry.pinned_transport, "env_secret", lambda _name: "fake-secret")
    return calls


def test_default_only_reconciles_and_never_creates_dispatch(monkeypatch, toy_directory, actual_metadata, capsys):
    calls = mocked_main(monkeypatch, toy_directory, actual_metadata)
    monkeypatch.setattr(entry.download, "exclusive_json", lambda *_args: pytest.fail("default wrote"))
    monkeypatch.setattr(entry.pinned_transport, "env_secret", lambda *_args: pytest.fail("default forwarded credential"))
    assert entry.main([]) == 0
    assert [item for item in calls if isinstance(item, tuple)] == [("gpu", False, 60, None)]
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


@pytest.mark.parametrize("loss", [False, True])
def test_single_dispatch_and_unknown_preserve_local_evidence(monkeypatch, toy_directory, actual_metadata, capsys, loss):
    calls = mocked_main(monkeypatch, toy_directory, actual_metadata, loss=loss)
    assert entry.main(["--transfer"]) == (2 if loss else 0)
    report = json.loads(capsys.readouterr().out)
    assert report["state"] == ("UNKNOWN_TRANSFER_OUTCOME" if loss else "HPC_FROZEN_ARCHIVES_READY")
    assert (toy_directory / entry.LOCAL_INTENT_REL).is_file()
    assert (toy_directory / entry.LOCAL_RECEIPT_REL).is_file()
    assert sum(isinstance(item, tuple) and item[1] is True for item in calls) == 1
    assert next(item for item in calls if isinstance(item, tuple) and item[1]) == ("gpu", True, 1500, "fake-secret")
    assert "fake-secret" not in json.dumps(report)
    assert entry.main(["--transfer"]) == 2
    assert sum(isinstance(item, tuple) and item[1] is True for item in calls) == 1


@pytest.mark.parametrize("state", ["UNKNOWN_TRANSFER_OUTCOME", "GPU2_TO_HPC_TRANSFER_FAILED", "HPC_FROZEN_ARCHIVES_READY"])
def test_occupied_or_terminal_target_is_never_replayed(monkeypatch, toy_directory, actual_metadata, capsys, state):
    calls = mocked_main(monkeypatch, toy_directory, actual_metadata, target_state=state)
    assert entry.main(["--transfer"]) == 2
    assert not any(isinstance(item, tuple) and item[1] for item in calls)
    assert not (toy_directory / entry.LOCAL_INTENT_REL).exists()
    assert json.loads(capsys.readouterr().out)["state"] == state


@pytest.mark.parametrize("changed", [False, True])
def test_server_to_server_sftp_is_exclusive_and_source_change_stops_finish(
        monkeypatch, toy_directory, actual_metadata, changed):
    plan, context = deepcopy(actual_metadata)
    context["tool_root"] = str(toy_directory)
    body = b"tiny mocked software archive"
    (toy_directory / "toy.conda").write_bytes(body)
    expected = "0" * 64 if changed else hashlib.sha256(body).hexdigest()
    monkeypatch.setattr(entry, "expected_files", lambda _context: [("toy.conda", "archives/toy.conda", len(body), expected)])
    events, written = [], []
    class Output(io.BytesIO):
        def __exit__(self, *_args): written.append(self.getvalue()); self.close()
    class SFTP:
        def get_channel(self): return SimpleNamespace(settimeout=lambda seconds: events.append(("timeout", seconds)))
        def open(self, path, mode):
            assert path == plan["hpc"]["tool_root"] + "/archives/toy.conda" and mode == "wx"
            events.append("exclusive_sftp"); return Output()
        def close(self): events.append("sftp_closed")
    client = SimpleNamespace(get_transport=lambda: SimpleNamespace(set_keepalive=lambda _value: None),
        open_sftp=lambda: SFTP(), close=lambda: events.append("client_closed"))
    def connect(*args, **kwargs):
        assert args == (*entry.pinned_transport.HPC[:3], "fake-secret") and kwargs == {"label": "hpc"}
        events.append("pinned_hpc_connected"); return client
    monkeypatch.setenv("HPC_PASSWORD", "fake-secret")
    monkeypatch.setattr(entry.pinned_transport, "connect_pinned_client", connect)
    monkeypatch.setattr(entry, "hpc_command", lambda _source, request, _helpers, _pure: request["action"])
    def hpc_step(_client, command):
        events.append(command)
        return dict(state="HPC_FROZEN_ARCHIVES_READY" if command == "finish" else "mock")
    monkeypatch.setattr(entry, "run_hpc", hpc_step)
    result = entry.execute_transfer(dict(plan=plan), context, "mock-source", "mock-helpers", "mock-pure")
    assert result["state"] == ("GPU2_TO_HPC_TRANSFER_FAILED" if changed else "HPC_FROZEN_ARCHIVES_READY")
    assert ("finish" in events) is not changed and ("failure" in events) is changed
    assert written == [body] and events[-1] == "client_closed"
    assert "HPC_PASSWORD" not in entry.os.environ


@pytest.mark.parametrize("corrupt", [False, True])
def test_hpc_verification_publishes_offline_input_then_receipt_then_inventory(
        monkeypatch, toy_directory, actual_metadata, corrupt):
    plan, original = deepcopy(actual_metadata)
    context = deepcopy(original)
    context["packages"] = [deepcopy(item) for item in original["packages"] if item["name"] in ("python", "python_abi", "numpy")]
    for item in context["packages"]:
        body = ("toy_" + item["name"]).encode()
        item.update(depends=[], constrains=[], archive_size=len(body), sha256=hashlib.sha256(body).hexdigest())
    body = b"{}"
    binding = dict(size=len(body), sha256=hashlib.sha256(body).hexdigest())
    context["source_bindings"] = {"closure.json": binding}
    context["download_bindings"] = {"archive_inventory.json": binding}
    plan["hpc"]["tool_root"] = str(toy_directory)
    bootstrap = b"mock bootstrap archive"
    monkeypatch.setattr(entry, "BOOTSTRAP_BYTES", len(bootstrap))
    monkeypatch.setattr(entry, "prepared", SimpleNamespace(MICROMAMBA_SHA256=hashlib.sha256(bootstrap).hexdigest()))
    monkeypatch.setattr(entry, "hpc_identity", lambda: None)
    for _source, relative, _size, _digest in entry.expected_files(context):
        path = toy_directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        data = bootstrap if relative == entry.BOOTSTRAP_NAME else body if relative.endswith(".json") else ("toy_" + next(
            item["name"] for item in context["packages"] if item["filename"] == path.name)).encode()
        path.write_bytes(b"x" * len(data) if corrupt and relative.startswith("archives/") else data)
    entry.download.exclusive_json(toy_directory / "transfer_intent.json", dict(
        entry.transfer_identity(context, plan), state="TRANSFER_STARTED", software_transferred=False))
    events = []
    original_writer = entry.download.exclusive_json
    def publish(path, payload):
        assert (toy_directory / "local_explicit.txt").is_file()
        events.append(path.name); original_writer(path, payload)
    monkeypatch.setattr(entry.download, "exclusive_json", publish)
    request = dict(plan=plan, context=context)
    if corrupt:
        with pytest.raises(ValueError, match="transferred SHA256 differs"):
            entry.hpc_finish(request)
        assert not events and not (toy_directory / "transfer_inventory.json").exists()
    else:
        result = entry.hpc_finish(request)
        assert result["state"] == "HPC_FROZEN_ARCHIVES_READY"
        assert events == ["transfer_receipt.json", "transfer_inventory.json"]
        explicit = (toy_directory / "local_explicit.txt").read_text()
        assert explicit.startswith("@EXPLICIT\nfile:///") and "https://" not in explicit
        inventory = json.loads((toy_directory / "transfer_inventory.json").read_text())
        entry.verify_transfer_inventory(inventory, context, plan)
        assert inventory["runtime_verified"] is inventory["hpc_runtime_installed"] is False

