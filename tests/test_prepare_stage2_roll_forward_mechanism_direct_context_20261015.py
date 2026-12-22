"""First mocked checks of the distinct control-only installation path."""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import pytest

from scripts.revision import prepare_stage2_roll_forward_mechanism_direct_context_20261015 as prep


class FakeSFTP:
    def __init__(self):
        self.files, self.events, self.closed = {}, [], False

    def mkdir(self, path, mode):
        self.events.append(("mkdir", path))
        assert path.startswith(str(prep.SNAPSHOT)) and mode == 0o750

    def open(self, path, mode):
        self.events.append((mode, path))
        if mode == "rb":
            return io.BytesIO(self.files[path])
        assert mode == "wx" and path not in self.files
        owner = self

        class Writer(io.BytesIO):
            def close(self):
                if not self.closed:
                    owner.files[path] = self.getvalue()
                super().close()

        return Writer()

    def chmod(self, path, mode):
        assert path in self.files and mode == 0o440

    def close(self):
        self.closed = True


class FakeSession:
    selected_gateway = "GPU2"

    def __init__(self, *, code=0):
        self.code, self.calls, self.sftp = code, [], FakeSFTP()
        self.hpc = SimpleNamespace(open_sftp=self.open_sftp)

    def __enter__(self):
        assert prep.INTENT.is_file()
        return self

    def __exit__(self, *_args):
        pass

    def login(self, command, timeout):
        self.calls.append((command, timeout))
        return SimpleNamespace(returncode=self.code, stderr="", stdout=json.dumps({
            "host": "zndx", "uid": 1004, "gid": 1008, "snapshot": str(prep.SNAPSHOT),
            "state": "EXCLUSIVE_NEW_CONTROL_SNAPSHOT_CREATED"}))

    def open_sftp(self):
        assert self.code == 0
        return self.sftp


class MemoryAuditPath:
    def __init__(self):
        self.body = None

    def is_file(self):
        return self.body is not None

    def read_text(self):
        return self.body

    def open(self, mode, encoding):
        assert mode == "x" and encoding == "utf-8"
        if self.is_file():
            raise FileExistsError("consumed")
        self.body = ""
        owner = self

        class Writer(io.StringIO):
            def close(self):
                if not self.closed:
                    owner.body = self.getvalue()
                super().close()

        return Writer()


@pytest.fixture
def local_identity(monkeypatch):
    monkeypatch.setattr(prep, "INTENT", MemoryAuditPath())
    monkeypatch.setattr(prep, "RECEIPT", MemoryAuditPath())
    monkeypatch.setattr(prep.transfer.uploader, "verify_local_repository", lambda: None)
    monkeypatch.setattr(prep, "_begin_command", lambda: "fixed_control_install")


def test_control_only_install_consumes_before_session_and_publishes_ready_last(local_identity):
    session = FakeSession()
    report, code = prep.install_once({}, session_factory=lambda: session)
    assert code == 0 and len(session.calls) == 1 and session.sftp.closed
    writes = [path for mode, path in session.sftp.events if mode == "wx"]
    assert writes == [str(prep.SNAPSHOT / prep.CONTROL), str(prep.SNAPSHOT / "READY.json")]
    ready = json.loads(session.sftp.files[writes[-1]])
    assert ready["scientific_snapshot_reinstalled"] is False
    assert ready["admission_files_installed"] is False
    assert report["state"] == "CONTROL_INSTALLED_ADMISSION_UNPOPULATED_NO_SCIENCE"
    assert json.loads(prep.RECEIPT.read_text())["begin_result"]["returncode"] == 0


def test_failed_begin_retained_stops_sftp_and_consumed_identity_cannot_replay(local_identity):
    session = FakeSession(code=2)
    report, code = prep.install_once({}, session_factory=lambda: session)
    assert code == 2 and report["begin_result"]["returncode"] == 2
    assert len(session.calls) == 1 and session.sftp.events == []

    def forbidden():
        raise AssertionError("consumed installation cannot construct another Session")

    with pytest.raises(FileExistsError):
        prep.install_once({}, session_factory=forbidden)


def test_local_preparation_failure_clears_four_variables(monkeypatch):
    def fail():
        raise ValueError("synthetic source error")

    monkeypatch.setattr(prep, "build_preparation", fail)
    for name in prep.PASSWORD_ENVIRONMENTS:
        monkeypatch.setenv(name, "synthetic_not_printed")
    with pytest.raises(ValueError, match="source error"):
        prep.install_once({})
    assert all(name not in prep.os.environ for name in prep.PASSWORD_ENVIRONMENTS)


def test_remote_snapshot_paths_remain_posix_on_windows():
    _body, preparation = prep.build_preparation()
    for key in ("snapshot", "scientific_snapshot"):
        assert preparation[key].startswith("/home/zhengliang01/")
        assert "\\" not in preparation[key]
    assert preparation["files"] == [{"path": prep.CONTROL, "bytes": len(_body)}]
