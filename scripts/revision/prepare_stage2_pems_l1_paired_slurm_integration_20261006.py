"""In-memory members for a future isolated branch of the existing named entry.

This helper never reviews a binding, supplies root authority, installs files or
submits a job. Rejection means no installable contract is returned. Even a valid
caller-reviewed binding remains held for root authority and named-entry wiring.
"""

from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import PurePosixPath

from scripts.revision import prepare_stage2_pems_l1_paired_isolation_binding_20261006 as preparation

paired = preparation.paired
ROOT = preparation.ROOT
ORIGINAL_ATTEMPT_ID = "stage2_pems_l1_validation_resample_hpc_20261001"
ATTEMPT_ID = "stage2_pems_l1_validation_resample_isolated_hpc_20261006"
SNAPSHOT_REL = "code_snapshots/" + ATTEMPT_ID
CONFIG_REL = "configs/paired_slurm_integration.json"
PLAN_REL = "configs/stage2_pems_l1_validation_resample_plan_20260930.json"
BINDING_REL = "configs/paired_isolation_binding.json"
LAUNCHER_REL = "scripts/revision/launch_" + ATTEMPT_ID + ".sh"
MODULE = "scripts.revision.stage2_pems_l1_paired_isolated_exec_20261001"
PRIVATE_ROOT = ROOT + "/data/stage2_pems_l1_paired_isolation_private_20261006_r1"
OUTPUT_DIRECTORY = ROOT + "/data/stage2_pems_l1_validation_resample_formal_20260930_r1"
SUBMISSION_FAMILY = "stage2_pems_l1_validation_resample"
SLURM = dict(job_name="s2-pems-l1-paired639", partition="cpu", nodelist="node004",
             nodes=1, tasks=1, cpus_per_task=12, memory_gib=176, walltime="2-00:00:00", requeue=False)
NODE_ADMISSION = dict(minimum_available_memory_bytes=176 * 1024**3, maximum_load_1m=12.0,
                      required_slurm_state="idle", required_node_queue_empty=True)


class IntegrationPreparationError(ValueError):
    pass


def _require(condition, message):
    if not condition:
        raise IntegrationPreparationError(message)


def _json(raw, label):
    _require(type(raw) is bytes and bool(raw), label + " original bytes are required")
    value = json.loads(raw)
    _require(type(value) is dict, label + " must be a JSON object")
    return value


def build_isolated_contract(original_manifest_bytes, plan_bytes, final_binding_bytes, control_sources, launcher_bytes):
    """Return eight byte-valued install members and explicit future sbatch argv."""
    original = _json(original_manifest_bytes, "original manifest")
    plan = _json(plan_bytes, "original plan")
    science = {"scripts/revision/" + name: digest for name, digest in paired.CODE_IDENTITIES.items()}
    _require(original.get("schema") == "stage2_pems_l1_validation_resample_hpc_entry_v1"
             and original.get("attempt_id") == ORIGINAL_ATTEMPT_ID and original.get("remote_root") == ROOT
             and original.get("snapshot_relative") == "code_snapshots/" + ORIGINAL_ATTEMPT_ID
             and original.get("python") == paired.PY310_ROOT + "/bin/python"
             and original.get("worker_module") == paired.WORKER_MODULE
             and original.get("preparation_plan_relative") == PLAN_REL
             and original.get("source_files") == science and original.get("slurm") == SLURM
             and original.get("process_memory_limit_bytes") == paired.PROCESS_MEMORY_LIMIT_BYTES
             and original.get("node_admission") == NODE_ADMISSION,
             "original scientific source, runtime or fixed Slurm entry differs")
    runs = preparation._plan_runs(plan)
    binding = _json(final_binding_bytes, "final reviewed binding")
    _require(binding.get("scientific_acceptance_reconciled") is True
             and binding.get("reviewed_for_paired_production") is True,
             "candidate binding cannot authorize an isolated execution contract")
    paired.validate_binding(binding)
    by_virtual = {record["virtual_path"]: record for record in binding["files"]}
    virtual_directories = binding["inputs"]["prediction_directories"]
    directory_mapping = {}
    for (source, _, _), virtual in zip(runs, virtual_directories):
        record = by_virtual[virtual + "/inventory.json"]
        _require(record["source_path"] == source + "/inventory.json", "final accepted run source/order differs")
        directory_mapping[source] = virtual
    for name, source in plan["inputs"].items():
        _require(by_virtual[binding["inputs"][name]]["source_path"] == source,
                 "final input source differs: " + name)
    for record in binding["files"]:
        if record["role"] not in {"metadata", "validation_payload"} or record["source_path"] in plan["inputs"].values():
            continue
        source, virtual = PurePosixPath(record["source_path"]), PurePosixPath(record["virtual_path"])
        _require(str(source.parent) in directory_mapping
                 and str(virtual.parent) == directory_mapping[str(source.parent)] and source.name == virtual.name,
                 "final inventory-relative file mapping differs")
    _require(type(control_sources) is dict and set(control_sources) == set(preparation.CONTROL_FILES)
             and all(type(raw) is bytes and raw for raw in control_sources.values()),
             "separate outer control closure is incomplete")
    _require(type(launcher_bytes) is bytes and bool(launcher_bytes), "new isolated launcher bytes are required")
    launcher = launcher_bytes.decode("utf-8")
    required = ("#SBATCH --job-name=s2-pems-l1-paired639", "#SBATCH --partition=cpu", "#SBATCH --nodelist=node004",
        "#SBATCH --nodes=1", "#SBATCH --ntasks=1", "#SBATCH --cpus-per-task=12", "#SBATCH --mem=176G",
        "#SBATCH --time=2-00:00:00", "#SBATCH --no-requeue", 'cd "$CONTROL"',
        'exec "$PYTHON" -B -s -u -m ' + MODULE,
        '--binding "$BINDING" --expected-binding-sha256 "$S2_PEMS_PAIRED_BINDING_SHA256"',
        '--private-root "$PRIVATE_ROOT" --output-directory "$OUTPUT" --run',
        'readonly CONTROL="$ROOT/' + SNAPSHOT_REL + '"',
        'readonly BINDING="$CONTROL/' + BINDING_REL + '"',
        'readonly PRIVATE_ROOT="' + PRIVATE_ROOT + '"', 'readonly OUTPUT="' + OUTPUT_DIRECTORY + '"',
        'readonly PYTHON=' + original["python"], 'readonly ROOT=' + ROOT,
        ': "${SLURM_JOB_ID:?Slurm allocation is required}"', '[[ "$(hostname -s)" == "node004" ]]')
    _require(all(text in launcher for text in required) and "sudo" not in launcher
             and paired.WORKER_MODULE not in launcher, "launcher must directly enter isolation without bootstrap/fallback")
    control_hashes = {name: hashlib.sha256(raw).hexdigest() for name, raw in control_sources.items()}
    binding_hash = hashlib.sha256(final_binding_bytes).hexdigest()
    manifest = dict(schema="stage2_pems_l1_paired_isolated_slurm_preparation_v1", attempt_id=ATTEMPT_ID,
        remote_root=ROOT, snapshot_relative=SNAPSHOT_REL, python=original["python"], slurm=deepcopy(SLURM),
        node_admission=deepcopy(NODE_ADMISSION), process_memory_limit_bytes=paired.PROCESS_MEMORY_LIMIT_BYTES,
        preparation_plan_relative=PLAN_REL, worker_module=MODULE, source_files=control_hashes,
        scientific_source_files=deepcopy(science), binding_relative_path=SNAPSHOT_REL + "/" + BINDING_REL,
        binding_sha256=binding_hash, private_root=PRIVATE_ROOT, output_directory=OUTPUT_DIRECTORY,
        submission_family=SUBMISSION_FAMILY, allocation_root_bootstrap_provided=False,
        named_entry_adaptation_complete=False)
    bodies = dict(control_sources)
    bodies[CONFIG_REL] = preparation.metadata_contract.canonical_json_bytes(manifest)
    bodies[PLAN_REL] = plan_bytes
    bodies[BINDING_REL] = final_binding_bytes
    bodies[LAUNCHER_REL] = launcher_bytes
    members = tuple(dict(remote_relative_path=SNAPSHOT_REL + "/" + name, body=raw,
                         sha256=hashlib.sha256(raw).hexdigest(),
                         mode=0o755 if name == LAUNCHER_REL else 0o440 if name.startswith("configs/") else 0o644)
                    for name, raw in bodies.items())
    launcher_path = ROOT + "/" + SNAPSHOT_REL + "/" + LAUNCHER_REL
    exported = "ALL,S2_PEMS_PAIRED_BINDING_SHA256=" + binding_hash
    return dict(state="PREPARATION_ONLY", admission_state="HELD_ROOT_AUTHORITY_AND_NAMED_ENTRY_ADAPTATION",
        manifest=manifest, plan=deepcopy(plan), original_manifest_bytes=original_manifest_bytes,
        install_members=members, files={member["remote_relative_path"]: member["sha256"] for member in members},
        launcher=launcher_path, launcher_environment={"S2_PEMS_PAIRED_BINDING_SHA256": binding_hash},
        sbatch_argv=["sbatch", "--parsable", "--export=" + exported, launcher_path],
        allocation_root_bootstrap_provided=False, named_entry_adaptation_complete=False,
        actual_execution_authorized=False, write_performed=False, scientific_computation_performed=False)
