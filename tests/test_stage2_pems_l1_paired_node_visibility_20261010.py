"""Four NEW node literal/function mocks; only memory paths and fake transport."""
import ast
import json
from pathlib import Path
from types import SimpleNamespace


TREE = ast.parse((Path(__file__).resolve().parents[1] / "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py").read_text(encoding="utf-8"))
NODE = ast.literal_eval(next(node.value for node in TREE.body if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == "NODE_AUDIT" for target in node.targets)))
REMOTE_ROOT = "/memory/paired"
PYTHON = "/memory/fixed-runtime/bin/python"
MEMBERS = tuple("code_snapshots/isolated/" + name for name in (
    "scripts/revision/paired.py", "scripts/revision/selection.py", "scripts/revision/os.py",
    "scripts/revision/guard.py", "configs/integration.json", "configs/plan.json",
    "configs/paired_isolation_binding.json", "scripts/revision/launcher.sh"))


class MemoryPath:
    def __init__(self, fixture, name):
        self.fixture, self.name = fixture, str(name)

    def read_text(self):
        self.fixture.reads.append(self.name)
        if self.name == "/proc/meminfo":
            return "MemAvailable: " + str(self.fixture.available_kib) + " kB\n"
        assert self.name == "/proc/loadavg", "scientific/runtime content reads forbidden"
        return str(self.fixture.load) + " 0.0 0.0 1/1 1\n"

    def is_file(self):
        allowed = [PYTHON, *(REMOTE_ROOT + "/" + item for item in MEMBERS)]
        assert self.name in allowed, "retired input/inventory or guessed scientific path forbidden"
        self.fixture.checked.append(self.name)
        return self.name not in self.fixture.missing


class Fixture:
    def __init__(self):
        self.host, self.available_kib, self.load = "node004", 180 * 1024**2, 1.0
        self.missing, self.reads, self.checked = set(), [], []
        self.contract = {"manifest": {"python": PYTHON, "remote_root": REMOTE_ROOT,
            "slurm": {"nodelist": "node004"},
            "node_admission": {"minimum_available_memory_bytes": 176 * 1024**3, "maximum_load_1m": 12.0},
            "snapshot_relative": "must_not_reconstruct_science",
            "source_files": {"scripts/revision/guessed_science.py": "unused"}},
            "plan": {"inputs": {"scientific_requirements": "/forbidden/scientific_input"},
                     "decoder_bundles": [{"runs": [{"prediction_directory": "/forbidden/old_run"}]}]},
            "files": {item: "synthetic original control pin" for item in MEMBERS}}

    def run(self, installed):
        printed = []
        nodes = [node for node in ast.parse(NODE).body if not isinstance(node, (ast.Import, ast.ImportFrom))]
        namespace = {"json": json, "sys": SimpleNamespace(argv=["node", json.dumps(self.contract), "1" if installed else "0"]),
            "socket": SimpleNamespace(gethostname=lambda: self.host), "os": SimpleNamespace(cpu_count=lambda: 192),
            "pathlib": SimpleNamespace(Path=lambda name: MemoryPath(self, name)), "print": printed.append}
        try:
            exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual-node-visibility>", "exec"), namespace)
            code = 0
        except SystemExit as exited:
            code = exited.code
        return code, json.loads(printed[0]) if printed else None


def test_uninstalled_and_installed_scope_is_only_python_and_exact_eight_controls():
    for installed in (False, True):
        fixture = Fixture()
        code, observed = fixture.run(installed)
        assert code == 0 and observed["missing_shared_paths"] == []
        assert fixture.checked == [PYTHON] + ([REMOTE_ROOT + "/" + item for item in MEMBERS] if installed else [])
        assert fixture.reads == ["/proc/meminfo", "/proc/loadavg"]
        assert observed == {"available_memory_bytes": 180 * 1024**3,
                            "load_1m": 1.0, "logical_cpus": 192, "missing_shared_paths": []}


def test_missing_python_or_control_still_holds_with_exact_missing_path():
    for missing, installed in ((PYTHON, False), (REMOTE_ROOT + "/" + MEMBERS[6], True)):
        fixture = Fixture()
        fixture.missing.add(missing)
        code, observed = fixture.run(installed)
        assert code == "CPU memory/load/shared-path admission failed"
        assert observed["missing_shared_paths"] == [missing]


def test_original_host_memory_and_load_holds_remain_unchanged():
    fixture = Fixture()
    fixture.host = "node005"
    code, observed = fixture.run(True)
    assert code == "wrong CPU node" and observed is None
    assert fixture.reads == fixture.checked == []
    for resource in ("memory", "load"):
        fixture = Fixture()
        if resource == "memory":
            fixture.available_kib = 176 * 1024**2 - 1
        else:
            fixture.load = 12.01
        code, observed = fixture.run(True)
        assert code == "CPU memory/load/shared-path admission failed"
        assert observed["missing_shared_paths"] == []


def test_actual_node_command_passes_exact_envelope_and_installed_flag():
    calls = []
    direct = SimpleNamespace(
        python_command=lambda source, *args, environment: calls.append(("python", source, args, environment)) or "synthetic node command",
        Session=SimpleNamespace(wrap_node=lambda node, command: calls.append(("wrap", node, command)) or "synthetic wrapped command"))
    function = next(node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == "node_command")
    namespace = {"direct": direct, "json": json, "NODE_AUDIT": NODE}
    exec(compile(ast.Module(body=[function], type_ignores=[]), "<actual-node-command>", "exec"), namespace)
    fixture = Fixture()
    for installed in (False, True):
        assert namespace["node_command"](fixture.contract, installed=installed) == "synthetic wrapped command"
        source, args, environment = calls[-2][1:]
        assert source == NODE and args == (json.dumps(fixture.contract), "1" if installed else "0")
        assert environment == {"PYTHONDONTWRITEBYTECODE": "1"}
        assert calls[-1] == ("wrap", "node004", "synthetic node command")
