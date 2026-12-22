"""Ordinary-user phases called only by the original PeMS submission entry.

No CLI entry is provided here. Preparation installs only this attempt's new
sources; collection consumes original exits and publishes no scientific arrays.
"""

from __future__ import annotations

import base64
import json
import math
import os
from pathlib import Path
import re
import subprocess
from typing import Any

from scripts.revision import stage2_pems_l1_scheduleurm_interfaces_20261017 as scheduler
from scripts.revision import stage2_pems_l1_user_validation_files_20261017 as validation

LOCAL = Path(__file__).resolve().parents[2]
NAME = "stage2_pems_l1_ordinary_validation_20261017_r1"
BASE = LOCAL / "logs" / NAME
RESOURCE_AUTHORITY = LOCAL / "logs/stage2_pems_l1_first168gib_human_authority_20261108_r1.json"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", PYTHONNOUSERSITE="1")
PASSWORDS = ("GPU2_PASSWORD", "GPU1_PASSWORD", "LINUX311_PASSWORD", "HPC_PASSWORD")


class OrdinaryDispatchUncertain(validation.UserValidationError):
    submission_attempted = True
    automatic_retry_forbidden = True


NODE_SOURCE = r'''
import importlib,json,os,pathlib,socket,sys,time
import numpy
node,snapshot,output=sys.argv[1:4];members=json.loads(sys.argv[4]);directories=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('ordinary CPU node/account differs')
memory={line.split(':',1)[0]:int(line.split()[1])*1024 for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')}
if members:
    for row in members:
        path=pathlib.Path(snapshot)/row['relative_path']
        if not path.is_file() or path.stat().st_size!=row['byte_count'] or not os.access(path,os.R_OK):raise RuntimeError('new ordinary source not visible')
    sys.path.insert(0,snapshot)
    importlib.import_module('scripts.revision.stage2_pems_l1_user_validation_files_20261017')
vmsize=next(int(line.split()[1])*1024 for line in pathlib.Path('/proc/self/status').read_text().splitlines() if line.startswith('VmSize:'))
report=dict(capture_complete=True,node=node,uid=os.getuid(),gid=os.getgid(),python=sys.executable,
 python_version=sys.version.split()[0],numpy_version=numpy.__version__,snapshot=snapshot,members=members,
 ordinary_module_imported=bool(members),post_import_vmsize_bytes=vmsize,
 input_directories_readable=all(pathlib.Path(p).is_dir() and os.access(p,os.R_OK|os.X_OK) for p in directories),
 snapshot_exists=pathlib.Path(snapshot).exists(),output_exists=pathlib.Path(output).exists(),
 available_memory_bytes=memory['MemAvailable'],load_1m=os.getloadavg()[0],logical_cpus=os.cpu_count(),
 observed_epoch=time.time(),scientific_inputs_read=False,scientific_payloads_read=False)
print(json.dumps(report,sort_keys=True))
'''
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('ordinary installation host/account differs')
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(2097153)
if len(wire)>2097152:raise RuntimeError('new ordinary source bundle exceeds bound')
members=json.loads(wire)
if snapshot.exists() or output.exists():raise RuntimeError('ordinary snapshot/output identity already occupied')
snapshot.mkdir(parents=True,exist_ok=False);installed=[]
for row in members:
    relative=pathlib.PurePosixPath(row['relative_path'])
    if relative.is_absolute() or '..' in relative.parts:raise RuntimeError('new ordinary source member path differs')
    body=base64.b64decode(row['body_b64'],validate=True);path=snapshot/str(relative)
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as handle:handle.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new ordinary source first-copy differs')
    installed.append(dict(relative_path=str(relative),byte_count=len(body)))
print(json.dumps(dict(state='NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED',snapshot=str(snapshot),members=installed,first_copy_bytes_compared=True),sort_keys=True))
'''
WRITE_SMALL = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('ordinary small delivery host/account differs')
path=pathlib.Path(sys.argv[1]);body=sys.argv[2].encode()
if len(body)>65536 or not path.parent.is_dir():raise RuntimeError('ordinary small delivery is unbounded or parent absent')
with path.open('xb') as handle:handle.write(body)
if path.read_bytes()!=body:raise RuntimeError('ordinary small first-copy differs')
print(json.dumps(dict(path=str(path),byte_count=len(body),first_copy_bytes_compared=True),sort_keys=True))
'''
FIRST_EXIT_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];request=json.loads(sys.argv[2]);profile=pathlib.Path(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('ordinary first exit node/account differs')
path=pathlib.Path(request['exit_status_path'])
if not path.is_file() or path.stat().st_size>4096:raise RuntimeError('ordinary first original exit absent/over bound')
parts=path.read_text().strip().split('\t')
if len(parts)!=3 or parts[2]!=request['exit_status_token']:raise RuntimeError('ordinary first original exit identity differs')
original=dict(task_id=request['task_id'],node=node,uid=1004,gid=1008,original_exit_code=int(parts[0]),
 original_finished_epoch=float(parts[1]),original_exit_identity_matches=True)
usage=None
if original['original_exit_code']==0:
    if not profile.is_file() or profile.stat().st_size>4096:raise RuntimeError('ordinary first resource result absent/over bound')
    usage=json.loads(profile.read_text())
print(json.dumps(dict(capture_complete=True,original_exit=original,resource_observation=usage,arrays_read=False),sort_keys=True))
'''


def save(label: str, value: Any) -> None:
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def load(label: str) -> Any:
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def require_first_resource_authority() -> dict:
    authority = json.loads(RESOURCE_AUTHORITY.read_text(encoding="utf-8"))
    if (authority.get("state") != "HUMAN_AUTHORIZED_168GIB_FIRST_ORIGINAL_PEMS_SHARD_ONLY"
            or authority.get("allocation") != validation.FIRST_RESOURCE_ALLOCATION):
        raise validation.UserValidationError("explicit first-only 168 GiB resource authority is absent")
    return authority


def interfaces():
    # Existing key transport and local exact queue reader, not their old consumers.
    from scripts.revision import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
    from scripts.revision import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
    return access, records


def retained(label: str, reply, gateway: str) -> dict:
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384 or len(reply.stderr.encode()) > 4096:
        raise validation.UserValidationError("ordinary selected request failed/incomplete; no later request or replay")
    return json.loads(reply.stdout)


def source_members(order: dict) -> tuple[list[dict], list[dict]]:
    bundles = validation.build_source_bundles(order, repository_root=LOCAL)
    sources = bundles[order["snapshot_relative"]]
    wire = [dict(relative_path=relative, body_b64=base64.b64encode(body).decode("ascii"))
            for relative, body in sources.items()]
    metadata = [dict(relative_path=relative, byte_count=len(body)) for relative, body in sources.items()]
    if len(json.dumps(wire).encode()) > 2097152:
        raise validation.UserValidationError("new ordinary sources exceed first installation bound")
    return wire, metadata


def validate_node_observation(value: dict, *, node: str, snapshot: str, members: list[dict]) -> None:
    if (value.get("capture_complete") is not True or (value.get("node"), value.get("uid"), value.get("gid")) != (node, 1004, 1008)
            or value.get("python") != scheduler.PYTHON or value.get("python_version") != validation.PAIRED_PYTHON_VERSION
            or value.get("numpy_version") != validation.PAIRED_NUMPY_VERSION or value.get("snapshot") != snapshot or value.get("members") != members
            or value.get("ordinary_module_imported") != bool(members) or value.get("output_exists") is not False
            or value.get("snapshot_exists") != bool(members) or value.get("input_directories_readable") is not True
            or value.get("scientific_inputs_read") is not False or value.get("scientific_payloads_read") is not False
            or type(value.get("post_import_vmsize_bytes")) is not int
            or not 0 < value["post_import_vmsize_bytes"] < 160 * 1024**3
            or value.get("available_memory_bytes", 0) < scheduler.RAM_MIB * 1024**2
            or value.get("load_1m", float("inf")) > 12 or value.get("logical_cpus", 0) < 12):
        raise validation.UserValidationError("ordinary runtime/source visibility or measured CPU/RSS admission is not ready")


def actual_preparation(order: dict, plan: dict, *, nodes: list[str]) -> dict:
    require_first_resource_authority()
    if (not nodes or len(nodes) != len(set(nodes)) or any(node not in scheduler.NODES for node in nodes)):
        raise validation.UserValidationError("choose explicit CPU nodes for the new ordinary preparation")
    if order["actual_execution_authorized"] is not True:
        raise validation.UserValidationError("ordinary validation human execution authority is absent; no Session")
    closure = validation.input_reference_closure(order, plan, repository_root=LOCAL)
    wire, members = source_members(order)
    snapshot = order["remote_root"] + "/" + order["snapshot_relative"]
    directories = sorted({str(Path(path).parent).replace("\\", "/") for path in plan["inputs"].values()}
        | {run["prediction_directory"] for bundle in plan["decoder_bundles"] for run in bundle["runs"]})
    access, _ = interfaces()
    save("prepare.intent", dict(state="CONSUMED_BEFORE_ORDINARY_PREPARATION_SESSION", snapshot=snapshot,
        nodes=nodes, members=members, input_closure=closure, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        for node in nodes:
            command = access.transport.python_command(NODE_SOURCE, node, snapshot, order["output_directory"], "[]", json.dumps(directories), environment=ENV)
            facts = retained("first_runtime_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            validate_node_observation(facts, node=node, snapshot=snapshot, members=[])
        command = access.transport.python_command(INSTALL_SOURCE, snapshot, order["output_directory"], environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(wire)); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(16385), "ordinary install stdout"),
            access.transport.channel_text(stderr.read(4097), "ordinary install stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("snapshot"), installed.get("members"), installed.get("first_copy_bytes_compared")) != (
                "NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED", snapshot, members, True):
            raise validation.UserValidationError("new ordinary installation is unconfirmed")
        observations = []
        for node in nodes:
            command = access.transport.python_command(NODE_SOURCE, node, snapshot, order["output_directory"], json.dumps(members), json.dumps(directories), environment=ENV)
            facts = retained("installed_runtime_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            validate_node_observation(facts, node=node, snapshot=snapshot, members=members)
            observations.append(facts)
        proof = dict(schema="stage2_pems_l1_ordinary_production_preparation_v1", attempt_id=order["attempt_id"],
            local_repository_root=str(LOCAL), snapshot=snapshot, output_directory=order["output_directory"],
            source_plan_relative=order["source_plan_relative"], first_resource_allocation=validation.FIRST_RESOURCE_ALLOCATION,
            input_closure=closure,
            installation=installed, node_observations=observations)
        validation.validate_preparation_receipt(order, plan, proof, repository_root=LOCAL)
        payload = json.dumps(proof, sort_keys=True, separators=(",", ":"))
        path = snapshot + "/" + order["production_preparation_relative"]
        delivered = retained("preparation_delivery", session.login(access.transport.python_command(
            WRITE_SMALL, path, payload, environment=ENV), timeout=35), session.selected_gateway)
        if delivered != dict(path=path, byte_count=len(payload.encode()), first_copy_bytes_compared=True):
            raise validation.UserValidationError("ordinary actual preparation delivery is unconfirmed")
    save("prepared", proof)
    return dict(state="ORDINARY_ACTUAL_SOURCES_RUNTIME_INPUT_REFERENCES_PREPARED_NOT_SUBMITTED", allowed_nodes=nodes,
        shard_count=5 * order["candidate_shard_count"], human_execution_authorized=True,
        scientific_execution=False, selector_source_required_for_paired=False)


def descriptions(order: dict, plan: dict) -> dict:
    require_first_resource_authority()
    if order["actual_execution_authorized"] is not True:
        raise validation.UserValidationError("ordinary human execution authority is absent; no CLI/Session")
    proof = load("prepared")
    nodes = validation.validate_preparation_receipt(order, plan, proof, repository_root=LOCAL)
    return scheduler.dispatch_descriptions(order,
        resource_proposal=dict(cpu_cores=12, ram_mib=scheduler.RAM_MIB, allowed_nodes=nodes))


def require_unattempted(item: dict, records) -> None:
    signature = item["signature"]
    if any(row.get("signature") == signature for row in records.queue_tasks()):
        raise validation.UserValidationError("original ordinary task identity already exists; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(signature in line for line in stream):
                raise validation.UserValidationError("archived ordinary task identity already exists; no replay")


def submit_one(item: dict, *, label: str, records) -> dict:
    require_first_resource_authority()
    if (item.get("decoder_id"), item.get("start"), item.get("stop")) != ("train_only_sample_lmmse", 0, 54):
        raise validation.UserValidationError("the current resource release permits only the first original sample-LMMSE shard")
    require_unattempted(item, records)
    save(label + ".intent", dict(state="CONSUMED_BEFORE_SOLE_ORDINARY_CLI", task=item))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in PASSWORDS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + "." + label + "." + name + ".txt") for name in ("stdout", "stderr")]
    with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
        child = subprocess.Popen(item["cli_argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            code = child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            child.kill()
            save(label + ".result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
            raise OrdinaryDispatchUncertain("ordinary sole CLI outcome uncertain; stop without replay")
    bodies = []
    for path in paths:
        with path.open("rb") as stream:
            bodies.append(stream.read(65537))
    result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode())
    save(label + ".result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise OrdinaryDispatchUncertain("ordinary actual queue outcome unconfirmed; no later CLI")
    try:
        actual = records.exact_queue_records(ids)[ids[0]]
    except Exception as exc:
        raise OrdinaryDispatchUncertain("ordinary CLI returned an ID but exact local task binding is unavailable; no replay") from exc
    argv = item["cli_argv"]
    nodes = [argv[index + 1] for index, word in enumerate(argv) if word == "--allowed-node"]
    if (actual.get("no_auto_requeue") is not True or actual.get("ram_resource_family") != scheduler.FIRST_RAM_FAMILY
            or (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"),
                actual.get("ram_mb"), actual.get("allowed_nodes")) != (
                item["signature"], item["command"], validation.ROOT, 12, scheduler.RAM_MIB, nodes)):
        raise OrdinaryDispatchUncertain("ordinary task resource/command/identity binding differs")
    receipt = dict(item, scheduler_task_id=ids[0], scientific_acceptance=False)
    save(label + ".receipt", receipt)
    return receipt


def submit_shards(order: dict, plan: dict) -> dict:
    prepared = descriptions(order, plan)  # Missing actual preparation stops before CLI/Session.
    _, records = interfaces()
    for item in prepared["shards"]:
        require_unattempted(item, records)
    save("batch.intent", dict(state="CONSUMED_BEFORE_FIRST_ORDINARY_SHARD_CLI", shard_count=1,
        remaining_original_shards_held=59, first_resource_allocation=validation.FIRST_RESOURCE_ALLOCATION))
    item = prepared["shards"][0]  # The first original coordinate, not an extra pilot.
    label = f"{item['decoder_id']}.r{item['start']:04d}_{item['stop']:04d}"
    receipt = submit_one(item, label=label, records=records)
    save("first_shard_receipt", receipt)
    return dict(state="FIRST_ORIGINAL_ORDINARY_SHARD_SUBMITTED_NOT_ACCEPTED", scheduler_task_id=receipt["scheduler_task_id"],
        decoder_id=item["decoder_id"], start=item["start"], stop=item["stop"], remaining_shards_not_submitted=59)


def validate_first_observation(first: dict, observed: dict) -> None:
    original = observed.get("original_exit", {})
    usage = observed.get("resource_observation", {}) or {}
    if (observed.get("capture_complete") is not True or observed.get("arrays_read") is not False
            or original.get("task_id") != first["scheduler_task_id"] or original.get("node") not in scheduler.NODES
            or (original.get("uid"), original.get("gid")) != (1004, 1008)
            or original.get("original_exit_code") != 0 or original.get("original_exit_identity_matches") is not True
            or usage.get("scheduler_task_id") != first["scheduler_task_id"] or usage.get("node") != original["node"]
            or any(usage.get(key) != first[key] for key in ("decoder_id", "start", "stop"))):
        raise validation.UserValidationError("first original shard exit/resource coordinate is not complete and successful")
    if (not isinstance(usage.get("elapsed_seconds"), (int, float)) or not math.isfinite(usage["elapsed_seconds"])
            or not 0 < usage["elapsed_seconds"] <= 172800
            or type(usage.get("maximum_rss_bytes")) is not int or not 0 < usage["maximum_rss_bytes"] <= 160 * 1024**3
            or any(type(usage.get(key)) is not int or usage[key] < 0 for key in ("read_bytes", "write_bytes", "read_characters"))):
        raise validation.UserValidationError("first original shard elapsed/RSS/I/O observation is outside the fixed resources")


def observe_first(order: dict, plan: dict) -> dict:
    prepared = descriptions(order, plan)
    first = load("first_shard_receipt")
    if any(first.get(key) != prepared["shards"][0][key] for key in ("signature", "decoder_id", "start", "stop", "command")):
        raise validation.UserValidationError("first shard is not the original frozen first coordinate")
    access, records = interfaces()
    task = records.exact_queue_records([first["scheduler_task_id"]])[first["scheduler_task_id"]]
    if task.get("status") not in ("done", "failed", "cancelled"):
        return dict(state="FIRST_ORIGINAL_ORDINARY_SHARD_NOT_TERMINAL_NO_REMOTE_REQUEST")
    if (task.get("signature") != first["signature"] or task.get("node") not in scheduler.NODES
            or not task.get("exit_status_path") or not task.get("exit_status_token")):
        raise validation.UserValidationError("first actual task identity/original exit unavailable")
    request = dict(task_id=task["id"], exit_status_path=task["exit_status_path"], exit_status_token=task["exit_status_token"])
    profile = (validation._shard_path(Path(order["output_directory"]), first["decoder_id"], first["start"], first["stop"]).parent / "resource.json").as_posix()
    save("first_observation.intent", dict(state="CONSUMED_BEFORE_FIRST_ORIGINAL_SHARD_EXIT_RESOURCE_OBSERVATION", task_id=task["id"]))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        observed = retained("first_observation", session.node(task["node"], access.transport.python_command(
            FIRST_EXIT_SOURCE, task["node"], json.dumps(request), profile, environment=ENV), timeout=35), session.selected_gateway)
    validate_first_observation(first, observed)
    save("first_resource_release", observed)
    return dict(state="FIRST_ORIGINAL_SHARD_EXIT_RESOURCE_CHECK_PASSED_NOT_FULL_SCIENTIFIC_ACCEPTANCE",
        scheduler_task_id=task["id"], resource_observation=observed["resource_observation"],
        remaining_original_shards_may_be_submitted=False, remaining_59_held_for_first_acceptance_and_resource_decision=True,
        first_shard_scheduler_ram_mib=scheduler.RAM_MIB, process_memory_limit_bytes=160 * 1024**3,
        candidate_layout_declared_optimal=False)


def continue_shards(order: dict, plan: dict) -> dict:
    prepared = descriptions(order, plan)
    first = load("first_shard_receipt")
    validate_first_observation(first, load("first_resource_release"))
    if any(first.get(key) != prepared["shards"][0][key] for key in ("signature", "decoder_id", "start", "stop", "command")):
        raise validation.UserValidationError("continuation first coordinate differs")
    _, records = interfaces()
    for item in prepared["shards"][1:]:
        require_unattempted(item, records)
    save("remaining.intent", dict(state="CONSUMED_BEFORE_ORIGINAL_REMAINING_SHARDS", first_task_id=first["scheduler_task_id"],
        remaining_shard_count=len(prepared["shards"]) - 1, first_shard_resubmitted=False))
    receipts = [first]
    for item in prepared["shards"][1:]:
        label = f"{item['decoder_id']}.r{item['start']:04d}_{item['stop']:04d}"
        receipts.append(submit_one(item, label=label, records=records))
    save("shard_receipts", receipts)
    return dict(state="ALL_ORIGINAL_ORDINARY_SHARDS_SUBMITTED_NOT_ACCEPTED",
        task_ids=[row["scheduler_task_id"] for row in receipts], first_shard_resubmitted=False)


def collect_shards(order: dict, plan: dict) -> dict:
    descriptions(order, plan)
    receipts = load("shard_receipts")
    access, records = interfaces()
    tasks = records.exact_queue_records([row["scheduler_task_id"] for row in receipts])
    bound = scheduler.bound_task_records(order, receipts, list(tasks.values()))
    if any(task.get("status") not in ("done", "failed", "cancelled") for task in bound.values()):
        return dict(state="ORDINARY_SHARDS_NOT_ALL_TERMINAL_NO_REMOTE_REQUEST", scientific_acceptance=False)
    groups = scheduler.prepare_original_exit_queries(order, receipts, list(tasks.values()))
    save("collection.intent", dict(state="CONSUMED_BEFORE_ORIGINAL_ORDINARY_EXIT_SESSION", task_ids=sorted(tasks)))
    first = load("first_shard_receipt")
    first_observed = load("first_resource_release")
    validate_first_observation(first, first_observed)
    observations = [first_observed["original_exit"]]  # Reuse its settled original exit; do not read it again.
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        for node, queries in groups.items():
            queries = [row for row in queries if row["task_id"] != first["scheduler_task_id"]]
            if not queries:
                continue
            reply = session.node(node, access.transport.python_command(scheduler.ORIGINAL_EXIT_METADATA_SOURCE,
                node, json.dumps(queries), environment=ENV), timeout=35)
            observed = retained("original_exits_" + node, reply, session.selected_gateway)
            if observed.get("capture_complete") is not True or observed.get("arrays_read") is not False:
                raise validation.UserValidationError("original ordinary exit capture is incomplete")
            observations.extend(observed["records"])
        completions = scheduler.completion_records_from_observations(order, receipts, list(tasks.values()), observations)
        path = order["output_directory"] + "/completion_records.json"
        payload = validation.core.canonical_json_bytes(completions).decode()
        delivery = retained("completion_delivery", session.login(access.transport.python_command(
            WRITE_SMALL, path, payload, environment=ENV), timeout=35), session.selected_gateway)
        if delivery != dict(path=path, byte_count=len(payload.encode()), first_copy_bytes_compared=True):
            raise validation.UserValidationError("ordinary original completion delivery is unconfirmed")
    save("completions", completions)
    return dict(state="ALL_ORIGINAL_ORDINARY_SHARD_EXITS_ZERO_COMPLETIONS_DELIVERED_NOT_MERGED", shard_count=len(receipts))


def submit_merge(order: dict, plan: dict) -> dict:
    prepared = descriptions(order, plan)
    completions = load("completions")
    validation.validate_completion_records(completions["records"], scheduler.shard_coordinates(order))
    delivery = load("completion_delivery")
    observed = json.loads(delivery["stdout"])
    if (delivery["returncode"] != 0 or delivery["stderr"] or observed.get("path") != order["output_directory"] + "/completion_records.json"
            or observed.get("first_copy_bytes_compared") is not True):
        raise validation.UserValidationError("original completion delivery does not authorize the unique merge")
    _, records = interfaces()
    result = submit_one(prepared["unique_merge"], label="unique_merge", records=records)
    return dict(state="UNIQUE_ORDINARY_MERGE_SUBMITTED_NOT_ACCEPTED", scheduler_task_id=result["scheduler_task_id"])


def run_action(order: dict, plan: dict, *, action: str, nodes: list[str], submit: bool) -> dict:
    try:
        if order["attempt_id"] != NAME:
            raise validation.UserValidationError("ordinary production coordinator is fixed to this attempt")
        if action not in ("prepare", "submit", "observe-first"):
            raise validation.UserValidationError("168 GiB authority is first-shard only; remaining shards and merge await actual first acceptance and a resource decision")
        if submit != (action in ("submit", "continue", "merge")):
            raise validation.UserValidationError("only explicit ordinary submit/merge actions use --submit")
        if action == "prepare":
            return actual_preparation(order, plan, nodes=nodes)
        if action == "submit":
            return submit_shards(order, plan)
        if action == "observe-first":
            return observe_first(order, plan)
        if action == "continue":
            return continue_shards(order, plan)
        if action == "collect":
            return collect_shards(order, plan)
        if action == "merge":
            return submit_merge(order, plan)
        raise validation.UserValidationError("unknown ordinary action")
    finally:
        for name in PASSWORDS:
            os.environ.pop(name, None)
