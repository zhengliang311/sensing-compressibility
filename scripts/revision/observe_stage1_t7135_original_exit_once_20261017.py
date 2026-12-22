"""Read only the new microfixture's original exit; do not replay its computation."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'logs/stage1_t7135_original_exit_20261017_r1'
SOURCE = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node004',1004,1008):
    raise RuntimeError('new microfixture original-exit identity differs')
path=pathlib.Path(sys.argv[1]);token=sys.argv[2]
if path.stat().st_size>4096:raise RuntimeError('original exit exceeds bound')
fields=path.read_text().strip().split('\t')
if len(fields)!=3:raise RuntimeError('original exit format differs')
matched=fields[2]==token
if not matched:raise RuntimeError('original exit identity mismatch')
print(json.dumps(dict(task_id='t7135',node='node004',uid=1004,gid=1008,
    original_exit_code=int(fields[0]),original_finished_epoch=float(fields[1]),
    original_exit_identity_matches=matched,scientific_data_read=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def main():
    report = dict(state='NEW_MICROFIXTURE_ORIGINAL_EXIT_PENDING', scientific_acceptance=False)
    code = 2
    try:
        if Path.cwd().resolve() != ROOT.resolve():
            raise RuntimeError('canonical cwd required')
        queue = json.loads(Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json').read_text())
        matches = [item for item in queue['tasks'] if item.get('id') == 't7135']
        if len(matches) != 1 or matches[0].get('node') != 'node004':
            raise RuntimeError('new fixture original task/node record missing')
        task = matches[0]
        capture = json.loads((ROOT / 'logs/stage1_t7135_supported_count_microfixture_small_log_20261017_r1.json').read_text())
        original_log = json.loads(next(block['text'] for block in capture['content'] if block['type'] == 'text'))
        failed = json.loads(original_log['tail'])
        if (original_log['id'] != 't7135' or failed['state'] != 'NEW_SUPPORTED_COUNT_FIXTURE_FAILED'
                or failed['project_scientific_data_read'] is not False
                or 'BVCreateVec' not in failed['error'] or 'Null Object' not in failed['error']):
            raise RuntimeError('retained new fixture failure differs')
        save('intent', dict(state='NEW_EXACT_EXIT_READ_CONSUMED_BEFORE_SESSION', task_id='t7135', node='node004'))
        keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with KeyObservationSession(keys) as connection:
            result = connection.node('node004', transport.python_command(SOURCE,
                task['exit_status_path'], task['exit_status_token'],
                environment={'PYTHONDONTWRITEBYTECODE':'1'}), timeout=45)
            save('result', dict(selected_gateway=connection.selected_gateway, stdout=result.stdout,
                               stderr=result.stderr, returncode=result.returncode))
            if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
                raise RuntimeError('original exit incomplete; stop all further remote action')
            observed = json.loads(result.stdout)
            if (observed['task_id'], observed['original_exit_code'], observed['original_exit_identity_matches']) != ('t7135',1,True):
                raise RuntimeError('original microfixture exit differs from expected failure')
        report.update(state='PASS_ORIGINAL_T7135_PRE_SOLVE_GETTER_FAILURE', task_id='t7135',
                      source_task='t7135', fixture_only=True, original_exit_code=1,
                      original_exit_identity_matches=True, project_scientific_data_read=False,
                      failure='supported getter requests a basis Vec unavailable before solve',
                      original_log='logs/stage1_t7135_supported_count_microfixture_small_log_20261017_r1.json',
                      original_exit_capture=str(BASE.relative_to(ROOT)) + '.result.json',
                      original_task_and_observation_retired=True)
        proof = ROOT / 'logs/stage1_t7135_supported_count_microfixture_failure_qualified_20261017_r1.json'
        with proof.open('x', encoding='utf-8') as stream:
            json.dump(report, stream, sort_keys=True)
            stream.write('\n')
        code = 0
    except Exception as exc:
        report.update(state='HOLD_ORIGINAL_EXIT_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
