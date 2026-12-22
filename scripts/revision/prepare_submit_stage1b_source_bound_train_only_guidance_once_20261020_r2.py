"""Five sole source-bound guidance joins; no deployment science on the login."""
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
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared
import stage1b_source_bound_train_only_guidance_20261020_r2 as worker

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
SCHEMA = worker.NAME
BASE = LOCAL / ("logs/" + SCHEMA + ".dispatch")
SNAPSHOT = ROOT + "/code_snapshots/" + SCHEMA
NEW = SCHEMA + ".py"
CASES = tuple(worker.CASES)
OUTPUTS = {case: str(worker.locations(case)["output"]) for case in CASES}
PREFIX = "sensing-compressibility/source-bound-train-only-guidance-20261020-r2/"
ACCEPTANCE = LOCAL / "logs/stage1b_full_training_complete_ranking_scientific_acceptance_20261020_r1.json"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONPATH=SNAPSHOT)

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('guidance install account differs')
if len(wire)>65536 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new guidance source/output occupied or wire oversized')
member=json.loads(wire);body=base64.b64decode(member['payload_b64'],validate=True)
if member['name']!='stage1b_source_bound_train_only_guidance_20261020_r2.py' or len(body)!=member['bytes']:raise RuntimeError('new guidance member differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('guidance first source copy differs')
report=dict(state='GUIDANCE_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
import numpy,scipy
node,snapshot,name,size=sys.argv[1:5];snapshot=pathlib.Path(snapshot);inputs=json.loads(sys.argv[5]);outputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('guidance visibility node/account differs')
if sys.version.split()[0]!='3.10.14' or numpy.__version__!='2.1.3' or pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python').resolve():raise RuntimeError('guidance original runtime differs')
if not (snapshot/'SOURCE_READY.json').is_file() or not (snapshot/name).is_file() or (snapshot/name).stat().st_size!=int(size):raise RuntimeError('guidance new source not visible')
if not all(pathlib.Path(p).is_file() and os.access(p,os.R_OK) for p in inputs) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('guidance original dependencies/output differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='GUIDANCE_SOURCES_AND_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__),mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def prior_acceptance():
    value = json.loads(ACCEPTANCE.read_text(encoding="utf-8"))
    if (value.get("state") != "SCIENTIFICALLY_ACCEPTED_FIVE_FULL_TRAINING_COMPLETE_NODE_ORDERS_ONLY"
            or value.get("independent_review_passed") is not True
            or value.get("accepted_task_ids") != [worker.CASES[case]["ranking_task"] for case in CASES]
            or [(row["case"], row["task_id"], row["original_graph_task"], row["N"], row["K"], row["axis_dtype"])
                for row in value.get("results", [])] != [(case, item["ranking_task"], item["graph_task"], item["N"], item["K"], item["dtype"])
                for case, item in worker.CASES.items()]):
        raise RuntimeError("five accepted original rankings with their own graph/axis/N/K are required")
    return value


def require_new_family():
    if any((task.get("signature") or "").startswith(PREFIX) or NEW in (task.get("cmd") or "") for task in shared.records.queue_tasks()):
        raise RuntimeError("source-bound guidance actual family already exists; no duplicate")


def task(case, nodes):
    command = shlex.join(["timeout", "600s", "env", *[k + "=" + v for k, v in ENV.items()], PYTHON, "-B", SNAPSHOT + "/" + NEW, "--case", case, "--write"])
    argv = [shared.records.CLI, "submit", "--description", "Source-bound original full-training deployment guidance " + case,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + case, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only source-axis join of accepted full-training guidance assets; no graph fitting, eigensolve, ranking rebuild or Stage2 computation."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(case=case, command=command, signature=PREFIX + case, argv=argv, output=OUTPUTS[case], allowed_nodes=list(nodes),
                cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
        raise RuntimeError("guidance selected request incomplete; no later request or queue action")
    return json.loads(reply.stdout)


def runtime_command(source, *arguments):
    encoded = base64.b64encode(source.encode("utf-8")).decode("ascii")
    driver = "import base64;exec(compile(base64.b64decode(" + repr(encoded) + "),'<guidance-visibility>','exec'))"
    return shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", "-c", driver, *arguments])


def prepare():
    acceptance = prior_acceptance()
    require_new_family()
    body = (LOCAL / "scripts/revision" / NEW).read_bytes()
    ast.parse(body, filename=NEW, feature_version=(3, 10))
    member = dict(name=NEW, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii"))
    wire = json.dumps(member).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("single guidance source exceeds bounded64KiB installation wire")
    bindings = {case: worker.definition(case) for case in CASES}
    inputs = sorted({PYTHON, *(path for case in CASES for path in worker.required_files(case))})
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT, source_bytes=len(body),
        source_bindings=bindings, accepted_ranking_tasks=acceptance["accepted_task_ids"], outputs=OUTPUTS, arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        command = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(list(OUTPUTS.values())), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(32769), "guidance install stdout"),
            shared.transport.channel_text(stderr.read(32769), "guidance install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("name"), installed.get("bytes"), installed.get("first_copy_bytes_compared")) != ("GUIDANCE_SOURCE_INSTALLED_ONLY", NEW, len(body), True):
            raise RuntimeError("guidance new source installation not confirmed")
        for node in NODES:
            source = runtime_command(VISIBILITY, node, SNAPSHOT, NEW, str(len(body)), json.dumps(inputs), json.dumps(list(OUTPUTS.values())))
            facts = retain("prepared_" + node, session.node(node, source, timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("arrays_read")) != ("GUIDANCE_SOURCES_AND_RUNTIME_VISIBLE_ONLY", node, 1004, 1008, False):
                raise RuntimeError("guidance visibility scope differs")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no input-visible original-runtime CPU node has one CPU and4GiB")
    report = dict(state="FIVE_GUIDANCE_JOINS_PREPARED_NOT_SUBMITTED", tasks=[task(case, ready) for case in CASES], source_bindings=bindings)
    save("prepared", report)
    return dict(state=report["state"], tasks=5, allowed_nodes=ready, scientific_acceptance=False)


def submit():
    prior_acceptance()
    require_new_family()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared["tasks"]
    nodes = tasks[0]["allowed_nodes"]
    if (prepared.get("state") != "FIVE_GUIDANCE_JOINS_PREPARED_NOT_SUBMITTED" or not nodes
            or any(node not in NODES for node in nodes) or tasks != [task(case, nodes) for case in CASES]
            or prepared.get("source_bindings") != {case: worker.definition(case) for case in CASES}):
        raise RuntimeError("exact five original-source guidance tasks required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE), SCHEDULEURM_NODES_FILE=str(shared.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = "submission_" + item["case"]
        save(label + "_intent", dict(item, state="SOLE_GUIDANCE_JOIN_CONSUMED_BEFORE_CLI"))
        try:
            reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + "_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError("guidance queue outcome uncertain; no replay or later action") from exc
        save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
        if reply.returncode or len(ids) != 1:
            raise RuntimeError("guidance sole queue outcome unconfirmed; no replay or later action")
        receipt = dict(item, task_id=ids[0], state="GUIDANCE_JOIN_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        save(label + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="FIVE_GUIDANCE_JOINS_SUBMITTED_ONLY", task_ids=[item["task_id"] for item in receipts], scientific_acceptance=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_GUIDANCE_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); sys.exit(code)
