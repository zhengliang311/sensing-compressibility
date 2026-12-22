"""One exact initial observation of the new noncanonical t7280 reference.

Queued or terminal local state does not consume this observer or open a Session.
No arrays, canonical outputs, accepted children or source bodies are read.
"""
from __future__ import annotations

import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as connection

ROOT = Path(__file__).resolve().parents[2]
QUEUE_PATH = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\queue.json')
RECEIPT_PATH = ROOT / 'logs/stage1_t4124_reference_postsolve_preparation_20261017_r2.receipt.json'
BASE = ROOT / 'logs/stage1_t7280_reference_initial_observation_20261017_r1'
TASK = 't7280'
RUN = 't4124_reference_postsolve_20261017_20261017T064059Z'
PREFIX = 't4124_reference_postsolve_20261017_r2'
INTERVAL = [.95625, .9625]
PROTOCOL = 'scheduleurm_t4124_reference_postsolve_v2'
SIGNATURE = 'sensing-compressibility/t4124-postsolve-interval-reference-20261017-r2'
POOL = ['node001', 'node003']

REMOTE_SOURCE = r'''
import json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];task=sys.argv[3];run_id=sys.argv[4]
prefix='t4124_reference_postsolve_20261017_r2'
interval=[.95625,.9625]
expected=dict(scheduler_task_id=task,run_id=run_id,node=node,prefix=prefix,interval=interval,
    execution_protocol='scheduleurm_t4124_reference_postsolve_v2',source_task='t4124',
    source_diagnostic_task='t6241',software_fixture_task='t7156',reference_only=True,
    scientific_acceptance_or_merge_performed=False)
report=dict(state='NEW_REFERENCE_INITIAL_CAPTURE_INCOMPLETE',capture_complete=False,
    task_id=task,run_id=run_id,node=node,prefix=prefix,interval=interval,uid=os.getuid(),gid=os.getgid(),
    phase='initial',reference_only=True,scientific_execution=False,scientific_acceptance=False,
    captured_at_epoch=time.time())
def bounded_bytes(path,limit):
    with path.open('rb') as stream:body=stream.read(limit+1)
    if not 0<len(body)<=limit:raise RuntimeError('bounded metadata absent or oversized: '+path.name)
    return body
def small_json(path,required=False):
    try:body=bounded_bytes(path,65536)
    except FileNotFoundError:
        if required:raise RuntimeError('new reference required metadata absent: '+path.name)
        return None
    record=json.loads(body)
    if not isinstance(record,dict) or any(record.get(key)!=value for key,value in expected.items()):
        raise RuntimeError('new reference metadata identity differs: '+path.name)
    return record
def tail(path):
    with path.open('rb') as stream:
        stream.seek(0,2);stream.seek(max(0,stream.tell()-2048));body=stream.read(2048)
    return body.decode('utf-8','replace')
def process(pid):
    directory=pathlib.Path('/proc')/str(pid)
    if directory.stat().st_uid!=1004:raise RuntimeError('initial process account differs')
    stat=bounded_bytes(directory/'stat',8192).decode()
    fields=stat.rsplit(')',1)[1].split()
    if len(fields)<20:raise RuntimeError('initial process metadata incomplete')
    argv=[part.decode('utf-8') for part in bounded_bytes(directory/'cmdline',32768).split(b'\0') if part]
    limits=bounded_bytes(directory/'limits',32768).decode().splitlines()
    address=next(line.split()[3:5] for line in limits if line.startswith('Max address space'))
    if address!=['68719476736','68719476736']:
        raise RuntimeError('initial process64GiB AS differs')
    return dict(pid=pid,ppid=int(fields[1]),pgid=int(fields[2]),sid=int(fields[3]),
        start_ticks=int(fields[19]),affinity=sorted(os.sched_getaffinity(pid)),argv=argv,
        address_space_soft_bytes=int(address[0]),address_space_hard_bytes=int(address[1]))
def live_chain(first,solver_record):
    logical=first['allocated_logical_cpus'];selected=first['scientific_physical_cpus']
    if len(logical)!=24 or len(set(logical))!=24 or len(selected)!=12 or len(set(selected))!=12:
        raise RuntimeError('initial24logical/12physical CPU list differs')
    topology={};groups={}
    for cpu in logical:
        directory=pathlib.Path('/sys/devices/system/cpu')/('cpu'+str(cpu))/'topology'
        key=tuple(int((directory/name).read_text()) for name in ('physical_package_id','core_id'))
        topology[cpu]=key;groups.setdefault(key,[]).append(cpu)
    if (len(groups)!=12 or any(len(group)!=2 for group in groups.values())
            or not set(selected).issubset(logical)
            or len({topology[cpu] for cpu in selected})!=12):
        raise RuntimeError('initial24logical CPUs do not map to12 distinct complete SMT cores')
    original=first['compute_chain']
    wrapper=process(original['time_wrapper']['pid']);solver=process(original['python_solver']['pid'])
    supervisor=process(wrapper['ppid'])
    run=root/'.scheduleurm_runs/stage1_v10k_reference'/run_id
    staged=run/'staging'/prefix
    snapshot=root/'code_snapshots/stage1_t4124_reference_postsolve_20261017_r2'
    python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
    original_solver=root/'code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py'
    solver_argv=[python,'-u',str(snapshot/'stage1_t4124_reference_postsolve_solver_20261017.py'),
        '--original-solver',str(original_solver),'--out-prefix',str(staged)]
    wrapper_argv=['/usr/bin/time','-v','-o',str(staged)+'.time.txt']+solver_argv
    supervisor_argv=[python,'-u',str(snapshot/'stage1_t4124_reference_postsolve_worker_20261017.py'),
        '--manifest',str(snapshot/'direct_execution.json'),'--run-id',run_id,'--scheduler-task-id',task]
    if (wrapper['pid']!=first['pid'] or wrapper['pid']!=solver_record['pid']
            or solver['ppid']!=wrapper['pid'] or supervisor['argv']!=supervisor_argv
            or wrapper['argv']!=wrapper_argv or solver['argv']!=solver_argv
            or solver_record['command']!=['taskset','-c',','.join(map(str,selected))]+wrapper_argv):
        raise RuntimeError('initial exact reference supervisor/time/solver lineage or command differs')
    for current,label in ((wrapper,'time_wrapper'),(solver,'python_solver')):
        recorded=original[label]
        if (any(current[key]!=recorded[key] for key in ('pid','ppid','pgid','sid','start_ticks','argv','affinity'))
                or current['affinity']!=selected or current['pgid']!=supervisor['pgid']
                or current['sid']!=supervisor['sid']):
            raise RuntimeError('initial process identity/affinity/group differs: '+label)
    if supervisor['affinity']!=logical:
        raise RuntimeError('initial supervisor24logical affinity differs')
    if {item['pid'] for item in original['group_members']}!={wrapper['pid'],solver['pid']}:
        raise RuntimeError('recorded initial scientific subtree differs')
    expected_paths={str(root/'.direct_locks/resources'/(node+'.v10k.lock'))}
    expected_paths.update(str(root/'.direct_locks/resources'/(node+'.cpu'+format(cpu,'03d')+'.lock')) for cpu in selected)
    lock_counts={}
    for current,label in ((wrapper,'time_wrapper'),(solver,'python_solver')):
        locks=original[label+'_lock_fds']
        if len(locks)!=13 or {item['path'] for item in locks}!=expected_paths:
            raise RuntimeError('initial inherited13 resource-lock paths differ')
        for item in locks:
            descriptor=os.stat('/proc/'+str(current['pid'])+'/fd/'+str(item['fd']))
            path=pathlib.Path(item['path']).stat()
            if (descriptor.st_dev,descriptor.st_ino)!=(item['device'],item['inode']) or (
                path.st_dev,path.st_ino)!=(item['path_device'],item['path_inode']) or (
                descriptor.st_dev,descriptor.st_ino)!=(path.st_dev,path.st_ino):
                raise RuntimeError('initial inherited lock descriptor/path identity differs')
        lock_counts[label]=len(locks)
    return dict(supervisor=supervisor,time_wrapper=wrapper,python_solver=solver,
        physical_core_count=len(groups),allocated_logical_cpu_count=len(logical),
        selected_physical_cpu_count=len(selected),matched_resource_lock_counts=lock_counts,
        logical_topology={str(cpu):list(key) for cpu,key in topology.items()},
        shared_unbound_peers_may_share_cpu=True)
try:
    if (node not in ('node001','node003') or
        (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008)):
        raise RuntimeError('new reference actual node/account differs')
    if task!='t7280' or run_id!='t4124_reference_postsolve_20261017_20261017T064059Z':
        raise RuntimeError('new reference exact target differs')
    run=root/'.scheduleurm_runs/stage1_v10k_reference'/run_id
    report['receipt']=small_json(run/'receipt.json',True)
    report['exit']=small_json(run/'exit.json')
    report['solver_record']=small_json(run/'solver.json',True)
    heartbeats=sorted(run.glob('heartbeat_*.json'))
    report['heartbeat_count']=len(heartbeats)
    report['first_heartbeat']=small_json(run/'heartbeat_000000.json',True)
    if not heartbeats:raise RuntimeError('new reference heartbeat inventory absent')
    latest=report['first_heartbeat'] if heartbeats[-1].name=='heartbeat_000000.json' else small_json(heartbeats[-1],True)
    report['latest_heartbeat_name']=heartbeats[-1].name
    report['latest_heartbeat_metadata']={key:value for key,value in latest.items() if key!='compute_chain'}
    report['tails']={name:tail(run/name) for name in ('solver.stdout.log','solver.stderr.log')}
    if report['exit'] is not None:
        raise RuntimeError('new reference became terminal before this live initial capture; hold without replay')
    report['live_runtime_chain']=live_chain(report['first_heartbeat'],report['solver_record'])
    report.update(state='NEW_REFERENCE_INITIAL_CAPTURE_COMPLETE_RUNTIME_ONLY',capture_complete=True)
except Exception as exc:
    report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,ensure_ascii=True)
if len(encoded.encode())>65536:
    encoded=json.dumps(dict(state='NEW_REFERENCE_INITIAL_OVERSIZE_HOLD',capture_complete=False,
        task_id=task,run_id=run_id,node=node,uid=os.getuid(),gid=os.getgid(),
        scientific_execution=False,scientific_acceptance=False,output_limit_bytes=65536),sort_keys=True)
    report['capture_complete']=False
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def running_task(queue, receipt):
    exact = dict(state='SUBMITTED_NEW_POSTSOLVE_REFERENCE_ONLY', task_id=TASK, run_id=RUN,
        prefix=PREFIX, interval=INTERVAL, signature=SIGNATURE, allowed_nodes=POOL,
        snapshot='code_snapshots/stage1_t4124_reference_postsolve_20261017_r2',
        reference_only=True, scientific_acceptance=False)
    if any(receipt.get(key) != value for key, value in exact.items()):
        raise RuntimeError('sole new reference dispatch receipt differs')
    matches = [item for item in queue['tasks'] if item.get('id') == receipt['task_id']]
    if len(matches) != 1 or matches[0].get('signature') != SIGNATURE:
        raise RuntimeError('exact new reference Scheduleurm task absent or differs')
    task = matches[0]
    if task.get('status') != 'running':
        return None, dict(state='LOCAL_REFERENCE_NOT_RUNNING_NO_SESSION_OR_CONSUMPTION',
            task_id=TASK, scheduler_state=task.get('status'), scientific_execution=False,
            scientific_acceptance=False)
    if task.get('node') not in receipt['allowed_nodes']:
        raise RuntimeError('new running reference node differs from its prepared pool')
    return task, None


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError('canonical project cwd required')
    receipt = json.loads(RECEIPT_PATH.read_text())
    task, held = running_task(json.loads(QUEUE_PATH.read_text()), receipt)
    if task is None:
        return held, 0
    node = task['node']
    save('intent', dict(state='CONSUMED_BEFORE_ONE_REFERENCE_INITIAL_REQUEST',
        task_id=TASK, run_id=RUN, node=node, source_receipt=RECEIPT_PATH.relative_to(ROOT).as_posix(),
        phase='initial', scientific_execution=False, scientific_acceptance=False))
    report = dict(state='NEW_REFERENCE_INITIAL_INCOMPLETE_NO_REPLAY', task_id=TASK,
        run_id=RUN, node=node, capture_complete=False, scientific_acceptance=False)
    code = 2
    try:
        keys = {label: Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        with connection.KeyObservationSession(keys) as session:
            result = session.node(node, connection.transport.python_command(REMOTE_SOURCE,
                connection.ROOT, node, receipt['task_id'], receipt['run_id'],
                environment={'PYTHONDONTWRITEBYTECODE':'1'}), timeout=60)
            save('result', dict(selected_gateway=session.selected_gateway, returncode=result.returncode,
                               stdout=result.stdout, stderr=result.stderr))
            if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
                raise RuntimeError('sole new reference initial request incomplete; no further remote action')
            observed = json.loads(result.stdout)
            exact = dict(task_id=TASK, run_id=RUN, node=node, uid=1004, gid=1008,
                prefix=PREFIX, interval=INTERVAL, phase='initial', capture_complete=True)
            if any(observed.get(key) != value for key, value in exact.items()):
                raise RuntimeError('sole new reference initial identity/completeness differs')
            report.update(state='PASS_NEW_REFERENCE_INITIAL_RUNTIME_CHAIN_ONLY',
                capture_complete=True, selected_gateway=session.selected_gateway, observation=observed)
        code = 0
    except Exception as exc:
        report.update(error_type=type(exc).__name__, error=str(exc))
    report['finished_at_utc'] = datetime.datetime.now(datetime.timezone.utc).isoformat()
    save('capture', report)
    return report, code


if __name__ == '__main__':
    code = 2
    try:
        report, code = run_once()
        print(json.dumps(report, sort_keys=True))
    except Exception as exc:
        print(json.dumps(dict(state='LOCAL_NEW_REFERENCE_INITIAL_HOLD_NO_REPLAY',
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False), sort_keys=True))
    finally:
        for name in connection.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
