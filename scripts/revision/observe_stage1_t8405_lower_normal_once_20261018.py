"""One normal small capture of t8405; its accepted initial chain stays retired."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1_t8405_lower_normal_observation_20261018_r1'
RECEIPT = LOCAL / 'logs/stage1_t4124_bisect_20261018_r1.lower.receipt.json'
QUEUE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
TASK = 't8405'
NODE = 'node001'
RUN = 't4124_cut09593750_lower_20261018_20261018T011620Z'
PREFIX = 'all4_w10_09562500_09593750_recert_r3'
INTERVAL = [.95625, .959375]
SIGNATURE = 'sensing-compressibility/t4124-cut09593750-lower-20261018-r1'
SOURCE = r'''
import json,os,pathlib,socket,sys,time
exit_name,token=sys.argv[1:3]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node001',1004,1008):
    raise RuntimeError('new lower normal node/account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run_id='t4124_cut09593750_lower_20261018_20261018T011620Z'
output=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(execution_protocol='scheduleurm_t4124_bisect_v1',scheduler_task_id='t8405',
    run_id=run_id,node='node001',phase='lower',sequence=17,half=2,
    prefix='all4_w10_09562500_09593750_recert_r3',interval=[.95625,.959375],
    failed_source_task_id='t4124',reference_diagnostic_task_id='t7322',
    recovery_parent_interval=[.95625,.9625],boundary=.959375,accepted_midpoint_task_id='t8400',
    tol=1e-9,residual_gate=1e-7)
def small(path,limit):
    try:
        with path.open('rb') as stream:body=stream.read(limit+1)
    except FileNotFoundError:return None
    if not 0<len(body)<=limit:raise RuntimeError('new normal small record oversized/empty: '+path.name)
    return body
def metadata(path):
    body=small(path,65536)
    if body is None:return None
    value=json.loads(body)
    if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError('new lower normal metadata identity differs: '+path.name)
    return value
def latest_heartbeat(output):
    paths=sorted(output.glob('heartbeat_[0-9][0-9][0-9][0-9][0-9][0-9].json'),key=lambda path:path.name)
    report=dict(count=len(paths),latest_name=paths[-1].name if paths else None,
        at=None,elapsed_seconds=None,initial_heartbeat_skipped=False,chain_fields_returned=False)
    if not paths:return report
    if paths[-1].name=='heartbeat_000000.json':
        report['initial_heartbeat_skipped']=True
        return report
    value=metadata(paths[-1])
    if value is None:raise RuntimeError('new latest normal heartbeat disappeared')
    report.update(at=value['at'],elapsed_seconds=value['elapsed_seconds'])
    return report
def tail(name):
    try:
        with (output/name).open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(exists=False,bytes=None,complete=False,tail='')
    return dict(exists=True,bytes=size,complete=size<=2048,tail=body.decode('utf-8','replace'))
report=dict(state='NEW_LOWER_NORMAL_CAPTURE_INCOMPLETE',capture_complete=False,task_id='t8405',
    run_id=run_id,node='node001',uid=1004,gid=1008,prefix=expected['prefix'],interval=expected['interval'],
    phase='normal',scientific_acceptance=False,initial_records_read=False,
    source_audit=False,arrays_read=False,captured_at_epoch=time.time())
try:
    # The original launch exit is checked first, before any later remote read.
    body=small(pathlib.Path(exit_name),4096)
    original=dict(exists=body is not None,identity_matches=None,exit_code=None,finished_epoch=None)
    if body is not None:
        fields=body.decode('utf-8').strip().split('\t')
        if len(fields)!=3 or fields[2]!=token:raise RuntimeError('original new lower launch exit identity differs')
        original.update(identity_matches=True,exit_code=int(fields[0]),finished_epoch=float(fields[1]))
    report['original_scheduler_exit']=original
    exited=metadata(output/'exit.json')
    report['worker_exit_exists']=exited is not None
    report['worker_exit']=None if exited is None else {key:exited.get(key) for key in
        ('status','reason','exit_code','solver_returncode','cleanup_error','finished_at')}
    report['heartbeat']=latest_heartbeat(output)
    report['tails']={name:tail(name) for name in ('solver.stdout.log','solver.stderr.log')}
    report.update(state='NEW_LOWER_NORMAL_CAPTURE_COMPLETE_RUNTIME_OR_TERMINAL_METADATA_ONLY',capture_complete=True)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:
    report=dict(state='NEW_LOWER_NORMAL_RESPONSE_OVERSIZE_HOLD',capture_complete=False,
        task_id='t8405',run_id=run_id,node='node001',scientific_acceptance=False)
    encoded=json.dumps(report,sort_keys=True)
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def exact_task(receipt, queue):
    expected = dict(state='SUBMITTED_NEW_FIXED_PHASE_ONLY', phase='lower', task_id=TASK,
        run_id=RUN, prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE,
        allowed_nodes=['node001', 'node003'], snapshot='code_snapshots/stage1_t4124_bisect_20261018_r1',
        scientific_acceptance=False, next_phase_automatically_authorized=False)
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError('sole new lower dispatch receipt differs')
    matches = [item for item in queue['tasks'] if item.get('id') == TASK]
    if len(matches) != 1 or matches[0].get('signature') != SIGNATURE:
        raise RuntimeError('exact new lower normal queue identity unavailable')
    task = matches[0]
    if task.get('status') not in ('running', 'done', 'failed'):
        return None, dict(state='LOCAL_NEW_LOWER_NORMAL_NOT_READY_NO_SESSION_OR_CONSUMPTION',
            task_id=TASK, run_id=RUN, scheduler_state=task.get('status'), scientific_acceptance=False)
    if task.get('node') != NODE or not task.get('exit_status_path') or not task.get('exit_status_token'):
        raise RuntimeError('new lower actual node/original launch identity differs')
    return task, None


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    task, held = exact_task(json.loads(RECEIPT.read_text()), json.loads(QUEUE.read_text()))
    if task is None:
        return held
    save('intent', dict(state='NEW_LOWER_NORMAL_REQUEST_CONSUMED_BEFORE_SESSION', task_id=TASK,
        node=NODE, run_id=RUN, initial_records_read=False, arrays_read=False, source_audit=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(NODE, access.transport.python_command(SOURCE,
            task['exit_status_path'], task['exit_status_token'], environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
            raise RuntimeError('new lower normal capture incomplete; stop all remote action without replay')
        observed = json.loads(reply.stdout)
        expected = dict(state='NEW_LOWER_NORMAL_CAPTURE_COMPLETE_RUNTIME_OR_TERMINAL_METADATA_ONLY',
            task_id=TASK, run_id=RUN, node=NODE, uid=1004, gid=1008, prefix=PREFIX,
            interval=INTERVAL, phase='normal', capture_complete=True, initial_records_read=False,
            scientific_acceptance=False, arrays_read=False, source_audit=False)
        if any(observed.get(key) != value for key, value in expected.items()):
            raise RuntimeError('new lower retained normal identity/completeness differs')
        return dict(state='PASS_NEW_LOWER_NORMAL_CAPTURE_ONLY', task_id=TASK, run_id=RUN, node=NODE,
            cached_scheduler_state=task.get('status'), observation=observed, scientific_acceptance=False,
            terminal_candidate_only=bool(observed['worker_exit_exists'] or observed['original_scheduler_exit']['exists']),
            initial_chain_remains_retired=True, next_phase_automatically_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='LOCAL_NEW_LOWER_NORMAL_SCOPE_ONLY', task_id=TASK, run_id=RUN, node=NODE,
            initial_records_read=False, log_tail_bytes_each=2048, response_bytes_max=65536, remote_requests=0), sort_keys=True))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_LOWER_NORMAL_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report['state'] != 'LOCAL_NEW_LOWER_NORMAL_NOT_READY_NO_SESSION_OR_CONSUMPTION':
        save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
