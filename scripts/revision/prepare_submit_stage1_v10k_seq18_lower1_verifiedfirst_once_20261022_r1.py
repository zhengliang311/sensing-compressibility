"""Prepare one authorized verify-first successor of the pre-science rejected lower child."""
import argparse
import ast
import base64
import csv
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
ROOT = access.ROOT
NAME = "stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1"
BASE = LOCAL / "logs/stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1.dispatch"
CONFIG = LOCAL / ("configs/" + NAME + ".json")
SNAPSHOT = "code_snapshots/" + NAME
WORKER = NAME + ".py"
MANIFEST = SNAPSHOT + "/configs/seq18.json"
PREFIX, COORDINATE = "all4_w10_09625000_09687500_recert_r2", "09625000_09687500"
SIGNATURE = "sensing-compressibility/v10k-seq18-lower1-verifiedfirst-20261022-r1"
RUN_PREFIX = "seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_"
NODES = tuple(f"node{i:03d}" for i in range(1, 7))
EXCLUDED_NODE = "node001"
RETAINED_UNKNOWN_NODES=("node001","node004","node005")
OWN_LEGACY_USERS=("zhengliang01","zndx")
PYTHON = "/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python"
ENV = dict(PYTHONDONTWRITEBYTECODE="1", OMP_NUM_THREADS="12", OPENBLAS_NUM_THREADS="12", MKL_NUM_THREADS="12",
    CUDA_VISIBLE_DEVICES="-1", PETSC_DIR="/cm/shared/apps/petsc-3.14.0", PETSC_ARCH="test",
    SLEPC_DIR="/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2",
    PYTHONPATH="/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current",
    LD_LIBRARY_PATH="/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib")

TARGET_SOURCE = r'''
import json,os,pathlib,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix=sys.argv[2];snapshot=sys.argv[3];installed=sys.argv[4]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('seq18 target host/account differs')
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
for path in (root/'code_snapshots').glob('*'+coordinate+'*'):existing.append(str(path.relative_to(root)))
if (root/snapshot).exists() and not installed:existing.append(snapshot)
old_run=root/'.scheduleurm_runs/stage1_v10k/seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z'
if old_run.exists():existing.append(str(old_run.relative_to(root)))
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
parent=root/'.scheduleurm_runs/stage1_v10k/seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z/exit.json'
with parent.open('rb') as stream:body=stream.read(65537)
if not 0<len(body)<=65536:raise RuntimeError('seq18 failed-parent exit not small')
item=json.loads(body)
expected=dict(run_id='seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z',scheduler_task_id='t13492',
 prefix='all4_w10_09625000_09750000_recert_r2',interval=[0.9625,0.975],node='node004',
 status='solver_failed',exit_code=1,solver_returncode=1,tol=1e-9,residual_gate=1e-7)
if any(item.get(key)!=value for key,value in expected.items()):raise RuntimeError('seq18 original failed parent not matched terminal')
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,captured_at_epoch=time.time(),queue=rows,
 existing=sorted(set(existing)),coordinate_family_complete=True,scientific_execution=False),sort_keys=True))
'''

PREDECESSOR_SOURCE = r'''
import json,math,os,pathlib,socket
node='node002'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('original pre-science predecessor node/account differs')
path=pathlib.Path('/tmp/scheduleurm_exit_t18098_6eeab7ad57f4488a41bf7405.status')
with path.open('rb') as stream:body=stream.read(4097)
if not 0<len(body)<=4096:raise RuntimeError('old original exit absent/oversized')
text=body.decode();fields=text.strip().split(chr(9))
if len(fields)!=3 or fields[2]!='1792578017968083500:45308:52228' or int(fields[0])!=1 or not math.isfinite(float(fields[1])):raise RuntimeError('old original pre-science exit/token differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
old=root/'.scheduleurm_runs/stage1_v10k/seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z'
if old.exists():raise RuntimeError('old rejected attempt unexpectedly created a scientific run; new opportunity held')
print(json.dumps(dict(state='ORIGINAL_T18098_PRE_SCIENCE_EXIT_RECONCILED_ONLY',task_id='t18098',node=node,
    uid=1004,gid=1008,original_exit=text,original_exit_code=1,original_exit_token_matches=True,
    old_scientific_run_directory_absent=True,scientific_execution=False,source_or_scientific_output_read=False),sort_keys=True))
'''


EXIT_SOURCE = r'''
import json,math,os,pathlib,socket,sys,time
node=sys.argv[1];items=json.loads(sys.argv[2]);observed=[];complete=True
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq18 node account differs')
for item in items:
    row=dict(task_id=item['id'],terminal=False);path=pathlib.Path(item['exit_status_path'])
    if not path.is_file():row['reason']='original_exit_absent';observed.append(row);complete=False;break
    with path.open('rb') as stream:body=stream.read(4097)
    if not 0<len(body)<=4096:row['reason']='original_exit_missing_or_oversized';observed.append(row);complete=False;break
    text=body.decode();fields=text.strip().split('\t');row['original_exit']=text
    if len(fields)!=3 or fields[2]!=item['exit_status_token']:
        row['reason']='original_exit_token_unknown_or_different';observed.append(row);complete=False;break
    code=int(fields[0]);finished=float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('original exit time malformed')
    row.update(terminal=True,original_exit_code=code,original_exit_token_matches=True);observed.append(row)
report=dict(node=node,uid=1004,gid=1008,observed=observed,complete=complete,captured_at_epoch=time.time(),
 state='NODE_ORIGINAL_EXITS_TERMINAL' if complete else 'NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED',
 queue_modified=False,scientific_execution=False,log_or_scientific_output_read=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>262144:raise RuntimeError('node exit metadata exceeds256KiB')
print(encoded)
'''

INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);wire=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('seq18 install identity differs')
if len(wire)>65536 or snapshot.exists():raise RuntimeError('new seq18 source wire oversized or snapshot occupied')
members=json.loads(wire)
if [r['name'] for r in members]!=['stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1.py','configs/seq18.json']:raise RuntimeError('fixed seq18 members differ')
snapshot.mkdir();(snapshot/'configs').mkdir();installed=[]
for item in members:
    body=base64.b64decode(item['body_base64'],validate=True)
    if len(body)!=item['bytes']:raise RuntimeError('new seq18 source length differs')
    path=snapshot/item['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new seq18 first source copy differs')
    installed.append(dict(name=item['name'],bytes=len(body)))
report=dict(state='SEQ18_TWO_NEW_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,run_id=sys.argv[2:5];members=json.loads(sys.argv[5]);eligible=sys.argv[6]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq18 compute identity differs')
if not (root/snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('seq18 source-ready metadata absent')
for item in members:
    path=root/snapshot/item['name']
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=item['bytes']:raise RuntimeError('new seq18 source not visible')
spec=importlib.util.spec_from_file_location('fixed_seq18_science',root/snapshot/'stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1.py')
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.MANIFEST_REL).read_text())
if w.validate_work_order(manifest)!=run_id:raise RuntimeError('new seq18 work order/run differs')
solver=w.imported_source_paths();files=[solver,root/w.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',w.v3.PYTHON_BIN]
files += [root/path for path in w.v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('original seq18 numerical/input dependencies not visible')
if (root/w.v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('original V10k cache size differs')
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or w.v3.np.__version__!='2.1.3':raise RuntimeError('original seq18 runtime differs')
report=dict(state='SEQ18_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',node=node,scientific_execution=False,
 accepted_assets_rehashed=False,capacity_reserved=False,dependencies_visible=True)
if eligible:
    try:report.update(state='SEQ18_READY_MEASURED_CORE_RESOURCES_ONLY',facts=w.prepare_cpu_selection(root,node,run_id))
    except w.v3.DirectRunError as exc:report.update(state='SEQ18_HELD_MEASURED_CORE_RESOURCES_ONLY',reason=str(exc))
print(json.dumps(report,sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def load(label):
    return json.loads(Path(str(BASE) + "." + label + ".json").read_text(encoding="utf-8"))


def validate_local_target():
    config=json.loads(CONFIG.read_text(encoding="utf-8"))
    original=json.loads((LOCAL/"configs/stage1_v10k_seq18_scheduleurm_20261020_r5.json").read_text(encoding="utf-8"))
    fixed=json.loads((LOCAL/config["frozen_task_record"]).read_text(encoding="utf-8"))
    parent=next(row for row in fixed["tasks"] if row["sequence"]==18)
    expected=dict(sequence=18,prefix=PREFIX,interval=[.9625,.96875],
        parent_prefix="all4_w10_09625000_09750000_recert_r2",child_index=1,
        execution_role="failed_child_bisection_lower",dependency_sequence=17,
        dependency_prefix="all4_w10_09500000_09625000_recert_r2",requested_node=None,
        logical_cpu_list=None,scheduler_task_id=None,allowed_nodes=list(NODES),code_snapshot=SNAPSHOT)
    if (config.get("schema")!=NAME or config.get("execution_protocol")!="scheduleurm_seq18_failed_child_lower1_verifiedfirst_20261022_r1"
            or any(config.get(key)!=value for key,value in expected.items()) or "run_id" in config
            or parent["prefix"]!="all4_w10_09625000_09750000_recert_r2" or parent["interval"]!=[.9625,.975]):
        raise RuntimeError("new lower-child work order or original parent differs")
    unchanged=("original_files","scientific_dependencies","admission","allocated_logical_cpus","scientific_physical_cores",
        "memory_gib","minimum_live_available_memory_gib","load_is_independent_veto","walltime_seconds",
        "watchdog_seconds","heartbeat_seconds","tol","residual_gate","cpu_resource_policy","max_parallel_jobs",
        "max_jobs_per_node","dependency_acceptance_record","preceding_replacement_acceptance","real_boundary")
    if any(config.get(key)!=original.get(key) for key in unchanged):
        raise RuntimeError("accepted dependency or unchanged numerical/resource definitions differ")
    failure=json.loads((LOCAL/config["failure_observation_record"]).read_text(encoding="utf-8"))["disposition"]
    proof=config.get("failed_parent",{})
    expected_proof=dict(task_id="t13492",node="node004",
        run_id="seq18_09625000_09750000_r2_scheduleurm_20261020T145819Z",
        prefix="all4_w10_09625000_09750000_recert_r2",interval=[.9625,.975],
        solver_returncode=1,original_exit_code=1,status="quality_gate_failed",
        max_relative_residual=1.2468685920143873e-7,tol=1e-9,residual_gate=1e-7,
        scientific_acceptance=False,diagnostic_n_eigenpairs=243,original_submission_consumed=True)
    bisection=dict(split=.96875,child_index=1,lower_interval=[.9625,.96875],upper_interval=[.96875,.975],
        lower_first=True,upper_state="HOLD_UNTIL_LOWER_ACCEPTED_AND_REAL_BOUNDARY_REVIEWED",
        shared_midpoint_observed=False,required_child_count=None,parent_count_is_diagnostic_only=True)
    if (proof!=expected_proof or config.get("bisection")!=bisection
            or failure.get("task_id")!="t13492" or failure.get("original_scheduler_exit_and_worker_solver_exit")!="MATCHED_ONE"
            or failure.get("maximum_relative_residual")!=proof["max_relative_residual"]
            or failure.get("scientific_acceptance") is not False):
        raise RuntimeError("observed failed-parent trigger or lower-first/upper-held bisection differs")
    prior=json.loads((LOCAL/config["prescience_predecessor"]["qualification_record"]).read_text(encoding="utf-8"))
    expected_predecessor=json.loads("{\"task_id\":\"t18098\",\"node\":\"node002\",\"run_id\":\"seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z\",\"prefix\":\"all4_w10_09625000_09687500_recert_r2\",\"interval\":[0.9625,0.96875],\"original_exit_code\":1,\"exit_status_path\":\"/tmp/scheduleurm_exit_t18098_6eeab7ad57f4488a41bf7405.status\",\"exit_status_token\":\"1792578017968083500:45308:52228\",\"scientific_solver_started\":false,\"worker_receipt\":null,\"worker_exit\":null,\"heartbeat_count\":0,\"solver_stdout_present\":false,\"solver_stderr_present\":false,\"failure_kind\":\"PRE_SCIENCE_SELECTED_CPU_RESOURCE_RECHECK\",\"selected_cpu44_busy\":1,\"unchanged_max_busy_limit\":0.9,\"old_actual_identity_consumed\":true,\"qualification_record\":\"logs/stage1_seq18_lower1_t18098_prescience_resource_failure_qualification_20261021_r1.json\"}")
    if (config.get("prescience_predecessor")!=expected_predecessor
            or config.get("startup_order")!=["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]
            or prior.get("state")!="PASS_ACTUAL_PRE_SCIENCE_RESOURCE_ADMISSION_FAILURE_QUALIFICATION_ONLY"
            or prior.get("task_id")!="t18098" or prior.get("scientific_solver_started") is not False
            or prior.get("original_scheduler_exit",{}).get("token")!="1792578017968083500:45308:52228"
            or prior.get("actual_facts",{}).get("heartbeat_count")!=0):
        raise RuntimeError("actual pre-science predecessor proof or authorized startup-order correction differs")
    return config


def known_pre_science_predecessor(row,receipt):
    expected=dict(id="t18098",node="node002",status="failed",
        signature="sensing-compressibility/v10k-seq18-lower1-20261021-r1",cmd=receipt["command"],
        exit_status_path="/tmp/scheduleurm_exit_t18098_6eeab7ad57f4488a41bf7405.status",
        exit_status_token="1792578017968083500:45308:52228")
    return all(row.get(key)==value for key,value in expected.items())


def require_unattempted():
    if any(Path(str(BASE) + "." + name + ".json").exists() for name in ("submission_intent", "receipt")):
        raise RuntimeError("sole seq18 actual opportunity already consumed; no replay")
    def matching(row):
        return row.get("signature") == SIGNATURE or COORDINATE in (row.get("cmd") or "")
    predecessor=json.loads((LOCAL/"logs/stage1_v10k_seq18_lower1_scheduleurm_20261021_r1.dispatch.receipt.json").read_text(encoding="utf-8"))
    if (predecessor.get("task_id"),predecessor.get("run_id"),predecessor.get("prefix"),predecessor.get("interval"))!=(
            "t18098","seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z",PREFIX,[.9625,.96875]):
        raise RuntimeError("linked consumed pre-science actual receipt differs")
    if any(matching(row) and not known_pre_science_predecessor(row,predecessor) for row in records.queue_tasks()):
        raise RuntimeError("seq18 already has a current queue identity")
    archive = records.STATE / "queue_archive.jsonl"
    if archive.exists():
        with archive.open(encoding="utf-8") as stream:
            for line in stream:
                if COORDINATE in line or SIGNATURE in line:
                    row=json.loads(line)
                    if matching(row) and not known_pre_science_predecessor(row,predecessor):
                        raise RuntimeError("seq18 already has an archived queue identity")


def phase_command(run_id):
    return shlex.join(["timeout", "86400s", "env", *[key + "=" + value for key, value in ENV.items()],
        PYTHON, "-B", ROOT + "/" + SNAPSHOT + "/" + WORKER, "--manifest", ROOT + "/" + MANIFEST,
        "--run-id", run_id]) + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def current_records():
    keys = ("id", "node", "status", "cpu_cores", "remote_pids", "process_group", "started_at", "launching_started_at", "exit_status_path", "exit_status_token")
    return [{key: row.get(key) for key in keys} for row in records.queue_tasks()
        if row.get("node") in NODES and row.get("status") in ("running", "launching", "running?")]


def actual_roots(row, facts):
    known = set(row.get("remote_pids") or []) | ({row["process_group"]} if row.get("process_group") else set())
    while True:
        expanded = known | {p["pid"] for p in facts["processes"] if p["ppid"] in known
            or (row.get("process_group") and p["pgid"] == row["process_group"])}
        if expanded == known:
            break
        known = expanded
    return sorted(known.intersection(p["pid"] for p in facts["processes"]))


def classify_node(node, rows, facts):
    if node in RETAINED_UNKNOWN_NODES:
        return dict(eligible=False, reason="RETAINED_UNKNOWN_NODE_EXCLUDED_NOT_RESOLVED", exit_items=[], live=[])
    needed, live = [], []
    for row in rows:
        pids = actual_roots(row, facts)
        if pids:
            started = row.get("started_at") or row.get("launching_started_at")
            if not isinstance(started, (int, float)) or started > facts["captured_at_epoch"]:
                return dict(eligible=False, reason="NODE_ALLOCATION_NEWER_THAN_KERNEL_CAPTURE", exit_items=[], live=live)
            live.append(dict(task_id=row["id"], actual_live_pids=pids))
        elif not row.get("exit_status_path") or not row.get("exit_status_token"):
            return dict(eligible=False, reason="NODE_UNKNOWN_LAUNCH_WITHOUT_ORIGINAL_EXIT_BINDING", exit_items=[], live=live)
        else:
            needed.append(row)
    return dict(eligible=True, exit_items=needed, live=live)


def exits_eligible(node, items, facts):
    observed = facts.get("observed", [])
    if ((facts.get("node"), facts.get("uid"), facts.get("gid")) != (node, 1004, 1008)
            or facts.get("queue_modified") is not False or facts.get("scientific_execution") is not False
            or facts.get("log_or_scientific_output_read") is not False or not 0 < len(observed) <= len(items)):
        raise RuntimeError("node exit metadata capture identity or scope differs")
    for index, record in enumerate(observed):
        if record.get("task_id") != items[index]["id"]:
            raise RuntimeError("original node exit task order differs")
        if record.get("terminal") is True:
            fields = record.get("original_exit", "").strip().split("\t")
            if (len(fields) != 3 or fields[2] != items[index]["exit_status_token"]
                    or int(fields[0]) != record.get("original_exit_code") or record.get("original_exit_token_matches") is not True):
                raise RuntimeError("original node exit identity differs")
        elif (index != len(observed) - 1 or facts.get("complete") is not False
                or record.get("reason") not in ("original_exit_absent", "original_exit_missing_or_oversized", "original_exit_token_unknown_or_different")):
            raise RuntimeError("unknown node exit disposition malformed")
    if facts.get("complete") is False and facts.get("state") == "NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED":
        return False
    if facts.get("complete") is not True or facts.get("state") != "NODE_ORIGINAL_EXITS_TERMINAL" or len(observed) != len(items):
        raise RuntimeError("complete original node exit capture differs")
    return True


def changed_nodes(before, after):
    known = {row["id"]: row for row in before}
    return {row["node"] for row in after if row["id"] not in known or any(
        row.get(key) != known[row["id"]].get(key) for key in ("node", "remote_pids", "process_group", "exit_status_token"))}


def request(session, label, source, *arguments, node=None):
    command = access.transport.python_command(source, *arguments, environment=ENV)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    limit = 524288 if source == access.ACCOUNT_BOUND_SOURCE else 262144
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > limit:
        raise RuntimeError("seq18 selected request incomplete; no later request or replay")
    return json.loads(reply.stdout)


def prepare():
    config = validate_local_target(); require_unattempted()
    if Path(str(BASE)+".preparation_intent.json").exists():
        raise RuntimeError("new lower-child preparation already consumed; no replay")
    run_id = RUN_PREFIX + time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    manifest = dict(config, run_id=run_id)
    source = (LOCAL / "scripts/revision" / WORKER).read_bytes(); ast.parse(source, feature_version=(3, 10))
    body = (json.dumps(manifest, sort_keys=True, allow_nan=False) + "\n").encode()
    members = [dict(name=WORKER, bytes=len(source)), dict(name="configs/seq18.json", bytes=len(body))]
    wire = json.dumps([dict(item, body_base64=base64.b64encode(data).decode("ascii"))
        for item, data in zip(members, (source, body))]).encode("ascii")
    if len(wire) > 65536:
        raise RuntimeError("seq18 source/manifest wire exceeds64KiB")
    save("preparation_intent", dict(state="CONSUMED_BEFORE_SESSION", run_id=run_id, members=members,
        fixed_excluded_node=EXCLUDED_NODE,retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),
        predecessor_task="t18098",actual_entry_is_new=True, scientific_execution=False))
    save("manifest", manifest)
    accounts, decisions, resource_facts, ready = {}, {}, {}, []
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        pre = request(session, "preinstall_target", TARGET_SOURCE, ROOT, PREFIX, SNAPSHOT, "0")
        if pre.get("existing") or pre.get("coordinate_family_complete") is not True:
            raise RuntimeError("seq18 current-and-earlier target family occupied or incomplete")
        predecessor=request(session,"pre_science_predecessor",PREDECESSOR_SOURCE,node="node002")
        if (predecessor.get("state"),predecessor.get("task_id"),predecessor.get("node"),
                predecessor.get("original_exit_code"),predecessor.get("original_exit_token_matches"),
                predecessor.get("old_scientific_run_directory_absent"),predecessor.get("scientific_execution"))!=(
                "ORIGINAL_T18098_PRE_SCIENCE_EXIT_RECONCILED_ONLY","t18098","node002",1,True,True,False):
            raise RuntimeError("old pre-science attempt is not reconciled to its original terminal absence")
        for node in NODES:
            facts = request(session, "account_" + node, access.ACCOUNT_BOUND_SOURCE, node, "-1", node=node)
            access.passive_account_bound_summary(facts); accounts[node] = facts
        current = current_records(); save("scheduler_after_account", current)
        for node in NODES:
            decision = classify_node(node, [row for row in current if row["node"] == node], accounts[node])
            if decision["eligible"] and decision["exit_items"]:
                items = [{key: row[key] for key in ("id", "exit_status_path", "exit_status_token")} for row in decision["exit_items"]]
                facts = request(session, "original_exits_" + node, EXIT_SOURCE, node, json.dumps(items), node=node)
                if not exits_eligible(node, items, facts):
                    decision.update(eligible=False, reason="NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED")
            decisions[node] = decision
        after = current_records(); save("scheduler_after_exits", after)
        for node in changed_nodes(current, after):
            decisions[node].update(eligible=False, reason="NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT")
        save("node_account_decisions", dict(nodes=decisions, node001_terminal_resolution_claimed=False,
            node007_observed_or_resource_released=False, other_projects_queue_modified=False))
        if not any(row["eligible"] for row in decisions.values()):
            raise RuntimeError("no candidate node has complete actual-live/original-exit account evidence; no installation")
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            raise RuntimeError("six-node account capture expired before new source installation")
        command = access.transport.python_command(INSTALL_SOURCE, ROOT + "/" + SNAPSHOT, environment={"PYTHONDONTWRITEBYTECODE": "1"})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), "seq18 install stdout"),
            access.transport.channel_text(stderr.read(65537), "seq18 install stderr"), stdout.channel.recv_exit_status())
        save("installation", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("seq18 selected installation incomplete; no later request or replay")
        installed = json.loads(reply.stdout)
        if (installed.get("state"), installed.get("members"), installed.get("first_copy_bytes_compared")) != (
                "SEQ18_TWO_NEW_MEMBERS_INSTALLED_ONLY", members, True):
            raise RuntimeError("seq18 first installation unconfirmed")
        for node in NODES:
            facts = request(session, "resources_" + node, NODE_SOURCE, ROOT, node, SNAPSHOT, run_id,
                json.dumps(members), "1" if decisions[node]["eligible"] else "0", node=node)
            if (facts.get("node") != node or facts.get("dependencies_visible") is not True
                    or facts.get("scientific_execution") is not False or facts.get("accepted_assets_rehashed") is not False):
                raise RuntimeError("seq18 node visibility/resource response scope differs")
            if facts.get("state") == "SEQ18_READY_MEASURED_CORE_RESOURCES_ONLY" and decisions[node]["eligible"]:
                ready.append(node); resource_facts[node] = facts["facts"]
            elif facts.get("state") not in ("SEQ18_DEPENDENCIES_VISIBLE_NODE_EXCLUDED", "SEQ18_HELD_MEASURED_CORE_RESOURCES_ONLY"):
                raise RuntimeError("seq18 node resource disposition differs")
        post = request(session, "postinstall_target", TARGET_SOURCE, ROOT, PREFIX, SNAPSHOT, "1")
        if post.get("existing") or post.get("coordinate_family_complete") is not True:
            raise RuntimeError("seq18 postinstall current-and-earlier target family occupied/incomplete")
        final = current_records(); save("scheduler_at_final",final)
        blocked = changed_nodes(current, final)
        legacy = {"RUNNING", "COMPLETING", "CONFIGURING", "RESIZING", "SUSPENDED"}
        ready = [node for node in ready if node not in blocked and not any(
            row["user"] in OWN_LEGACY_USERS and row["state"] in legacy and access.legacy_contains_node(row["nodes"], node) for row in post["queue"])]
        save("legacy_overlap_decisions",dict(allowed_nodes=ready,changed_nodes=sorted(blocked),
            retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),foreign_active_rows_not_whole_node_veto=[row for row in post["queue"] if row["user"] not in OWN_LEGACY_USERS]))
        if any(not 0 <= time.time() - row["captured_at_epoch"] <= 120 for row in accounts.values()):
            raise RuntimeError("six-node complete account evidence expired before preparation")
    if not ready or EXCLUDED_NODE in ready:
        raise RuntimeError("no seq18 candidate meets current account/core/memory/locks/legacy admission")
    prepared = dict(state="SEQ18_PREPARED_NOT_SUBMITTED", run_id=run_id, prefix=PREFIX, interval=[.9625, .96875],
        signature=SIGNATURE, command=phase_command(run_id), allowed_nodes=ready, source_members=members,
        complete_account_nodes=list(NODES), candidate_node_accounts=decisions, resource_facts=resource_facts,
        account_reconciled_for_allowed_nodes=True, excluded_node001_not_resolved=True,
        worker_reobserves_and_holds_resources=True, failed_parent_task="t13492", upper_child_held=True,
        pre_science_predecessor_task="t18098",startup_order=config["startup_order"],
        prepared_at_epoch=time.time(), scientific_acceptance=False)
    save("prepared", prepared)
    return prepared


def submission_argv(prepared):
    nodes = prepared.get("allowed_nodes", [])
    if (prepared.get("state") != "SEQ18_PREPARED_NOT_SUBMITTED" or prepared.get("signature") != SIGNATURE
            or prepared.get("prefix") != PREFIX or prepared.get("interval") != [.9625, .96875]
            or re.fullmatch(RUN_PREFIX + r"\d{8}T\d{6}Z", prepared.get("run_id", "")) is None
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES or node in RETAINED_UNKNOWN_NODES for node in nodes)
            or prepared.get("command") != phase_command(prepared["run_id"])
            or prepared.get("complete_account_nodes") != list(NODES)
            or prepared.get("account_reconciled_for_allowed_nodes") is not True
            or prepared.get("pre_science_predecessor_task")!="t18098"
            or prepared.get("startup_order")!=["verify_dependency_hashes","observe_cpu_placement","acquire_locks","fresh_target_admission","setaffinity","run_science"]
            or prepared.get("failed_parent_task")!="t13492" or prepared.get("upper_child_held") is not True
            or prepared.get("worker_reobserves_and_holds_resources") is not True
            or not 0 <= time.time() - prepared.get("prepared_at_epoch", 0) <= 120):
        raise RuntimeError("sole seq18 submit must bind its actual fresh prepared target and usable nodes")
    argv = [records.CLI, "submit", "--description", "V10k seq18 failed-child lower bisection at0.96875", "--cmd", prepared["command"],
        "--cwd", ROOT, "--signature", SIGNATURE, "--project", "sensing-compressibility", "--cpu", "12", "--ram-mb", "65536",
        "--vram", "0", "--max-auto-retry", "0", "--protect-from-auto-eviction", "--allow-no-ckpt", "--skip-launch-staging", "--env-spec", "none"]
    for node in nodes:
        argv += ["--allowed-node", node]
    return argv


def submit():
    validate_local_target(); require_unattempted(); prepared = load("prepared"); argv = submission_argv(prepared)
    save("submission_intent", dict(state="SOLE_SEQ18_CONSUMED_BEFORE_CLI", argv=argv, prepared=prepared, result_sync=False))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / "nodes.json"), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS="0")
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    paths = [Path(str(BASE) + ".submission_" + name + ".txt") for name in ("stdout", "stderr")]
    uncertain, code = False, None
    try:
        with paths[0].open("x", encoding="utf-8") as out, paths[1].open("x", encoding="utf-8") as err:
            process = subprocess.Popen(argv, cwd=LOCAL, env=environment, stdout=out, stderr=err,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
            try:
                code = process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain = True
                try:
                    process.kill()
                except OSError:
                    pass
                try:
                    code = process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
        bodies = []
        for path in paths:
            with path.open("rb") as stream:
                bodies.append(stream.read(65537))
        result = dict(returncode=code, stdout=bodies[0].decode("utf-8"), stderr=bodies[1].decode("utf-8"), uncertain=uncertain)
    except Exception as exc:
        save("submission_result", dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
        raise RuntimeError("seq18 CLI launch/capture uncertain; no replay") from exc
    save("submission_result", result)
    ids = re.findall(r"submitted (t\d+)", result["stdout"], re.IGNORECASE)
    if uncertain or code or result["stderr"] or any(len(body) > 65536 for body in bodies) or len(ids) != 1:
        raise RuntimeError("seq18 sole queue outcome unconfirmed; preserve and do not replay")
    actual = records.exact_queue_records(ids)[ids[0]]
    if (actual.get("signature"), actual.get("cmd"), actual.get("cwd"), actual.get("cpu_cores"), actual.get("ram_mb"),
            actual.get("allowed_nodes"), actual.get("max_auto_retry")) != (SIGNATURE, prepared["command"], ROOT, 12, 65536, prepared["allowed_nodes"], 0):
        raise RuntimeError("seq18 actual queue identity/resources differ; preserve and stop")
    receipt = dict(prepared, state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=ids[0],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False)
    save("receipt", receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("phase", choices=("prepare", "submit"))
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = prepare() if args.phase == "prepare" else submit(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ18_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY", error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + "_disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
