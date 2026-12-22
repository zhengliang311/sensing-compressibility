"""Prepare and submit exactly eight own-fit EPA boundary shards once."""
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
import stage1b_epa_88101_boundaries_20261101_r1 as worker

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
SNAPSHOT, NODES = str(worker.SNAPSHOT), worker.NODES
BASE = LOCAL / "logs" / (NAME + ".dispatch")
CONFIG = LOCAL / "configs" / (NAME + ".json")
NAMES, ENV = (NAME + ".py", NAME + ".json"), dict(retained.ENV)
PREFIX = "sensing-compressibility/epa-88101-boundaries-20261101-r1/"
OUTPUTS = [str(worker.output(case)) for case in worker.CASES]
# Only the generic pure installation interface is reused; no old entry is run.
INSTALL = (retained.INSTALL.replace("output=pathlib.Path(sys.argv[3])", "outputs=json.loads(sys.argv[3])")
    .replace("output.exists()", "any(pathlib.Path(p).exists() for p in outputs)"))
INPUT_STAT = r'''
import json,os,pathlib,socket,sys
inputs=json.loads(sys.argv[1]);snapshot=pathlib.Path(sys.argv[2]);outputs=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new boundary input-stat account differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes'] and ('recorded_bytes' not in row or size==row['recorded_bytes'])
 observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes'],ready=bool(ready)))
print(json.dumps(dict(state='EPA_BOUNDARY_INPUT_METADATA_ONLY',hostname='zndx',uid=1004,gid=1008,inputs=observed,
 new_snapshot_exists=snapshot.exists(),existing_new_outputs=[p for p in outputs if pathlib.Path(p).exists()],
 arrays_or_selection_bodies_read=False,scientific_execution=False),sort_keys=True))
'''
NODE = r'''
import json,os,pathlib,socket,sys,time
import numpy as np
node,snapshot,python=sys.argv[1:4];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[4]);inputs=json.loads(sys.argv[5]);outputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new boundary node/account differs')
if (sys.version.split()[0],np.__version__)!=('3.10.14','2.1.3') or pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('original boundary runtime differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/row['name']).is_file() or (snapshot/row['name']).stat().st_size!=row['bytes'] for row in members):raise RuntimeError('new boundary worker/config visibility differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes'] and ('recorded_bytes' not in row or size==row['recorded_bytes'])
 observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes'],ready=bool(ready)))
if any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new boundary output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='EPA_BOUNDARY_INPUT_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,
 runtime=dict(python=sys.version.split()[0],numpy=np.__version__),mem_available_kib=memory,affinity_cpu_count=affinity,
 load1m=os.getloadavg()[0],captured_at_epoch=time.time(),resource_ready_at_capture=memory>=4194304 and affinity>=1,
 arrays_or_selection_bodies_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    main = json.loads((LOCAL / config["source_acceptance_main"]).read_text(encoding="utf-8"))["t24652"]
    independent = json.loads((LOCAL / config["source_acceptance_independent"]).read_text(encoding="utf-8"))["t24652"]
    if (config.get("schema") != NAME or config.get("source_task_id") != "t24652" or config.get("source_root") != str(worker.SOURCE)
            or config.get("case_order") != list(worker.CASES) or config.get("N_in_case_order") != [row["N"] for row in worker.CASES.values()]
            or (config.get("source_stream_count"), config.get("source_calendar_rows")) != (1267, 35064)
            or config.get("source_core", {}).get("path") != str(worker.CORE) or config["source_core"].get("recorded_bytes") != 8047
            or config.get("execution") != dict(cpu_cores=1, ram_mib=4096, timeout_seconds=900, blas_threads=1,
                allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False)
            or config.get("graph_or_held_score_dispatch") is not False
            or main.get("state") != "ACCEPTED_SOURCE_NORMALIZATION_AND_TRAINING_FIT_SELECTION_PRECURSOR_ONLY"
            or main.get("original_exit_code") != 0 or main.get("selected_geometry_unresolved_all_eight_views") != 0
            or independent.get("disposition") != "ACCEPTED_PRIMARY_SOURCE_NORMALIZATION_AND_TRAINING_FIT_SELECTION_PRECURSOR_ONLY"
            or independent.get("original_exit") != 0 or independent.get("task_id") != "t24652"):
        raise RuntimeError("accepted primary source precursor or eight-view boundary definition differs")
    for scale in worker.COUNTS:
        if main.get(scale, {}).get("selected_sites") != [row[0] for row in worker.COUNTS[scale]]:
            raise RuntimeError("accepted own-view physical cohort counts differ")
    return config


def source_inputs():
    paths = sorted({path for case in worker.CASES for path in worker.input_paths(case)})
    inputs = {"input_" + str(index): dict(path=path, max_bytes=400 * 1024**2 if path.endswith("primary_stream_values.npy") else 1024**2)
        for index, path in enumerate(paths)}
    inputs["original_forward_fill"] = dict(path=str(worker.CORE), max_bytes=8047, recorded_bytes=8047)
    return inputs


def require_unattempted():
    if any((row.get("signature") or "").startswith(PREFIX) or NAMES[0] in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("new boundary family already has an actual identity; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(PREFIX in line or NAMES[0] in line for line in stream):
                raise RuntimeError("new boundary family already archived; no replay")
    if any(Path(str(BASE) + ".submission_" + case + "_intent.json").exists() for case in worker.CASES):
        raise RuntimeError("new boundary actual identity consumed; no replay")


def task(case, nodes):
    command = shlex.join(["timeout", "900s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--case", case, "--write"])
    argv = [records.CLI, "submit", "--description", "EPA primary88101 own-fit boundary " + case, "--cmd", command,
        "--cwd", ROOT, "--signature", PREFIX + case, "--project", "sensing-compressibility", "--cpu", "1", "--ram-mb", "4096",
        "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging",
        "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "CPU-only materialization of accepted primary88101 own-fit streams/masks/causal input using saved parameters; no source refit, graph, spectrum or held scoring."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(case=case, command=command, argv=argv, signature=PREFIX + case, allowed_nodes=list(nodes),
        output=str(worker.output(case)), cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("new boundary selected request incomplete; no later request/reconnect/replay")
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs):
    if len(observed) != len(inputs) or {row.get("role") for row in observed} != set(inputs):
        raise RuntimeError("fixed accepted own-view boundary input roles differ")
    for row in observed:
        expected = inputs[row["role"]]
        if (row.get("path") != expected["path"] or row.get("max_bytes") != expected["max_bytes"] or row.get("ready") is not True
                or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= expected["max_bytes"]
                or ("recorded_bytes" in expected and row["bytes"] != expected["recorded_bytes"])):
            raise RuntimeError("required own-view array/selection/core absent or outside actual bound")


def prepare():
    config = definition(); require_unattempted(); members = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new boundary two-member source wire exceeds64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]
    inputs, ready = source_inputs(), []
    save("preparation_intent", dict(state="CONSUMED_BEFORE_NEW_BOUNDARY_SESSION", source_binding=config, members=inventory,
        input_paths=inputs, outputs=OUTPUTS, excluded_unknown_nodes=["node001", "node004", "node005"], scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INPUT_STAT, json.dumps(inputs), SNAPSHOT, json.dumps(OUTPUTS), environment=ENV)
        facts = retain("first_input_stat", session.login(command, timeout=35), session.selected_gateway)
        if ((facts.get("state"), facts.get("hostname"), facts.get("uid"), facts.get("gid")) != ("EPA_BOUNDARY_INPUT_METADATA_ONLY", "zndx", 1004, 1008)
                or facts.get("new_snapshot_exists") is not False or facts.get("existing_new_outputs") != []
                or facts.get("arrays_or_selection_bodies_read") is not False or facts.get("scientific_execution") is not False):
            raise RuntimeError("new boundary metadata scope or namespace differs")
        validate_inputs(facts["inputs"], inputs)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps(OUTPUTS), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "boundary source stdout"),
            access.transport.channel_text(stderr.read(65537), "boundary source stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new boundary sole source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, PYTHON, json.dumps(inventory), json.dumps(inputs), json.dumps(OUTPUTS), environment=ENV)
            facts = retain("visibility_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("EPA_BOUNDARY_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or facts.get("arrays_or_selection_bodies_read") is not False or facts.get("scientific_execution") is not False):
                raise RuntimeError("new boundary node visibility scope differs")
            validate_inputs(facts["inputs"], inputs)
            if facts.get("resource_ready_at_capture") is True:
                ready.append(node)
    if not ready:
        raise RuntimeError("no own-view dependency/runtime-visible oneCPU/4GiB candidate")
    prepared = dict(state="EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED", source_binding=config, tasks=[task(case, ready) for case in worker.CASES],
        members=inventory, prepared_at_epoch=time.time(), capacity_reserved=False, scientific_execution=False)
    save("prepared", prepared)
    return dict(state=prepared["state"], tasks=8, allowed_nodes=ready, scientific_acceptance=False)


def submit():
    config = definition(); require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8")); items = prepared.get("tasks", [])
    nodes = items[0].get("allowed_nodes", []) if len(items) == 8 else []
    if (prepared.get("state") != "EIGHT_BOUNDARIES_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config or not nodes
            or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or items != [task(case, nodes) for case in worker.CASES] or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("fresh exact eight own-view boundary tasks required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in items:
        label = "submission_" + item["case"]
        save(label + "_intent", dict(item, state="SOLE_OWN_VIEW_BOUNDARY_SUBMISSION_CONSUMED_BEFORE_CLI"))
        try:
            reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        except subprocess.TimeoutExpired as exc:
            save(label + "_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError("new boundary CLI outcome uncertain; no later task/replay") from exc
        save(label + "_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
            raise RuntimeError("new boundary sole queue outcome unconfirmed; no later task/replay")
        actual = records.exact_queue_records(ids)[ids[0]]
        if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (item["signature"], item["command"], ROOT, 1, 4096, nodes, 0):
            raise RuntimeError("new boundary actual queue identity/resources differ")
        receipt = dict(item, state="OWN_VIEW_BOUNDARY_SUBMITTED_NOT_ACCEPTED", task_id=ids[0], scientific_acceptance=False)
        save(label + "_receipt", receipt); receipts.append(receipt)
    save("receipts", receipts)
    return dict(state="EIGHT_OWN_VIEW_BOUNDARIES_SUBMITTED_ONLY", task_ids=[row["task_id"] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_NEW_BOUNDARIES_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
