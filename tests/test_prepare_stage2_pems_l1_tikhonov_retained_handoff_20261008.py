"""New metadata mapping contracts only; no file, array, hash or runtime access."""

import copy
import json

import pytest

from scripts.revision import prepare_stage2_pems_l1_tikhonov_retained_handoff_20261008 as prep


def identity(role, source, virtual, size=100):
    return {"role": role, "source_path": source, "virtual_path": virtual, "byte_count": size,
            "sha256": "a" * 64, "device": 1, "inode": 2}


@pytest.fixture
def case():
    inventory = {"status": "RETAINED_INPUT_FILES_PUBLISHED_NOT_REVIEWED", "inventory_published_last": True,
                 "k": 2, "selected_node_indices": [934, 933], "time_count": 3,
                 "files": [{"path": name, "shape": [3] if name == "timestamps_us.npy" else [3, 2],
                            "dtype": dtype, "bytes": 100} for name, dtype in
                           (("selected_flow.npy", "<f8"), ("selected_observation_mask.npy", "|b1"), ("timestamps_us.npy", "<i8"))]}
    release = {"status": "RELEASED_NOT_REVIEWED", "retained_directory": "/private-release/scope/output/retained"}
    observed = [identity("retained_input", release["retained_directory"] + "/" + name, virtual)
                for virtual, name in prep.RETAINED_INPUTS.items()]
    files = [identity("code", "/sources/" + name, "/scope/code/scripts/revision/" + name) for name in sorted(prep.CODE_FILES)]
    files += [identity(role, "/frozen/" + virtual.removeprefix("/scope/decoder/"), virtual)
              for virtual, role in prep.STATIC_INPUTS.items()]
    files += [identity("runtime", prep.RUNTIME_ROOT + "/bin/python", "/scope/runtime/bin/python"),
              identity("runtime", "/lib64/ld-linux.so", "/lib64/ld-linux.so")]
    static = {"files": files, "python_virtual_path": "/scope/runtime/bin/python",
              "runtime_source_root": prep.RUNTIME_ROOT, "runtime_python_version": "mock-direct-python",
              "runtime_numpy_version": "mock-direct-numpy", "allocation_cpu_threads": 3,
              "reviewed_for_tikhonov_production": True, "input_file_closure_reviewed": True,
              "source_file_closure_reviewed": True, "accepted_models_bound": True,
              "original_static_bytes": b"unchanged-static-bytes", "operator_note": {"unchanged": [1, 2]}}
    return release, inventory, observed, static


def build(case):
    release, inventory, observed, static = case
    return prep.build_post_release_decoder_candidate(release, json.dumps(inventory).encode(), observed, static)


def test_exact_fixed_candidate_with_false_final_reviews(case):
    result = build(case)
    candidate = result["candidate"]
    assert len(prep.CODE_FILES) == len(prep.STATIC_INPUTS) == 6
    assert len(candidate["files"]) == len(case[3]["files"]) + 3 and candidate["files"][-3:] == case[2]
    assert candidate["reviewed_for_tikhonov_production"] is candidate["input_file_closure_reviewed"] is False
    assert candidate["source_file_closure_reviewed"] is True and candidate["accepted_models_bound"] is True
    assert candidate["original_static_bytes"] is case[3]["original_static_bytes"]
    assert result["preparation_record"]["state"] == "PREPARATION_ONLY"
    assert result["preparation_record"]["scientific_execution_authorized"] is False
    assert "graph/lambda/model/runtime" in result["preparation_record"]["remaining_review"]


def test_original_bytes_and_supplied_metadata_preserved_without_mutation(case):
    before = copy.deepcopy(case)
    body = json.dumps(case[1], indent=2).encode() + b"\n"
    result = prep.build_post_release_decoder_candidate(case[0], body, case[2], case[3])
    assert result["original_inventory_bytes"] is body and case == before
    result["candidate"]["files"][-1]["byte_count"] = 1
    result["candidate"]["operator_note"]["unchanged"].append(3)
    assert case == before


@pytest.mark.parametrize("change", ["status", "wait_schema", "relative"])
def test_original_release_return_only_no_completion_certificate(case, change):
    if change == "status": case[0]["status"] = "COMPLETED"
    elif change == "wait_schema": case[0]["wait_success"] = True
    else: case[0]["retained_directory"] = "relative/path"
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["status", "last", "k_bool", "prefix_float", "prefix_duplicate", "time_bool", "shape", "dtype", "zero_bytes", "duplicate_name", "missing"])
def test_original_inventory_mapping_fields_hold(case, change):
    inventory = case[1]
    if change == "status": inventory["status"] = "accepted"
    elif change == "last": inventory["inventory_published_last"] = False
    elif change == "k_bool": inventory["k"] = True
    elif change == "prefix_float": inventory["selected_node_indices"][0] = 934.5
    elif change == "prefix_duplicate": inventory["selected_node_indices"] = [934, 934]
    elif change == "time_bool": inventory["time_count"] = True
    elif change == "shape": inventory["files"][0]["shape"] = [3, 935]
    elif change == "dtype": inventory["files"][0]["dtype"] = "<f4"
    elif change == "zero_bytes": inventory["files"][0]["bytes"] = 0
    elif change == "duplicate_name": inventory["files"][1]["path"] = inventory["files"][0]["path"]
    else: inventory["files"].pop()
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("body", ["not immutable bytes", b"invalid-json", b"[]"])
def test_invalid_original_inventory_bytes_hold(case, body):
    with pytest.raises(prep.RetainedHandoffError):
        prep.build_post_release_decoder_candidate(case[0], body, case[2], case[3])


@pytest.mark.parametrize("change", ["missing", "source", "byte_count", "role", "virtual", "duplicate", "fields", "identity"])
def test_observed_identity_matches_exact_release_source_and_existing_protocol(case, change):
    records = case[2]
    if change == "missing": records.pop()
    elif change == "source": records[0]["source_path"] = "/different/selected_flow.npy"
    elif change == "byte_count": records[0]["byte_count"] = 101
    elif change == "role": records[0]["role"] = "runtime"
    elif change == "virtual": records[0]["virtual_path"] = "/scope/decoder/future_target_flow.npy"
    elif change == "duplicate": records[1] = copy.deepcopy(records[0])
    elif change == "fields": records[0]["reviewed"] = True
    else: records[0]["sha256"] = "not-observed"
    with pytest.raises(prep.RetainedHandoffError): build(case)


@pytest.mark.parametrize("change", ["placeholder", "missing_code", "missing_lambda", "missing_graph", "duplicate",
                                  "old_lmmse_code", "full_future", "runtime_overlap", "borrowed_python", "missing_version"])
def test_static_tikhonov_closure_without_placeholder_or_borrowed_assets(case, change):
    static, files = case[3], case[3]["files"]
    if change == "placeholder": files.append(copy.deepcopy(case[2][0]))
    elif change == "missing_code": files.pop(0)
    elif change == "missing_lambda": files[:] = [record for record in files if record["role"] != "published_lambda_diagnostics"]
    elif change == "missing_graph": files[:] = [record for record in files if record["role"] != "normalized_laplacian"]
    elif change == "duplicate": files.append(copy.deepcopy(files[0]))
    elif change == "old_lmmse_code": files.append(identity("code", "/source/lmmse.py", "/scope/code/scripts/revision/stage2_pems_l1_frozen_lmmse_20261008.py"))
    elif change == "full_future": files.append(identity("normalized_laplacian", "/raw/truth.npy", "/scope/decoder/future_target_flow.npy"))
    elif change == "runtime_overlap": files.append(identity("runtime", "/lib/file", "/scope/decoder/anything"))
    elif change == "borrowed_python": files[-2]["source_path"] = "/other/environment/bin/python"
    else: static["runtime_numpy_version"] = ""
    with pytest.raises(prep.RetainedHandoffError): build(case)
