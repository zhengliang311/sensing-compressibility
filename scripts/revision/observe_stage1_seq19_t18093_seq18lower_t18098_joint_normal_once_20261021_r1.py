"""One pinned Session: exact seq19 then actual seq18-lower normal snapshots."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL=Path(__file__).resolve().parents[2]
BASE=LOCAL/"logs/stage1_seq19_t18093_seq18lower_t18098_joint_normal_20261021_r1"
COMMON=dict(heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
    virtual_address_limit_bytes=68719476736,resource_lock_protocol="one_v10k_per_node_plus_12_cpu_locks_v1")
JOBS=(
    dict(task_id="t18093",node="node006",run_id="seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z",
        prefix="all4_w10_10000000_10062500_recert_r2",interval=[1.0,1.00625],
        signature="sensing-compressibility/v10k-seq19-first-child-20261020-r3",
        receipt="logs/stage1_v10k_seq19_scheduleurm_20261020_r3.dispatch.receipt.json",
        submit_state="SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",allowed_nodes=["node006"],
        exit_status_path="/tmp/scheduleurm_exit_t18093_868cea83c061922805a423e4.status",
        exit_status_token="1792577170010578200:45308:52228",log_path="/tmp/sched_t18093.log",
        worker=dict(COMMON,scheduler_task_id="t18093",node="node006",sequence=19,child_index=1,
            run_id="seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z",
            prefix="all4_w10_10000000_10062500_recert_r2",interval=[1.0,1.00625],
            parent_prefix="all4_w10_10000_10125",execution_protocol="scheduleurm_fixed_first_child19_20261020_r3",
            dependency_role="settled_three_pilot_release",
            manifest="code_snapshots/stage1_v10k_seq19_scheduleurm_20261020_r3/configs/seq19.json")),
    dict(task_id="t18098",node="node002",run_id="seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z",
        prefix="all4_w10_09625000_09687500_recert_r2",interval=[.9625,.96875],
        signature="sensing-compressibility/v10k-seq18-lower1-20261021-r1",
        receipt="logs/stage1_v10k_seq18_lower1_scheduleurm_20261021_r1.dispatch.receipt.json",
        submit_state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",allowed_nodes=["node002","node003"],
        exit_status_path="/tmp/scheduleurm_exit_t18098_6eeab7ad57f4488a41bf7405.status",
        exit_status_token="1792578017968083500:45308:52228",log_path="/tmp/sched_t18098.log",
        worker=dict(COMMON,scheduler_task_id="t18098",node="node002",sequence=18,child_index=1,
            run_id="seq18_lower1_09625000_09687500_r2_scheduleurm_20261021T101129Z",
            prefix="all4_w10_09625000_09687500_recert_r2",interval=[.9625,.96875],
            parent_prefix="all4_w10_09625000_09750000_recert_r2",
            execution_protocol="scheduleurm_seq18_failed_child_lower1_20261021_r1",
            dependency_role="new_failed_child_bisection_lower_after_terminal_quality_failure",
            manifest="code_snapshots/stage1_v10k_seq18_lower1_scheduleurm_20261021_r1/configs/seq18.json")),
)

SOURCE=r'''
import json,math,os,pathlib,socket,sys,time
target=json.loads(sys.argv[1])
task,node,run_id,prefix=target['task_id'],target['node'],target['run_id'],target['prefix']
if (task,node) not in (('t18093','node006'),('t18098','node002')):raise RuntimeError('fixed actual two-job tuple differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=target['worker']

def bounded(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('normal small metadata absent/oversized: '+path.name)
    return body

def metadata(name):
    try:value=json.loads(bounded(run/name,65536))
    except FileNotFoundError:return None
    if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError('normal exact worker metadata differs: '+name)
    # The heartbeat's original compute_chain may be recorded; no live /proc,
    # CPU/affinity/lock or settled initial-chain verification is performed.
    return value

def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))

def original_exit():
    path=pathlib.Path(target['exit_status_path'])
    try:body=bounded(path,4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split('\t')
    if len(fields)!=3 or fields[2]!=target['exit_status_token']:
        raise RuntimeError('normal original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('normal original scheduler exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)

report=dict(state='EXACT_V10K_NORMAL_CAPTURE_INCOMPLETE',capture_complete=False,phase='normal',
    task_id=task,node=node,run_id=run_id,sequence=expected['sequence'],prefix=prefix,interval=expected['interval'],
    uid=os.getuid(),gid=os.getgid(),source_audit=False,arrays_read=False,new_hashes=False,
    initial_or_proc_chain_revalidated=False,scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('normal exact V10k node/account differs')
    report['receipt']=metadata('receipt.json')
    report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path(target['log_path'])))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:
            raise RuntimeError('normal original worker/scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='EXACT_V10K_NEW_TERMINAL_OBSERVATION_ONLY_NOT_CHILD_ACCEPTANCE'
    elif task=='t18093' and (report['receipt'] is None or report['latest_heartbeat'] is None):
        raise RuntimeError('normal confirmed seq19 running receipt/latest heartbeat not present')
    elif report['receipt'] is None:
        report['state']='EXACT_V10K_EXACT_SCHEDULER_LOG_OBSERVED_WORKER_RECEIPT_NOT_YET_OBSERVED'
    else:
        report['state']='EXACT_V10K_NORMAL_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='EXACT_V10K_NORMAL_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def fixed_binding(job,receipt,task):
    expected=dict(state=job["submit_state"],task_id=job["task_id"],run_id=job["run_id"],
        prefix=job["prefix"],interval=job["interval"],signature=job["signature"],allowed_nodes=job["allowed_nodes"],
        cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False)
    if any(receipt.get(key)!=value for key,value in expected.items()):
        raise RuntimeError("fixed actual local submit receipt differs: "+job["task_id"])
    expected_task=dict(id=job["task_id"],node=job["node"],signature=job["signature"],cmd=receipt["command"],
        cpu_cores=12,ram_mb=65536,exit_status_path=job["exit_status_path"],
        exit_status_token=job["exit_status_token"],log_path=job["log_path"])
    if any(task.get(key)!=value for key,value in expected_task.items()):
        raise RuntimeError("actual scheduler command/node/exit/log identity differs: "+job["task_id"])


def qualify(job,value):
    expected=dict(task_id=job["task_id"],node=job["node"],run_id=job["run_id"],prefix=job["prefix"],
        interval=job["interval"],sequence=job["worker"]["sequence"],uid=1004,gid=1008,phase="normal",
        capture_complete=True,source_audit=False,arrays_read=False,new_hashes=False,
        initial_or_proc_chain_revalidated=False,scientific_execution=False,scientific_acceptance=False)
    if any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError("joint normal exact response identity/completeness differs: "+job["task_id"])


def observe():
    tasks=records.exact_queue_records([job["task_id"] for job in JOBS])
    for job in JOBS:
        receipt=json.loads((LOCAL/job["receipt"]).read_text(encoding="utf-8"))
        fixed_binding(job,receipt,tasks[job["task_id"]])
    save("intent",dict(state="CONSUMED_BEFORE_FIXED_TWO_JOB_NORMAL_SESSION",
        task_order=[job["task_id"] for job in JOBS],initial_chain_revalidation=False,
        original_cached_status={key:value.get("status") for key,value in tasks.items()},
        normal_only=True,first_incomplete_capture_stops_second_request=True))
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    observations=[]
    with access.KeyObservationSession(keys) as session:
        for job in JOBS:
            reply=session.node(job["node"],access.transport.python_command(SOURCE,json.dumps(job),
                environment={"PYTHONDONTWRITEBYTECODE":"1"}),timeout=45)
            save(job["task_id"]+"_result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                raise RuntimeError("joint normal selected request incomplete; no later request/replay")
            value=json.loads(reply.stdout);qualify(job,value)
            summary={key:value.get(key) for key in ("state","capture_complete","task_id","node","sequence","run_id",
                "prefix","interval","heartbeat_count","latest_heartbeat_name","observed_at_epoch")}
            summary.update(original_scheduler_exit=value.get("original_scheduler_exit"),
                worker_exit_code=(value.get("worker_exit") or {}).get("exit_code"),
                latest_heartbeat_at=(value.get("latest_heartbeat") or {}).get("at"),
                scientific_acceptance=False)
            save(job["task_id"]+"_qualified_capture",summary)
            observations.append(summary)
    return dict(state="TWO_FIXED_V10K_NORMAL_CAPTURES_ONLY",capture_complete=True,jobs=observations,
        scientific_acceptance=False,initial_chain_revalidation=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--observe",action="store_true")
    args=parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="FIXED_TWO_ACTUAL_JOB_NORMAL_SCOPE_PREPARED_ONLY",
            task_order=[job["task_id"] for job in JOBS],remote_requests=0)))
        return 0
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical project cwd required")
        report=observe();code=0
    except Exception as exc:
        report=dict(state="HOLD_JOINT_NORMAL_NO_LATER_REQUEST_OR_REPLAY",error_type=type(exc).__name__,
            error=str(exc),scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save("disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
