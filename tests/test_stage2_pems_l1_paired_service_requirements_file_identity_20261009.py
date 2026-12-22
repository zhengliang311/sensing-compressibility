"""NEW fixed metadata reader/caller mocks; no SSH, real input reads or old suites."""
import ast
import datetime
import io
import json
from pathlib import Path
import stat
from types import SimpleNamespace

import pytest


SCOPE_PATH = "logs/stage2_pems_l1_paired_service_requirements_file_identity_scope_20261009_r1.json"
SCOPE = json.loads((Path(__file__).resolve().parents[1] / SCOPE_PATH).read_text(encoding="utf-8"))


def execute_without_imports(source, namespace):
    body = [node for node in ast.parse(source).body if not isinstance(node, (ast.Import, ast.ImportFrom))]
    printed = []
    namespace["print"] = printed.append
    with pytest.raises(SystemExit) as ended:
        exec(compile(ast.Module(body=body, type_ignores=[]), "<actual-fixed-source>", "exec"), namespace)
    assert len(printed) == 1
    return ended.value.code, json.loads(printed[0])


class RemoteFiles:
    def __init__(self):
        self.host, self.uid, self.gid = "zndx", 1004, 1008
        self.contents = {}
        self.stats = {}
        self.stat_calls = []
        self.open_calls = []
        self.read_bounds = []
        self.hash_lengths = []
        for index, spec in enumerate(SCOPE["specs"]):
            core = json.dumps(spec["semantic_fields"]).encode("utf-8")
            self.contents[spec["source_path"]] = core + b" " * (spec["exact_byte_count"] - len(core))
            self.stats[spec["source_path"]] = SimpleNamespace(st_mode=stat.S_IFREG,
                st_size=spec["exact_byte_count"], st_dev=41, st_ino=411533580 + index)

    def stat(self, path):
        self.stat_calls.append(path)
        return self.stats[path]

    def open(self, path, mode):
        assert mode == "rb"
        self.open_calls.append(path)
        owner = self

        class Stream(io.BytesIO):
            def read(self, count):
                owner.read_bounds.append(count)
                return super().read(count)

        return Stream(self.contents[path])

    def sha256(self, raw):
        self.hash_lengths.append(len(raw))
        return SimpleNamespace(hexdigest=lambda: "a" * 64)

    def run(self):
        return execute_without_imports(SCOPE["remote_source"], {"datetime": datetime, "json": json,
            "stat": stat, "os": SimpleNamespace(stat=self.stat, getuid=lambda: self.uid, getgid=lambda: self.gid),
            "socket": SimpleNamespace(gethostname=lambda: self.host), "open": self.open,
            "hashlib": SimpleNamespace(sha256=self.sha256)})


def test_exact_two_current_identities_and_bounded_source_bytes_only():
    files = RemoteFiles()
    code, report = files.run()
    assert code == 0 and report["capture_complete"] is True
    assert report["scope_id"] == SCOPE["scope_id"]
    assert {key: report[key] for key in ("host", "uid", "gid")} == SCOPE["expected_hpc_identity"]
    assert report["captured_byte_total"] == 199682
    assert files.read_bounds == [157252, 42432]
    assert files.hash_lengths == [157251, 42431]
    assert files.stat_calls == files.open_calls == [spec["source_path"] for spec in SCOPE["specs"]]
    for spec, item in zip(SCOPE["specs"], report["files"]):
        assert item["byte_count"] == spec["exact_byte_count"]
        assert item["semantic_fields"] == spec["semantic_fields"]
        assert item["sha256"] == "a" * 64
        assert item["digest_provenance"] == "CURRENT_OBSERVED_WHOLE_FILE_BYTES_NOT_HISTORICAL_PIN"
        assert "raw" not in item and "content" not in item
    assert report["original_historical_whole_file_pin_claimed"] is False


def test_existing_host_identity_or_first_size_mismatch_holds_before_content():
    first = SCOPE["specs"][0]["source_path"]
    for fault in ("host", "size"):
        files = RemoteFiles()
        if fault == "host":
            files.host = "not-zndx"
        else:
            files.stats[first].st_size += 1
        code, report = files.run()
        assert code == 2 and report["capture_complete"] is False
        assert report["files"] == [] and report["error_type"] == "RuntimeError"
        assert files.stat_calls == ([] if fault == "host" else [first])
        assert files.open_calls == files.read_bounds == files.hash_lengths == []


def test_second_semantic_failure_keeps_first_identity_without_retry():
    files = RemoteFiles()
    second = SCOPE["specs"][1]
    bad = dict(second["semantic_fields"], service_manifest_identity_sha256="b" * 64)
    raw = json.dumps(bad).encode("utf-8")
    files.contents[second["source_path"]] = raw + b" " * (second["exact_byte_count"] - len(raw))
    code, report = files.run()
    assert code == 2 and report["capture_complete"] is False
    assert len(report["files"]) == 1 and report["files"][0]["label"] == "service_manifest"
    assert report["error"] == "scientific_requirements: service semantic fields differ"
    assert len(files.stat_calls) == len(files.open_calls) == 2
    assert files.hash_lengths == [157251]


class CallerTransport:
    def __init__(self, reply):
        self.reply = reply
        self.sessions = 0
        self.login_calls = []
        self.command_calls = []
        self.closed = 0

    def Session(self):
        self.sessions += 1
        return self

    def __enter__(self):
        self.selected_gateway = "GPU1"
        return self

    def __exit__(self, *args):
        self.closed += 1

    def python_command(self, source, *, environment):
        assert source == SCOPE["remote_source"]
        assert environment == {"PYTHONDONTWRITEBYTECODE": "1"}
        self.command_calls.append((source, environment))
        return "FIXED_METADATA_READER_ONLY"

    def login(self, command):
        assert command == "FIXED_METADATA_READER_ONLY"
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

        return execute_without_imports(SCOPE["consumer"], {"datetime": datetime, "json": json,
            "sys": SimpleNamespace(path=[]), "Path": FakePath, "transport": self})


def test_single_session_caller_captures_exact_result_and_validates_identity():
    _, observed = RemoteFiles().run()
    reply = SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")
    transport = CallerTransport(reply)
    code, report = transport.run()
    assert code == 0 and report["capture_complete"] is True
    assert report["selected_gateway"] == "GPU1"
    assert report["remote_result"] == {"returncode": 0, "stdout": reply.stdout, "stderr": ""}
    assert report["observation"] == observed
    assert transport.sessions == transport.closed == len(transport.login_calls) == len(transport.command_calls) == 1


def test_failed_or_wrong_identity_result_is_retained_and_never_reconnected():
    files = RemoteFiles()
    files.stats[SCOPE["specs"][0]["source_path"]].st_size += 1
    _, incomplete = files.run()
    _, complete = RemoteFiles().run()
    complete["files"][0]["source_path"] = "/not-the-fixed-service-path.json"
    _, wrong_host = RemoteFiles().run()
    wrong_host["host"] = "not-zndx"
    replies = [SimpleNamespace(returncode=2, stdout=json.dumps(incomplete), stderr="bounded failure"),
               SimpleNamespace(returncode=0, stdout=json.dumps(complete), stderr=""),
               SimpleNamespace(returncode=0, stdout=json.dumps(wrong_host), stderr="")]
    for reply in replies:
        transport = CallerTransport(reply)
        code, report = transport.run()
        assert code == 2 and report["capture_complete"] is False
        assert report["state"] == "HOLD_INCOMPLETE_METADATA_IDENTITY_NO_REPLAY_NO_RECONNECT"
        assert report["remote_result"] == dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr)
        assert transport.sessions == transport.closed == len(transport.login_calls) == 1
