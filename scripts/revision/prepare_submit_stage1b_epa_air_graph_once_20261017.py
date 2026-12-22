"""Prepare the EPA graph closure separately from local Scheduleurm submission.

Default is a local inventory only. --prepare-remote owns one exclusive stdin
installation and six fixed node prerequisite requests, then saves four commands.
--submit-prepared only reads that record and submits its four views once; only
this local queue-writing phase needs the operator's elevated shell permission.
The >128KiB source batch travels over SSH stdin, never a giant command argument.
"""
from __future__ import annotations

import argparse
import ast
import base64
import datetime
import json
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_epa_air_graph_dispatch_20261017_r2"
PRIOR_LOCAL_FAILURE = "logs/stage1b_epa_air_graph_dispatch_20261017_r1.preparation_disposition.json"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_epa_air_graph_20261017_r1"
BOUNDARY = ROOT + "/data/stage1b_epa_california_calendar_boundary_20261017_r1"
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
STATE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state")
QUEUE = STATE / "queue.json"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
VIEWS = ("full_training", "train2018_hold2019", "train2018_2019_hold2020", "train2018_2020_hold2021")
NEW = ("scripts/revision/stage1b_epa_air_graph_adapter_20261017.py",
       "scripts/revision/run_stage1b_epa_air_training_graph_20261017.py")
OUTPUTS = {view: ROOT + "/data/stage1b_epa_air_graph_20261017_r1__" + view for view in VIEWS}
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1",
       "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT}

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('EPA graph source install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2])
wire=sys.stdin.buffer.read(1048577)
if len(wire)>1048576:raise RuntimeError('new source batch exceeds its bounded stdin scope')
members=json.loads(wire)
if any(pathlib.Path(value).exists() for value in outputs.values()):raise RuntimeError('new graph output occupied')
if not snapshot.parent.is_dir():raise RuntimeError('original source snapshot parent absent')
snapshot.mkdir();installed=[]
for record in members:
    relative=pathlib.PurePosixPath(record['path'])
    if relative.is_absolute() or '..' in relative.parts:raise RuntimeError('source path differs')
    data=base64.b64decode(record['payload_b64'])
    if len(data)!=record['bytes']:raise RuntimeError('source payload size differs')
    path=snapshot/relative;path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(data)
    if path.read_bytes()!=data:raise RuntimeError('new installed source byte comparison failed')
    installed.append(dict(path=record['path'],bytes=len(data)))
report=dict(state='NEW_EPA_AIR_GRAPH_SOURCE_INSTALLED_ONLY',snapshot=str(snapshot),installed=installed,
            copied_byte_comparison=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);boundary=pathlib.Path(sys.argv[4]);outputs=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new EPA graph node/account differs')
sys.path.insert(0,str(snapshot))
import numpy,pandas,scipy,sklearn,joblib
import stage1b_epa_air_graph_adapter_20261017 as adapter
from scripts.revision import epa_pm25_hourly_cache,webtris_12week_cache,stage2_actionable_node_bandwidth
import sensingcompress.graphs.multilayer
modules=(adapter,epa_pm25_hourly_cache,webtris_12week_cache,stage2_actionable_node_bandwidth,sensingcompress.graphs.multilayer)
origins={module.__name__:str(pathlib.Path(module.__file__).resolve()) for module in modules}
if any(not pathlib.Path(value).is_relative_to(snapshot.resolve()) for value in origins.values()):
    raise RuntimeError('new EPA graph package imports are outside the installed closure')
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,
             scipy=scipy.__version__,sklearn=sklearn.__version__,joblib=joblib.__version__)
if (runtime['python'],runtime['numpy'])!=('3.10.14','2.1.3'):raise RuntimeError('original Python/NumPy runtime differs')
visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file() and
        (snapshot/name).stat().st_size==size for name,size in expected.items())
names=('manifest.json','train_model_input_z.npy','train_timestamps_us.npy','coordinates_lat_lon.npy','node_ids.npy','train_observed.npy')
input_views={view:all((boundary/view/name).is_file() for name in names) for view in outputs}
occupied=[view for view,path in outputs.items() if pathlib.Path(path).exists()]
mem=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));ready=visible and all(input_views.values()) and not occupied and mem>=8388608 and affinity>=4
print(json.dumps(dict(state='READY_NEW_EPA_AIR_GRAPH_PREREQUISITES_ONLY' if ready else 'HELD_NEW_EPA_AIR_GRAPH_PREREQUISITES_ONLY',
 node=node,uid=1004,gid=1008,runtime=runtime,new_source_visibility=visible,input_view_visibility=input_views,
 occupied_outputs=occupied,mem_available_kib=mem,affinity_logical_cpu_count=affinity,source_origins=origins,
 payloads_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def build_source_batch():
    import upload_stage2_pems_formal_code_workspace as uploader
    paths = uploader.dependency_closure(NEW)
    members, inventory = [], []
    for relative in paths:
        data = (LOCAL / relative).read_bytes()
        ast.parse(data, filename=relative, feature_version=(3, 10))
        target = PurePosixPath(relative).name if relative in NEW else relative
        members.append({"path": target, "bytes": len(data), "payload_b64": base64.b64encode(data).decode("ascii")})
        inventory.append({"source": relative, "path": target, "bytes": len(data),
                          "role": "new_entry" if relative in NEW else "unchanged_dependency"})
    wire = json.dumps(members, separators=(",", ":")).encode("ascii")
    if len(wire) > 1048576:
        raise RuntimeError("new source closure exceeds the fixed stdin batch bound")
    return wire, inventory


def retain_result(label, result, gateway):
    save(label, {"selected_gateway": gateway, "returncode": result.returncode,
                 "stdout": result.stdout, "stderr": result.stderr})
    if (result.returncode or result.stderr or len(result.stdout.encode("utf-8")) > 65536
            or len(result.stderr.encode("utf-8")) > 65536):
        raise RuntimeError(label + " incomplete; stop all subsequent remote action and submission")
    return json.loads(result.stdout)


def install(connection, wire):
    command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, json.dumps(OUTPUTS), environment=ENV)
    stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
    stdin.write(wire)
    stdin.flush()
    stdin.channel.shutdown_write()
    stdin.close()
    reply = transport.Result(transport.channel_text(stdout.read(65537), "new source stdout"),
                             transport.channel_text(stderr.read(65537), "new source stderr"),
                             stdout.channel.recv_exit_status())
    return retain_result("installation_result", reply, connection.selected_gateway)


def observe_node(connection, node, expected):
    command = transport.python_command(NODE_SOURCE, node, SNAPSHOT, json.dumps(expected), BOUNDARY,
                                       json.dumps(OUTPUTS), environment=ENV)
    reply = connection.node(node, command, timeout=45)
    result = retain_result("prepared_" + node, reply, connection.selected_gateway)
    if (result.get("node"), result.get("uid"), result.get("gid")) != (node, 1004, 1008):
        raise RuntimeError("new graph node result identity differs")
    return result


def submission_argv(view, command, ready):
    args = [CLI, "submit", "--description", "EPA Stage1B air graph and physical-node training structure " + view,
            "--cmd", command, "--cwd", ROOT, "--signature", "sensing-compressibility/epa-air-stage1b-20261017-r1/" + view,
            "--project", "sensing-compressibility", "--cpu", "4", "--ram-mb", "8192", "--vram", "0",
            "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt",
            "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
            "--cpu-training-justification", "EPA Stage1B graphs and small dense node spectra are CPU-only scientific computation, not neural training; four CPU cores per independent fitting view."]
    for node in ready:
        args.extend(("--allowed-node", node))
    return args


def prepare_task(view, ready):
    command = shlex.join(["timeout", "14400s", "env", *[key + "=" + value for key, value in ENV.items()],
                          PYTHON, "-B", SNAPSHOT + "/run_stage1b_epa_air_training_graph_20261017.py",
                          "--view", view, "--jobs", "4", "--write"])
    return {"view": view, "command": command, "argv": submission_argv(view, command, ready),
            "allowed_nodes": list(ready), "cpu_cores": 4, "ram_mib": 8192,
            "max_auto_retry": 0, "result_sync": False, "output": OUTPUTS[view]}


def submit(task):
    view = task["view"]
    save("submission_" + view + "_intent", dict(task, state="SOLE_VIEW_CONSUMED_BEFORE_CLI"))
    environment = dict(os.environ)
    environment.update(SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / "nodes.json"))
    try:
        result = subprocess.run(task["argv"], cwd=LOCAL,
                                env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save("submission_" + view + "_result", {"uncertain": True,
             "stdout": None if exc.stdout is None else transport.channel_text(exc.stdout, "CLI stdout"),
             "stderr": None if exc.stderr is None else transport.channel_text(exc.stderr, "CLI stderr")})
        raise RuntimeError("sole view submission uncertain; no later view or replay") from exc
    save("submission_" + view + "_result", {"returncode": result.returncode,
         "stdout": result.stdout, "stderr": result.stderr})
    ids = re.findall(r"submitted (t\d+)", result.stdout, re.IGNORECASE)
    if result.returncode or len(ids) != 1:
        raise RuntimeError("sole view submission unconfirmed; no later view or replay")
    receipt = {"view": view, "task_id": ids[0], "output": OUTPUTS[view], "scientific_acceptance": False}
    save("submission_" + view + "_receipt", receipt)
    return receipt


def require_new_task_queue_absence():
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    matching = [{key: item.get(key) for key in ("id", "status", "node", "signature")}
                for item in queue["tasks"]
                if str(item.get("signature", "")).startswith("sensing-compressibility/epa-air-stage1b-20261017-r1/")
                or "run_stage1b_epa_air_training_graph_20261017.py" in item.get("cmd", "")]
    if matching:
        raise RuntimeError("new EPA graph task already exists; no installation or duplicate submission")
    return matching


def prepare_remote(wire, inventory, report):
    matching = require_new_task_queue_absence()
    expected = {record["path"]: record["bytes"] for record in inventory}
    save("preparation_intent", {"state": "CONSUMED_BEFORE_SESSION", "snapshot": SNAPSHOT,
         "outputs": OUTPUTS, "source_inventory": inventory, "stdin_wire_bytes": len(wire),
         "current_exact_task_queue_matches": matching,
         "prior_local_pre_session_failure": {"disposition": PRIOR_LOCAL_FAILURE,
             "error": "No module named 'scripts.revision'", "remote_requests": 0,
             "source_installation_attempted": False, "remote_identity_still_unattempted": True},
         "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with KeyObservationSession(keys) as connection:
        installed = install(connection, wire)
        if (installed.get("state") != "NEW_EPA_AIR_GRAPH_SOURCE_INSTALLED_ONLY"
                or installed.get("copied_byte_comparison") is not True
                or installed.get("installed") != [{"path": record["path"], "bytes": record["bytes"]}
                                                  for record in inventory]):
            raise RuntimeError("new source installation does not match the exact stdin closure")
        for node in NODES:
            facts = observe_node(connection, node, expected)
            if facts.get("state") == "READY_NEW_EPA_AIR_GRAPH_PREREQUISITES_ONLY":
                ready.append(node)
            elif facts.get("state") != "HELD_NEW_EPA_AIR_GRAPH_PREREQUISITES_ONLY":
                raise RuntimeError("new graph node prerequisite state differs")
    if not ready:
        raise RuntimeError("no new graph node prerequisites ready; no prepared submissions")
    prepared = {"state": "EPA_GRAPH_PREPARED_NOT_SUBMITTED", "snapshot": SNAPSHOT,
                "ready_node_pool": ready, "tasks": [prepare_task(view, ready) for view in VIEWS],
                "source_inventory": inventory, "capacity_reserved": False,
                "fresh_placement_and_worker_checks_required": True,
                "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    save("prepared", prepared)
    report.update(state=prepared["state"], ready_node_pool=ready,
                  prepared_record=str(BASE) + ".prepared.json")


def read_prepared():
    path = Path(str(BASE) + ".prepared.json")
    prepared = json.loads(path.read_text(encoding="utf-8"))
    ready = prepared.get("ready_node_pool", [])
    if (prepared.get("state") != "EPA_GRAPH_PREPARED_NOT_SUBMITTED"
            or prepared.get("snapshot") != SNAPSHOT
            or not ready or len(ready) != len(set(ready)) or any(node not in NODES for node in ready)
            or prepared.get("capacity_reserved") is not False
            or prepared.get("fresh_placement_and_worker_checks_required") is not True
            or prepared.get("tasks") != [prepare_task(view, ready) for view in VIEWS]):
        raise RuntimeError("prepared fixed EPA commands or node pool differ; no submission")
    return prepared


def submit_prepared(report):
    prepared = read_prepared()
    matching = require_new_task_queue_absence()
    save("submission_phase_intent", {"state": "CONSUMED_BEFORE_FIRST_CLI",
         "prepared_record": str(BASE) + ".prepared.json", "views": list(VIEWS),
         "current_exact_task_queue_matches": matching,
         "created_utc": datetime.datetime.now(datetime.timezone.utc).isoformat()})
    report["ready_node_pool"] = prepared["ready_node_pool"]
    for task in prepared["tasks"]:
        report["submitted"].append(submit(task))
    report["state"] = "FOUR_EPA_STAGE1B_TRAINING_VIEW_TASKS_SUBMITTED_ONLY"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phases = parser.add_mutually_exclusive_group()
    phases.add_argument("--prepare-remote", action="store_true")
    phases.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    phase = "submission" if args.submit_prepared else "preparation"
    report = {"state": "LOCAL_EPA_GRAPH_PREPARATION_PENDING", "phase": phase,
              "submitted": [], "scientific_acceptance": False}
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if args.submit_prepared:
            submit_prepared(report)
        else:
            wire, inventory = build_source_batch()
            report.update(source_inventory=inventory, source_files=len(inventory),
                          source_bytes=sum(record["bytes"] for record in inventory),
                          source_stdin_wire_bytes=len(wire))
            if not args.prepare_remote:
                report.update(state="LOCAL_PREPARED_NOT_INSTALLED_NOT_SUBMITTED", proposed_views=list(VIEWS),
                              allowed_node_pool=list(NODES), stdin_batch_required=True)
                print(json.dumps(report, sort_keys=True))
                return 0
            prepare_remote(wire, inventory, report)
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY",
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
