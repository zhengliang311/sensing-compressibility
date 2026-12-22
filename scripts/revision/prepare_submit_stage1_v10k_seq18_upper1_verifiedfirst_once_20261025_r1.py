"""New sole upper opportunity after accepted119 lower and actual midpoint proof."""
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
import prepare_submit_stage1_v10k_seq18_lower1_verifiedfirst_once_20261022_r1 as admission

access, records = admission.access, admission.records
LOCAL, ROOT, PYTHON, NODES = admission.LOCAL, admission.ROOT, admission.PYTHON, admission.NODES
RETAINED_UNKNOWN_NODES, OWN_LEGACY_USERS = admission.RETAINED_UNKNOWN_NODES, admission.OWN_LEGACY_USERS
ENV = dict(admission.ENV)
NAME = "stage1_v10k_seq18_upper1_verifiedfirst_20261025_r1"
BASE = LOCAL / ("logs/" + NAME + ".dispatch")
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT, WORKER = "code_snapshots/" + NAME, NAME + ".py"
MANIFEST = SNAPSHOT + "/configs/seq18.json"
PREFIX, COORDINATE = "all4_w10_09687500_09750000_recert_r2", "09687500_09750000"
INTERVAL = [.96875, .975]
SIGNATURE = "sensing-compressibility/v10k-seq18-upper1-verifiedfirst-20261025-r1"
RUN_PREFIX = "seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_"
STARTUP_ORDER = ["verify_dependency_hashes", "observe_cpu_placement", "acquire_locks", "fresh_target_admission", "setaffinity", "run_science"]
ACCEPTANCE_PATHS = dict(
    lower_main="logs/stage1_v10k_seq18_lower1_t18549_scientific_child_acceptance_20261023_r1.json",
    lower_independent="logs/stage1_v10k_seq18_lower1_t18549_independent_scientific_child_acceptance_20261023_r1.json",
    midpoint_main="logs/stage1_v10k_seq18_midpoint_t19682_main_scalar_acceptance_20261025_r1.json",
    midpoint_independent="logs/stage1_v10k_seq18_midpoint_t19682_independent_scalar_acceptance_20261025_r1.json")

TARGET_SOURCE = r'''
import json,os,pathlib,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix,snapshot=sys.argv[2:4];installed=sys.argv[4]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('upper target host/account differs')
reply=subprocess.run(['squeue','-h','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:raise RuntimeError('complete legacy allocation accounting unavailable')
rows=[]
for line in reply.stdout.splitlines():
    fields=line.strip().split('|')
    if len(fields)!=5 or not fields[4].isdigit():raise RuntimeError('legacy allocation row differs')
    rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
coordinate=prefix.removeprefix('all4_w10_').removesuffix('_recert_r2')
families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
 '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
 '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k','.direct_transition_claims/stage1_v10k_by_prefix',
 '.scheduleurm_runs/stage1_v10k','.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k')
existing=[str(p.relative_to(root)) for family in families for p in (root/family).glob('*'+coordinate+'*')]
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
existing.extend(str(p.relative_to(root)) for p in result.glob('*'+coordinate+'*'))
existing.extend(str(p.relative_to(root)) for p in (root/'logs').glob('*'+coordinate+'*'))
existing.extend(str(p.relative_to(root)) for p in (root/'code_snapshots').glob('*'+coordinate+'*'))
if (root/snapshot).exists() and not installed:existing.append(snapshot)
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,captured_at_epoch=time.time(),queue=rows,
 existing=sorted(set(existing)),coordinate_family_complete=True,scientific_execution=False),sort_keys=True))
'''

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('upper install host/account differs')
if len(wire)>65536 or snapshot.exists():raise RuntimeError('new upper source wire oversized or snapshot occupied')
members=json.loads(wire)
if [row['name'] for row in members]!=names:raise RuntimeError('fixed upper worker/manifest members differ')
snapshot.mkdir();(snapshot/'configs').mkdir();installed=[]
for row in members:
    body=base64.b64decode(row['body_base64'],validate=True)
    if len(body)!=row['bytes']:raise RuntimeError('upper source length differs')
    path=snapshot/row['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('upper first source copy differs')
    installed.append(dict(name=row['name'],bytes=len(body)))
report=dict(state='SEQ18_UPPER_TWO_NEW_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,run_id,worker=sys.argv[2:6];members=json.loads(sys.argv[6]);eligible=sys.argv[7]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('upper node/account differs')
if not(root/snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('upper source-ready metadata absent')
for row in members:
    path=root/snapshot/row['name']
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=row['bytes']:raise RuntimeError('new upper source visibility differs')
spec=importlib.util.spec_from_file_location('new_upper_science',root/snapshot/worker)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.MANIFEST_REL).read_text())
if w.validate_work_order(manifest)!=run_id:raise RuntimeError('upper work order/run differs')
solver=w.imported_source_paths();files=[solver,root/w.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',w.v3.PYTHON_BIN]
files += [root/path for path in w.v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('original upper numerical/input files absent')
if (root/w.v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('original V10k cache size differs')
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or w.v3.np.__version__!='2.1.3':raise RuntimeError('original upper runtime differs')
report=dict(state='SEQ18_UPPER_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',node=node,scientific_execution=False,
 accepted_assets_rehashed=False,capacity_reserved=False,dependencies_visible=True)
if eligible:
    try:report.update(state='SEQ18_UPPER_READY_MEASURED_CORE_RESOURCES_ONLY',facts=w.prepare_cpu_selection(root,node,run_id))
    except w.v3.DirectRunError as exc:report.update(state='SEQ18_UPPER_HELD_MEASURED_CORE_RESOURCES_ONLY',reason=str(exc))
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def require_fields(record, expected, label):
    if any(record.get(key) != value for key, value in expected.items()):
        raise RuntimeError(label + " differs")


def validate_local_target():
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    lower = json.loads(admission.CONFIG.read_text(encoding="utf-8"))
    require_fields(config, dict(schema=NAME, execution_protocol="scheduleurm_seq18_failed_child_upper1_verifiedfirst_20261025_r1",
        sequence=18, prefix=PREFIX, interval=INTERVAL, parent_prefix="all4_w10_09625000_09750000_recert_r2",
        child_index=2, execution_role="failed_child_bisection_upper", dependency_sequence=18,
        dependency_prefix="all4_w10_09625000_09687500_recert_r2", requested_node=None, logical_cpu_list=None,
        scheduler_task_id=None, allowed_nodes=list(NODES), code_snapshot=SNAPSHOT,
        expected_count=None, startup_order=STARTUP_ORDER), "new fixed upper target")
    if "run_id" in config:
        raise RuntimeError("upper run identity must be minted only in sole prepare")
    unchanged = ("original_files", "scientific_dependencies", "admission", "allocated_logical_cpus", "scientific_physical_cores",
        "memory_gib", "minimum_live_available_memory_gib", "load_is_independent_veto", "walltime_seconds",
        "watchdog_seconds", "heartbeat_seconds", "tol", "residual_gate", "cpu_resource_policy", "max_parallel_jobs", "max_jobs_per_node", "failed_parent")
    if any(config.get(key) != lower.get(key) for key in unchanged):
        raise RuntimeError("original numerical/resource/adverse-parent definitions changed")
    proofs = {key: json.loads((LOCAL / path).read_text(encoding="utf-8")) for key, path in ACCEPTANCE_PATHS.items()}
    deps = config["accepted_dependencies"]; left, midpoint = deps["lower"], deps["midpoint"]
    identity = dict(task_id="t18549", node="node002", run_id="seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z",
        prefix="all4_w10_09625000_09687500_recert_r2", interval=[.9625, .96875], n_eigenpairs=119,
        eigenvalue_min=.9625058426192565, eigenvalue_max=.9686627669865958, max_relative_residual=7.561279756505327e-8)
    require_fields(proofs["lower_main"], dict(identity, state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY", main="PASS"), "actual main lower acceptance")
    require_fields(proofs["lower_independent"], dict(identity, state="SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY", independent="PASS"), "actual independent lower acceptance")
    require_fields(left, dict(task_id=identity["task_id"], node=identity["node"], run_id=identity["run_id"], prefix=identity["prefix"],
        interval=identity["interval"], count=119, eigenvalue_min=identity["eigenvalue_min"], eigenvalue_max=identity["eigenvalue_max"],
        max_relative_residual=identity["max_relative_residual"], main_record=ACCEPTANCE_PATHS["lower_main"],
        independent_record=ACCEPTANCE_PATHS["lower_independent"], main_state="SCIENTIFICALLY_ACCEPTED_CHILD_ONLY",
        independent_state="SCIENTIFICALLY_ACCEPTED_SEQ18_LOWER1_CHILD_ONLY", main="PASS", independent="PASS"), "embedded accepted lower")
    require_fields(proofs["midpoint_main"], dict(state="ACCEPTED_SCALAR_PREDECESSOR_ONLY", main="PASS", task_id="t19682", node="node003",
        accepted_lower_count=119, spectral_max_abs_difference=2.368242268957488e-10, modal_max_abs_difference=3.043289604764965e-7,
        boundary=.96875, accepted_left_max=.9686627669865958, actual_historical_right_neighbor=.9687598662728427,
        upper_expected_count=None, diagnostic124_is_completeness_evidence=False), "actual main midpoint acceptance")
    require_fields(proofs["midpoint_independent"], dict(state="PASS_SCALAR_PREDECESSOR_ONLY", task_id="t19682", node="node003",
        upper_expected_count=None, diagnostic_upper_count_is_completeness_witness=False), "actual independent midpoint acceptance")
    require_fields(proofs["midpoint_independent"]["accepted_scope"], dict(accepted_and_diagnostic_lower_count=119,
        spectral_match_max_abs=2.368242268957488e-10, modal_match_max_abs=3.043289604764965e-7,
        boundary=.96875, historical_right_neighbor=.9687598662728427, near_start_and_midpoint_counts=[0, 0]), "actual independent midpoint geometry")
    require_fields(midpoint, dict(task_id="t19682", node="node003", main_record=ACCEPTANCE_PATHS["midpoint_main"],
        independent_record=ACCEPTANCE_PATHS["midpoint_independent"], main_state="ACCEPTED_SCALAR_PREDECESSOR_ONLY",
        independent_state="PASS_SCALAR_PREDECESSOR_ONLY", main="PASS", spectral_difference=2.368242268957488e-10,
        modal_difference=3.043289604764965e-7, diagnostic_partition=[219, 119, 124], upper_expected_count=None,
        independent_completeness_witness=False), "embedded accepted midpoint")
    boundary = dict(boundary=.96875, accepted_lower_max=.9686627669865958, historical_left_neighbor=.9686627669615401,
        historical_right_min=.9687598662728427, left_margin=8.723301340418654e-5, right_margin=9.866272842717905e-6,
        shared_gap=9.709928624690445e-5, observed_lower_count=119, observed_right_count=124,
        geometry_passed=True, near_start_and_midpoint_counts=[0, 0], diagnostic_count_is_completeness_evidence=False)
    bisection = dict(split=.96875, child_index=2, lower_interval=[.9625, .96875], upper_interval=INTERVAL,
        lower_first=True, shared_midpoint_observed=True, required_child_count=None,
        parent_count_is_diagnostic_only=True, upper_state="RELEASED_BY_ACCEPTED_LOWER_AND_REAL_MIDPOINT_ONLY")
    if config.get("real_boundary") != boundary or config.get("bisection") != bisection:
        raise RuntimeError("actual upper boundary or diagnostic-only bisection policy differs")
    return config


def require_unattempted():
    if any(Path(str(BASE) + "." + key + ".json").exists() for key in ("submission_intent", "receipt")):
        raise RuntimeError("upper sole actual identity already consumed")
    def matches(row):
        return row.get("signature") == SIGNATURE or COORDINATE in (row.get("cmd") or "")
    if any(matches(row) for row in records.queue_tasks()):
        raise RuntimeError("upper current task identity exists")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            if any((COORDINATE in line or SIGNATURE in line) and matches(json.loads(line)) for line in stream):
                raise RuntimeError("upper archived task identity exists")


def phase_command(run_id):
    return shlex.join(["timeout", "86400s", "env", *[key + "=" + value for key, value in ENV.items()], PYTHON,
        "-B", ROOT + "/" + SNAPSHOT + "/" + WORKER, "--manifest", ROOT + "/" + MANIFEST, "--run-id", run_id]) + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def request(session, label, source, *arguments, node=None):
    command = access.transport.python_command(source, *arguments, environment=ENV)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > (524288 if source == access.ACCOUNT_BOUND_SOURCE else 262144):
        raise RuntimeError("upper selected request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def prepare():
    config = validate_local_target(); require_unattempted()
    if Path(str(BASE) + ".preparation_intent.json").exists():
        raise RuntimeError("new upper preparation already consumed")
    run_id = RUN_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()); manifest = dict(config, run_id=run_id)
    source = (LOCAL / "scripts/revision" / WORKER).read_bytes(); ast.parse(source, feature_version=(3, 10))
    body = (json.dumps(manifest, sort_keys=True, allow_nan=False) + "\n").encode()
    members = [dict(name=WORKER, bytes=len(source)), dict(name="configs/seq18.json", bytes=len(body))]
    wire = json.dumps([dict(row, body_base64=base64.b64encode(data).decode("ascii")) for row, data in zip(members, (source, body))]).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("upper worker/manifest wire exceeds64KiB")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", run_id=run_id, members=members,
        retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), lower_task="t18549", midpoint_task="t19682", scientific_execution=False))
    save("manifest", manifest)
    accounts, decisions, resources, ready = {}, {}, {}, []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        pre = request(session, "preinstall_target", TARGET_SOURCE, ROOT, PREFIX, SNAPSHOT, "0")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("upper current-and-earlier coordinate family occupied/incomplete")
        for node in NODES:
            facts = request(session, "account_" + node, access.ACCOUNT_BOUND_SOURCE, node, "-1", node=node)
            access.passive_account_bound_summary(facts); accounts[node] = facts
        current = admission.current_records(); save("scheduler_after_account", current)
        for node in NODES:
            decision = admission.classify_node(node, [row for row in current if row["node"] == node], accounts[node])
            if decision["eligible"] and decision["exit_items"]:
                items = [{key: row[key] for key in ("id", "exit_status_path", "exit_status_token")} for row in decision["exit_items"]]
                facts = request(session, "original_exits_" + node, admission.EXIT_SOURCE, node, json.dumps(items), node=node)
                if not admission.exits_eligible(node, items, facts):
                    decision.update(eligible=False, reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node] = decision
        after = admission.current_records(); save("scheduler_after_exits", after)
        for node in admission.changed_nodes(current, after):
            decisions[node].update(eligible=False, reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save("node_account_decisions", dict(nodes=decisions, retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES), other_projects_queue_modified=False))
        if not any(row["eligible"] for row in decisions.values()):
            raise RuntimeError("no candidate has current account evidence; no installation")
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            raise RuntimeError("complete account capture expired before upper installation")
        command = access.transport.python_command(INSTALL_SOURCE, ROOT + "/" + SNAPSHOT, json.dumps([WORKER, "configs/seq18.json"]), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "upper install stdout"), access.transport.channel_text(stderr.read(65537), "upper install stderr"), stdout.channel.recv_exit_status())
        save("installation", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("upper installation incomplete; no later request or replay")
        installed = json.loads(reply.stdout)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != ("SEQ18_UPPER_TWO_NEW_MEMBERS_INSTALLED_ONLY", members, True):
            raise RuntimeError("upper first installation unconfirmed")
        for node in NODES:
            facts = request(session, "resources_" + node, NODE_SOURCE, ROOT, node, SNAPSHOT, run_id, WORKER, json.dumps(members), "1" if decisions[node]["eligible"] else "0", node=node)
            if (facts.get("node") != node or facts.get("dependencies_visible") is not True
                    or facts.get("scientific_execution") is not False or facts.get("accepted_assets_rehashed") is not False):
                raise RuntimeError("upper node visibility/resource scope differs")
            if facts.get("state") == "SEQ18_UPPER_READY_MEASURED_CORE_RESOURCES_ONLY" and decisions[node]["eligible"]:
                ready.append(node); resources[node] = facts["facts"]
            elif facts.get("state") not in ("SEQ18_UPPER_DEPENDENCIES_VISIBLE_NODE_EXCLUDED", "SEQ18_UPPER_HELD_MEASURED_CORE_RESOURCES_ONLY"):
                raise RuntimeError("upper node resource disposition differs")
        post = request(session, "postinstall_target", TARGET_SOURCE, ROOT, PREFIX, SNAPSHOT, "1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("upper postinstall family occupied/incomplete")
        final = admission.current_records(); save("scheduler_at_final", final)
        blocked = admission.changed_nodes(current, final)
        legacy = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
        ready = [node for node in ready if node not in blocked and not any(row["user"] in OWN_LEGACY_USERS
            and row["state"] in legacy and access.legacy_contains_node(row["nodes"], node) for row in post["queue"])]
        save("legacy_overlap_decisions", dict(allowed_nodes=ready, changed_nodes=sorted(blocked), retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),
            foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in OWN_LEGACY_USERS]))
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            raise RuntimeError("complete account evidence expired before upper preparation")
    if not ready:
        raise RuntimeError("no upper candidate meets account/core/memory/locks/legacy admission")
    prepared = dict(state="SEQ18_UPPER_PREPARED_NOT_SUBMITTED", run_id=run_id, prefix=PREFIX, interval=INTERVAL,
        signature=SIGNATURE, command=phase_command(run_id), allowed_nodes=ready, source_members=members,
        complete_account_nodes=list(NODES), candidate_node_accounts=decisions, resource_facts=resources,
        account_reconciled_for_allowed_nodes=True, worker_reobserves_and_holds_resources=True,
        lower_task="t18549", midpoint_task="t19682", expected_count=None, startup_order=STARTUP_ORDER,
        prepared_at_epoch=time.time(), scientific_acceptance=False)
    save("prepared", prepared); return prepared


def submission_argv(prepared):
    nodes = prepared.get("allowed_nodes", [])
    require_fields(prepared, dict(state="SEQ18_UPPER_PREPARED_NOT_SUBMITTED", signature=SIGNATURE,
        prefix=PREFIX, interval=INTERVAL, complete_account_nodes=list(NODES), account_reconciled_for_allowed_nodes=True,
        worker_reobserves_and_holds_resources=True, lower_task="t18549", midpoint_task="t19682", expected_count=None,
        startup_order=STARTUP_ORDER), "actual fresh upper preparation")
    if (re.fullmatch(RUN_PREFIX + r"\d{8}T\d{6}Z", prepared.get("run_id", "")) is None
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES or node in RETAINED_UNKNOWN_NODES for node in nodes)
            or prepared.get("command") != phase_command(prepared["run_id"])
            or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("sole upper submit must bind fresh exact command/node preparation")
    argv = [records.CLI, "submit", "--description", "V10k seq18 accepted-boundary upper bisection at0.96875", "--cmd", prepared["command"],
        "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "12", "--ram-mb", "65536",
        "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    for node in nodes:
        argv += ["--allowed-node", node]
    return argv


def submit():
    validate_local_target(); require_unattempted(); prepared = load("prepared"); argv = submission_argv(prepared)
    save("submission_intent", dict(state="SOLE_UPPER_CONSUMED_BEFORE_CLI", argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + name + ".txt") for name in ("stdout", "stderr")]
    uncertain, code = False, None
    try:
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(argv, cwd=LOCAL, env=environment, stdout=out, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True; process.kill()
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode(), stderr=bodies[1].decode(), uncertain=uncertain)
    except Exception as exc:
        save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("upper CLI launch/capture uncertain; no replay") from exc
    save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("sole upper queue outcome unconfirmed; preserve/no replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"), actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (SIGNATURE, prepared["command"], ROOT, 12, 65536, prepared["allowed_nodes"], 0):
        raise RuntimeError("actual upper queue identity/resources differ")
    receipt = dict(prepared, state="SEQ18_UPPER_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=ids[0], cpu_cores=12,
        ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False)
    save("receipt", receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_UPPER_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
