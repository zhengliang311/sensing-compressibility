"""Fixed new seq14 diagnostic cut: install, single admission/submit, small collection."""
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
import stage1_v10k_seq14_cut0921875_scalar_20261111_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage1_v10k_seq14_cut0921875_scalar_once_20261111_r1.py'
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
AUTHORITY = 'logs/sensing_stage1ab_parallel_continuation_20261111_r1.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')


def read(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def require_reviews():
    review = read(REVIEW)
    if (review.get('independent'), review.get('reviewed_worker'), review.get('reviewed_config'), review.get('reviewed_controller')) != ('PASS', WORKER, CONFIG, CONTROLLER):
        raise RuntimeError('new fixed scalar worker/config/controller independent review required')
    if (read(AUTHORITY).get('state') != 'HUMAN_ADOPTED_PARALLEL_ROUTE_IMPLEMENTATION_IN_PROGRESS'
            or read(CONFIG) != worker.binding_definition()):
        raise RuntimeError('current adopted route or fixed scalar binding differs')
    main, independent = read(worker.LOWER['acceptance']), read(worker.LOWER['independent'])
    wanted = {k: worker.LOWER[k] for k in ('task_id', 'run_id', 'prefix', 'interval')}
    for value in (main, independent):
        if (value.get('state') != 'SCIENTIFICALLY_ACCEPTED_CHILD_ONLY' or value.get('scientific_acceptance') is not True
                or any(value.get(k) != v for k, v in wanted.items())
                or value.get('numerical', {}).get('eigenvalue_max') != worker.LOWER['eigenvalue_max']):
            raise RuntimeError('original accepted lower reference differs')
    if main.get('main') != 'PASS' or independent.get('independent') != 'PASS':
        raise RuntimeError('original main/independent child acceptance required')
    failed = read(worker.FAILURE)
    wanted = dict(state='CONFIRMED_NUMERICAL_QUALITY_FAILURE_NOT_SCIENTIFICALLY_ACCEPTED', task_id='t30639',
        run_id=worker.PARENT['run_id'], interval=worker.PARENT['interval'], observed_diagnostic_eigenpairs=87,
        maximum_relative_residual=worker.PARENT['maximum_relative_residual'], solver_status='quality_gate_failed')
    if any(failed.get(k) != v for k, v in wanted.items()):
        raise RuntimeError('specific historical diagnostic-parent failure differs')


def members():
    values = []
    for path in (WORKER, CONFIG):
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'): ast.parse(body, filename=path, feature_version=(3, 10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new scalar two-member installation wire exceeds64KiB')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected scalar request failed/incomplete; no later action/reconnect/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='NEW_SEQ14_CUT_SOURCE_PAIR_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False)


def prepare():
    require_reviews(); wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_SCALAR_INSTALL_ONLY', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(), json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'cut install stdout'),
            access.transport.channel_text(stderr.read(65537), 'cut install stderr'), stdout.channel.recv_exit_status())
        value = retain('installation_result', reply, session.selected_gateway)
        if (value.get('state'), value.get('members'), value.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('new scalar installation unconfirmed')
    report = prepared_record(inventory); save('prepared', report); return report


def descriptor(node):
    if node not in worker.NODES: raise ValueError('one approved compute node required')
    command = shlex.join(['timeout', '300s', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--write'])
    return dict(command=command, cwd=worker.ROOT.as_posix(), signature='sensing-compressibility/' + NAME,
        output=worker.OUTPUT.as_posix(), node=node, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    if Path(str(BASE) + '.submission_intent.json').exists(): raise RuntimeError('sole scalar opportunity consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()): raise RuntimeError('scalar task already exists')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('scalar task archived; no replay')


def queue_identity(item):
    return dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1,
        ram_mb=1024, allowed_nodes=[item['node']], max_auto_retry=0)


def submit(node):
    require_reviews(); item = descriptor(node); require_unattempted(item); _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != prepared_record(inventory):
        raise RuntimeError('confirmed new source-pair installation required')
    inputs = worker.source_inputs(); save('submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_SCALAR_NODE_ADMISSION'))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), 'seq14_cut', json.dumps(inventory), json.dumps(inputs), '1024', environment=ENV)
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, 'seq14_cut', 1004, 1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
                or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
                or time.monotonic() - started > 120 or facts.get('runtime') != worker.binding_definition()['runtime']
                or {r.get('role') for r in facts.get('inputs', [])} != set(inputs) or len(facts['inputs']) != len(inputs)
                or any(r.get('ready') is not True or r.get('path') != inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('fresh scalar inputs/runtime/resources unavailable; no later action')
    save('fresh_workorder', dict(item, original_capture_epoch=facts['captured_epoch'], local_monotonic_elapsed=time.monotonic() - started))
    argv = [records.CLI, 'submit', '--description', 'V10k seq14 fixed diagnostic cut0.921875 scalar only',
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '1024', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node, '--allow-cpu-training',
        '--cpu-training-justification', 'One retained diagnostic-parent eigenvalue cut query only; no accepted-array reads, eigensolve, fitting or residual validation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole scalar CLI uncertain; no replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole scalar queue outcome unconfirmed')
    row = records.exact_queue_records(ids)[ids[0]]
    if any(row.get(k) != v for k, v in queue_identity(item).items()): raise RuntimeError('actual scalar queue binding differs')
    report = dict(item, state='SEQ14_DIAGNOSTIC_CUT_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report); return report


def terminal_exit_candidate(task):
    return task.get('status') in ('done', 'failed') or (
        task.get('status') == 'running' and task.get('terminal_transition_deferred') is True
        and type(task.get('exit_code')) is int
        and type(task.get('backend_finished_at')) in (int, float) and task['backend_finished_at'] > 0)


def collect():
    require_reviews(); receipt = read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='SEQ14_DIAGNOSTIC_CUT_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original scalar receipt differs')
    if any(task.get(k) != v for k, v in queue_identity(item).items()): raise RuntimeError('original scalar queue identity differs')
    if not terminal_exit_candidate(task): return dict(state='SEQ14_SCALAR_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original scalar exit/token binding missing')
    wanted = dict(schema=NAME, state='DIAGNOSTIC_CUT_SCALAR_PUBLISHED_NOT_UPPER_RELEASE', scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save('readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'], task['exit_status_token'],
            task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original scalar exit/result binding differs')
    if task['exit_code']:
        save('failure', value); raise RuntimeError('scalar task failed; original small log retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 16384 or len(body) != value.get('bytes'): raise RuntimeError('original cut scalar exceeds bound')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('original fixed scalar result identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals'); destination.mkdir()
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first scalar copy differs')
    report = dict(state='SEQ14_CUT_ORIGINAL_COPIED_PENDING_FOCUSED_ACCEPTANCE', task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True,
        original_exit_code=0, scientific_acceptance=False, upper_execution_released=False)
    save('first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--node', choices=worker.NODES); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'submit': report = submit(args.node)
        else:
            if args.node: raise ValueError('node is only supplied to the one submit')
            report = prepare() if args.phase == 'prepare' else collect()
        code = 0
    except Exception as exc: report = dict(state='HOLD_SEQ14_CUT_NO_LATER_ACTION_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'SEQ14_SCALAR_NOT_TERMINAL_NO_SESSION': save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
