"""One synthetic inner-interface probe using the accepted SLEPc build, no rebuild."""
import argparse
import ast
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as numerical
import stage1_v10k_seq8_inner_true_residual_synthetic_interface_20261108_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_seq8_inner_true_residual_synthetic_interface_once_20261108_r1.py'
ENV = dict(numerical.ENV, OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1')
REVIEW = 'logs/' + NAME + '_source_bundle_independent_review.json'
FIRST = 'logs/' + NAME + '_FIRST.json'
BUILD_MAIN = 'logs/stage1_v10k_seq8_inner_true_residual_build_t30790_software_main_acceptance_20261108_r1.json'
BUILD_INDEPENDENT = 'logs/stage1_v10k_seq8_inner_true_residual_build_t30790_terminal_independent_qualification_20261108_r1.json'
NEW_LIBRARY = '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src/test/lib/libslepc.so.3.14.2'
PETSC_LIBRARY = '/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0'

NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);inventory=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('exact interface node/account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or sys.version.split()[0]!='3.10.14':raise RuntimeError('original interpreter required')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in inventory):raise RuntimeError('new interface bundle absent or different')
if pathlib.Path(output).exists():raise RuntimeError('new interface output occupied; no recovery overwrite')
rows=[]
for role,row in inputs.items():
 p=pathlib.Path(row['path']);size=p.stat().st_size if p.is_file() else None
 ready=size is not None and 0<size<=row['max_bytes'] and os.access(p,os.R_OK) and (not row.get('executable') or os.access(p,os.X_OK)) and ('existing_observed_size' not in row or size==row['existing_observed_size'])
 rows.append(dict(role=role,path=row['path'],bytes=size,ready=bool(ready)))
if not all(r['ready'] for r in rows):raise RuntimeError('accepted library or original probe dependency unavailable')
spec=importlib.util.spec_from_file_location('new_synthetic_interface',snapshot/inventory[0]['name']);module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
if json.loads((snapshot/inventory[1]['name']).read_text())!=module.binding_definition():raise RuntimeError('actual installed interface definition differs')
mem=next(int(s.split()[1]) for s in pathlib.Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0));load=os.getloadavg()[0]
print(json.dumps(dict(state='NEW_SYNTHETIC_INTERFACE_ADMISSION_ONLY',node=node,uid=1004,gid=1008,inputs=rows,
 mem_available_kib=mem,affinity_cpu_count=affinity,load1m=load,captured_epoch=time.time(),
 resource_ready=mem>=4096*1024 and affinity>=1 and load<=affinity-1,capacity_reserved=False,
 build_repeated=False,arrays_read=False,synthetic_probe_executed=False,scientific_execution=False),sort_keys=True))
'''


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def require_prepared():
    review, first, main, independent = [read(p) for p in (REVIEW, FIRST, BUILD_MAIN, BUILD_INDEPENDENT)]
    if (review.get('independent') != 'PASS'
            or review.get('reviewed_worker') != 'scripts/revision/' + NAME + '.py'
            or review.get('reviewed_config') != 'configs/' + NAME + '.json'
            or review.get('reviewed_controller') != CONTROLLER
            or first.get('state') != 'PASS_FIRST_NEW_SYNTHETIC_INTERFACE_CONTRACTS_ONLY'
            or first.get('python_exit') != 0):
        raise RuntimeError('actual new interface source/caller review and FIRST required before Session')
    if (main.get('state') != 'PASS_NEW_EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_SOFTWARE_ONLY'
            or main.get('task_id') != 't30790' or main.get('original_exit_code') != 0
            or main.get('accepted_scope', {}).get('new_slepc_mapped') != NEW_LIBRARY
            or main.get('accepted_scope', {}).get('original_petsc_mapped') != PETSC_LIBRARY
            or independent.get('independent') != 'PASS' or independent.get('state') != 'PASS_SOFTWARE_ONLY'
            or independent.get('task_id') != 't30790'
            or independent.get('software_acceptance', {}).get('accepted') is not True
            or independent.get('software_acceptance', {}).get('new_slepc_mapped') != NEW_LIBRARY
            or independent.get('software_acceptance', {}).get('original_petsc_mapped') != PETSC_LIBRARY):
        raise RuntimeError('accepted t30790 new-library main and independent software prerequisites required')
    if (worker.CPU, worker.RAM_MIB, worker.TIMEOUT) != (1, 4096, 300):
        raise RuntimeError('fixed one-core4GiB300s software probe resource definition differs')
    if read('configs/' + NAME + '.json') != worker.binding_definition():
        raise RuntimeError('fixed synthetic interface config differs')
    dependencies = {row['path'] for row in worker.source_inputs().values()}
    if not {NEW_LIBRARY, PETSC_LIBRARY}.issubset(dependencies):
        raise RuntimeError('probe must consume the exact accepted SLEPc and original PETSc libraries')


def members():
    rows = []
    for directory, suffix in [('scripts/revision', '.py'), ('configs', '.json')]:
        body = (LOCAL / directory / (NAME + suffix)).read_bytes()
        if suffix == '.py': ast.parse(body, feature_version=(3, 10))
        rows.append(dict(name=NAME + suffix, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(rows).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new probe bundle exceeds original64KiB installer')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in rows]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected interface-control request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='NEW_SYNTHETIC_INTERFACE_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), synthetic_probe_executed=False, build_repeated=False)


def prepare():
    require_prepared(); wire, inventory = members()
    save('installation_intent', dict(state='NEW_INTERFACE_SOURCE_INSTALLATION_OPPORTUNITY_CONSUMED', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new interface source stdout'),
            access.transport.channel_text(stderr.read(65537), 'new interface source stderr'), stdout.channel.recv_exit_status())
        value = retain('installation_result', reply, session.selected_gateway)
    if (value.get('state'), value.get('members'), value.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
        raise RuntimeError('first interface bundle installation unconfirmed; no replay')
    report = prepared_record(inventory); save('prepared', report); return report


def descriptor(node):
    if node not in worker.NODES: raise ValueError('approved compute node required')
    command = shlex.join(['/usr/bin/timeout', '--kill-after=30s', str(worker.TIMEOUT) + 's', 'env',
        *[k + '=' + v for k, v in ENV.items()], worker.PYTHON.as_posix(), '-B',
        (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--case', 'interface', '--write'])
    return dict(case='interface', node=node, command=command, cwd=worker.ROOT.as_posix(),
        output=(worker.OUTPUT / 'interface').as_posix(), signature='sensing-compressibility/' + NAME + '/interface',
        cpu_cores=worker.CPU, ram_mib=worker.RAM_MIB, max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    if Path(str(BASE) + '.submission_intent.json').exists(): raise RuntimeError('new interface actual already consumed')
    if any(r.get('signature') == item['signature'] for r in records.queue_tasks()):
        raise RuntimeError('new interface already in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('new interface archived; no replay')


def submit(node):
    require_prepared(); item = descriptor(node); require_unattempted(item); _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != prepared_record(inventory):
        raise RuntimeError('this first installed interface bundle required')
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_INTERFACE_NODE_ADMISSION'))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), json.dumps(inventory), json.dumps(worker.source_inputs()), environment=ENV)
        started = time.monotonic()
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
    elapsed = time.monotonic() - started
    if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != ('NEW_SYNTHETIC_INTERFACE_ADMISSION_ONLY', node, 1004, 1008)
            or facts.get('resource_ready') is not True or not 0 <= elapsed <= 120
            or any(facts.get(k) is not False for k in ('build_repeated', 'arrays_read', 'synthetic_probe_executed', 'scientific_execution'))
            or len(facts.get('inputs', [])) != len(worker.source_inputs())
            or any(r.get('ready') is not True for r in facts['inputs'])):
        raise RuntimeError('fresh original probe dependencies/resources not admitted; no later remote/CLI')
    save('fresh_workorder', dict(item, local_monotonic_elapsed_seconds=elapsed, captured_epoch=facts['captured_epoch'], capacity_reserved=False))
    argv = [records.CLI, 'submit', '--description', 'Sensing accepted SLEPc synthetic inner-interface probe only',
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(worker.CPU), '--ram-mb', str(worker.RAM_MIB), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'Software-only64-dimensional synthetic diagonal inner-EPS interface probe with accepted new SLEPc; no rebuild or scientific data.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole interface CLI uncertain; no later remote/CLI/replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(ids) != 1: raise RuntimeError('sole interface CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]; match_task(task, item)
    report = dict(item, state='SYNTHETIC_INNER_INTERFACE_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report); return report


def match_task(task, item):
    wanted = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], allowed_nodes=[item['node']],
        cpu_cores=worker.CPU, ram_mb=worker.RAM_MIB, max_auto_retry=0)
    if any(task.get(k) != v for k, v in wanted.items()): raise RuntimeError('exact original interface task binding differs')


def expected_complete(task, node):
    return dict(schema=NAME, scheduler_task_id=task, case='interface', node=node, uid=1004, gid=1008,
        inner_runtime_observed=True, synthetic_only=True, EPS_PC_matrix_constructed=True,
        synthetic_solve_executed=True, scientific_arrays_read=False, scientific_solve_executed=False,
        scientific_solve_released=False, scientific_acceptance=False)


def collect():
    require_prepared(); receipt = read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL)); item = descriptor(receipt['node'])
    if receipt != dict(item, state='SYNTHETIC_INNER_INTERFACE_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original interface receipt differs')
    task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]; match_task(task, item)
    if task.get('status') not in ('done', 'failed'):
        return dict(state='INTERFACE_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original interface terminal exit/token/log absent')
    wanted = expected_complete(task['id'], item['node'])
    save('readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original interface terminal identity differs')
    if task['exit_code']:
        save('failure', value); raise RuntimeError('new synthetic interface failed; retain original evidence and no replay')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small interface summary bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('software-only interface result identity/scope differs')
    destination = LOCAL / ('logs/' + NAME + '_originals'); destination.mkdir(exist_ok=False); path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first interface summary copy differs')
    report = dict(state='NEW_INTERFACE_SUMMARY_FIRST_COPIED_PENDING_SOFTWARE_REVIEW', task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True,
        synthetic_only=True, scientific_acceptance=False)
    save('first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=['prepare', 'submit', 'collect']); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        report = prepare() if args.phase == 'prepare' else submit(args.node) if args.phase == 'submit' else collect(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_INTERFACE_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key, None)
    if report.get('state') != 'INTERFACE_NOT_TERMINAL_NO_SESSION': save(args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
