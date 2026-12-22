"""First two small originals bound to real exit0, independent of stale cache."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_three_fixed_validation_matched_controls_once_20261105_r1 as dispatch

NAME='stage1b_two_confirmed_controls_collection_20261105_r1'
BASE=dispatch.LOCAL/'logs'/NAME
TARGETS=(('eea_l0','t28741','node003'),('tamu_load_l0','t28743','node005'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:json.dump(value,stream,sort_keys=True);stream.write('\n')


def main():
    code=2;reports=[]
    try:
        if Path.cwd().resolve()!=dispatch.LOCAL.resolve():raise RuntimeError('canonical cwd required')
        dispatch.require_reviews('controls')
        proof=dispatch.read('logs/stage1b_three_control_exits_20261105_r1.capture.json')
        tasks=dispatch.records.exact_queue_records([x[1] for x in TARGETS]);bound=[]
        for case,task_id,node in TARGETS:
            task=tasks[task_id];item=dispatch.descriptor('controls',case,node)
            receipt=dispatch.read(Path(str(dispatch.BASE)+'.controls.'+case+'.submission_receipt.json').relative_to(dispatch.LOCAL))
            if receipt!=dict(item,state='NEW_VALIDATION_MATCHED_CONTROLS_SUBMITTED_NOT_ACCEPTED',task_id=task_id,scientific_acceptance=False):raise RuntimeError('original two-case receipt differs')
            if any(task.get(k)!=v for k,v in dict(id=task_id,node=node,cmd=item['command'],signature=item['signature'],cwd=item['cwd']).items()):raise RuntimeError('actual original task binding differs')
            row=next(r for r in proof['rows'] if r['task_id']==task_id)
            raw=dispatch.read('logs/stage1b_three_control_exits_20261105_r1.'+task_id+'.result.json')
            fields=row['original_exit'].strip().split('\t')
            if (raw['returncode'] or raw['stderr'] or json.loads(raw['stdout'])!={k:v for k,v in row.items() if k!='case'}
                    or (row['case'],row['node'],row['exit_present'],row['exit_code'],row['token_matches'],row['capture_complete'])!=(case,node,True,0,True,True)
                    or len(fields)!=3 or fields[0]!='0' or fields[2]!=task.get('exit_status_token')
                    or task.get('log_path')!='/tmp/sched_'+task_id+'.log'
                    or not str(task.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task_id+'_')):
                raise RuntimeError('complete real exit0 proof differs')
            bound.append((case,task_id,node,task,item))
        save('intent',dict(tasks=[r[1] for r in TARGETS],scope='FIRST_TWO_SMALL_ORIGINALS_ONLY',stale_scheduler_state_not_rewritten=True))
        with dispatch.access.KeyObservationSession(dispatch.protocol.keys()) as session:
            for case,task_id,node,task,item in bound:
                wanted=dict(schema=dispatch.NAME,scheduler_task_id=task_id,case=case,node=node,uid=1004,gid=1008)
                command=dispatch.access.transport.python_command(dispatch.protocol.SMALL_SOURCE,node,task_id,task['exit_status_path'],task['exit_status_token'],task['log_path'],item['output'],'0',json.dumps(wanted),environment=dispatch.ENV)
                reply=session.node(node,command,timeout=35)
                save(task_id+'.result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
                if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('first original selected request incomplete; no later request/replay')
                value=json.loads(reply.stdout)
                if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(task_id,node,0,True):raise RuntimeError('first original exit proof differs')
                body=base64.b64decode(value['data_base64'],validate=True)
                if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('first original byte count differs')
                original=json.loads(body)
                if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()):raise RuntimeError('first original identity differs')
                path=dispatch.LOCAL/'logs'/(dispatch.NAME+'_originals')/'controls'/case/'complete.json';path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as stream:stream.write(body)
                if path.read_bytes()!=body:raise RuntimeError('first original bytes differ')
                report=dict(state='NEW_VALIDATION_MATCHED_CONTROLS_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',family='controls',case=case,task_id=task_id,original=path.relative_to(dispatch.LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True,scientific_acceptance=False)
                dispatch.save('controls.'+case+'.first_copy',report);reports.append(report)
        report=dict(state='TWO_FIRST_ORIGINALS_COLLECTED_NOT_YET_ACCEPTED',reports=reports);save('disposition',report);code=0
    except Exception as exc:report=dict(state='HOLD_NO_LATER_REMOTE_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),retained_first_copies=reports)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
