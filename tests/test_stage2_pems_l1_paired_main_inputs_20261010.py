"""NEW local main-input/AST contracts; no real binding, worker reads or SSH."""
import argparse
import ast
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


SOURCE_PATH = Path(__file__).resolve().parents[1] / "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
SOURCE = SOURCE_PATH.read_text(encoding="utf-8")
NAMES = {"isolated_remote_envelope", "isolated_main_contract", "main"}
CONTROL_FILES = tuple("scripts/revision/" + name for name in (
    "stage2_pems_l1_paired_isolated_exec_20261001.py",
    "stage2_pems_l1_selection_isolated_exec_20261001.py",
    "stage2_os_isolation_preflight.py", "hpc_compute_guard.py"))
SNAPSHOT = "code_snapshots/synthetic_isolated_snapshot"
LAUNCHER = "scripts/revision/synthetic_isolated_launcher.sh"
REMOTE = "/synthetic/remote"
PIN = "a" * 64


class MemoryPath:
    def __init__(self, name, files, reads):
        self.name, self.files, self.reads = str(name), files, reads

    def __str__(self):
        return self.name

    def __truediv__(self, other):
        return MemoryPath(self.name + "/" + str(other), self.files, self.reads)

    def read_bytes(self):
        self.reads.append(self.name)
        return self.files[self.name]


def synthetic_contract():
    bodies = {relative: b"synthetic outer control" for relative in CONTROL_FILES}
    bodies.update({"configs/integration.json": b"synthetic integration",
                   "configs/plan.json": b"synthetic plan",
                   "configs/binding.json": b"synthetic binding",
                   LAUNCHER: b"synthetic isolated launcher body"})
    launcher = REMOTE + "/" + SNAPSHOT + "/" + LAUNCHER
    return {"state": "PREPARATION_ONLY", "admission_state": "HELD",
            "manifest": {"binding_sha256": PIN}, "plan": {},
            "install_members": tuple({"remote_relative_path": SNAPSHOT + "/" + name,
                                      "body": raw, "sha256": PIN, "mode": 0o644}
                                     for name, raw in bodies.items()),
            "files": {SNAPSHOT + "/" + name: PIN for name in bodies},
            "launcher": launcher,
            "launcher_environment": {"S2_PEMS_PAIRED_BINDING_SHA256": PIN},
            "sbatch_argv": ["sbatch", "--parsable",
                "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + PIN, launcher],
            "allocation_root_bootstrap_provided": False,
            "named_entry_adaptation_complete": False,
            "actual_execution_authorized": False,
            "write_performed": False, "scientific_computation_performed": False}


def extracted_functions():
    tree = ast.parse(SOURCE)
    definitions = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name in NAMES]

    class RemoveMockedImport(ast.NodeTransformer):
        def visit_ImportFrom(self, node):
            return None

    definitions = [RemoveMockedImport().visit(node) for node in definitions]
    return compile(ast.fix_missing_locations(ast.Module(body=definitions, type_ignores=[])),
                   "<actual-paired-main-input-functions>", "exec")


def fixture_namespace():
    reads, imports, builds, printed = [], [], [], []
    files = {"LOCAL/manifest": b"synthetic original manifest",
             "LOCAL/plan": b"synthetic original plan",
             "binding": b'{"synthetic_final_binding":true}',
             "LOCAL/" + LAUNCHER: b"synthetic isolated launcher body"}
    files.update({"LOCAL/" + relative: b"synthetic outer control" for relative in CONTROL_FILES})
    prepared = synthetic_contract()

    def build(*args):
        builds.append(args)
        return deepcopy(prepared)

    namespace = {"Path": lambda name: MemoryPath(name, files, reads),
        "LOCAL_ROOT": MemoryPath("LOCAL", files, reads), "MANIFEST_REL": "manifest", "PLAN_REL": "plan",
        "integration": SimpleNamespace(build_isolated_contract=build,
            preparation=SimpleNamespace(CONTROL_FILES=CONTROL_FILES), SNAPSHOT_REL=SNAPSHOT, LAUNCHER_REL=LAUNCHER),
        "sys": SimpleNamespace(path=SimpleNamespace(insert=lambda position, value: imports.append((position, value)))),
        "SubmissionError": RuntimeError, "deepcopy": deepcopy, "json": json, "argparse": argparse,
        "__doc__": "Synthetic local test", "print": printed.append,
        "Session": lambda: pytest.fail("held main must not construct Session"),
        "local_contract": lambda: pytest.fail("plain fallback forbidden"),
        "install_bundle": lambda *args: pytest.fail("plain installation forbidden")}
    exec(extracted_functions(), namespace)
    return namespace, reads, imports, builds, printed


def test_local_assembly_exact_existing_bytes_envelope_and_unique_launcher_body():
    namespace, reads, imports, builds, _ = fixture_namespace()
    full, envelope, launcher_body = namespace["isolated_main_contract"](namespace["Path"]("binding"))
    assert imports == [(0, "LOCAL")]
    assert reads == ["LOCAL/manifest", "LOCAL/plan", "binding",
                     *("LOCAL/" + item for item in CONTROL_FILES), "LOCAL/" + LAUNCHER]
    assert builds == [(b"synthetic original manifest", b"synthetic original plan",
                       b'{"synthetic_final_binding":true}',
                       {item: b"synthetic outer control" for item in CONTROL_FILES},
                       b"synthetic isolated launcher body")]
    assert len(full["install_members"]) == 8 and launcher_body == b"synthetic isolated launcher body"
    assert "install_members" not in envelope and "synthetic isolated launcher body" not in json.dumps(envelope)
    assert envelope["sbatch_argv"] == full["sbatch_argv"]
    assert envelope["launcher_environment"] == {"S2_PEMS_PAIRED_BINDING_SHA256": PIN}
    assert all(full[name] is False for name in (
        "allocation_root_bootstrap_provided", "named_entry_adaptation_complete", "actual_execution_authorized"))


def test_cli_requires_binding_and_candidate_or_held_contract_stops_before_session():
    namespace, reads, _, builds, printed = fixture_namespace()
    with pytest.raises(SystemExit) as ended:
        namespace["main"]([])
    assert ended.value.code == 2 and reads == builds == []
    for submit in (False, True):
        argv = ["--isolated-binding", "binding"] + (["--submit"] if submit else [])
        assert namespace["main"](argv) == 2
        observed = json.loads(printed[-1])
        assert observed["state"] == "BLOCKED" and "allocation-root authority" in observed["error"]
        assert observed["automatic_retry_forbidden"] is False
    namespace["integration"].build_isolated_contract = lambda *args: (_ for _ in ()).throw(
        ValueError("candidate binding cannot authorize an isolated execution contract"))
    assert namespace["main"](["--isolated-binding", "binding", "--submit"]) == 2
    assert "candidate binding" in json.loads(printed[-1])["error"]


def test_actual_package_bootstrap_precedes_new_helper_import():
    function = next(node for node in ast.parse(SOURCE).body
                    if isinstance(node, ast.FunctionDef) and node.name == "isolated_main_contract")
    bootstrap = next(node for node in function.body if isinstance(node, ast.Expr)
                     and isinstance(node.value, ast.Call))
    imported = next(node for node in function.body if isinstance(node, ast.ImportFrom))
    assert ast.unparse(bootstrap.value) == "sys.path.insert(0, str(LOCAL_ROOT))"
    assert imported.module == "scripts.revision"
    assert imported.names[0].name == "prepare_stage2_pems_l1_paired_slurm_integration_20261006"
    assert bootstrap.lineno < imported.lineno


def test_unreachable_remote_branch_has_explicit_member_envelope_and_launcher_dataflow():
    function = next(node for node in ast.parse(SOURCE).body if isinstance(node, ast.FunctionDef) and node.name == "main")
    calls = [node for node in ast.walk(function) if isinstance(node, ast.Call)]
    named = lambda name: [node for node in calls if isinstance(node.func, ast.Name) and node.func.id == name]
    assert not named("local_contract") and not named("install_bundle")
    assert ast.unparse(named("isolated_main_contract")[0]) == "isolated_main_contract(args.isolated_binding)"
    assert ast.unparse(named("install_isolated_members")[0]) == "install_isolated_members(session, prepared)"
    assert sorted(ast.unparse(node) for node in named("run_audit")) == [
        "run_audit(session, contract, require_bundle=False)", "run_audit(session, contract, require_bundle=True)"]
    assert sorted(ast.unparse(node) for node in named("test_admission")) == [
        "test_admission(session, contract, installed=False, launcher_bytes=launcher_bytes)",
        "test_admission(session, contract, installed=True)"]
    atomic = next(node for node in calls if isinstance(node.func, ast.Attribute)
                  and node.func.attr == "python_command")
    assert ast.unparse(atomic.args[0]) == "ATOMIC_SUBMIT"
    assert ast.unparse(atomic.args[1]) == "json.dumps(contract)"
    assert ast.unparse(named("node_command")[0]) == "node_command(contract, installed=True)"
    attempted_try = next(node for node in function.body if isinstance(node, ast.Try))
    guard = next(node for node in attempted_try.body if isinstance(node, ast.If))
    session = next(node for node in attempted_try.body if isinstance(node, ast.With))
    assert "prepared.get(name) is not True" in ast.unparse(guard.test)
    assert guard.lineno < session.lineno
