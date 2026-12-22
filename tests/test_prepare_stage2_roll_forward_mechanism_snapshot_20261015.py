"""Only new source preparation/installation contracts, no real remote work."""

from __future__ import annotations

import hashlib
import io
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.revision import prepare_stage2_roll_forward_mechanism_snapshot_20261015 as prep


class FakeSFTP:
    def __init__(self, *, corrupt_readback=False):
        self.files = {}
        self.directories = {str(prep.SNAPSHOT)}
        self.events = []
        self.closed = False
        self.corrupt_readback = corrupt_readback

    def mkdir(self, path, mode):
        assert mode == 0o750
        if path in self.directories:
            raise FileExistsError(path)
        self.directories.add(path)
        self.events.append(("mkdir", path))

    def open(self, path, mode):
        self.events.append((mode, path))
        if mode == "rb":
            data = self.files[path]
            return io.BytesIO(data + b"wrong" if self.corrupt_readback else data)
        assert mode == "wx"
        if path in self.files:
            raise FileExistsError(path)
        owner = self

        class Writer(io.BytesIO):
            def close(self):
                if not self.closed:
                    owner.files[path] = self.getvalue()
                super().close()

        return Writer()

    def chmod(self, path, mode):
        assert path in self.files and mode == 0o440
        self.events.append(("chmod", path))

    def close(self):
        self.closed = True


class FakeSession:
    def __init__(self, sftp, *, returncode=0):
        self.sftp = sftp
        self.calls = []
        self.returncode = returncode
        self.hpc = SimpleNamespace(open_sftp=self.open_sftp)

    def login(self, command, timeout):
        self.calls.append((command, timeout))
        return SimpleNamespace(
            returncode=self.returncode,
            stderr="",
            stdout=json.dumps(
                {
                    "host": "zndx",
                    "uid": 1004,
                    "gid": 1008,
                    "snapshot": str(prep.SNAPSHOT),
                    "state": "EXCLUSIVE_NEW_SOURCE_SNAPSHOT_CREATED",
                }
            ),
        )

    def open_sftp(self):
        assert self.returncode == 0, "an incomplete selected-session request must stop SFTP"
        return self.sftp


def _items():
    return tuple(
        prep.uploader.UploadItem(path, body, hashlib.sha256(body).hexdigest(), "source")
        for path, body in (
            ("scripts/revision/mechanism.py", b"x=1\n"),
            ("configs/binding.json", b"{}\n"),
        )
    )


def test_preparation_uses_original_closure_and_two_distinct_task_inputs(monkeypatch):
    observed_entries = []

    def closure(entries):
        observed_entries.append(entries)
        return (prep.WORKER,)

    original_read = Path.read_bytes
    monkeypatch.setattr(prep.uploader, "dependency_closure", closure)
    monkeypatch.setattr(
        Path,
        "read_bytes",
        lambda path: (
            b"value = 1\n" if path == prep.LOCAL_ROOT / prep.WORKER else original_read(path)
        ),
    )
    items, report = prep.build_preparation()
    assert observed_entries == [(prep.WORKER,)]
    assert len(items) == 3  # One synthetic source plus the two genuine small bindings.
    assert all(item.sha256 == hashlib.sha256(item.payload).hexdigest() for item in items)
    tasks = report["scheduler_tasks"]
    assert {task["node"] for task in tasks} == {"node004", "node006"}
    assert len({task["command"] for task in tasks}) == 2
    for task in tasks:
        assert task["max_auto_retry"] == 0
        assert task["skip_launch_staging"] and task["env_spec"] == "none"
        assert task["result_sync"] is False and task["wait_for_files"] == []
        assert task["cpu_physical_cores"] == 1 and task["ram_mb"] == 8192
        assert prep.PYTHON in task["command"] and "OPENBLAS_NUM_THREADS=1" in task["command"]
        assert task["allowed_nodes"] == [task["node"]]
        assert task["node_status"] == "PROPOSED_NOT_ADMITTED"
    assert report["scientific_inputs_read"] is False
    assert report["scientific_execution"] is False


def test_source_install_is_exclusive_byte_verified_and_ready_last(monkeypatch):
    monkeypatch.setattr(prep, "_begin_command", lambda: "fixed_source_only_begin")
    sftp = FakeSFTP()
    session = FakeSession(sftp)
    report = {}
    items = _items()
    prep.install_bundle(session, items, {"state": "PREPARED_REQUIRE_COMPUTE_VALIDATION"}, report)
    assert session.calls == [("fixed_source_only_begin", 60)]
    assert report["begin_result"]["returncode"] == 0
    assert report["state"] == "SOURCE_SNAPSHOT_INSTALLED_NOT_SCIENTIFIC_DISPATCH"
    for item in items:
        assert sftp.files[str(prep.SNAPSHOT / item.relative_path)] == item.payload
    writes = [path for mode, path in sftp.events if mode == "wx"]
    assert writes[-1] == str(prep.SNAPSHOT / "READY.json")
    assert sftp.closed
    with pytest.raises(FileExistsError):
        prep._write_verified(sftp, writes[0], b"changed")


def test_failed_byte_readback_stops_without_ready_or_second_request(monkeypatch):
    monkeypatch.setattr(prep, "_begin_command", lambda: "fixed_source_only_begin")
    sftp = FakeSFTP(corrupt_readback=True)
    session = FakeSession(sftp)
    report = {}
    with pytest.raises(prep.PreparationError, match="byte readback differs"):
        prep.install_bundle(session, _items(), {}, report)
    assert len(session.calls) == 1 and sftp.closed
    assert len(sftp.files) == 1  # Preserve the failed first file, never overwrite/retry it.
    assert str(prep.SNAPSHOT / "READY.json") not in sftp.files
    assert report["installed_files"] == []


def test_incomplete_begin_result_retained_and_no_sftp_request(monkeypatch):
    monkeypatch.setattr(prep, "_begin_command", lambda: "fixed_source_only_begin")
    sftp = FakeSFTP()
    session = FakeSession(sftp, returncode=2)
    report = {}
    with pytest.raises(prep.PreparationError, match="no further remote request"):
        prep.install_bundle(session, _items(), {}, report)
    assert report["begin_result"]["returncode"] == 2
    assert len(session.calls) == 1 and sftp.events == []


def test_consumed_local_install_identity_stops_before_session_and_cleans_environment(monkeypatch):
    class OccupiedIntent:
        def open(self, *_args, **_kwargs):
            raise FileExistsError("consumed")

    monkeypatch.setattr(prep, "build_preparation", lambda: (_items(), {}))
    monkeypatch.setattr(prep.uploader, "verify_local_repository", lambda: None)
    monkeypatch.setattr(prep, "INTENT", OccupiedIntent())
    for name in prep.PASSWORD_ENVIRONMENTS:
        monkeypatch.setenv(name, "synthetic_secret_not_printed")

    def forbidden_session():
        raise AssertionError("consumed installation must never construct a Session")

    with pytest.raises(FileExistsError):
        prep.install_once({}, session_factory=forbidden_session)
    assert all(name not in prep.os.environ for name in prep.PASSWORD_ENVIRONMENTS)


def test_failed_local_preparation_cleans_environment_in_api_and_cli(monkeypatch):
    def fail_preparation():
        raise prep.PreparationError("synthetic local source mismatch")

    monkeypatch.setattr(prep, "build_preparation", fail_preparation)
    for call in (lambda: prep.install_once({}), lambda: prep.main([])):
        for name in prep.PASSWORD_ENVIRONMENTS:
            monkeypatch.setenv(name, "synthetic_secret_not_printed")
        with pytest.raises(prep.PreparationError, match="local source mismatch"):
            call()
        assert all(name not in prep.os.environ for name in prep.PASSWORD_ENVIRONMENTS)
