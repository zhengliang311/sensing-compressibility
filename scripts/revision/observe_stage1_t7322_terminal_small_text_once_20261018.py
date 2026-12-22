"""One exact terminal-only small-text capture for the current t7322 reference."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
REMOTE_ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007'
BASE = ROOT / 'logs/stage1_t7322_terminal_small_text_observation_20261018_r1'
TASK = 't7322'
NODE = 'node003'
RUN = 't4124_reference_postsolve_20261017_20261017T064059Z'
PREFIX = 't4124_reference_postsolve_20261017_r2'
SIGNATURE = 'sensing-compressibility/t4124-postsolve-interval-reference-20261017-r2'
QUEUE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
SOURCE = r'''
import json,os,pathlib,socket,sys
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run_id='t4124_reference_postsolve_20261017_20261017T064059Z'
prefix='t4124_reference_postsolve_20261017_r2'
report=dict(state='NEW_T7322_TERMINAL_TEXT_CAPTURE_INCOMPLETE',capture_complete=False,
    task_id='t7322',node='node003',uid=os.getuid(),gid=os.getgid(),run_id=run_id,prefix=prefix,
    scientific_execution=False,scientific_acceptance=False,arrays_or_source_bodies_read=False)
def complete_text(path,limit):
    try:
        with path.open('rb') as stream:body=stream.read(limit+1)
    except FileNotFoundError:
        return dict(exists=False,size_bytes=None,complete_text=False,text=None)
    if len(body)>limit:raise RuntimeError('fixed terminal text exceeds bound: '+path.name)
    return dict(exists=True,size_bytes=len(body),complete_text=True,text=body.decode('utf-8'))
try:
    if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
        raise RuntimeError('new terminal target node/account differs')
    exit_path=pathlib.Path(sys.argv[1]);token=sys.argv[2]
    if not str(exit_path).startswith('/tmp/scheduleurm_exit_t7322_') or exit_path.suffix!='.status':
        raise RuntimeError('current scheduler original-exit path differs')
    # Original scheduler exit is the first read.  No run files are read if its
    # three-field structure or actual launch identity fails.
    original=complete_text(exit_path,4096)
    if not original['exists']:raise RuntimeError('current original scheduler exit is absent')
    fields=original['text'].strip().split('\t')
    if len(fields)!=3 or fields[2]!=token:
        raise RuntimeError('current original scheduler exit structure or identity differs')
    report['original_scheduler_exit']=dict(path=str(exit_path),size_bytes=original['size_bytes'],
        original_exit_code=int(fields[0]),original_finished_epoch=float(fields[1]),
        original_exit_identity_matches=True,three_original_fields_read=True)
    run=root/'.scheduleurm_runs/stage1_v10k_reference'/run_id
    staged=run/'staging'/prefix
    report['run_exit_json']=complete_text(run/'exit.json',65536)
    report['staging_summary_json']=complete_text(staged.with_suffix('.json'),65536)
    report['solver_stderr']=complete_text(run/'solver.stderr.log',16384)
    report['gnu_time']=complete_text(pathlib.Path(str(staged)+'.time.txt'),8192)
    stdout=run/'solver.stdout.log'
    try:
        with stdout.open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
        report['solver_stdout']=dict(exists=True,size_bytes=size,tail_limit_bytes=2048,
            tail_truncated=size>2048,text=body.decode('utf-8','replace'))
    except FileNotFoundError:
        report['solver_stdout']=dict(exists=False,size_bytes=None,tail_limit_bytes=2048,text=None)
    report.update(state='NEW_T7322_TERMINAL_SMALL_TEXT_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE',
        capture_complete=True)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>65536:
    report=dict(state='NEW_T7322_TERMINAL_RESPONSE_OVERSIZE_HOLD',capture_complete=False,
        task_id='t7322',node='node003',uid=os.getuid(),gid=os.getgid(),run_id=run_id,prefix=prefix,
        scientific_execution=False,scientific_acceptance=False,output_limit_bytes=65536)
    encoded=json.dumps(report,sort_keys=True)
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def main():
    report = dict(state='NEW_T7322_TERMINAL_CAPTURE_PENDING', scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical project cwd required')
        queue = json.loads(QUEUE.read_text())
        matches = [task for task in queue['tasks'] if task.get('id') == TASK]
        if len(matches) != 1:
            raise RuntimeError('current exact t7322 queue identity missing')
        task = matches[0]
        if (task.get('status'), task.get('node'), task.get('signature'), task.get('exit_code')) != (
                'failed', NODE, SIGNATURE, 1):
            raise RuntimeError('current t7322 terminal node/signature/state differs')
        if '--run-id ' + RUN not in task.get('cmd', ''):
            raise RuntimeError('current t7322 command is not bound to the fixed reference run')
        path, token = task.get('exit_status_path'), task.get('exit_status_token')
        if (not isinstance(path, str) or not path.startswith('/tmp/scheduleurm_exit_t7322_')
                or not path.endswith('.status') or not isinstance(token, str) or not token):
            raise RuntimeError('current t7322 original-exit identity unavailable')
        save('intent', dict(state='NEW_EXACT_TERMINAL_TEXT_READ_CONSUMED_BEFORE_SESSION',
            task_id=TASK, node=NODE, run_id=RUN, prefix=PREFIX,
            scope='scheduler exit first, fixed run exit/summary/stderr/time and2048B stdout tail only'))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as session:
            result = session.node(NODE, transport.python_command(SOURCE, path, token,
                environment={'PYTHONDONTWRITEBYTECODE':'1'}), timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway, stdout=result.stdout,
                               stderr=result.stderr, returncode=result.returncode))
            if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
                raise RuntimeError('new terminal capture incomplete; stop all remote action without replay')
            observed = json.loads(result.stdout)
            exact = dict(task_id=TASK, node=NODE, uid=1004, gid=1008, run_id=RUN,
                         prefix=PREFIX, capture_complete=True, scientific_acceptance=False)
            if any(observed.get(key) != value for key, value in exact.items()):
                raise RuntimeError('new terminal capture identity or completeness differs')
            report.update(state='NEW_T7322_TERMINAL_SMALL_TEXT_OBSERVED_ONLY',
                selected_gateway=session.selected_gateway, observation=observed,
                original_result_evidence='Retained bounded text in Result, not copied-byte-verified files')
        code = 0
    except Exception as exc:
        report.update(state='HOLD_T7322_TERMINAL_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
