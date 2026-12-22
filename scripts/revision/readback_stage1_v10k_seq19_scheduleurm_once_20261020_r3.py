"""First original terminal records of the sole fixed seq19 Scheduleurm task."""
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq19_scheduleurm_once_20261020_r3 as dispatch

BASE=dispatch.LOCAL/'logs/stage1_v10k_seq19_terminal_readback_20261020_r3'
DESTINATION=dispatch.LOCAL/'logs/stage1_v10k_seq19_terminal_originals_20261020_r3'
SOURCE=r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,root,run,prefix=sys.argv[1:9];root=pathlib.Path(root)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq19 original node/account differs')
def small(path,limit,empty=False):
    with pathlib.Path(path).open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit or (not body and not empty):raise RuntimeError('seq19 original small file missing/oversized')
    return body
raw=small(exit_path,4096);fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('seq19 original exit token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,sequence=19,uid=1004,gid=1008,original_exit_code=code,
    original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False,new_hashes=False)
directory=root/'.scheduleurm_runs/stage1_v10k'/run
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='SEQ19_FAILED_ORIGINAL_EXIT_ONLY',log_tail=tail.decode('utf-8','replace'),log_bytes=size)
else:
    canonical=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'/prefix
    files=[(directory/'exit.json','run_exit.json'),(directory/'published.json','run_published.json'),
        (root/'.scheduleurm_claims/stage1_v10k'/prefix/'complete.json','claim_complete.json'),
        (canonical.with_suffix('.json'),'canonical.json'),(pathlib.Path(str(canonical)+'.time.txt'),'canonical.time.txt'),
        (directory/'solver.stdout.log','solver.stdout.log'),(directory/'solver.stderr.log','solver.stderr.log')]
    originals=[];total=0
    for path,name in files:
        body=small(path,65536,empty=name=='solver.stderr.log');total+=len(body)
        if name in ('run_exit.json','run_published.json','claim_complete.json'):
            value=json.loads(body)
            expected=dict(execution_protocol='scheduleurm_fixed_first_child19_20261020_r3',scheduler_task_id=task,
                run_id=run,node=node,sequence=19,child_index=1,prefix=prefix,interval=[1.,1.00625],tol=1e-9,residual_gate=1e-7)
            if any(value.get(key)!=want for key,want in expected.items()):raise RuntimeError('seq19 original scientific identity differs')
        originals.append(dict(name=name,remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii')))
    if total>360448:raise RuntimeError('seq19 original aggregate exceeds bound')
    report.update(state='SEQ19_SEVEN_SMALL_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE',originals=originals,original_bytes=total)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>524288:raise RuntimeError('seq19 original response exceeds512KiB')
print(encoded)
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def candidate():
    receipt,prepared=dispatch.load('receipt'),dispatch.load('prepared')
    if (receipt.get('state')!='SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED'
            or re.fullmatch(r't\d+',receipt.get('task_id','')) is None
            or any(receipt.get(key)!=value for key,value in prepared.items() if key!='state')
            or prepared.get('state')!='SEQ19_PREPARED_NOT_SUBMITTED'
            or prepared.get('command')!=dispatch.phase_command(prepared['run_id'])):
        raise RuntimeError('sole actual seq19 prepared command/receipt required')
    task=dispatch.records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if (task.get('signature'),task.get('cmd'),task.get('cwd'))!=(dispatch.SIGNATURE,prepared['command'],dispatch.ROOT):
        raise RuntimeError('seq19 original queue command differs')
    if task.get('status') not in ('done','failed'):return None
    if task.get('node') not in prepared['allowed_nodes'] or any(not task.get(key) for key in ('exit_status_path','exit_status_token','log_path')):
        raise RuntimeError('seq19 terminal original launch identity missing')
    return receipt,task


def run():
    if Path.cwd().resolve()!=dispatch.LOCAL.resolve() or DESTINATION.exists():raise RuntimeError('canonical cwd and unused seq19 original destination required')
    selected=candidate()
    if selected is None:return dict(state='SEQ19_NOT_TERMINAL_NO_INTENT_NO_SESSION',scientific_acceptance=False)
    receipt,task=selected
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',task_id=task['id'],node=task['node'],run_id=receipt['run_id'],
        success_files=7,bytes_per_file_max=65536,failed_log_tail_bytes_max=4096,arrays_read=False,new_hashes=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        command=dispatch.access.transport.python_command(SOURCE,task['node'],task['id'],task['exit_status_path'],task['exit_status_token'],
            task['log_path'],dispatch.ROOT,receipt['run_id'],dispatch.PREFIX,environment={'PYTHONDONTWRITEBYTECODE':'1'})
        reply=session.node(task['node'],command,timeout=45)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>524288:raise RuntimeError('seq19 selected request incomplete; no replay')
        observed=json.loads(reply.stdout)
    if (observed.get('task_id'),observed.get('node'),observed.get('sequence'),observed.get('uid'),observed.get('gid'),
            observed.get('original_exit_identity_matches'),observed.get('arrays_read'),observed.get('new_hashes'))!=(task['id'],task['node'],19,1004,1008,True,False,False):
        raise RuntimeError('seq19 retained original capture differs')
    if observed['original_exit_code']:
        save('failure',observed);raise RuntimeError('seq19 original exit nonzero; preserve failure, no replay')
    if observed.get('state')!='SEQ19_SEVEN_SMALL_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE':raise RuntimeError('seq19 original state differs')
    expected=['run_exit.json','run_published.json','claim_complete.json','canonical.json','canonical.time.txt','solver.stdout.log','solver.stderr.log']
    if [item['name'] for item in observed['originals']]!=expected:raise RuntimeError('exact seven seq19 originals required')
    DESTINATION.mkdir();copied=[]
    for item in observed['originals']:
        body=base64.b64decode(item['data_base64'],validate=True)
        if len(body)!=item['bytes'] or len(body)>65536:raise RuntimeError('seq19 retained original bytes differ')
        path=DESTINATION/item['name']
        with path.open('xb') as stream:stream.write(body)
        if path.read_bytes()!=body:raise RuntimeError('seq19 first copy bytes differ')
        copied.append(dict(name=item['name'],remote_path=item['remote_path'],bytes=len(body),first_copy_bytes_compared=True))
    report=dict(state='SEQ19_SEVEN_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE',task_id=task['id'],node=task['node'],
        files=copied,bytes=sum(row['bytes'] for row in copied),arrays_read=False,new_hashes=False,scientific_acceptance=False)
    save('disposition',report);return report


if __name__=='__main__':
    code=2
    try:
        if sys.argv[1:]!=['--execute']:raise RuntimeError('explicit execute required')
        report=run();code=0
    except Exception as exc:
        report=dict(state='HOLD_SEQ19_READBACK_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc));save('failure_disposition',report)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));sys.exit(code)
