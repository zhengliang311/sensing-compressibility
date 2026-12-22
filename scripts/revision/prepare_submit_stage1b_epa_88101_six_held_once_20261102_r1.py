"""One shared thin source install; six own-fit held primary scores submitted once."""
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
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_epa_88101_shared_training_source_once_20261031_r1 as retained
import stage1b_epa_88101_six_fixed_basis_held_20261102_r1 as worker

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, worker.ROOT.as_posix(), worker.PYTHON.as_posix()
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
BASE, CONFIG = LOCAL / ("logs/" + NAME + ".dispatch"), LOCAL / ("configs/" + NAME + ".json")
NAMES = (NAME + ".py", NAME + ".json")
ENV = dict(retained.ENV)
INSTALL = retained.INSTALL.replace("snapshot.mkdir();installed=[]", "snapshot.mkdir();output.mkdir();installed=[]")
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python,case=sys.argv[1:6];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[6]);inputs=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('six held-score node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('source ready absent')
for row in members:
 if not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes']:raise RuntimeError('new held worker/config visibility differs')
spec=importlib.util.spec_from_file_location('new_six_epa_held',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);sys.modules[spec.name]=worker;spec.loader.exec_module(worker)
with (snapshot/members[1]['name']).open(encoding='utf-8') as stream:config=json.load(stream)
if config!=worker.binding_definition() or output!=worker.specification(case)['output']:raise RuntimeError('own held workorder differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes'];observed.append(dict(role=role,path=path.as_posix(),bytes=size,max_bytes=row['max_bytes'],present=present,readable=readable,ready=bool(ready)))
if not all(row['ready'] for row in observed) or pathlib.Path(output).exists():raise RuntimeError('own held inputs unavailable or new output occupied')
worker.metadata(case);scoring=worker.load_scoring()
import numpy
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or (sys.version.split()[0],numpy.__version__)!=('3.10.14','2.1.3'):raise RuntimeError('original held runtime differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='SIX_EPA_SELECTED_HELD_INPUT_RUNTIME_VISIBLE_ONLY',case=case,node=node,uid=1004,gid=1008,inputs=observed,
 original_scoring=pathlib.Path(scoring.__file__).as_posix(),own_metadata_matches=True,runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__),
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],captured_at_epoch=time.time(),
 resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if config != worker.binding_definition():
        raise RuntimeError("exact six own-fit operational-input held work order required")
    expected_states = dict(first_main="SCIENTIFICALLY_ACCEPTED_FOUR_OWN_FIT_TRAINING_GRAPHS_AND_NODE_STRUCTURES_ONLY",
        first_independent="ACCEPTED_FOUR_NEW_EPA_OWN_FIT_TRAINING_GRAPH_PRECURSORS_ONLY",
        remaining_main="SCIENTIFICALLY_ACCEPTED_THREE_OWN_FIT_TRAINING_GRAPHS_AND_NODE_STRUCTURES_ONLY",
        remaining_independent="INDEPENDENT_ACCEPTED_THREE_EPA_L2_TRAINING_GRAPH_PRECURSORS_ONLY")
    reviews = {role: json.loads((LOCAL / path).read_text(encoding="utf-8")) for role, path in worker.ACCEPTANCE.items()}
    for role, value in reviews.items():
        if value.get("state") != expected_states[role] or value.get("main" if role.endswith("main") else "independent") != "PASS":
            raise RuntimeError("actual own-fit graph main and independent acceptances required")
    for case in worker.CASES:
        target = worker.specification(case)
        family = "first" if case.startswith("L1__") or case == "L2__train2018_hold2019" else "remaining"
        for kind in ("main", "independent"):
            rows = reviews[family + "_" + kind].get("cases" if kind == "main" else "results", [])
            selected = [row for row in rows if row.get("case") == case]
            if (len(selected) != 1 or (selected[0].get("task_id"), selected[0].get("N"), selected[0].get("K_op"),
                    selected[0].get("T" if kind == "main" else "fitting_rows"))
                    != (target["graph_task"], target["N"], target["K_op"], target["fitting_rows"])):
                raise RuntimeError("accepted graph task/N/K/own fitting view differs")
    return config


def source_inputs(case):
    target = worker.specification(case)
    inputs = dict(graph_complete=dict(path=target["graph"] + "/complete.json", max_bytes=65536),
        boundary_manifest=dict(path=target["boundary"] + "/manifest.json", max_bytes=65536),
        original_scoring=dict(path=worker.SCORING.as_posix(), max_bytes=16384))
    for role, (filename, directory, shape, dtype) in worker.input_specs(case).items():
        size = {"float64": 8, "int64": 8, "bool": 1, "<U11": 44}[dtype]
        for dimension in shape: size *= dimension
        inputs[role] = dict(path=directory + "/" + filename, max_bytes=size + 65536)
    return inputs


def members():
    values = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"): ast.parse(body, filename=name, feature_version=(3, 10))
        values.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(values).encode("ascii")
    if len(wire) > 65536: raise RuntimeError("new held worker/config source wire exceeds64KiB")
    return wire, [dict(name=row["name"], bytes=row["bytes"]) for row in values]


def signature(case): return "sensing-compressibility/epa-88101-six-held-20261102-r1/" + case


def task(case, node):
    if case not in worker.CASES or node not in worker.NODES: raise RuntimeError("one actual fixed held case/node required")
    command = shlex.join(["timeout", "600s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--case", case, "--write"])
    argv = [records.CLI, "submit", "--description", "EPA own-fit fixed-basis held operational-input energy " + case,
        "--cmd", command, "--cwd", ROOT, "--signature", signature(case), "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096", "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "Original fixed basis/K/own fitting center held operational-input energy only; raw mask coverage, not imputed truth or reconstruction error; no refit or future.", "--allowed-node", node]
    return dict(case=case, command=command, argv=argv, signature=signature(case), allowed_nodes=[node], output=worker.specification(case)["output"],
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def require_unattempted(case):
    if Path(str(BASE) + "." + case + "_submission_intent.json").exists(): raise RuntimeError("own held actual opportunity consumed")
    def matches(row): return row.get("signature") == signature(case) or (NAMES[0] in (row.get("cmd") or "") and "--case " + case + " " in row.get("cmd", ""))
    if any(matches(row) for row in records.queue_tasks()): raise RuntimeError("own held task already exists")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(matches(json.loads(line)) for line in stream if line.strip()): raise RuntimeError("own held task archived; no replay")


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError("selected held request incomplete; no later action/reconnect/replay")
    return json.loads(reply.stdout)


def keys(): return {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}


def prepare():
    definition(); wire, inventory = members()
    save("preparation_intent", dict(state="CONSUMED_BEFORE_ONE_NEW_HELD_SOURCE_INSTALL", members=inventory, scientific_execution=False))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "held install stdout"), access.transport.channel_text(stderr.read(65537), "held install stderr"), stdout.channel.recv_exit_status())
        value = retain("installation_result", reply, session.selected_gateway)
        if (value.get("state"), value.get("members"), value.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True): raise RuntimeError("new held source installation unconfirmed")
    report = dict(state="SIX_HELD_NEW_SOURCE_INSTALLED_NOT_SUBMITTED", members=inventory, scientific_execution=False)
    save("prepared", report); return report


def validate_visibility(case, node, value):
    if ((value.get("state"), value.get("case"), value.get("node"), value.get("uid"), value.get("gid")) != ("SIX_EPA_SELECTED_HELD_INPUT_RUNTIME_VISIBLE_ONLY", case, node, 1004, 1008)
            or value.get("original_scoring") != worker.SCORING.as_posix() or value.get("own_metadata_matches") is not True
            or value.get("runtime") != dict(python="3.10.14", numpy="2.1.3") or value.get("resource_ready_at_capture") is not True
            or value.get("mem_available_kib", 0) < 4194304 or value.get("affinity_cpu_count", 0) < 1
            or not 0 <= time.time() - value.get("captured_at_epoch", 0) <= 120
            or value.get("arrays_read") is not False or value.get("scientific_execution") is not False):
        raise RuntimeError("fresh selected own-held input/runtime/1CPU/4GiB incomplete")
    expected = source_inputs(case); rows = value.get("inputs", [])
    if len(rows) != len(expected) or {row.get("role") for row in rows} != set(expected): raise RuntimeError("own held input roles incomplete")
    for row in rows:
        wanted = expected[row["role"]]
        if (row.get("path") != wanted["path"] or row.get("max_bytes") != wanted["max_bytes"] or type(row.get("bytes")) is not int
                or not 0 < row["bytes"] <= wanted["max_bytes"] or any(row.get(key) is not True for key in ("present", "readable", "ready"))):
            raise RuntimeError("own held input path/size/readability differs")


def submit(case, node):
    definition(); require_unattempted(case); item = task(case, node); _, inventory = members()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if prepared.get("state") != "SIX_HELD_NEW_SOURCE_INSTALLED_NOT_SUBMITTED" or prepared.get("members") != inventory: raise RuntimeError("original single new held install required")
    prefix = case + "_"; save(prefix + "submission_intent", dict(item, state="OWN_HELD_OPPORTUNITY_CONSUMED_BEFORE_SESSION"))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(NODE, node, SNAPSHOT, item["output"], PYTHON, case, json.dumps(inventory), json.dumps(source_inputs(case)), environment=ENV)
        observed = retain(prefix + "visibility", session.node(node, command, timeout=45), session.selected_gateway)
        validate_visibility(case, node, observed)
    save(prefix + "fresh_workorder", dict(item, prepared_at_epoch=time.time(), captured_at_epoch=observed["captured_at_epoch"]))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(prefix + "submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr))); raise RuntimeError("own held CLI uncertain; no replay") from exc
    save(prefix + "submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr)); ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError("sole own held CLI unconfirmed; no later action")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (item["signature"], item["command"], ROOT, 1, 4096, [node], 0): raise RuntimeError("own held actual queue binding differs")
    receipt = dict(item, state="EPA_OWN_HELD_SCORE_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
    save(prefix + "submission_receipt", receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); parser.add_argument("--case", choices=tuple(worker.CASES)); parser.add_argument("--node", choices=worker.NODES)
    args = parser.parse_args(argv); code = 2; label = "prepare" if args.phase == "prepare" else str(args.case) + "_submit"
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical cwd required")
        if args.phase == "prepare":
            if args.case or args.node: raise RuntimeError("prepare installs common source only")
            report = prepare()
        else:
            if args.case is None or args.node is None: raise RuntimeError("one fixed case/actual node required")
            report = submit(args.case, args.node)
        code = 0
    except Exception as exc: report = dict(state="HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(label + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
