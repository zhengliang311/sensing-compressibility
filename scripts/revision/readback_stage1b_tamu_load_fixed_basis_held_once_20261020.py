"""First small terminal summaries for the two sole new TAMU held tasks."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as dispatch

BASE = dispatch.LOCAL / 'logs/stage1b_tamu_load_fixed_basis_held_readback_20261020_r1'
DESTINATION = dispatch.LOCAL / 'logs/stage1b_tamu_load_fixed_basis_held_originals_20261020_r1'
SOURCE = r'''
import base64,json,os,pathlib,socket,sys
node,task,exit_path,token,log_path,output,view=sys.argv[1:8]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new TAMU held original node/account differs')
with pathlib.Path(exit_path).open('rb') as stream:raw=stream.read(4097)
if not 0<len(raw)<=4096:raise RuntimeError('new TAMU held original exit missing/oversized')
fields=raw.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!=token:raise RuntimeError('new TAMU held original scheduler token differs')
code=int(fields[0]);report=dict(task_id=task,node=node,view=view,uid=1004,gid=1008,original_exit_code=code,original_exit=raw.decode(),original_exit_identity_matches=True,arrays_read=False)
if code:
    with pathlib.Path(log_path).open('rb') as stream:
        stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-4096));tail=stream.read(4096)
    report.update(state='FAILED_NEW_TAMU_HELD_ORIGINAL_EXIT_ONLY',log_bytes=size,log_tail=tail.decode('utf-8','replace'))
else:
    path=pathlib.Path(output)/'complete.json'
    with path.open('rb') as stream:body=stream.read(16385)
    if not 0<len(body)<=16384:raise RuntimeError('new TAMU held complete missing/oversized')
    value=json.loads(body)
    if (value.get('schema'),value.get('state'),value.get('scheduler_task_id'),value.get('node'),value.get('view'))!=('stage1b_tamu_load_fixed_basis_held_20261020_r1','FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY',task,node,view):raise RuntimeError('new TAMU held original identity differs')
    report.update(state='NEW_TAMU_HELD_SMALL_ORIGINAL_CAPTURED_ONLY',remote_path=str(path),bytes=len(body),data_base64=base64.b64encode(body).decode('ascii'))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('TAMU small original response exceeds bound')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def candidates():
    receipts = json.loads(Path(str(dispatch.BASE) + '.receipts.json').read_text(encoding='utf-8'))
    prepared = json.loads(Path(str(dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    if [r['view'] for r in receipts] != list(dispatch.VIEWS):
        raise RuntimeError('exact two sole held receipts required')
    tasks = dispatch.records.exact_queue_records([r['task_id'] for r in receipts])
    selected = []
    for receipt, original in zip(receipts, prepared['tasks']):
        task = tasks[receipt['task_id']]
        if (task.get('signature'), task.get('cwd'), task.get('cmd')) != (original['signature'], dispatch.ROOT, original['command']):
            raise RuntimeError('original new TAMU held queue command differs')
        if task.get('status') not in ('done', 'failed'):
            return None
        if task.get('node') not in original['allowed_nodes'] or not task.get('exit_status_token') or not task.get('exit_status_path'):
            raise RuntimeError('new TAMU held original launch identity missing')
        selected.append((receipt, task))
    return selected


def run():
    if Path.cwd().resolve() != dispatch.LOCAL.resolve() or DESTINATION.exists():
        raise RuntimeError('canonical cwd and unused held original destination required')
    selected = candidates()
    if selected is None:
        return dict(state='TAMU_HELD_NOT_BOTH_TERMINAL_NO_SESSION', scientific_acceptance=False)
    save('intent', dict(state='CONSUMED_BEFORE_SESSION', targets=[dict(task_id=t['id'], node=t['node'], view=r['view']) for r,t in selected],
                        files_per_task=1, bytes_per_file_max=16384, arrays_read=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    originals = []
    with dispatch.KeyObservationSession(keys) as session:
        for receipt, task in selected:
            view = receipt['view']
            command = dispatch.transport.python_command(SOURCE, task['node'], task['id'], task['exit_status_path'],
                task['exit_status_token'], task['log_path'], receipt['output'], view,
                environment={'PYTHONDONTWRITEBYTECODE': '1'})
            reply = session.node(task['node'], command, timeout=35)
            save(view + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                                       stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
                raise RuntimeError('selected TAMU held readback incomplete; no later request or replay')
            observed = json.loads(reply.stdout)
            if (observed.get('task_id'), observed.get('node'), observed.get('view'), observed.get('uid'), observed.get('gid'),
                    observed.get('arrays_read'), observed.get('original_exit_identity_matches')) != (task['id'], task['node'], view, 1004, 1008, False, True):
                raise RuntimeError('new TAMU held original capture scope differs')
            if observed['original_exit_code'] != 0:
                save(view + '_failure', observed)
                raise RuntimeError('new TAMU held task original exit nonzero; retain failure and stop later action')
            if observed.get('state') != 'NEW_TAMU_HELD_SMALL_ORIGINAL_CAPTURED_ONLY':
                raise RuntimeError('TAMU held original state differs')
            body = base64.b64decode(observed['data_base64'], validate=True)
            if len(body) != observed['bytes'] or observed['remote_path'] != receipt['output'] + '/complete.json':
                raise RuntimeError('TAMU held retained original path/length differs')
            directory = DESTINATION / view
            directory.mkdir(parents=True)
            path = directory / 'complete.json'
            with path.open('xb') as stream:
                stream.write(body)
            if path.read_bytes() != body:
                raise RuntimeError('TAMU held first original copy bytes differ')
            originals.append(dict(view=view, task_id=task['id'], node=task['node'], bytes=len(body),
                                  local_path=str(path.relative_to(dispatch.LOCAL)).replace('\\', '/'), first_copy_bytes_compared=True))
    report = dict(state='TWO_TAMU_HELD_FIRST_SMALL_ORIGINALS_COPIED_PENDING_ACCEPTANCE', originals=originals,
                  bytes=sum(item['bytes'] for item in originals), arrays_read=False, scientific_acceptance=False)
    save('disposition', report)
    return report


if __name__ == '__main__':
    code = 2
    try:
        if sys.argv[1:] != ['--execute']:
            raise RuntimeError('explicit execute required')
        report = run()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_TAMU_HELD_READBACK_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
        save('failure_disposition', report)
    finally:
        for name in dispatch.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True))
    sys.exit(code)
