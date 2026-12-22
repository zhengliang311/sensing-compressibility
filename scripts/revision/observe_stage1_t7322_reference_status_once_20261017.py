"""One exact read-only t7322 status capture; no initial-chain or science execution."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1_t7322_current_status_20261017_r1'
RUN = 't4124_reference_postsolve_20261017_20261017T064059Z'
REMOTE = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007'
SOURCE = r'''
import datetime,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);run_id=sys.argv[2]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
    raise RuntimeError('exact t7322 node/account differs')
run=root/'.scheduleurm_runs/stage1_v10k_reference'/run_id
def metadata(path,required=False):
    if not path.is_file():
        if required:raise RuntimeError('required t7322 runtime metadata absent: '+path.name)
        return None
    with path.open('rb') as stream:raw=stream.read(65537)
    if not 0<len(raw)<=65536:raise RuntimeError('t7322 metadata exceeds original small bound')
    record=json.loads(raw)
    expected=dict(scheduler_task_id='t7322',node='node003',run_id=run_id,
        prefix='t4124_reference_postsolve_20261017_r2',interval=[.95625,.9625],reference_only=True)
    if any(record.get(key)!=value for key,value in expected.items()):
        raise RuntimeError('t7322 actual runtime identity differs: '+path.name)
    return {key:value for key,value in record.items() if key not in ('compute_chain','admission')}
receipt=metadata(run/'receipt.json',True)
exit_record=metadata(run/'exit.json')
solver=metadata(run/'solver.json',True)
names=sorted(run.glob('heartbeat_*.json'))
latest=metadata(names[-1],True) if names else None
tails={}
for name in ('solver.stdout.log','solver.stderr.log'):
    with (run/name).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));raw=stream.read(2048)
    tails[name]=dict(bytes=size,tail=raw.decode('utf-8','replace'))
result=dict(task_id='t7322',node='node003',uid=1004,gid=1008,run_id=run_id,
    captured_at_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),receipt=receipt,
    exit=exit_record,solver=solver,heartbeat_count=len(names),latest_heartbeat=latest,tails=tails,
    arrays_or_science_read=False,initial_process_or_resource_chain_checked=False,scientific_acceptance=False)
encoded=json.dumps(result,sort_keys=True)
if len(encoded.encode())>65536:raise RuntimeError('t7322 status response exceeds bound')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def main():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    queue = json.loads(Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json').read_text())
    tasks = [item for item in queue['tasks'] if item.get('id') == 't7322']
    if (len(tasks) != 1 or tasks[0].get('parent_id') != 't7280'
            or tasks[0].get('node') != 'node003' or tasks[0].get('status') != 'running'
            or tasks[0].get('signature') != 'sensing-compressibility/t4124-postsolve-interval-reference-20261017-r2'
            or tasks[0].get('cwd') != REMOTE or RUN not in tasks[0].get('cmd', '')):
        raise RuntimeError('exact current t7322 running retry identity required before consumption')
    save('intent', dict(task='t7322', parent='t7280', node='node003', run_id=RUN,
        scope='one exact receipt/exit/solver/latest heartbeat/count and two2048B tails only', consumed=True))
    keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with KeyObservationSession(keys) as session:
        result = session.node('node003', transport.python_command(SOURCE, REMOTE, RUN,
            environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=result.returncode,
                           stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
            raise RuntimeError('t7322 selected request incomplete; no further remote action or replay')
        observed = json.loads(result.stdout)
        save('capture', observed)
        print(json.dumps(observed, sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
