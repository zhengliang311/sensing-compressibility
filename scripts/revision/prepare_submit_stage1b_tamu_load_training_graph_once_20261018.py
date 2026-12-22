"""Two new sources, 270 final TAMU target-row shards, then three dependent merges.

All modes are explicit. Remote preparation and local Scheduleurm queue writes
are separate; this file never retries or replays a consumed mode.
"""
from __future__ import annotations

import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_tamu_load_training_graph_dispatch_20261018_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_tamu_load_training_graph_20261018_r1"
BOUNDARY = ROOT + "/data/stage1b_tamu_load_calendar_boundary_20261018_r1"
RAW = ROOT + "/data/stage1b_tamu_load_raw_20261018_r1"
SHARED = ROOT + "/code_snapshots/stage1b_epa_air_graph_20261017_r1"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
NAMES = ("stage1b_tamu_load_training_graph_20261018.py", "run_stage1b_tamu_load_training_graph_20261018.py")
VIEWS = ("train_janfeb_hold_marapr", "train_janapr_hold_mayjun", "full_training")
LAYERS = ("mi", "granger")
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
SCHEMA = "stage1b_tamu_load_training_graph_20261018_r1"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
PREFIX = "sensing-compressibility/tamu-load-training-graph-20261018-r1/"
FAILED_LAUNCH_RECONCILIATION = "logs/stage1b_tamu_failed_launches_reconciliation_20261019_r1.disposition.json"
FAILED_LAUNCH_QUALIFICATION = "logs/stage1b_tamu_failed_launches_reconciliation_independent_qualification_20261019_r1.json"

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('TAMU graph source install account differs')
root=pathlib.Path(sys.argv[1]);snapshot=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new two-source TAMU graph batch exceeds64KiB')
members=json.loads(wire)
views=('train_janfeb_hold_marapr','train_janapr_hold_mayjun','full_training')
outputs=[root/('data/stage1b_tamu_load_training_graph_20261018_r1__'+view) for view in views]
outputs += [root/('data/stage1b_tamu_load_training_graph_rows_20261018_r1__'+view+'__'+layer+'__%04d_%04d'%(start,start+25))
    for view in views for layer in ('mi','granger') for start in range(0,1125,25)]
if snapshot.exists() or any(path.exists() for path in outputs):
    raise RuntimeError('new TAMU graph source/output identity already occupied')
snapshot.mkdir();installed=[]
for member in members:
    name=member['name'];body=base64.b64decode(member['payload_b64'])
    if pathlib.PurePosixPath(name).name!=name or len(body)!=member['bytes']:
        raise RuntimeError('new TAMU graph installation member differs')
    path=snapshot/name
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new TAMU graph first source copy differs')
    installed.append(dict(name=name,bytes=len(body)))
report=dict(state='NEW_TAMU_GRAPH_TWO_SOURCES_INSTALLED_ONLY',installed=installed,
    first_copy_bytes_compared=True,new_output_count=len(outputs),accepted_assets_rehashed=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);members=json.loads(sys.argv[3]);root=pathlib.Path(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('TAMU new graph visibility node/account differs')
shared=root/'code_snapshots/stage1b_epa_air_graph_20261017_r1'
boundary=root/'data/stage1b_tamu_load_calendar_boundary_20261018_r1'
views=('train_janfeb_hold_marapr','train_janapr_hold_mayjun','full_training')
new_sources=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file()
    and (snapshot/name).stat().st_size==size for name,size in members.items())
inputs=[boundary/view/name for view in views for name in ('manifest.json','node_ids.npy',
    'train_model_input_centered_mw.npy','train_timestamps_us.npy','train_observed.npy')]
inputs += [root/'data/stage1b_tamu_load_raw_20261018_r1'/name for name in ('bus.csv','branch.csv')]
runtime=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310')
dependencies=[shared/'sensingcompress/graphs/multilayer.py',
    shared/'scripts/revision/stage2_actionable_node_bandwidth.py',runtime/'bin/python',
    runtime/'lib/python3.10/site-packages/networkx/__init__.py']
if not new_sources or not all(path.is_file() and os.access(path,os.R_OK) for path in inputs+dependencies):
    raise RuntimeError('new TAMU graph source/input/existing dependency file visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_TAMU_GRAPH_SOURCE_INPUT_VISIBILITY_RESOURCES_ONLY',node=node,uid=1004,gid=1008,
    new_sources_visible=True,three_training_views_visible=True,complete_topology_files_visible=True,
    existing_graph_and_node_modules_visible=True,existing_networkx_file_visible=True,
    mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],
    row_ready_at_capture=memory>=4194304 and affinity>=1,merge_ready_at_capture=memory>=8388608 and affinity>=4,
    capacity_reserved=False,accepted_environment_import_repeated=False,accepted_assets_rehashed=False,
    arrays_read=False,scientific_execution=False),sort_keys=True))
'''

ROW_TERMINAL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys,zlib
node=sys.argv[1];items=json.loads(zlib.decompress(base64.b64decode(sys.argv[2])));root=pathlib.Path(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('TAMU row predecessor original-exit node/account differs')
observed=[]
for item in items:
    with pathlib.Path(item['exit_status_path']).open('rb') as stream:raw=stream.read(4097)
    if len(raw)>4096:raise RuntimeError('TAMU row original exit exceeds small bound')
    fields=raw.decode('utf-8').strip().split('\t')
    if len(fields)!=3 or int(fields[0])!=0 or fields[2]!=item['exit_status_token']:
        raise RuntimeError('TAMU row original exit is nonzero or token differs; no merge admission')
    view,layer,start=item['view'],item['layer'],item['start']
    directory=root/('data/stage1b_tamu_load_training_graph_rows_20261018_r1__'+view+'__'+layer+'__%04d_%04d'%(start,start+25))
    with (directory/'complete.json').open('rb') as stream:raw=stream.read(8193)
    if len(raw)>8192:raise RuntimeError('TAMU row original publication exceeds8KiB')
    complete=json.loads(raw)
    expected=dict(schema='stage1b_tamu_load_training_graph_20261018_r1',state='FINAL_ALL_PAIR_TARGET_ROWS_PUBLISHED_ONLY',
        view=view,layer=layer,target_start=start,target_stop=start+25,target_count=25,physical_node_count=1125,
        scheduler_task_id=item['task_id'],node=node,uid=1004,gid=1008,source_unit='MW',
        all_fitting_rows_used=True,all_feature_columns_in_original_order=True,no_pilot_or_discarded_calibration=True,
        global_symmetry_or_topk_applied=False,held_block_read=False,validation_or_future_read=False)
    if any(complete.get(key)!=value for key,value in expected.items()) or not (directory/'target_rows.npz').is_file():
        raise RuntimeError('TAMU exact final target-row publication differs; no partial merge')
    observed.append(dict(view=view,layer=layer,start=start,task_id=item['task_id'],node=node,
        original_exit_code=0,original_exit_token_matches=True))
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='EXACT_TAMU_FINAL_ROW_PREDECESSORS_ORIGINAL_EXIT_ZERO',node=node,uid=1004,gid=1008,
    rows=observed,arrays_read=False,accepted_assets_rehashed=False,mem_available_kib=memory,
    affinity_cpu_count=affinity,merge_ready_at_capture=memory>=8388608 and affinity>=4),sort_keys=True))
'''

PUBLISH_PREDECESSORS_SOURCE = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('TAMU merge predecessor install account differs')
snapshot=pathlib.Path(sys.argv[1]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('TAMU three predecessor manifests exceed64KiB')
members=json.loads(wire);installed=[]
for member in members:
    name='row_predecessors__'+member['view']+'.json';body=json.dumps(member,sort_keys=True).encode('utf-8')
    path=snapshot/name
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('TAMU first predecessor source copy differs')
    installed.append(dict(name=name,bytes=len(body),rows=len(member['rows'])))
print(json.dumps(dict(state='THREE_EXACT_TAMU_PREDECESSOR_MANIFESTS_INSTALLED_ONLY',installed=installed,
    arrays_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def source_batch():
    inventory, members = [], []
    for name in NAMES:
        body = (LOCAL / "scripts/revision" / name).read_bytes()
        ast.parse(body, filename=name, feature_version=(3, 10))
        inventory.append(dict(name=name, bytes=len(body)))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new TAMU source batch exceeds64KiB")
    return wire, inventory


def row_key(view, layer, start):
    return view + "__" + layer + "__" + f"{start:04d}"


def task_description(view, nodes, *, layer=None, start=None):
    row = layer is not None
    key = row_key(view, layer, start) if row else view
    phase, cpu, ram, timeout = ("rows", 1, 4096, "86400s") if row else ("finalize", 4, 8192, "7200s")
    environment = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS=str(cpu), OPENBLAS_NUM_THREADS=str(cpu),
        MKL_NUM_THREADS=str(cpu), PYTHONPATH=SNAPSHOT + ":" + SHARED + ":" + SHARED + "/scripts/revision")
    command = ["timeout", timeout, "env", *[name + "=" + value for name, value in environment.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[1], "--phase", phase, "--view", view]
    if row:
        command += ["--layer", layer, "--start", str(start)]
    command += ["--write"]
    command = shlex.join(command)
    signature = PREFIX + phase + "/" + key
    argv = [CLI, "submit", "--description", "TAMU fitting-only " + phase + " " + key, "--cmd", command,
        "--cwd", ROOT, "--signature", signature, "--project", "sensing-compressibility", "--cpu", str(cpu),
        "--ram-mb", str(ram), "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only exact all-pair training graph rows or dependent full-spectrum node structure; no neural training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(key=key, phase=phase, view=view, layer=layer, start=start, command=command, argv=argv,
        signature=signature, allowed_nodes=list(nodes), cpu=cpu, ram_mib=ram, max_auto_retry=0, result_sync=False)


def queue_tasks():
    return json.loads((STATE / "queue.json").read_text(encoding="utf-8"))["tasks"]


def exact_queue_records(task_ids):
    """Resolve sole row receipts even after Scheduleurm archives early shards."""
    wanted = set(task_ids)
    selected = {}
    for item in queue_tasks():
        task_id = item.get("id")
        if task_id in wanted:
            if task_id in selected:
                raise RuntimeError("duplicate exact TAMU row ID in the current queue")
            selected[task_id] = item
    missing = wanted.difference(selected)
    if missing:
        pattern = re.compile(r'"id"\s*:\s*"(?:' + "|".join(re.escape(task_id) for task_id in sorted(missing)) + r')"')
        with (STATE / "queue_archive.jsonl").open(encoding="utf-8") as archive:
            for line in archive:
                if not pattern.search(line):
                    continue
                item = json.loads(line)
                task_id = item.get("id")
                if task_id in missing:
                    if task_id in selected:
                        raise RuntimeError("duplicate exact TAMU row ID in the archive")
                    selected[task_id] = item
    if set(selected) != wanted:
        raise RuntimeError("exact TAMU row receipt ID absent from current queue and archive")
    return selected


def require_new_queue_family():
    if any((item.get("signature") or "").startswith(PREFIX) or NAMES[1] in (item.get("cmd") or "") for item in queue_tasks()):
        raise RuntimeError("new TAMU graph family already has an actual queue identity")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("new TAMU graph selected request incomplete; no later remote action or replay")
    return json.loads(reply.stdout)


def stream_request(session, source, wire, label, *args):
    command = access.transport.python_command(source, *args, environment={"PYTHONDONTWRITEBYTECODE": "1"})
    stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
    stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
    reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "TAMU graph stdout"),
        access.transport.channel_text(stderr.read(65537), "TAMU graph stderr"), stdout.channel.recv_exit_status())
    return retain(label, reply, session.selected_gateway)


def prepare_rows():
    require_new_queue_family()
    wire, inventory = source_batch()
    save("preparation_intent", dict(state="NEW_TAMU_GRAPH_SOURCE_PREPARATION_CONSUMED_BEFORE_SESSION",
        snapshot=SNAPSHOT, members=inventory, target_row_tasks=270, old_accepted_source_hashed=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        installed = stream_request(session, INSTALL_SOURCE, wire, "installation_result", ROOT, SNAPSHOT)
        if (installed.get("state") != "NEW_TAMU_GRAPH_TWO_SOURCES_INSTALLED_ONLY" or installed.get("installed") != inventory
                or installed.get("first_copy_bytes_compared") is not True or installed.get("new_output_count") != 273):
            raise RuntimeError("new TAMU graph exclusive installation differs")
        for node in NODES:
            command = access.transport.python_command(NODE_SOURCE, node, SNAPSHOT,
                json.dumps({item["name"]: item["bytes"] for item in inventory}), ROOT,
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "NEW_TAMU_GRAPH_SOURCE_INPUT_VISIBILITY_RESOURCES_ONLY", node, 1004, 1008)
                    or any(facts.get(name) is not True for name in ("new_sources_visible", "three_training_views_visible",
                        "complete_topology_files_visible", "existing_graph_and_node_modules_visible", "existing_networkx_file_visible"))
                    or facts.get("arrays_read") is not False or facts.get("accepted_assets_rehashed") is not False):
                raise RuntimeError("new TAMU graph visibility scope differs; stop later selected requests")
            if facts["row_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no measured input-visible TAMU row node currently has one CPU and4GiB")
    tasks = [task_description(view, ready, layer=layer, start=start)
        for view in VIEWS for layer in LAYERS for start in range(0, 1125, 25)]
    prepared = dict(state="NEW_TAMU_270_FINAL_ROW_TASKS_PREPARED_NOT_SUBMITTED", snapshot=SNAPSHOT,
        source_inventory=inventory, tasks=tasks, capacity_reserved=False, worker_fresh_resources_required=True)
    save("prepared_rows", prepared)
    return dict(state=prepared["state"], target_row_tasks=len(tasks), ready_node_pool=ready, scientific_execution=False)


def cli_once(task, label):
    save(label + "_intent", dict(task, state="SOLE_TAMU_GRAPH_TASK_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(task["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save(label + "_result", dict(uncertain=True,
            stdout=None if exc.stdout is None else access.transport.channel_text(exc.stdout, "TAMU CLI stdout"),
            stderr=None if exc.stderr is None else access.transport.channel_text(exc.stderr, "TAMU CLI stderr")))
        raise RuntimeError("sole TAMU task queue outcome uncertain; stop subsequent tasks and never replay") from exc
    save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError("sole TAMU graph task submission unconfirmed; stop subsequent tasks and never replay")
    receipt = dict(state="NEW_TAMU_GRAPH_TASK_SUBMITTED_ONLY", task_id=ids[0], **task, scientific_acceptance=False)
    save(label + "_receipt", receipt)
    return receipt


def submit_rows():
    prepared = load("prepared_rows")
    require_new_queue_family()
    tasks = prepared["tasks"]
    nodes = tasks[0]["allowed_nodes"]
    expected = [task_description(view, nodes, layer=layer, start=start)
        for view in VIEWS for layer in LAYERS for start in range(0, 1125, 25)]
    if (prepared.get("state") != "NEW_TAMU_270_FINAL_ROW_TASKS_PREPARED_NOT_SUBMITTED" or tasks != expected
            or not nodes or any(node not in NODES for node in nodes) or len(set(nodes)) != len(nodes)
            or prepared.get("capacity_reserved") is not False or prepared.get("worker_fresh_resources_required") is not True):
        raise RuntimeError("new TAMU row prepared commands/resource pool differ")
    save("row_submission_batch_intent", dict(state="270_NEW_FINAL_ROW_OPPORTUNITIES_CONSUMED_IN_FIXED_ORDER", count=len(tasks)))
    receipts = []
    for task in tasks:
        receipts.append(cli_once(task, "row_" + task["key"]))
        if len(receipts) % 10 == 0:
            print(json.dumps(dict(final_row_tasks_submitted=len(receipts), scientific_acceptance=False)), flush=True)
    save("row_receipts", receipts)
    return dict(state="NEW_TAMU_270_FINAL_ROW_TASKS_SUBMITTED_ONLY", count=len(receipts), scientific_acceptance=False)


def qualified_original_failed_rows(failed_ids):
    """Use the reviewed original successes, leaving later cached failures intact."""
    if not failed_ids:
        return {}
    qualification = json.loads((LOCAL / FAILED_LAUNCH_QUALIFICATION).read_text(encoding="utf-8"))
    observed = json.loads((LOCAL / FAILED_LAUNCH_RECONCILIATION).read_text(encoding="utf-8"))
    rows = qualification.get("effective_rows", [])
    if (qualification.get("verdict") != "PASS_ALL15_UNIQUE_ORIGINAL_EXIT_ZERO_PUBLICATIONS_ONLY"
            or qualification.get("source_disposition") != FAILED_LAUNCH_RECONCILIATION
            or observed.get("state") != "ACTUAL_FAILED_ROW_LAUNCH_RECORDS_RECONCILED_ONLY"
            or len(rows) != 15 or {row.get("task_id") for row in rows} != failed_ids):
        raise RuntimeError("TAMU failed-row original-success reconciliation does not cover the exact15 identities")
    for row in rows:
        matches = [item for item in observed["candidates"]
            if all(item.get(key) == value for key, value in row.items())]
        if (len(matches) != 1 or row.get("original_exit_code") != 0
                or row.get("original_exit_token_matches") is not True):
            raise RuntimeError("TAMU qualified original-success launch identity differs from its retained capture")
    return {row["task_id"]: row for row in rows}


def exact_terminal_rows():
    receipts = load("row_receipts")
    prepared = load("prepared_rows")
    if len(receipts) != 270 or len({item["task_id"] for item in receipts}) != 270:
        raise RuntimeError("new TAMU row sole receipts incomplete; no merge admission")
    tasks = exact_queue_records([item["task_id"] for item in receipts])
    if any(task.get("status") not in ("done", "failed") for task in tasks.values()):
        return None
    original_successes = qualified_original_failed_rows(
        {task_id for task_id, task in tasks.items() if task.get("status") == "failed"})
    rows = []
    for receipt, description in zip(receipts, prepared["tasks"]):
        if any(receipt.get(key) != value for key, value in description.items()):
            raise RuntimeError("TAMU row sole receipt differs from its prepared command")
        task = tasks.get(receipt["task_id"], {})
        if task.get("signature") != description["signature"] or task.get("cmd") != description["command"] or task.get("cwd") != ROOT:
            raise RuntimeError("TAMU row local queue identity differs")
        if task.get("status") != "done" or task.get("exit_code") != 0:
            original = original_successes.get(receipt["task_id"], {})
            if any(original.get(key) != receipt[key] for key in ("task_id", "view", "layer", "start")):
                raise RuntimeError("TAMU original-success row does not match its sole receipt coordinate")
        else:
            original = task
        if original.get("node") not in NODES or not original.get("exit_status_path") or not original.get("exit_status_token"):
            raise RuntimeError("TAMU exact original row exit identity missing")
        rows.append(dict(view=receipt["view"], layer=receipt["layer"], start=receipt["start"],
            task_id=receipt["task_id"], node=original["node"], exit_status_path=original["exit_status_path"],
            exit_status_token=original["exit_status_token"]))
    return rows


def prepare_merges():
    rows = exact_terminal_rows()
    if rows is None:
        return dict(state="LOCAL_TAMU_ROWS_NOT_ALL_DONE_ZERO_NO_INTENT_OR_SESSION")
    save("merge_preparation_intent", dict(state="EXACT_TAMU_ROW_TERMINAL_RECONCILIATION_CONSUMED_BEFORE_SESSION", count=len(rows)))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    observed, ready = [], []
    with access.KeyObservationSession(keys) as session:
        for node in NODES:
            items = [item for item in rows if item["node"] == node]
            # This new dependent phase also measures nodes with zero predecessors.
            # All270 rows may eventually execute on one node. Compress metadata
            # rather than place a potentially128KiB JSON argument on execve.
            compressed = base64.b64encode(zlib.compress(json.dumps(items).encode("utf-8"))).decode("ascii")
            command = access.transport.python_command(ROW_TERMINAL_SOURCE, node, compressed, ROOT,
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("merge_prepared_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            expected = [dict(view=item["view"], layer=item["layer"], start=item["start"], task_id=item["task_id"],
                node=node, original_exit_code=0, original_exit_token_matches=True) for item in items]
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "EXACT_TAMU_FINAL_ROW_PREDECESSORS_ORIGINAL_EXIT_ZERO", node, 1004, 1008)
                    or facts.get("rows") != expected or facts.get("arrays_read") is not False):
                raise RuntimeError("TAMU new original row predecessor reconciliation differs")
            observed.extend(facts["rows"])
            if facts["merge_ready_at_capture"]:
                ready.append(node)
        if not ready:
            raise RuntimeError("no measured merge node has four affinity CPUs and8GiB; no merge submission")
        by_task = {item["task_id"]: item for item in observed}
        manifests = [dict(schema=SCHEMA, state="ALL_EXACT_ROW_PREDECESSORS_ORIGINAL_EXIT_ZERO", view=view,
            rows=[by_task[item["task_id"]] for item in rows if item["view"] == view]) for view in VIEWS]
        wire = json.dumps(manifests, separators=(",", ":")).encode("utf-8")
        if len(wire) > 65536:
            raise RuntimeError("new TAMU predecessor manifest batch exceeds64KiB")
        result = stream_request(session, PUBLISH_PREDECESSORS_SOURCE, wire, "predecessor_manifest_installation", SNAPSHOT)
        if (result.get("state") != "THREE_EXACT_TAMU_PREDECESSOR_MANIFESTS_INSTALLED_ONLY"
                or [(item["name"], item["rows"]) for item in result.get("installed", [])]
                    != [("row_predecessors__" + view + ".json", 90) for view in VIEWS]):
            raise RuntimeError("new TAMU exact merge predecessor publication differs")
    prepared = dict(state="THREE_DEPENDENT_TAMU_GRAPH_MERGES_PREPARED_NOT_SUBMITTED",
        tasks=[task_description(view, ready) for view in VIEWS], predecessors=len(rows), capacity_reserved=False)
    save("prepared_merges", prepared)
    return dict(state=prepared["state"], ready_node_pool=ready, predecessors=len(rows), scientific_execution=False)


def submit_merges():
    prepared = load("prepared_merges")
    tasks = prepared["tasks"]
    nodes = tasks[0]["allowed_nodes"]
    if (prepared.get("state") != "THREE_DEPENDENT_TAMU_GRAPH_MERGES_PREPARED_NOT_SUBMITTED"
            or tasks != [task_description(view, nodes) for view in VIEWS] or prepared.get("predecessors") != 270
            or not nodes or any(node not in NODES for node in nodes) or len(nodes) != len(set(nodes))
            or prepared.get("capacity_reserved") is not False):
        raise RuntimeError("new TAMU merge prepared scope differs")
    if any(task.get("signature") in {item["signature"] for item in tasks} for task in queue_tasks()):
        raise RuntimeError("new TAMU merge already has a queue identity")
    save("merge_submission_batch_intent", dict(state="THREE_TAMU_MERGE_OPPORTUNITIES_CONSUMED_IN_FIXED_ORDER"))
    receipts = [cli_once(task, "merge_" + task["key"]) for task in tasks]
    save("merge_receipts", receipts)
    return dict(state="THREE_DEPENDENT_TAMU_GRAPH_MERGES_SUBMITTED_ONLY", tasks=[item["task_id"] for item in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare-rows-remote", action="store_true")
    modes.add_argument("--submit-rows-prepared", action="store_true")
    modes.add_argument("--prepare-merges-remote", action="store_true")
    modes.add_argument("--submit-merges-prepared", action="store_true")
    args = parser.parse_args(argv)
    if not any(vars(args).values()):
        _, inventory = source_batch()
        print(json.dumps(dict(state="LOCAL_NEW_TAMU_ALL_PAIR_GRAPH_SCOPE_ONLY", source_inventory=inventory,
            views=VIEWS, final_row_tasks=270, targets_per_task=25, row_cpu=1, row_ram_mib=4096,
            merge_cpu=4, merge_ram_mib=8192, merge_tasks=3, scientific_execution=False), sort_keys=True))
        return 0
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError("canonical project cwd required")
    label = next(name for name, value in vars(args).items() if value)
    functions = dict(prepare_rows_remote=prepare_rows, submit_rows_prepared=submit_rows,
        prepare_merges_remote=prepare_merges, submit_merges_prepared=submit_merges)
    code = 2
    try:
        report = functions[label]()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_TAMU_GRAPH_NO_LATER_REMOTE_OR_CLI_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report["state"] != "LOCAL_TAMU_ROWS_NOT_ALL_DONE_ZERO_NO_INTENT_OR_SESSION":
        save(label + "_disposition", report)
    print(json.dumps(report, sort_keys=True), flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
