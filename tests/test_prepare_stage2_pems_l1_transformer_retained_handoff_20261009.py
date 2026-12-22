"""New pure metadata mapping only; source pins and identities are synthetic."""

import builtins
import copy
import importlib
import json
from pathlib import Path

import pytest

from scripts.revision import prepare_stage2_pems_l1_transformer_retained_handoff_20261009 as prep


def identity(role, source, virtual, size=100, pin="a" * 64):
    return {"role": role, "source_path": source, "virtual_path": virtual, "byte_count": size,
            "sha256": pin, "device": 1, "inode": 2}


@pytest.fixture
def case():
    pins = {path: f"{index:064x}" for index, path in enumerate(sorted(prep.R3_CODE_FILES), 1)}
    config = {"schema": "stage2_pems_l1_transformer_graph_bmm_source_config_v1",
              "attempt_id": prep.R3_ID, "snapshot_relative": "code_snapshots/" + prep.R3_ID,
              "python": prep.RUNTIME_ROOT + "/bin/python",
              "runtime": {"torch": "2.5.1+cu121", "cuda": "12.1", "weights_only": True},
              "code": {"worker": prep.WORKER_RELATIVE, "entrypoint": prep.WORKER_RELATIVE, "files": pins}}
    inventory = {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", "inventory_published_last": True,
                 "k": 2, "selected_node_indices": [934, 933], "time_count": 3,
                 "files": [{"path": name, "shape": [3] if name == "timestamps_us.npy" else [3, 2],
                            "dtype": dtype, "bytes": 100} for name, dtype in
                           (("selected_flow.npy", "<f8"), ("selected_observation_mask.npy", "|b1"), ("timestamps_us.npy", "<i8"))]}
    release = {"status": "RELEASED_NOT_REVIEWED", "retained_directory": "/private-release/scope/output/retained"}
    observed = [identity("retained_input", release["retained_directory"] + "/" + name, virtual)
                for virtual, name in prep.RETAINED_INPUTS.items()]
    files = [identity("code", "/sources/" + path, "/scope/code/" + path, pin=pins.get(path, "a" * 64))
             for path in sorted(prep.CODE_FILES)]
    files += [identity(role, "/frozen/" + virtual.removeprefix("/scope/decoder/"), virtual)
              for virtual, role in {**prep.STATIC_INPUTS, **prep.GRAPH_INPUT}.items()]
    files += [identity("runtime", prep.RUNTIME_ROOT + "/bin/python", "/scope/runtime/bin/python"),
              identity("runtime", "/lib64/ld-linux.so", "/lib64/ld-linux.so")]
    static = {"decoder_id": "train_only_graph_support", "files": files,
              "python_virtual_path": "/scope/runtime/bin/python", "runtime_source_root": prep.RUNTIME_ROOT,
              "runtime_python_version": "mock-direct-python", "runtime_numpy_version": "mock-direct-numpy",
              "runtime_torch_version": "2.5.1+cu121", "runtime_cuda_version": "12.1", "runtime_weights_only": True,
              "reviewed_for_transformer_production": True, "input_file_closure_reviewed": True,
              "source_file_closure_reviewed": True, "accepted_models_bound": True,
              "original_static_bytes": b"unchanged-static-bytes", "operator_note": {"unchanged": [1, 2]}}
    return release, inventory, observed, static, config


def build(case):
    release, inventory, observed, static, config = case
    return prep.build_post_release_decoder_candidate(release, json.dumps(inventory).encode(), observed,
                                                     static, json.dumps(config).encode())


@pytest.mark.parametrize("decoder", prep.DECODER_IDS)
def test_exact_sixteen_relative_paths_and_arm_specific_candidate(case, decoder):
    static = case[3]
    static["decoder_id"] = decoder
    if decoder != "train_only_graph_support":
        static["files"][:] = [record for record in static["files"] if record["role"] != "graph_support"]
    result = build(case)
    candidate = result["candidate"]
    assert len(prep.R3_CODE_FILES) == 11 and len(prep.CODE_FILES) == 16 and len(prep.STATIC_INPUTS) == 11
    assert {record["virtual_path"] for record in candidate["files"] if record["role"] == "code"} == {
        "/scope/code/" + relative for relative in prep.CODE_FILES}
    assert {"/scope/code/sensingcompress/__init__.py", "/scope/code/sensingcompress/nn/__init__.py"} <= {
        record["virtual_path"] for record in candidate["files"]}
    assert candidate["files"][-3:] == case[2] and len(candidate["files"]) == len(static["files"]) + 3
    assert candidate["reviewed_for_transformer_production"] is candidate["input_file_closure_reviewed"] is False
    assert candidate["source_file_closure_reviewed"] is candidate["accepted_models_bound"] is True
    record = result["preparation_record"]
    assert record["state"] == "PREPARATION_ONLY" and record["scientific_execution_authorized"] is False
    assert record["runtime_observation_performed"] is record["gpu_device_runtime_mounts_provided"] is False
    assert record["allocation_root_authority_provided"] is False


def test_original_bytes_dicts_and_nested_candidates_not_mutated(case):
    before = copy.deepcopy(case)
    inventory_bytes = json.dumps(case[1], indent=2).encode() + b"\n"
    config_bytes = json.dumps(case[4], indent=4).encode() + b"\n"
    result = prep.build_post_release_decoder_candidate(case[0], inventory_bytes, case[2], case[3], config_bytes)
    assert result["original_inventory_bytes"] is inventory_bytes
    assert result["original_r3_source_config_bytes"] is config_bytes
    assert result["original_release_result"] == case[0] and result["original_release_result"] is not case[0]
    assert result["candidate"]["original_static_bytes"] is case[3]["original_static_bytes"]
    result["candidate"]["files"][-1]["byte_count"] = 1
    result["candidate"]["operator_note"]["unchanged"].append(3)
    result["original_release_result"]["status"] = "changed"
    assert case == before


@pytest.mark.parametrize("change", ["schema", "attempt", "snapshot", "worker", "missing_path", "extra_path", "pin", "weights_type"])
def test_original_r3_scope_and_complete_transitive_pin_set_required(case, change):
    config = case[4]
    if change == "schema": config["schema"] = "other"
    elif change == "attempt": config["attempt_id"] = "old-r2"
    elif change == "snapshot": config["snapshot_relative"] = "code_snapshots/old"
    elif change == "worker": config["code"]["worker"] = "different.py"
    elif change == "missing_path": config["code"]["files"].pop("sensingcompress/__init__.py")
    elif change == "extra_path": config["code"]["files"]["scripts/revision/stage2_train_only_graph_signal_validation.py"] = "a" * 64
    elif change == "pin": config["code"]["files"][prep.WORKER_RELATIVE] = "unobserved"
    else: config["runtime"]["weights_only"] = 1
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["missing_original", "missing_new", "collapsed_init", "wrong_pin", "extra_code", "duplicate"])
def test_exact_full_code_closure_and_existing_source_pins(case, change):
    files = case[3]["files"]
    if change == "missing_original": files[:] = [record for record in files if not record["virtual_path"].endswith("stage2_train_only_sample_lmmse_file_worker.py")]
    elif change == "missing_new": files[:] = [record for record in files if not record["virtual_path"].endswith("hpc_compute_guard.py")]
    elif change == "collapsed_init":
        for record in files:
            if record["virtual_path"] == "/scope/code/sensingcompress/nn/__init__.py": record["virtual_path"] = "/scope/code/sensingcompress/__init__.py"
    elif change == "wrong_pin":
        for record in files:
            if record["virtual_path"] == "/scope/code/" + prep.WORKER_RELATIVE: record["sha256"] = "b" * 64
    elif change == "extra_code": files.append(identity("code", "/sources/wrapper.py", "/scope/code/scripts/revision/wrapper.py"))
    else: files.append(copy.deepcopy(files[0]))
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["missing_seed", "missing_settings", "missing_spectral", "graph_free_graph", "missing_graph", "retained_placeholder", "future_truth", "extra_seed"])
def test_only_exact_static_neural_closure_is_allowed(case, change):
    static, files = case[3], case[3]["files"]
    removed = {"missing_seed": "/scope/decoder/model/seed4.checkpoint.pt",
               "missing_settings": "/scope/decoder/model/inference.json",
               "missing_spectral": "/scope/decoder/graph/spectral_node_features.npy",
               "missing_graph": "/scope/decoder/graph/graph_support.npz"}
    if change in removed: files[:] = [record for record in files if record["virtual_path"] != removed[change]]
    elif change == "graph_free_graph": static["decoder_id"] = "spectral_only"
    elif change == "retained_placeholder": files.append(copy.deepcopy(case[2][0]))
    elif change == "future_truth": files.append(identity("future_input", "/raw/truth.npy", "/scope/decoder/future_target.npy"))
    else: files.append(identity("accepted_checkpoint", "/frozen/seed5.pt", "/scope/decoder/model/seed5.checkpoint.pt"))
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["release_status", "extra_result", "inventory_last", "bool_k", "duplicate_prefix", "unretained_shape", "dtype", "names"])
def test_original_release_and_canonical_retained_inventory_only(case, change):
    inventory = case[1]
    if change == "release_status": case[0]["status"] = "accepted"
    elif change == "extra_result": case[0]["wait_success"] = True
    elif change == "inventory_last": inventory["inventory_published_last"] = False
    elif change == "bool_k": inventory["k"] = True
    elif change == "duplicate_prefix": inventory["selected_node_indices"] = [934, 934]
    elif change == "unretained_shape": inventory["files"][0]["shape"] = [3, 935]
    elif change == "dtype": inventory["files"][0]["dtype"] = "<f4"
    else: inventory["files"][0]["path"] = "unretained_flow.npy"
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["missing", "source", "size", "virtual", "duplicate"])
def test_retained_identity_matches_original_three_outputs(case, change):
    observed = case[2]
    if change == "missing": observed.pop()
    elif change == "source": observed[0]["source_path"] = "/other/selected_flow.npy"
    elif change == "size": observed[0]["byte_count"] = 101
    elif change == "virtual": observed[0]["virtual_path"] = "/scope/decoder/unretained.npy"
    else: observed[1] = copy.deepcopy(observed[0])
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["borrowed_python", "missing_version", "cuda", "weights", "overlap"])
def test_dedicated_runtime_and_original_torch_cuda_binding(case, change):
    static = case[3]
    if change == "borrowed_python": static["files"][-2]["source_path"] = "/other/env/bin/python"
    elif change == "missing_version": static["runtime_numpy_version"] = ""
    elif change == "cuda": static["runtime_cuda_version"] = "other"
    elif change == "weights": static["runtime_weights_only"] = False
    else: static["files"].append(identity("runtime", "/lib/anything", "/scope/decoder/extra"))
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("field,body", [(1, "not bytes"), (1, b"[]"), (4, b"invalid-json")])
def test_original_immutable_json_bytes_required(case, field, body):
    arguments = [case[0], json.dumps(case[1]).encode(), case[2], case[3], json.dumps(case[4]).encode()]
    arguments[field] = body
    with pytest.raises(prep.RetainedHandoffError): prep.build_post_release_decoder_candidate(*arguments)


def test_import_and_constructor_have_no_io_runtime_or_hash_actions(case, monkeypatch):
    original_import = builtins.__import__
    def forbid(*args, **kwargs): raise AssertionError("metadata-only path attempted I/O")
    def stdlib_import(name, *args, **kwargs):
        assert name.split(".")[0] not in {"numpy", "torch", "scipy", "hashlib", "paramiko", "subprocess"}
        return original_import(name, *args, **kwargs)
    monkeypatch.setattr(builtins, "open", forbid)
    monkeypatch.setattr(Path, "read_bytes", forbid)
    monkeypatch.setattr(Path, "write_bytes", forbid)
    monkeypatch.setattr(builtins, "__import__", stdlib_import)
    importlib.reload(prep)
    result = build(case)
    assert result["preparation_record"]["scientific_execution_authorized"] is False
