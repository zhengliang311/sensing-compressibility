"""Only new missing-metadata capture contracts; no server/scientific access."""
import builtins
import datetime
import hashlib
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
import pytest

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data"
NAMES = (
    "stage2_pems_l1_sample_lmmse_predictions_formal_20260912_r1",
    "stage2_pems_l1_graph_signal_predictions_formal_20260913_r2",
    "stage2_pems_l1_transformer_all_true_none_seed0_formal_20260923_r1",
    "stage2_pems_l1_transformer_all_spectral_only_seed0_formal_20260923_r1",
    "stage2_pems_l1_transformer_all_train_only_graph_support_seed0_formal_20260929_r3",
    "stage2_pems_l1_transformer_all_train_only_graph_support_seed1_formal_20260929_r3",
)

def run_scope(problem=None):
    source = json.loads((Path(__file__).resolve().parents[1] /
        "logs/stage2_pems_l1_paired_missing_metadata_scope_20261009_r1.json").read_text(encoding="utf-8"))["remote_source"]
    bodies, request, reads = {}, [], []
    for directory in NAMES:
        artifacts = []
        for k in range(16):
            name = f"budget{k}.json"
            raw = (b"x" * 65536 if problem == "aggregate" else json.dumps({"fixture": k}).encode())
            bodies[f"{ROOT}/{directory}/{name}"] = raw
            artifacts.append({"metadata_path": name, "metadata_file_sha256": hashlib.sha256(raw).hexdigest(),
                              "payload_path": f"budget{k}.npz"})
        inventory = {"schema": "stage2_validation_prediction_artifact_inventory_v1", "artifacts": artifacts}
        bodies[f"{ROOT}/{directory}/inventory.json"] = json.dumps(inventory).encode()
        request.append({"directory": directory, "known_inventory": inventory if directory in NAMES[4:] else None})
    first = request[0]
    if problem == "hash":
        body = json.loads(bodies[f"{ROOT}/{NAMES[0]}/inventory.json"])
        body["artifacts"][0]["metadata_file_sha256"] = "0" * 64
        bodies[f"{ROOT}/{NAMES[0]}/inventory.json"] = json.dumps(body).encode()
    if problem == "duplicate":
        body = json.loads(bodies[f"{ROOT}/{NAMES[0]}/inventory.json"])
        body["artifacts"][1] = body["artifacts"][0]
        bodies[f"{ROOT}/{NAMES[0]}/inventory.json"] = json.dumps(body).encode()
    if problem == "directory":
        first["directory"] = "future_observations"
    class FakePath:
        def __init__(self, name):
            self.name = str(name)
        def __truediv__(self, value):
            return FakePath(str(PurePosixPath(self.name) / value))
        def __str__(self):
            return self.name
        def is_file(self):
            return self.name in bodies
        def stat(self):
            if problem == "missing" and self.name.endswith("budget0.json"):
                raise FileNotFoundError(self.name)
            size = len(bodies[self.name])
            if problem == "oversized" and self.name.endswith("inventory.json"):
                size = 131073
            return SimpleNamespace(st_size=size, st_mtime_ns=1, st_dev=2, st_ino=3)
        def read_bytes(self):
            assert self.name.endswith(".json"), "payload/checkpoint content must never be read"
            reads.append(self.name)
            return bodies[self.name]
    modules = {
        "datetime": datetime, "hashlib": hashlib, "json": json,
        "os": SimpleNamespace(getuid=lambda:1004, getgid=lambda:1008),
        "pathlib": SimpleNamespace(Path=FakePath, PurePosixPath=PurePosixPath),
        "pwd": SimpleNamespace(getpwuid=lambda _:SimpleNamespace(pw_name="zhengliang01")),
        "socket": SimpleNamespace(gethostname=lambda:"zndx"),
        "sys": SimpleNamespace(argv=["mock", json.dumps(request)]),
    }
    imports = dict(vars(builtins))
    imports["__import__"] = lambda name, *_args, **_kwargs: modules[name]
    scope = {"__builtins__": imports}
    exec(compile(source, "<new missing metadata scope>", "exec"), scope)
    return reads

def test_complete_only_missing_original_json_and_no_known_inventory_reread(capsys):
    reads = run_scope()
    result = json.loads(capsys.readouterr().out)
    assert len(result["files"]) == 100
    assert len([name for name in reads if name.endswith("/inventory.json")]) == 4
    assert not any(name == f"{ROOT}/{directory}/inventory.json" for name in reads for directory in NAMES[4:])
    assert result["scientific_acceptance_reaudited"] is False
    assert result["payload_checkpoint_raw_future_contents_read"] is False
    assert result["runtime_import_performed"] is False and result["write_performed"] is False

@pytest.mark.parametrize("problem", ["missing","oversized","hash","duplicate","directory","aggregate"])
def test_actual_capture_holds_on_needed_copy_contract_failure(problem):
    with pytest.raises((RuntimeError,FileNotFoundError)):
        run_scope(problem)
