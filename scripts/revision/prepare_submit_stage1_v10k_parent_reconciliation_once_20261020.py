"""Prepare the fixed seq2/4 scalar comparisons, then submit each once."""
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
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
import stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1.dispatch"
ROOT, SNAPSHOT, PYTHON = worker.ROOT, worker.SNAPSHOT, worker.PYTHON
NODES, SEQUENCES = records.NODES, (2, 4)
NEW = worker.NAME + ".py"
CONFIG = LOCAL / "configs" / (worker.NAME + ".json")
PREFIX = "sensing-compressibility/v10k-parent-reconciliation-20261020-r1/"
OUTPUTS = {sequence: ROOT + "/logs/" + worker.NAME + "/sequence" + str(sequence) for sequence in SEQUENCES}
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1",
           MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1")

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('parent source installation account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('parent three-member wire exceeds64KiB')
members=json.loads(wire)
expected=['stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1.py',
    'stage1_v10k_postpilot_parent_comparison_20261007.py','configs/sequence2_4.json']
if [m['name'] for m in members]!=expected:raise RuntimeError('fixed parent source members differ')
if snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):
    raise RuntimeError('new parent snapshot or comparison output already occupied')
snapshot.mkdir();(snapshot/'configs').mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('parent first source byte count differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('parent first source copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='FIXED_PARENT_THREE_MEMBERS_INSTALLED_ONLY',members=installed,
    first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot=sys.argv[1:3];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[3]);outputs=json.loads(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('parent new dependency visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new parent source READY missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=member['bytes']:
        raise RuntimeError('new parent installed source visibility differs')
binding=json.loads((snapshot/'configs/sequence2_4.json').read_text())
if binding['schema']!='stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1' or binding['sequences']!=[2,4]:
    raise RuntimeError('fixed parent binding visibility differs')
observed=[]
for sequence in ('2','4'):
    files=binding['targets'][sequence]['files']
    if set(files)!={'lower_summary','upper_publication','upper_summary','upper_npz','parent_summary','parent_npz'}:
        raise RuntimeError('fixed six parent metadata/scalar inputs differ')
    for role,record in files.items():
        path=pathlib.Path(record['path'])
        if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=record['size']:
            raise RuntimeError('parent original dependency absent or changed size: '+sequence+'/'+role)
        observed.append(dict(sequence=int(sequence),role=role,bytes=record['size']))
python=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
numpy=python.parent.parent/'lib/python3.10/site-packages/numpy/__init__.py'
if not python.is_file() or not os.access(python,os.X_OK) or not numpy.is_file():
    raise RuntimeError('existing observed parent runtime files not visible')
if any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new parent comparison output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='FIXED_PARENT_ORIGINAL_INPUTS_VISIBLE_ONLY',node=node,uid=1004,gid=1008,
    inputs=observed,mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],
    resource_ready_at_capture=memory>=1048576 and affinity>=1,capacity_reserved=False,
    arrays_read=False,old_input_hashes_recomputed=False,runtime_reimported=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def require_new_family():
    if any((task.get("signature") or "").startswith(PREFIX) or NEW in (task.get("cmd") or "")
           for task in records.queue_tasks()):
        raise RuntimeError("new parent comparison family already has an actual queue identity")


def source_batch():
    paths = ((NEW, LOCAL / "scripts/revision" / NEW),
             (worker.COMPARATOR, LOCAL / "scripts/revision" / worker.COMPARATOR),
             ("configs/sequence2_4.json", CONFIG))
    members, inventory = [], []
    for name, path in paths:
        body = path.read_bytes()
        if path.suffix == ".py":
            ast.parse(body, filename=name, feature_version=(3, 10))
        else:
            binding = json.loads(body)
            if binding.get("schema") != worker.SCHEMA or binding.get("sequences") != [2, 4]:
                raise RuntimeError("only the actual fixed seq2/4 parent manifest is installable")
        inventory.append(dict(name=name, bytes=len(body)))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("parent three-member source batch exceeds64KiB")
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode("utf-8")) > 65536:
        raise RuntimeError("selected parent request incomplete; no later remote or CLI action")
    return json.loads(reply.stdout)


def install_once(session, wire):
    command = transport.python_command(INSTALL, SNAPSHOT, json.dumps(list(OUTPUTS.values())),
                                       environment={"PYTHONDONTWRITEBYTECODE": "1"})
    stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
    stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
    reply = transport.Result(transport.channel_text(stdout.read(65537), "parent install stdout"),
        transport.channel_text(stderr.read(65537), "parent install stderr"), stdout.channel.recv_exit_status())
    return retain("installation_result", reply, session.selected_gateway)


def task(sequence, nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NEW, "--sequence", str(sequence), "--binding", worker.BINDING])
    argv = [records.CLI, "submit", "--description", "V10k accepted-child scalar parent reconciliation seq" + str(sequence),
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + "seq" + str(sequence),
        "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "1024", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging",
        "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only original scalar eigenvalue/modal comparison; no training or new eigensolve."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(sequence=sequence, signature=PREFIX + "seq" + str(sequence), command=command, argv=argv,
        allowed_nodes=list(nodes), output=OUTPUTS[sequence], cpu_cores=1, ram_mib=1024,
        result_sync=False, max_auto_retry=0)


def prepare():
    require_new_family()
    wire, inventory = source_batch()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", snapshot=SNAPSHOT,
        source_members=inventory, outputs=OUTPUTS, arrays_read=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with KeyObservationSession(keys) as session:
        installed = install_once(session, wire)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != (
                "FIXED_PARENT_THREE_MEMBERS_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new parent source/config installation differs")
        for node in NODES:
            command = transport.python_command(VISIBILITY, node, SNAPSHOT, json.dumps(inventory),
                json.dumps(list(OUTPUTS.values())), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != (
                    "FIXED_PARENT_ORIGINAL_INPUTS_VISIBLE_ONLY", node, 1004, 1008)
                    or any(facts.get(key) is not False for key in
                        ("arrays_read", "old_input_hashes_recomputed", "runtime_reimported", "scientific_execution"))
                    or len(facts.get("inputs", [])) != 12):
                raise RuntimeError("new parent dependency visibility scope differs")
            if facts["resource_ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no input-visible CPU node has one CPU and1GiB at capture")
    prepared = dict(state="TWO_FIXED_PARENT_COMPARISONS_PREPARED_NOT_SUBMITTED",
        tasks=[task(sequence, ready) for sequence in SEQUENCES], source_members=inventory,
        arrays_read=False, original_runtime_reused=True, capacity_reserved=False)
    save("prepared", prepared)
    return dict(state=prepared["state"], tasks=2, allowed_nodes=ready, scientific_execution=False)


def submit():
    prepared = load("prepared")
    require_new_family()
    tasks = prepared["tasks"]
    nodes = tasks[0]["allowed_nodes"]
    if (prepared.get("state") != "TWO_FIXED_PARENT_COMPARISONS_PREPARED_NOT_SUBMITTED"
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or tasks != [task(sequence, nodes) for sequence in SEQUENCES]):
        raise RuntimeError("exact prepared parent seq2/4 tasks/node pool required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = "submission_seq" + str(item["sequence"])
        save(label + "_intent", dict(item, state="SOLE_TASK_CONSUMED_BEFORE_CLI"))
        try:
            reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + "_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError("parent queue outcome uncertain; no later CLI or replay") from exc
        save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
        if reply.returncode or reply.stderr or len(ids) != 1:
            raise RuntimeError("sole parent queue outcome unconfirmed; no later CLI or replay")
        receipt = dict(item, state="NEW_PARENT_COMPARISON_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        save(label + "_receipt", receipt)
        receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="TWO_FIXED_PARENT_COMPARISONS_SUBMITTED_ONLY", task_ids=[item["task_id"] for item in receipts],
        scientific_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args()
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit()
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
