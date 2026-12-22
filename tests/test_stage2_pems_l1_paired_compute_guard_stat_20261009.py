"""Four NEW single-guard stat/caller mocks; no source reads, SSH or old audits."""
import ast
import datetime
import json
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest


SCOPE_PATH = "logs/stage2_pems_l1_paired_compute_guard_stat_scope_20261009_r1.json"
SCOPE = json.loads((Path(__file__).resolve().parents[1] / SCOPE_PATH).read_text(encoding="utf-8"))


def run_actual(source, namespace):
    nodes = [node for node in ast.parse(source).body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    printed = []
    namespace.update(datetime=datetime, json=json, print=printed.append)
    with pytest.raises(SystemExit) as ended:
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual-single-stat-source>", "exec"), namespace)
    assert len(printed) == 1
    return ended.value.code, json.loads(printed[0])


class Remote:
    def __init__(self):
        self.host, self.uid, self.gid = "zndx", 1004, 1008
        self.value = SimpleNamespace(st_mode=stat.S_IFREG, st_size=11456, st_dev=41, st_ino=12345)
        self.error = None
        self.calls = []
        self.reads = []

    def stat(self, path):
        assert path == SCOPE["source_path"]
        self.calls.append(path)
        if self.error:
            raise self.error
        return self.value

    def forbidden_open(self, *args):
        self.reads.append(args)
        raise AssertionError("source content read is forbidden")

    def run(self):
        return run_actual(SCOPE["remote_source"], {"stat": stat, "open": self.forbidden_open,
            "os": SimpleNamespace(stat=self.stat, getuid=lambda: self.uid, getgid=lambda: self.gid),
            "socket": SimpleNamespace(gethostname=lambda: self.host)})


def test_wrong_existing_hpc_identity_stops_before_stat():
    remote = Remote()
    remote.uid = 0
    code, report = remote.run()
    assert code == 2 and report["capture_complete"] is False
    assert report["error"] == "existing HPC host/UID/GID identity differs"
    assert report["uid"] == 0 and report["host"] == "zndx" and report["gid"] == 1008
    assert remote.calls == remote.reads == []


def test_missing_or_nonregular_installed_source_is_not_accepted_or_read():
    for fault in ("missing", "nonregular"):
        remote = Remote()
        if fault == "missing":
            remote.error = FileNotFoundError("fixed guard missing")
        else:
            remote.value.st_mode = stat.S_IFDIR
        code, report = remote.run()
        assert code == 2 and report["capture_complete"] is False
        assert report["error_type"] == ("FileNotFoundError" if fault == "missing" else "RuntimeError")
        assert remote.calls == [SCOPE["source_path"]] and remote.reads == []
        assert "observation" not in report


def test_success_is_exactly_one_stat_without_bytes_or_digest_observation():
    remote = Remote()
    code, report = remote.run()
    assert code == 0 and report["capture_complete"] is True
    assert {name: report[name] for name in ("host", "uid", "gid")} == SCOPE["expected_hpc_identity"]
    assert report["observation"] == dict(source_path=SCOPE["source_path"], regular_file=True,
        byte_count=11456, device=41, inode=12345)
    assert "sha256" not in report["observation"]
    assert report["content_read_hashed_or_copied"] is report["scientific_execution"] is False
    assert remote.calls == [SCOPE["source_path"]] and remote.reads == []


class Transport:
    def __init__(self, reply):
        self.reply = reply
        self.sessions = self.closed = 0
        self.commands = []
        self.login_calls = []

    def Session(self):
        self.sessions += 1
        return self

    def __enter__(self):
        self.selected_gateway = "GPU2"
        return self

    def __exit__(self, *args):
        self.closed += 1

    def python_command(self, source, *, environment):
        assert source == SCOPE["remote_source"]
        assert environment == {"PYTHONDONTWRITEBYTECODE": "1"}
        self.commands.append(source)
        return "SINGLE_STAT_ONLY"

    def login(self, command):
        assert command == "SINGLE_STAT_ONLY"
        self.login_calls.append(command)
        return self.reply

    def run(self):
        class FakePath:
            def __init__(self, path):
                self.path = path

            def resolve(self):
                return self

            def __str__(self):
                return self.path

            def read_text(self, *, encoding):
                assert self.path == SCOPE_PATH and encoding == "utf-8"
                return json.dumps(SCOPE)

        return run_actual(SCOPE["consumer"], {"Path": FakePath, "sys": SimpleNamespace(path=[]), "transport": self})


def test_caller_retains_raw_result_on_success_wrong_identity_or_nonzero_without_retry():
    _, valid = Remote().run()
    wrong = dict(valid, host="not-zndx")
    replies = [(0, json.dumps(valid), "", True), (0, json.dumps(wrong), "", False),
               (2, '{"state":"HOLD"}', "stat failure", False)]
    for returncode, stdout, stderr, complete in replies:
        transport = Transport(SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr))
        code, report = transport.run()
        assert code == (0 if complete else 2) and report["capture_complete"] is complete
        assert report["remote_result"] == dict(returncode=returncode, stdout=stdout, stderr=stderr)
        assert report["selected_gateway"] == "GPU2"
        assert transport.sessions == transport.closed == len(transport.commands) == len(transport.login_calls) == 1
        if not complete:
            assert report["state"] == "HOLD_INCOMPLETE_SINGLE_GUARD_STAT_NO_REPLAY_NO_RECONNECT"
