"""First small original from the sole seq6 parent-comparison receipt."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq6_parent_once_20261020_r2 as dispatch

BASE=dispatch.LOCAL/"logs/stage1_v10k_seq6_parent_readback_20261020_r2"
DESTINATION=dispatch.LOCAL/"logs/stage1_v10k_seq6_parent_originals_20261020_r2"
SOURCE=r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output=sys.argv[1:7]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('seq6 original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('seq6 original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('seq6 original launch token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,sequence=6,uid=1004,gid=1008,
    original_exit=raw.decode(),original_exit_code=code,original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='SEQ6_PARENT_FAILED_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(65537)
    if not 0<len(body)<=65536:raise RuntimeError('seq6 original complete missing/oversized')
    value=json.loads(body)
    expected=dict(schema='stage1_v10k_seq6_parent_reconciliation_20261020_r2',sequence=6,
        state='SEQ6_PARENT_SCALAR_COMPARISON_COMPLETE_PENDING_INDEPENDENT_ACCEPTANCE',
        scheduler_task_id=task,node=node,uid=1004,gid=1008)
    if any(value.get(key)!=want for key,want in expected.items()):raise RuntimeError('seq6 original identity differs')
    report.update(state='SEQ6_PARENT_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),
        data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>131072:raise RuntimeError('seq6 response exceeds128KiB')
print(encoded)
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def candidate():
    receipts,prepared=dispatch.load('receipts'),dispatch.load('prepared')
    if (len(receipts)!=1 or receipts[0].get('sequence')!=6 or re.fullmatch(r't\d+',receipts[0].get('task_id','')) is None
            or prepared.get('state')!='ONE_FIXED_SEQ6_PARENT_COMPARISON_PREPARED_NOT_SUBMITTED'
            or len(prepared.get('tasks',[]))!=1):raise RuntimeError('sole seq6 receipt and preparation required')
    receipt,original=receipts[0],prepared['tasks'][0]
    if (original!=dispatch.task(6,original['allowed_nodes'])
            or any(receipt.get(key)!=value for key,value in original.items())
            or receipt.get('state')!='NEW_PARENT_COMPARISON_SUBMITTED_ONLY'):
        raise RuntimeError('sole seq6 prepared command/receipt differs')
    task=dispatch.records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if (task.get('cmd'),task.get('cwd'),task.get('signature'))!=(original['command'],dispatch.ROOT,original['signature']):
        raise RuntimeError('seq6 original queue command differs')
    if task.get('status') not in ('done','failed'):return None
    if task.get('node') not in original['allowed_nodes'] or any(not task.get(key) for key in ('exit_status_path','exit_status_token','log_path')):
        raise RuntimeError('seq6 original launch identity missing')
    return receipt,task


def run():
    if Path.cwd().resolve()!=dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and unused seq6 original destination required')
    selected=candidate()
    if selected is None:return dict(state='SEQ6_NOT_TERMINAL_NO_INTENT_NO_SESSION',scientific_acceptance=False)
    receipt,task=selected
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',task_id=task['id'],node=task['node'],sequence=6,
        complete_bytes_max=65536,failed_log_tail_bytes_max=4096,arrays_read=False,new_hashes=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with dispatch.KeyObservationSession(keys) as session:
        command=dispatch.transport.python_command(SOURCE,task['node'],task['id'],task['exit_status_path'],
            task['exit_status_token'],task['log_path'],receipt['output'],environment={'PYTHONDONTWRITEBYTECODE':'1'})
        reply=session.node(task['node'],command,timeout=35)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>131072:
            raise RuntimeError('seq6 selected request incomplete; no replay')
        observed=json.loads(reply.stdout)
    if (observed.get('task_id'),observed.get('node'),observed.get('sequence'),observed.get('uid'),observed.get('gid'),
            observed.get('original_exit_identity_matches'),observed.get('arrays_read'))!=(task['id'],task['node'],6,1004,1008,True,False):
        raise RuntimeError('seq6 retained original scope differs')
    if observed['original_exit_code']:
        save('failure',observed);raise RuntimeError('seq6 original exit nonzero; preserve failure, no replay')
    if observed.get('state')!='SEQ6_PARENT_SMALL_ORIGINAL_CAPTURED_ONLY':raise RuntimeError('seq6 original state differs')
    body=base64.b64decode(observed['data_base64'],validate=True)
    if not 0<len(body)<=65536 or len(body)!=observed['bytes'] or observed['remote_path']!=receipt['output']+'/complete.json':
        raise RuntimeError('seq6 original path or length differs')
    DESTINATION.mkdir()
    path=DESTINATION/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('seq6 first original copy differs')
    report=dict(state='SEQ6_FIRST_SMALL_ORIGINAL_COPIED_PENDING_ACCEPTANCE',task_id=task['id'],node=task['node'],
        bytes=len(body),first_copy_bytes_compared=True,local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\','/'),
        arrays_read=False,new_hashes=False,scientific_acceptance=False)
    save('disposition',report);return report


if __name__=='__main__':
    code=2
    try:
        if sys.argv[1:]!=['--execute']:raise RuntimeError('explicit execute required')
        report=run();code=0
    except Exception as exc:
        report=dict(state='HOLD_SEQ6_READBACK_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
        save('failure_disposition',report)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));sys.exit(code)
