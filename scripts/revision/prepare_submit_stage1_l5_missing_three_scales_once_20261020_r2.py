"""Install fixed original L5 math and submit33 distinct new CPU shards once."""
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
import stage1_l5_missing_three_scales_20261020_r2 as worker

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
NAME = worker.NAME
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT = ROOT + "/code_snapshots/" + NAME
PREFIX = "sensing-compressibility/static-stable-l5-missing-three-20261020-r2/"
MEMBERS = (NAME + ".py", "scripts/revision/stage1_l5_ablation.py", "scripts/revision/stage1_fullscale_sweep.py",
    "sensingcompress/__init__.py", "sensingcompress/theory/__init__.py", "sensingcompress/theory/gsp.py",
    "sensingcompress/theory/multilayer_gsp.py", "sensingcompress/theory/directed_gsp.py")

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(196609);expected=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('L5 source install account differs')
if len(wire)>196608 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new L5 source/output occupied or wire oversized')
members=json.loads(wire)
if [(m['name'],m['bytes']) for m in members]!=[tuple(row) for row in expected]:raise RuntimeError('fixed original L5 source/baseline members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('L5 member length differs')
    path=snapshot/member['name'];path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('L5 first source/baseline copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='L5_FIXED_SOURCES_AND_ACCEPTED_BASELINE_COPIES_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False,new_hashes_computed=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
import numpy,scipy,pandas
node,snapshot=sys.argv[1:3];members=json.loads(sys.argv[3]);config=json.loads(sys.argv[4]);outputs=json.loads(sys.argv[5]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('L5 visibility node/account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(config['python']).resolve() or sys.version.split()[0]!='3.10.14' or numpy.__version__!='2.1.3':raise RuntimeError('L5 actual runtime differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('L5 source ready absent')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes'] or not os.access(path,os.R_OK):raise RuntimeError('L5 source/baseline not visible')
for item in config['cases'].values():
    path=pathlib.Path(item['cache'])
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=item['observed_cache_bytes']:raise RuntimeError('observed L5 cache path/size not visible')
if any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new L5 shard output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='L5_ORIGINAL_INPUTS_AND_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__,pandas=pandas.__version__),mem_available_kib=memory,affinity_cpu_count=affinity,eligible_cases=[case for case,item in config['cases'].items() if memory>=item['ram_mib']*1024 and affinity>=item['cpu']],arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = worker.read_config(CONFIG)
    # These functions enumerate coordinates only; no cache, graph or array is loaded.
    sys.path.insert(0, str(LOCAL))
    from scripts.revision import stage1_l5_ablation as l5
    targets = worker.coordinates(config, l5=l5, local_root=LOCAL)
    return config, targets


def source_batch(config):
    members = []
    for name in MEMBERS:
        source = LOCAL / ("scripts/revision/" + name if name == NAME + ".py" else name)
        body = source.read_bytes()
        ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    for name in ("scripts/__init__.py", "scripts/revision/__init__.py"):
        members.append(dict(name=name, bytes=0, payload_b64=""))
    body = CONFIG.read_bytes()
    members.append(dict(name=NAME + ".json", bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    for item in config["cases"].values():
        body = (LOCAL / item["accepted_baseline"]).read_bytes()
        members.append(dict(name=item["snapshot_baseline"], bytes=len(body), payload_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 196608:
        raise RuntimeError("L5 original sources and small baseline copies exceed192KiB installation batch")
    return wire, [dict(name=item["name"], bytes=item["bytes"]) for item in members]


def require_new_family():
    if any((record.get("signature") or "").startswith(PREFIX) or NAME + ".py" in (record.get("cmd") or "") for record in shared.records.queue_tasks()):
        raise RuntimeError("new natural L5 shard family already exists; no duplicate")


def task(target, nodes, config):
    item = config["cases"][target["case"]]
    environment = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2", MKL_NUM_THREADS="2", PYTHONPATH=SNAPSHOT)
    command = shlex.join(["timeout", str(item["timeout_seconds"]) + "s", "env", *[key + "=" + value for key, value in environment.items()], PYTHON, "-B", SNAPSHOT + "/" + NAME + ".py", "--key", target["key"], "--write"])
    argv = [shared.records.CLI, "submit", "--description", "Original stable-L5 static shard " + target["key"], "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + target["key"], "--project", "sensing-compressibility", "--cpu", str(item["cpu"]),
        "--ram-mb", str(item["ram_mib"]), "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only one new static stable-L5 (scale,subset,omega) spectrum with original Parseval denominator; shared epsilon decomposition, no static-baseline rerun or Stage2 training."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(target=target, allowed_nodes=list(nodes), command=command, argv=argv, signature=PREFIX + target["key"],
        cpu_cores=item["cpu"], ram_mib=item["ram_mib"], max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("L5 selected request incomplete; no later request or queue action")
    return json.loads(reply.stdout)


def runtime_command(source, *arguments):
    encoded = base64.b64encode(source.encode()).decode("ascii")
    driver = "import base64;exec(compile(base64.b64decode(" + repr(encoded) + "),'<L5-visibility>','exec'))"
    return shlex.join(["env", "PYTHONDONTWRITEBYTECODE=1", "OMP_NUM_THREADS=1", "OPENBLAS_NUM_THREADS=1", "MKL_NUM_THREADS=1", PYTHON, "-B", "-c", driver, *arguments])


def prepare():
    config, targets = definition(); require_new_family()
    wire, members = source_batch(config)
    outputs = [target["output"] for target in targets]
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", config=config, targets=targets, members=members,
        snapshot=SNAPSHOT, first_baseline_copy_only=True, cache_arrays_read=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    ready = {case: [] for case in config["cases"]}
    with shared.KeyObservationSession(keys) as session:
        source = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(outputs), json.dumps([(m["name"], m["bytes"]) for m in members]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(source, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537), "L5 install stdout"), shared.transport.channel_text(stderr.read(65537), "L5 install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("L5_FIXED_SOURCES_AND_ACCEPTED_BASELINE_COPIES_INSTALLED_ONLY", members, True):
            raise RuntimeError("L5 first source and baseline installation unconfirmed")
        for node in NODES:
            source = runtime_command(VISIBILITY, node, SNAPSHOT, json.dumps(members), json.dumps(config), json.dumps(outputs))
            facts = retain("prepared_" + node, session.node(node, source, timeout=35), session.selected_gateway)
            if (facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid"), facts.get("arrays_read")) != ("L5_ORIGINAL_INPUTS_AND_RUNTIME_VISIBLE_ONLY", node, 1004, 1008, False):
                raise RuntimeError("L5 original source visibility scope differs")
            for case in facts["eligible_cases"]:
                ready[case].append(node)
    if any(not nodes for nodes in ready.values()):
        raise RuntimeError("at least one fixed L5 case lacks an input-visible node with original CPU/RAM")
    report = dict(state="THIRTY_THREE_NATURAL_L5_TASKS_PREPARED_NOT_SUBMITTED", tasks=[task(target, ready[target["case"]], config) for target in targets],
        config=config, targets=targets, members=members, scientific_acceptance=False)
    save("prepared", report)
    return dict(state=report["state"], tasks=33, ready_nodes_by_case=ready, scientific_acceptance=False)


def submit():
    config, targets = definition(); require_new_family()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared["tasks"]
    if (prepared.get("state") != "THIRTY_THREE_NATURAL_L5_TASKS_PREPARED_NOT_SUBMITTED" or prepared.get("config") != config
            or prepared.get("targets") != targets or len(tasks) != 33
            or any(not row["allowed_nodes"] or any(node not in NODES for node in row["allowed_nodes"])
                or row != task(target, row["allowed_nodes"], config) for row, target in zip(tasks, targets))):
        raise RuntimeError("exact33 original natural L5 coordinates and sole prepared commands required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE), SCHEDULEURM_NODES_FILE=str(shared.records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = "submission_" + item["target"]["key"]
        save(label + "_intent", dict(item, state="SOLE_NATURAL_L5_TASK_CONSUMED_BEFORE_CLI"))
        try:
            reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + "_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError("L5 queue outcome uncertain; no replay or later submit") from exc
        save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
        if reply.returncode or len(ids) != 1:
            raise RuntimeError("L5 sole queue outcome unconfirmed; no replay or later submit")
        receipt = dict(item, task_id=ids[0], state="NATURAL_L5_TASK_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
        save(label + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="THIRTY_THREE_NATURAL_L5_TASKS_SUBMITTED_ONLY", task_ids=[row["task_id"] for row in receipts], scientific_acceptance=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_STATIC_L5_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); sys.exit(code)
