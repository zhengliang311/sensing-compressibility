"""One new read-only terminal diagnostic; no initial-chain or science replay."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq8_lower2_verifiedfirst_once_20261105_r1 as dispatch

NAME = 'stage1_v10k_t28740_terminal_status_20261105_r1'
BASE = dispatch.LOCAL / ('logs/' + NAME)
TASK, NODE = 't28740', 'node002'
RUN = 'seq8_lower2_verifiedfirst_09875000_09906250_r3_scheduleurm_20261105T024832Z'
SOURCE = r'''
import json,math,os,pathlib,socket,sys,time
expected=json.loads(sys.argv[1]);exit_path,token,log_path=sys.argv[2:5]
run=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/.scheduleurm_runs/stage1_v10k')/expected['run_id']
def small(path,limit=65536):
    try:
        with path.open('rb') as stream:body=stream.read(limit+1)
    except FileNotFoundError:return None
    if not 0<len(body)<=limit:raise RuntimeError('small diagnostic bound: '+path.name)
    return body
def metadata(name):
    body=small(run/name)
    if body is None:return None
    value=json.loads(body)
    if any(value.get(k)!=v for k,v in expected.items()):raise RuntimeError('exact terminal identity differs: '+name)
    fields=tuple(expected)+('state','status','reason','exit_code','solver_returncode','finished_at','cleanup_error','at','elapsed_seconds','tol','residual_gate')
    return {k:value[k] for k in fields if k in value}
def tail(path):
    try:
        with path.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(present=False,bytes=None,tail='')
    return dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))
report=dict(task_id='t28740',node='node002',run_id=expected['run_id'],interval=expected['interval'],
    capture_complete=False,phase='new_terminal_diagnostic',scientific_acceptance=False,arrays_read=False,initial_chain_revalidated=False)
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node002',1004,1008):raise RuntimeError('node/account differs')
    report.update(uid=os.getuid(),gid=os.getgid(),worker_exit=metadata('exit.json'))
    body=small(pathlib.Path(exit_path),4096)
    if body is not None:
        fields=body.decode().strip().split(chr(9))
        if len(fields)!=3 or fields[2]!=token:raise RuntimeError('original exit token differs')
        code,finished=int(fields[0]),float(fields[1])
        if not math.isfinite(finished) or finished<=0:raise RuntimeError('original exit time differs')
        report['original_scheduler_exit']=dict(exit_code=code,finished_at_epoch=finished,token_matches=True,original_exit=body.decode())
        if report['worker_exit'] is not None and report['worker_exit']['exit_code']!=code:raise RuntimeError('worker/scheduler exit differs')
    else:report['original_scheduler_exit']=None
    report['tails']={name:tail(path) for name,path in (
        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),
        ('scheduler.log',pathlib.Path(log_path)),('solver.time.txt',run/'staging'/(expected['prefix']+'.time.txt')))}
    report.update(capture_complete=True,observed_at_epoch=time.time())
except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>65536:raise RuntimeError('terminal diagnostic output exceeds bound')
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        review = dispatch.read_record('logs/' + NAME + '_source_independent_review.json')
        if review.get('independent') != 'PASS' or review.get('reviewed_observer') != 'scripts/revision/observe_stage1_v10k_t28740_terminal_status_20261105_r1.py':
            raise RuntimeError('new terminal scope independent source review required')
        receipt = dispatch.load(dispatch.context(), 'receipt')
        task = dispatch.records.exact_queue_records([TASK])[TASK]
        exact = dict(id=TASK, node=NODE, cmd=receipt['command'], signature=receipt['signature'], cwd=dispatch.ROOT)
        if any(task.get(k) != v for k, v in exact.items()) or receipt['run_id'] != RUN:
            raise RuntimeError('original t28740 queue/receipt differs')
        if task.get('exit_status_path') != '/tmp/scheduleurm_exit_t28740_b9fd3c0fb2aaf430e2853743.status' or task.get('exit_status_token') != '1793847015451311500:30084:26976' or task.get('log_path') != '/tmp/sched_t28740.log':
            raise RuntimeError('original t28740 diagnostic paths/token differ')
        wanted = dict(scheduler_task_id=TASK, node=NODE, run_id=RUN, prefix=receipt['prefix'], interval=receipt['interval'], sequence=8, child_index=1)
        save('intent', dict(task_id=TASK, cached_status=task['status'], scope='ONE_EXACT_TERMINAL_SMALL_METADATA_AND_FOUR_2048B_TAILS', scientific_execution=False))
        for key in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
        keys = {key: Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2','GPU1','311linux','HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            command = dispatch.access.transport.python_command(SOURCE, json.dumps(wanted), task['exit_status_path'], task['exit_status_token'], task['log_path'], environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply = session.node(NODE, command, timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                raise RuntimeError('selected request incomplete; no later remote request or replay')
            report = json.loads(reply.stdout)
            if not report.get('capture_complete'): raise RuntimeError('incomplete exact terminal capture')
            save('capture', report); code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_REPLAY', error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for key in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
