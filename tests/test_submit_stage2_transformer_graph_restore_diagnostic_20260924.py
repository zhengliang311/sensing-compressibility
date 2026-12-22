from __future__ import annotations

import hashlib
import inspect
import io
import json
import re
import shlex
import stat
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

try:
    import paramiko  # noqa: F401
except ModuleNotFoundError:
    paramiko_stub = types.ModuleType("paramiko")
    paramiko_stub.__version__ = "4.0.0"
    sys.modules["paramiko"] = paramiko_stub

from scripts.revision import (
    submit_stage2_transformer_graph_restore_diagnostic_20260924_via_gpu2 as submitter,
)


def _eligible_remote_payload(*, snapshot_exists: bool) -> dict[str, object]:
    return {
        "errors": [],
        "existing_output": None,
        "snapshot_exists": snapshot_exists,
        "missing_bundle": [] if snapshot_exists else ["all-fresh-files"],
        "mismatched_bundle": [],
        "unexpected_bundle": [],
        "queue_conflicts": [],
        "node_ok": True,
        "intent_exists": False,
    }


def test_local_contract_is_one_non_scientific_first_budget_diagnostic() -> None:
    contract = submitter.local_contract()
    config = contract["config"]
    assert contract["attempt_id"] == submitter.ATTEMPT_ID
    assert contract["job_name"] == "s2-pems-grestore-d1"
    assert contract["output"] == submitter.EXPECTED_OUTPUT
    assert config["diagnostic_only"] is True
    assert config["scientific_result"] is False
    assert config["eligible_for_scientific_evidence"] is False
    assert config["coordinate"] == {
        "decoder_id": "train_only_graph_support",
        "model_seed": 0,
        "budget_selection": "first_formal_dual_grid_budget",
        "expected_k": 19,
        "device_index_under_slurm_isolation": 0,
    }
    assert set(config["code"]["files"]) == {path.as_posix() for path in submitter.CODE_FILES}


def test_launcher_is_fixed_single_gpu_job_and_verifies_snapshot() -> None:
    contract = submitter.local_contract()
    launcher = (submitter.LOCAL_ROOT / submitter.LAUNCHER_REL).read_text(encoding="utf-8")
    assert "#SBATCH --array" not in launcher
    assert "#SBATCH --nodelist=node007" in launcher
    assert "#SBATCH --cpus-per-task=12" in launcher
    assert "#SBATCH --mem=32G" in launcher
    assert "#SBATCH --gres=gpu:1" in launcher
    assert "#SBATCH --time=06:00:00" in launcher
    assert contract["config_sha256"] in launcher
    assert "input_identity_files" in launcher
    assert "--device-index 0" in launcher
    assert "--run" in launcher
    assert re.search(r"^\s*(?:export\s+)?CUDA_VISIBLE_DEVICES=", launcher, re.MULTILINE) is None


def test_bundle_transport_does_not_encode_file_payload_in_command_arguments() -> None:
    source = inspect.getsource(submitter.install_bundle)
    assert "session.sftp()" in source
    assert 'mode="wx"' in source
    assert "source.read(1024 * 1024)" in source
    assert "base64.b64encode" not in source
    assert "build_bundle_archive" not in source


def test_remote_audit_rejects_output_intent_queue_and_snapshot_conflicts() -> None:
    cases = (
        ("existing_output", submitter.EXPECTED_OUTPUT),
        ("queue_conflicts", ["19157|s2-pems-tf-r1|RUNNING|node007|node007"]),
        ("mismatched_bundle", ["changed.py"]),
        ("unexpected_bundle", ["unexpected.py"]),
    )
    for field, value in cases:
        payload = _eligible_remote_payload(snapshot_exists=False)
        payload[field] = value
        with pytest.raises(submitter.SubmissionError):
            submitter.verify_remote_audit_payload(payload, phase="absent")
    payload = _eligible_remote_payload(snapshot_exists=False)
    payload["intent_exists"] = True
    with pytest.raises(submitter.SubmissionError, match="intent"):
        submitter.verify_remote_audit_payload(payload, phase="absent")
    payload = _eligible_remote_payload(snapshot_exists=True)
    with pytest.raises(submitter.SubmissionError, match="already exists"):
        submitter.verify_remote_audit_payload(payload, phase="absent")


def test_installed_audit_requires_complete_fresh_snapshot() -> None:
    payload = _eligible_remote_payload(snapshot_exists=True)
    submitter.verify_remote_audit_payload(payload, phase="installed")
    payload["missing_bundle"] = ["missing.py"]
    with pytest.raises(submitter.SubmissionError, match="incomplete"):
        submitter.verify_remote_audit_payload(payload, phase="installed")


def test_submit_scripts_encode_atomic_no_overwrite_and_one_sbatch_call() -> None:
    assert "stage.mkdir(mode=0o700)" in submitter.PREPARE_BUNDLE_STAGE
    assert "fresh diagnostic snapshot already exists" in submitter.PREPARE_BUNDLE_STAGE
    assert submitter.INSTALL_BUNDLE.count("os.rename(stage,destination)") == 1
    assert submitter.INSTALL_BUNDLE.index("fcntl.flock") < submitter.INSTALL_BUNDLE.index(
        "actual_files=set()"
    )
    assert submitter.INSTALL_BUNDLE.index("actual_files!=set(expected_inside)") < (
        submitter.INSTALL_BUNDLE.index("os.rename(stage,destination)")
    )
    assert submitter.INSTALL_BUNDLE.index("os.rename(stage,destination)") < (
        submitter.INSTALL_BUNDLE.rindex("os.fsync(dfd)")
    )
    assert "os.O_EXCL" in submitter.ATOMIC_SUBMIT
    assert "automatic_retry_forbidden=True" in submitter.ATOMIC_SUBMIT
    assert submitter.ATOMIC_SUBMIT.count("subprocess.run(['sbatch'") == 1


def test_embedded_remote_programs_compile() -> None:
    for name in (
        "REMOTE_AUDIT",
        "NODE007_AUDIT",
        "PREPARE_BUNDLE_STAGE",
        "INSTALL_BUNDLE",
        "ATOMIC_SUBMIT",
    ):
        compile(getattr(submitter, name), f"<{name}>", "exec")


class _FakeRemoteStream:
    def __init__(self, files: dict[str, bytearray], path: str, writes: list[int]) -> None:
        self._files = files
        self._path = path
        self._writes = writes

    def write(self, payload: bytes) -> None:
        self._writes.append(len(payload))
        self._files[self._path].extend(payload)

    def flush(self) -> None:
        return None

    def close(self) -> None:
        return None


class _FakeSftp:
    def __init__(self) -> None:
        self.files: dict[str, bytearray] = {}
        self.modes: dict[str, int] = {}
        self.open_modes: list[str] = []
        self.write_sizes: list[int] = []
        self.renames: list[tuple[str, str]] = []
        self.closed = False

    def open(self, path: str, mode: str, bufsize: int) -> _FakeRemoteStream:
        assert bufsize == 1024 * 1024
        self.open_modes.append(mode)
        if mode != "wx" or path in self.files:
            raise OSError("exclusive create failed")
        self.files[path] = bytearray()
        return _FakeRemoteStream(self.files, path, self.write_sizes)

    def chmod(self, path: str, mode: int) -> None:
        if path not in self.files:
            raise OSError("missing remote file")
        self.modes[path] = mode

    def lstat(self, path: str) -> SimpleNamespace:
        if path not in self.files:
            raise OSError("missing remote file")
        return SimpleNamespace(st_mode=stat.S_IFREG | self.modes[path])

    def rename(self, source: str, destination: str) -> None:
        if source not in self.files or destination in self.files:
            raise OSError("non-overwriting rename failed")
        self.files[destination] = self.files.pop(source)
        self.modes[destination] = self.modes.pop(source)
        self.renames.append((source, destination))

    def close(self) -> None:
        self.closed = True


def test_install_bundle_streams_large_files_and_preserves_modes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    large = Path("large.bin")
    launcher = Path("launch.sh")
    large_payload = b"z" * (2 * 1024 * 1024 + 17)
    launcher_payload = b"#!/bin/sh\nexit 0\n"
    local_payloads = {large: large_payload, launcher: launcher_payload}

    class FakeLocalPath:
        def __init__(self, payload: bytes) -> None:
            self.payload = payload

        def open(self, mode: str) -> io.BytesIO:
            assert mode == "rb"
            return io.BytesIO(self.payload)

    class FakeLocalRoot:
        def __truediv__(self, relative: Path) -> FakeLocalPath:
            return FakeLocalPath(local_payloads[relative])

    snapshot_rel = Path("code_snapshots/unit_snapshot")
    remote_snapshot = f"{submitter.REMOTE_ROOT}/{snapshot_rel.as_posix()}"
    files = {
        (snapshot_rel / large).as_posix(): hashlib.sha256(large_payload).hexdigest(),
        (snapshot_rel / launcher).as_posix(): hashlib.sha256(launcher_payload).hexdigest(),
    }
    monkeypatch.setattr(submitter, "LOCAL_ROOT", FakeLocalRoot())
    monkeypatch.setattr(submitter, "BUNDLE_FILES", (large, launcher))
    monkeypatch.setattr(submitter, "LAUNCHER_REL", launcher)
    monkeypatch.setattr(submitter, "SNAPSHOT_REL", snapshot_rel)
    monkeypatch.setattr(submitter, "ATTEMPT_ID", "unit")
    monkeypatch.setattr(submitter.secrets, "token_hex", lambda _size: "a" * 24)

    stage_name = ".stage2_graph_restore.unit." + "a" * 24 + ".staging"
    stage_path = f"{submitter.REMOTE_ROOT}/code_snapshots/{stage_name}"
    sftp = _FakeSftp()
    management_commands: list[str] = []

    class FakeSession:
        def login(self, command: str, timeout: int = 120) -> submitter.direct.Result:
            del timeout
            if command.startswith("sha256sum -- "):
                path = shlex.split(command)[2]
                digest = hashlib.sha256(sftp.files[path]).hexdigest()
                return submitter.direct.Result(f"{digest}  {path}\n", "", 0)
            management_commands.append(command)
            if len(management_commands) == 1:
                payload = {
                    "state": "STAGING_CREATED",
                    "staging": stage_path,
                    "file_count": 2,
                }
            else:
                payload = {
                    "state": "ATOMICALLY_INSTALLED",
                    "snapshot": remote_snapshot,
                    "file_count": 2,
                }
            return submitter.direct.Result(json.dumps(payload), "", 0)

        def sftp(self) -> _FakeSftp:
            return sftp

    installed = submitter.install_bundle(
        FakeSession(), {"files": files, "snapshot": remote_snapshot}
    )
    assert installed["state"] == "ATOMICALLY_INSTALLED"
    assert sftp.closed is True
    assert sftp.open_modes == ["wx", "wx"]
    assert max(sftp.write_sizes) <= 1024 * 1024
    assert len(sftp.write_sizes) >= 4
    assert bytes(sftp.files[f"{stage_path}/large.bin"]) == large_payload
    assert bytes(sftp.files[f"{stage_path}/launch.sh"]) == launcher_payload
    assert sftp.modes[f"{stage_path}/large.bin"] == 0o644
    assert sftp.modes[f"{stage_path}/launch.sh"] == 0o755
    assert len(sftp.renames) == 2
    assert max(map(len, management_commands)) < 30_000


def test_existing_snapshot_blocks_before_sftp_upload() -> None:
    class FakeSession:
        def login(self, _command: str, timeout: int = 120) -> submitter.direct.Result:
            del timeout
            return submitter.direct.Result(
                stdout="fresh diagnostic snapshot already exists\n",
                stderr="",
                returncode=1,
            )

        def sftp(self) -> object:
            pytest.fail("blocked staging preparation must not open SFTP")

    with pytest.raises(submitter.direct.SafetyError, match="already exists"):
        submitter.install_bundle(FakeSession(), submitter.local_contract())


def test_default_main_is_read_only(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    class FakeSession:
        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

    monkeypatch.setattr(submitter.direct, "Session", FakeSession)
    monkeypatch.setattr(
        submitter,
        "run_audit",
        lambda _session, _contract, *, phase: {"phase": phase},
    )
    monkeypatch.setattr(
        submitter,
        "test_admission",
        lambda _session, _contract, *, installed: f"installed={installed}",
    )
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args, **_kwargs: pytest.fail("default mode must not install"),
    )
    assert submitter.main([]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "PREFLIGHT_OK"
    assert payload["write_performed"] is False


def test_submit_calls_atomic_remote_driver_once(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str] = []

    class FakeSession:
        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def login(self, command: str, timeout: int = 120) -> submitter.direct.Result:
            del timeout
            calls.append(command)
            return submitter.direct.Result(
                stdout=json.dumps(
                    {
                        "intent": "/remote/intent.json",
                        "sbatch_returncode": 0,
                        "stdout": "19234",
                        "stderr": "",
                    }
                ),
                stderr="",
                returncode=0,
            )

    monkeypatch.setattr(submitter.direct, "Session", FakeSession)
    monkeypatch.setattr(
        submitter,
        "run_audit",
        lambda _session, _contract, *, phase: {"phase": phase},
    )
    monkeypatch.setattr(
        submitter,
        "test_admission",
        lambda _session, _contract, *, installed: f"installed={installed}",
    )
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args, **_kwargs: {"state": "ATOMICALLY_INSTALLED"},
    )
    assert submitter.main(["--submit"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "SUBMITTED"
    assert payload["job_id"] == "19234"
    assert payload["automatic_retry_forbidden"] is True
    assert len(calls) == 1


def test_ambiguous_atomic_response_is_unknown_and_not_retried(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls: list[str] = []

    class FakeSession:
        def __enter__(self) -> FakeSession:
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def login(self, command: str, timeout: int = 120) -> submitter.direct.Result:
            del timeout
            calls.append(command)
            return submitter.direct.Result(stdout="transport ended", stderr="", returncode=255)

    monkeypatch.setattr(submitter.direct, "Session", FakeSession)
    monkeypatch.setattr(
        submitter,
        "run_audit",
        lambda _session, _contract, *, phase: {"phase": phase},
    )
    monkeypatch.setattr(
        submitter,
        "test_admission",
        lambda _session, _contract, *, installed: f"installed={installed}",
    )
    monkeypatch.setattr(
        submitter,
        "install_bundle",
        lambda *_args, **_kwargs: {"state": "ATOMICALLY_INSTALLED"},
    )
    assert submitter.main(["--submit"]) == 2
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "UNKNOWN_SUBMITTED"
    assert payload["automatic_retry_forbidden"] is True
    assert len(calls) == 1
