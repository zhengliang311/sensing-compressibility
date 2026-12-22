"""One original-terminal readback for t30953, with no solver or queue changes."""
import json
import os
from pathlib import Path

import prepare_submit_stage1_v10k_seq8_inner_progress_diagnostic_once_20261113_r1 as dispatch

NAME = 'stage1_v10k_t30953_terminal_status_20261114_r1'
BASE = dispatch.LOCAL / ('logs/' + NAME)
TASK, NODE = 't30953', 'node003'
RUN = 'seq8_inner_progress_diagnostic_09875000_09890625_r4_scheduleurm_20261113T133720Z'
PREFIX, INTERVAL = 'all4_w10_09875000_09890625_recert_r4', [.9875, .9890625]
EXIT, LOG = '/tmp/scheduleurm_exit_t30953_f5d3a22503526090f87f8897.status', '/tmp/sched_t30953.log'

SOURCE = r'''
import json,math,os,pathlib,socket,sys
root,expected_text,exit_name,token,log_name=sys.argv[1:]
expected=json.loads(expected_text)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
    raise RuntimeError('original task node/account differs')
run=pathlib.Path(root)/'.scheduleurm_runs/stage1_v10k'/expected['run_id']
def small(path,bound):
    with path.open('rb') as stream: body=stream.read(bound+1)
    if not 0<len(body)<=bound: raise RuntimeError('small terminal record bound')
    return body

exit_text=small(pathlib.Path(exit_name),4096).decode()
fields=exit_text.strip().split(chr(9))
if len(fields)!=3 or int(fields[0])!=124 or fields[2]!=token:
    raise RuntimeError('original scheduler exit/token differs')
finished=float(fields[1])
if not math.isfinite(finished) or finished<=0: raise RuntimeError('original finish time differs')
worker_path=run/'exit.json'
worker=None
if worker_path.is_file():
    value=json.loads(small(worker_path,65536))
    if any(value.get(k)!=v for k,v in expected.items()): raise RuntimeError('worker identity differs')
    names=('status','reason','exit_code','solver_returncode','cleanup_error','started_at','finished_at',
           'inner_progress_observation','watchdog_seconds','tol','residual_gate')
    worker={key:value[key] for key in names if key in value}

def bounded_log(path,head_size=0):
    if not path.is_file(): return None
    with path.open('rb') as stream:
        stream.seek(0,2); size=stream.tell()
        stream.seek(0); head=stream.read(head_size)
        stream.seek(max(0,size-2048)); tail=stream.read(2048)
    return dict(total_bytes=size,head=head.decode('utf-8','replace'),tail=tail.decode('utf-8','replace'),
                head_bytes=len(head),tail_bytes=len(tail))

report=dict(expected=expected,uid=os.getuid(),gid=os.getgid(),
    scheduler_exit=dict(exit_code=124,finished_epoch=finished,token_matches=True),
    worker_exit=worker, published_present=(run/'published.json').is_file(),
    solver_stdout=bounded_log(run/'solver.stdout.log',8192),
    solver_stderr=bounded_log(run/'solver.stderr.log'),
    scheduler_log=bounded_log(pathlib.Path(log_name)),scientific_arrays_read=False)
body=json.dumps(report,sort_keys=True,allow_nan=False)
if len(body.encode())>65536: raise RuntimeError('bounded terminal response exceeds 64 KiB')
print(body)
'''


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False)
        stream.write('\n')


def main():
    try:
        if Path.cwd().resolve()!=dispatch.LOCAL.resolve():
            raise RuntimeError('canonical project root required')
        review=dispatch.read_record('logs/'+NAME+'_source_independent_review.json')
        if review.get('independent')!='PASS' or review.get('reviewed_observer')!='scripts/revision/observe_'+NAME+'.py':
            raise RuntimeError('independent review for the new terminal scope required')
        receipt=dispatch.load(dispatch.context(),'receipt')
        row=dispatch.records.exact_queue_records([TASK])[TASK]
        expected=dict(scheduler_task_id=TASK,node=NODE,run_id=RUN,prefix=PREFIX,
                      interval=INTERVAL,sequence=8,child_index=1)
        check=dict(id=TASK,node=NODE,status='failed',exit_code=124,cwd=dispatch.ROOT,
                   cmd=receipt['command'],signature=receipt['signature'],allowed_nodes=[NODE],
                   exit_status_path=EXIT,log_path=LOG)
        if (any(row.get(k)!=v for k,v in check.items()) or not row.get('exit_status_token')
                or tuple(receipt[k] for k in ('task_id','run_id','prefix','interval'))!=(TASK,RUN,PREFIX,INTERVAL)):
            raise RuntimeError('exact original task receipt/queue differs')
        save('intent',dict(state='CONSUMED_BEFORE_T30953_TERMINAL_READBACK',expected=expected,
             original_exit_path=EXIT,log_head_max_bytes=8192,log_tail_max_bytes=2048))
        keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            command=dispatch.access.transport.python_command(SOURCE,dispatch.ROOT,json.dumps(expected),EXIT,
                row['exit_status_token'],LOG,environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply=session.node(NODE,command,timeout=45)
            save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                 stderr=reply.stderr,stdout=reply.stdout))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError('selected terminal readback incomplete; no replay')
        result=json.loads(reply.stdout)
        if (result.get('expected')!=expected or result.get('uid')!=1004 or result.get('gid')!=1008
                or result.get('scheduler_exit',{}).get('token_matches') is not True
                or result.get('scheduler_exit',{}).get('exit_code')!=124):
            raise RuntimeError('new terminal readback identity differs')
        save('capture',result)
        print(json.dumps(dict(state='ORIGINAL_TERMINAL_124_CAPTURED',task_id=TASK,
              worker_exit_present=result['worker_exit'] is not None,scientific_acceptance=False)))
        return 0
    except Exception as error:
        print(json.dumps(dict(state='HOLD_NO_LATER_REMOTE_OR_REPLAY',error_type=type(error).__name__,error=str(error))))
        return 2
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)


if __name__=='__main__':
    raise SystemExit(main())
