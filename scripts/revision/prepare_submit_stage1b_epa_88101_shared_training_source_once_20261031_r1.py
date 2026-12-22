"""Install and submit one shared primary88101 source conversion, never replay."""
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
import prepare_submit_stage1_v10k_seq18_midpoint2_once_20261029_r1 as retained
import stage1b_epa_88101_shared_training_source_20261031_r1 as worker
import stage1b_epa_training_source_semantics_20261022_r1 as original

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
SNAPSHOT, OUTPUT = str(worker.SNAPSHOT), str(worker.OUTPUT)
BASE = LOCAL / "logs" / (NAME + ".dispatch")
CONFIG = LOCAL / "configs" / (NAME + ".json")
NAMES, NODES = (NAME + ".py", NAME + ".json"), worker.NODES
SIGNATURE = "sensing-compressibility/epa-primary88101-shared-training-source-20261031-r1"
ENV, INSTALL = dict(retained.ENV), retained.INSTALL
INPUT_STAT = retained.INPUT_STAT
NODE = r'''
import json,os,pathlib,socket,sys,time
import numpy as np
import pandas as pd
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new primary source node/account differs')
if (sys.version.split()[0],np.__version__,pd.__version__)!=('3.10.14','2.1.3','2.2.3') or pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('primary original runtime differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes'] for row in members):raise RuntimeError('new primary worker/config visibility differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and size==row['existing_observed_size']
 observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes'],present=present,readable=readable,ready=bool(ready)))
if pathlib.Path(output).exists():raise RuntimeError('new primary source output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='PRIMARY_SOURCE_INPUT_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,
 runtime=dict(python=sys.version.split()[0],numpy=np.__version__,pandas=pd.__version__),
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],captured_at_epoch=time.time(),
 all_sources_readable=all(row['ready'] for row in observed),resource_ready_at_capture=memory>=8388608 and affinity>=1,
 capacity_reserved=False,arrays_or_csv_bodies_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    adoption = json.loads((LOCAL / config["human_adoption_record"]).read_text(encoding="utf-8"))
    expected_inputs = [dict(case="88101_" + str(year), **original.input_spec("88101_" + str(year))) for year in (2018, 2019, 2020, 2021)]
    expected_resources = dict(cpu_cores=1, ram_mib=8192, timeout_seconds=7200, blas_threads=1,
        max_auto_retry=0, result_sync=False, allowed_nodes=list(NODES))
    if (config.get("schema") != NAME or config.get("primary_parameter") != "88101"
            or config.get("primary_inputs") != expected_inputs or config.get("resource_proposal") != expected_resources
            or config.get("installed_original_helper") != dict(path=str(worker.ORIGINAL), bytes=12094,
                reuse_scope="Pure original input_spec/FIELDS/KEY_FIELDS/normalize only; never rerun the retired diagnostic")
            or config.get("fitting_views") != {name: dict(fitting_rows=first, held_stop_rows=last) for name, (first, last) in worker.FITS.items()}
            or config.get("western_state_codes") != list(worker.WEST)
            or (config.get("minimum_fitting_completeness"), config.get("maximum_fitting_missing_gap_hours"), config.get("scale_floor")) != (.5, 720, 1e-6)
            or config.get("ties") != "NOT_SELECTED" or config.get("geographic_boundary_claimed") is not False
            or adoption.get("state") != "HUMAN_ADOPTED_SCIENTIFIC_DEFINITION_IMPLEMENTATION_PENDING"
            or adoption.get("adopted", {}).get("primary_parameter") != "88101"):
        raise RuntimeError("human-adopted primary88101 shared source work definition differs")
    return config


def source_inputs(config):
    return dict({row["case"]: dict(path=row["path"], max_bytes=row["bytes"], existing_observed_size=row["bytes"])
        for row in config["primary_inputs"]}, original_helper=dict(path=str(worker.ORIGINAL), max_bytes=12094, existing_observed_size=12094))


def require_unattempted():
    rows = records.queue_tasks()
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in rows):
        raise RuntimeError("new primary shared source actual identity exists; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream):
                raise RuntimeError("new primary shared source archived identity exists; no replay")
    if Path(str(BASE) + ".submission_intent.json").exists():
        raise RuntimeError("new primary source sole actual opportunity consumed")


def task(nodes):
    command = shlex.join(["timeout", "7200s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--write"])
    argv = [records.CLI, "submit", "--description", "EPA primary88101 shared training source and four fit fixed-POC selection",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "8192", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "Human-adopted primary88101 once-only source conversion and per-fit eligibility/unique-stream selection shared by two geographies; no graph/eigensolve/model fitting or future input."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(command=command, argv=argv, signature=SIGNATURE, allowed_nodes=list(nodes), output=OUTPUT,
        cpu_cores=1, ram_mib=8192, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("new primary selected request incomplete; no later action/reconnect/replay")
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs):
    if len(observed) != len(inputs) or {row.get("role") for row in observed} != set(inputs):
        raise RuntimeError("fixed four primary archives and original helper required")
    for row in observed:
        expected = inputs[row["role"]]
        if (row.get("path") != expected["path"] or row.get("max_bytes") != expected["max_bytes"]
                or row.get("bytes") != expected["existing_observed_size"]
                or any(row.get(key) is not True for key in ("present", "readable", "ready"))):
            raise RuntimeError("required primary archive/helper actual visibility differs")


def prepare():
    config = definition(); require_unattempted(); members = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new primary worker/config source wire exceeds64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    inputs, ready = source_inputs(config), []
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", source_binding=config, members=inventory,
        excluded_unknown_nodes=["node001", "node004", "node005"], scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INPUT_STAT, json.dumps(inputs), SNAPSHOT, OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        facts = retain("first_input_stat", session.login(command, timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("hostname"), facts.get("uid"), facts.get("gid")) != ("MIDPOINT2_FIRST_SOURCE_SCALAR_STAT_ONLY", "zndx", 1004, 1008)
                or facts.get("all_sources_bounded_and_readable") is not True or facts.get("new_snapshot_exists") is not False
                or facts.get("new_output_exists") is not False or facts.get("arrays_read") is not False
                or facts.get("accepted_originals_rehashed_or_copied") is not False or facts.get("scientific_execution") is not False):
            raise RuntimeError("new primary input stat incomplete or new namespace occupied")
        validate_inputs(facts["inputs"], inputs)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "primary install stdout"),
            access.transport.channel_text(stderr.read(65537), "primary install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new primary source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment=ENV)
            facts = retain("visibility_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("PRIMARY_SOURCE_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or facts.get("all_sources_readable") is not True or facts.get("arrays_or_csv_bodies_read") is not False
                    or facts.get("scientific_execution") is not False):
                raise RuntimeError("new primary runtime/input visibility incomplete")
            validate_inputs(facts["inputs"], inputs)
            if facts.get("resource_ready_at_capture") is True:
                ready.append(node)
    if not ready:
        raise RuntimeError("no primary source/runtime visible oneCPU/8GiB candidate")
    prepared = dict(state="PRIMARY_SHARED_SOURCE_PREPARED_NOT_SUBMITTED", source_binding=config, task=task(ready),
        members=inventory, prepared_at_epoch=time.time(), scientific_execution=False, capacity_reserved=False)
    save("prepared", prepared)
    return dict(state=prepared["state"], tasks=1, allowed_nodes=ready, scientific_acceptance=False)


def submit():
    config = definition(); require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    item = prepared.get("task", {}); nodes = item.get("allowed_nodes", [])
    if (prepared.get("state") != "PRIMARY_SHARED_SOURCE_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or item != task(nodes) or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("fresh exact primary source work order required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    save("submission_intent", dict(item, state="SOLE_PRIMARY_SOURCE_SUBMISSION_CONSUMED_BEFORE_CLI"))
    try:
        reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("primary source CLI uncertain; no replay") from exc
    save("submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("primary source sole queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (SIGNATURE, item["command"], ROOT, 1, 8192, nodes, 0):
        raise RuntimeError("new primary source actual queue identity/resources differ")
    receipt = dict(item, state="PRIMARY_SHARED_SOURCE_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_PRIMARY_SOURCE_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
