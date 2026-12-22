"""NEW inline scope contracts; no candidate-file or SSH access.

Only this new authored preparation JSON is loaded. All observed file metadata,
host identity, transport, and caller Path operations are in-memory fixtures.
"""
import builtins
import json
import stat
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest

SCOPE = json.loads(
    (Path(__file__).resolve().parents[1] / "logs/stage2_pems_l1_paired_r3_scientific_source_stat_scope_20261009_r1.json")
    .read_text(encoding="utf-8")
)
SCOPE_PATH = "logs/stage2_pems_l1_paired_r3_scientific_source_stat_scope_20261009_r1.json"
PATHS = [item["source_path"] for item in SCOPE["paths"]]


def remote_observation(failure=None):
    calls = []

    def fake_stat(path):
        assert path in PATHS
        calls.append(path)
        index = PATHS.index(path)
        if index == 1 and failure == "missing":
            raise FileNotFoundError(path)
        return SimpleNamespace(
            st_mode=stat.S_IFDIR if index == 1 and failure == "nonregular" else stat.S_IFREG,
            st_size=0 if index == 1 and failure == "zero" else 100 + index,
            st_dev=41,
            st_ino=1000 + index,
        )

    fake_os = SimpleNamespace(getuid=lambda: 1004, getgid=lambda: 1008, stat=fake_stat)
    replacements = {"os": fake_os, "socket": SimpleNamespace(gethostname=lambda: "zndx")}
    allowed = {"datetime", "json", "os", "socket", "stat"}

    def inline_import(name, globals=None, locals=None, fromlist=(), level=0):
        assert name in allowed, "unapproved runtime/scientific import"
        return replacements[name] if name in replacements else builtins.__import__(
            name, globals, locals, fromlist, level
        )

    namespace = {
        "__name__": "prepared_remote_contract",
        "__builtins__": dict(vars(builtins), __import__=inline_import),
    }
    exec(compile(SCOPE["remote_source"], "<new-source-stat-remote>", "exec"), namespace)
    observed = namespace["collect_stats"](namespace["EXPECTED_SCOPE"])
    return observed, calls


def run_consumer(reply):
    calls = []
    output = []

    class FakePath:
        def __init__(self, value):
            self.value = value

        def resolve(self):
            return "/mock/scripts/revision"

        def read_text(self, encoding):
            assert self.value == SCOPE_PATH and encoding == "utf-8"
            return json.dumps(SCOPE)

    class FakeSession:
        selected_gateway = "GPU2"

        def __enter__(self):
            calls.append("session")
            return self

        def __exit__(self, *args):
            return False

        def login(self, command):
            assert command == (SCOPE["remote_source"], {"PYTHONDONTWRITEBYTECODE": "1"})
            calls.append("login")
            return reply

    transport = SimpleNamespace(
        Session=FakeSession,
        python_command=lambda source, environment: (source, environment),
    )
    fake_sys = SimpleNamespace(path=SimpleNamespace(insert=lambda *args: None))
    replacements = {
        "pathlib": SimpleNamespace(Path=FakePath),
        "dispatch_stage1_v10k_parallel_v3_via_gpu2": transport,
        "sys": fake_sys,
    }
    allowed = {"datetime", "json", *replacements}

    def inline_import(name, globals=None, locals=None, fromlist=(), level=0):
        assert name in allowed, "unapproved runtime/scientific import"
        return replacements[name] if name in replacements else builtins.__import__(
            name, globals, locals, fromlist, level
        )

    namespace = {
        "__name__": "prepared_caller_contract",
        "__builtins__": dict(vars(builtins), __import__=inline_import, print=output.append),
    }
    with pytest.raises(SystemExit) as stopped:
        exec(compile(SCOPE["consumer"], "<new-source-stat-caller>", "exec"), namespace)
    assert calls == ["session", "login"]  # No reconnect or request replay.
    assert len(output) == 1
    return json.loads(output[0]), stopped.value.code


def test_three_exact_source_paths_stat_only_success():
    observed, calls = remote_observation()
    assert calls == PATHS and len(PATHS) == 3
    assert observed["state"] == "PAIRED_R3_SOURCE_STAT_OBSERVATIONS_ONLY_NOT_REVIEWED"
    assert observed["host"] == "zndx" and observed["uid"] == 1004 and observed["gid"] == 1008
    assert observed["observed_file_count"] == 3 and observed["failed_file_count"] == 0
    assert [(item["index"], item["source_path"]) for item in observed["stat_records"]] == list(enumerate(PATHS))
    assert all(item["exists"] and item["is_file"] and item["size"] > 0 for item in observed["stat_records"])


@pytest.mark.parametrize("failure", ["missing", "nonregular", "zero"])
def test_missing_nonregular_or_empty_stat_holds(failure):
    observed, calls = remote_observation(failure)
    assert calls == PATHS
    assert observed["state"] == "HOLD_PAIRED_R3_SOURCE_STAT_INCOMPLETE"
    assert observed["failed_file_count"] == 1
    assert observed["observed_file_count"] == 3


def test_successful_caller_retains_result_then_marks_complete():
    observed, _ = remote_observation()
    reply = SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="")
    report, code = run_consumer(reply)
    assert code == 0 and report["capture_complete"] is True
    assert report["remote_result_retained"] is True
    assert report["remote_stdout"] == reply.stdout and report["remote_returncode"] == 0
    assert report["observation"] == observed
    assert report["old_pins_reused_not_current_hashes"] is True
    assert report["scientific_execution"] is False and report["production_binding_constructed"] is False


@pytest.mark.parametrize("mismatch", ["identity", "count"])
def test_capture_identity_or_count_mismatch_retains_raw_but_not_complete(mismatch):
    observed, _ = remote_observation()
    observed = deepcopy(observed)
    if mismatch == "identity":
        observed["host"] = "unexpected-host"
    else:
        observed["observed_file_count"] = 2
        observed["stat_records"] = observed["stat_records"][:2]
    reply = SimpleNamespace(returncode=0, stdout=json.dumps(observed), stderr="fixture")
    report, code = run_consumer(reply)
    assert code == 2 and report["capture_complete"] is False
    assert report["state"] == "HOLD_INCOMPLETE_PAIRED_R3_SOURCE_STAT_NO_RECONNECT"
    assert report["observation"] == observed
    assert report["remote_stdout"] == reply.stdout and report["remote_stderr"] == "fixture"
    assert report["remote_result_retained"] is True


def test_nonzero_result_is_retained_before_parse_and_holds():
    reply = SimpleNamespace(returncode=20, stdout="incomplete raw result", stderr="fixture")
    report, code = run_consumer(reply)
    assert code == 2 and report["capture_complete"] is False
    assert report["remote_result_retained"] is True
    assert report["remote_returncode"] == 20
    assert report["remote_stdout"] == reply.stdout and report["remote_stderr"] == "fixture"
    assert "observation" not in report

