"""Four NEW memory-only REMOTE_COMMON contracts; no entry/helper imports."""
import ast
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest


ENTRY = Path(__file__).resolve().parents[1] / "scripts/revision/submit_stage2_pems_l1_validation_resample_hpc_20261001_via_gpu2.py"
TREE = ast.parse(ENTRY.read_text(encoding="utf-8"))
COMMON = ast.literal_eval(next(node.value for node in TREE.body if isinstance(node, ast.Assign)
    and any(isinstance(target, ast.Name) and target.id == "REMOTE_COMMON" for target in node.targets)))
REMOTE_ROOT = "/memory/paired"
RECEIPTS = REMOTE_ROOT + "/.slurm_submit_intents/stage2_pems_l1_validation_resample"
OUTPUT = REMOTE_ROOT + "/data/paired_output"
MEMBERS = tuple("code_snapshots/isolated/" + name for name in (
    "scripts/revision/paired.py", "scripts/revision/selection.py", "scripts/revision/os.py",
    "scripts/revision/guard.py", "configs/integration.json", "configs/plan.json",
    "configs/paired_isolation_binding.json", "scripts/revision/launcher.sh"))


class MemoryPath:
    def __init__(self, fixture, name):
        self.fixture, self.name = fixture, str(name)

    def __truediv__(self, other):
        return MemoryPath(self.fixture, self.name + "/" + str(other))

    def exists(self):
        return self.name in self.fixture.files or self.name in self.fixture.directories

    def is_dir(self):
        return self.name in self.fixture.directories

    def is_file(self):
        assert self.name in {REMOTE_ROOT + "/" + item for item in MEMBERS}, "accepted input path audit forbidden"
        return self.name in self.fixture.files

    def glob(self, pattern):
        assert self.name == RECEIPTS and pattern == "*.json"
        return [MemoryPath(self.fixture, RECEIPTS + "/prior.json")] if self.fixture.prior else []

    def read_bytes(self):
        assert self.name in self.fixture.files, "accepted input content read forbidden"
        self.fixture.reads.append(self.name)
        return self.fixture.files[self.name]

    def read_text(self):
        pytest.fail("accepted inventory/requirements content reread forbidden")


class Fixture:
    def __init__(self):
        self.files = {REMOTE_ROOT + "/" + item: ("synthetic outer member " + item).encode() for item in MEMBERS}
        self.directories = {REMOTE_ROOT + "/logs"}
        self.prior, self.busy = False, False
        self.reads, self.commands = [], []
        self.contract = {"manifest": {"remote_root": REMOTE_ROOT,
            "slurm": {"nodelist": "node004", "job_name": "s2-pems-l1-paired639",
                      "cpus_per_task": 12, "memory_gib": 176}},
            "plan": {"output_directory": OUTPUT},
            "files": {item: hashlib.sha256(self.files[REMOTE_ROOT + "/" + item]).hexdigest() for item in MEMBERS}}
        nodes = [node for node in ast.parse(COMMON).body if not isinstance(node, (ast.Import, ast.ImportFrom))]
        self.namespace = {"pathlib": SimpleNamespace(Path=lambda name: MemoryPath(self, name)),
            "hashlib": hashlib, "json": json, "subprocess": SimpleNamespace(run=self.run)}
        exec(compile(ast.Module(body=nodes, type_ignores=[]), "<actual-new-remote-common>", "exec"), self.namespace)

    def run(self, args, *, capture_output, text):
        assert capture_output is text is True
        self.commands.append(args)
        if args[:4] == ["squeue", "-h", "-u", "zhengliang01"]:
            stdout = "19399|s2-pems-l1-paired639|RUNNING|node004\n" if self.busy else ""
        elif args[:4] == ["squeue", "-h", "-w", "node004"]:
            stdout = ""
        elif args[:5] == ["sinfo", "-N", "-h", "-n", "node004"]:
            stdout = "node004|idle|192|192793\n"
        else:
            pytest.fail("runtime/scientific subprocess forbidden")
        return SimpleNamespace(returncode=0, stdout=stdout, stderr="")

    def audit(self, require_bundle):
        return self.namespace["remote_audit"](self.contract, require_bundle)


def test_control_admission_never_reads_accepted_inputs_or_probes_login_runtime():
    fixture = Fixture()
    observed = fixture.audit(True)
    assert observed == {"missing_snapshot_files": [], "node_observation": ["node004", "idle", "192", "192793"]}
    assert fixture.reads == [REMOTE_ROOT + "/" + item for item in MEMBERS]
    assert [command[0] for command in fixture.commands] == ["squeue", "squeue", "sinfo"]


def test_installed_binding_and_other_control_byte_mismatch_still_holds():
    for member in (MEMBERS[0], MEMBERS[6]):
        fixture = Fixture()
        fixture.files[REMOTE_ROOT + "/" + member] = b"different synthetic bytes"
        with pytest.raises(RuntimeError, match="installed source differs"):
            fixture.audit(True)
        assert fixture.commands == []


def test_require_bundle_preserves_uninstalled_and_required_control_behavior():
    fixture = Fixture()
    del fixture.files[REMOTE_ROOT + "/" + MEMBERS[6]]
    assert fixture.audit(False)["missing_snapshot_files"] == [MEMBERS[6]]
    fixture.commands.clear()
    with pytest.raises(RuntimeError, match="CPU snapshot is incomplete"):
        fixture.audit(True)
    assert fixture.commands == []


def test_prior_family_output_and_scheduler_controls_still_hold():
    for reason in ("prior", "output", "queue"):
        fixture = Fixture()
        if reason == "prior":
            fixture.prior = True
            fixture.directories.add(RECEIPTS)
            exception, message = fixture.namespace["PriorSubmissionReceipt"], "prior or uncertain"
        elif reason == "output":
            fixture.directories.add(OUTPUT)
            exception, message = RuntimeError, "analysis output already exists"
        else:
            fixture.busy = True
            exception, message = RuntimeError, "paired-analysis queue is nonempty"
        with pytest.raises(exception, match=message):
            fixture.audit(True)
        if reason != "queue":
            assert fixture.reads == fixture.commands == []
        else:
            assert len(fixture.commands) == 1
