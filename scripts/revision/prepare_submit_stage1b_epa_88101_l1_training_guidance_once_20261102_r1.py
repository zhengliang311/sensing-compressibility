"""Prepare on one actual CPU node, then submit the unique new EPA L1 guidance."""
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
import stage1b_epa_88101_l1_training_guidance_20261102_r1 as worker

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, worker.ROOT.as_posix(), worker.PYTHON.as_posix()
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
BASE, CONFIG = LOCAL / ("logs/" + NAME + ".dispatch"), LOCAL / ("configs/" + NAME + ".json")
NAMES = (NAME + ".py", NAME + ".json")
SIGNATURE = "sensing-compressibility/epa-88101-l1-training-guidance-20261102-r1"
ENV = dict(retained.ENV)
INSTALL, INPUT_STAT = retained.INSTALL, retained.INPUT_STAT
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new EPA guidance node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in members):raise RuntimeError('new guidance worker/config visibility differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes']
 observed.append(dict(role=role,path=path.as_posix(),bytes=size,max_bytes=row['max_bytes'],present=present,readable=readable,ready=bool(ready)))
if not all(r['ready'] for r in observed) or pathlib.Path(output).exists():raise RuntimeError('actual guidance dependencies unavailable or output occupied')
spec=importlib.util.spec_from_file_location('new_epa_l1_guidance',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);sys.modules[spec.name]=worker;spec.loader.exec_module(worker)
math=worker.load_math()
import numpy,scipy
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or (sys.version.split()[0],numpy.__version__)!=('3.10.14','2.1.3'):raise RuntimeError('accepted guidance runtime differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='EPA_L1_GUIDANCE_INPUT_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,
 runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__),pure_math_imported_only=True,
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],captured_at_epoch=time.time(),
 all_sources_readable=True,resource_ready_at_capture=memory>=4194304 and affinity>=1,capacity_reserved=False,
 arrays_read=False,ranking_computed=False,old_case_entry_called=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    if config != worker.binding_definition():
        raise RuntimeError("exact accepted EPA L1 N76/K63 guidance binding required")
    main, independent = [json.loads((LOCAL / config["acceptance_records"][role]).read_text(encoding="utf-8")) for role in ("main", "independent")]
    for record in (main, independent):
        if (record.get("state") != "ACCEPTED_EPA_L1_TRAINING_GRAPH_AND_NODE_STRUCTURE_PRECURSOR_ONLY"
                or record.get("task_id") != "t26934" or record.get("original_exit_code") != 0
                or record.get("original_exit_token_matches") is not True or record.get("first_copy_bytes_compared") is not True):
            raise RuntimeError("actual accepted graph precursor records required before Session")
    if (main.get("source", {}).get("physical_nodes"), main.get("original_compute_result", {}).get("K_op"),
            independent.get("physical_node_count"), independent.get("node_structure", {}).get("K_op"),
            independent.get("independent"), independent.get("boundary_task_id")) != (76, 63, 76, 63, "PASS", "t26116"):
        raise RuntimeError("actual main/independent accepted own-cohort N/K/source differs")
    return config


def source_inputs(config):
    spec = config["source_definition"]
    inputs = {"graph_complete": dict(path=spec["source_records"]["graph"], max_bytes=65536),
        "boundary_manifest": dict(path=spec["source_records"]["boundary"], max_bytes=65536)}
    for name, path in config["original_math"].items():
        inputs[name] = dict(path=path, max_bytes=65536)
    for name in ("physical_node_ids", "boundary_node_ids", "full_node_basis", "normalized_node_operator", "analysis_center"):
        inputs[name] = dict(path=spec["arrays"][name], max_bytes=1048576)
    for name, path in spec["preprocessing"]["fitted_parameter_files"].items():
        inputs["fitted_" + name] = dict(path=path, max_bytes=65536)
    return inputs


def require_unattempted():
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("same new guidance task exists; no duplicate")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream):
                raise RuntimeError("same new guidance task archived; no replay")
    if Path(str(BASE) + ".submission_intent.json").exists():
        raise RuntimeError("new guidance sole actual opportunity consumed")


def task(node):
    if node not in worker.NODES:
        raise ValueError("one approved CPU node required")
    command = shlex.join(["timeout", "600s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--write"])
    argv = [records.CLI, "submit", "--description", "EPA primary88101 L1 accepted cohort complete ranking and train-only guidance",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "4096", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "One original complete ranking of accepted N76 K63 training node basis, joined original physical axis/center/operator; no graph refit, observations or held/future input.",
        "--allowed-node", node]
    return dict(command=command, argv=argv, signature=SIGNATURE, allowed_nodes=[node], output=OUTPUT,
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("selected request incomplete; end all remote/CLI, no replay")
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs):
    if len(observed) != len(inputs) or {row.get("role") for row in observed} != set(inputs):
        raise RuntimeError("actual guidance input set incomplete")
    for row in observed:
        wanted = inputs[row["role"]]
        if (row.get("path") != wanted["path"] or row.get("max_bytes") != wanted["max_bytes"]
                or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= wanted["max_bytes"]
                or any(row.get(key) is not True for key in ("present", "readable", "ready"))):
            raise RuntimeError("actual guidance input visibility differs")


def prepare(node):
    config = definition(); require_unattempted(); work = task(node)
    members = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new worker/config exceeds64KiB wire")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    inputs = source_inputs(config)
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", source_binding=config, members=inventory, task=work, scientific_execution=False))
    keys = {label: Path(r"C:\Users\Liang\.ssh\id_ed25519") for label in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INPUT_STAT, json.dumps(inputs), SNAPSHOT, OUTPUT, environment=ENV)
        facts = retain("first_input_stat", session.login(command, timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("hostname"), facts.get("uid"), facts.get("gid")) != ("MIDPOINT2_FIRST_SOURCE_SCALAR_STAT_ONLY", "zndx", 1004, 1008)
                or facts.get("all_sources_bounded_and_readable") is not True or facts.get("new_snapshot_exists") is not False
                or facts.get("new_output_exists") is not False or facts.get("arrays_read") is not False):
            raise RuntimeError("new guidance fixed source stat failed or namespace occupied")
        validate_inputs(facts["inputs"], inputs)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "guidance install stdout"),
            access.transport.channel_text(stderr.read(65537), "guidance install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new guidance worker/config installation unconfirmed")
        command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment=ENV)
        facts = retain("visibility", session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("EPA_L1_GUIDANCE_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                or facts.get("all_sources_readable") is not True or facts.get("resource_ready_at_capture") is not True
                or facts.get("arrays_read") is not False or facts.get("scientific_execution") is not False):
            raise RuntimeError("one actual guidance execution node lacks runtime/input/1CPU/4GiB")
        validate_inputs(facts["inputs"], inputs)
    prepared = dict(state="EPA_L1_GUIDANCE_PREPARED_NOT_SUBMITTED", source_binding=config, task=work,
        members=inventory, prepared_at_epoch=time.time(), scientific_execution=False, capacity_reserved=False)
    save("prepared", prepared); return prepared


def submit(node):
    config = definition(); require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8")); work = task(node)
    if (prepared.get("state") != "EPA_L1_GUIDANCE_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or prepared.get("task") != work or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("fresh same-node exact guidance prepare required before CLI")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    save("submission_intent", dict(work, state="SOLE_GUIDANCE_SUBMISSION_CONSUMED_BEFORE_CLI"))
    try:
        reply = subprocess.run(work["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("guidance CLI uncertain; no replay") from exc
    save("submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("sole guidance queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (SIGNATURE, work["command"], ROOT, 1, 4096, [node], 0):
        raise RuntimeError("actual new guidance queue identity/resources differ")
    receipt = dict(work, state="EPA_L1_GUIDANCE_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    parser.add_argument("--node", choices=worker.NODES, required=True); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare(args.node) if args.phase == "prepare" else submit(args.node); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
