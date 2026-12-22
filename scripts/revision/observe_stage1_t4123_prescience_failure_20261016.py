"""One exact small-log observation to distinguish t4123 pre-science rejection."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

ROOT=Path(__file__).resolve().parents[2]
BASE="logs/stage1_t4123_prescience_failure_observation_20261016_r1"
RUN="seq17_09562500_09625000_r2_direct_20261016T051219Z"
PREFIX="all4_w10_09562500_09625000_recert_r2"
SOURCE=r'''
import json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);run=sys.argv[2];prefix=sys.argv[3]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node006',1004,1008):
    raise RuntimeError('exact failure-log node/account differs')
log=pathlib.Path('/tmp/sched_t4123.log')
with log.open('rb') as stream:body=stream.read(65537)
if len(body)>65536:raise RuntimeError('small original failure log exceeds65536B')
run_path=root/'.scheduleurm_runs/stage1_v10k'/run
claim_path=root/'.scheduleurm_claims/stage1_v10k'/prefix
canonical=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
if not root.is_dir() or not canonical.is_dir():
    raise RuntimeError('shared root/result directory unavailable; absence cannot be established')
outputs=sorted(str(p.relative_to(root)) for p in canonical.glob(prefix+'.*'))
print(json.dumps(dict(task_id='t4123',node='node006',uid=os.getuid(),gid=os.getgid(),
 run_id=run,prefix=prefix,interval=[.95625,.9625],captured_at_epoch=time.time(),
 original_log_path=str(log),original_log_bytes=len(body),original_log=body.decode('utf-8','replace'),
 exact_run_directory_present=run_path.exists(),exact_claim_directory_present=claim_path.exists(),
 exact_canonical_names=outputs,old_pid424823_present=pathlib.Path('/proc/424823').exists(),
 scientific_contents_read=False),sort_keys=True))
'''


def save(label,value):
    with (ROOT/(BASE+'.'+label+'.json')).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def run_once():
    if Path.cwd().resolve()!=ROOT.resolve():raise RuntimeError('canonical cwd required')
    queue=json.loads(access.QUEUE_PATH.read_text())
    task=next(t for t in queue['tasks'] if t['id']=='t4123')
    if (task['status'],task['node'],task.get('exit_code'),task.get('max_auto_retry'))!=('failed','node006',1,0):
        raise RuntimeError('exact terminal original task differs')
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',task_id='t4123',run_id=RUN,
      scope='ONE_NEW_ORIGINAL_SMALL_FAILURE_LOG_AND_EXACT_SCIENCE_IDENTITY_ABSENCE',scientific_execution=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with access.KeyObservationSession(keys) as session:
        reply=session.node('node006',access.transport.python_command(SOURCE,access.ROOT,RUN,PREFIX,
          environment={'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1'}),timeout=60)
        save('result',dict(selected_gateway=session.selected_gateway,stdout=reply.stdout,
                          stderr=reply.stderr,returncode=reply.returncode))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>131072:
            raise RuntimeError('original failure observation incomplete; stop all remote action')
        facts=json.loads(reply.stdout)
    if (facts.get('task_id'),facts.get('node'),facts.get('uid'),facts.get('gid'),facts.get('run_id'),
        facts.get('prefix'),facts.get('interval'))!=('t4123','node006',1004,1008,RUN,PREFIX,[.95625,.9625]):
        raise RuntimeError('original failure observation identity differs')
    log=facts['original_log']
    expected=('stage1_v10k_seq17_half2_direct_worker_20261016.py','fresh_target_admission',
              'measured_resource_snapshot','selected CPUs are too busy')
    absent=(facts['exact_run_directory_present'] is False and facts['exact_claim_directory_present'] is False
            and facts['exact_canonical_names']==[] and facts['old_pid424823_present'] is False)
    proof=dict(state='PASS_ORIGINAL_LOG_PRE_SCIENCE_RESOURCE_REJECTION' if absent and all(s in log for s in expected)
               else 'HOLD_ORIGINAL_FAILURE_NOT_QUALIFIED',task_id='t4123',node='node006',run_id=RUN,
      prefix=PREFIX,interval=[.95625,.9625],original_log_bytes=facts['original_log_bytes'],
      retained_result=BASE+'.result.json',exact_run_claim_canonical_absent=absent,
      scientific_solver_started=False if absent and all(s in log for s in expected) else 'UNOBSERVED',
      evidence_kind='Complete bounded original log in retained Result, not copied-byte-verified files',
      scientific_acceptance=False,original_task_and_consumer='CONSUMED_RETIRED_NO_REPLAY')
    save('qualification',proof)
    return proof,0 if proof['state'].startswith('PASS_') else 2


if __name__=='__main__':
    code=2
    try:
        report,code=run_once();print(json.dumps(report,sort_keys=True))
    except Exception as exc:
        report=dict(state='HOLD_NEW_FAILURE_OBSERVATION_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
        try:save('disposition',report)
        except FileExistsError:pass
        print(json.dumps(report,sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
