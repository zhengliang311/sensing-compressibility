"""Only the new test-only argv consumer; real entry/transport are never imported."""

import ast
import base64
from pathlib import Path
import shlex
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
ENTRY = "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
BEFORE = ROOT / "code_snapshots/stage2_pems_l1_paired_entry_before_test_only_argv_20261009" / ENTRY
SOURCE = (ROOT / ENTRY).read_text(encoding="utf-8")
OLD_SOURCE = BEFORE.read_text(encoding="utf-8")
LAUNCHER = "/mock_paired_root/code_snapshots/mock/scripts/revision/launcher.sh"
EXPORT = "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + "a" * 64
MOCK_LAUNCHER_BYTES = b"#!/bin/bash\nexit 0\n"


def admission_node(source):
    return next(node for node in ast.parse(source).body
                if isinstance(node, ast.FunctionDef) and node.name == "test_admission")


def declaration(*, isolated=False):
    return {"launcher": LAUNCHER,
            "sbatch_argv": ["sbatch", "--parsable", *([EXPORT] if isolated else []), LAUNCHER]}


def evaluator(source=SOURCE, *, failure_label=None):
    commands, labels = [], []
    reads = []

    class FakeLauncher:
        def read_bytes(self):
            reads.append("original-local-launcher")
            return MOCK_LAUNCHER_BYTES

    class FakeRoot:
        def __truediv__(self, relative):
            assert relative == "mock-launcher-relative"
            return FakeLauncher()

    class Session:
        def login(self, command):
            commands.append(command)

            def require(label):
                labels.append(label)
                if label == failure_label:
                    raise RuntimeError("mock admission failed")
                return SimpleNamespace(stdout="mock admission passed\n")

            return SimpleNamespace(require=require)

    namespace = {"shlex": shlex, "base64": base64,
                 "LOCAL_ROOT": FakeRoot(), "LAUNCHER_REL": "mock-launcher-relative"}
    node = admission_node(source)
    module = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    exec(compile(module, "actual-test_admission-function", "exec"), namespace)
    return namespace["test_admission"], Session(), commands, labels, reads


def test_plain_installed_and_stdin_admission_are_exact_old_equivalent():
    for installed in (True, False):
        new, session, commands, labels, reads = evaluator()
        old, old_session, old_commands, old_labels, old_reads = evaluator(OLD_SOURCE)
        assert new(session, declaration(), installed=installed) == old(old_session, declaration(), installed=installed)
        assert commands == old_commands and labels == old_labels and reads == old_reads
        assert reads == ([] if installed else ["original-local-launcher"])
        assert labels == ["CPU launcher Bash syntax", "CPU Slurm test-only admission"]
    old_node, new_node = admission_node(OLD_SOURCE), admission_node(SOURCE)
    assert [ast.dump(node) for node in new_node.body[:3]] == [ast.dump(node) for node in old_node.body[:3]]
    assert SOURCE == OLD_SOURCE.replace(ast.get_source_segment(OLD_SOURCE, old_node),
                                        ast.get_source_segment(SOURCE, new_node), 1)


def test_installed_fixed_binding_export_survives_test_only_conversion():
    function, session, commands, labels, reads = evaluator()
    contract = declaration(isolated=True)
    before = list(contract["sbatch_argv"])
    assert function(session, contract, installed=True) == "mock admission passed"
    assert commands[0] == "bash -n " + shlex.quote(LAUNCHER)
    assert shlex.split(commands[1]) == ["sbatch", "--test-only", EXPORT, LAUNCHER]
    assert contract["sbatch_argv"] == before and reads == [] and len(labels) == 2


def test_stdin_admission_keeps_export_but_not_uninstalled_launcher_argument():
    function, session, commands, labels, reads = evaluator()
    assert function(session, declaration(isolated=True), installed=False) == "mock admission passed"
    pipe = "printf %s " + shlex.quote(base64.b64encode(MOCK_LAUNCHER_BYTES).decode("ascii")) + " | base64 -d | "
    assert commands[0] == pipe + "bash -n"
    assert commands[1] == pipe + shlex.join(["sbatch", "--test-only", EXPORT])
    assert reads == ["original-local-launcher"] and len(labels) == 2


def test_syntax_or_slurm_admission_failure_has_no_retry_or_later_call():
    for failing, command_count in (("CPU launcher Bash syntax", 1), ("CPU Slurm test-only admission", 2)):
        function, session, commands, labels, reads = evaluator(failure_label=failing)
        with pytest.raises(RuntimeError, match="mock admission failed"):
            function(session, declaration(isolated=True), installed=True)
        assert len(commands) == command_count and labels[-1] == failing and reads == []
        assert sum(command.startswith("sbatch ") for command in commands) == command_count - 1
