"""Install/admit then submit the new seq18 midpoint scalar prerequisite once."""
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
import stage1_v10k_seq18_midpoint_scalar_20261023_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
SNAPSHOT, OUTPUT = str(worker.SNAPSHOT), str(worker.OUTPUT)
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
NAMES = (NAME + ".py", NAME + ".json")
NODES = ("node002", "node003", "node006")
SIGNATURE = "sensing-compressibility/v10k-seq18-midpoint-scalar-20261023-r1"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
    MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1")

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);output=pathlib.Path(sys.argv[3]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('midpoint source install host/account differs')
if len(wire)>65536 or snapshot.exists() or output.exists():raise RuntimeError('new midpoint source/output occupied or oversized')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('exact midpoint worker/config required')
snapshot.mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_b64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('new midpoint source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new midpoint first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
report=dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE = r'''
import json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('midpoint visibility node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes'] for row in members):raise RuntimeError('new midpoint member visibility differs')
runtime=pathlib.Path(python);numpy_init=runtime.parent.parent/'lib/python3.10/site-packages/numpy/__init__.py'
if any(not p.is_file() or not os.access(p,os.R_OK) for p in (runtime,numpy_init)) or not os.access(runtime,os.X_OK):raise RuntimeError('accepted runtime files not visible')
observed=[]
for role,row in inputs.items():
    path=pathlib.Path(row['path'])
    if not path.is_file() or not os.access(path,os.R_OK):raise RuntimeError('midpoint scalar/source input absent: '+role)
    size=path.stat().st_size
    if not 0<size<=row['max_bytes'] or ('existing_observed_size' in row and size!=row['existing_observed_size']):raise RuntimeError('midpoint scalar/source input size differs: '+role)
    observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes']))
if pathlib.Path(output).exists():raise RuntimeError('new midpoint output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_MIDPOINT_SOURCES_SCALARS_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,
    inputs=observed,mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],captured_epoch=time.time(),
    resource_ready_at_capture=memory>=1048576 and affinity>=1,capacity_reserved=False,
    arrays_read=False,runtime_import_repeated=False,old_hashes_computed=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if (config.get("schema"), config.get("root"), config.get("sequence"), config.get("split")) != (NAME, ROOT, 18, .96875):
        raise RuntimeError("exact new seq18 midpoint binding required")
    accepted = config["accepted_lower"]
    expected = dict(task_id="t18549", run_id=worker.LOWER_RUN, prefix=worker.LOWER_PREFIX,
        interval=worker.LOWER_INTERVAL, n_eigenpairs=119, eigenvalue_min=.9625058426192565, eigenvalue_max=.9686627669865958)
    if accepted != expected or set(config["files"]) != {"lower_json", "lower_npz", "parent_json", "parent_npz"}:
        raise RuntimeError("actual119-mode child and only four scalar originals required")
    for role, state in (("main", "SCIENTIFICALLY_ACCEPTED_CHILD_ONLY"), ("independent", "SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY")):
        review = json.loads((LOCAL / config["child_acceptance"][role]).read_text(encoding="utf-8"))
        if review.get("state") != state or review.get(role) != "PASS" or any(review.get(k) != v for k, v in expected.items()):
            raise RuntimeError("real main and independent child-only acceptance required before preparation")
    return config


def require_unattempted():
    rows = records.queue_tasks()
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in rows):
        raise RuntimeError("midpoint actual scheduler identity already exists; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream):
                raise RuntimeError("midpoint archived identity already exists; no replay")
    if Path(str(BASE) + ".submission_intent.json").exists():
        raise RuntimeError("midpoint sole actual intent already consumed")
    return [dict(task_id=row.get("id"), status=row.get("status"), node=row.get("node"),
        cpu_cores=row.get("cpu_cores"), ram_mb=row.get("ram_mb")) for row in rows
        if row.get("status") not in ("done", "failed", "cancelled")]


def source_inputs(config):
    return dict(config["files"], comparator=dict(path=str(worker.ORIGINAL), max_bytes=65536),
        tree=dict(path=str(worker.TREE), max_bytes=65536, existing_observed_size=18217))


def task(nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--write"])
    argv = [records.CLI, "submit", "--description", "V10k accepted119 lower vs historical parent midpoint scalar prerequisite",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "1024", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only119-mode scalar comparison and true midpoint neighbors; no graph fit, eigensolve or residual validator."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(sequence=18, signature=SIGNATURE, command=command, argv=argv, allowed_nodes=list(nodes),
        output=OUTPUT, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("midpoint selected request failed/incomplete; no later action or replay")
    return json.loads(reply.stdout)


def prepare():
    config = definition(); account = require_unattempted(); members = []
    for name in NAMES:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = path.read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new midpoint installation exceeds64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    inputs = source_inputs(config); ready = []
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", source_binding=config,
        members=inventory, current_scheduler_account=account, excluded_unknown_nodes=["node001", "node004", "node005"], scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(65537), "midpoint install stdout"),
            access.transport.channel_text(stderr.read(65537), "midpoint install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", result, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new midpoint installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("visibility_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            observed = facts.get("inputs", [])
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("NEW_MIDPOINT_SOURCES_SCALARS_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or any(facts.get(k) is not False for k in ("arrays_read", "runtime_import_repeated", "old_hashes_computed", "scientific_execution"))
                    or {row.get("role") for row in observed} != set(inputs) or len(observed) != 6
                    or any(row.get("path") != inputs[row["role"]]["path"] or row.get("max_bytes") != inputs[row["role"]]["max_bytes"]
                        or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= row["max_bytes"]
                        or ("existing_observed_size" in inputs[row["role"]] and row["bytes"] != inputs[row["role"]]["existing_observed_size"]) for row in observed)):
                raise RuntimeError("fixed six scalar/source visibility facts differ")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no eligible input-visible node has one CPU and1GiB; no replay")
    prepared = dict(state="MIDPOINT_SCALAR_PREPARED_NOT_SUBMITTED", source_binding=config,
        tasks=[task(ready)], members=inventory, capacity_reserved=False, scientific_execution=False)
    save("prepared", prepared); return prepared


def submit():
    config = definition(); account = require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared.get("tasks", []); nodes = tasks[0].get("allowed_nodes", []) if len(tasks) == 1 else []
    if (prepared.get("state") != "MIDPOINT_SCALAR_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes) or tasks != [task(nodes)]):
        raise RuntimeError("exact sole prepared midpoint task required")
    item = tasks[0]; save("submission_intent", dict(item, state="CONSUMED_BEFORE_SOLE_CLI", current_scheduler_account=account))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + name + ".txt") for name in ("stdout", "stderr")]
    with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
        child = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try:
            code = child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            child.kill(); save("submission_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
            raise RuntimeError("sole midpoint CLI uncertain; no replay")
    bodies = []
    for path in paths:
        with path.open("rb") as stream:
            bodies.append(stream.read(65537))
    result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("sole midpoint actual queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (SIGNATURE, item["command"], ROOT, 1, 1024, nodes, 0):
        raise RuntimeError("actual midpoint scheduler identity/resource differs")
    receipt = dict(item, task_id=ids[0], state="MIDPOINT_SCALAR_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    save("submission_receipt", receipt); save("receipts", [receipt]); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_MIDPOINT_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
