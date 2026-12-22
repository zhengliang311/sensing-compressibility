"""Two new EEA CSV diagnostics; old failed source-axis identities stay consumed."""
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
import stage1b_eea_station_conflicts_20261021_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
ROOT, NAME = worker.ROOT.as_posix(), worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
NODES = tuple(f"node{i:03d}" for i in range(2, 7))
PREFIX = "sensing-compressibility/eea-station-conflicts-20261021-r1/"

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot,root,name=sys.argv[1:4];snapshot=pathlib.Path(snapshot);root=pathlib.Path(root);wire=sys.stdin.buffer.read(32769)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('EEA diagnostic install account differs')
if len(wire)>32768:raise RuntimeError('new EEA diagnostic source exceeds32KiB')
member=json.loads(wire);cases=('eea_west_central_europe_L1','eea_europe_L2')
if member['name']!=name+'.py' or snapshot.exists() or any((root/('data/'+name+'__'+case)).exists() for case in cases):
    raise RuntimeError('new EEA diagnostic source/output occupied')
body=base64.b64decode(member['body_b64'],validate=True)
if len(body)!=member['bytes']:raise RuntimeError('new EEA diagnostic source length differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('new EEA diagnostic first source copy differs')
print(json.dumps(dict(state='NEW_EEA_CONFLICT_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True)))
'''

NODE = r'''
import json,os,pathlib,socket,sys
node,worker,size,python=sys.argv[1:5];paths=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EEA diagnostic node/account differs')
source=pathlib.Path(worker)
if not source.is_file() or source.stat().st_size!=int(size) or not pathlib.Path(python).is_file():raise RuntimeError('EEA diagnostic source/runtime not visible')
if any(not pathlib.Path(item['path']).is_file() or pathlib.Path(item['path']).stat().st_size!=item['bytes'] for item in paths):raise RuntimeError('EEA original manifests not visible or changed')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_EEA_CONFLICT_SOURCE_VISIBILITY_RESOURCES_ONLY',node=node,uid=1004,gid=1008,
    source_and_manifests_visible=True,mem_available_kib=memory,affinity_logical_cpus=affinity,
    ready_at_capture=memory>=524288 and affinity>=1,observational_files_opened=False)))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def unattempted():
    if any(Path(str(BASE) + "." + key + "_intent.json").exists() for key in worker.CASES):
        raise RuntimeError("new EEA diagnostic task opportunity consumed; no replay")
    if any((row.get("signature") or "").startswith(PREFIX) or NAME in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("new EEA diagnostic already in current scheduler state")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NAME in line for line in stream):
                raise RuntimeError("new EEA diagnostic already has an archived task identity")


def failed_source_binding():
    for key, (_, _, failed_id) in worker.CASES.items():
        path = LOCAL / ("logs/stage1b_expanded_air_source_axis_20261021_r1.readback." + key + "_failure.json")
        value = json.loads(path.read_text(encoding="utf-8"))
        if (value.get("task_id"), value.get("original_exit_code"), value.get("original_exit_identity_matches"), value.get("complete_json_read")) != (
                failed_id, 1, True, False) or "streams at one EEA physical station disagree on coordinates or country" not in value.get("original_log_tail", ""):
            raise RuntimeError("new diagnostic is not linked to the actual retained EEA metadata conflict")


def description(key, nodes):
    command = shlex.join(["timeout", "300s", "env", "PYTHONDONTWRITEBYTECODE=1", worker.PYTHON.as_posix(), "-B",
        SNAPSHOT + "/" + NAME + ".py", "--case", key, "--write"])
    argv = [records.CLI, "submit", "--description", "EEA physical-station metadata conflict " + key,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + key, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "512", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(key=key, command=command, argv=argv, signature=PREFIX + key, allowed_nodes=list(nodes),
        output=ROOT + "/data/" + NAME + "__" + key, cpu=1, ram_mib=512, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
        raise RuntimeError("new EEA diagnostic selected request incomplete; no later request/replay")
    return json.loads(reply.stdout)


def prepare():
    unattempted(); failed_source_binding()
    path = LOCAL / ("scripts/revision/" + NAME + ".py"); source = path.read_bytes()
    ast.parse(source, feature_version=(3, 10))
    member = dict(name=path.name, bytes=len(source), body_b64=base64.b64encode(source).decode())
    save("preparation_intent", dict(state="NEW_EEA_DIAGNOSTIC_PREPARATION_CONSUMED_BEFORE_SESSION", source_bytes=len(source),
        linked_failed_tasks=[row[2] for row in worker.CASES.values()], original_tasks_replayed=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, ROOT, NAME, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(member).encode()); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(16385), "EEA install stdout"),
            access.transport.channel_text(stderr.read(16385), "EEA install stderr"), stdout.channel.recv_exit_status())
        installed = retained("installation", result, session.selected_gateway)
        if installed != dict(state="NEW_EEA_CONFLICT_SOURCE_INSTALLED_ONLY", name=path.name, bytes=len(source), first_copy_bytes_compared=True):
            raise RuntimeError("new EEA diagnostic first source copy report differs")
        paths = [dict(path=worker.metadata_path(key).as_posix(), bytes=value[1]) for key, value in worker.CASES.items()]
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT + "/" + NAME + ".py", str(len(source)), worker.PYTHON.as_posix(), json.dumps(paths),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retained("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("source_and_manifests_visible")) != (
                    "NEW_EEA_CONFLICT_SOURCE_VISIBILITY_RESOURCES_ONLY", node, 1004, 1008, True):
                raise RuntimeError("new EEA diagnostic source visibility identity differs")
            if facts["ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no measured node has the new EEA source/manifest dependencies and512MiB")
    report = dict(state="TWO_EEA_METADATA_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", allowed_nodes=ready,
        tasks=[description(key, ready) for key in worker.CASES], node001_excluded=True, scientific_acceptance=False)
    save("prepared", report); return report


def submit():
    unattempted(); failed_source_binding(); prepared = load("prepared")
    nodes = prepared["allowed_nodes"]
    if (prepared.get("state") != "TWO_EEA_METADATA_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or not nodes
            or any(node not in NODES for node in nodes) or len(nodes) != len(set(nodes))
            or prepared["tasks"] != [description(key, nodes) for key in worker.CASES]):
        raise RuntimeError("two exact prepared EEA diagnostic tasks differ")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.PASSWORD_ENVIRONMENTS:
        environment.pop(key, None)
    receipts = []
    for task in prepared["tasks"]:
        key = task["key"]; save(key + "_intent", dict(task, state="SOLE_NEW_EEA_DIAGNOSTIC_TASK_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + key + "_" + name + ".txt") for name in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(task["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill(); save(key + "_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("EEA diagnostic sole CLI uncertain; no replay or later task")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save(key + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("EEA diagnostic sole CLI unconfirmed; no replay or later task")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
                task["signature"], task["command"], ROOT, 1, 512, nodes, 0):
            raise RuntimeError("EEA diagnostic actual task identity/resources differ")
        receipt = dict(task, state="NEW_EEA_METADATA_DIAGNOSTIC_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        save(key + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="TWO_NEW_EEA_METADATA_DIAGNOSTICS_SUBMITTED_ONLY", tasks=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EEA_DIAGNOSTIC_NO_LATER_REMOTE_OR_QUEUE_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
