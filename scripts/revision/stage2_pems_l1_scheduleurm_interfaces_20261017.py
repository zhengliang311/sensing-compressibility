"""Fixed PeMS dispatch descriptions and original-exit collection interfaces.

These functions do not submit, connect, install, write, or read a queue. The
coordinator supplies actual submission receipts, local task records and retained
remote Result observations. Exit tokens stay only in query construction memory.
"""

from __future__ import annotations

import re
import shlex
from typing import Any, Sequence

from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation

CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
WORK_ORDER_RELATIVE = "configs/stage2_pems_l1_ordinary_validation_20261017_r1.json"
PYTHON = validation.PAIRED_PYTHON
NODES = tuple(f"node00{index}" for index in range(1, 7))
CPU_CORES = 12
RAM_MIB = 168 * 1024
# The first paired bootstrap has a different memory profile from the project's small CPU checks.
FIRST_RAM_FAMILY = "sensing-compressibility/pems-l1/ordinary-sample-lmmse-12cpu-as160"
ORIGINAL_EXIT_METADATA_SOURCE = r'''
import json,os,pathlib,socket,sys
node=socket.gethostname().split('.',1)[0]
if (node,os.getuid(),os.getgid())!=(sys.argv[1],1004,1008):
    raise RuntimeError('original paired exit host/account differs')
requests=json.loads(sys.argv[2])
if not 1<=len(requests)<=60:raise RuntimeError('original exit query exceeds fixed shard batch')
records=[]
for request in requests:
    path=pathlib.Path(request['exit_status_path'])
    if not path.is_file():raise RuntimeError('original paired exit is not available')
    if path.stat().st_size>4096:raise RuntimeError('original paired exit exceeds small bound')
    parts=path.read_text().strip().split('\t')
    if len(parts)!=3:raise RuntimeError('original paired exit format differs')
    matched=parts[2]==request['exit_status_token']
    if not matched:raise RuntimeError('original paired exit identity differs')
    records.append(dict(task_id=request['task_id'],node=node,uid=1004,gid=1008,
        original_exit_code=int(parts[0]),original_finished_epoch=float(parts[1]),
        original_exit_identity_matches=matched))
report=dict(capture_complete=True,records=records,arrays_read=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>65536:raise RuntimeError('original paired exit result exceeds scope')
print(encoded)
'''


def shard_coordinates(order: dict) -> list[tuple[str, int, int]]:
    return [(decoder, start, stop) for decoder in validation.DECODERS
            for start, stop in validation.balanced_ranges(639, order["candidate_shard_count"])]


def shard_signature(order: dict, coordinate: tuple[str, int, int]) -> str:
    decoder, start, stop = coordinate
    return f"sensing-compressibility/{order['attempt_id']}/{decoder}/r{start:04d}_{stop:04d}"


def worker_command(order: dict, *, phase: str, coordinate: tuple[str, int, int] | None = None,
                   cpu_threads: int = 12) -> str:
    snapshot = order["remote_root"] + "/" + order["snapshot_relative"]
    command = ["timeout", "172800s", PYTHON, "-B", "-m", "scripts.revision.stage2_pems_l1_validation_resample_file_worker",
               "--ordinary-user-work-order", snapshot + "/" + WORK_ORDER_RELATIVE,
               "--ordinary-phase", phase]
    if phase == "shard":
        if coordinate not in shard_coordinates(order):
            raise validation.UserValidationError("dispatch coordinate is not in the fixed work order")
        decoder, start, stop = coordinate
        command += ["--decoder-id", decoder, "--start", str(start), "--stop", str(stop)]
    elif phase != "merge" or coordinate is not None:
        raise validation.UserValidationError("only fixed shard or unique merge dispatch is supported")
    environment = dict(PYTHONPATH=snapshot, PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1",
                       OMP_NUM_THREADS=str(cpu_threads), OPENBLAS_NUM_THREADS=str(cpu_threads), MKL_NUM_THREADS=str(cpu_threads))
    prefix = " ".join(shlex.quote(name + "=" + value) for name, value in environment.items())
    return ("cd " + shlex.quote(snapshot) + " && env " + prefix + " " + shlex.join(command)
            + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID" --run')


def dispatch_descriptions(order: dict, *, resource_proposal: dict | None = None) -> dict[str, Any]:
    """Prepare known CLI argv; current capacity, delivery and authority are absent."""
    if resource_proposal is None:
        return dict(state="DISPATCH_RESOURCES_NOT_REVIEWED_NO_ARGV", candidate_shard_count=len(shard_coordinates(order)),
                    allowed_nodes=list(NODES), actual_submission_performed=False,
                    source_installation_or_current_resource_admission_confirmed=False)
    cpu, ram_mib = resource_proposal["cpu_cores"], resource_proposal["ram_mib"]
    if type(cpu) is not int or cpu != CPU_CORES or type(ram_mib) is not int or ram_mib != RAM_MIB:
        raise validation.UserValidationError(
            "the authorized first original shard requires 12 CPU/168 GiB RSS and unchanged 160 GiB AS")
    nodes = resource_proposal.get("allowed_nodes")
    if (type(nodes) is not list or not nodes or len(nodes) != len(set(nodes))
            or any(node not in NODES for node in nodes)):
        raise validation.UserValidationError(
            "explicit CPU nodes with actual runtime/source visibility observations are required")

    def describe(signature: str, description: str, command: str) -> dict:
        argv = [CLI, "submit", "--description", description, "--cmd", command,
                "--cwd", order["remote_root"], "--signature", signature,
                "--project", "sensing-compressibility", "--cpu", str(cpu), "--ram-mb", str(ram_mib),
                "--ram-resource-family", FIRST_RAM_FAMILY,
                "--vram", "0", "--no-auto-requeue", "--protect-from-auto-eviction",
                "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
                "--cpu-training-justification", "Fixed validation block-bootstrap statistics on CPU; no neural training or future observations."]
        for node in nodes:
            argv += ["--allowed-node", node]
        return dict(signature=signature, command=command, cli_argv=argv,
                    resource_proposal_only=True, actual_submission_performed=False)

    work = []
    coordinates = shard_coordinates(order)
    if coordinates[0] != ("train_only_sample_lmmse", 0, 54) or len(coordinates) != 60:
        raise validation.UserValidationError("the first-only release requires the original 60-coordinate layout")
    for coordinate in coordinates[:1]:
        decoder, start, stop = coordinate
        record = describe(shard_signature(order, coordinate), f"PeMS paired {decoder} global replicates [{start},{stop})",
                          worker_command(order, phase="shard", coordinate=coordinate, cpu_threads=cpu))
        record.update(decoder_id=decoder, start=start, stop=stop)
        work.append(record)
    return dict(state="FIRST_ORIGINAL_SHARD_ARGV_ONLY_NOT_SUBMITTED", shards=work, unique_merge=None,
                remaining_original_shards_held=59, remaining_resource_release_authorized=False,
                actual_execution_authorized=order["actual_execution_authorized"],
                source_installation_or_current_resource_admission_confirmed=False,
                paired_execution_requires_selector_source_root=False,
                selection_held_until_approved_source_root_and_five_final_packages=True)


def bound_task_records(order: dict, receipts: Sequence[dict], queue_tasks: Sequence[dict]) -> dict:
    """Bind each original task once; never infer an ID or adopt another task."""
    expected = set(shard_coordinates(order))
    by_coordinate = {}
    tasks = set()
    for receipt in receipts:
        coordinate = (receipt["decoder_id"], receipt["start"], receipt["stop"])
        task_id = receipt.get("scheduler_task_id", "")
        signature = shard_signature(order, coordinate)
        matches = [task for task in queue_tasks if task.get("id") == task_id]
        if (coordinate not in expected or coordinate in by_coordinate or task_id in tasks
                or re.fullmatch(r"t\d+", task_id) is None or receipt.get("signature") != signature
                or len(matches) != 1 or matches[0].get("signature") != signature):
            raise validation.UserValidationError("original paired task receipts do not bind the exact shard batch")
        task = matches[0]
        if (task.get("node") not in NODES or not task.get("exit_status_path") or not task.get("exit_status_token")):
            raise validation.UserValidationError("actual node and original exit identity are not yet available")
        by_coordinate[coordinate] = task
        tasks.add(task_id)
    if set(by_coordinate) != expected:
        raise validation.UserValidationError("original paired task receipts are incomplete")
    return by_coordinate


def prepare_original_exit_queries(order: dict, receipts: Sequence[dict], queue_tasks: Sequence[dict]) -> dict:
    """Private in-memory requests only: never print/persist this return value."""
    bound = bound_task_records(order, receipts, queue_tasks)
    groups: dict[str, list[dict]] = {}
    for task in bound.values():
        groups.setdefault(task["node"], []).append(dict(task_id=task["id"],
            exit_status_path=task["exit_status_path"], exit_status_token=task["exit_status_token"]))
    return groups


def completion_records_from_observations(order: dict, receipts: Sequence[dict], queue_tasks: Sequence[dict],
                                         observations: Sequence[dict]) -> dict:
    """Keep actual queue status while requiring authoritative original exit0."""
    bound = bound_task_records(order, receipts, queue_tasks)
    by_task = {}
    for observed in observations:
        task_id = observed.get("task_id")
        if task_id in by_task:
            raise validation.UserValidationError("original exit observation is duplicated")
        by_task[task_id] = observed
    if set(by_task) != {task["id"] for task in bound.values()}:
        raise validation.UserValidationError("original exit observations are incomplete or refer to another task")
    records = []
    for coordinate, task in bound.items():
        observed = by_task[task["id"]]
        if ((observed.get("node"), observed.get("uid"), observed.get("gid")) != (task["node"], 1004, 1008)
                or observed.get("original_exit_code") != 0
                or observed.get("original_exit_identity_matches") is not True):
            raise validation.UserValidationError("an original paired exit is failed, unmatched, or on another node")
        decoder, start, stop = coordinate
        records.append(dict(decoder_id=decoder, start=start, stop=stop, scheduler_task_id=task["id"],
            node=task["node"], exit_code=observed["original_exit_code"],
            original_exit_identity_matches=True, original_finished_epoch=observed["original_finished_epoch"],
            scheduler_status=task.get("status")))
    validation.validate_completion_records(records, shard_coordinates(order))
    return dict(schema="stage2_pems_l1_original_shard_completions_v1", partition="validation",
                attempt_id=order["attempt_id"], records=records,
                original_exit_confirmation_is_authoritative=True, local_queue_status_promoted=False)
