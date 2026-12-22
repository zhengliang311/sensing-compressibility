"""One exact t4124 terminal small-log read, without science or initial-chain checks."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

ROOT=Path(__file__).resolve().parents[2]
BASE="logs/stage1_t4124_terminal_observation_20261017_r1"
RUN="seq17_09562500_09625000_r2_freshcore_20261016T064331Z"
PREFIX="all4_w10_09562500_09625000_recert_r2"
SOURCE=r'''
import json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);run_id=sys.argv[2];prefix=sys.argv[3]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node004',1004,1008):
    raise RuntimeError('terminal exact node/account differs')
run=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(scheduler_task_id='t4124',node='node004',sequence=17,half=2,
 run_id=run_id,prefix=prefix,interval=[.95625,.9625],tol=1e-9,residual_gate=1e-7,
 execution_protocol='scheduleurm_direct_seq17_half2_freshcore_v1')
def small(path,limit=65536,required=True):
    try:
        with path.open('rb') as stream:body=stream.read(limit+1)
    except FileNotFoundError:
        if required:raise RuntimeError('required terminal small file absent: '+path.name)
        return None
    if len(body)>limit:raise RuntimeError('terminal small-file bound exceeded: '+path.name)
    return body.decode('utf-8','replace')
records={}
for name in ('receipt.json','exit.json'):
    record=json.loads(small(run/name))
    if any(record.get(k)!=v for k,v in expected.items()):raise RuntimeError('terminal identity differs: '+name)
    records[name]=record
heartbeats=sorted(run.glob('heartbeat_*.json'))
latest=None
if heartbeats:
    hb=json.loads(small(heartbeats[-1]))
    if any(hb.get(k)!=v for k,v in expected.items()):raise RuntimeError('latest heartbeat identity differs')
    latest={k:hb.get(k) for k in ('scheduler_task_id','run_id','node','sequence','half','prefix','interval','at','elapsed_seconds')}
report=dict(state='ORIGINAL_SMALL_TERMINAL_RECORDS_CAPTURED_NOT_ACCEPTED',task_id='t4124',
 node='node004',uid=os.getuid(),gid=os.getgid(),run_id=run_id,prefix=prefix,interval=[.95625,.9625],
 captured_at_epoch=time.time(),records=records,heartbeat_count=len(heartbeats),latest_heartbeat_metadata=latest,
 solver_stdout=small(run/'solver.stdout.log'),solver_stderr=small(run/'solver.stderr.log'),
 gnu_time=small(run/'staging'/(prefix+'.time.txt'),8192,False),
 initial_chain_read_or_revalidated=False,array_or_npz_contents_read=False,scientific_execution=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>262144:raise RuntimeError('terminal aggregate exceeds262144B')
print(encoded)
'''


def save(label,value):
    with (ROOT/(BASE+'.'+label+'.json')).open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def run_once():
    if Path.cwd().resolve()!=ROOT.resolve():raise RuntimeError('canonical project cwd required')
    queue=json.loads(access.QUEUE_PATH.read_text())
    task=next(t for t in queue['tasks'] if t['id']=='t4124')
    if (task['status'],task.get('node'),task.get('exit_code'),task.get('max_auto_retry'))!=('failed','node004',1,0):
        raise RuntimeError('exact new terminal scheduler record differs')
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',scope='NEW_T4124_TERMINAL_SMALL_LOGS_ONLY',
      task_id='t4124',node='node004',run_id=RUN,prefix=PREFIX,interval=[.95625,.9625],scientific_execution=False))
    save('scheduler_terminal',{k:task.get(k) for k in ('id','status','node','exit_code','started_at','finished_at','max_auto_retry')})
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with access.KeyObservationSession(keys) as session:
        reply=session.node('node004',access.transport.python_command(SOURCE,access.ROOT,RUN,PREFIX,
          environment={'PYTHONDONTWRITEBYTECODE':'1','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'}),timeout=60)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                          stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>262144:
            raise RuntimeError('terminal selected-session capture incomplete; stop all remote action')
        facts=json.loads(reply.stdout)
    if (facts.get('task_id'),facts.get('node'),facts.get('uid'),facts.get('gid'),facts.get('run_id'),
        facts.get('prefix'),facts.get('interval'))!=('t4124','node004',1004,1008,RUN,PREFIX,[.95625,.9625]):
        raise RuntimeError('new terminal capture identity differs')
    save('capture',facts)
    summary=dict(state=facts['state'],task_id='t4124',node='node004',
      worker_exit=facts['records']['exit.json'],solver_stdout=facts['solver_stdout'],
      solver_stderr=facts['solver_stderr'],scientific_acceptance=False)
    return summary


if __name__=='__main__':
    code=2
    try:
        print(json.dumps(run_once(),sort_keys=True));code=0
    except Exception as exc:
        report=dict(state='HOLD_TERMINAL_OBSERVATION_NO_RECONNECT_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
        try:save('disposition',report)
        except FileExistsError:pass
        print(json.dumps(report,sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
