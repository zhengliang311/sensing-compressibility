"""One small initial capture of the new lower bisection child t8405.

The first heartbeat contains the worker-verified chain, not a new live-process
audit. Missing initial records are pending observations, not scientific failure.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1_t8405_lower_initial_observation_20261018_r1'
RECEIPT = LOCAL / 'logs/stage1_t4124_bisect_20261018_r1.lower.receipt.json'
QUEUE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
TASK = 't8405'
RUN = 't4124_cut09593750_lower_20261018_20261018T011620Z'
PREFIX = 'all4_w10_09562500_09593750_recert_r3'
INTERVAL = [.95625, .959375]
SIGNATURE = 'sensing-compressibility/t4124-cut09593750-lower-20261018-r1'
POOL = ['node001', 'node003']
SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new lower initial node/account differs')
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007')
run_id='t4124_cut09593750_lower_20261018_20261018T011620Z'
output=root/'.scheduleurm_runs/stage1_v10k'/run_id
expected=dict(execution_protocol='scheduleurm_t4124_bisect_v1',scheduler_task_id='t8405',
    run_id=run_id,node=node,sequence=17,half=2,phase='lower',
    prefix='all4_w10_09562500_09593750_recert_r3',interval=[.95625,.959375],
    failed_source_task_id='t4124',reference_diagnostic_task_id='t7322',
    recovery_parent_interval=[.95625,.9625],boundary=.959375,accepted_midpoint_task_id='t8400',
    manifest='code_snapshots/stage1_t4124_bisect_20261018_r1/configs/lower.json',
    heartbeat_seconds=300,watchdog_seconds=82800,tol=1e-9,residual_gate=1e-7,
    virtual_address_limit_bytes=68719476736,
    resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1')
def metadata(name):
    try:
        with (output/name).open('rb') as stream:body=stream.read(65537)
    except FileNotFoundError:return None
    if not 0<len(body)<=65536:raise RuntimeError('new lower initial metadata bound differs: '+name)
    value=json.loads(body)
    if not isinstance(value,dict) or any(value.get(key)!=item for key,item in expected.items()):
        raise RuntimeError('new lower initial metadata identity differs: '+name)
    return value
def tail(name):
    try:
        with (output/name).open('rb') as stream:
            stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)
    except FileNotFoundError:return dict(exists=False,bytes=None,tail='')
    return dict(exists=True,bytes=size,tail=body.decode('utf-8','replace'))
def initial_chain(first):
    logical=first['allocated_logical_cpus'];selected=first['scientific_physical_cpus']
    chain=first['compute_chain'];wrapper=chain['time_wrapper'];solver=chain['python_solver']
    paths={str(root/'.direct_locks/resources'/(node+'.v10k.lock'))}
    paths.update(str(root/'.direct_locks/resources'/(node+'.cpu'+format(cpu,'03d')+'.lock')) for cpu in selected)
    if (len(logical)!=24 or len(set(logical))!=24 or len(selected)!=12 or len(set(selected))!=12
            or not set(selected).issubset(logical) or wrapper['pid']!=first['pid']
            or solver['ppid']!=wrapper['pid'] or wrapper['affinity']!=selected or solver['affinity']!=selected
            or {item['pid'] for item in chain['group_members']}!={wrapper['pid'],solver['pid']}):
        raise RuntimeError('new lower worker-recorded initial CPU/lineage differs')
    counts={}
    for label in ('time_wrapper','python_solver'):
        locks=chain[label+'_lock_fds']
        if len(locks)!=13 or {item['path'] for item in locks}!=paths:
            raise RuntimeError('new lower worker-recorded inherited13 resource locks differ')
        counts[label]=len(locks)
    return dict(allocated_logical_cpus=logical,scientific_physical_cpus=selected,
        virtual_address_limit_bytes=first['virtual_address_limit_bytes'],matched_recorded_lock_counts=counts,
        worker_verified_compute_chain=chain,independent_live_process_audit=False)
report=dict(state='NEW_LOWER_INITIAL_CAPTURE_INCOMPLETE',capture_complete=False,task_id='t8405',
    run_id=run_id,node=node,uid=1004,gid=1008,phase='initial',
    prefix=expected['prefix'],interval=expected['interval'],initial_chain_observed=False,
    scientific_acceptance=False,source_audit=False,arrays_read=False)
try:
    receipt=metadata('receipt.json');first=metadata('heartbeat_000000.json')
    exit_exists=(output/'exit.json').is_file()
    report.update(receipt=receipt,first_heartbeat=first,worker_exit_exists=exit_exists,
        tails={name:tail(name) for name in ('solver.stdout.log','solver.stderr.log')})
    if exit_exists:
        report['state']='NEW_LOWER_TERMINAL_TRANSITION_SEEN_NOT_SCIENTIFIC_ACCEPTANCE'
    elif receipt is None or first is None:
        report['state']='NEW_LOWER_INITIAL_RUNTIME_NOT_YET_OBSERVED_PENDING'
    else:
        if any(receipt[key]!=first[key] for key in ('allocated_logical_cpus','scientific_physical_cpus')):
            raise RuntimeError('new lower receipt/first-heartbeat CPU binding differs')
        report.update(state='NEW_LOWER_WORKER_VERIFIED_INITIAL_CHAIN_RECORDED_ONLY',
            initial_chain_observed=True,initial_chain_summary=initial_chain(first))
    report['capture_complete']=True
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode('utf-8'))>65536:
    report=dict(state='NEW_LOWER_INITIAL_RESPONSE_OVERSIZE_HOLD',capture_complete=False,
        task_id='t8405',run_id=run_id,node=node,uid=1004,gid=1008,scientific_acceptance=False)
    encoded=json.dumps(report,sort_keys=True)
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def running_task(receipt, queue):
    expected = dict(state='SUBMITTED_NEW_FIXED_PHASE_ONLY', phase='lower', task_id=TASK,
        run_id=RUN, prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE, allowed_nodes=POOL,
        snapshot='code_snapshots/stage1_t4124_bisect_20261018_r1', scientific_acceptance=False,
        next_phase_automatically_authorized=False)
    if any(receipt.get(key) != value for key, value in expected.items()):
        raise RuntimeError('sole new lower dispatch receipt differs')
    matches = [item for item in queue['tasks'] if item.get('id') == TASK]
    if len(matches) != 1 or matches[0].get('signature') != SIGNATURE:
        raise RuntimeError('exact new lower Scheduleurm identity unavailable')
    task = matches[0]
    if task.get('status') != 'running':
        return None, dict(state='LOCAL_NEW_LOWER_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION',
            task_id=TASK, run_id=RUN, scheduler_state=task.get('status'), scientific_acceptance=False)
    if task.get('node') not in POOL:
        raise RuntimeError('new lower actual node differs from its prepared pool')
    return task, None


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    if not RECEIPT.is_file():
        return dict(state='LOCAL_NEW_LOWER_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION',
            task_id=TASK, run_id=RUN, reason='sole local submission receipt not yet present', scientific_acceptance=False)
    task, held = running_task(json.loads(RECEIPT.read_text()), json.loads(QUEUE.read_text()))
    if task is None:
        return held
    save('intent', dict(state='NEW_LOWER_INITIAL_REQUEST_CONSUMED_BEFORE_SESSION', task_id=TASK,
        run_id=RUN, node=task['node'], initial_chain_settled=False, arrays_read=False, source_audit=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        reply = session.node(task['node'], access.transport.python_command(SOURCE, task['node'],
            environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
            stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
            raise RuntimeError('new lower initial capture incomplete; stop without replay or further remote action')
        observed = json.loads(reply.stdout)
        expected = dict(task_id=TASK, run_id=RUN, node=task['node'], uid=1004, gid=1008,
            prefix=PREFIX, interval=INTERVAL, phase='initial', capture_complete=True,
            scientific_acceptance=False, arrays_read=False, source_audit=False)
        if any(observed.get(key) != value for key, value in expected.items()):
            raise RuntimeError('new lower initial retained response identity/completeness differs')
        return dict(state=observed['state'], task_id=TASK, run_id=RUN, node=task['node'],
            initial_chain_settled=observed['initial_chain_observed'], observation=observed,
            scientific_acceptance=False, next_phase_automatically_authorized=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='LOCAL_NEW_LOWER_INITIAL_SCOPE_ONLY', task_id=TASK, run_id=RUN,
            metadata=['receipt.json', 'heartbeat_000000.json'], worker_exit='existence_only',
            log_tail_bytes_each=2048, response_bytes_max=65536, remote_requests=0), sort_keys=True))
        return 0
    code = 2
    try:
        report = run_once()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_LOWER_INITIAL_NO_FURTHER_REMOTE_ACTION_OR_REPLAY',
            error_type=type(exc).__name__, error=str(exc), initial_chain_settled=False, scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report['state'] != 'LOCAL_NEW_LOWER_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION':
        save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
