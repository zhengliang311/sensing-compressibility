"""Prepare/submit eight new EPA source-semantics shards, not old-array reruns."""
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
import stage1b_epa_training_source_semantics_20261022_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT = worker.NAME, worker.ROOT.as_posix()
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
NODES = tuple(f"node{i:03d}" for i in range(2, 7))
PREFIX = "sensing-compressibility/epa-source-semantics-20261022-r1/"
HEADER_REPORT = LOCAL / "logs/stage1b_epa_training_zip_headers_20261022_r1.report.json"
INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot,root,name=sys.argv[1:4];snapshot=pathlib.Path(snapshot);root=pathlib.Path(root);wire=sys.stdin.buffer.read(32769)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('EPA diagnostic install identity differs')
if len(wire)>32768:raise RuntimeError('new EPA diagnostic one-source wire exceeds32KiB')
member=json.loads(wire);cases=[p+'_'+str(y) for p in ('88101','88502') for y in (2018,2019,2020,2021)]
if member['name']!=name+'.py' or snapshot.exists() or any((root/('data/'+name+'__'+key)).exists() for key in cases):raise RuntimeError('new EPA diagnostic identity occupied')
body=base64.b64decode(member['body_b64'],validate=True)
if len(body)!=member['bytes']:raise RuntimeError('EPA diagnostic source length differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('EPA diagnostic first source copy differs')
print(json.dumps(dict(state='NEW_EPA_DIAGNOSTIC_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True)))
'''
NODE = r'''
import json,os,pathlib,socket,sys
node,source,size,python=sys.argv[1:5];items=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EPA diagnostic node/account differs')
if not pathlib.Path(source).is_file() or pathlib.Path(source).stat().st_size!=int(size) or not pathlib.Path(python).is_file():raise RuntimeError('EPA diagnostic source/runtime absent')
if any(not pathlib.Path(item['path']).is_file() or pathlib.Path(item['path']).stat().st_size!=item['bytes'] for item in items):raise RuntimeError('EPA diagnostic observed8ZIPs not visible/unchanged')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_EPA_DIAGNOSTIC_VISIBILITY_RESOURCES_ONLY',node=node,uid=1004,gid=1008,
    actual_inputs_visible=True,mem_available_kib=memory,affinity_logical_cpus=affinity,
    ready_at_capture=memory>=4194304 and affinity>=1,source_contents_read=False)))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def bound_inputs():
    proof = json.loads(HEADER_REPORT.read_text(encoding="utf-8"))
    wanted = [worker.input_spec(case) for case in worker.SPECS]
    actual = {(row["path"], row["bytes"], row["first_csv_member"]) for row in proof.get("files", []) if row.get("present") is True}
    if (proof.get("state") != "EPA_FIXED_TRAINING_ZIP_HEADER_METADATA_ONLY" or proof.get("all_eight_present") is not True
            or proof.get("observation_rows_read") is not False or proof.get("future_or_validation_year_opened") is not False
            or len(actual) != 8 or actual != {(item["path"], item["bytes"], item["csv_member"]) for item in wanted}):
        raise RuntimeError("actual fixed8 training-ZIP/header observation required")
    return wanted


def unattempted():
    if any(Path(str(BASE) + "." + key + "_intent.json").exists() for key in worker.SPECS):
        raise RuntimeError("new EPA source-diagnostic opportunity consumed; no replay")
    if any((row.get("signature") or "").startswith(PREFIX) or NAME in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("new EPA source-diagnostic family already has current task identity")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NAME in line for line in stream):
                raise RuntimeError("new EPA source-diagnostic family already has archived task identity")


def description(key, nodes):
    command = shlex.join(["timeout", "7200s", "env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1",
        "MKL_NUM_THREADS=1", worker.PYTHON.as_posix(), "-B", SNAPSHOT + "/" + NAME + ".py", "--case", key, "--write"])
    argv = [records.CLI, "submit", "--description", "EPA training-source semantics " + key,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + key, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", str(worker.RAM_MIB), "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only ZIP source metadata and integer GMT coverage diagnostic; no model training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(key=key, command=command, argv=argv, signature=PREFIX + key, allowed_nodes=list(nodes),
        output=ROOT + "/data/" + NAME + "__" + key, cpu=1, ram_mib=worker.RAM_MIB, result_sync=False)


def retained(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 16384:
        raise RuntimeError("EPA diagnostic selected request incomplete; no later request/replay")
    return json.loads(reply.stdout)


def prepare():
    unattempted(); inputs = bound_inputs()
    source = (LOCAL / ("scripts/revision/" + NAME + ".py")).read_bytes(); ast.parse(source, feature_version=(3, 10))
    member = dict(name=NAME + ".py", bytes=len(source), body_b64=base64.b64encode(source).decode())
    if len(json.dumps(member).encode()) > 32768:
        raise RuntimeError("new EPA diagnostic source wire exceeds existing32KiB envelope")
    save("preparation_intent", dict(state="NEW_EPA_DIAGNOSTIC_PREPARATION_CONSUMED_BEFORE_SESSION", inputs=inputs, source_bytes=len(source)))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, ROOT, NAME, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(json.dumps(member).encode()); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(16385), "EPA diagnostic install stdout"),
            access.transport.channel_text(stderr.read(16385), "EPA diagnostic install stderr"), stdout.channel.recv_exit_status())
        if retained("installation", reply, session.selected_gateway) != dict(state="NEW_EPA_DIAGNOSTIC_SOURCE_INSTALLED_ONLY", name=NAME + ".py", bytes=len(source), first_copy_bytes_compared=True):
            raise RuntimeError("new EPA diagnostic first source copy report differs")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT + "/" + NAME + ".py", str(len(source)), worker.PYTHON.as_posix(), json.dumps(inputs),
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retained("prepared_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("actual_inputs_visible")) != (
                    "NEW_EPA_DIAGNOSTIC_VISIBILITY_RESOURCES_ONLY", node, 1004, 1008, True):
                raise RuntimeError("new EPA diagnostic node visibility identity differs")
            if facts["ready_at_capture"]:
                ready.append(node)
    if not ready:
        raise RuntimeError("no currently measured source-visible EPA diagnostic node has4GiB")
    report = dict(state="EIGHT_EPA_SOURCE_DIAGNOSTICS_PREPARED_NOT_SUBMITTED", allowed_nodes=ready,
        tasks=[description(key, ready) for key in worker.SPECS], capacity_reserved=False, scientific_acceptance=False)
    save("prepared", report); return report


def submit():
    unattempted(); bound_inputs(); prepared = load("prepared"); nodes = prepared["allowed_nodes"]
    if (prepared.get("state") != "EIGHT_EPA_SOURCE_DIAGNOSTICS_PREPARED_NOT_SUBMITTED" or not nodes
            or any(node not in NODES for node in nodes) or len(nodes) != len(set(nodes))
            or prepared["tasks"] != [description(key, nodes) for key in worker.SPECS]):
        raise RuntimeError("eight exact prepared EPA diagnostic commands differ")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for key in access.PASSWORD_ENVIRONMENTS:
        environment.pop(key, None)
    receipts = []
    for task in prepared["tasks"]:
        key = task["key"]; save(key + "_intent", dict(task, state="SOLE_NEW_EPA_DIAGNOSTIC_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + key + "_" + name + ".txt") for name in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(task["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                process.kill(); save(key + "_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("EPA diagnostic CLI uncertain; no later task/replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save(key + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("new EPA diagnostic CLI unconfirmed; stop without replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (
                task["signature"], task["command"], ROOT, 1, worker.RAM_MIB, nodes, 0):
            raise RuntimeError("new EPA diagnostic scheduler identity/resources differ")
        receipt = dict(task, state="NEW_EPA_SOURCE_DIAGNOSTIC_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
        save(key + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="EIGHT_EPA_SOURCE_DIAGNOSTICS_SUBMITTED_ONLY", tasks=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_EPA_DIAGNOSTIC_NO_LATER_REMOTE_OR_QUEUE_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
