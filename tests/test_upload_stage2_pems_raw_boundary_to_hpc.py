from __future__ import annotations

import base64
import hashlib
import importlib.util
import os
import subprocess
import sys
import types
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/revision/upload_stage2_pems_raw_boundary_to_hpc.py"
BOOTSTRAP_SCRIPT = ROOT / "scripts/revision/bootstrap_stage2_pems_raw_boundary_upload.py"
BOOTSTRAP_MEMORY_LOADER = (
    "import base64,hashlib,sys;"
    "p=base64.b64decode(sys.argv[1],validate=True);e=sys.argv[2];"
    "h=hashlib.sha256(p).hexdigest();"
    "(_ for _ in ()).throw(RuntimeError('bootstrap fingerprint differs')) if h!=e else None;"
    "f=sys.argv[3];sys.argv=[f,*sys.argv[4:]];"
    "g={'__name__':'__main__','__file__':f,"
    "'__stage2_upload_bootstrap_payload_sha256__':h};"
    "exec(compile(p,f,'exec',dont_inherit=True),g)"
)
SPEC = importlib.util.spec_from_file_location("stage2_raw_uploader", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
uploader = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = uploader
SPEC.loader.exec_module(uploader)
BOOTSTRAP_SPEC = importlib.util.spec_from_file_location(
    "stage2_raw_uploader_bootstrap_test", BOOTSTRAP_SCRIPT
)
assert BOOTSTRAP_SPEC is not None and BOOTSTRAP_SPEC.loader is not None
bootstrap = importlib.util.module_from_spec(BOOTSTRAP_SPEC)
BOOTSTRAP_SPEC.loader.exec_module(bootstrap)


@pytest.fixture(autouse=True)
def isolate_transport_modules_for_merged_suite():
    saved = {
        name: module
        for name, module in tuple(sys.modules.items())
        if uploader._is_transport_module(name)
    }
    for name in saved:
        sys.modules.pop(name, None)
    try:
        yield
    finally:
        for name in tuple(sys.modules):
            if uploader._is_transport_module(name):
                sys.modules.pop(name, None)
        sys.modules.update(saved)


@pytest.fixture
def case_dir(request) -> Path:
    path = (
        ROOT / "output" / ("test_stage2_raw_uploader_" + request.node.name + "_" + uuid.uuid4().hex)
    )
    path.mkdir(parents=True, exist_ok=False)
    return path


def file_identity(path: Path, relative: str = "data/pems/a.gz"):
    payload = path.read_bytes()
    observed = os.lstat(path)
    return uploader.FileIdentity(
        relative,
        path,
        len(payload),
        hashlib.sha256(payload).hexdigest(),
        observed.st_dev,
        observed.st_ino,
    )


def minimal_plan(tmp_path: Path, count: int = 1):
    result = []
    for index in range(count):
        path = tmp_path / f"source_{index}.bin"
        path.write_bytes(f"payload-{index}".encode())
        result.append(file_identity(path, f"data/pems/source_{index}.bin"))
    return uploader.UploadPlan(
        tuple(result), uploader.SOURCE_INVENTORY_SHA256, uploader.MATERIALIZER_SHA256
    )


def install_fake_verified_paramiko(monkeypatch):
    fake = types.ModuleType("paramiko")
    fake.__version__ = uploader.PARAMIKO_VERSION

    def load():
        sys.modules["paramiko"] = fake
        return fake

    monkeypatch.setattr(uploader, "_load_verified_paramiko", load)
    return fake


def install_secure_bootstrap_marker(monkeypatch, uploader_sha256: str) -> None:
    monkeypatch.setitem(
        uploader.__dict__,
        "__stage2_secure_upload_bootstrap__",
        {
            "schema": uploader.SECURE_BOOTSTRAP_SCHEMA,
            "bootstrap_sha256": "a" * 64,
            "uploader_sha256": uploader_sha256,
            "controller_python_sha256": uploader.CONTROLLER_PYTHON_SHA256,
            "runtime_contract_sha256": uploader.RUNTIME_CONTRACT_SHA256,
        },
    )
    monkeypatch.setattr(
        uploader,
        "require_formal_runtime_contract",
        lambda: {"formal_upload_approved": True},
    )
    monkeypatch.setattr(
        uploader,
        "verify_remote_runtime_contract",
        lambda _session, _contract: None,
    )


def test_rejects_traversal_and_noncanonical_paths():
    for value in ("../x", "/x", "data//x", "data/./x", "data\\x", ""):
        with pytest.raises(uploader.UploadError):
            uploader.safe_relative_path(value)


def test_runtime_contract_is_pinned_and_formal_upload_is_disabled():
    contract = uploader.load_runtime_contract()
    assert contract["formal_upload_approved"] is False
    assert contract["remote_helper_runtime"]["python_executable_sha256"] is None
    assert contract["internal_node_ssh"]["known_hosts_sha256"] is None
    with pytest.raises(uploader.UploadError, match="not approved"):
        uploader.require_formal_runtime_contract()


def test_stable_read_rejects_windows_reparse_files(case_dir: Path, monkeypatch):
    target = case_dir / "reparse-shaped.bin"
    target.write_bytes(b"reviewed bytes")
    monkeypatch.setattr(uploader, "_is_reparse_path", lambda *_args: True)
    with pytest.raises(uploader.UploadError, match="not a real regular file"):
        uploader._read_stable(target)


def test_materializer_hash_is_checked_before_import(case_dir: Path, monkeypatch):
    target = case_dir / uploader.MATERIALIZER_REL
    target.parent.mkdir(parents=True)
    target.write_text("raise RuntimeError('must never execute')\n", encoding="utf-8")
    imported = []
    monkeypatch.setattr(uploader, "_import_reviewed_bytes", lambda *_args: imported.append(True))
    with pytest.raises(uploader.UploadError):
        uploader.load_reviewed_materializer(case_dir)
    assert imported == []


def test_default_plan_never_loads_transport(monkeypatch, case_dir: Path):
    plan = minimal_plan(case_dir)
    events: list[str] = []
    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(
        uploader,
        "load_reviewed_session",
        lambda: (_ for _ in ()).throw(AssertionError("transport imported in default mode")),
    )
    assert uploader.run([], emit=events.append) == 0
    assert len(events) == 1
    assert '"connection_opened": false' in events[0]
    assert '"upload_performed": false' in events[0]


def test_pinned_helper_is_checked_before_dispatcher_import(case_dir: Path, monkeypatch):
    dispatcher = case_dir / uploader.DISPATCHER_REL
    helper = case_dir / uploader.TRANSPORT_HELPER_REL
    dispatcher.parent.mkdir(parents=True)
    helper.parent.mkdir(parents=True, exist_ok=True)
    dispatcher.write_text("class Session: pass\n", encoding="utf-8")
    helper.write_text("tampered helper\n", encoding="utf-8")
    monkeypatch.setattr(
        uploader,
        "DISPATCHER_SHA256",
        hashlib.sha256(dispatcher.read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(uploader, "TRANSPORT_HELPER_SHA256", "f" * 64)
    imported: list[bool] = []
    monkeypatch.setattr(
        uploader,
        "_import_reviewed_bytes",
        lambda *_args: imported.append(True),
    )
    with pytest.raises(uploader.UploadError):
        uploader.load_reviewed_session(case_dir)
    assert imported == []


def test_reviewed_helper_disk_module_is_not_executed(case_dir: Path, monkeypatch):
    dispatcher = case_dir / uploader.DISPATCHER_REL
    helper = case_dir / uploader.TRANSPORT_HELPER_REL
    marker = case_dir / "executed.txt"
    dispatcher.parent.mkdir(parents=True)
    helper.parent.mkdir(parents=True, exist_ok=True)
    dispatcher_payload = (
        b"import paramiko\n"
        b"from deploy_stage2_masked_st_transformer_unified_to_hpc import env_secret\n"
        b"class Session: pass\n"
    )
    helper_payload = f"from pathlib import Path\nPath({str(marker)!r}).write_text('bad')\n".encode()
    dispatcher.write_bytes(dispatcher_payload)
    helper.write_bytes(helper_payload)
    monkeypatch.setattr(
        uploader, "DISPATCHER_SHA256", hashlib.sha256(dispatcher_payload).hexdigest()
    )
    monkeypatch.setattr(
        uploader, "TRANSPORT_HELPER_SHA256", hashlib.sha256(helper_payload).hexdigest()
    )
    install_fake_verified_paramiko(monkeypatch)
    try:
        assert uploader.load_reviewed_session(case_dir).__name__ == "Session"
        assert not marker.exists()
    finally:
        sys.modules.pop("paramiko", None)


def test_dispatcher_import_cannot_execute_repository_stdlib_shadow(case_dir: Path, monkeypatch):
    revision = case_dir / "scripts/revision"
    dispatcher = revision / Path(uploader.DISPATCHER_REL).name
    helper = revision / Path(uploader.TRANSPORT_HELPER_REL).name
    shadow = revision / "csv.py"
    marker = case_dir / "csv-shadow-executed.txt"
    revision.mkdir(parents=True)
    dispatcher_payload = (
        b"import csv\n"
        b"import paramiko\n"
        b"from deploy_stage2_masked_st_transformer_unified_to_hpc import env_secret\n"
        b"class Session: CSV_ORIGIN = csv.__file__\n"
    )
    helper_payload = b"def env_secret(name): raise AssertionError(name)\n"
    dispatcher.write_bytes(dispatcher_payload)
    helper.write_bytes(helper_payload)
    shadow.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('bad')\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        uploader, "DISPATCHER_SHA256", hashlib.sha256(dispatcher_payload).hexdigest()
    )
    monkeypatch.setattr(
        uploader,
        "TRANSPORT_HELPER_SHA256",
        hashlib.sha256(helper_payload).hexdigest(),
    )
    install_fake_verified_paramiko(monkeypatch)
    previous_csv = sys.modules.pop("csv", None)
    try:
        session = uploader.load_reviewed_session(case_dir)
        assert Path(session.CSV_ORIGIN).resolve() != shadow.resolve()
        assert str(revision) not in sys.path
        assert not marker.exists()
    finally:
        sys.modules.pop("paramiko", None)
        sys.modules.pop("csv", None)
        if previous_csv is not None:
            sys.modules["csv"] = previous_csv


def test_preloaded_paramiko_is_rejected_before_controller_audit(monkeypatch):
    fake = types.ModuleType("paramiko")
    fake.__version__ = uploader.PARAMIKO_VERSION
    fake.SSHClient = type("SSHClient", (), {})
    fake.MissingHostKeyPolicy = type("MissingHostKeyPolicy", (), {})
    fake.PKey = type("PKey", (), {})
    monkeypatch.setitem(sys.modules, "paramiko", fake)
    audited: list[bool] = []
    monkeypatch.setattr(
        uploader,
        "_seal_transport_closure",
        lambda **_kwargs: audited.append(True),
    )
    with pytest.raises(uploader.UploadError, match="preloaded"):
        uploader.verify_controller_environment()
    assert audited == []


def test_preloaded_dependency_is_rejected_before_dispatcher_read(monkeypatch):
    monkeypatch.setitem(sys.modules, "cryptography.hazmat.fake", types.ModuleType("fake"))
    touched: list[bool] = []
    monkeypatch.setattr(
        uploader,
        "_confined_local_path",
        lambda *_args: touched.append(True),
    )
    with pytest.raises(uploader.UploadError, match="preloaded"):
        uploader.load_reviewed_session()
    assert touched == []


def test_real_controller_rejects_sys_modules_paramiko_pollution():
    code = f"""
import importlib.util, sys, types
path = {str(SCRIPT)!r}
spec = importlib.util.spec_from_file_location('isolated_stage2_uploader', path)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
fake = types.ModuleType('paramiko')
fake.__version__ = '4.0.0'
fake.SSHClient = type('SSHClient', (), {{}})
fake.MissingHostKeyPolicy = type('MissingHostKeyPolicy', (), {{}})
fake.PKey = type('PKey', (), {{}})
sys.modules['paramiko'] = fake
for function in (module.verify_controller_environment, module.load_reviewed_session):
    try:
        function()
    except module.UploadError as error:
        assert 'preloaded' in str(error)
    else:
        raise AssertionError('pollution was accepted')
"""
    result = subprocess.run(
        [str(uploader.CONTROLLER_PYTHON), "-I", "-B", "-c", code],
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr


def test_controller_binary_tamper_is_rejected_before_paramiko(case_dir: Path, monkeypatch):
    controller = case_dir / "python.exe"
    controller.write_bytes(b"not the reviewed controller")
    monkeypatch.setattr(uploader, "CONTROLLER_PYTHON", controller)
    monkeypatch.setattr(uploader.sys, "executable", str(controller))
    monkeypatch.setattr(uploader, "CONTROLLER_PYTHON_BYTES", controller.stat().st_size)
    monkeypatch.setattr(uploader, "CONTROLLER_PYTHON_SHA256", "0" * 64)
    with pytest.raises(uploader.UploadError, match="unexpected SHA-256"):
        uploader.verify_controller_environment()


def test_git_check_uses_fixed_binary_and_minimal_credential_free_environment(
    case_dir: Path, monkeypatch
):
    shadow_git = case_dir / "git.exe"
    shadow_git.write_bytes(b"unreviewed")
    monkeypatch.setenv("PATH", str(case_dir))
    monkeypatch.setenv("GPU2_PASSWORD", "must-not-cross")
    monkeypatch.setenv("HPC_PASSWORD", "must-not-cross")
    monkeypatch.setenv("UNRELATED_SECRET_TOKEN", "must-not-cross")
    monkeypatch.setattr(uploader, "_open_windows_seal_handle", lambda *_a, **_k: 7)
    closed: list[int] = []
    monkeypatch.setattr(
        uploader, "_close_windows_seal_handle", lambda handle: closed.append(handle)
    )
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return SimpleNamespace(returncode=0, stdout=str(ROOT))

    monkeypatch.setattr(uploader.subprocess, "run", fake_run)
    uploader.verify_execution_context()
    assert len(calls) == 1
    command, kwargs = calls[0]
    assert command == [
        str(uploader.GIT_EXECUTABLE),
        "rev-parse",
        "--show-toplevel",
    ]
    assert command[0] != str(shadow_git)
    assert set(kwargs["env"]) <= {"SYSTEMROOT", "WINDIR", "LANG", "LC_ALL"}
    assert kwargs["env"]["LANG"] == "C"
    assert kwargs["env"]["LC_ALL"] == "C"
    assert "PATH" not in kwargs["env"]
    assert not any("PASSWORD" in key or "SECRET" in key for key in kwargs["env"])
    assert kwargs["shell"] is False
    assert kwargs["close_fds"] is True
    assert closed == [7]


def test_direct_mutating_entry_requires_byte_sealed_bootstrap(case_dir: Path, monkeypatch):
    events: list[str] = []
    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: minimal_plan(case_dir))
    monkeypatch.setattr(
        uploader,
        "verify_controller_environment",
        lambda: (_ for _ in ()).throw(AssertionError("must not reach transport")),
    )
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "f" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 2
    assert "stage2_pems_raw_upload_blocked" in events[-1]


def test_formal_runtime_contract_blocks_before_transport(case_dir: Path, monkeypatch):
    events: list[str] = []
    touched: list[str] = []
    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: minimal_plan(case_dir))
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "f" * 64)
    monkeypatch.setattr(
        uploader,
        "verify_controller_environment",
        lambda: touched.append("transport"),
    )
    monkeypatch.setitem(
        uploader.__dict__,
        "__stage2_secure_upload_bootstrap__",
        {
            "schema": uploader.SECURE_BOOTSTRAP_SCHEMA,
            "bootstrap_sha256": "a" * 64,
            "uploader_sha256": "f" * 64,
            "controller_python_sha256": uploader.CONTROLLER_PYTHON_SHA256,
            "runtime_contract_sha256": uploader.RUNTIME_CONTRACT_SHA256,
        },
    )
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "f" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 2
    assert touched == []
    assert "stage2_pems_raw_upload_blocked" in events[-1]


def test_anchored_remote_protocol_has_no_sftp_path_write():
    helper = uploader.REMOTE_ANCHORED_HELPER
    assert "O_DIRECTORY | os.O_NOFOLLOW" in helper
    assert "dir_fd=current" in helper
    assert "os.O_EXCL | os.O_NOFOLLOW" in helper
    assert "src_dir_fd=staging_parent" in helper
    assert "dst_dir_fd=target_parent" in helper
    assert "sftp" not in helper.lower()
    assert "sftp" not in uploader.stream_anchored_put.__code__.co_names


def test_remote_helper_uses_clean_isolated_runtime():
    command = uploader.shlex.split(uploader._remote_python("pass", "argument"))
    assert command[:6] == [
        "/usr/bin/env",
        "-i",
        "PATH=/usr/bin:/bin",
        "LC_ALL=C",
        "LANG=C",
        uploader.REMOTE_PYTHON,
    ]
    assert command[6:10] == ["-I", "-B", "-S", "-c"]
    assert command[-1] == "argument"


def test_internal_node_command_has_closed_ssh_configuration(monkeypatch):
    contract = uploader.json.loads(uploader.json.dumps(uploader.load_runtime_contract()))
    internal = contract["internal_node_ssh"]
    internal["fingerprint_sha256"] = "SHA256:" + "A" * 43
    internal["known_hosts_bytes"] = 123
    internal["known_hosts_sha256"] = "a" * 64
    monkeypatch.setattr(uploader, "_ACTIVE_RUNTIME_CONTRACT", contract)
    command = uploader._pinned_internal_node_command(uploader.VERIFY_NODE, "true")
    assert "/usr/bin/sudo -n /usr/bin/env -i" in command
    assert "/usr/bin/ssh -F /dev/null" in command
    assert "StrictHostKeyChecking=yes" in command
    assert "UserKnownHostsFile=/root/.ssh/known_hosts" in command
    assert "GlobalKnownHostsFile=/dev/null" in command
    assert "/usr/sbin/runuser -u zhengliang01" in command
    assert "/bin/bash --noprofile --norc" in command


def test_remote_runtime_is_checked_with_system_tools_before_python():
    contract = uploader.json.loads(uploader.json.dumps(uploader.load_runtime_contract()))
    remote = contract["remote_helper_runtime"]
    remote["python_executable_bytes"] = 101
    remote["python_executable_sha256"] = "1" * 64
    remote["runtime_manifest_bytes"] = 202
    remote["runtime_manifest_sha256"] = "2" * 64
    internal = contract["internal_node_ssh"]
    internal["known_hosts_bytes"] = 303
    internal["known_hosts_sha256"] = "3" * 64
    outputs = [
        SimpleNamespace(
            returncode=0,
            stdout=(
                f"{'1' * 64}  {remote['python_executable']}\n101\n"
                f"{'2' * 64}  {remote['runtime_manifest_path']}\n202\n"
            ),
        ),
        SimpleNamespace(
            returncode=0,
            stdout=f"{'3' * 64}  {internal['known_hosts_path']}\n303\n",
        ),
    ]
    commands: list[str] = []

    class Session:
        def login(self, command, timeout):
            assert timeout == 600
            commands.append(command)
            return outputs.pop(0)

    uploader.verify_remote_runtime_contract(Session(), contract)
    assert len(commands) == 2
    assert "/usr/bin/sha256sum" in commands[0]
    assert "/usr/bin/stat" in commands[0]
    assert "<stage2-upload>" not in commands[0]
    assert " -I -B -S " not in commands[0]
    assert commands[1].startswith("/usr/bin/sudo -n /usr/bin/env -i")


def test_existing_symlink_or_nonregular_is_a_conflict_before_transfer(case_dir: Path, monkeypatch):
    expected = minimal_plan(case_dir).files[0]
    latch = uploader.MutationLatch()
    monkeypatch.setattr(uploader, "inspect_remote", lambda *_args, **_kwargs: ("conflict", None))
    monkeypatch.setattr(
        uploader,
        "stream_anchored_put",
        lambda *_args: (_ for _ in ()).throw(AssertionError("must not transfer")),
    )
    with pytest.raises(uploader.UploadError, match="conflicts"):
        uploader.upload_one(object(), expected, latch)
    assert not latch.possible_remote_mutation


def test_existing_regular_skips_only_exact_shared_inode(case_dir: Path, monkeypatch):
    expected = minimal_plan(case_dir).files[0]
    identity = uploader.RemoteIdentity(expected.byte_count, expected.sha256, 7, 11)
    calls: list[str | None] = []

    def inspect(_session, observed, *, node=None):
        assert observed is expected
        calls.append(node)
        return "exact", identity

    monkeypatch.setattr(uploader, "inspect_remote", inspect)
    latch = uploader.MutationLatch()
    assert uploader.upload_one(object(), expected, latch) == "skipped_exact"
    assert calls == [None, uploader.VERIFY_NODE]
    assert not latch.possible_remote_mutation


def test_existing_regular_with_hash_mismatch_is_not_skipped(case_dir: Path, monkeypatch):
    expected = minimal_plan(case_dir).files[0]
    mismatch = uploader.RemoteIdentity(expected.byte_count, "0" * 64, 7, 11)
    monkeypatch.setattr(
        uploader,
        "inspect_remote",
        lambda *_args, **_kwargs: ("mismatch", mismatch),
    )
    latch = uploader.MutationLatch()
    with pytest.raises(uploader.UploadError, match="conflicts"):
        uploader.upload_one(object(), expected, latch)
    assert not latch.possible_remote_mutation


class FakeChannel:
    def __init__(self, returncode: int):
        self.returncode = returncode

    def recv_exit_status(self):
        return self.returncode


class FakeStdout:
    def __init__(self, first: str, remainder: str = "", returncode: int = 0):
        self.first = first
        self.remainder = remainder
        self.channel = FakeChannel(returncode)

    def readline(self):
        return self.first

    def read(self):
        return self.remainder


class FakeStderr:
    def read(self):
        return ""


class FailingStdin:
    def __init__(self):
        self.writes = 0
        self.closed = 0

    def write(self, _payload):
        self.writes += 1
        raise OSError("simulated partial write")

    def flush(self):
        raise AssertionError("flush must not follow a failed write")

    def close(self):
        self.closed += 1


def test_partial_transfer_is_preserved_and_never_retried(case_dir: Path):
    path = case_dir / "large.bin"
    path.write_bytes(b"x" * 1024)
    expected = file_identity(path)
    stdin = FailingStdin()

    class HPC:
        calls = 0

        def exec_command(self, command, timeout):
            assert "put" in command
            assert timeout == 7200
            self.calls += 1
            return stdin, FakeStdout('{"state":"ready"}\n'), FakeStderr()

    hpc = HPC()
    session = SimpleNamespace(hpc=hpc)
    with pytest.raises(uploader.RemotePartialError):
        uploader.stream_anchored_put(session, expected, "a" * 32)
    assert hpc.calls == 1
    assert stdin.writes == 1
    assert stdin.closed == 1


def test_transport_seal_close_attempts_every_handle_and_preserves_first_error(monkeypatch):
    attempted: list[int] = []

    def close(handle: int) -> None:
        attempted.append(handle)
        if handle == 3:
            raise OSError("first close failure")
        if handle == 1:
            raise RuntimeError("later close failure")

    monkeypatch.setattr(uploader, "_close_windows_seal_handle", close)
    seal = uploader.TransportClosureSeal([1, 2, 3], frozenset(), frozenset())
    with pytest.raises(OSError, match="first close failure"):
        seal.close()
    assert attempted == [3, 2, 1]
    assert seal.handles == []


def test_session_close_attempts_hpc_and_gateway_after_first_failure():
    calls: list[str] = []

    class Client:
        def __init__(self, name: str, fail: bool = False):
            self.name = name
            self.fail = fail

        def close(self):
            calls.append(self.name)
            if self.fail:
                raise OSError(self.name)

    session = SimpleNamespace(hpc=Client("hpc", True), gateway=Client("gateway"))
    with pytest.raises(OSError, match="hpc"):
        uploader._close_session_best_effort(session, (None, None, None))
    assert calls == ["hpc", "gateway"]


def test_default_emitter_flush_failure_is_observable(monkeypatch):
    class Stream:
        def write(self, _value):
            return 1

        def flush(self):
            raise BrokenPipeError("flush failed")

    monkeypatch.setattr(uploader.sys, "stdout", Stream())
    with pytest.raises(BrokenPipeError, match="flush failed"):
        uploader._emit_stdout_line("completion")


def test_hard_link_race_stops_after_one_transfer(case_dir: Path, monkeypatch):
    expected = minimal_plan(case_dir).files[0]
    inspections = []
    monkeypatch.setattr(uploader, "inspect_remote", lambda *_args, **_kwargs: ("absent", None))
    monkeypatch.setattr(
        uploader,
        "stream_anchored_put",
        lambda *_args: (
            inspections.append("put") or (_ for _ in ()).throw(uploader.RemotePartialError("race"))
        ),
    )
    latch = uploader.MutationLatch()
    with pytest.raises(uploader.RemotePartialError):
        uploader.upload_one(object(), expected, latch, token_factory=lambda: "a" * 32)
    assert inspections == ["put"]
    assert latch.possible_remote_mutation


def test_second_of_thirty_failure_is_unknown_partial_one_session_no_retry(
    case_dir: Path, monkeypatch
):
    plan = minimal_plan(case_dir, 30)
    events: list[str] = []
    calls: list[str] = []
    sessions = []

    class Session:
        def __init__(self):
            sessions.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    def upload_one(_session, expected, latch):
        calls.append(expected.relative_path)
        if len(calls) == 1:
            latch.arm()
            return "uploaded_verified"
        raise uploader.UploadError("second item conflict")

    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "b" * 64)
    monkeypatch.setattr(uploader, "verify_controller_environment", lambda: None)
    monkeypatch.setattr(uploader, "load_reviewed_session", lambda: Session)
    monkeypatch.setattr(uploader, "upload_one", upload_one)
    install_secure_bootstrap_marker(monkeypatch, "b" * 64)
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "b" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 4
    assert len(sessions) == 1
    assert len(calls) == 2
    assert "unknown_or_partial" in events[-1]
    assert "second item conflict" not in events[-1]


def test_stdout_failure_after_success_does_not_repeat_upload(case_dir: Path, monkeypatch):
    plan = minimal_plan(case_dir)
    sessions = []
    executions = []

    class Session:
        def __init__(self):
            sessions.append(self)

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            pass

    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "c" * 64)
    monkeypatch.setattr(uploader, "verify_controller_environment", lambda: None)
    monkeypatch.setattr(uploader, "load_reviewed_session", lambda: Session)
    install_secure_bootstrap_marker(monkeypatch, "c" * 64)

    def execute(_session, _plan, latch):
        latch.arm()
        executions.append(True)
        return {"uploaded_verified": 1, "skipped_exact": 0}

    monkeypatch.setattr(uploader, "execute_upload", execute)

    def broken(_text):
        raise BrokenPipeError

    assert (
        uploader.run(
            [
                "--upload",
                "--expected-uploader-sha256",
                "c" * 64,
                "--expected-materializer-sha256",
                uploader.MATERIALIZER_SHA256,
            ],
            emit=broken,
        )
        == 4
    )
    assert len(sessions) == 1
    assert executions == [True]


def test_error_output_is_sanitized(case_dir: Path, monkeypatch):
    plan = minimal_plan(case_dir)
    events: list[str] = []
    secret = "TOP-SECRET-PASSWORD"
    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "d" * 64)
    monkeypatch.setattr(uploader, "verify_controller_environment", lambda: None)
    monkeypatch.setattr(
        uploader,
        "load_reviewed_session",
        lambda: (_ for _ in ()).throw(RuntimeError(secret)),
    )
    install_secure_bootstrap_marker(monkeypatch, "d" * 64)
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "d" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 2
    assert secret not in "".join(events)


def test_session_close_failure_after_mutation_is_unknown_partial(case_dir: Path, monkeypatch):
    plan = minimal_plan(case_dir)
    events: list[str] = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            raise OSError("close failed")

    def execute(_session, _plan, latch):
        latch.arm()
        return {"uploaded_verified": 1, "skipped_exact": 0}

    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "e" * 64)
    monkeypatch.setattr(uploader, "verify_controller_environment", lambda: None)
    monkeypatch.setattr(uploader, "load_reviewed_session", lambda: Session)
    monkeypatch.setattr(uploader, "execute_upload", execute)
    install_secure_bootstrap_marker(monkeypatch, "e" * 64)
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "e" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 4
    assert "unknown_or_partial" in events[-1]


def test_completion_serialization_failure_after_mutation_is_unknown_partial(
    case_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plan = minimal_plan(case_dir)
    events: list[str] = []

    class Session:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    def execute(_session, _plan, latch):
        latch.arm()
        return {"uploaded_verified": 1, "skipped_exact": 0}

    original_dumps = uploader.json.dumps

    def fail_completion(value, *args, **kwargs):
        if isinstance(value, dict) and value.get("event") == "stage2_pems_raw_upload_complete":
            raise TypeError("injected completion serialization failure")
        return original_dumps(value, *args, **kwargs)

    monkeypatch.setattr(uploader, "verify_execution_context", lambda: None)
    monkeypatch.setattr(uploader, "build_local_plan", lambda: plan)
    monkeypatch.setattr(uploader, "_self_sha256", lambda: "f" * 64)
    monkeypatch.setattr(uploader, "verify_controller_environment", lambda: None)
    monkeypatch.setattr(uploader, "load_reviewed_session", lambda: Session)
    monkeypatch.setattr(uploader, "execute_upload", execute)
    monkeypatch.setattr(uploader.json, "dumps", fail_completion)
    install_secure_bootstrap_marker(monkeypatch, "f" * 64)
    result = uploader.run(
        [
            "--upload",
            "--expected-uploader-sha256",
            "f" * 64,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        emit=events.append,
    )
    assert result == 4
    assert "unknown_or_partial" in events[-1]
    assert "RemotePartialError" in events[-1]


def test_post_upload_seal_close_failure_has_distinct_no_retry_outcome() -> None:
    result, message = bootstrap._seal_close_outcome(0, ["--upload"], True)
    assert result == 4
    assert message == "stage2_raw_upload_bootstrap_post_upload_seal_close_failed_no_retry"
    assert bootstrap._seal_close_outcome(0, [], True) == (
        2,
        "stage2_raw_upload_bootstrap_failed:HandleClose",
    )
    assert bootstrap._seal_close_outcome(4, ["--upload"], True) == (
        4,
        "stage2_raw_upload_unknown_or_partial_seal_close_failed_no_retry",
    )


def test_byte_sealed_bootstrap_runs_real_default_local_plan_without_transport():
    bootstrap_bytes = BOOTSTRAP_SCRIPT.read_bytes()
    bootstrap_sha256 = hashlib.sha256(bootstrap_bytes).hexdigest()
    uploader_sha256 = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    result = subprocess.run(
        [
            str(uploader.CONTROLLER_PYTHON),
            "-I",
            "-B",
            "-S",
            "-c",
            BOOTSTRAP_MEMORY_LOADER,
            base64.b64encode(bootstrap_bytes).decode("ascii"),
            bootstrap_sha256,
            str(BOOTSTRAP_SCRIPT),
            "--expected-bootstrap-sha256",
            bootstrap_sha256,
            "--expected-uploader-sha256",
            uploader_sha256,
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    payload = uploader.json.loads(result.stdout)
    assert payload["file_count"] == uploader.EXPECTED_SOURCE_COUNT + 1
    assert payload["connection_opened"] is False
    assert payload["upload_performed"] is False


def test_byte_sealed_bootstrap_rejects_wrong_uploader_pin():
    bootstrap_bytes = BOOTSTRAP_SCRIPT.read_bytes()
    bootstrap_sha256 = hashlib.sha256(bootstrap_bytes).hexdigest()
    result = subprocess.run(
        [
            str(uploader.CONTROLLER_PYTHON),
            "-I",
            "-B",
            "-S",
            "-c",
            BOOTSTRAP_MEMORY_LOADER,
            base64.b64encode(bootstrap_bytes).decode("ascii"),
            bootstrap_sha256,
            str(BOOTSTRAP_SCRIPT),
            "--expected-bootstrap-sha256",
            bootstrap_sha256,
            "--expected-uploader-sha256",
            "0" * 64,
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "stage2_raw_upload_bootstrap_failed:BootstrapError" in result.stderr
    assert "connection_opened" not in result.stdout


def test_guarded_bootstrap_blocks_formal_upload_before_uploader_or_transport():
    bootstrap_bytes = BOOTSTRAP_SCRIPT.read_bytes()
    bootstrap_sha256 = hashlib.sha256(bootstrap_bytes).hexdigest()
    uploader_sha256 = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    result = subprocess.run(
        [
            str(uploader.CONTROLLER_PYTHON),
            "-I",
            "-B",
            "-S",
            "-c",
            BOOTSTRAP_MEMORY_LOADER,
            base64.b64encode(bootstrap_bytes).decode("ascii"),
            bootstrap_sha256,
            str(BOOTSTRAP_SCRIPT),
            "--expected-bootstrap-sha256",
            bootstrap_sha256,
            "--expected-uploader-sha256",
            uploader_sha256,
            "--",
            "--upload",
            "--expected-uploader-sha256",
            uploader_sha256,
            "--expected-materializer-sha256",
            uploader.MATERIALIZER_SHA256,
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "stage2_raw_upload_bootstrap_failed:BootstrapError" in result.stderr
    assert "connection_opened" not in result.stdout


def test_bootstrap_rejects_direct_path_execution_before_uploader():
    bootstrap_sha256 = hashlib.sha256(BOOTSTRAP_SCRIPT.read_bytes()).hexdigest()
    uploader_sha256 = hashlib.sha256(SCRIPT.read_bytes()).hexdigest()
    result = subprocess.run(
        [
            str(uploader.CONTROLLER_PYTHON),
            "-I",
            "-B",
            "-S",
            str(BOOTSTRAP_SCRIPT),
            "--expected-bootstrap-sha256",
            bootstrap_sha256,
            "--expected-uploader-sha256",
            uploader_sha256,
        ],
        cwd=ROOT,
        capture_output=True,
        check=False,
        text=True,
        timeout=60,
    )
    assert result.returncode == 2
    assert "stage2_raw_upload_bootstrap_failed:BootstrapError" in result.stderr
    assert "connection_opened" not in result.stdout
