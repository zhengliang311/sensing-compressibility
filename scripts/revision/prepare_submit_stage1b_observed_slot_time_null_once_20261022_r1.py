"""Install three new time-null members; submit each eligible original fold once."""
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
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
import run_stage1b_observed_slot_time_null_20261022_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
SNAPSHOT = str(worker.SNAPSHOT)
NAMES = (NAME + ".py", "run_" + NAME + ".py", "stage1b_observed_slot_time_null_assets_20261022_r1.json")
PREFIX = "sensing-compressibility/observed-slot-time-null-20261022-r1/"
NODES = ("node002", "node003", "node006")
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", PYTHONPATH=SNAPSHOT)

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('time-null installation account differs')
if len(wire)>65536 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('time-null new source/output occupied or wire oversized')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('time-null fixed three-member installation differs')
snapshot.mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_b64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('time-null source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('time-null first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
report=dict(state='THREE_NEW_TIME_NULL_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE = r'''
import base64,json,os,pathlib,socket,sys,zlib
node,snapshot,python=sys.argv[1:4];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[4]);cases=json.loads(zlib.decompress(base64.b64decode(sys.argv[5])))
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('time-null visibility node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes'] for row in members):raise RuntimeError('new time-null source visibility differs')
runtime=pathlib.Path(python);numpy_init=runtime.parent.parent/'lib/python3.10/site-packages/numpy/__init__.py'
if any(not p.is_file() or not os.access(p,os.R_OK) for p in (runtime,numpy_init)):raise RuntimeError('original accepted Python/NumPy files are not visible')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));decisions={}
for case,item in cases.items():
    missing=[p for p in item['inputs'] if not pathlib.Path(p).is_file() or not os.access(p,os.R_OK)]
    stat=[dict(path=p,bytes=pathlib.Path(p).stat().st_size) for p in item['mask_and_basis'] if p not in missing]
    occupied=pathlib.Path(item['output']).exists()
    decisions[case]=dict(inputs_visible=not missing,missing_files=missing,output_occupied=occupied,new_mask_basis_stat=stat)
print(json.dumps(dict(state='TIME_NULL_NEW_DEPENDENCIES_VISIBLE_OR_FOLD_HELD',node=node,uid=1004,gid=1008,
    cases=decisions,mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],
    resource_ready_at_capture=memory>=4194304 and affinity>=1,capacity_reserved=False,
    accepted_runtime_import_repeated=False,arrays_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definitions():
    base = json.loads((LOCAL / "configs/stage1b_all_single_layer_samek_20261020_r2.json").read_text(encoding="utf-8"))
    assets = json.loads((LOCAL / "configs" / NAMES[2]).read_text(encoding="utf-8"))
    if assets["fixed_new_stat_scope"]["case_order"] != list(worker.CASES):
        raise RuntimeError("the adopted exact eleven time-null coordinates are required")
    result = {}
    for case in worker.CASES:
        item = worker.definition(base, case)
        source, graph, _, output = worker.locations(item)
        stat = [str(source / "held_training_observed.npy"), str(graph / "node_basis.npy")]
        if [ROOT + "/" + p for p in assets["fixed_new_stat_scope"]["relative_to_root"][case]] != stat:
            raise RuntimeError("new fixed mask/basis visibility scope differs")
        result[case] = dict(inputs=worker.required_files(base, case), mask_and_basis=stat, output=str(output))
    return base, assets, result


def require_unattempted():
    if any(Path(str(BASE) + "." + case + "_intent.json").exists() for case in worker.CASES):
        raise RuntimeError("time-null has a consumed actual coordinate; no batch replay")
    if any((row.get("signature") or "").startswith(PREFIX) or NAMES[1] in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("time-null already has a current scheduler identity")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NAMES[1] in line for line in stream):
                raise RuntimeError("time-null already has an archived scheduler identity")


def task(case, nodes):
    command = shlex.join(["timeout", "7200s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON,
        "-B", SNAPSHOT + "/" + NAMES[1], "--case", case, "--write"])
    argv = [records.CLI, "submit", "--description", "Original-fold conditional observed-slot time-null " + case,
        "--cmd", command, "--cwd", ROOT, "--signature", PREFIX + case, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only exact conditional time-permutation mean at accepted training basis and K; no main projection, graph fit, eigensolve or model training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(case=case, command=command, argv=argv, signature=PREFIX + case, allowed_nodes=list(nodes),
        output=ROOT + "/data/" + NAME + "__" + case, cpu=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("time-null selected request failed/incomplete; no later action or replay")
    return json.loads(reply.stdout)


def prepare():
    base, assets, bindings = definitions(); require_unattempted()
    members = []
    for name in NAMES:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name
        body = path.read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("three new time-null installation members exceed64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    save("preparation_intent", dict(state="TIME_NULL_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory,
        bindings=bindings, unchanged_base=base, adopted_assets=assets, independent_stat_request=False))
    packed = base64.b64encode(zlib.compress(json.dumps(bindings).encode())).decode("ascii")
    pools = {case: [] for case in worker.CASES}
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps([row["output"] for row in bindings.values()]),
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "time-null installation stdout"),
            access.transport.channel_text(stderr.read(65537), "time-null installation stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("THREE_NEW_TIME_NULL_MEMBERS_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("time-null first installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, PYTHON, json.dumps(inventory), packed,
                environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("visibility_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("arrays_read")) !=
                    ("TIME_NULL_NEW_DEPENDENCIES_VISIBLE_OR_FOLD_HELD", node, 1004, 1008, False)
                    or set(facts.get("cases", {})) != set(worker.CASES)):
                raise RuntimeError("time-null actual visibility response scope differs")
            if facts["resource_ready_at_capture"]:
                for case, decision in facts["cases"].items():
                    if decision["inputs_visible"] and not decision["output_occupied"]:
                        pools[case].append(node)
    tasks = [task(case, pools[case]) for case in worker.CASES if pools[case]]
    report = dict(state="TIME_NULL_ELIGIBLE_COORDINATES_PREPARED_NOT_SUBMITTED", tasks=tasks,
        complete_coordinate_order=list(worker.CASES), held_cases=[case for case in worker.CASES if not pools[case]],
        source_members=inventory, source_bindings=bindings, excluded_unknown_nodes=["node001", "node004", "node005"],
        capacity_reserved=False, all_eleven_scientifically_complete=False)
    save("prepared", report)
    return report


def submit():
    _, _, bindings = definitions(); require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared["tasks"]
    if (prepared.get("state") != "TIME_NULL_ELIGIBLE_COORDINATES_PREPARED_NOT_SUBMITTED"
            or prepared.get("source_bindings") != bindings or prepared.get("complete_coordinate_order") != list(worker.CASES)
            or not tasks or [row["case"] for row in tasks] != [case for case in worker.CASES if case not in prepared["held_cases"]]
            or any(not row["allowed_nodes"] or any(node not in NODES for node in row["allowed_nodes"])
                or row != task(row["case"], row["allowed_nodes"]) for row in tasks)):
        raise RuntimeError("exact individually eligible prepared time-null coordinates required")
    save("submission_phase_intent", dict(state="SOLE_TIME_NULL_BATCH_CONSUMED_BEFORE_CLI", cases=[row["case"] for row in tasks]))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        case = item["case"]; save(case + "_intent", dict(item, state="SOLE_TIME_NULL_COORDINATE_CONSUMED_BEFORE_CLI"))
        paths = [Path(str(BASE) + "." + case + "_" + channel + ".txt") for channel in ("stdout", "stderr")]
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            child = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = child.wait(timeout=60)
            except subprocess.TimeoutExpired:
                child.kill(); save(case + "_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
                raise RuntimeError("time-null sole CLI exceeded60s; no later coordinate/replay")
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save(case + "_result", result)
        ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
        if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
            raise RuntimeError("time-null sole queue outcome unconfirmed; no later coordinate/replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (item["signature"], item["command"], ROOT, 1, 4096, item["allowed_nodes"], 0):
            raise RuntimeError("time-null actual scheduler identity/resource differs; stop")
        receipt = dict(item, task_id=ids[0], state="TIME_NULL_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        save(case + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="ELIGIBLE_TIME_NULL_COORDINATES_SUBMITTED_ONLY", task_ids=[row["task_id"] for row in receipts], held_cases=prepared["held_cases"], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical time-null cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_TIME_NULL_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
