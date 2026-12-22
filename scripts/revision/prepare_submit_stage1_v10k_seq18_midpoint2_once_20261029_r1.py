"""First stat, install, admit and sole Scheduleurm submission of midpoint2."""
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
import prepare_submit_stage1_v10k_seq18_midpoint_scalar_once_20261023_r1 as previous
import stage1_v10k_postpilot_parent_comparison_20261007 as contract
import stage1_v10k_seq18_midpoint2_20261029_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
SNAPSHOT, OUTPUT = str(worker.SNAPSHOT), str(worker.OUTPUT)
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
NAMES = (NAME + ".py", NAME + ".json")
NODES = ("node002", "node003", "node006")
SIGNATURE = "sensing-compressibility/v10k-seq18-midpoint2-20261029-r1"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="-1")
# These generic source/visibility interfaces are reused, not the consumed old entry.
INSTALL, NODE = previous.INSTALL, previous.NODE
INPUT_STAT = r'''
import json,os,pathlib,socket,sys
inputs=json.loads(sys.argv[1]);snapshot=pathlib.Path(sys.argv[2]);output=pathlib.Path(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('midpoint2 input stat host/account differs')
observed=[]
for role,row in inputs.items():
    path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None
    readable=present and os.access(path,os.R_OK)
    ready=readable and 0<size<=row['max_bytes'] and ('existing_observed_size' not in row or size==row['existing_observed_size'])
    observed.append(dict(role=role,path=row['path'],present=present,readable=readable,bytes=size,max_bytes=row['max_bytes'],ready=bool(ready)))
print(json.dumps(dict(state='MIDPOINT2_FIRST_SOURCE_SCALAR_STAT_ONLY',hostname='zndx',uid=1004,gid=1008,
    inputs=observed,all_sources_bounded_and_readable=all(row['ready'] for row in observed),
    new_snapshot_exists=snapshot.exists(),new_output_exists=output.exists(),arrays_read=False,
    accepted_originals_rehashed_or_copied=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config = json.loads(CONFIG.read_text(encoding="utf-8")); worker.validate_binding(config, contract)
    wanted = config["accepted_lower"]
    for role in ("main", "independent"):
        review = json.loads((LOCAL / config["child_acceptance"][role]).read_text(encoding="utf-8"))
        rows = [row for row in review.get("results", []) if row.get("task_id") == "t21122"]
        if len(rows) != 1: raise RuntimeError("unique accepted lower2 review required")
        row = rows[0]
        if (row.get("main") != "PASS" or row.get("target_key") != "seq18_lower2"
                or any(row.get(key) != wanted[key] for key in ("task_id", "run_id", "prefix", "interval", "eigenvalue_min", "eigenvalue_max"))):
            raise RuntimeError("actual accepted lower2 scientific identity differs")
        if role == "main":
            if row.get("state") != "MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE" or row.get("observed_count") != wanted["observed_eigenpairs"]:
                raise RuntimeError("actual lower2 main review differs")
        elif (review.get("independent") != "PASS" or row.get("independent") != "PASS"
                or row.get("state") != "SCIENTIFICALLY_ACCEPTED_CHILD_ONLY" or row.get("scientific_acceptance") is not True
                or row.get("observed_eigenpairs") != wanted["observed_eigenpairs"]):
            raise RuntimeError("actual independent child-only acceptance required")
    failed = config["failed_parent"]
    failure = json.loads((LOCAL / failed["failure_observation_record"]).read_text(encoding="utf-8"))
    contract.same(failure, dict(state="CONFIRMED_NEW_TERMINAL_NUMERICAL_FAILURE_NOT_ACCEPTED", task_id="t19717",
        run_id=failed["run_id"], prefix=failed["prefix"], interval=failed["interval"],
        scientific_child_parent_or_energy_accepted=False), "retained failed diagnostic source")
    contract.same(failure["original_worker_exit"], dict(exit_code=1, solver_returncode=1, status="solver_failed"), "retained failed worker classification")
    return config


def require_unattempted():
    rows = records.queue_tasks()
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in rows):
        raise RuntimeError("new midpoint2 actual queue identity exists; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream): raise RuntimeError("midpoint2 archived identity exists; no replay")
    if Path(str(BASE) + ".submission_intent.json").exists(): raise RuntimeError("midpoint2 sole actual opportunity consumed")
    return [dict(task_id=row.get("id"), status=row.get("status"), node=row.get("node"), cpu_cores=row.get("cpu_cores"), ram_mb=row.get("ram_mb"))
        for row in rows if row.get("status") not in ("done", "failed", "cancelled")]


def source_inputs(config):
    return dict(config["files"], comparator=dict(path=str(worker.ORIGINAL), max_bytes=65536),
        tree=dict(path=str(worker.TREE), max_bytes=65536, existing_observed_size=18217))


def task(nodes):
    command = shlex.join(["timeout", "300s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--write"])
    argv = [records.CLI, "submit", "--description", "V10k accepted lower2 vs failed t19717 actual midpoint0.971875 scalar prerequisite",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "1", "--ram-mb", "1024", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training",
        "--cpu-training-justification", "CPU-only new per-mode scalar comparison and true midpoint neighbors; no graph fit, eigensolve, residual validator or copied arrays."]
    for node in nodes: argv += ["--allowed-node", node]
    return dict(sequence=18, split=0.971875, signature=SIGNATURE, command=command, argv=argv, allowed_nodes=list(nodes),
        output=OUTPUT, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("midpoint2 selected request failed/incomplete; no later action/reconnect/replay")
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs, with_ready=False):
    if len(observed) != 6 or {row.get("role") for row in observed} != set(inputs): raise RuntimeError("fixed six midpoint2 inputs required")
    for row in observed:
        expected = inputs[row["role"]]
        if row.get("path") != expected["path"] or row.get("max_bytes") != expected["max_bytes"]:
            raise RuntimeError("fixed midpoint2 input path/bound differs")
        if (type(row.get("bytes")) is not int or not 0 < row["bytes"] <= row["max_bytes"]
                or ("existing_observed_size" in expected and row["bytes"] != expected["existing_observed_size"])):
            raise RuntimeError("required original scalar/source missing or outside original bound; hold without fallback")
        if with_ready and any(row.get(key) is not True for key in ("present", "readable", "ready")):
            raise RuntimeError("required original midpoint2 scalar/source is not ready")


def prepare():
    config = definition(); account = require_unattempted(); members = []
    for name in NAMES:
        path = LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name; body = path.read_bytes()
        if name.endswith(".py"): ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536: raise RuntimeError("new midpoint2 two-member installation exceeds64KiB")
    inventory = [dict(name=row["name"], bytes=row["bytes"]) for row in members]; inputs = source_inputs(config); ready = []
    save("preparation_intent", dict(state="CONSUMED_BEFORE_MIDPOINT2_FIRST_STAT_SESSION", source_binding=config,
        members=inventory, current_scheduler_account=account, excluded_unknown_nodes=["node001", "node004", "node005"], scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INPUT_STAT, json.dumps(inputs), SNAPSHOT, OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        facts = retain("first_input_stat", session.login(command, timeout=35), session.selected_gateway)
        if (facts.get("state"), facts.get("hostname"), facts.get("uid"), facts.get("gid")) != ("MIDPOINT2_FIRST_SOURCE_SCALAR_STAT_ONLY", "zndx", 1004, 1008):
            raise RuntimeError("midpoint2 first metadata stat identity differs")
        if (facts.get("all_sources_bounded_and_readable") is not True or facts.get("new_snapshot_exists") is not False
                or facts.get("new_output_exists") is not False or any(facts.get(key) is not False for key in (
                    "arrays_read", "accepted_originals_rehashed_or_copied", "scientific_execution"))):
            raise RuntimeError("midpoint2 original input absent/over-bound or new namespace occupied; no later action")
        validate_inputs(facts.get("inputs", []), inputs, with_ready=True)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "midpoint2 install stdout"),
            access.transport.channel_text(stderr.read(65537), "midpoint2 install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new midpoint2 installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment={"PYTHONDONTWRITEBYTECODE": "1"})
            facts = retain("visibility_" + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("NEW_MIDPOINT_SOURCES_SCALARS_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or any(facts.get(key) is not False for key in ("arrays_read", "runtime_import_repeated", "old_hashes_computed", "scientific_execution"))):
                raise RuntimeError("fixed midpoint2 compute-node visibility scope differs")
            validate_inputs(facts.get("inputs", []), inputs)
            if facts.get("resource_ready_at_capture") is True: ready.append(node)
    if not ready: raise RuntimeError("no original-input-visible eligible node has one CPU/1GiB; no replay")
    prepared = dict(state="MIDPOINT2_PREPARED_NOT_SUBMITTED", source_binding=config, tasks=[task(ready)], members=inventory,
        initial_input_stat_only=True, capacity_reserved=False, scientific_execution=False)
    save("prepared", prepared); return prepared


def submit():
    config = definition(); account = require_unattempted(); prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    tasks = prepared.get("tasks", []); nodes = tasks[0].get("allowed_nodes", []) if len(tasks) == 1 else []
    if (prepared.get("state") != "MIDPOINT2_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or not nodes or len(nodes) != len(set(nodes)) or any(node not in NODES for node in nodes) or tasks != [task(nodes)]):
        raise RuntimeError("exact sole prepared midpoint2 identity/resources required")
    item = tasks[0]; save("submission_intent", dict(item, state="CONSUMED_BEFORE_SOLE_MIDPOINT2_CLI", current_scheduler_account=account))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + name + ".txt") for name in ("stdout", "stderr")]
    with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
        child = subprocess.Popen(item["argv"], cwd=LOCAL, env=environment, stdout=out, stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        try: code = child.wait(timeout=60)
        except subprocess.TimeoutExpired:
            child.kill(); save("submission_result", dict(uncertain=True, stdout_path=str(paths[0]), stderr_path=str(paths[1])))
            raise RuntimeError("sole midpoint2 CLI outcome uncertain; no replay")
    bodies = []
    for path in paths:
        with path.open("rb") as stream: bodies.append(stream.read(65537))
    result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode()); save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("sole midpoint2 actual queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (SIGNATURE, item["command"], ROOT, 1, 1024, nodes, 0):
        raise RuntimeError("actual midpoint2 scheduler identity/resources differ")
    receipt = dict(item, task_id=ids[0], state="MIDPOINT2_SUBMITTED_NOT_ACCEPTED", scientific_acceptance=False)
    save("submission_receipt", receipt); save("receipts", [receipt]); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc: report = dict(state="HOLD_MIDPOINT2_NO_LATER_ACTION_OR_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
