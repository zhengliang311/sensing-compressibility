"""Read original t6698 exit and exclusively copy its five small boundary JSONs."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession,PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import pull_hpc_files_nonoverwriting as pull

LOCAL=Path(__file__).resolve().parents[2]
BASE=LOCAL/'logs/stage1b_epa_t6698_boundary_readback_20261017_r1'
OUTPUT='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage1b_epa_california_calendar_boundary_20261017_r1'
DESTINATION='logs/stage1b_epa_t6698_boundary_originals_20261017_r1'
VIEWS=('full_training','train2018_hold2019','train2018_2019_hold2020','train2018_2020_hold2021')
SOURCE=r'''
import hashlib,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node005',1004,1008):
    raise RuntimeError('EPA original exit node/account differs')
exit_path=pathlib.Path(sys.argv[1]);token=sys.argv[2];root=pathlib.Path(sys.argv[3]);views=json.loads(sys.argv[4])
if not exit_path.is_file():raise RuntimeError('original EPA scheduler exit not yet available')
if exit_path.stat().st_size>4096:raise RuntimeError('original exit exceeds small bound')
parts=exit_path.read_text().strip().split('\t')
if len(parts)!=3:raise RuntimeError('original scheduler exit format differs')
code=int(parts[0]);finished=float(parts[1]);matched=parts[2]==token
if not matched or code!=0:raise RuntimeError('original EPA exit token or success differs')
records=[]
for relative in ['complete.json']+[name+'/manifest.json' for name in views]:
    path=root/relative
    if path.stat().st_size>65536:raise RuntimeError('EPA original JSON exceeds scope')
    raw=path.read_bytes();value=json.loads(raw)
    if value.get('schema')!='stage1b_epa_california_calendar_boundary_20261017_r1':
        raise RuntimeError('EPA original schema differs')
    if relative=='complete.json' and (value.get('scheduler_task_id'),value.get('node'),value.get('state'))!=('t6698','node005','TRAINING_BOUNDARY_PUBLISHED_ONLY'):
        raise RuntimeError('EPA original completion identity differs')
    records.append(dict(relative=relative,remote_path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
print(json.dumps(dict(task_id='t6698',node='node005',uid=1004,gid=1008,
 original_exit_code=code,original_exit_identity_matches=matched,original_finished_epoch=finished,
 files=records,arrays_read=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def main():
    report=dict(state='EPA_BOUNDARY_READBACK_PENDING',scientific_acceptance=False);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        queue=json.loads(Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json').read_text())
        matches=[task for task in queue['tasks'] if task.get('id')=='t6698']
        if len(matches)!=1 or matches[0].get('node')!='node005':raise RuntimeError('exact new EPA task record unavailable')
        task=matches[0]
        save('intent',dict(state='CONSUMED_BEFORE_SESSION',task_id='t6698',originals=DESTINATION,files=5))
        keys={label:Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            command=transport.python_command(SOURCE,task['exit_status_path'],task['exit_status_token'],OUTPUT,json.dumps(VIEWS),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply=connection.node('node005',command,timeout=45)
            save('metadata_result',dict(selected_gateway=connection.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
                raise RuntimeError('EPA original metadata incomplete; no copy or further remote request')
            metadata=json.loads(reply.stdout)
            if metadata.get('task_id')!='t6698' or metadata.get('original_exit_code')!=0 or not metadata.get('original_exit_identity_matches') or len(metadata.get('files',[]))!=5:
                raise RuntimeError('EPA original exit/copy scope differs')
            specs=[pull.make_spec(remote_path=item['remote_path'],
                local_path=DESTINATION+'/'+item['relative'].replace('/','__'),expected_sha256=item['sha256'],
                expected_bytes=item['bytes'],repo_root=LOCAL,origin='new EPA original boundary metadata') for item in metadata['files']]
            sftp=connection.sftp()
            try:
                observed=pull.remote_preflight(sftp,specs)
                pull.pull_pending(sftp,specs,observed,LOCAL)
            finally:sftp.close()
            report.update(state='ORIGINAL_EPA_BOUNDARY_JSON_COPIED_BYTE_VERIFIED_ONLY',task_id='t6698',
                selected_gateway=connection.selected_gateway,original_exit_code=0,files=5,
                bytes=sum(item['bytes'] for item in metadata['files']),destination=DESTINATION,
                arrays_or_future_payloads_copied=False)
        code=0
    except Exception as exc:
        report.update(state='HOLD_EPA_READBACK_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':sys.exit(main())
