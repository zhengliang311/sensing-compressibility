"""Only the new argv delta; evaluate the actual atomic literal entirely in memory."""

import ast
import io
import json
from pathlib import Path, PurePosixPath
import re
import sys
from types import SimpleNamespace


ROOT = Path(__file__).resolve().parents[1]
ENTRY = "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
BEFORE = ROOT / "code_snapshots/stage2_pems_l1_paired_entry_before_sbatch_argv_20261009" / ENTRY
SOURCE = (ROOT / ENTRY).read_text(encoding="utf-8")
OLD_SOURCE = BEFORE.read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
OLD_TREE = ast.parse(OLD_SOURCE)


def atomic_literal(tree):
    assignment = next(node for node in tree.body if isinstance(node, ast.Assign)
                      and any(isinstance(target, ast.Name) and target.id == "ATOMIC_SUBMIT" for target in node.targets))
    assert isinstance(assignment.value, ast.BinOp) and isinstance(assignment.value.right, ast.Constant)
    return assignment.value.right.value


def contract(argv=None):
    launcher = "/mock_paired_root/code_snapshots/mock/scripts/revision/launcher.sh"
    return {
        "manifest": {"remote_root": "/mock_paired_root", "attempt_id": "mock-paired",
                     "slurm": {"job_name": "s2-pems-l1-paired639"}},
        "launcher": launcher,
        "sbatch_argv": argv or ["sbatch", "--parsable", launcher],
    }


def evaluate_atomic(monkeypatch, capsys, declaration, *, reply=(0, "19399\n", ""), exception=None):
    files, events, calls = {}, [], []
    receipt_path = "/mock_paired_root/.slurm_submit_intents/stage2_pems_l1_validation_resample/mock-paired.json"

    class FakePath:
        def __init__(self, value):
            self.value = str(value)

        def __str__(self):
            return self.value

        def __truediv__(self, part):
            return FakePath(self.value + "/" + str(part))

        @property
        def parent(self):
            return FakePath(self.value.rsplit("/", 1)[0])

        def mkdir(self, **kwargs):
            events.append(("mkdir", self.value, kwargs))

        def with_suffix(self, suffix):
            return FakePath(self.value.rsplit(".", 1)[0] + suffix)

        def open(self, mode):
            assert mode == "x" and self.value not in files
            files[self.value] = ""
            return Writer(self.value)

    class Writer(io.StringIO):
        def __init__(self, path):
            super().__init__()
            self.path = path

        def fileno(self):
            return 7

        def __exit__(self, *_args):
            files[self.path] = self.getvalue()
            self.close()

    def exclusive_open(path, flags, mode):
        key = str(path)
        assert flags == 7 and mode == 0o440
        if key in files:
            raise FileExistsError(key)
        files[key] = ""
        events.append(("exclusive_intent", key))
        return key

    def replace(source, destination):
        files[str(destination)] = files.pop(str(source))
        events.append(("replace_receipt", str(destination)))

    def audit(actual, require_bundle):
        assert actual == declaration and require_bundle is True
        assert receipt_path not in files
        events.append(("audit",))

    def run(argv, **kwargs):
        assert kwargs == {"capture_output": True, "text": True}
        calls.append(list(argv))
        if argv[0] == "bash":
            assert argv == ["bash", "-lc", "mock-node-command"]
            return SimpleNamespace(returncode=0, stdout="", stderr="")
        assert json.loads(files[receipt_path])["state"] == "SUBMISSION_ATTEMPT_STARTED"
        if exception is not None:
            raise exception
        return SimpleNamespace(returncode=reply[0], stdout=reply[1], stderr=reply[2])

    fcntl = SimpleNamespace(LOCK_EX=1, LOCK_NB=2, flock=lambda descriptor, flags: events.append(("lock", descriptor, flags)))
    monkeypatch.setitem(sys.modules, "fcntl", fcntl)
    fake_os = SimpleNamespace(
        O_WRONLY=1, O_CREAT=2, O_EXCL=4, open=exclusive_open,
        fdopen=lambda descriptor, mode: Writer(descriptor),
        fsync=lambda _descriptor: None, chmod=lambda _path, _mode: None, replace=replace,
    )
    namespace = {
        "json": json, "re": re, "sys": SimpleNamespace(argv=["mock", json.dumps(declaration), "mock-node-command"]),
        "pathlib": SimpleNamespace(Path=FakePath), "os": fake_os,
        "open": lambda _path, _mode, **_kwargs: SimpleNamespace(fileno=lambda: 3),
        "subprocess": SimpleNamespace(run=run), "remote_audit": audit,
        "time": SimpleNamespace(gmtime=lambda: None, strftime=lambda *_args: "2026-10-09T13:03:00Z"),
    }
    outcome = None
    try:
        exec(compile(atomic_literal(TREE), "actual-ATOMIC_SUBMIT-literal", "exec"), namespace)
    except (SystemExit, EOFError) as exc:
        outcome = exc
    stdout = capsys.readouterr().out
    return calls, events, json.loads(files[receipt_path]), outcome, stdout


def test_plain_local_argv_expression_matches_old_launcher_and_atomic_plain(monkeypatch, capsys):
    current = next(node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == "local_contract")
    previous = next(node for node in OLD_TREE.body if isinstance(node, ast.FunctionDef) and node.name == "local_contract")
    current_return = [node for node in ast.walk(current) if isinstance(node, ast.Return)][-1].value
    old_return = [node for node in ast.walk(previous) if isinstance(node, ast.Return)][-1].value
    argv = next(key.value for key in current_return.keywords if key.arg == "sbatch_argv")
    old_launcher = next(key.value for key in old_return.keywords if key.arg == "launcher")
    assert isinstance(argv, ast.List)
    assert [element.value for element in argv.elts[:2]] == ["sbatch", "--parsable"]
    assert ast.dump(argv.elts[2]) == ast.dump(old_launcher)
    environment = {"REMOTE_ROOT": "/mock_paired_root", "manifest": {"snapshot_relative": "code_snapshots/mock"},
                   "LAUNCHER_REL": PurePosixPath("scripts/revision/launcher.sh")}
    declaration = contract(eval(compile(ast.Expression(argv), "new-local-argv-expression", "eval"), environment))
    calls, events, receipt, outcome, stdout = evaluate_atomic(monkeypatch, capsys, declaration)
    assert calls == [["bash", "-lc", "mock-node-command"], ["sbatch", "--parsable", declaration["launcher"]]]
    assert outcome is None and receipt["state"] == "SUBMITTED" and json.loads(stdout)["state"] == "SUBMITTED"
    assert len([event for event in events if event[0] == "exclusive_intent"]) == 1
    assert atomic_literal(TREE) == atomic_literal(OLD_TREE).replace(
        "subprocess.run(['sbatch','--parsable',contract['launcher']],capture_output=True,text=True)",
        "subprocess.run(contract['sbatch_argv'],capture_output=True,text=True)")
    old_return_text = ast.get_source_segment(OLD_SOURCE, old_return)
    new_return_text = ast.get_source_segment(SOURCE, current_return)
    expected = OLD_SOURCE.replace(old_return_text, new_return_text, 1).replace(
        "reply=subprocess.run(['sbatch','--parsable',contract['launcher']],capture_output=True,text=True)",
        "reply=subprocess.run(contract['sbatch_argv'],capture_output=True,text=True)", 1)
    assert SOURCE == expected


def test_fixed_isolated_binding_export_reaches_same_atomic_subprocess(monkeypatch, capsys):
    declaration = contract()
    declaration["sbatch_argv"] = ["sbatch", "--parsable", "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + "a" * 64,
                                 declaration["launcher"]]
    calls, _, receipt, outcome, _ = evaluate_atomic(monkeypatch, capsys, declaration)
    assert calls[-1] == declaration["sbatch_argv"] and len(calls) == 2
    assert outcome is None and receipt["state"] == "SUBMITTED"


def test_nonzero_or_invalid_sbatch_reply_is_unknown_and_keeps_exclusive_receipt(monkeypatch, capsys):
    for reply in ((1, "", "mock refused"), (0, "not-a-job\n", "")):
        declaration = contract()
        calls, events, receipt, outcome, stdout = evaluate_atomic(monkeypatch, capsys, declaration, reply=reply)
        assert isinstance(outcome, SystemExit) and outcome.code == 30
        assert receipt["state"] == "UNKNOWN_SUBMITTED" and receipt["automatic_retry_forbidden"] is True
        assert json.loads(stdout)["state"] == "UNKNOWN_SUBMITTED"
        assert calls[-1] == declaration["sbatch_argv"] and len(calls) == 2
        assert len([event for event in events if event[0] == "exclusive_intent"]) == 1
        assert len([event for event in events if event[0] == "replace_receipt"]) == 1


def test_uncertain_sbatch_exception_leaves_started_intent_consumed_without_retry(monkeypatch, capsys):
    declaration = contract()
    calls, events, receipt, outcome, stdout = evaluate_atomic(monkeypatch, capsys, declaration, exception=EOFError("mock lost response"))
    assert isinstance(outcome, EOFError)
    assert receipt["state"] == "SUBMISSION_ATTEMPT_STARTED" and receipt["automatic_retry_forbidden"] is True
    assert calls[-1] == declaration["sbatch_argv"] and len(calls) == 2 and stdout == ""
    assert len([event for event in events if event[0] == "exclusive_intent"]) == 1
    assert not any(event[0] == "replace_receipt" for event in events)
