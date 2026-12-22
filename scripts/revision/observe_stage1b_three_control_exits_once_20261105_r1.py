"""One fresh three-task small exit/log snapshot when scheduler cache is old."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_three_fixed_validation_matched_controls_once_20261105_r1 as dispatch

NAME='stage1b_three_control_exits_20261105_r1'
BASE=dispatch.LOCAL/'logs'/NAME
TASKS=(('eea_l0','t28741','node003'),('webtris_l0','t28742','node004'),('tamu_load_l0','t28743','node005'))
SOURCE=r'''
import json,math,os,pathlib,socket,sys,time
node,task,exit_path,token,log_path=sys.argv[1:6]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('exact control node/account differs')
row=dict(task_id=task,node=node,uid=1004,gid=1008,capture_complete=False,exit_present=False,arrays_read=False)
path=pathlib.Path(exit_path)
try:
 with path.open('rb') as stream:body=stream.read(4097)
except FileNotFoundError:body=None
if body is not None:
 if not 0<len(body)<=4096:raise RuntimeError('original control exit exceeds bound')
 fields=body.decode().strip().split(chr(9))
 if len(fields)!=3 or fields[2]!=token or not math.isfinite(float(fields[1])):raise RuntimeError('original control exit/token differs')
 row.update(exit_present=True,exit_code=int(fields[0]),finished_at_epoch=float(fields[1]),token_matches=True,original_exit=body.decode())
try:
 with pathlib.Path(log_path).open('rb') as stream:
  stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
 row.update(log_bytes=size,log_tail=body.decode('utf-8','replace'))
except FileNotFoundError:row.update(log_bytes=None,log_tail='')
row.update(capture_complete=True,observed_at_epoch=time.time());print(json.dumps(row,sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,sort_keys=True);stream.write('\n')


def main():
    code=2;rows=[]
    try:
        if Path.cwd().resolve()!=dispatch.LOCAL.resolve():raise RuntimeError('canonical cwd required')
        tasks=dispatch.records.exact_queue_records([x[1] for x in TASKS]);bindings=[]
        for case,task_id,node in TASKS:
            task=tasks[task_id];receipt=dispatch.read(Path(str(dispatch.BASE)+'.controls.'+case+'.submission_receipt.json').relative_to(dispatch.LOCAL))
            expected=dict(id=task_id,node=node,signature=receipt['signature'],cmd=receipt['command'],cwd=receipt['cwd'])
            if any(task.get(k)!=v for k,v in expected.items()) or task.get('log_path')!='/tmp/sched_'+task_id+'.log' or not str(task.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task_id+'_') or not task.get('exit_status_token'):
                raise RuntimeError('actual sole control identity/path/token differs')
            bindings.append((case,task_id,node,task))
        save('intent',dict(tasks=[x[1] for x in TASKS],scope='ORIGINAL4096B_EXIT_AND2048B_LOG_ONLY',scientific_execution=False))
        with dispatch.access.KeyObservationSession(dispatch.protocol.keys()) as session:
            for case,task_id,node,task in bindings:
                command=dispatch.access.transport.python_command(SOURCE,node,task_id,task['exit_status_path'],task['exit_status_token'],task['log_path'],environment=dispatch.ENV)
                reply=session.node(node,command,timeout=35)
                save(task_id+'.result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode())>16384:raise RuntimeError('selected exit observation incomplete; no later request/replay')
                value=json.loads(reply.stdout)
                if (value.get('task_id'),value.get('node'),value.get('capture_complete'))!=(task_id,node,True):raise RuntimeError('exact control exit capture differs')
                rows.append(dict(case=case,**value))
        report=dict(state='THREE_NEW_CONTROL_EXIT_SNAPSHOTS_ONLY',rows=rows,scientific_acceptance=False);save('capture',report);code=0
    except Exception as exc:report=dict(state='HOLD_NO_LATER_REMOTE_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),retained_rows=rows)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
