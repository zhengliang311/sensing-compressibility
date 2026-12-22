"""Separate the sole EEA source preparation from its sole Scheduleurm queue call.

Default is local-only. Root runs --prepare once, reviews its saved descriptor,
then runs --submit-prepared once with exec_command require_escalated. The latter
opens no Session and only invokes the established local Scheduleurm CLI.
"""
from __future__ import annotations

import argparse
import base64
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1b_eea_boundary_dispatch_20261017_r1"
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
SNAPSHOT = ROOT + "/code_snapshots/stage1b_eea_calendar_boundary_20261017_r1"
OUTPUT = ROOT + "/data/stage1b_eea_germany_calendar_boundary_20261017_r1"
NAMES = ("stage1b_epa_calendar_boundary_core_20261017.py",
         "stage1b_eea_calendar_boundary_adapter_20261017.py",
         "run_stage1b_eea_calendar_boundary_20261017.py")
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
CLI = r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd"
QUEUE = Path(r"C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json")
SCHEDULER_ENV = {"SCHEDULEURM_STATE_DIR": str(QUEUE.parent),
                 "SCHEDULEURM_NODES_FILE": str(QUEUE.parent / "nodes.json"),
                 "SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS": "0"}
SIGNATURE = "sensing-compressibility/eea-calendar-boundary-20261017-r1"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
ENV = {"PYTHONDONTWRITEBYTECODE": "1", "OMP_NUM_THREADS": "1",
       "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "PYTHONPATH": SNAPSHOT}

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('EEA new source installation host/account differs')
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);members=json.loads(sys.argv[3])
if output.exists():raise RuntimeError('new EEA output is occupied; no installation or replay')
if not snapshot.parent.is_dir() or not output.parent.is_dir():raise RuntimeError('formal parents absent')
snapshot.mkdir();installed=[]
for name,encoded in members:
    data=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(data)
    if (snapshot/name).read_bytes()!=data:raise RuntimeError('new EEA source copied-byte comparison failed')
    installed.append(dict(name=name,bytes=len(data)))
report=dict(state='NEW_EEA_BOUNDARY_SOURCE_INSTALLED_ONLY',snapshot=str(snapshot),
            installed=installed,copied_byte_comparison=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);output=pathlib.Path(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new EEA prerequisite node/account differs')
visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file() and
        (snapshot/name).stat().st_size==size for name,size in expected.items())
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-webtris')
manifest=root/'data/eea/metadata/eea_hourly_pm25_germany_L0_2018_2024_series_manifest.csv'
example=root/'data/eea/series/pm25_hourly_2018_2024/germany_L0/2018_2024/SPO.DE_DEBB007_PM2_dataGroup1.npz'
if (not visible or not manifest.is_file() or not 0<manifest.stat().st_size<=1048576
        or not example.is_file() or example.stat().st_size<=0
        or not os.access(manifest,os.R_OK) or not os.access(example,os.R_OK)):
    raise RuntimeError('new EEA source/manifest/example prerequisites are not visible')
if output.exists():raise RuntimeError('new EEA output identity is occupied; no replay')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_EEA_NODE_PREREQUISITES_OBSERVED_ONLY',node=node,uid=1004,gid=1008,
 source_visibility=True,input_visibility=True,
 input_sizes=dict(manifest_bytes=manifest.stat().st_size,fixed_example_npz_bytes=example.stat().st_size),
 output_unoccupied=True,mem_available_kib=memory,affinity_logical_cpu_count=affinity,
 resource_ready_at_capture=memory>=4194304 and affinity>=1,
 runtime_imports_repeated=False,values_header_repeated=False,
 values_or_completeness_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def read(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def source_members():
    members, inventory = [], []
    for name in NAMES:
        body = (LOCAL / "scripts/revision" / name).read_bytes()
        members.append((name, base64.b64encode(body).decode("ascii")))
        inventory.append({"name": name, "bytes": len(body)})
    # This three-file closure is small enough for the established command API.
    if len(json.dumps(members).encode("ascii")) > 65536:
        raise RuntimeError("new EEA three-source batch exceeds its fixed argument bound")
    return members, inventory


def exact_queue_matches():
    queue = json.loads(QUEUE.read_text(encoding="utf-8"))
    return [{key: task.get(key) for key in ("id", "status", "node", "signature")}
            for task in queue["tasks"] if task.get("signature") == SIGNATURE
            or NAMES[-1] in task.get("cmd", "")]


def request(connection, label, source, *args, node=None):
    command = transport.python_command(source, *args, environment=ENV)
    reply = connection.node(node, command, timeout=45) if node else connection.login(command, timeout=45)
    save(label, dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                    stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError(label + " incomplete; no further remote action or replay")
    return json.loads(reply.stdout)


def worker_command():
    return shlex.join(["timeout", "3600s", "env", *[key + "=" + value for key, value in ENV.items()],
                       PYTHON, "-B", SNAPSHOT + "/" + NAMES[-1], "--write"])


def validate_node_facts(node, facts):
    if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"))
            != ("NEW_EEA_NODE_PREREQUISITES_OBSERVED_ONLY", node, 1004, 1008)
            or not facts.get("source_visibility") or not facts.get("input_visibility")
            or not facts.get("output_unoccupied")
            or facts.get("runtime_imports_repeated") is not False
            or facts.get("values_header_repeated") is not False
            or facts.get("values_or_completeness_read") is not False
            or facts.get("scientific_execution") is not False
            or not isinstance(facts.get("input_sizes"), dict)
            or facts["input_sizes"].get("manifest_bytes", 0) <= 0
            or facts["input_sizes"].get("fixed_example_npz_bytes", 0) <= 0
            or "mem_available_kib" not in facts or "affinity_logical_cpu_count" not in facts
            or "resource_ready_at_capture" not in facts):
        raise RuntimeError("new EEA node source/input/output binding is incomplete; stop all remote action")


def prepared_descriptor(inventory, node_facts):
    if len(node_facts) != 6 or [item.get("node") for item in node_facts] != list(NODES):
        raise RuntimeError("all six fixed EEA node prerequisite captures are required")
    for node, facts in zip(NODES, node_facts):
        validate_node_facts(node, facts)
    return dict(state="EEA_BOUNDARY_PREPARED_NOT_SUBMITTED", signature=SIGNATURE,
                snapshot=SNAPSHOT, output=OUTPUT, source_inventory=inventory,
                allowed_nodes=list(NODES), command=worker_command(), cpu_cores=1, ram_mib=4096,
                max_auto_retry=0, result_directory_sync=False,
                resource_ready_nodes_at_preparation=[item["node"] for item in node_facts
                                                     if item.get("resource_ready_at_capture")],
                resource_note="Preparation is not future capacity; Scheduleurm places and the worker checks actual runtime/resources before values are decoded.",
                scientific_execution=False, scientific_acceptance=False)


def prepare():
    members, inventory = source_members()
    matches = exact_queue_matches()
    if matches:
        raise RuntimeError("an EEA boundary task already exists; no installation or duplicate submission")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT,
         output=OUTPUT, source_inventory=inventory, exact_queue_matches=matches,
         created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
    keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
    node_facts = []
    with KeyObservationSession(keys) as connection:
        installed = request(connection, "installation_result", INSTALL_SOURCE, SNAPSHOT, OUTPUT, json.dumps(members))
        if (installed.get("state") != "NEW_EEA_BOUNDARY_SOURCE_INSTALLED_ONLY"
                or installed.get("copied_byte_comparison") is not True or installed.get("installed") != inventory):
            raise RuntimeError("new EEA three-source installation is incomplete")
        expected = {item["name"]: item["bytes"] for item in inventory}
        for node in NODES:
            facts = request(connection, "prepared_" + node, NODE_SOURCE, node, SNAPSHOT,
                            json.dumps(expected), OUTPUT, node=node)
            validate_node_facts(node, facts)
            node_facts.append(facts)
    descriptor = prepared_descriptor(inventory, node_facts)
    save("prepared", descriptor)
    return descriptor


def submission_argv(descriptor):
    args = [CLI, "submit", "--description", "EEA physical-station training-only calendar boundary and three training folds",
            "--cmd", descriptor["command"], "--cwd", ROOT, "--signature", SIGNATURE,
            "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
            "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt",
            "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
            "--cpu-training-justification", "EEA calendar boundary is CPU-only preprocessing of training-period sensor observations, not neural training; one CPU and four GiB."]
    for node in NODES:
        args.extend(("--allowed-node", node))
    return args


def submit_prepared():
    """Root invokes this mode under exec_command require_escalated; no remote API."""
    descriptor = read("prepared")
    if (descriptor.get("state") != "EEA_BOUNDARY_PREPARED_NOT_SUBMITTED"
            or descriptor.get("signature") != SIGNATURE or descriptor.get("snapshot") != SNAPSHOT
            or descriptor.get("output") != OUTPUT or descriptor.get("command") != worker_command()
            or descriptor.get("allowed_nodes") != list(NODES)):
        raise RuntimeError("exact saved EEA prepared descriptor required")
    if not descriptor.get("resource_ready_nodes_at_preparation"):
        raise RuntimeError("all measured EEA node resources were held; no queue action")
    matches = exact_queue_matches()
    if matches:
        raise RuntimeError("EEA boundary task already exists; no duplicate queue action")
    save("submission_intent", dict(state="SOLE_EEA_QUEUE_ACTION_CONSUMED_BEFORE_CLI",
         descriptor=descriptor, exact_queue_matches=matches, require_escalated_for_cli=True))
    try:
        result = subprocess.run(submission_argv(descriptor), cwd=LOCAL, capture_output=True, text=True,
                                timeout=60, env={**os.environ, **SCHEDULER_ENV})
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True,
             stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, "CLI stdout"),
             stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, "CLI stderr")))
        raise RuntimeError("sole EEA queue outcome uncertain; never replay") from exc
    save("submission_result", dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    ids = re.findall(r"submitted (t\d+)", result.stdout, re.IGNORECASE)
    if result.returncode or len(ids) != 1:
        raise RuntimeError("sole EEA queue submission unconfirmed; never replay")
    receipt = dict(state="EEA_BOUNDARY_SUBMITTED_ONLY", task_id=ids[0], signature=SIGNATURE,
                   allowed_nodes=list(NODES), output=OUTPUT, snapshot=SNAPSHOT,
                   result_directory_sync=False, scientific_execution_confirmed=False, scientific_acceptance=False)
    save("receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true")
    mode.add_argument("--submit-prepared", action="store_true")
    args = parser.parse_args(argv)
    report, code = {"state": "LOCAL_EEA_CONTROLLER_PREPARED_ONLY", "scientific_acceptance": False}, 2
    label = "submission_disposition" if args.submit_prepared else "preparation_disposition"
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if not args.prepare and not args.submit_prepared:
            print(json.dumps(dict(report, snapshot=SNAPSHOT, output=OUTPUT, source_names=list(NAMES),
                                  allowed_node_pool=list(NODES), preparation_and_queue_separate=True), sort_keys=True))
            return 0
        report = prepare() if args.prepare else submit_prepared()
        code = 0
    except Exception as exc:
        report.update(state="HOLD_NO_FURTHER_REMOTE_OR_QUEUE_ACTION_NO_REPLAY",
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(label, report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
