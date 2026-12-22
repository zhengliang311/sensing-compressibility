"""Two fixed EPA2022 transfer/availability tasks after accepted input construction."""
import argparse
import ast
import base64
import importlib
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

LOCAL, access, records, ENV = protocol.LOCAL, protocol.access, protocol.records, protocol.ENV
NAME = 'stage1b_epa_88101_2022_fixed_transfer_availability_20261104_r1'
CONTROLLER = 'scripts/revision/prepare_submit_stage1b_epa_88101_2022_fixed_transfer_availability_once_20261104_r1.py'
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
REVIEW = 'logs/' + NAME + '_source_bundle_independent_review.json'
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
INPUT_MAIN = 'logs/stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1_input_main_acceptance.json'
INPUT_INDEPENDENT = 'logs/stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1_input_independent_acceptance.json'
CASES = ('L1__full_training', 'L2__full_training')


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module():
    return importlib.import_module(NAME)


def require_reviews():
    review, authority = read(REVIEW), read(AUTHORITY)
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or review.get('reviewed_worker') != WORKER or review.get('reviewed_config') != CONFIG):
        raise RuntimeError('independent new EPA transfer worker/config/controller review required')
    if (authority.get('state') != 'HUMAN_AUTHORIZED_SECTION60_EPA2022_TRANSFER_AVAILABILITY'
            or authority.get('worker') != NAME or authority.get('fixed_tasks') != 2 or authority.get('cases') != list(CASES)
            or authority.get('max_auto_retry') != 0 or authority.get('result_sync') is not False
            or authority.get('input_main_acceptance') != INPUT_MAIN or authority.get('input_independent_acceptance') != INPUT_INDEPENDENT):
        raise RuntimeError('exact human-authorized two-case EPA transfer scope required')
    main, independent = read(INPUT_MAIN), read(INPUT_INDEPENDENT)
    if (main.get('state'), main.get('main'), main.get('input_acceptance'), main.get('task_id')) != (
            'PASS_FIXED_EPA2022_INPUT_CONSTRUCTION_ONLY', 'PASS', True, 't28622'):
        raise RuntimeError('actual main t28622 input acceptance required before successor')
    if (independent.get('state'), independent.get('independent'), independent.get('task_id')) != (
            'INPUT_ACCEPTED', 'PASS_FIXED_COHORT_2022_INPUT_ONLY', 't28622'):
        raise RuntimeError('actual independent t28622 input acceptance required before successor')
    worker = worker_module()
    if read(CONFIG) != worker.binding_definition() or tuple(worker.CASES) != CASES:
        raise RuntimeError('fixed two-case EPA transfer binding differs')
    if worker.binding_definition()['execution'] != dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600,
            allowed_nodes=list(worker.NODES), blas_threads=1, max_auto_retry=0, result_sync=False):
        raise RuntimeError('fixed EPA transfer resource contract differs')
    return worker


def members():
    values = []
    for path in (WORKER, CONFIG):
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'): ast.parse(body, feature_version=(3, 10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new EPA transfer source pair exceeds retained64KiB wire')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected EPA transfer request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepare():
    worker = require_reviews(); wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_EPA_TRANSFER_SOURCE_PAIR', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix()))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([row['name'] for row in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA transfer source stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA transfer source stderr'), stdout.channel.recv_exit_status())
        result = retain('installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
        raise RuntimeError('new EPA transfer source placement unconfirmed; no replay')
    report = dict(state='NEW_EPA_TRANSFER_SOURCE_PAIR_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False)
    save('prepared', report); return report


def descriptor(case, node):
    worker = worker_module()
    if case not in CASES or node not in worker.NODES: raise ValueError('one fixed EPA transfer case and approved CPU node required')
    command = shlex.join(['timeout', '3600s', 'env', *[key + '=' + value for key, value in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), '--case', case, '--write'])
    return dict(case=case, node=node, command=command, cwd=worker.ROOT.as_posix(), output=worker.specification(case)['output'],
        signature='sensing-compressibility/' + NAME + '/' + case,
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    if Path(str(BASE) + '.' + item['case'] + '.submission_intent.json').exists():
        raise RuntimeError('this EPA transfer case actual opportunity consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('EPA transfer case already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.loads(line).get('signature') == item['signature'] for line in stream if line.strip()):
                raise RuntimeError('EPA transfer case archived; no replay')


def submit(case, node):
    worker = require_reviews(); item = descriptor(case, node); require_unattempted(item)
    _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != dict(state='NEW_EPA_TRANSFER_SOURCE_PAIR_INSTALLED_ONLY',
            members=inventory, snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False):
        raise RuntimeError('new EPA transfer installed source pair required')
    inputs = worker.source_inputs(case)
    save(case + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_EPA_TRANSFER_NODE_ADMISSION'))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), case, json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=ENV)
        facts = retain(case + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or not 0 <= time.time() - facts.get('captured_epoch', 0) <= 120
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or len(facts.get('inputs', [])) != len(inputs) or {row.get('role') for row in facts['inputs']} != set(inputs)
            or any(row.get('ready') is not True or row.get('path') != inputs[row['role']]['path'] for row in facts['inputs'])):
        raise RuntimeError('selected-node EPA transfer admission incomplete; no later remote/CLI')
    save(case + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch']))
    # The original CLI exposes retry0/protection/sync controls unavailable in MCP submit.
    argv = [records.CLI, 'submit', '--description', 'EPA88101 fixed2022 transfer availability ' + case,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Unchanged own training basis and original prefix grid on fixed2022 inputs; no refit, decoder, SVD or future observation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(case + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole EPA transfer CLI uncertain; no later remote/CLI/replay') from exc
    save(case + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole EPA transfer CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError('actual EPA transfer queue binding differs')
    report = dict(item, state='EPA2022_TRANSFER_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(case + '.submission_receipt', report); return report


def collect(case):
    worker = require_reviews(); receipt = read(Path(str(BASE) + '.' + case + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(case, receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='EPA2022_TRANSFER_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original EPA transfer receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1, ram_mb=4096, allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError('original EPA transfer task identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='EPA_TRANSFER_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original EPA transfer terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], case=case, node=item['node'], uid=1004, gid=1008)
    save(case + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'],
        original_exit_token=task['exit_status_token'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(case + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original EPA transfer exit/result differs')
    if task['exit_code']:
        save(case + '.failure', value); raise RuntimeError('EPA transfer original failure retained; no replay')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small EPA transfer complete bytes differ')
    original = json.loads(body)
    if any(type(original.get(key)) is not type(expected) or original[key] != expected for key, expected in wanted.items()):
        raise RuntimeError('EPA transfer original embedded identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals') / case; destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first small EPA transfer original copy differs')
    report = dict(state='EPA_TRANSFER_FIRST_SMALL_ORIGINAL_COPIED_PENDING_ACCEPTANCE', case=case, task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save(case + '.first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--case', choices=CASES); parser.add_argument('--node'); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare()
        elif args.phase == 'submit': report = submit(args.case, args.node)
        else: report = collect(args.case)
        code = 0
    except Exception as exc: report = dict(state='HOLD_EPA_TRANSFER_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'EPA_TRANSFER_NOT_TERMINAL_NO_SESSION': save(str(args.case or 'source') + '.' + args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
