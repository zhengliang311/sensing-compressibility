"""Mock byte contracts: each rejection prevents future installation/submission.

The True review flags below are synthetic interface fixtures, never real
scientific acceptance. Only the newly created launcher is read from disk.
"""

from copy import deepcopy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.revision import prepare_stage2_pems_l1_paired_slurm_integration_20261006 as integration


def raw(value):
    return integration.preparation.metadata_contract.canonical_json_bytes(value)


@pytest.fixture
def inputs():
    preparation, paired = integration.preparation, integration.paired
    plan = dict(formal_budget_ks=list(preparation.BUDGETS), resampling=deepcopy(preparation.RESAMPLING),
        inputs=deepcopy(preparation.INPUTS), output_directory=integration.OUTPUT_DIRECTORY, decoder_bundles=[])
    original = dict(schema="stage2_pems_l1_validation_resample_hpc_entry_v1", attempt_id=integration.ORIGINAL_ATTEMPT_ID,
        remote_root=integration.ROOT, snapshot_relative="code_snapshots/" + integration.ORIGINAL_ATTEMPT_ID,
        python=paired.PY310_ROOT + "/bin/python", worker_module=paired.WORKER_MODULE,
        preparation_plan_relative=integration.PLAN_REL, source_files={"scripts/revision/" + name: digest for name, digest in paired.CODE_IDENTITIES.items()},
        slurm=deepcopy(integration.SLURM), node_admission=deepcopy(integration.NODE_ADMISSION),
        process_memory_limit_bytes=paired.PROCESS_MEMORY_LIMIT_BYTES)
    files = []

    def file(role, source, virtual, digest="a" * 64):
        files.append(dict(role=role, source_path=source, virtual_path=virtual, byte_count=64,
                          sha256=digest, device=7, inode=len(files) + 1))

    for name, digest in paired.CODE_IDENTITIES.items():
        file("code", integration.ROOT + "/scripts/revision/" + name, "/scope/code/scripts/revision/" + name, digest)
    file("runtime", paired.PY310_ROOT + "/bin/python", "/runtime/bin/python")
    bound_inputs = {}
    for name, source in plan["inputs"].items():
        bound_inputs[name] = "/scope/inputs/" + name + ".json"
        file("metadata", source, bound_inputs[name])
    directories = []
    for decoder, seeds in preparation.DECODER_SEEDS:
        bundle = dict(decoder_id=decoder, model_seeds=list(seeds), decoder_stochasticity=
            "deterministic_single_run" if len(seeds) == 1 else "stochastic_fixed_seed_ensemble", runs=[])
        for seed in seeds:
            directory = preparation._run_directory(decoder, seed)
            bundle["runs"].append(dict(model_seed=seed, prediction_directory=directory))
            virtual = f"/scope/inputs/run{len(directories):02d}"
            directories.append(virtual)
            file("metadata", directory + "/inventory.json", virtual + "/inventory.json")
            for k in preparation.BUDGETS:
                stem = f"{decoder}_{k}_{seed}"
                file("metadata", directory + "/" + stem + ".json", virtual + "/" + stem + ".json")
                file("validation_payload", directory + "/" + stem + ".npz", virtual + "/" + stem + ".npz")
        plan["decoder_bundles"].append(bundle)
    bound_inputs["prediction_directories"] = directories
    binding = dict(schema=paired.BINDING_SCHEMA, reviewed_for_paired_production=True,
        scientific_acceptance_reconciled=True, runtime_file_closure_reviewed=True, input_file_closure_reviewed=True,
        runtime_source_root=paired.PY310_ROOT, runtime_python_version="3.10", run_uid=1004, run_gid=1008,
        python_virtual_path="/runtime/bin/python", python_home_virtual_path="/runtime", inputs=bound_inputs, files=files,
        forbidden_host_paths=[integration.ROOT + "/data/training"], forbidden_virtual_paths=["/scope/inputs/training"])
    controls = {name: b"# synthetic control byte fixture\n" for name in preparation.CONTROL_FILES}
    launcher = (Path(__file__).resolve().parents[1] / integration.LAUNCHER_REL).read_bytes()
    return raw(original), raw(plan), raw(binding), controls, launcher


def test_eight_members_preserve_bytes_separate_controls_and_hold_actual_execution(inputs):
    """Detect bundle rewriting or implicit authority; retain HOLD rather than dispatch."""
    before = deepcopy(inputs)
    contract = integration.build_isolated_contract(*inputs)
    assert contract["state"] == "PREPARATION_ONLY" and contract["actual_execution_authorized"] is False
    assert contract["allocation_root_bootstrap_provided"] is contract["named_entry_adaptation_complete"] is False
    assert contract["write_performed"] is contract["scientific_computation_performed"] is False
    assert len(contract["install_members"]) == 8 and len(contract["manifest"]["source_files"]) == 4
    assert len(contract["manifest"]["scientific_source_files"]) == 5
    members = {member["remote_relative_path"]: member for member in contract["install_members"]}
    assert members[integration.SNAPSHOT_REL + "/" + integration.PLAN_REL]["body"] == inputs[1]
    assert members[integration.SNAPSHOT_REL + "/" + integration.BINDING_REL]["body"] == inputs[2]
    assert members[integration.SNAPSHOT_REL + "/" + integration.LAUNCHER_REL]["mode"] == 0o755
    assert contract["original_manifest_bytes"] == inputs[0] and inputs == before
    assert all(integration.ORIGINAL_ATTEMPT_ID not in name for name in members)
    assert all(member["sha256"] == hashlib.sha256(member["body"]).hexdigest() for member in members.values())
    assert contract["manifest"]["submission_family"] == integration.SUBMISSION_FAMILY


def test_direct_module_launcher_parameters_and_original_resources(inputs):
    """Detect package-path/resource drift; reject or hold instead of using plain worker."""
    contract = integration.build_isolated_contract(*inputs)
    launcher = inputs[4].decode()
    assert 'cd "$CONTROL"' in launcher and '-m ' + integration.MODULE in launcher
    assert "sudo" not in launcher and integration.paired.WORKER_MODULE not in launcher
    assert launcher.index('[[ "$(hostname -s)" == "node004" ]]') < launcher.index('exec "$PYTHON"')
    assert contract["manifest"]["process_memory_limit_bytes"] == 171798691840
    assert contract["manifest"]["slurm"] == integration.SLURM
    assert contract["manifest"]["private_root"] == integration.PRIVATE_ROOT
    assert contract["manifest"]["output_directory"] == integration.OUTPUT_DIRECTORY
    digest = hashlib.sha256(inputs[2]).hexdigest()
    assert contract["sbatch_argv"] == ["sbatch", "--parsable", "--export=ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + digest, contract["launcher"]]


@pytest.mark.parametrize("field", ["reviewed_for_paired_production", "scientific_acceptance_reconciled",
                                   "runtime_file_closure_reviewed", "input_file_closure_reviewed"])
def test_candidate_or_incomplete_review_never_becomes_final_binding(inputs, field):
    """Detect absent caller review; no contract and no flag promotion."""
    binding = json.loads(inputs[2])
    binding[field] = False
    changed = list(inputs)
    changed[2] = raw(binding)
    with pytest.raises((integration.IntegrationPreparationError, integration.paired.PairedIsolationError)):
        integration.build_isolated_contract(*changed)
    assert binding[field] is False


@pytest.mark.parametrize("change", ["directory", "input", "relative_name", "science_source", "runtime"])
def test_real_binding_source_scope_and_original_closure_cannot_drift(inputs, change):
    """Detect wrong host object/closure; prevent installing a misbound contract."""
    binding = json.loads(inputs[2])
    if change == "directory":
        next(record for record in binding["files"] if record["virtual_path"] == "/scope/inputs/run00/inventory.json")["source_path"] = "/wrong/inventory.json"
    elif change == "input":
        next(record for record in binding["files"] if record["virtual_path"] == binding["inputs"]["service_binding"])["source_path"] = "/wrong/service_binding.json"
    elif change == "relative_name":
        next(record for record in binding["files"] if record["role"] == "validation_payload")["source_path"] += ".npz"
    elif change == "science_source": binding["files"][0]["sha256"] = "f" * 64
    else: binding["runtime_source_root"] = "/new/selector/runtime"
    changed = list(inputs)
    changed[2] = raw(binding)
    with pytest.raises((integration.IntegrationPreparationError, integration.paired.PairedIsolationError)):
        integration.build_isolated_contract(*changed)


@pytest.mark.parametrize("change", ["old_science", "resources", "grid", "control", "launcher", "bootstrap"])
def test_original_settings_and_real_control_members_are_required(inputs, change):
    """Detect unsupported bytes or parameters; reject instead of adding fallback/authority."""
    changed = list(deepcopy(inputs))
    if change in ("old_science", "resources"):
        original = json.loads(changed[0])
        if change == "old_science": original["source_files"].pop(next(iter(original["source_files"])))
        else: original["slurm"]["memory_gib"] = 192
        changed[0] = raw(original)
    elif change == "grid":
        plan = json.loads(changed[1])
        plan["formal_budget_ks"].pop()
        changed[1] = raw(plan)
    elif change == "control": changed[3].pop("scripts/revision/stage2_os_isolation_preflight.py")
    elif change == "launcher": changed[4] = changed[4].replace(b'cd "$CONTROL"', b'cd "$ROOT"')
    else: changed[4] += b"\nsudo forbidden-bootstrap\n"
    with pytest.raises((integration.IntegrationPreparationError, integration.preparation.PreparationError)):
        integration.build_isolated_contract(*changed)


def test_helper_has_no_file_transport_namespace_or_producer_actions(inputs, monkeypatch):
    """Detect accidental preparation execution; fail without creating any attempt."""
    def forbidden(*_args, **_kwargs): pytest.fail("unexpected I/O, namespace or producer")
    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "read_bytes", forbidden)
    monkeypatch.setattr(Path, "read_text", forbidden)
    monkeypatch.setattr(integration.paired, "execute", forbidden)
    monkeypatch.setattr(integration.paired, "launch_child", forbidden)
    monkeypatch.setattr(integration.paired, "producer_command", forbidden)
    assert integration.build_isolated_contract(*inputs)["actual_execution_authorized"] is False
