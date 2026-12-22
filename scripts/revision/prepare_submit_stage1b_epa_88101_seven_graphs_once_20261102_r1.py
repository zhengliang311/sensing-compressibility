"""Install two new members once; admit and submit each fixed natural EPA view once."""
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
import stage1b_epa_88101_seven_training_graphs_20261102_r1 as worker

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, worker.ROOT.as_posix(), worker.PYTHON.as_posix()
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
BASE = LOCAL / "logs" / (NAME + ".dispatch")
CONFIG = LOCAL / "configs" / (NAME + ".json")
NAMES = (NAME + ".py", NAME + ".json")
ENV = dict(retained.ENV, PYTHONPATH=worker.GRAPH_CLOSURE.as_posix())
# The established exclusive two-member installer also creates this new output
# parent. Its children are independently occupied by their actual view workers.
INSTALL = retained.INSTALL.replace("snapshot.mkdir();installed=[]", "snapshot.mkdir();output.mkdir();installed=[]")
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python,case=sys.argv[1:6];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[6]);inputs=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('EPA seven-view node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new graph source-ready record absent')
for row in members:
 path=snapshot/row['name']
 if not path.is_file() or path.stat().st_size!=row['bytes']:raise RuntimeError('new graph worker/config visibility differs')
spec=importlib.util.spec_from_file_location('new_seven_epa_graphs',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
with (snapshot/members[1]['name']).open(encoding='utf-8') as stream:binding=json.load(stream)
worker.validate_binding(binding)
if output!=worker.specification(case)['output']:raise RuntimeError('fixed graph output differs')
adapter=worker.load_adapter()
import numpy,pandas,scipy,sklearn,joblib
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__,joblib=joblib.__version__)
if (runtime['python'],runtime['numpy'])!=('3.10.14','2.1.3') or pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('original graph runtime differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes']
 observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes'],present=present,readable=readable,ready=bool(ready)))
if not all(row['ready'] for row in observed):raise RuntimeError('selected own-fit input visibility incomplete')
manifest_path=pathlib.Path(inputs['manifest']['path'])
with manifest_path.open('rb') as stream:raw=stream.read(65537)
if len(raw)>65536:raise RuntimeError('own-fit manifest exceeds fixed bound')
worker.validate_manifest(case,json.loads(raw))
if pathlib.Path(output).exists():raise RuntimeError('new natural graph output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));resources=worker.resource_plan(case)
print(json.dumps(dict(state='EPA_SEVEN_SELECTED_VIEW_INPUT_RUNTIME_VISIBLE_ONLY',case=case,node=node,uid=1004,gid=1008,inputs=observed,
 runtime=runtime,original_adapter=str(pathlib.Path(adapter.__file__).resolve()),mem_available_kib=memory,affinity_cpu_count=affinity,
 load1m=os.getloadavg()[0],captured_at_epoch=time.time(),all_sources_readable=True,own_fit_manifest_matches=True,
 resources=resources,resource_ready_at_capture=memory>=resources['ram_mib']*1024 and affinity>=resources['jobs'],
 capacity_reserved=False,arrays_or_csv_bodies_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    worker.validate_binding(config)
    reviews = {role: json.loads((LOCAL / path).read_text(encoding="utf-8"))
               for role, path in worker.RECORDS.items()}
    for role in ("main", "independent"):
        record = reviews[role]
        if (record.get("state") != "ACCEPTED_SEVEN_R2_OWN_FIT_BOUNDARIES_ONLY" or record.get(role) != "PASS"
                or record.get("schema") != worker.BOUNDARY_SCHEMA or record.get("source_task_id") != "t24652"
                or len(record.get("results", [])) != 7):
            raise RuntimeError("both actual seven-boundary acceptances required before Session")
        rows = {row["case"]: row for row in record["results"]}
        if set(rows) != set(worker.CASES):
            raise RuntimeError("seven accepted cases must be unique and complete")
        for case, (n, count, task_id, observed) in worker.CASES.items():
            row = rows[case]
            if (row.get("task_id") != task_id or row.get("N" if role == "main" else "retained_stations") != n
                    or row.get("train_rows") != count or row.get("training_observed_count") != observed):
                raise RuntimeError("actual accepted own-fit view identity differs")
    for role in ("first_graph_main", "first_graph_independent"):
        record = reviews[role]
        if (record.get("state") != "ACCEPTED_EPA_L1_TRAINING_GRAPH_AND_NODE_STRUCTURE_PRECURSOR_ONLY"
                or record.get("task_id") != "t26934" or record.get("original_exit_code") != 0
                or record.get("original_exit_token_matches") is not True or record.get("first_copy_bytes_compared") is not True
                or (role == "first_graph_independent" and record.get("independent") != "PASS")):
            raise RuntimeError("actual first natural graph main and independent acceptance required")
    return config


def members():
    values = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        values.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(values).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new two-member source wire exceeds64KiB")
    return wire, [dict(name=row["name"], bytes=row["bytes"]) for row in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected graph request incomplete; no later action/reconnect/replay")
    return json.loads(reply.stdout)


def source_inputs(case):
    source = worker.specification(case)["boundary"]
    result = dict(manifest=dict(path=source + "/manifest.json", max_bytes=65536),
        original_adapter=dict(path=worker.GRAPH_CLOSURE.as_posix() + "/stage1b_epa_air_graph_adapter_20261017.py", max_bytes=65536))
    item_bytes = {"float64": 8, "int64": 8, "<U11": 44, "bool": 1}
    for name, (shape, dtype) in worker.array_specs(case).items():
        count = 1
        for dimension in shape:
            count *= dimension
        result[name] = dict(path=source + "/" + name, max_bytes=count * item_bytes[dtype] + 65536)
    return result


def signature(case):
    return "sensing-compressibility/epa-88101-seven-graphs-20261102-r1/" + case


def task(case, node):
    wanted, resources = worker.specification(case), worker.resource_plan(case)
    command = shlex.join(["timeout", "86400s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--case", case, "--write"])
    argv = [records.CLI, "submit", "--description", "EPA primary88101 own-fit graph " + case,
        "--cmd", command, "--cwd", ROOT, "--signature", signature(case), "--project", "sensing-compressibility",
        "--cpu", str(resources["cpu_cores"]), "--ram-mb", str(resources["ram_mib"]), "--vram", "0",
        "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging",
        "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "One accepted own-fit EPA natural training view; unchanged original five-layer mathematics, own analysis center and complete node basis; no held/validation/future observations.",
        "--allowed-node", node]
    return dict(case=case, command=command, argv=argv, signature=signature(case), allowed_nodes=[node],
        output=wanted["output"], cpu_cores=resources["cpu_cores"], ram_mib=resources["ram_mib"],
        max_auto_retry=0, result_sync=False)


def require_unattempted(case):
    if Path(str(BASE) + "." + case + "_submission_intent.json").exists():
        raise RuntimeError("this natural graph opportunity consumed; no replay")
    def matches(row):
        if row.get("signature") == signature(case):
            return True
        tokens = shlex.split(row.get("cmd") or "")
        return (SNAPSHOT + "/" + NAMES[0] in tokens and "--case" in tokens
                and tokens[tokens.index("--case") + 1:tokens.index("--case") + 2] == [case])
    rows = records.queue_tasks()
    if any(matches(row) for row in rows):
        raise RuntimeError("same natural graph task already created")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(matches(json.loads(line)) for line in stream if line.strip()):
                raise RuntimeError("same natural graph task already archived")
    return [dict(task_id=row.get("id"), status=row.get("status"), node=row.get("node"),
        cpu_cores=row.get("cpu_cores"), ram_mb=row.get("ram_mb")) for row in rows
        if row.get("status") not in ("done", "failed", "cancelled")]


def keys():
    return {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}


def prepare():
    config = definition()
    if Path(str(BASE) + ".preparation_intent.json").exists():
        raise RuntimeError("new graph two-member installation consumed; no replay")
    wire, inventory = members()
    save("preparation_intent", dict(state="NEW_TWO_MEMBER_PREPARATION_CONSUMED_BEFORE_SESSION", members=inventory,
        accepted_case_order=list(worker.CASES), scientific_execution=False, original_closure_reinstallation=False))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT,
            environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "graph installation stdout"),
            access.transport.channel_text(stderr.read(65537), "graph installation stderr"), stdout.channel.recv_exit_status())
        facts = retain("installation_result", reply, session.selected_gateway)
        if (facts.get("state"), facts.get("members"), facts.get("first_copy_bytes_compared")) != (
                "NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new graph members first installation unconfirmed")
    report = dict(state="SEVEN_GRAPH_TWO_NEW_MEMBERS_INSTALLED_NOT_SUBMITTED", members=inventory,
        accepted_case_order=list(config["cases"]), original_closure_reinstallation=False, scientific_execution=False)
    save("prepared", report)
    return report


def validate_visibility(case, node, facts):
    resources, inputs = worker.resource_plan(case), source_inputs(case)
    if ((facts.get("state"), facts.get("case"), facts.get("node"), facts.get("uid"), facts.get("gid")) !=
            ("EPA_SEVEN_SELECTED_VIEW_INPUT_RUNTIME_VISIBLE_ONLY", case, node, 1004, 1008)
            or facts.get("all_sources_readable") is not True or facts.get("own_fit_manifest_matches") is not True
            or facts.get("resources") != resources or facts.get("arrays_or_csv_bodies_read") is not False
            or facts.get("scientific_execution") is not False or facts.get("original_adapter") != worker.GRAPH_CLOSURE.as_posix() + "/stage1b_epa_air_graph_adapter_20261017.py"
            or (facts.get("runtime", {}).get("python"), facts.get("runtime", {}).get("numpy")) != ("3.10.14", "2.1.3")
            or not 0 <= time.time() - facts.get("captured_at_epoch", 0) <= 120
            or facts.get("resource_ready_at_capture") is not True
            or facts.get("mem_available_kib", 0) < resources["ram_mib"] * 1024
            or facts.get("affinity_cpu_count", 0) < resources["jobs"]):
        raise RuntimeError("selected graph has no fresh exact input/runtime/CPU/RAM admission; no later action")
    observed = facts.get("inputs", [])
    if len(observed) != len(inputs) or {row.get("role") for row in observed} != set(inputs):
        raise RuntimeError("fixed selected own-fit input roles differ")
    for row in observed:
        wanted = inputs[row["role"]]
        if (row.get("path") != wanted["path"] or row.get("max_bytes") != wanted["max_bytes"]
                or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= wanted["max_bytes"]
                or any(row.get(key) is not True for key in ("present", "readable", "ready"))):
            raise RuntimeError("selected fitting input/original adapter visibility differs")


def submit(case, node):
    definition()
    if node not in worker.NODES:
        raise RuntimeError("only actual node001-node006 target allowed")
    account = require_unattempted(case)
    _, inventory = members()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    if (prepared.get("state") != "SEVEN_GRAPH_TWO_NEW_MEMBERS_INSTALLED_NOT_SUBMITTED"
            or prepared.get("members") != inventory or prepared.get("original_closure_reinstallation") is not False):
        raise RuntimeError("the original new two-member installation is required; never reinstall")
    item = task(case, node)
    prefix = case + "_"
    save(prefix + "submission_intent", dict(item, state="NATURAL_GRAPH_OPPORTUNITY_CONSUMED_BEFORE_SESSION",
        local_account_snapshot=account, member_inventory=inventory, capacity_reserved=False))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(NODE, node, SNAPSHOT, item["output"], PYTHON, case,
            json.dumps(inventory), json.dumps(source_inputs(case)), environment=ENV)
        facts = retain(prefix + "visibility", session.node(node, command, timeout=45), session.selected_gateway)
        validate_visibility(case, node, facts)
    save(prefix + "fresh_workorder", dict(item, prepared_at_epoch=time.time(), fresh_visibility_epoch=facts["captured_at_epoch"]))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(prefix + "submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("natural graph CLI uncertain; no replay") from exc
    save(prefix + "submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("natural graph sole queue outcome unconfirmed; no later action or replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (
            item["signature"], item["command"], ROOT, item["cpu_cores"], item["ram_mib"], [node], 0):
        raise RuntimeError("new natural graph actual queue identity/resources differ")
    report = dict(item, state="EPA_NATURAL_GRAPH_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
    save(prefix + "submission_receipt", report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit"))
    parser.add_argument("--case", choices=tuple(worker.CASES))
    parser.add_argument("--node", choices=worker.NODES)
    args = parser.parse_args(argv)
    code = 2
    label = "prepare" if args.phase == "prepare" else str(args.case) + "_submit"
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        if args.phase == "prepare":
            if args.case or args.node:
                raise RuntimeError("prepare installs only the two common new members")
            report = prepare()
        else:
            if args.case is None or args.node is None:
                raise RuntimeError("one exact case and actual target node required")
            report = submit(args.case, args.node)
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(label + "_disposition", report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
