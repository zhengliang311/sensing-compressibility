"""Two authorized EPA successors: L1 stored join and L2 training-only owner plan."""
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
import prepare_submit_stage2_epa_fault_panel_once_20261125_r2 as retained

LOCAL, access, records, protocol = retained.LOCAL, retained.access, retained.records, retained.protocol
ENV = retained.ENV
NAME = 'stage2_epa_join_and_l2_plan_20261126_r1'
BASE = LOCAL / 'logs' / NAME
CONTROLLER = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
AUTHORITY = 'logs/sensing_three_successors_authority_20261126_r1.json'
WORKERS = dict(l1_join='stage2_epa_l1_fault_join_20261126_r1', l2_plan='stage2_epa_l2_fault_plan_20261126_r1')
SUBMITTED = 'EPA_NEW_JOIN_OR_PLAN_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'EPA_ORIGINAL_JOIN_OR_PLAN_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(action, label, value):
    with Path(str(BASE) + '.' + action + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def worker_for(action):
    return importlib.import_module(WORKERS[action])


def require_reviews(action):
    worker = worker_for(action)
    review = read('logs/' + worker.NAME + '_independent_review.json')
    controller = read(REVIEW)
    if ((review.get('independent'), review.get('reviewed_worker'), review.get('reviewed_config')) !=
            ('PASS', 'scripts/revision/' + worker.NAME + '.py', 'configs/' + worker.NAME + '.json')
            or (controller.get('independent'), controller.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new source/config/controller independent reviews required')
    authority = read(AUTHORITY)
    if authority.get('state') != 'HUMAN_AUTHORIZED_L1_JOIN_EEA_VALIDATION_L2_PLAN' or authority.get('future_read') is not False:
        raise RuntimeError('current three-successor authority required')
    if read('configs/' + worker.NAME + '.json') != worker.definition():
        raise RuntimeError('new worker/config definition differs')
    if action == 'l1_join':
        progress = read('logs/sensing_eea_epa_progress_20261126_r1.json')
        if progress['epa_l1']['main_review'] != 'PASS_SIX_NEW_ORIGINAL_SUMMARIES_ONLY_PENDING_STORED_JOIN':
            raise RuntimeError('six new original summaries need main acceptance')
        if read(progress['epa_l1']['independent_review']).get('independent_review') != 'PASS_SMALL_ORIGINAL_SUMMARIES_ONLY':
            raise RuntimeError('six new original summaries need independent acceptance')
        prior = read('logs/stage2_epa_l1_fault_blocks_20261125_r1.random23_33.summary_independent_review.json')
        if prior.get('state') != 'summary_PASS_pending_stored_join' or prior.get('main_review') != 'PASS_SMALL_ORIGINAL_SUMMARY_ONLY':
            raise RuntimeError('original seventh small summary acceptance missing')
        first = read('logs/stage2_epa_l1_fault_blocks_20261125_r1_first_three.accepted.json')
        if (first.get('main'), first.get('independent'), first.get('task_ids')) != (
                'PASS_FIRST_THREE_ORIGINAL_COMPUTATIONS_AND_STORED_ARTIFACTS_ONLY',
                'PASS_FIRST_THREE_ORIGINAL_COMPUTATIONS_AND_STORED_ARTIFACTS_ONLY', ['t38238', 't38239', 't38240']):
            raise RuntimeError('original three stored-block acceptances required for reuse')
    else:
        pilot = read('logs/stage2_epa_persistent_fault_panel_20261125_r2_l2_pilot.accepted.json')
        if (pilot.get('task_id'), pilot.get('original_exit_code'), pilot.get('main'), pilot.get('independent')) != (
                't38232', 0, 'PASS_ORIGINAL_L2_FIXED_PLACEMENT_FAULT_PILOT_ONLY',
                'PASS_ORIGINAL_L2_FIXED_PLACEMENT_FAULT_PILOT_ONLY'):
            raise RuntimeError('accepted original L2 pilot required')
    return worker


def members(action):
    worker = worker_for(action)
    paths = ['scripts/revision/' + worker.NAME + '.py', 'configs/' + worker.NAME + '.json']
    if action == 'l1_join':
        paths.append('scripts/revision/' + worker.NAME + '_stored.py')
    values = []
    for path in paths:
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'):
            ast.parse(body, filename=path, feature_version=(3, 10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values, separators=(',', ':')).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new source installation exceeds original64KiB wire')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def retain(action, label, reply, gateway):
    save(action, label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; stop all remote/CLI, no replay')
    return json.loads(reply.stdout)


def prepare(action):
    worker = require_reviews(action)
    wire, inventory = members(action)
    save(action, 'installation_intent', dict(state='CONSUMED_BEFORE_NEW_SOURCE_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new EPA install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new EPA install stderr'), stdout.channel.recv_exit_status())
        result = retain(action, 'installation_result', reply, session.selected_gateway)
    if result != retained.prepared(inventory):
        raise RuntimeError('exclusive new source installation unconfirmed')
    save(action, 'prepared', result)
    return result


def descriptor(action, node):
    worker = worker_for(action)
    spec = worker.specification()
    resource = spec['resources']
    if node not in worker.NODES or (resource['cpu_cores'], resource['ram_mib']) != (1, 4096):
        raise ValueError('one original CPU node and1CPU/4GiB required')
    if not 0 < resource['timeout_seconds'] <= 3600:
        raise ValueError('bounded join/plan limit required')
    cmd = shlex.join(['timeout', str(resource['timeout_seconds']) + 's', 'env',
        *[k + '=' + v for k, v in ENV.items()], worker.PYTHON.as_posix(), '-B',
        (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), '--write'])
    return dict(action=action, case=spec['case'], node=node, output=spec['output'], cmd=cmd,
        cwd=worker.ROOT.as_posix(), signature='sensing-compressibility/' + worker.NAME,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def no_existing(item):
    if any(r.get('signature') == item['signature'] for r in records.queue_tasks()):
        raise RuntimeError('original new signature exists; no duplicate')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line and json.loads(line).get('signature') == item['signature'] for line in stream):
                raise RuntimeError('original new signature archived; no duplicate')


def submit(action, node):
    worker = require_reviews(action)
    item = descriptor(action, node)
    if Path(str(BASE) + '.' + action + '.submission_intent.json').exists():
        raise RuntimeError('sole opportunity consumed')
    no_existing(item)
    _, inventory = members(action)
    if read(Path(str(BASE) + '.' + action + '.prepared.json').relative_to(LOCAL)) != retained.prepared(inventory):
        raise RuntimeError('original exclusive source installation required')
    inputs = dict(worker.source_inputs(), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save(action, 'submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_NODE_ADMISSION'))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(retained.NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), item['case'], json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain(action, 'visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, item['case'], 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != worker.source_bindings_expected()
            or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read', 'scientific_execution', 'capacity_reserved'))
            or not 0 <= time.monotonic() - started <= 120
            or len(facts.get('inputs', [])) != len(inputs)
            or {r['role']: r['path'] for r in facts['inputs'] if r.get('ready') is True} !=
                {k: r['path'] for k, r in inputs.items()}):
        raise RuntimeError('actual new input/runtime/resource admission incomplete')
    no_existing(item)
    save(action, 'fresh_admission', dict(item, input_count=len(inputs), capacity_reserved=False,
        final_resource_admission='unchanged_Scheduleurm_live_claim_headroom_node_policy',
        **{k: facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EPA new ' + action, '--cmd', item['cmd'], '--cwd', item['cwd'],
        '--signature', item['signature'], '--project', 'sensing-compressibility', '--cpu', '1', '--ram-mb', '4096',
        '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt',
        '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node, '--allow-cpu-training',
        '--cpu-training-justification', 'Original saved statistics join or L2 training-ID ownership plan only; no prediction replay, no tuning, no future.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True,
            encoding='utf-8', timeout=60, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(action, 'submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('new original CLI uncertain; no later remote or replay') from exc
    save(action, 'submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    found = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(found) != 1:
        raise RuntimeError('new original submission unconfirmed; no replay')
    task_id = found[0]
    retained.check_row(records.exact_queue_records([task_id])[task_id], item, task_id)
    receipt = dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False)
    save(action, 'receipt', receipt)
    return receipt


def collect(action):
    worker = require_reviews(action)
    destination = LOCAL / 'logs' / (NAME + '_originals') / action
    if Path(str(BASE) + '.' + action + '.readback_intent.json').exists() or destination.exists():
        raise RuntimeError('original small collection consumed')
    receipt = read(Path(str(BASE) + '.' + action + '.receipt.json').relative_to(LOCAL))
    task = receipt['task_id']
    item = descriptor(action, receipt['node'])
    if receipt != dict(item, state=SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original receipt differs')
    row = records.exact_queue_records([task])[task]
    retained.check_row(row, item, task)
    if not retained.terminal_row(row):
        return dict(state=NOT_TERMINAL, task_id=task, status=row.get('status'))
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task + '_')
            or row.get('log_path') != '/tmp/sched_' + task + '.log'):
        raise RuntimeError('original terminal exit/token/node/log missing')
    wanted = dict(worker.specification()['expected_complete'], scheduler_task_id=task, node=item['node'], uid=1004, gid=1008)
    save(action, 'readback_intent', dict(task_id=task, node=item['node'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task, row['exit_status_path'],
            row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(action, 'readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (
            task, item['node'], row['exit_code'], True):
        raise RuntimeError('original small exit binding differs')
    if row['exit_code']:
        raise RuntimeError('original compute failure retained; no replay')
    if value.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path') != item['output'] + '/complete.json':
        raise RuntimeError('original summary path differs')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'):
        raise RuntimeError('original summary size differs')
    summary = json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k] != v for k, v in wanted.items()):
        raise RuntimeError('original embedded summary identity differs')
    destination.mkdir(parents=True, exist_ok=False)
    target = destination / 'complete.json'
    with target.open('xb') as stream:
        stream.write(body)
    if target.read_bytes() != body:
        raise RuntimeError('first original small copy differs')
    result = dict(state='FIRST_ORIGINAL_SMALL_RESULT_COPIED_PENDING_ACCEPTANCE', action=action, task_id=task,
        original=target.relative_to(LOCAL).as_posix(), original_bytes=len(body), original_exit_code=0,
        original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(action, 'first_copy', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--action', choices=tuple(WORKERS), required=True)
    parser.add_argument('--node', choices=tuple('node%03d' % i for i in range(1, 7)))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve() or (args.phase == 'submit') != (args.node is not None):
            raise ValueError('canonical cwd; only submit requires one fixed node')
        result = prepare(args.action) if args.phase == 'prepare' else submit(args.action, args.node) if args.phase == 'submit' else collect(args.action)
        code = 0
    except Exception as exc:
        result = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if result.get('state') != NOT_TERMINAL:
        save(args.action, args.phase + '.disposition', result)
    print(json.dumps(result, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
