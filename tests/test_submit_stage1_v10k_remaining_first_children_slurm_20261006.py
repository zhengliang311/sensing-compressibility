"""New named-entry contracts only; no transport, eigensolver or file writes."""

from __future__ import annotations

import base64
import csv
import fnmatch
import hashlib
import io
import json
import re
import shlex
from pathlib import PurePosixPath
from types import SimpleNamespace

import pytest

from scripts.revision import submit_stage1_v10k_remaining_first_children_slurm_20261006_via_gpu2 as submitter


@pytest.mark.parametrize("sequence", (9, 11, 13, 15, 17, 19))
def test_exact_first_child_local_contract(sequence):
    contract = submitter.local_contract(sequence, "node001")
    assert contract["task"]["child_index"] == 1
    assert contract["task"]["dependency_sequence"] is None
    assert contract["job_name"] == f"s1-v10k-postpilot-seq{sequence}"
    assert len(contract["files"]) == len(submitter.worker.BUNDLE_FILES) == 12
    assert contract["allocated_logical_cpus"] == 24
    assert contract["scientific_physical_cores"] == 12
    assert contract["memory_gib"] == 64 and contract["walltime_seconds"] == 86400
    assert contract["watchdog_seconds"] == 82800 and contract["heartbeat_seconds"] == 300
    assert contract["tol"] == 1e-9 and contract["residual_gate"] == 1e-7
    assert contract["max_parallel_jobs"] == 6 and contract["max_jobs_per_node"] == 1
    assert contract["code_snapshot"] == submitter.worker.snapshot_relative(sequence).as_posix()


@pytest.mark.parametrize("sequence", (2, 4, 6, 8, 10, 12, 14, 16, 18, 20))
def test_other_rows_cannot_enter(sequence, monkeypatch):
    monkeypatch.setattr(submitter, "Session", lambda: pytest.fail("unsupported row must not connect"))
    with pytest.raises(SystemExit) as caught:
        submitter.main(["--sequence", str(sequence), "--node", "node001", "--submit"])
    assert caught.value.code == 2


def mock_main(monkeypatch, mode="confirmed", occupied=False):
    events, records = [], {}
    contract = dict(sequence=9, task=dict(sequence=9, prefix="all4_w10_10125000_10187500_recert_r2"),
        code_snapshot="snapshot", requested_node="node001", job_name="s1-v10k-postpilot-seq9")

    class FakeSession:
        def __enter__(self):
            events.append("connect")
            if mode == "connect":
                raise EOFError("transport disconnected before preflight")
            return self

        def __exit__(self, *_args):
            return None

        def login(self, command):
            events.append(command)
            if command.startswith("sbatch "):
                if mode == "sbatch":
                    raise EOFError("submission response lost")
                stdout = "unparseable" if mode == "parse" else "19280\n"
            else:
                if mode == "intent" and "exclusive Stage1" not in command:
                    raise EOFError("intent response lost")
                stdout = "{}"
            return SimpleNamespace(stdout=stdout, require=lambda _label: SimpleNamespace(stdout=stdout))

    def save(relative, payload):
        events.append("local:" + relative.suffix)
        assert relative not in records
        records[relative] = payload

    def preflight(*_args, **_kwargs):
        events.append("preflight")
        if mode == "preflight":
            raise submitter.base.SubmissionError("QOS CPU admission unavailable")
        return {}

    def install(*_args):
        events.append("install")
        if mode == "install":
            raise EOFError("installation response lost")
        return "a" * 64

    monkeypatch.setattr(submitter, "Session", FakeSession)
    monkeypatch.setattr(submitter, "local_contract", lambda *_args: contract)
    monkeypatch.setattr(submitter, "preflight", preflight)
    monkeypatch.setattr(submitter, "install", install)
    monkeypatch.setattr(submitter, "save_local_record", save)
    monkeypatch.setattr(submitter.Path, "exists", lambda _path: occupied)
    return events, records


def test_default_does_not_consume_install_or_submit(monkeypatch, capsys):
    events, records = mock_main(monkeypatch)
    assert submitter.main(["--sequence", "9", "--node", "node001"]) == 0
    assert events == ["connect", "preflight"] and records == {}
    assert json.loads(capsys.readouterr().out)["write_performed"] is False


@pytest.mark.parametrize("mode,state", [
    ("connect", "BLOCKED"), ("preflight", "BLOCKED"), ("install", "UNKNOWN_ACTIVE"),
    ("intent", "UNKNOWN_ACTIVE"), ("sbatch", "UNKNOWN_SUBMITTED"),
    ("parse", "UNKNOWN_SUBMITTED"), ("confirmed", "SUBMITTED"),
])
def test_local_consumption_before_connection_once_sbatch_and_unknown_hold(monkeypatch, capsys, mode, state):
    events, records = mock_main(monkeypatch, mode)
    assert submitter.main(["--sequence", "9", "--node", "node001", "--submit"]) == (0 if state == "SUBMITTED" else 2)
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == state and result["automatic_retry_forbidden"] is True
    assert result["local_actual_dispatch_consumed"] is True
    assert events[0] == "local:.json" and events[1] == "connect"
    assert len(records) == 2
    assert sum(isinstance(event, str) and event.startswith("sbatch ") for event in events) <= 1
    intent, receipt = submitter.local_attempt_paths(9)
    assert records[intent]["state"] == "ACTUAL_ENTRY_DISPATCH_STARTED"
    assert records[receipt]["state"] == state
    if state == "BLOCKED":
        assert not result["installation_attempted"] and not result["submit_intent_attempted"] and not result["sbatch_called"]
    if state == "SUBMITTED":
        command = next(event for event in events if event.startswith("sbatch "))
        words = shlex.split(command)
        assert "--job-name=s1-v10k-postpilot-seq9" in words
        assert any(word.startswith("--export=ALL,S1_V10K_SEQUENCE=9,") for word in words)


def test_existing_local_consumption_blocks_before_connection(monkeypatch, capsys):
    events, records = mock_main(monkeypatch, occupied=True)
    assert submitter.main(["--sequence", "9", "--node", "node001", "--submit"]) == 2
    result = json.loads(capsys.readouterr().out)
    assert result["state"] == "BLOCKED" and result["automatic_retry_forbidden"] is True
    assert result["local_actual_dispatch_consumed"] is True
    assert events == [] and records == {}


def test_local_records_are_exclusive_and_newline_terminated(monkeypatch):
    calls = []

    class Stream(io.StringIO):
        def close(self):
            calls.append(self.getvalue())
            super().close()

        def fileno(self):
            return 17

    class FakePath:
        def __truediv__(self, _value):
            return self

        @property
        def parent(self):
            return self

        def mkdir(self, **_kwargs):
            pass

        def open(self, mode, *, encoding):
            assert (mode, encoding) == ("x", "utf-8")
            return Stream()

    monkeypatch.setattr(submitter, "LOCAL_ROOT", FakePath())
    monkeypatch.setattr(submitter.os, "fsync", lambda fd: calls.append(fd))
    submitter.save_local_record("toy", {"state": "BLOCKED"})
    assert calls == [17, '{"state": "BLOCKED"}\n']


def remote_case(change="none", installed=False):
    body = b"sequence,proposed_prefix,lower,upper,parent_prefix,depends_on\n9,all4_w10_10125000_10187500_recert_r2,1.0125,1.01875,parent,parallel_v3_three_way_pilot_terminal_pass\n"
    digest = hashlib.sha256(body).hexdigest()
    binding = dict(remote_relative_path="batch.csv", size=len(body), sha256=digest)
    task = dict(sequence=9, prefix="all4_w10_10125000_10187500_recert_r2", interval=[1.0125, 1.01875],
        parent_prefix="parent", child_index=1, execution_role="parallel_v3_regular", dependency_sequence=None,
        dependency_prefix=None)
    contract = dict(sequence=9, task=task, prefix=task["prefix"], interval=task["interval"],
        job_name="s1-v10k-postpilot-seq9", requested_node="node001", code_snapshot="snapshot",
        release=dict(evidence_files=[binding]), prepared_control_file=dict(binding, body_b64=base64.b64encode(body).decode()),
        files={"snapshot/worker.py": hashlib.sha256(b"worker").hexdigest()}, scientific_dependencies={}, cache_relative_path="cache", cache_bytes=1)
    files = {"/root/batch.csv": body, "/root/.direct_locks/stage1_v10k.lock": b"", "/root/snapshot/worker.py": b"worker"}
    occupied = set()
    coordinate = "10125000_10187500"
    if change == "target_intent":
        occupied.add("/root/.slurm_submit_intents/stage1_v10k/" + task["prefix"] + ".json")
    if change == "old_direct_intent":
        occupied.add("/root/.direct_launch_intents/stage1_v10k/" + task["prefix"] + ".json")
    if change == "old_r1_intent_only":
        occupied.add("/root/.direct_launch_intents/stage1_v10k/" + task["prefix"].replace("_r2", "_r1") + ".json")
    if change == "old_run":
        occupied.add("/root/.direct_runs/stage1_v10k/slot_" + coordinate + "_r1_old")
    if change == "snapshot_missing":
        del files["/root/snapshot/worker.py"]
    if change == "wrong_coordinate":
        task["interval"] = [1.0, 1.01875]

    class FakePath:
        def __init__(self, value):
            self.value = str(value)

        def __truediv__(self, value):
            return FakePath(self.value + "/" + str(value))

        def __str__(self):
            return self.value

        def exists(self):
            return self.value in occupied or self.value in files

        def is_file(self):
            return self.value in files

        def stat(self):
            return SimpleNamespace(st_size=len(files[self.value]))

        def read_bytes(self):
            return files[self.value]

        def glob(self, pattern):
            return [FakePath(value) for value in occupied if fnmatch.fnmatch(value, self.value + "/" + pattern)]

        def open(self, mode, **_kwargs):
            assert mode == "r+b"
            return SimpleNamespace(__enter__=lambda _: None)

    class Lock:
        def __enter__(self): return self
        def __exit__(self, *_args): return None
        def fileno(self): return 10

    FakePath.open = lambda *_args, **_kwargs: Lock()

    def query(command, **_kwargs):
        if command[0] == "sinfo":
            value = "node001|idle|0|100000|200000|192"
            if change == "resources": value = "node001|idle|0|98303|200000|192"
        else:
            value = ""
            if change == "node_busy": value = "19264|zhengliang01|selector-software|RUNNING|node001"
            if change == "capacity": value = "\n".join(f"{i}|zhengliang01|s1-v10k-postpilot-seq{i}|RUNNING|node002" for i in range(6))
        return SimpleNamespace(returncode=0, stdout=value, stderr="")

    namespace = dict(base64=base64, csv=csv, fcntl=SimpleNamespace(LOCK_SH=1, LOCK_EX=2, LOCK_NB=4,
        LOCK_UN=8, flock=lambda *_args: None), hashlib=hashlib, io=io, json=json,
        pathlib=SimpleNamespace(Path=FakePath), re=re, subprocess=SimpleNamespace(run=query),
        sys=SimpleNamespace(argv=["audit", "/root", json.dumps(contract), "1" if installed else "0",
            f"BATCH_REL='batch.csv'\nBATCH_SHA256={digest!r}\ndef verify_release_record(record): pass\n"]))
    return namespace


@pytest.mark.parametrize("change", ["none", "target_intent", "old_direct_intent", "old_run", "wrong_coordinate", "node_busy", "resources", "capacity", "snapshot_missing"])
def test_generic_target_and_scheduler_admission_is_retained(change, capsys):
    namespace = remote_case(change, installed=True)
    body = submitter.REMOTE_PREFLIGHT.split("\n", 2)[2]
    if change == "none":
        exec(body, namespace)
    else:
        with pytest.raises((RuntimeError, SystemExit)):
            exec(body, namespace)
    if change != "wrong_coordinate":
        result = json.loads(capsys.readouterr().out)
        assert result["release_bytes_bound"] is True


def test_supported_prior_r1_intent_without_run_still_holds_target(capsys):
    namespace = remote_case("old_r1_intent_only", installed=False)
    body = submitter.REMOTE_PREFLIGHT.split("\n", 2)[2]
    with pytest.raises(SystemExit) as blocked:
        exec(body, namespace)
    assert blocked.value.code == 20
    result = json.loads(capsys.readouterr().out)
    assert result["existing"] == [
        "/root/.direct_launch_intents/stage1_v10k/all4_w10_10125000_10187500_recert_r1.json"
    ]
    assert not any(".direct_runs" in value for value in result["existing"])


def test_preflight_all_nodes_and_test_only_without_install(monkeypatch):
    contract = dict(requested_node="node001", code_snapshot="snapshot")
    calls = []

    class Reply:
        def __init__(self, payload): self.stdout = json.dumps(payload)
        def require(self, _label): return self

    class Session:
        def login(self, command):
            calls.append(command)
            return Reply(dict(peers=[]))

        def node(self, node, command, *, timeout):
            calls.append(node)
            assert timeout == 60
            return Reply(dict(mem_available_kib=100663296, load_1m=0, logical_cpus=192, processes=[]))

    result = submitter.preflight(Session(), contract)
    assert len(result["node_observations"]) == 7
    assert set(submitter.transport.ALL_NODES).issubset(calls)
    assert "sbatch --test-only --nodelist=node001" in calls[-1]
    assert "--parsable" not in calls[-1]


def test_preflight_unreconciled_process_blocks_before_slurm_test_only(capsys):
    class Reply:
        def __init__(self, payload): self.stdout = json.dumps(payload)
        def require(self, _label): return self

    class Session:
        def login(self, _command): return Reply(dict(peers=[]))
        def node(self, node, _command, *, timeout):
            return Reply(dict(processes=[dict(job_id="unknown")]))

    with pytest.raises(submitter.base.SubmissionError, match="unreconciled"):
        submitter.preflight(Session(), dict(requested_node="node001", code_snapshot="snapshot"))


def test_remote_sources_compile_and_use_existing_once_only_family():
    compile(submitter.REMOTE_PREFLIGHT, "<new-first-child-preflight>", "exec")
    assert submitter.SAVE_RECEIPT is submitter.approved_control.SAVE_RECEIPT
    assert submitter.NODE_OBSERVATION is submitter.approved_control.NODE_OBSERVATION
    assert submitter.Session is submitter.transport.Session
    assert submitter.worker.SETTINGS["max_parallel_jobs"] == 6
    assert PurePosixPath(submitter.REMOTE_ROOT).is_absolute()
