"""Install two new axis-only assets; four one-shot Scheduleurm metadata tasks."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
ROOT = "/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2"
NAME = "stage1b_expanded_air_source_axis_20261021_r1"
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
KEYS = ("epa_west_us_L1", "epa_us_L2", "eea_west_central_europe_L1", "eea_europe_L2")
NODES = tuple(f"node{i:03d}" for i in range(2, 7))
PREFIX = "sensing-compressibility/expanded-air-source-axis-20261021-r1/"

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('source-axis install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);root=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('source-axis two-member installation exceeds64KiB')
members=json.loads(wire)
if [row['name'] for row in members]!=['stage1b_expanded_air_source_axis_20261021_r1.py','stage1b_expanded_air_source_axis_20261021_r1.json']:
    raise RuntimeError('fixed source-axis two-member scope differs')
config=json.loads(base64.b64decode(members[1]['body_b64']))
if snapshot.exists() or any((root/('data/'+config['schema']+'__'+row['key'])).exists() for row in config['cases']):
    raise RuntimeError('new source-axis snapshot/output occupied; no replay')
snapshot.mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_b64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('source-axis new source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('source-axis first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
report=dict(state='TWO_NEW_SOURCE_AXIS_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE = r'''
import json,os,pathlib,socket,sys
node,snapshot,python=sys.argv[1:4];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('source-axis compute host/account differs')
if not (snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes'] for row in members):
    raise RuntimeError('new source-axis two-member visibility differs')
config=json.loads((snapshot/'stage1b_expanded_air_source_axis_20261021_r1.json').read_text())
paths=[pathlib.Path(python)]
for case in config['cases']:
    root=pathlib.Path(case['source_root']);paths.append(root/case['metadata'])
    if case['family']=='EPA':paths.append(root/case['source'])
    elif not (root/case['series_directory']).is_dir():raise RuntimeError('EEA declared original series directory not visible')
if any(not path.is_file() or not os.access(path,os.R_OK) for path in paths):raise RuntimeError('source-axis original source/core/runtime files not visible')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='SOURCE_AXIS_NEW_VISIBILITY_AND_RESOURCES_ONLY',node=node,uid=1004,gid=1008,
    files_visible=True,mem_available_kib=memory,affinity_logical_cpus=affinity,load1m=os.getloadavg()[0],
    ready_at_capture=memory>=524288 and affinity>=1,capacity_reserved=False,arrays_read=False,
    accepted_environment_import_repeated=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def source_members():
    config_path = LOCAL / ("configs/" + NAME + ".json")
    config = json.loads(config_path.read_text(encoding="utf-8"))
    observed = json.loads((LOCAL / config["source_observation"]).read_text(encoding="utf-8"))
    if config["schema"] != NAME or tuple(case["key"] for case in config["cases"]) != KEYS:
        raise ValueError("fixed new source-axis coordinates differ")
    for case in config["cases"]:
        old = next(row for row in observed["cases"] if (row["family"], row["view"]) == (case["family"], case["view"]))
        entries = old["metadata"] if isinstance(old["metadata"], list) else [old["metadata"]]
        if not any((row["path"], row["bytes"], row["present"]) ==
                   (case["source_root"] + "/" + case["metadata"], case["metadata_bytes"], True) for row in entries):
            raise ValueError("new case metadata is not the already observed original source")
        if case["family"] == "EPA":
            row = old["original_unimputed_arrays_metadata"]
            if (row["path"], row["bytes"], row["present"]) != (case["source_root"] + "/" + case["source"], case["source_bytes"], True):
                raise ValueError("EPA original array source binding differs")
        elif old["unimputed_series_directory"]["path"] != case["source_root"] + "/" + case["series_directory"]:
            raise ValueError("EEA original directory binding differs")
    paths = [LOCAL / ("scripts/revision/" + NAME + ".py"), config_path]
    ast.parse(paths[0].read_text(encoding="utf-8"), feature_version=(3, 10))
    return [dict(name=path.name, bytes=path.stat().st_size,
                 body_b64=base64.b64encode(path.read_bytes()).decode("ascii")) for path in paths]


def require_unattempted():
    if any(Path(str(BASE) + "." + key + "_intent.json").exists() for key in KEYS):
        raise RuntimeError("source-axis family already has an actual intent; no batch replay")
    if any((row.get("signature") or "").startswith(PREFIX) or NAME in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("source-axis task already has a current scheduler identity")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NAME in line for line in stream):
                raise RuntimeError("source-axis family already has an archived scheduler identity")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
        raise RuntimeError("source-axis selected request incomplete; no later request/replay")
    return json.loads(reply.stdout)


def prepare():
    require_unattempted(); members = source_members()
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    save("preparation_intent", dict(state="NEW_SOURCE_AXIS_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, ROOT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(members).encode()); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(32769), "axis install stdout"),
            access.transport.channel_text(stderr.read(32769), "axis install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", result, session.selected_gateway)
        if installed.get("members") != inventory or installed.get("state") != "TWO_NEW_SOURCE_AXIS_MEMBERS_INSTALLED_ONLY":
            raise RuntimeError("source-axis first installation report differs")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, PYTHON, json.dumps(inventory),
                environment={"PYTHONDONTWRITEBYTECODE": "1", "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"})
            value = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (value.get("state"), value.get("node"), value.get("uid"), value.get("gid"), value.get("files_visible")) != (
                    "SOURCE_AXIS_NEW_VISIBILITY_AND_RESOURCES_ONLY", node, 1004, 1008, True):
                raise RuntimeError("source-axis new node visibility identity differs")
            if value["ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no measured source-visible node has one CPU and512MiB")
    report = dict(state="FOUR_SOURCE_AXIS_SHARDS_PREPARED_NOT_SUBMITTED", allowed_nodes=ready,
        excluded_unknown_nodes=["node001"], capacity_reserved=False,
        tasks=[description(key, ready) for key in KEYS], scientific_acceptance=False)
    save("prepared", report)
    return report


def description(key, nodes):
    command = shlex.join(["timeout", "1200s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1",
        "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", "CUDA_VISIBLE_DEVICES=-1", PYTHON, "-B",
        SNAPSHOT + "/" + NAME + ".py", "--case", key, "--write"])
    argv = [records.CLI, "submit", "--description", "Air original source physical-axis closure " + key,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + key, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "512", "--vram", "0", "--max-auto-retry", "0",
        "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(key=key, command=command, argv=argv, signature=PREFIX + key, allowed_nodes=list(nodes),
                output=ROOT + "/data/" + NAME + "__" + key, cpu=1, ram_mib=512, result_sync=False)


def submit():
    require_unattempted(); source_members(); prepared = load("prepared")
    nodes, tasks = prepared["allowed_nodes"], prepared["tasks"]
    if (prepared.get("state") != "FOUR_SOURCE_AXIS_SHARDS_PREPARED_NOT_SUBMITTED" or not nodes
            or any(node not in NODES for node in nodes) or len(set(nodes)) != len(nodes)
            or tasks != [description(key, nodes) for key in KEYS]):
        raise RuntimeError("four exact new source-axis prepared commands differ")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for task in tasks:
        key = task["key"]; save(key + "_intent", dict(task, state="SOLE_SOURCE_AXIS_TASK_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + key + "_" + channel + ".txt") for channel in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            child = subprocess.Popen(task["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = child.wait(timeout=60)
            except subprocess.TimeoutExpired:
                child.kill()
                save(key + "_result", dict(uncertain=True, reason="sole CLI exceeded60s", stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("source-axis sole CLI outcome uncertain; no later task or replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode())
        save(key + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("source-axis sole CLI unconfirmed; no later task or replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"),
                actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
                task["signature"], task["command"], ROOT, 1, 512, nodes, 0):
            raise RuntimeError("source-axis actual scheduler identity/resources differ; stop")
        receipt = dict(task, state="SOURCE_AXIS_TASK_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        save(key + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="FOUR_SOURCE_AXIS_TASKS_SUBMITTED_ONLY", tasks=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical source-axis project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SOURCE_AXIS_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
