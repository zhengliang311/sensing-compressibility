"""One new upper saved-runtime snapshot; no live/proc/source audit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_upper1_verifiedfirst_once_20261025_r1 as dispatch

LOCAL = dispatch.LOCAL
BASE = LOCAL / "logs/stage1_seq18_upper1_t19717_first_runtime_20261025_r1"
RECEIPT = Path(str(dispatch.BASE) + ".receipt.json")
MANIFEST = Path(str(dispatch.BASE) + ".manifest.json")
TASK = "t19717"
RUN = "seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z"
PREFIX, INTERVAL = dispatch.PREFIX, [.96875, .975]

SOURCE = r'''
import json,math,os,pathlib,socket,sys,time
node,exit_path,token,log_path=sys.argv[1:5];expected=json.loads(sys.argv[5])
task='t19717';run_id='seq18_upper1_verifiedfirst_09687500_09750000_r2_scheduleurm_20261025T073814Z'
prefix='all4_w10_09687500_09750000_recert_r2'
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
def bounded(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('new upper small metadata absent/oversized: '+path.name)
    return body
def metadata(name):
    try:value=json.loads(bounded(run/name,65536))
    except FileNotFoundError:return None
    if not isinstance(value,dict) or any(value.get(k)!=v for k,v in expected.items()):raise RuntimeError('new upper exact worker metadata differs: '+name)
    return value
def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))
def original_exit():
    try:body=bounded(pathlib.Path(exit_path),4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split(chr(9))
    if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new upper original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('new upper original exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)
report=dict(state='SEQ18_UPPER1_FIRST_RUNTIME_CAPTURE_INCOMPLETE',capture_complete=False,phase='first_runtime',
    task_id=task,node=node,run_id=run_id,sequence=18,child_index=2,prefix=prefix,interval=[.96875,.975],
    uid=os.getuid(),gid=os.getgid(),source_audit=False,arrays_read=False,new_hashes=False,
    saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new upper exact node/account differs')
    report['receipt']=metadata('receipt.json');report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'));report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path(log_path)),('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:raise RuntimeError('new upper worker/scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='SEQ18_UPPER1_NEW_TERMINAL_CANDIDATE_NOT_CHILD_ACCEPTANCE'
    elif report['receipt'] is None:
        report['state']='SEQ18_UPPER1_SCHEDULER_LOG_ONLY_WORKER_RECEIPT_NOT_YET_OBSERVED'
    else:report['state']='SEQ18_UPPER1_SAVED_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='SEQ18_UPPER1_FIRST_RUNTIME_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def candidate(receipt, task):
    expected = dict(state="SEQ18_UPPER_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=TASK, run_id=RUN,
        prefix=PREFIX, interval=INTERVAL, signature=dispatch.SIGNATURE, allowed_nodes=["node002", "node003"],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False,
        lower_task="t18549", midpoint_task="t19682", expected_count=None, startup_order=dispatch.STARTUP_ORDER)
    if any(receipt.get(k) != v for k, v in expected.items()) or receipt.get("command") != dispatch.phase_command(RUN):
        raise RuntimeError("sole actual upper receipt/command differs")
    common = dict(id=TASK, signature=dispatch.SIGNATURE, cmd=receipt["command"], cwd=dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, max_auto_retry=0)
    if any(task.get(k) != v for k, v in common.items()):
        raise RuntimeError("sole actual upper cached identity/resources differ")
    if task.get("status") in ("done", "failed"):
        return "TERMINAL_NO_INITIAL_SESSION"
    if task.get("status") != "running":
        return "NOT_RUNNING_NO_SESSION"
    if task.get("node") not in receipt["allowed_nodes"] or any(not isinstance(task.get(k), str) or not task[k]
            for k in ("exit_status_path", "exit_status_token", "log_path")):
        raise RuntimeError("actual running upper node/original exit/token/log binding missing")
    return "RUNNING_CANDIDATE"


def expected_metadata(node, manifest):
    if manifest.get("run_id") != RUN or manifest.get("prefix") != PREFIX or manifest.get("interval") != INTERVAL:
        raise RuntimeError("original installed upper manifest target differs")
    return dict(scheduler_task_id=TASK, run_id=RUN, node=node, sequence=18, child_index=2,
        prefix=PREFIX, interval=INTERVAL, parent_prefix="all4_w10_09625000_09750000_recert_r2",
        execution_protocol="scheduleurm_seq18_failed_child_upper1_verifiedfirst_20261025_r1",
        dependency_role="new_failed_child_bisection_upper_after_accepted_lower_and_real_midpoint",
        manifest=dispatch.MANIFEST, heartbeat_seconds=300, watchdog_seconds=82800, tol=1e-9, residual_gate=1e-7,
        virtual_address_limit_bytes=68719476736, resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",
        preceding_comparison_task="t19682", accepted_dependencies=manifest["accepted_dependencies"],
        dependency_binding=manifest["accepted_dependencies"], real_boundary=manifest["real_boundary"],
        startup_order=dispatch.STARTUP_ORDER)


def saved_runtime_summary(value):
    """Only inspect the already saved original heartbeat, never current/proc."""
    if value.get("state") == "SEQ18_UPPER1_NEW_TERMINAL_CANDIDATE_NOT_CHILD_ACCEPTANCE":
        return dict(state="TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE", scientific_acceptance=False)
    receipt, heartbeat = value.get("receipt"), value.get("latest_heartbeat")
    if receipt is None or heartbeat is None:
        return dict(state="SAVED_WORKER_CHAIN_NOT_YET_OBSERVED", scientific_acceptance=False)
    logical, selected = receipt.get("allocated_logical_cpus", []), receipt.get("scientific_physical_cpus", [])
    if (len(set(logical)) != 24 or len(set(selected)) != 12 or not set(selected).issubset(logical)
            or heartbeat.get("allocated_logical_cpus") != logical or heartbeat.get("scientific_physical_cpus") != selected
            or receipt.get("virtual_address_limit_bytes") != 68719476736):
        raise RuntimeError("saved original upper CPU/AS metadata differs")
    chain = heartbeat["compute_chain"]; wrapper, solver = chain["time_wrapper"], chain["python_solver"]
    if (wrapper["affinity"] != selected or solver["affinity"] != selected or solver["ppid"] != wrapper["pid"]
            or (wrapper["pgid"], wrapper["sid"]) != (solver["pgid"], solver["sid"])
            or {row["pid"] for row in chain["group_members"]} != {wrapper["pid"], solver["pid"]}):
        raise RuntimeError("saved original upper wrapper/solver lineage or affinity differs")
    lock_sets = []
    for name in ("time_wrapper_lock_fds", "python_solver_lock_fds"):
        locks = chain[name]
        if len(locks) != 13 or any((row["device"], row["inode"]) != (row["path_device"], row["path_inode"]) for row in locks):
            raise RuntimeError("saved original upper13-lock identity differs")
        identities = {(row["path"], row["device"], row["inode"]) for row in locks}
        if len(identities) != 13:
            raise RuntimeError("saved original upper13-lock identities not unique")
        lock_sets.append(identities)
    if lock_sets[0] != lock_sets[1]:
        raise RuntimeError("saved wrapper/solver inherited locks differ")
    return dict(state="PASS_SAVED_FIRST_RUNTIME_METADATA_ONLY", allocated_logical_cpu_count=24,
        scientific_cpu_count=12, recorded_virtual_address_limit_bytes=68719476736,
        saved_wrapper_solver_lock_count=13, saved_affinity_and_parent_chain_agree=True,
        live_cpu_fd_chain_observed=False, scientific_acceptance=False)


def observe():
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    state = candidate(receipt, task)
    if state != "RUNNING_CANDIDATE":
        return dict(state="T19717_CACHED_" + state, task_id=TASK, original_cached_status=task.get("status"), remote_requests=0, scientific_acceptance=False)
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")); wanted = expected_metadata(task["node"], manifest)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_NEW_FIRST_RUNTIME_REQUEST", task_id=TASK, node=task["node"], run_id=RUN,
        original_scheduler_status=task["status"], saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False,
        scope="EXACT_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, task["node"], task["exit_status_path"],
            task["exit_status_token"], task["log_path"], json.dumps(wanted), environment={"PYTHONDONTWRITEBYTECODE": "1"})
        reply = session.node(task["node"], command, timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("new upper first-runtime request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout)
    expected = dict(task_id=TASK, node=task["node"], run_id=RUN, prefix=PREFIX, interval=INTERVAL, sequence=18,
        child_index=2, uid=1004, gid=1008, phase="first_runtime", capture_complete=True, source_audit=False,
        arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(k) != v for k, v in expected.items()):
        raise RuntimeError("new upper first-runtime exact identity/completeness differs")
    value["saved_runtime_qualification"] = saved_runtime_summary(value)
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--observe", action="store_true")
    args = parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="SEQ18_UPPER1_FIRST_RUNTIME_SCOPE_PREPARED_ONLY", task_id=TASK, remote_requests=0))); return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError("canonical project cwd required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ18_UPPER1_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY", error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__":
    raise SystemExit(main())
