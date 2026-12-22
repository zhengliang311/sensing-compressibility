"""Only accepted r2 L1 full-training graph; original installed mathematics reused."""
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
import stage1b_epa_88101_l1_full_training_graph_20261101_r1 as worker

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME, ROOT, PYTHON = worker.NAME, worker.ROOT.as_posix(), worker.PYTHON.as_posix()
SNAPSHOT, OUTPUT = worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix()
BASE = LOCAL / "logs" / (NAME + ".dispatch")
CONFIG = LOCAL / "configs" / (NAME + ".json")
NAMES, NODES = (NAME + ".py", NAME + ".json"), worker.NODES
SIGNATURE = "sensing-compressibility/epa-88101-l1-full-training-graph-20261101-r1"
ENV, INSTALL = dict(retained.ENV, PYTHONPATH=worker.GRAPH_CLOSURE.as_posix()), retained.INSTALL
INPUT_STAT = retained.INPUT_STAT
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new graph node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('source-ready metadata absent')
for row in members:
 path=snapshot/row['name']
 if not path.is_file() or path.stat().st_size!=row['bytes']:raise RuntimeError('new graph worker/config visibility differs')
spec=importlib.util.spec_from_file_location('new_single_epa_graph',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
adapter=worker.load_adapter()
import numpy,pandas,scipy,sklearn,joblib
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__,sklearn=sklearn.__version__,joblib=joblib.__version__)
if (runtime['python'],runtime['numpy'])!=('3.10.14','2.1.3') or pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve():raise RuntimeError('original graph runtime differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes']
 observed.append(dict(role=role,path=row['path'],bytes=size,max_bytes=row['max_bytes'],present=present,readable=readable,ready=bool(ready)))
if pathlib.Path(output).exists():raise RuntimeError('new first graph output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,
 runtime=runtime,original_adapter=str(pathlib.Path(adapter.__file__).resolve()),mem_available_kib=memory,affinity_cpu_count=affinity,
 captured_at_epoch=time.time(),all_sources_readable=all(row['ready'] for row in observed),resource_ready_at_capture=memory>=8388608 and affinity>=4,
 capacity_reserved=False,arrays_or_csv_bodies_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def definition():
    config=json.loads(CONFIG.read_text(encoding="utf-8"));worker.validate_binding(config)
    actual={role:json.loads((LOCAL/path).read_text(encoding="utf-8")) for role,path in config["acceptance_records"].items()}
    if actual!=config["boundary_acceptance"]:
        raise RuntimeError("actual main and independent first-boundary records differ; no Session/input access")
    return config


def source_inputs(config):
    return dict(manifest=dict(path=(worker.BOUNDARY/"manifest.json").as_posix(),max_bytes=65536),
        original_adapter=dict(path=config["graph_adapter"],max_bytes=65536),
        **{name:dict(path=(worker.BOUNDARY/name).as_posix(),max_bytes=size) for name,size in (
            ("train_model_input_z.npy",worker.ROWS*worker.N*8+65536),
            ("train_timestamps_us.npy",worker.ROWS*8+65536),
            ("coordinates_lat_lon.npy",worker.N*16+65536),
            ("node_ids.npy",worker.N*44+65536),
            ("train_observed.npy",worker.ROWS*worker.N+65536))})


def require_unattempted():
    rows = records.queue_tasks()
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in rows):
        raise RuntimeError("new first graph shared source actual identity exists; no replay")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream):
                raise RuntimeError("new first graph shared source archived identity exists; no replay")
    if Path(str(BASE) + ".submission_intent.json").exists():
        raise RuntimeError("new first graph source sole actual opportunity consumed")


def task(nodes):
    command = shlex.join(["timeout", "86400s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", SNAPSHOT + "/" + NAMES[0], "--jobs", "4", "--write"])
    argv = [records.CLI, "submit", "--description", "EPA primary88101 accepted L1 full-training graph and node basis",
        "--cmd", command, "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility",
        "--cpu", "4", "--ram-mb", "8192", "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction",
        "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none", "--allow-cpu-training", "--cpu-training-justification",
        "Original EPA air graph and complete node spectrum on the accepted own-fit L1 training input; jobs4/BLAS1, no held/validation/future observations."]
    for node in nodes:
        argv += ["--allowed-node", node]
    return dict(command=command, argv=argv, signature=SIGNATURE, allowed_nodes=list(nodes), output=OUTPUT,
        cpu_cores=4, ram_mib=8192, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError("new first graph selected request incomplete; no later action/reconnect/replay")
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs):
    if len(observed) != len(inputs) or {row.get("role") for row in observed} != set(inputs):
        raise RuntimeError("fixed accepted fitting files and original adapter required")
    for row in observed:
        expected = inputs[row["role"]]
        if (row.get("path") != expected["path"] or row.get("max_bytes") != expected["max_bytes"]
                or type(row.get("bytes")) is not int or not 0 < row["bytes"] <= expected["max_bytes"]
                or any(row.get(key) is not True for key in ("present", "readable", "ready"))):
            raise RuntimeError("required fitting input or original adapter visibility differs")


def prepare():
    config = definition(); require_unattempted(); members = []
    for name in NAMES:
        body = (LOCAL / ("configs" if name.endswith(".json") else "scripts/revision") / name).read_bytes()
        if name.endswith(".py"):
            ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode("ascii")))
    wire = json.dumps(members).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("new first graph worker/config source wire exceeds64KiB")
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
            raise RuntimeError("new first graph input stat incomplete or new namespace occupied")
        validate_inputs(facts["inputs"], inputs)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "primary install stdout"),
            access.transport.channel_text(stderr.read(65537), "primary install stderr"), stdout.channel.recv_exit_status())
        installed = retain("installation_result", reply, session.selected_gateway)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY", inventory, True):
            raise RuntimeError("new first graph source installation unconfirmed")
        for node in NODES:
            command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment=ENV)
            facts = retain("visibility_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or facts.get("all_sources_readable") is not True or facts.get("arrays_or_csv_bodies_read") is not False
                    or facts.get("scientific_execution") is not False):
                raise RuntimeError("new first graph runtime/input visibility incomplete")
            validate_inputs(facts["inputs"], inputs)
            if facts.get("resource_ready_at_capture") is True:
                ready.append(node)
    if not ready:
        raise RuntimeError("no first graph/runtime visible fourCPU/8GiB candidate")
    prepared = dict(state="FIRST_EPA_GRAPH_PREPARED_NOT_SUBMITTED", source_binding=config, task=task(ready),
        members=inventory, prepared_at_epoch=time.time(), scientific_execution=False, capacity_reserved=False)
    save("prepared", prepared)
    return dict(state=prepared["state"], tasks=1, allowed_nodes=ready, scientific_acceptance=False)


def submit():
    config = definition(); require_unattempted()
    prepared = json.loads(Path(str(BASE) + ".prepared.json").read_text(encoding="utf-8"))
    item = prepared.get("task", {}); nodes = item.get("allowed_nodes", [])
    if (prepared.get("state") != "FIRST_EPA_GRAPH_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or item != task(nodes) or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("fresh exact first graph work order required")
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    save("submission_intent", dict(item, state="SOLE_FIRST_EPA_GRAPH_SUBMISSION_CONSUMED_BEFORE_CLI"))
    try:
        reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save("submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("first graph CLI uncertain; no replay") from exc
    save("submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("first graph sole queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (SIGNATURE, item["command"], ROOT, 4, 8192, nodes, 0):
        raise RuntimeError("new first graph source actual queue identity/resources differ")
    receipt = dict(item, state="FIRST_EPA_GRAPH_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False)
    save("submission_receipt", receipt)
    return receipt


def require_graph_identity_absent():
    if any(row.get("signature") == SIGNATURE or NAMES[0] in (row.get("cmd") or "") for row in records.queue_tasks()):
        raise RuntimeError("same first graph task already exists; no continuation")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream):
                raise RuntimeError("same first graph archived task already exists; no continuation")


def _original_uncreated_binding():
    """This same prepared identity, refused at state_lock before task creation."""
    config = definition()
    read = lambda label: json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))
    result, prepared, intent, installation = (read(label) for label in
        ("submission_result", "prepared", "submission_intent", "installation_result"))
    main_path = LOCAL / "logs/stage1b_epa_88101_l1_full_training_graph_local_precreation_reconciliation_20261101_r1.json"
    independent_path = LOCAL / "logs/stage1b_epa_88101_l1_full_training_graph_submission_hold_independent_qualification_20261101_r1.json"
    main = json.loads(main_path.read_text(encoding="utf-8"))
    independent = json.loads(independent_path.read_text(encoding="utf-8"))
    authority = json.loads((LOCAL / "logs/stage1b_epa_88101_l1_full_training_graph_continue_authority_20261101_r1.json").read_text(encoding="utf-8"))
    members = [dict(name=NAMES[0], bytes=11519), dict(name=NAMES[1], bytes=6992)]
    installed = json.loads(installation.get("stdout", "{}"))
    if (authority.get("state") != "DIRECT_USER_AUTHORIZED_ORIGINAL_UNCREATED_GRAPH_CONTINUATION"
            or authority.get("phase") != "continue-uncreated-once" or authority.get("signature") != SIGNATURE
            or authority.get("scientific_worker_or_config_change") is not False
            or result.get("returncode") != 1 or result.get("stdout") != ""
            or any(marker not in result.get("stderr", "") for marker in
                ('command.py", line 92', 'locks.py", line 72', "path.touch()", "PermissionError: [Errno 13]"))
            or main.get("state") != "LOCAL_STATE_LOCK_ACCESS_DENIED_BEFORE_TASK_CREATION"
            or main.get("main") != "PASS_FAILURE_DISPOSITION_ONLY" or main.get("signature") != SIGNATURE
            or main.get("worker") != NAMES[0] or Path(main.get("state_directory", "")) != records.STATE
            or main.get("exact_local_reconciliation", {}).get("queue_matches") != 0
            or main.get("exact_local_reconciliation", {}).get("archive_matching_lines") != 0
            or main.get("new_task_created_by_this_attempt") is not False or main.get("new_graph_executed") is not False
            or independent.get("state") != "INDEPENDENT_PASS_LOCAL_SUBMISSION_LOCK_FAILURE_HOLD_NOT_GRAPH_FAILURE"
            or independent.get("independent") != "PASS" or independent.get("case") != worker.CASE
            or Path(independent.get("failed_lock_path", "")) != records.STATE / ".lock"
            or any(independent.get(key) is not False for key in
                ("task_build_in_this_cli_reached", "task_append_or_save_in_this_cli_reached", "graph_dispatch_confirmed", "graph_execution_confirmed"))
            or independent.get("submitted_task_id_from_this_cli") is not None):
        raise RuntimeError("original exact precreation refusal and both dispositions required; no Session/CLI")
    if (prepared.get("state") != "FIRST_EPA_GRAPH_PREPARED_NOT_SUBMITTED" or prepared.get("source_binding") != config
            or prepared.get("task") != task(NODES) or prepared.get("members") != members
            or intent != dict(task(NODES), state="SOLE_FIRST_EPA_GRAPH_SUBMISSION_CONSUMED_BEFORE_CLI")
            or main.get("installed_members") != members or installation.get("returncode") != 0
            or installation.get("stderr") != "" or installed.get("state") != "NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY"
            or installed.get("members") != members or installed.get("first_copy_bytes_compared") is not True):
        raise RuntimeError("original prepared/installed graph binding differs; no reinstallation or continuation")
    return config, members


def continuation_binding():
    if Path(str(BASE) + ".continuation_intent.json").exists():
        raise RuntimeError("named first graph continuation consumed; no replay")
    binding = _original_uncreated_binding()
    require_graph_identity_absent()
    return binding


def ready_pair_binding():
    if Path(str(BASE) + ".ready_pair_intent.json").exists():
        raise RuntimeError("named ready-pair continuation consumed; no replay")
    config, members = _original_uncreated_binding()
    read = lambda name: json.loads((LOCAL / "logs" / name).read_text(encoding="utf-8"))
    main = read("stage1b_epa_88101_l1_graph_continue_actual_main_disposition_20261101_r1.json")
    independent = read("stage1b_epa_88101_l1_graph_continue_actual_independent_disposition_20261101_r1.json")
    authority = read("stage1b_epa_88101_l1_graph_ready_pair_authority_20261101_r1.json")
    prior_intent = json.loads(Path(str(BASE) + ".continuation_intent.json").read_text(encoding="utf-8"))
    if (authority.get("state") != "DIRECT_USER_AUTHORIZED_READY_PAIR_ONLY_CONTINUATION"
            or authority.get("phase") != "continue-ready-pair-once" or authority.get("signature") != SIGNATURE
            or authority.get("candidate_nodes") != ["node002", "node003"]
            or authority.get("scientific_worker_or_config_change") is not False
            or main.get("state") != "SAME_GRAPH_CONTINUATION_HELD_AT_THIRD_NODE_BEFORE_SUBMISSION"
            or main.get("main") != "PASS_ACTUAL_DISPOSITION_ONLY" or main.get("phase") != "continue-uncreated-once"
            or any(main.get("submission", {}).get(key) is not False for key in
                ("fresh_workorder_written", "cli_invoked", "cli_result_written", "receipt_written", "new_task_created_by_this_phase"))
            or main.get("submission", {}).get("new_task_id") is not None
            or main.get("third_request", {}).get("node") != "node006"
            or main.get("third_request", {}).get("classification") != "SELECTED_SESSION_REQUEST_UNCERTAIN_TIMEOUT"
            or independent.get("state") != "INDEPENDENT_PASS_NAMED_CONTINUATION_THIRD_REQUEST_UNCERTAIN_PRE_SUBMISSION_HOLD"
            or independent.get("independent") != "PASS" or independent.get("phase") != "continue-uncreated-once"
            or independent.get("node006_selected_request") != "UNCERTAIN_NO_RETAINED_RESULT"
            or any(independent.get(key) is not False for key in
                ("submission_cli_called_in_this_continuation", "task_created_in_this_continuation", "graph_execution_started_in_this_continuation"))
            or prior_intent.get("members") != members or prior_intent.get("original_worker_and_output_unchanged") is not True
            or prior_intent.get("source_reinstallation") is not False):
        raise RuntimeError("authorized same-graph pair requires the previous pre-CLI hold; no Session/CLI")
    require_graph_identity_absent()
    return config, members


def node002_binding():
    if Path(str(BASE) + ".node002_only_intent.json").exists():
        raise RuntimeError("named node002-only continuation consumed; no replay")
    config, members = _original_uncreated_binding()
    read = lambda name: json.loads((LOCAL / "logs" / name).read_text(encoding="utf-8"))
    main = read("stage1b_epa_88101_l1_graph_ready_pair_actual_main_disposition_20261101_r1.json")
    independent = read("stage1b_epa_88101_l1_graph_ready_pair_actual_independent_disposition_20261101_r1.json")
    authority = read("stage1b_epa_88101_l1_graph_node002_authority_20261101_r1.json")
    if (authority.get("state") != "DIRECT_USER_AUTHORIZED_NODE002_ONLY_CONTINUATION"
            or authority.get("phase") != "continue-node002-once" or authority.get("signature") != SIGNATURE
            or authority.get("candidate_nodes") != ["node002"]
            or authority.get("scientific_worker_or_config_change") is not False
            or main.get("state") != "READY_PAIR_HELD_AT_SECOND_NODE_BEFORE_SUBMISSION"
            or main.get("main") != "PASS_ACTUAL_DISPOSITION_ONLY" or main.get("phase") != "continue-ready-pair-once"
            or any(main.get(key) is not False for key in
                ("fresh_workorder_written", "submission_cli_invoked", "cli_result_or_receipt_written", "new_task_created_by_this_phase"))
            or main.get("new_task_id") is not None
            or main.get("second_request", {}).get("node") != "node003"
            or main.get("second_request", {}).get("classification") != "SELECTED_SESSION_REQUEST_UNCERTAIN_TIMEOUT"
            or independent.get("state") != "INDEPENDENT_PASS_READY_PAIR_SECOND_REQUEST_UNCERTAIN_PRE_SUBMISSION_HOLD"
            or independent.get("independent") != "PASS" or independent.get("phase") != "continue-ready-pair-once"
            or independent.get("node003_selected_request") != "UNCERTAIN_NO_RETAINED_RESULT"
            or any(independent.get(key) is not False for key in
                ("submission_cli_called_in_this_phase", "task_created_in_this_phase", "graph_execution_started_in_this_phase"))
            or independent.get("same_worker_and_output_preserved") is not True):
        raise RuntimeError("authorized node002-only scope requires the ready-pair pre-CLI hold; no Session/CLI")
    require_graph_identity_absent()
    return config, members


def _submit_visible_graph_once(config, members, phase):
    nodes, prefix = {
        "continue-uncreated-once": (NODES, "continuation"),
        "continue-ready-pair-once": (("node002", "node003"), "ready_pair"),
        "continue-node002-once": (("node002",), "node002_only"),
    }[phase]
    inputs, ready, captures = source_inputs(config), [], []
    save(prefix + "_intent", dict(state="SAME_UNCREATED_GRAPH_CONTINUATION_CONSUMED_BEFORE_SESSION",
        original_submission_result=str(BASE.relative_to(LOCAL)) + ".submission_result.json", members=members,
        original_worker_and_output_unchanged=True, source_reinstallation=False, scientific_execution=False))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        for node in nodes:
            command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(members), json.dumps(inputs), environment=ENV)
            facts = retain(prefix + "_visibility_" + node, session.node(node, command, timeout=45), session.selected_gateway)
            if ((facts.get("state"), facts.get("node"), facts.get("uid"), facts.get("gid")) != ("FIRST_EPA_GRAPH_INPUT_RUNTIME_VISIBLE_ONLY", node, 1004, 1008)
                    or facts.get("all_sources_readable") is not True or facts.get("arrays_or_csv_bodies_read") is not False
                    or facts.get("scientific_execution") is not False
                    or facts.get("original_adapter") != config["graph_adapter"]
                    or (facts.get("runtime", {}).get("python"), facts.get("runtime", {}).get("numpy")) != ("3.10.14", "2.1.3")
                    or not 0 <= time.time() - facts.get("captured_at_epoch", 0) <= 120):
                raise RuntimeError("same graph fresh node/input/runtime binding differs; no later action")
            validate_inputs(facts["inputs"], inputs); captures.append(facts)
            if facts.get("resource_ready_at_capture") is True and facts.get("mem_available_kib", 0) >= 8388608 and facts.get("affinity_cpu_count", 0) >= 4:
                ready.append(node)
    if not ready or any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in captures):
        raise RuntimeError("same graph has no fresh fourCPU/8GiB candidate; continuation consumed")
    item = task(ready)
    save(prefix + "_fresh_workorder", dict(item, members=members, source_reinstallation=False, prepared_at_epoch=time.time()))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(item["argv"], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired as exc:
        save(prefix + "_submission_result", dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError("same graph continuation CLI uncertain; no replay") from exc
    save(prefix + "_submission_result", dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r"submitted (t\d+)", reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError("same graph continuation queue outcome unconfirmed; no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(key) for key in ("signature", "cmd", "cwd", "cpu_cores", "ram_mb", "allowed_nodes", "max_auto_retry")) != (SIGNATURE, item["command"], ROOT, 4, 8192, ready, 0):
        raise RuntimeError("same graph continuation queue identity/resources differ")
    receipt = dict(item, state="FIRST_EPA_GRAPH_SUBMITTED_ONLY", task_id=ids[0], scientific_acceptance=False,
        submission_phase=phase, original_worker_and_output_unchanged=True)
    save(prefix + "_submission_receipt", receipt)
    return receipt


def continue_uncreated_once():
    return _submit_visible_graph_once(*continuation_binding(), "continue-uncreated-once")


def continue_ready_pair_once():
    return _submit_visible_graph_once(*ready_pair_binding(), "continue-ready-pair-once")


def continue_node002_once():
    return _submit_visible_graph_once(*node002_binding(), "continue-node002-once")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "submit", "continue-uncreated-once", "continue-ready-pair-once", "continue-node002-once")); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical cwd required")
        report = {"prepare": prepare, "submit": submit, "continue-uncreated-once": continue_uncreated_once,
            "continue-ready-pair-once": continue_ready_pair_once, "continue-node002-once": continue_node002_once}[args.phase](); code = 0
    except Exception as exc:
        report = dict(state="HOLD_PRIMARY_SOURCE_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
