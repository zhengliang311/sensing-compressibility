"""One later t18549 normal snapshot, excluding saved or live resource chains."""
import argparse
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_seq18_lower1_t18549_normal_20261022_0310_r1"
RECEIPT = LOCAL / "logs/stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1.dispatch.receipt.json"
TASK, NODE = "t18549", "node002"
RUN = "seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z"
PREFIX, INTERVAL = "all4_w10_09625000_09687500_recert_r2", [0.9625, 0.96875]
SIGNATURE = "sensing-compressibility/v10k-seq18-lower1-verifiedfirst-20261022-r1"
EXIT = "/tmp/scheduleurm_exit_t18549_d4df43a643973a60cdd3e320.status"
TOKEN = "1792636108215628300:45308:52228"
LOG = "/tmp/sched_t18549.log"
NOT_BEFORE_EPOCH = 1792638600  # 2026-10-22T03:10:00Z; first capture was02:40:45Z.

SOURCE = r'''
import json,math,os,pathlib,socket,time
task,node='t18549','node002'
run_id='seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z'
prefix='all4_w10_09625000_09687500_recert_r2'
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,sequence=18,child_index=1,
    prefix=prefix,interval=[0.9625,0.96875],parent_prefix='all4_w10_09625000_09750000_recert_r2',
    execution_protocol='scheduleurm_seq18_failed_child_lower1_verifiedfirst_20261022_r1',
    tol=1e-9,residual_gate=1e-7)
progress=('state','started_at','at','elapsed_seconds','status','reason','exit_code',
          'solver_returncode','cleanup_error','finished_at')

def bounded(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('normal metadata absent/oversized: '+path.name)
    return body

def metadata(name):
    try:value=json.loads(bounded(run/name,65536))
    except FileNotFoundError:return None
    if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError('normal exact worker identity differs: '+name)
    # Return only identity and progress. Initial resource chains are settled;
    # neither saved compute_chain/admission nor CPU/fd/AS/lock fields are inspected.
    return {key:value[key] for key in (*expected,*progress) if key in value}

def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))

def original_exit():
    try:body=bounded(pathlib.Path('/tmp/scheduleurm_exit_t18549_d4df43a643973a60cdd3e320.status'),4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split('\t')
    if len(fields)!=3 or fields[2]!='1792636108215628300:45308:52228':
        raise RuntimeError('normal original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('normal original exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)

report=dict(state='SEQ18_LOWER1_NORMAL_CAPTURE_INCOMPLETE',capture_complete=False,phase='normal',
    task_id=task,node=node,run_id=run_id,sequence=18,child_index=1,prefix=prefix,interval=[0.9625,0.96875],
    uid=os.getuid(),gid=os.getgid(),resource_chain_observed_or_returned=False,
    source_audit=False,arrays_read=False,new_hashes=False,scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('normal exact seq18 node/account differs')
    report['receipt']=metadata('receipt.json')
    report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path('/tmp/sched_t18549.log')),
        ('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:
            raise RuntimeError('normal worker/original scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='SEQ18_LOWER1_NEW_TERMINAL_CANDIDATE_ONLY_NOT_CHILD_ACCEPTANCE'
    elif report['receipt'] is None:
        report['state']='SEQ18_LOWER1_SCHEDULER_LOG_OBSERVED_WORKER_RECEIPT_NOT_OBSERVED'
    else:
        report['state']='SEQ18_LOWER1_NORMAL_PROGRESS_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='SEQ18_LOWER1_NORMAL_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def observe():
    if time.time() < NOT_BEFORE_EPOCH:
        raise RuntimeError("normal interval not reached; no Session or intent")
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    task = records.exact_queue_records([TASK])[TASK]
    expected_receipt = dict(state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=TASK,
        run_id=RUN, prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE, allowed_nodes=["node002", "node003"])
    expected_task = dict(id=TASK, node=NODE, signature=SIGNATURE, cmd=receipt["command"],
        cwd="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007",
        exit_status_path=EXIT, exit_status_token=TOKEN, log_path=LOG)
    if (any(receipt.get(key) != value for key, value in expected_receipt.items())
            or any(task.get(key) != value for key, value in expected_task.items())):
        raise RuntimeError("original sole seq18 normal task/run/exit identity differs")
    save("intent", dict(state="CONSUMED_BEFORE_ONE_FIXED_NORMAL_REQUEST", task_id=TASK, node=NODE,
        run_id=RUN, phase="normal", original_scheduler_status=task.get("status"),
        resource_chain_observed_or_returned=False, four_tail_bound_bytes_each=2048))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("seq18 normal request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout)
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=PREFIX, interval=INTERVAL, sequence=18,
        child_index=1, uid=1004, gid=1008, phase="normal", capture_complete=True,
        resource_chain_observed_or_returned=False, source_audit=False, arrays_read=False, new_hashes=False,
        scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != item for key, item in expected.items()):
        raise RuntimeError("seq18 normal exact identity/completeness differs")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--observe", action="store_true")
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = (observe() if args.observe else dict(state="ONE_SEQ18_NORMAL_SCOPE_PREPARED_ONLY",
            task_id=TASK, node=NODE, not_before_utc="2026-10-22T03:10:00Z", remote_requests=0))
        code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ18_LOWER1_NORMAL_NO_LATER_REQUEST_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if args.observe: save("disposition", report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
