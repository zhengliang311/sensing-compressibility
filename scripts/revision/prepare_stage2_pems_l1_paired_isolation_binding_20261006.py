"""Pure-memory paired binding candidate; never an acceptance or execution grant.

accepted_runs is a caller declaration: each item has prediction_directory,
inventory_bytes and metadata_bytes (original basename -> original JSON bytes).
observed_files uses the existing isolated-exec seven-field file record schema.
No scientific acceptance record is generated or independently verified here.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import PurePosixPath

from scripts.revision import stage2_pems_l1_paired_isolated_exec_20261001 as paired
from scripts.revision import stage2_validation_curve_resample_bundle as metadata_contract

ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
BUDGETS = (19, 47, 73, 94, 109, 140, 145, 181, 187, 218, 281, 290, 435, 468, 580, 655)
DECODER_SEEDS = (("train_only_sample_lmmse", (0,)), ("train_only_laplacian_tikhonov", (0,)),
                 ("true_none", tuple(range(5))), ("spectral_only", tuple(range(5))),
                 ("train_only_graph_support", tuple(range(5))))
RESAMPLING = dict(scheme="paired_spatiotemporal_block_bootstrap", replicate_count=639,
                  root_seed=20260912, time_block_length=288,
                  definition_source="existing_scientific_requirements_unchanged")
INPUTS = dict(service_manifest=ROOT + "/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_manifest.json",
              service_binding=ROOT + "/data/stage2_pems_l1_stage1_guided_service_py310_r1/service_binding.json",
              scientific_requirements=ROOT + "/data/stage2_pems_l1_scientific_requirements_formal_20260913_r2/scientific_requirements.json")
CONTROL_FILES = tuple("scripts/revision/" + name for name in (
    "stage2_pems_l1_paired_isolated_exec_20261001.py",
    "stage2_pems_l1_selection_isolated_exec_20261001.py",
    "stage2_os_isolation_preflight.py", "hpc_compute_guard.py"))


class PreparationError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise PreparationError(message)


def _run_directory(decoder, seed):
    if decoder == "train_only_sample_lmmse":
        suffix = "stage2_pems_l1_sample_lmmse_predictions_formal_20260912_r1"
    elif decoder == "train_only_laplacian_tikhonov":
        suffix = "stage2_pems_l1_graph_signal_predictions_formal_20260913_r2"
    else:
        date = (("20260929_r3" if seed < 2 else "20260930_extension") if decoder == "train_only_graph_support"
                else ("20260923_r1" if seed == 0 else "20260930_baseline_extension"))
        suffix = f"stage2_pems_l1_transformer_all_{decoder}_seed{seed}_formal_{date}"
    return ROOT + "/data/" + suffix


def _plan_runs(plan):
    _require(plan.get("formal_budget_ks") == list(BUDGETS) and plan.get("resampling") == RESAMPLING
             and plan.get("inputs") == INPUTS
             and plan.get("output_directory") == ROOT + "/data/stage2_pems_l1_validation_resample_formal_20260930_r1",
             "fixed paired scientific design differs")
    bundles = plan.get("decoder_bundles", [])
    _require(len(bundles) == 5, "the five frozen decoder bundles are required")
    runs = []
    for bundle, (decoder, seeds) in zip(bundles, DECODER_SEEDS):
        stochasticity = "deterministic_single_run" if len(seeds) == 1 else "stochastic_fixed_seed_ensemble"
        _require(bundle.get("decoder_id") == decoder and bundle.get("model_seeds") == list(seeds)
                 and bundle.get("decoder_stochasticity") == stochasticity,
                 "decoder stochasticity or canonical model seeds differ")
        entries = bundle.get("runs", [])
        _require([run.get("model_seed") for run in entries] == list(seeds), "frozen run seeds differ")
        for run, seed in zip(entries, seeds):
            directory = _run_directory(decoder, seed)
            _require(run.get("prediction_directory") == directory, "frozen prediction directory differs")
            runs.append((directory, decoder, seed))
    return runs


def _json_bytes(raw, label):
    _require(type(raw) is bytes and bool(raw), label + " requires original JSON bytes")
    try:
        value = json.loads(raw)
        canonical = metadata_contract.canonical_json_bytes(value)
    except (ValueError, TypeError) as exc:
        raise PreparationError(label + " JSON is invalid") from exc
    _require(raw == canonical, label + " original canonical bytes differ")
    return value


def _child_name(value):
    _require(type(value) is str and value not in ("", ".", "..") and PurePosixPath(value).name == value,
             "prediction record requires its original basename")
    return value


def build_paired_binding(plan, accepted_runs, observed_files, reviewed_scope, control_sources):
    """Map supplied identities without I/O, producer calls or scientific acceptance."""
    runs = _plan_runs(plan)
    directories = [directory for directory, _, _ in runs]
    _require(type(accepted_runs) in (list, tuple) and len(accepted_runs) == 17,
             "the caller must explicitly supply all 17 declared accepted runs")
    declared = {run["prediction_directory"]: run for run in accepted_runs}
    _require(len(declared) == 17 and set(declared) == set(directories), "declared accepted run scope differs")
    _require(reviewed_scope.get("accepted_prediction_directories") == directories,
             "explicit reviewed run scope must follow the frozen 17-run order")
    _require(reviewed_scope.get("runtime_file_closure_reviewed") is True
             and reviewed_scope.get("input_file_closure_reviewed") is True
             and reviewed_scope.get("runtime_source_root") == paired.PY310_ROOT
             and reviewed_scope.get("runtime_python_version") == "3.10",
             "explicit complete existing-py310 runtime and input closure review is required")
    _require(type(control_sources) is dict and set(control_sources) == set(CONTROL_FILES)
             and all(type(value) is bytes and value for value in control_sources.values()),
             "the separate paired/OS primitive/guard control source closure is incomplete")
    _require(type(observed_files) is list and bool(observed_files), "real observed file identities are required")
    files = deepcopy(observed_files)
    by_source = {}
    for record in files:
        _require(type(record) is dict and set(record) == {
            "role", "source_path", "virtual_path", "byte_count", "sha256", "device", "inode"},
            "existing file identity fields are incomplete")
        by_source.setdefault(record["source_path"], []).append(record)
    runtime_paths = reviewed_scope.get("runtime_source_paths")
    _require(type(runtime_paths) is list and bool(runtime_paths)
             and all(type(path) is str for path in runtime_paths)
             and len(runtime_paths) == len(set(runtime_paths))
             and set(runtime_paths) == {record["source_path"] for record in files if record["role"] == "runtime"},
             "observed runtime files differ from the explicitly reviewed complete runtime source set")

    input_sources, original_metadata, virtual_directories = set(), {}, []

    def input_record(source, role, raw=None, digest=None, virtual=None):
        records = by_source.get(source, [])
        _require(len(records) == 1 and records[0]["role"] == role, "missing or ambiguous input file: " + source)
        record = records[0]
        if raw is not None:
            _require(record["byte_count"] == len(raw) and record["sha256"] == hashlib.sha256(raw).hexdigest(),
                     "original metadata bytes differ from observed identity: " + source)
            original_metadata[source] = raw
        if digest is not None:
            _require(record["sha256"] == digest, "inventory file identity differs: " + source)
        if virtual is not None:
            _require(record["virtual_path"] == virtual, "inventory-relative virtual path differs: " + source)
        input_sources.add(source)
        return record

    inputs = {name: input_record(source, "metadata")["virtual_path"] for name, source in INPUTS.items()}
    coordinate_count = 0
    all_coordinates = set()
    for directory, required_decoder, seed in runs:
        run = declared[directory]
        inventory_raw = run.get("inventory_bytes")
        inventory = _json_bytes(inventory_raw, "prediction inventory")
        _require(inventory.get("schema") == "stage2_validation_prediction_artifact_inventory_v1"
                 and type(inventory.get("artifacts")) is list, "original prediction inventory schema differs")
        inventory_record = input_record(directory + "/inventory.json", "metadata", raw=inventory_raw)
        virtual_directory = str(PurePosixPath(inventory_record["virtual_path"]).parent)
        virtual_directories.append(virtual_directory)
        metadata_bytes = run.get("metadata_bytes")
        _require(type(metadata_bytes) is dict, "original per-artifact metadata bytes are required")
        required_coordinates, metadata_names = [], []
        for artifact in inventory["artifacts"]:
            _require(type(artifact) is dict and {
                "artifact_identity_sha256", "k", "metadata_file_sha256", "metadata_path",
                "model_seed", "payload_file_sha256", "payload_path"}.issubset(artifact),
                "original prediction artifact record fields are incomplete")
            _require(all(type(artifact[name]) is str and len(artifact[name]) == 64
                         and all(ch in "0123456789abcdef" for ch in artifact[name])
                         for name in ("artifact_identity_sha256", "metadata_file_sha256", "payload_file_sha256")),
                     "original prediction artifact file identities are incomplete")
            metadata_name = _child_name(artifact.get("metadata_path"))
            payload_name = _child_name(artifact.get("payload_path"))
            raw = metadata_bytes.get(metadata_name)
            metadata = _json_bytes(raw, "prediction metadata")
            _require(metadata.get("schema") == metadata_contract.PREDICTION_ARTIFACT_SCHEMA
                     and metadata.get("partition") == "validation" and metadata.get("scientific_result") is True
                     and metadata.get("artifact_identity_sha256") == artifact.get("artifact_identity_sha256")
                     and metadata.get("k") == artifact.get("k") and metadata.get("model_seed") == artifact.get("model_seed"),
                     "original inventory/metadata coordinate or identity differs")
            decoder, k, model_seed = metadata.get("decoder_id"), metadata.get("k"), metadata.get("model_seed")
            _require(type(decoder) is str and bool(decoder) and type(k) is int and k >= 0
                     and type(model_seed) is int and model_seed >= 0, "prediction coordinate is incomplete")
            coordinate = (decoder, k, model_seed)
            _require(coordinate not in all_coordinates, "duplicate prediction coordinate")
            all_coordinates.add(coordinate)
            input_record(directory + "/" + metadata_name, "metadata", raw=raw,
                         digest=artifact.get("metadata_file_sha256"), virtual=virtual_directory + "/" + metadata_name)
            input_record(directory + "/" + payload_name, "validation_payload",
                         digest=artifact.get("payload_file_sha256"), virtual=virtual_directory + "/" + payload_name)
            metadata_names.append(metadata_name)
            if decoder == required_decoder:
                required_coordinates.append((k, model_seed))
        _require(set(metadata_bytes) == set(metadata_names) and len(metadata_names) == len(set(metadata_names)),
                 "original per-artifact metadata closure differs")
        _require(sorted(required_coordinates) == [(k, seed) for k in BUDGETS],
                 "the required decoder run is not the exact frozen budget grid")
        coordinate_count += len(required_coordinates)
    _require(coordinate_count == 272, "all 272 required paired coordinates are required")
    _require({record["source_path"] for record in files if record["role"] in {"metadata", "validation_payload"}}
             == input_sources, "input file closure contains an unlisted scientific input")
    inputs["prediction_directories"] = virtual_directories
    candidate = dict(schema=paired.BINDING_SCHEMA, reviewed_for_paired_production=False,
        scientific_acceptance_reconciled=False, runtime_file_closure_reviewed=True, input_file_closure_reviewed=True,
        runtime_source_root=paired.PY310_ROOT, runtime_python_version="3.10", run_uid=paired.RUN_UID, run_gid=paired.RUN_GID,
        python_virtual_path=reviewed_scope.get("python_virtual_path"),
        python_home_virtual_path=reviewed_scope.get("python_home_virtual_path"),
        forbidden_host_paths=deepcopy(reviewed_scope.get("forbidden_host_paths")),
        forbidden_virtual_paths=deepcopy(reviewed_scope.get("forbidden_virtual_paths")), files=files, inputs=inputs)
    structural = deepcopy(candidate)
    structural["reviewed_for_paired_production"] = True  # Structural validation only; never returned as reviewed.
    paired.validate_binding(structural)
    return dict(state="PREPARATION_ONLY", candidate_binding=candidate,
        candidate_bytes=metadata_contract.canonical_json_bytes(candidate), control_sources=deepcopy(control_sources),
        original_metadata_bytes=original_metadata, declared_accepted_prediction_directories=directories,
        existing_evidence_reference=deepcopy(reviewed_scope.get("existing_evidence_reference")),
        required_coordinate_count=coordinate_count, scientific_acceptance_reconciled=False,
        reviewed_for_paired_production=False, scientific_computation_performed=False, write_performed=False,
        remaining_requirements=["independently reconcile both execution logs and real terminal evidence for all 17 runs",
            "independent final review of actual scientific/runtime/input/control file bindings",
            "allocation-local administrator root authority and real named-entry Slurm integration"])
