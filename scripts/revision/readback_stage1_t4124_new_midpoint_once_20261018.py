"""First bounded original-file readback of the sole new 0.959375 midpoint.

Only an exact local done0 task consumes this scope. This copies three small
original records, not arrays, source bodies, or scientific child acceptance.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import pull_hpc_files_nonoverwriting as pull

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1_t4124_cut09593750_midpoint_readback_20261018_r1'
RECEIPT = LOCAL / 'logs/stage1_t4124_bisect_20261018_r1.midpoint.receipt.json'
QUEUE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
DESTINATION = 'logs/stage1_t4124_cut09593750_midpoint_originals_20261018_r1'
REMOTE_ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007'
PREFIX = 't4124_cut09593750_midpoint_20261018_r1'
SIGNATURE = 'sensing-compressibility/t4124-cut09593750-midpoint-20261018-r1'
SNAPSHOT = 'code_snapshots/stage1_t4124_bisect_20261018_r1'
RUN_PREFIX = 't4124_cut09593750_midpoint_20261018_'
TASK = 't8400'
RUN = 't4124_cut09593750_midpoint_20261018_20261018T011256Z'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
FILES = ('intent.json', 'runtime.json', 'result.json')
RESPONSE_MAX = 294912  # Three <=64KiB originals encoded once with small metadata.
SOURCE = r'''
import base64,hashlib,json,os,pathlib,socket,sys
node,task,run_id,exit_name,token=sys.argv[1:6]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new midpoint original node/account differs')
def read_small(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('new midpoint original absent or oversized: '+path.name)
    return body
exit_body=read_small(pathlib.Path(exit_name),4096)
fields=exit_body.decode('utf-8').strip().split('\t')
if len(fields)!=3 or fields[2]!=token or int(fields[0])!=0:
    raise RuntimeError('new midpoint original exit identity or success differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
output=root/'.scheduleurm_runs/stage1_v10k_bisect_midpoint'/run_id
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,uid=1004,gid=1008,
    phase='midpoint',prefix='t4124_cut09593750_midpoint_20261018_r1',
    parent_interval=[.95625,.9625],cut=.959375,source_task='t4124',source_reference_task='t7322',
    scientific_child_acceptance=False,accepted_children_read=False,reference_recomputed=False)
originals=[]
for name in ('intent.json','runtime.json','result.json'):
    path=output/name
    body=read_small(path,65536)
    record=json.loads(body)
    if not isinstance(record,dict) or any(record.get(key)!=value for key,value in expected.items()):
        raise RuntimeError('new midpoint original scope differs: '+name)
    originals.append(dict(name=name,remote_path=str(path),bytes=len(body),
        sha256=hashlib.sha256(body).hexdigest(),data_base64=base64.b64encode(body).decode('ascii')))
report=dict(state='NEW_MIDPOINT_THREE_ORIGINALS_CAPTURE_COMPLETE',task_id=task,run_id=run_id,
    node=node,uid=1004,gid=1008,original_exit_code=0,original_exit_identity_matches=True,
    original_finished_epoch=float(fields[1]),originals=originals,arrays_read=False,
    source_audit=False,scientific_child_acceptance=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>294912:raise RuntimeError('new midpoint response exceeds fixed bound')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def terminal_task(receipt, queue):
    exact = dict(state='SUBMITTED_NEW_FIXED_PHASE_ONLY', phase='midpoint', task_id=TASK, run_id=RUN, prefix=PREFIX,
        interval=[.95625, .9625], signature=SIGNATURE, snapshot=SNAPSHOT,
        scientific_acceptance=False, next_phase_automatically_authorized=False)
    task_id, run_id, pool = receipt.get('task_id', ''), receipt.get('run_id', ''), receipt.get('allowed_nodes', [])
    if (any(receipt.get(key) != value for key, value in exact.items())
            or re.fullmatch(r't\d+', task_id) is None
            or re.fullmatch(RUN_PREFIX + r'\d{8}T\d{6}Z', run_id) is None
            or not pool or any(node not in NODES for node in pool)):
        raise RuntimeError('sole new midpoint submission receipt differs')
    matches = [item for item in queue['tasks'] if item.get('id') == task_id]
    if len(matches) != 1 or matches[0].get('signature') != SIGNATURE:
        raise RuntimeError('exact new midpoint local queue identity unavailable')
    task = matches[0]
    if (task.get('status'), task.get('exit_code')) != ('done', 0):
        return None, dict(state='LOCAL_MIDPOINT_NOT_DONE0_NO_SESSION_OR_CONSUMPTION',
            task_id=task_id, run_id=run_id, scheduler_state=task.get('status'),
            scheduler_exit=task.get('exit_code'), scientific_child_acceptance=False)
    if task.get('node') not in pool or not task.get('exit_status_path') or not task.get('exit_status_token'):
        raise RuntimeError('new midpoint actual node/original exit identity unavailable')
    return task, None


def copy_originals(observed, task, run_id):
    exact = dict(state='NEW_MIDPOINT_THREE_ORIGINALS_CAPTURE_COMPLETE', task_id=task['id'],
        run_id=run_id, node=task['node'], uid=1004, gid=1008, original_exit_code=0,
        original_exit_identity_matches=True, arrays_read=False, source_audit=False,
        scientific_child_acceptance=False)
    files = observed.get('originals', [])
    if any(observed.get(key) != value for key, value in exact.items()) or [item.get('name') for item in files] != list(FILES):
        raise RuntimeError('new midpoint retained original response scope differs')
    completed = []
    for item in files:
        remote = REMOTE_ROOT + '/.scheduleurm_runs/stage1_v10k_bisect_midpoint/' + run_id + '/' + item['name']
        raw = base64.b64decode(item['data_base64'], validate=True)
        if item.get('remote_path') != remote or not 0 < item['bytes'] <= 65536 or len(raw) != item['bytes']:
            raise RuntimeError('new midpoint original path/byte count differs')
        spec = pull.make_spec(remote_path=remote, local_path=DESTINATION + '/' + item['name'],
            expected_sha256=item['sha256'], expected_bytes=item['bytes'], repo_root=LOCAL,
            origin='first new-cut midpoint originals through one exact-node terminal response')
        temporary = pull.create_owned_temp(spec.local_path, LOCAL)
        try:
            with temporary.open('wb') as stream:
                stream.write(raw)
            pull.verify_download(temporary, spec, len(raw))
            pull.install_exclusively(temporary, spec, LOCAL)
        finally:
            temporary.unlink(missing_ok=True)
        completed.append(dict(name=item['name'], bytes=len(raw)))
    return completed


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve() or (LOCAL / DESTINATION).exists():
        raise RuntimeError('canonical cwd and unused original destination required')
    receipt = json.loads(RECEIPT.read_text())
    task, held = terminal_task(receipt, json.loads(QUEUE.read_text()))
    if task is None:
        return held
    run_id = receipt['run_id']
    save('intent', dict(state='NEW_MIDPOINT_READBACK_CONSUMED_BEFORE_SESSION', task_id=task['id'],
        node=task['node'], run_id=run_id, destination=DESTINATION, files=list(FILES),
        bytes_per_original_max=65536, response_bytes_max=RESPONSE_MAX, sftp=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(task['node'], access.transport.python_command(SOURCE,
            task['node'], task['id'], run_id, task['exit_status_path'], task['exit_status_token'],
            environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > RESPONSE_MAX:
            raise RuntimeError('new midpoint capture incomplete; stop without replay or later remote action')
        observed = json.loads(reply.stdout)
    completed = copy_originals(observed, task, run_id)
    return dict(state='THREE_NEW_MIDPOINT_ORIGINALS_COPIED_BYTE_VERIFIED_PENDING_PLAN_ACCEPTANCE',
        task_id=task['id'], node=task['node'], run_id=run_id, destination=DESTINATION,
        original_exit_code=0, original_exit_identity_matches=True, originals=completed,
        original_bytes=sum(item['bytes'] for item in completed), arrays_read=False, source_audit=False,
        scientific_child_acceptance=False, next_phase_automatically_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='LOCAL_NEW_MIDPOINT_ORIGINAL_READBACK_SCOPE_ONLY',
            receipt=str(RECEIPT.relative_to(LOCAL)), files=list(FILES), destination=DESTINATION,
            bytes_per_original_max=65536, response_bytes_max=RESPONSE_MAX, remote_requests=0), sort_keys=True))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_MIDPOINT_READBACK_NO_LATER_REMOTE_ACTION_OR_REPLAY',
            error_type=type(exc).__name__, error=str(exc), scientific_child_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    # Queued/running states leave this sole future readback identity untouched.
    if report['state'] != 'LOCAL_MIDPOINT_NOT_DONE0_NO_SESSION_OR_CONSUMPTION':
        save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
