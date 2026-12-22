"""One exact continuation after the original CLI failed before acquiring its state lock."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq6_parent_once_20261020_r2 as original

BASE=original.LOCAL/'logs/stage1_v10k_seq6_parent_prequeue_permission_continuation_20261020_r3'

def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')

def run():
    result=original.load('submission_seq6_result')
    if not (result['returncode']==1 and result['stdout']==''
            and 'with deps.state_lock()' in result['stderr']
            and 'path.touch()' in result['stderr']
            and "PermissionError: [Errno 13] Permission denied:" in result['stderr']
            and 'scheduleurm\\\\state\\\\.lock' in result['stderr']):
        raise RuntimeError('not the exact proven pre-state-lock permission failure')
    prepared=original.load('prepared');item=prepared['tasks'][0]
    if prepared['tasks']!=[original.task(6,item['allowed_nodes'])]:
        raise RuntimeError('sole original prepared seq6 command differs')
    original.require_new_family()
    archive=original.records.STATE/'queue_archive.jsonl'
    if archive.is_file():
        with archive.open(encoding='utf-8') as stream:
            for line in stream:
                if original.PREFIX in line or original.NEW in line:
                    raise RuntimeError('seq6 family already has an archived task; reconcile only')
    save('intent',dict(state='CONSUMED_AFTER_PROVEN_PRE_QUEUE_PERMISSION_FAILURE',
        predecessor_result=str(original.BASE)+'.submission_seq6_result.json',
        original_command=item,old_controller_not_replayed=True,original_queue_task_found=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(original.records.STATE),
        SCHEDULEURM_NODES_FILE=str(original.records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in original.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    try:
        reply=subprocess.run(item['argv'],cwd=original.LOCAL,env=environment,capture_output=True,text=True,timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('continuation outcome uncertain; reconcile only, never retry') from exc
    save('result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(ids)!=1:
        raise RuntimeError('continuation not confirmed; no subsequent action or retry')
    receipt=dict(item,state='NEW_PARENT_COMPARISON_SUBMITTED_ONLY',task_id=ids[0],scientific_acceptance=False)
    original.save('submission_seq6_receipt',receipt)
    original.save('receipts',[receipt])
    save('receipt',dict(receipt,continuation_of_prequeue_permission_failure=True))
    print(json.dumps(dict(state='SOLE_SEQ6_PARENT_COMPARISON_SUBMITTED',task_id=ids[0],scientific_acceptance=False)))

if __name__=='__main__':
    code=0
    try:run()
    except Exception as exc:
        code=2;print(json.dumps(dict(state='HOLD_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))))
    finally:
        for name in original.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
