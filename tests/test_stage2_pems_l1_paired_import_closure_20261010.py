"""NEW same-entry import contracts; all transport is fake, no science reads."""
import ast
import builtins
from pathlib import Path
import sys
from types import ModuleType, SimpleNamespace

import pytest


ENTRY = Path(__file__).resolve().parents[1] / "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
SOURCE = ENTRY.read_text(encoding="utf-8")
PINNED_MODULE = "dispatch_stage1_v10k_parallel_v3_via_gpu2"


def load_actual_entry(monkeypatch):
    requests, commands = [], []
    transport = ModuleType(PINNED_MODULE)

    class Session:
        def __init__(self):
            pytest.fail("held entry must not construct Session")

        @staticmethod
        def wrap_node(node, command):
            commands.append(("wrap_node", node, command))
            return "synthetic wrapped command"

    transport.Session = Session
    transport.REMOTE_PYTHON = "/synthetic/scomp-py310/bin/python"
    transport.python_command = lambda source, *args, **kwargs: commands.append(
        ("python_command", source, args, kwargs)) or "synthetic python command"
    monkeypatch.setitem(sys.modules, PINNED_MODULE, transport)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    original_import = builtins.__import__

    def import_without_old_science(name, *args, **kwargs):
        requests.append(name)
        assert name not in {"dispatch_stage1_v10k_direct_via_gpu2",
                            "submit_stage1_v10k_slot3_slurm_r3_via_gpu2",
                            "stage1_v10k_parallel_runner_v3"}
        assert not name.startswith(("numpy", "scipy"))
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", import_without_old_science)
    namespace = {"__file__": str(ENTRY), "__name__": "synthetic_paired_import_contract"}
    exec(compile(SOURCE, str(ENTRY), "exec"), namespace)
    return namespace, transport, requests, commands


def test_actual_top_import_and_transport_interfaces_use_only_fake_pinned_module(monkeypatch):
    namespace, transport, requests, commands = load_actual_entry(monkeypatch)
    assert namespace["direct"] is transport and namespace["Session"] is transport.Session
    assert namespace["REMOTE_PYTHON"] == transport.REMOTE_PYTHON
    assert requests.count(PINNED_MODULE) == 1 and "stage1_submit" not in namespace
    assert namespace["node_command"]({"manifest": {}, "plan": {}}, installed=False) == "synthetic wrapped command"
    assert commands[0][0] == "python_command"
    assert commands[0][3] == {"environment": {"PYTHONDONTWRITEBYTECODE": "1"}}
    assert commands[1] == ("wrap_node", "node004", "synthetic python command")


def test_install_literal_is_lazy_exact_ast_only_and_both_interfaces_reuse_it(monkeypatch):
    namespace, _, requests, _ = load_actual_entry(monkeypatch)
    reads = []
    fixture = 'import numpy\nINSTALL_FILE = r"unchanged synthetic install literal"\nraise RuntimeError("must not execute")\n'

    class LocalSource:
        def __truediv__(self, relative):
            assert relative == "scripts/revision/submit_stage1_v10k_slot3_slurm_r3_via_gpu2.py"
            return self

        def read_text(self, *, encoding):
            reads.append(encoding)
            return fixture

    namespace["LOCAL_ROOT"] = LocalSource()
    assert namespace["install_file_literal"]() == "unchanged synthetic install literal"
    assert reads == ["utf-8"] and "numpy" not in requests
    for name in ("install_bundle", "install_isolated_members"):
        function = next(node for node in ast.parse(SOURCE).body
                        if isinstance(node, ast.FunctionDef) and node.name == name)
        assigned = next(node for node in function.body if isinstance(node, ast.Assign)
                        and any(isinstance(target, ast.Name) and target.id == "install_source" for target in node.targets))
        assert ast.unparse(assigned.value) == "install_file_literal()"
        command = next(node for node in ast.walk(function) if isinstance(node, ast.Call)
                       and isinstance(node.func, ast.Attribute) and node.func.attr == "python_command")
        assert ast.unparse(command.args[0]) == "install_source"


def test_parser_preserves_original_strip_job_group_and_value_error(monkeypatch):
    namespace, _, _, _ = load_actual_entry(monkeypatch)
    parse = namespace["parse_job_id"]
    for text, expected in [("19347", "19347"), (" 19347;cluster-1 \n", "19347"), ("9;node.a_b", "9")]:
        assert parse(text) == expected
    for text in ("", "0", "19347 extra", "19347;"):
        with pytest.raises(ValueError) as failed:
            parse(text)
        assert str(failed.value) == f"unparseable sbatch --parsable output: {text!r}"


def test_existing_false_authority_still_holds_main_before_session(monkeypatch, capsys):
    namespace, _, _, commands = load_actual_entry(monkeypatch)
    held = {"allocation_root_bootstrap_provided": False,
            "named_entry_adaptation_complete": False, "actual_execution_authorized": False}
    namespace["isolated_main_contract"] = lambda binding: (held, {}, b"synthetic launcher")
    for submit in (False, True):
        argv = ["--isolated-binding", "synthetic_binding.json"] + (["--submit"] if submit else [])
        assert namespace["main"](argv) == 2
        report = namespace["json"].loads(capsys.readouterr().out)
        assert report["state"] == "BLOCKED" and "allocation-root authority" in report["error"]
    assert commands == []
