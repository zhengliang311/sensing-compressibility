"""Local-only contracts for the explicit, unused admission launcher-byte interface."""
import ast
import base64
from pathlib import Path
import shlex
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
BEFORE = ROOT / "code_snapshots/stage2_pems_l1_paired_entry_before_admission_launcher_body_20261009" / ENTRY
PLAIN_BODY = b"#!/bin/bash\necho plain\n"
ISOLATED_BODY = b"#!/bin/bash\necho isolated\n"


class FakeRoot:
    def __init__(self, forbidden=False):
        self.reads = 0
        self.forbidden = forbidden

    def __truediv__(self, name):
        assert name == "plain-launcher.sh"
        return self

    def read_bytes(self):
        self.reads += 1
        if self.forbidden:
            raise AssertionError("plain launcher must not be read")
        return PLAIN_BODY


class FakeSession:
    def __init__(self):
        self.commands = []
        self.require_labels = []

    def login(self, command):
        self.commands.append(command)

        def require(label):
            self.require_labels.append(label)
            return SimpleNamespace(stdout=" admitted \n")

        return SimpleNamespace(require=require)


class SubmissionError(RuntimeError):
    pass


def extract(source, root):
    node = next(item for item in ast.parse(source).body
                if isinstance(item, ast.FunctionDef) and item.name == "test_admission")
    namespace = {"base64": base64, "shlex": shlex, "LOCAL_ROOT": root,
                 "LAUNCHER_REL": "plain-launcher.sh", "SubmissionError": SubmissionError}
    exec(compile(ast.Module(body=[node], type_ignores=[]), "<actual-admission-function>", "exec"), namespace)
    lines = source.splitlines(keepends=True)
    return namespace["test_admission"], "".join(lines[node.lineno - 1:node.end_lineno]), node


def sources(root):
    before = BEFORE.read_text(encoding="utf-8")
    current = (ROOT / ENTRY).read_text(encoding="utf-8")
    return before, current, extract(current, root)[0]


def contract(isolated=False):
    launcher = "/remote/isolated-launcher.sh" if isolated else "/remote/plain-launcher.sh"
    result = {"launcher": launcher, "sbatch_argv": ["sbatch", "--parsable", launcher]}
    if isolated:
        result.update(state="PREPARATION_ONLY", sbatch_argv=["sbatch", "--parsable",
            "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + "b" * 64, launcher])
    return result


def pipe(body):
    return "printf %s " + shlex.quote(base64.b64encode(body).decode("ascii")) + " | base64 -d | "


def test_only_function_delta_and_plain_call_remains_identical():
    root = FakeRoot()
    before, current, call = sources(root)
    old_call, old_text, old_node = extract(before, FakeRoot())
    _, new_text, new_node = extract(current, root)
    assert current == before.replace(old_text, new_text, 1)
    # Previously reviewed syntax/admission argv statements are unchanged.
    assert ast.dump(ast.Module(body=old_node.body[2:], type_ignores=[])) == ast.dump(
        ast.Module(body=new_node.body[3:], type_ignores=[]))
    old_session, new_session = FakeSession(), FakeSession()
    assert old_call(old_session, contract(), installed=False) == "admitted"
    assert call(new_session, contract(), installed=False) == "admitted"
    assert new_session.commands == old_session.commands
    assert new_session.require_labels == old_session.require_labels
    assert root.reads == 1


def test_explicit_prepared_member_body_drives_stdin_without_plain_read():
    root = FakeRoot(forbidden=True)
    _, _, call = sources(root)
    prepared = contract(isolated=True)
    prepared["install_members"] = ({"remote_relative_path": "isolated-launcher.sh", "body": ISOLATED_BODY},)
    session = FakeSession()
    assert call(session, prepared, installed=False,
                launcher_bytes=prepared["install_members"][0]["body"]) == "admitted"
    assert session.commands == [pipe(ISOLATED_BODY) + "bash -n", pipe(ISOLATED_BODY) + shlex.join(
        ["sbatch", "--test-only", prepared["sbatch_argv"][2]])]
    assert root.reads == 0


def test_installed_envelope_ignores_body_and_never_reads_local_launcher():
    root = FakeRoot(forbidden=True)
    _, _, call = sources(root)
    envelope = contract(isolated=True)
    session = FakeSession()
    assert call(session, envelope, installed=True, launcher_bytes=ISOLATED_BODY) == "admitted"
    assert session.commands == ["bash -n " + shlex.quote(envelope["launcher"]), shlex.join(
        ["sbatch", "--test-only", *envelope["sbatch_argv"][2:]])]
    assert root.reads == 0


def test_uninstalled_prepared_without_bytes_or_json_text_stops_before_login():
    root = FakeRoot(forbidden=True)
    _, _, call = sources(root)
    session = FakeSession()
    with pytest.raises(SubmissionError, match="explicit local launcher bytes"):
        call(session, contract(isolated=True), installed=False)
    with pytest.raises(TypeError):
        call(session, contract(isolated=True), installed=False, launcher_bytes="JSON text is not bytes")
    assert session.commands == []
    assert root.reads == 0
