"""One fixed first runtime snapshot of t18549, without live process-chain audit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / "logs/stage1_seq18_lower1_t18549_first_runtime_20261022_r1"
RECEIPT = LOCAL / "logs/stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1.dispatch.receipt.json"
TASK, NODE = "t18549", "node002"
RUN = "seq18_lower1_verifiedfirst_09625000_09687500_r2_scheduleurm_20261022T022519Z"
PREFIX, INTERVAL = "all4_w10_09625000_09687500_recert_r2", [0.9625, 0.96875]
SIGNATURE = "sensing-compressibility/v10k-seq18-lower1-verifiedfirst-20261022-r1"
EXIT = "/tmp/scheduleurm_exit_t18549_d4df43a643973a60cdd3e320.status"
TOKEN = "1792636108215628300:45308:52228"
LOG = "/tmp/sched_t18549.log"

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
    dependency_role='new_failed_child_bisection_lower_after_terminal_quality_failure',
    manifest='code_snapshots/stage1_v10k_seq18_lower1_verifiedfirst_20261022_r1/configs/seq18.json',
    heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
    virtual_address_limit_bytes=68719476736,resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1')

def bounded(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('first-runtime metadata absent/oversized: '+path.name)
    return body

def metadata(name):
    try:value=json.loads(bounded(run/name,65536))
    except FileNotFoundError:return None
    if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError('first-runtime exact worker metadata differs: '+name)
    return value

def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))

def original_exit():
    path=pathlib.Path('/tmp/scheduleurm_exit_t18549_d4df43a643973a60cdd3e320.status')
    try:body=bounded(path,4096)
    except FileNotFoundError:return None
    text=body.decode();fields=text.strip().split('\t')
    if len(fields)!=3 or fields[2]!='1792636108215628300:45308:52228':
        raise RuntimeError('first-runtime original scheduler exit/token differs')
    code,finished=int(fields[0]),float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('first-runtime scheduler exit time malformed')
    return dict(original_exit=text,exit_code=code,finished_at_epoch=finished,token_matches=True)

report=dict(state='SEQ18_LOWER1_FIRST_RUNTIME_CAPTURE_INCOMPLETE',capture_complete=False,phase='first_runtime',
    task_id=task,node=node,run_id=run_id,sequence=18,child_index=1,prefix=prefix,interval=[0.9625,0.96875],
    uid=os.getuid(),gid=os.getgid(),source_audit=False,arrays_read=False,new_hashes=False,
    saved_worker_runtime_metadata_only=True,live_cpu_fd_chain_observed=False,
    scientific_execution=False,scientific_acceptance=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
        raise RuntimeError('first-runtime exact seq18 node/account differs')
    report['receipt']=metadata('receipt.json')
    report['worker_exit']=metadata('exit.json')
    report['original_scheduler_exit']=original_exit()
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['latest_heartbeat_name']=heartbeats[-1].name if heartbeats else None
    report['latest_heartbeat']=metadata(heartbeats[-1].name) if heartbeats else None
    # compute_chain, if present in that original heartbeat, is only its saved
    # runtime snapshot. No /proc, fd, CPU, affinity, lock or source audit occurs.
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path('/tmp/sched_t18549.log')),
        ('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}
    if report['worker_exit'] is not None and report['original_scheduler_exit'] is not None:
        if report['worker_exit'].get('exit_code')!=report['original_scheduler_exit']['exit_code']:
            raise RuntimeError('first-runtime original worker/scheduler exits disagree')
    if report['worker_exit'] is not None or report['original_scheduler_exit'] is not None:
        report['state']='SEQ18_LOWER1_NEW_TERMINAL_OBSERVATION_ONLY_NOT_CHILD_ACCEPTANCE'
    elif report['receipt'] is None:
        report['state']='SEQ18_LOWER1_SCHEDULER_LOG_OBSERVED_WORKER_RECEIPT_NOT_YET_OBSERVED'
    else:
        report['state']='SEQ18_LOWER1_SAVED_RUNTIME_SNAPSHOT_ONLY_NOT_SCIENTIFIC_ACCEPTANCE'
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:
    report['capture_complete']=False
    encoded=json.dumps(dict(state='SEQ18_LOWER1_FIRST_RUNTIME_OUTPUT_OVERSIZED_HOLD',capture_complete=False,
        task_id=task,node=node,run_id=run_id,scientific_acceptance=False))
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + "." + label + ".json").open("x", encoding="utf-8") as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write("\n")


def fixed_binding(receipt, task):
    expected = dict(state="SEQ18_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED", task_id=TASK, run_id=RUN,
        prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE, allowed_nodes=["node002", "node003"],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False,
        pre_science_predecessor_task="t18098", failed_parent_task="t13492", upper_child_held=True)
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError("original sole seq18 lower1 verified-first receipt differs")
    expected_task = dict(id=TASK, node=NODE, signature=SIGNATURE, cmd=receipt['command'], cpu_cores=12,
        ram_mb=65536, exit_status_path=EXIT, exit_status_token=TOKEN, log_path=LOG,
        cwd="/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007")
    if any(task.get(key) != value for key, value in expected_task.items()):
        raise RuntimeError("original sole seq18 lower1 task/node/command/exit/log identity differs")


def observe():
    receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
    task = records.exact_queue_records([TASK])[TASK]
    fixed_binding(receipt, task)
    save("intent", dict(state="CONSUMED_BEFORE_ONE_FIXED_FIRST_RUNTIME_REQUEST", task_id=TASK, node=NODE,
        run_id=RUN, original_scheduler_status=task.get("status"), live_cpu_fd_chain_observed=False,
        scope="EXACT_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN"))
    keys = {name: Path(r"C:\Users\Liang\.ssh\id_ed25519") for name in ("GPU2", "GPU1", "311linux", "HPC")}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE,
            environment={"PYTHONDONTWRITEBYTECODE": "1"}), timeout=45)
        save("result", dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError("seq18 first-runtime request incomplete; no later request/reconnect/replay")
        value = json.loads(reply.stdout)
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=PREFIX, interval=INTERVAL, sequence=18,
        child_index=1, uid=1004, gid=1008, phase="first_runtime", capture_complete=True, source_audit=False,
        arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != item for key, item in expected.items()):
        raise RuntimeError("seq18 first-runtime exact identity/completeness differs")
    return value


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--observe", action="store_true")
    args = parser.parse_args(argv)
    if not args.observe:
        print(json.dumps(dict(state="SEQ18_LOWER1_ONE_FIRST_RUNTIME_SCOPE_PREPARED_ONLY", task_id=TASK,
            node=NODE, remote_requests=0)))
        return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError("canonical project cwd required")
        report = observe(); code = 0
    except Exception as exc:
        report = dict(state="HOLD_SEQ18_LOWER1_FIRST_RUNTIME_NO_LATER_REQUEST_OR_REPLAY",
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save("disposition", report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == "__main__": raise SystemExit(main())
