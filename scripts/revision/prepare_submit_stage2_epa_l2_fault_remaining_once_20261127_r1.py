"""One unconsumed EPA L2 owner batch per invocation, after three first-batch acceptances."""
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
import prepare_submit_stage2_epa_fault_panel_once_20261125_r2 as retained
import stage2_epa_l2_fault_remaining_20261127_r1 as worker

# Only these settled pure helpers and static protocols are reused. No prior
# actual entry is invoked, and no previous module global is changed.
protocol, LOCAL, access, records = retained.protocol, retained.LOCAL, retained.access, retained.records
NODE, ENV = retained.NODE, retained.ENV
prepared, queue_audit, check_row, terminal_row = retained.prepared, retained.queue_audit, retained.check_row, retained.terminal_row
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
DESTINATIONS = LOCAL / 'logs' / (NAME + '_originals')
WORKER, CONFIG = 'scripts/revision/' + NAME + '.py', 'configs/' + NAME + '.json'
CONTROLLER = 'scripts/revision/' + Path(__file__).name
REVIEW, WORKER_REVIEW = 'logs/' + NAME + '_controller_independent_review.json', 'logs/' + NAME + '_independent_review.json'
AUTHORITY = 'logs/stage2_epa_l2_remaining_authority_20261127_r1.json'
FIRST_ACCEPTED = 'logs/stage2_epa_l2_three_first_batches_acceptance_20261127_r1.json'
PLAN_ACCEPTED = 'logs/sensing_three_successors_result_acceptance_20261127_r1.json'
PLAN_ORIGINAL = 'logs/stage2_epa_join_and_l2_plan_20261126_r1_originals/l2_plan/complete.json'
PLAN_INDEPENDENT = 'logs/stage2_epa_l2_t39085_result_independent_review_20261127_r1.json'
SUBMITTED = 'EPA_L2_FAULT_OWNER_BLOCK_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'EPA_L2_FAULT_OWNER_BLOCK_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def require_plan(read_record=read):
    accepted, plan = read_record(PLAN_ACCEPTED), read_record(PLAN_ORIGINAL)
    independent = read_record(PLAN_INDEPENDENT)
    task = accepted.get('tasks', {}).get('t39085', {})
    if ((accepted.get('state'), task.get('main'), task.get('original_exit_code'), task.get('original'),
            independent.get('independent'), independent.get('task_id'), independent.get('original')) !=
            ('THREE_ORIGINAL_TASKS_ACCEPTED_WITHIN_THEIR_DISTINCT_SCOPES',
             'PASS_ORIGINAL_L2_TRAINING_ASSET_OWNER_PLAN_ONLY', 0, PLAN_ORIGINAL, 'PASS', 't39085', PLAN_ORIGINAL)):
        raise RuntimeError('original L2 ownership plan needs main and independent acceptance')
    if ((plan.get('schema'), plan.get('scheduler_task_id'), plan.get('case'), plan.get('state'),
            plan.get('nominal_fault_coordinates'), plan.get('random_replicates'), plan.get('future_read'),
            plan.get('validation_payload_read'), plan.get('batch_count'), plan.get('new_owner_coordinates')) !=
            (worker.PLAN_NAME, 't39085', worker.CASE, 'L2_TRAINING_ASSET_FAULT_OWNER_PLAN_PUBLISHED_NOT_SCORED',
             8800, 99, False, False, 245, 7782)):
        raise RuntimeError('actual accepted L2 ownership summary differs')
    if plan['batch_rows'] != worker.ALL_BATCH_ROWS:
        raise RuntimeError('actual original245-batch rows differ; do not repartition owners')
    return plan


def require_first_acceptance(read_record=read):
    accepted = read_record(FIRST_ACCEPTED)
    if ((accepted.get('state'), accepted.get('main')) !=
            ('ALL_THREE_ORIGINAL_L2_FIRST_BATCHES_ACCEPTED_FOR_STAGED_CONTINUATION', 'PASS')
            or sorted(accepted.get('accepted_task_ids', [])) != ['t42184','t42185','t42186']
            or not isinstance(accepted.get('independent'), str)):
        raise RuntimeError('all three original first batches need main and independent acceptance')
    if read_record(accepted['independent']).get('independent') != 'PASS':
        raise RuntimeError('all three original first-batch independent acceptance absent')
    return accepted


def require_reviews(read_record=read):
    source, controller, authority = (read_record(p) for p in (WORKER_REVIEW, REVIEW, AUTHORITY))
    if ((source.get('independent'), source.get('reviewed_worker'), source.get('reviewed_config')) != ('PASS', WORKER, CONFIG)
            or (controller.get('independent'), controller.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new EPA L2 batch source and controller reviews required')
    if (authority.get('state'), authority.get('future_read')) != (
            'HUMAN_AUTHORIZED_L2_REMAINING242_STAGED_CONTINUATION', False):
        raise RuntimeError('current explicit remaining242 staged-continuation authority required')
    require_first_acceptance(read_record)
    if read_record(CONFIG) != worker.definition():
        raise RuntimeError('new EPA L2 batch configuration differs')
    return require_plan(read_record)


def members():
    values = []
    for name in (WORKER, CONFIG):
        body = (LOCAL / name).read_bytes()
        if name.endswith('.py'):
            ast.parse(body, filename=name, feature_version=(3, 10))
        values.append(dict(name=Path(name).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values, separators=(',', ':')).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new EPA L2 batch source pair exceeds original installer bound')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI, reconnect or replay')
    return json.loads(reply.stdout)


def prepare():
    require_reviews()
    wire, inventory = members()
    save('source.installation_intent', dict(state='CONSUMED_BEFORE_NEW_L2_FAULT_BLOCK_SOURCE_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA L2 batch install stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA L2 batch install stderr'), stdout.channel.recv_exit_status())
        report = retain('source.installation_result', reply, session.selected_gateway)
    if report != prepared(inventory):
        raise RuntimeError('exclusive new EPA L2 batch source installation unconfirmed')
    save('source.prepared', report)
    return report


def bound_spec(batch, plan):
    spec = worker.specification(batch)
    actual = {r[0]: r[1:] for r in plan['batch_rows']}.get(batch)
    expected = spec['expected_complete']
    if (actual != [worker.BATCHES[batch], worker.COUNTS[batch]] or spec['case'] != worker.CASE
            or expected.get('owner_plan_task') != 't39085' or expected.get('batch') != batch
            or expected.get('original_budget') != actual[0] or expected.get('computed_owner_coordinates') != actual[1]
            or expected.get('daily_columns') != 2 * actual[1]):
        raise RuntimeError('new batch counts differ from accepted actual owner-plan summary')
    return spec


def descriptor(batch, node, plan):
    if node not in worker.NODES:
        raise ValueError('one approved original CPU node required')
    spec = bound_spec(batch, plan)
    resources = spec['resources']
    if (resources['cpu_cores'], resources['ram_mib'], resources['timeout_seconds']) != (1, 4096, 14400):
        raise RuntimeError('original batch resource scope differs')
    command = shlex.join(['timeout', '14400s', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--batch', batch, '--write'])
    return dict(batch=batch, case=spec['case'], node=node, cmd=command, cwd=worker.ROOT.as_posix(),
        output=spec['output'], signature='sensing-compressibility/' + NAME + '/' + batch,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def submit(batch, node):
    plan = require_reviews()
    item = descriptor(batch, node, plan)
    if Path(f'{BASE}.{batch}.submission_intent.json').exists():
        raise RuntimeError('original new L2 batch sole actual opportunity consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('original new L2 batch identity archived; no replay')
    before = queue_audit(item, records.queue_tasks())
    _, inventory = members()
    if read(Path(f'{BASE}.source.prepared.json').relative_to(LOCAL)) != prepared(inventory):
        raise RuntimeError('new L2 batch exclusive source installation not confirmed')
    inputs = dict(worker.source_inputs(batch), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save(batch + '.submission_intent', dict(item, state='CONSUMED_BEFORE_SOLE_L2_OWNER_BLOCK_NODE_ADMISSION', queue_before=before))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), item['case'], json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain(batch + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
    after = queue_audit(item, records.queue_tasks())
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, item['case'], 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != worker.source_bindings_expected()
            or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read', 'scientific_execution', 'capacity_reserved'))
            or not 0 <= time.monotonic() - started <= 120 or len(facts.get('inputs', [])) != len(inputs)
            or {r['role']: r['path'] for r in facts['inputs'] if r.get('ready') is True} !=
            {k: r['path'] for k, r in inputs.items()}):
        raise RuntimeError('fresh L2 owner-batch dependency/source/runtime/resource admission incomplete')
    save(batch + '.fresh_admission', dict(item, queue_before=before, queue_after=after, input_count=len(inputs),
        owner_plan_task_id='t39085', actual_plan_batch=next(r for r in plan['batch_rows'] if r[0] == batch),
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims', capacity_reserved=False,
        **{k: facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EPA L2 unique fault owners ' + batch,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'Only direct owners assigned by accepted EPA L2 training-based fault plan; reuse frozen fits/lambda and normal daily scores; preserve all aliases and weights; no future, tuning, peer replay or normal recomputation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(batch + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole L2 owner batch CLI uncertain; no replay') from exc
    save(batch + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    found = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(found) != 1:
        raise RuntimeError('sole L2 owner batch submission unconfirmed; no replay')
    task_id = found[0]
    check_row(records.exact_queue_records([task_id])[task_id], item, task_id)
    receipt = dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False)
    save(batch + '.receipt', receipt)
    return receipt


def expected_complete(batch, task_id, node, plan):
    return dict(bound_spec(batch, plan)['expected_complete'], scheduler_task_id=task_id, node=node, uid=1004, gid=1008)


def collect(batch):
    plan = require_reviews()
    destination = DESTINATIONS / batch
    if Path(f'{BASE}.{batch}.readback_intent.json').exists() or destination.exists():
        raise RuntimeError('original L2 owner batch small collection consumed')
    receipt = read(Path(f'{BASE}.{batch}.receipt.json').relative_to(LOCAL))
    task_id = receipt['task_id']
    item = descriptor(batch, receipt['node'], plan)
    if receipt != dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original L2 owner batch receipt differs')
    row = records.exact_queue_records([task_id])[task_id]
    check_row(row, item, task_id)
    if not terminal_row(row):
        return dict(state=NOT_TERMINAL, task_id=task_id, status=row.get('status'))
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task_id + '_')
            or row.get('log_path') != '/tmp/sched_' + task_id + '.log'):
        raise RuntimeError('original L2 owner batch terminal exit/token/log missing')
    wanted = expected_complete(batch, task_id, item['node'], plan)
    save(batch + '.readback_intent', dict(task_id=task_id, node=item['node'], original_exit_path=row['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task_id, row['exit_status_path'],
            row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted), environment=ENV)
        result = retain(batch + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (result.get('task_id'), result.get('node'), result.get('original_exit_code'), result.get('original_exit_token_matches')) != (
            task_id, item['node'], row['exit_code'], True):
        raise RuntimeError('original L2 owner batch exit binding differs')
    if row['exit_code']:
        raise RuntimeError('original L2 owner batch failed; bounded log retained, no replay')
    if result.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path') != item['output'] + '/complete.json':
        raise RuntimeError('original L2 owner batch report path differs')
    body = base64.b64decode(result['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != result.get('bytes'):
        raise RuntimeError('original L2 owner batch small bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('original L2 owner batch summary differs from accepted plan')
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('original L2 owner batch first small copy differs')
    report = dict(state='EPA_L2_FAULT_OWNER_BLOCK_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task_id,
        batch=batch, node=item['node'], original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(batch + '.first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--batch', choices=tuple(worker.BATCHES))
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv)
    label = args.batch or 'source'
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if (args.phase != 'prepare') != (args.batch is not None) or (args.phase == 'submit') != (args.node is not None):
            raise ValueError('prepare has no batch/node; submit needs batch/node; collect needs only batch')
        report = prepare() if args.phase == 'prepare' else submit(args.batch, args.node) if args.phase == 'submit' else collect(args.batch)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get('state') != NOT_TERMINAL:
        save(label + '.' + args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
