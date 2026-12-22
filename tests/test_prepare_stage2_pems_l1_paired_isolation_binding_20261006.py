"""Synthetic scalar metadata only; these fixtures are not scientific acceptance."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.revision import prepare_stage2_pems_l1_paired_isolation_binding_20261006 as prepare


def canonical(value):
    return prepare.metadata_contract.canonical_json_bytes(value)


@pytest.fixture
def inputs():
    plan = dict(formal_budget_ks=list(prepare.BUDGETS), resampling=deepcopy(prepare.RESAMPLING),
        inputs=deepcopy(prepare.INPUTS), output_directory=prepare.ROOT + "/data/stage2_pems_l1_validation_resample_formal_20260930_r1",
        decoder_bundles=[])
    accepted, observed = [], []

    def record(role, source, virtual, raw=None, digest=None):
        observed.append(dict(role=role, source_path=source, virtual_path=virtual,
            byte_count=len(raw) if raw is not None else 64,
            sha256=hashlib.sha256(raw).hexdigest() if raw is not None else digest or "a" * 64,
            device=7, inode=len(observed) + 1))

    for name, digest in prepare.paired.CODE_IDENTITIES.items():
        record("code", prepare.ROOT + "/scripts/revision/" + name, "/scope/code/scripts/revision/" + name, digest=digest)
    record("runtime", prepare.paired.PY310_ROOT + "/bin/python", "/runtime/bin/python")
    record("runtime", "/lib64/ld-linux-x86-64.so.2", "/lib64/ld-linux-x86-64.so.2")
    for name, source in prepare.INPUTS.items():
        record("metadata", source, "/scope/inputs/" + name + ".json", raw=b"{}")
    for decoder, seeds in prepare.DECODER_SEEDS:
        bundle = dict(decoder_id=decoder, model_seeds=list(seeds), decoder_stochasticity=
            "deterministic_single_run" if len(seeds) == 1 else "stochastic_fixed_seed_ensemble", runs=[])
        for seed in seeds:
            directory = prepare._run_directory(decoder, seed)
            bundle["runs"].append(dict(model_seed=seed, prediction_directory=directory, status="historical_not_acceptance"))
            virtual = f"/scope/inputs/run{len(accepted):02d}"
            metadata_bytes, artifacts = {}, []
            coordinates = [(decoder, k, seed) for k in prepare.BUDGETS]
            if decoder == "train_only_laplacian_tikhonov":
                coordinates += [("strict_graph_bandlimited_least_squares", k, 0) for k in prepare.BUDGETS[:6]]
            for artifact_decoder, k, model_seed in coordinates:
                stem = f"{artifact_decoder}_{k}_{model_seed}"
                artifact_id = hashlib.sha256(stem.encode()).hexdigest()
                metadata = dict(schema=prepare.metadata_contract.PREDICTION_ARTIFACT_SCHEMA, partition="validation",
                    scientific_result=True, artifact_identity_sha256=artifact_id,
                    decoder_id=artifact_decoder, k=k, model_seed=model_seed)
                raw = canonical(metadata)
                metadata_bytes[stem + ".json"] = raw
                artifacts.append(dict(metadata_path=stem + ".json", payload_path=stem + ".npz", k=k,
                    model_seed=model_seed, artifact_identity_sha256=artifact_id,
                    metadata_file_sha256=hashlib.sha256(raw).hexdigest(), payload_file_sha256="b" * 64))
                record("metadata", directory + "/" + stem + ".json", virtual + "/" + stem + ".json", raw=raw)
                record("validation_payload", directory + "/" + stem + ".npz", virtual + "/" + stem + ".npz", digest="b" * 64)
            inventory = canonical(dict(schema="stage2_validation_prediction_artifact_inventory_v1", artifacts=artifacts))
            record("metadata", directory + "/inventory.json", virtual + "/inventory.json", raw=inventory)
            accepted.append(dict(prediction_directory=directory, inventory_bytes=inventory, metadata_bytes=metadata_bytes))
        plan["decoder_bundles"].append(bundle)
    scope = dict(accepted_prediction_directories=[run["prediction_directory"] for run in accepted],
        runtime_file_closure_reviewed=True, input_file_closure_reviewed=True,
        runtime_source_root=prepare.paired.PY310_ROOT, runtime_python_version="3.10",
        runtime_source_paths=[record["source_path"] for record in observed if record["role"] == "runtime"],
        python_virtual_path="/runtime/bin/python", python_home_virtual_path="/runtime",
        forbidden_host_paths=[prepare.ROOT + "/data/training", prepare.ROOT + "/data/test"],
        forbidden_virtual_paths=["/scope/inputs/training", "/scope/inputs/test"],
        existing_evidence_reference={"caller_supplied": "MOCK_REFERENCE_NOT_VERIFIED"})
    controls = {name: b"# mock control source bytes\n" for name in prepare.CONTROL_FILES}
    return plan, accepted, observed, scope, controls


def test_candidate_never_grants_review_or_scientific_acceptance_and_keeps_mixed_bytes(inputs):
    before = deepcopy(inputs)
    result = prepare.build_paired_binding(*inputs)
    assert result["state"] == "PREPARATION_ONLY" and result["required_coordinate_count"] == 272
    assert result["candidate_binding"]["reviewed_for_paired_production"] is False
    assert result["candidate_binding"]["scientific_acceptance_reconciled"] is False
    assert result["scientific_acceptance_reconciled"] is result["reviewed_for_paired_production"] is False
    assert result["existing_evidence_reference"] == inputs[3]["existing_evidence_reference"]
    assert json.loads(result["candidate_bytes"]) == result["candidate_binding"]
    mixed = inputs[1][1]
    original = result["original_metadata_bytes"][mixed["prediction_directory"] + "/inventory.json"]
    assert original == mixed["inventory_bytes"] and len(json.loads(original)["artifacts"]) == 22
    assert inputs == before
    with pytest.raises(prepare.paired.PairedIsolationError):
        prepare.paired.validate_binding(result["candidate_binding"])


def test_pure_memory_no_file_reads_writes_or_namespace_or_producer(inputs, monkeypatch):
    def forbidden(*_args, **_kwargs): pytest.fail("I/O or scientific execution reached")
    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(prepare.paired, "execute", forbidden)
    monkeypatch.setattr(prepare.paired, "launch_child", forbidden)
    monkeypatch.setattr(prepare.paired, "producer_command", forbidden)
    result = prepare.build_paired_binding(*inputs)
    assert result["write_performed"] is result["scientific_computation_performed"] is False


@pytest.mark.parametrize("field,value", [("replicate_count", 640), ("root_seed", 1), ("time_block_length", 144)])
def test_frozen_resampling_parameters_cannot_change(inputs, field, value):
    inputs[0]["resampling"][field] = value
    with pytest.raises(prepare.PreparationError): prepare.build_paired_binding(*inputs)


@pytest.mark.parametrize("change", ["missing_run", "seed", "budgets", "scope", "missing_metadata", "missing_payload", "metadata_bytes"])
def test_missing_or_mismatched_declared_run_grid_and_input_identity_rejects(inputs, change):
    plan, accepted, observed, scope, _ = inputs
    if change == "missing_run": accepted.pop()
    elif change == "seed": plan["decoder_bundles"][0]["model_seeds"] = [0, 1]
    elif change == "budgets": plan["formal_budget_ks"] = list(prepare.BUDGETS[:-1])
    elif change == "scope": scope["accepted_prediction_directories"].reverse()
    elif change == "missing_metadata": accepted[0]["metadata_bytes"].pop(next(iter(accepted[0]["metadata_bytes"])))
    elif change == "missing_payload": observed.pop(next(i for i, record in enumerate(observed) if record["role"] == "validation_payload"))
    else: accepted[0]["inventory_bytes"] += b"\n"
    with pytest.raises(prepare.PreparationError): prepare.build_paired_binding(*inputs)


@pytest.mark.parametrize("change", ["runtime_review", "input_review", "python_record", "inode", "runtime_identity"])
def test_missing_actual_identity_or_complete_review_rejects(inputs, change):
    _, _, observed, scope, _ = inputs
    if change == "runtime_review": scope["runtime_file_closure_reviewed"] = False
    elif change == "input_review": scope["input_file_closure_reviewed"] = False
    elif change == "python_record": observed[:] = [record for record in observed if record["source_path"] != prepare.paired.PY310_ROOT + "/bin/python"]
    elif change == "inode": observed[0].pop("inode")
    else: scope["runtime_source_root"] = "/new/selector/py313"
    with pytest.raises((prepare.PreparationError, prepare.paired.PairedIsolationError)):
        prepare.build_paired_binding(*inputs)


def test_original_five_scientific_modules_and_separate_controls_are_not_interchangeable(inputs):
    result = prepare.build_paired_binding(*inputs)
    names = {Path(record["virtual_path"]).name for record in result["candidate_binding"]["files"] if record["role"] == "code"}
    assert names == set(prepare.paired.CODE_IDENTITIES) and len(names) == 5
    assert result["control_sources"] == inputs[4]
    assert "scripts/revision/stage2_os_isolation_preflight.py" in result["control_sources"]
    assert "scripts/revision/hpc_compute_guard.py" in result["control_sources"]
    inputs[4].pop(prepare.CONTROL_FILES[0])
    with pytest.raises(prepare.PreparationError): prepare.build_paired_binding(*inputs)


def test_missing_real_outer_primitive_source_is_rejected(inputs):
    inputs[4].pop("scripts/revision/stage2_os_isolation_preflight.py")
    with pytest.raises(prepare.PreparationError, match="control source closure"):
        prepare.build_paired_binding(*inputs)


def test_runtime_review_flag_does_not_hide_missing_reviewed_loader(inputs):
    inputs[2][:] = [record for record in inputs[2] if record["source_path"] != "/lib64/ld-linux-x86-64.so.2"]
    assert inputs[3]["runtime_file_closure_reviewed"] is True
    with pytest.raises(prepare.PreparationError, match="complete runtime source set"):
        prepare.build_paired_binding(*inputs)


def test_output_is_copied_and_old_plan_status_never_supplies_acceptance(inputs):
    result = prepare.build_paired_binding(*inputs)
    result["candidate_binding"]["files"][0]["sha256"] = "f" * 64
    result["existing_evidence_reference"]["caller_supplied"] = "changed"
    assert inputs[2][0]["sha256"] != "f" * 64
    assert inputs[3]["existing_evidence_reference"]["caller_supplied"] == "MOCK_REFERENCE_NOT_VERIFIED"
    inputs[1].clear()
    with pytest.raises(prepare.PreparationError): prepare.build_paired_binding(*inputs)


@pytest.mark.parametrize("change", ["missing_coordinate", "duplicate_coordinate", "missing_file_identity"])
def test_supplied_original_inventory_grid_and_required_identity_are_checked(inputs, change):
    run = inputs[1][0]
    inventory = json.loads(run["inventory_bytes"])
    if change == "missing_coordinate":
        artifact = inventory["artifacts"].pop()
        run["metadata_bytes"].pop(artifact["metadata_path"])
        expected = "exact frozen budget grid"
    elif change == "duplicate_coordinate":
        inventory["artifacts"].append(deepcopy(inventory["artifacts"][0]))
        expected = "duplicate prediction coordinate"
    else:
        inventory["artifacts"][0].pop("payload_file_sha256")
        expected = "record fields are incomplete"
    run["inventory_bytes"] = canonical(inventory)
    observed = next(record for record in inputs[2] if record["source_path"] == run["prediction_directory"] + "/inventory.json")
    observed["byte_count"] = len(run["inventory_bytes"])
    observed["sha256"] = hashlib.sha256(run["inventory_bytes"]).hexdigest()
    with pytest.raises(prepare.PreparationError, match=expected): prepare.build_paired_binding(*inputs)
