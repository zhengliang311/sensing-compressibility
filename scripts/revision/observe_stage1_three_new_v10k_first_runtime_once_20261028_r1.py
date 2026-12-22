"""One fixed three-target saved-runtime/terminal snapshot, without live/proc audit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_released_targets_verifiedfirst_once_20261026_r1 as dispatch
import observe_stage1_seq18_upper1_t19717_first_runtime_once_20261025_r1 as saved

LOCAL=dispatch.LOCAL
BASE=LOCAL/"logs/stage1_three_new_v10k_first_runtime_20261028_r1"
TARGETS=(
    dict(key="seq18_lower2",task="t21122",node="node002",run="seq18_lower2_verifiedfirst_09687500_09718750_r2_scheduleurm_20261026T032314Z",manifest_bytes=6559),
    dict(key="seq14_right",task="t21124",node="node003",run="seq14_right_verifiedfirst_09125000_09250000_r2_scheduleurm_20261028T005350Z",manifest_bytes=5667),
    dict(key="seq16_right",task="t21125",node="node006",run="seq16_right_verifiedfirst_08125000_08250000_r2_scheduleurm_20261028T005446Z",manifest_bytes=5662),
)

SOURCE=r'''
import json,math,os,pathlib,socket,sys,time
node,exit_path,token,log_path=sys.argv[1:5];expected=json.loads(sys.argv[5])
task,run_id,prefix=expected['scheduler_task_id'],expected['run_id'],expected['prefix']
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
def bounded(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('new target small metadata absent/oversized: '+path.name)
    return body
def metadata(name):
    try:value=json.loads(bounded(run/name,65536))
    except FileNotFoundError:return None
    if not isinstance(value,dict) or any(value.get(k)!=v for k,v in expected.items()):raise RuntimeError('new exact worker metadata differs: '+name)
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
    if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('new original exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)
report=dict(state='NEW_TARGET_FIRST_RUNTIME_CAPTURE_INCOMPLETE',capture_complete=False,phase='first_runtime',
    task_id=task,node=node,run_id=run_id,sequence=expected['sequence'],child_index=expected['child_index'],prefix=prefix,interval=expected['interval'],
    uid=os.getuid(),gid=os.getgid(),source_audit=False,arrays_read=False,new_hashes=False,
    saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new exact node/account differs')
    report['receipt']=metadata('receipt.json');report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'));report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path(log_path)),('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:raise RuntimeError('new worker/scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='NEW_TARGET_TERMINAL_CANDIDATE_NOT_CHILD_ACCEPTANCE'
    elif report['receipt'] is None:
        report['state']='NEW_TARGET_SCHEDULER_LOG_ONLY_WORKER_RECEIPT_NOT_YET_OBSERVED'
    else:report['state']='NEW_TARGET_SAVED_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='NEW_TARGET_FIRST_RUNTIME_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def candidate(item,receipt,task):
    c=dispatch.context(item["key"]);target=c["target"]
    expected=dict(state="NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",target_key=item["key"],task_id=item["task"],run_id=item["run"],
        prefix=target["prefix"],interval=target["interval"],signature=c["signature"],allowed_nodes=[item["node"]],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False,expected_count=None,startup_order=dispatch.STARTUP_ORDER,
        complete_account_source_scope="stage1_v10k_complete_account_source_20261026_r3",
        source_members=[dict(name=dispatch.WORKER,bytes=26148),dict(name="configs/target.json",bytes=item["manifest_bytes"])])
    if any(receipt.get(key)!=value for key,value in expected.items()) or receipt.get("command")!=dispatch.phase_command(c,item["run"]):
        raise RuntimeError("one of the three sole new receipts/commands differs")
    common=dict(id=item["task"],signature=c["signature"],cmd=receipt["command"],cwd=dispatch.ROOT,
        cpu_cores=12,ram_mb=65536,allowed_nodes=[item["node"]],max_auto_retry=0)
    if any(task.get(key)!=value for key,value in common.items()):raise RuntimeError("one of the three new cached identities/resources differs")
    if task.get("status") not in ("running","done","failed"):return "NOT_STARTED_NO_SESSION"
    if task.get("node")!=item["node"] or any(not isinstance(task.get(key),str) or not task[key]
            for key in ("exit_status_path","exit_status_token","log_path")):
        raise RuntimeError("new actual node/original exit/token/log binding absent")
    return "STARTED_CANDIDATE"


def expected_metadata(item,manifest):
    c=dispatch.context(item["key"]);target=c["target"]
    exact={key:target[key] for key in ("sequence","prefix","interval","parent_prefix","child_index","execution_role","scientific_binding")}
    exact.update(target_key=item["key"],run_id=item["run"],code_snapshot=c["snapshot"],expected_count=None,
        execution_protocol="scheduleurm_"+item["key"]+"_verifiedfirst_20261026_r1",startup_order=dispatch.STARTUP_ORDER)
    if any(manifest.get(key)!=value for key,value in exact.items()):raise RuntimeError("original installed new-target manifest differs")
    binding=manifest["scientific_binding"]
    return dict(scheduler_task_id=item["task"],run_id=item["run"],node=item["node"],sequence=target["sequence"],child_index=target["child_index"],
        prefix=target["prefix"],interval=target["interval"],parent_prefix=target["parent_prefix"],dependency_role=target["execution_role"],
        execution_protocol=manifest["execution_protocol"],scientific_binding=binding,dependency_binding=binding,
        bisection=binding.get("bisection"),failed_parent=binding.get("failed_parent"),preceding_comparison_task=binding["scalar"]["task_id"],
        real_boundary=binding["real_cut"],manifest=c["manifest"],heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
        virtual_address_limit_bytes=68719476736,resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1",parallel_interval_limit=6,
        startup_order=dispatch.STARTUP_ORDER)


def qualify(item,value):
    target=dispatch.TARGETS[item["key"]]
    expected=dict(task_id=item["task"],node=item["node"],run_id=item["run"],prefix=target["prefix"],interval=target["interval"],
        sequence=target["sequence"],child_index=target["child_index"],uid=1004,gid=1008,phase="first_runtime",capture_complete=True,
        source_audit=False,arrays_read=False,new_hashes=False,saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False,scientific_execution=False,scientific_acceptance=False)
    if any(value.get(key)!=wanted for key,wanted in expected.items()):raise RuntimeError("new exact first-runtime identity/completeness differs")
    if value.get("worker_exit") is not None or value.get("original_scheduler_exit") is not None:
        return dict(state="TERMINAL_CANDIDATE_REQUIRES_SEPARATE_NEW_TERMINAL_SCOPE",scientific_acceptance=False)
    # Reuse only the pure, already reviewed saved-heartbeat chain comparison.
    return saved.saved_runtime_summary(value)


def observe():
    bindings=[];tasks=dispatch.records.exact_queue_records([item["task"] for item in TARGETS])
    for item in TARGETS:
        c=dispatch.context(item["key"]);receipt=dispatch.load(c,"receipt");task=tasks[item["task"]]
        if candidate(item,receipt,task)!="STARTED_CANDIDATE":
            return dict(state="THREE_NEW_TARGETS_NOT_ALL_STARTED_NO_SESSION",not_started_task=item["task"],
                cached_status=task.get("status"),remote_requests=0,scientific_acceptance=False)
        manifest=dispatch.load(c,"manifest");bindings.append((item,task,expected_metadata(item,manifest)))
    save("intent",dict(state="CONSUMED_BEFORE_FIXED_THREE_NEW_FIRST_RUNTIME_REQUESTS",tasks=[item["task"] for item in TARGETS],
        order=[item["key"] for item in TARGETS],saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,
        scope="EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN"))
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    captures=[]
    with dispatch.access.KeyObservationSession(keys) as session:
        for item,task,wanted in bindings:
            command=dispatch.access.transport.python_command(SOURCE,item["node"],task["exit_status_path"],task["exit_status_token"],
                task["log_path"],json.dumps(wanted),environment={"PYTHONDONTWRITEBYTECODE":"1"})
            reply=session.node(item["node"],command,timeout=45)
            save(item["task"]+"_result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                raise RuntimeError("new first-runtime selected request incomplete; no later request/reconnect/replay")
            value=json.loads(reply.stdout);value["saved_runtime_qualification"]=qualify(item,value)
            save(item["task"]+"_capture",value);captures.append(value)
    return dict(state="THREE_NEW_TARGET_FIRST_RUNTIME_CAPTURES_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE",capture_complete=True,
        tasks=[value["task_id"] for value in captures],captures=captures,remote_requests=3,scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--observe",action="store_true");args=parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="THREE_NEW_TARGET_FIRST_RUNTIME_SCOPE_PREPARED_ONLY",tasks=[row["task"] for row in TARGETS],remote_requests=0)));return 0
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical project cwd required")
        report=observe()
        if report.get("state")=="THREE_NEW_TARGETS_NOT_ALL_STARTED_NO_SESSION":
            print(json.dumps(report,sort_keys=True));return 0
        code=0
    except Exception as exc:
        report=dict(state="HOLD_THREE_NEW_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY",error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save("disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
