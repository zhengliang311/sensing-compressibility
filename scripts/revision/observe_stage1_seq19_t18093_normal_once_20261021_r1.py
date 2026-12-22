"""One exact seq19 normal snapshot; no initial/proc-chain revalidation."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL=Path(__file__).resolve().parents[2]
BASE=LOCAL/"logs/stage1_seq19_t18093_normal_observation_20261021_r1"
RECEIPT=LOCAL/"logs/stage1_v10k_seq19_scheduleurm_20261020_r3.dispatch.receipt.json"
TASK,NODE="t18093","node006"
RUN="seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z"
PREFIX,INTERVAL="all4_w10_10000000_10062500_recert_r2",[1.0,1.00625]
SIGNATURE="sensing-compressibility/v10k-seq19-first-child-20261020-r3"
EXIT="/tmp/scheduleurm_exit_t18093_868cea83c061922805a423e4.status"
TOKEN="1792577170010578200:45308:52228"
LOG="/tmp/sched_t18093.log"

SOURCE=r'''
import json,math,os,pathlib,socket,time
task,node='t18093','node006'
run_id='seq19_10000000_10062500_r2_scheduleurm_20261020T032446Z'
prefix='all4_w10_10000000_10062500_recert_r2'
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,sequence=19,child_index=1,
    prefix=prefix,interval=[1.0,1.00625],parent_prefix='all4_w10_10000_10125',
    execution_protocol='scheduleurm_fixed_first_child19_20261020_r3',
    dependency_role='settled_three_pilot_release',
    manifest='code_snapshots/stage1_v10k_seq19_scheduleurm_20261020_r3/configs/seq19.json',
    heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
    virtual_address_limit_bytes=68719476736,resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1')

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
    path=pathlib.Path('/tmp/scheduleurm_exit_t18093_868cea83c061922805a423e4.status')
    try:body=bounded(path,4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split('\t')
    if len(fields)!=3 or fields[2]!='1792577170010578200:45308:52228':
        raise RuntimeError('normal original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('normal original scheduler exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)

report=dict(state='SEQ19_NORMAL_CAPTURE_INCOMPLETE',capture_complete=False,phase='normal',
    task_id=task,node=node,run_id=run_id,sequence=19,prefix=prefix,interval=[1.0,1.00625],
    uid=os.getuid(),gid=os.getgid(),source_audit=False,arrays_read=False,new_hashes=False,
    initial_or_proc_chain_revalidated=False,scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('normal exact seq19 node/account differs')
    report['receipt']=metadata('receipt.json')
    report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path('/tmp/sched_t18093.log')))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:
            raise RuntimeError('normal original worker/scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='SEQ19_NEW_TERMINAL_OBSERVATION_ONLY_NOT_CHILD_ACCEPTANCE'
    elif report['receipt'] is None:
        report['state']='SEQ19_EXACT_SCHEDULER_LOG_OBSERVED_WORKER_RECEIPT_NOT_YET_OBSERVED'
    else:
        report['state']='SEQ19_NORMAL_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='SEQ19_NORMAL_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label,value):
    with Path(str(BASE)+"."+label+".json").open("x",encoding="utf-8") as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write("\n")


def fixed_binding(receipt,task):
    expected=dict(state="SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED",task_id=TASK,run_id=RUN,
        prefix=PREFIX,interval=INTERVAL,signature=SIGNATURE,allowed_nodes=[NODE],cpu_cores=12,
        ram_mib=65536,max_auto_retry=0,result_sync=False,scientific_acceptance=False)
    if any(receipt.get(key)!=value for key,value in expected.items()):
        raise RuntimeError("original sole seq19 local receipt differs")
    expected_task=dict(id=TASK,node=NODE,signature=SIGNATURE,cmd=receipt['command'],cpu_cores=12,
        ram_mb=65536,exit_status_path=EXIT,exit_status_token=TOKEN,log_path=LOG)
    if any(task.get(key)!=value for key,value in expected_task.items()):
        raise RuntimeError("original sole seq19 scheduler node/command/exit/log identity differs")


def observe():
    receipt=json.loads(RECEIPT.read_text(encoding="utf-8"))
    task=records.exact_queue_records([TASK])[TASK]
    fixed_binding(receipt,task)
    save("intent",dict(state="CONSUMED_BEFORE_ONE_FIXED_NORMAL_REQUEST",task_id=TASK,node=NODE,run_id=RUN,
        original_scheduler_status=task.get("status"),initial_chain_revalidation=False,
        scope="EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_AND_THREE_BOUNDED_TAILS_ORIGINAL_EXIT_TOKEN"))
    keys={name:Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2","GPU1","311linux","HPC")}
    with access.KeyObservationSession(keys) as session:
        reply=session.node(NODE,access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE":"1"}),timeout=45)
        save("result",dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError("seq19 normal request incomplete; no later request/reconnect/replay")
        value=json.loads(reply.stdout)
    expected=dict(task_id=TASK,node=NODE,run_id=RUN,prefix=PREFIX,interval=INTERVAL,sequence=19,
        uid=1004,gid=1008,phase="normal",capture_complete=True,source_audit=False,arrays_read=False,
        new_hashes=False,initial_or_proc_chain_revalidated=False,scientific_execution=False,scientific_acceptance=False)
    if any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError("seq19 normal exact identity/completeness differs")
    return value


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("--observe",action="store_true")
    args=parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="SEQ19_ONE_NEW_NORMAL_SCOPE_PREPARED_ONLY",task_id=TASK,node=NODE,remote_requests=0)))
        return 0
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError("canonical project cwd required")
        report=observe();code=0
    except Exception as exc:
        report=dict(state="HOLD_SEQ19_NORMAL_NO_LATER_REQUEST_OR_REPLAY",error_type=type(exc).__name__,
            error=str(exc),scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save("disposition",report);print(json.dumps(report,sort_keys=True));return code


if __name__=="__main__":raise SystemExit(main())
