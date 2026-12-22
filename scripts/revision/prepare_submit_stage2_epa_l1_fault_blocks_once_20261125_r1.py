"""One EPA L1 fault-owner block per explicit invocation; accepted plan is required."""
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
import stage2_epa_l1_fault_blocks_20261125_r1 as worker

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
AUTHORITY = 'logs/stage2_epa_persistent_fault_panel_20261125_r2_human_authority.json'
PLAN_ACCEPTED = 'logs/stage2_epa_persistent_fault_panel_20261125_r2_l1_plan.accepted.json'
PLAN_ORIGINAL = 'logs/stage2_epa_persistent_fault_panel_20261125_r2_originals/l1_plan/complete.json'
SUBMITTED = 'EPA_L1_FAULT_OWNER_BLOCK_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'EPA_L1_FAULT_OWNER_BLOCK_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def require_plan(read_record=read):
    accepted, plan = read_record(PLAN_ACCEPTED), read_record(PLAN_ORIGINAL)
    if ((accepted.get('state'), accepted.get('main_review'), accepted.get('independent'),
            accepted.get('task_id'), accepted.get('original_exit_code'), accepted.get('original')) !=
            ('MAIN_AND_INDEPENDENT_ACCEPTED_L1_GLOBAL_FAULT_OWNERSHIP_PLAN',
             'PASS_L1_GLOBAL_FAULT_OWNERSHIP_PLAN', 'PASS_L1_GLOBAL_FAULT_OWNERSHIP_PLAN',
             't38233', 0, PLAN_ORIGINAL)):
        raise RuntimeError('original L1 ownership plan needs main and independent acceptance')
    if ((plan.get('schema'), plan.get('scheduler_task_id'), plan.get('action'), plan.get('case'),
            plan.get('state'), plan.get('nominal_fault_coordinates'), plan.get('random_replicates'),
            plan.get('future_read'), plan.get('validation_payload_read')) !=
            ('stage2_epa_persistent_fault_panel_20261125_r2', 't38233', 'l1_plan', 'L1__full_training',
             'L1_TRAINING_ID_FAULT_OWNERSHIP_PLAN_PUBLISHED_NOT_SCORED', 8800, 99, False, False)
            or set(plan.get('blocks', {})) != set(worker.BLOCKS)):
        raise RuntimeError('actual accepted L1 ownership summary differs')
    return plan


def require_reviews(read_record=read):
    source, controller, authority = (read_record(p) for p in (WORKER_REVIEW, REVIEW, AUTHORITY))
    if ((source.get('independent'), source.get('reviewed_worker'), source.get('reviewed_config')) != ('PASS', WORKER, CONFIG)
            or (controller.get('independent'), controller.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new EPA L1 block source and controller reviews required')
    if (authority.get('state'), authority.get('future_read'), authority.get('retired_pilot_task_id')) != (
            'HUMAN_AUTHORIZED_EPA_L1_OWNER_PLAN_BATCHES_AND_L2_OWN_PILOT', False, 't38209'):
        raise RuntimeError('current explicit EPA L1 batch authority required')
    if read_record(CONFIG) != worker.definition():
        raise RuntimeError('new EPA L1 block configuration differs')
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
        raise RuntimeError('new EPA L1 block source pair exceeds original installer bound')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI, reconnect or replay')
    return json.loads(reply.stdout)


def prepare():
    require_reviews()
    wire, inventory = members()
    save('source.installation_intent', dict(state='CONSUMED_BEFORE_NEW_L1_FAULT_BLOCK_SOURCE_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA L1 block install stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA L1 block install stderr'), stdout.channel.recv_exit_status())
        report = retain('source.installation_result', reply, session.selected_gateway)
    if report != prepared(inventory):
        raise RuntimeError('exclusive new EPA L1 block source installation unconfirmed')
    save('source.prepared', report)
    return report


def bound_spec(block, plan):
    if block not in worker.BLOCKS:
        raise ValueError('one original L1 owner block required')
    spec = worker.specification(block)
    actual = plan['blocks'][block]
    expected = spec['expected_complete']
    if (spec['case'] != 'L1__full_training' or expected.get('owner_plan_task') != 't38233'
            or expected.get('block') != block
            or expected.get('nominal_fault_coordinates') != actual['nominal_coordinates']
            or expected.get('computed_owner_coordinates') != actual['new_owner_coordinates']
            or expected.get('daily_columns') != 2 * actual['new_owner_coordinates']):
        raise RuntimeError('new block counts differ from accepted actual owner-plan summary')
    return spec


def descriptor(block, node, plan):
    if node not in worker.NODES:
        raise ValueError('one approved original CPU node required')
    spec = bound_spec(block, plan)
    resources = spec['resources']
    if (resources['cpu_cores'], resources['ram_mib'], resources['timeout_seconds']) != (1, 4096, 14400):
        raise RuntimeError('original block resource scope differs')
    command = shlex.join(['timeout', '14400s', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--block', block, '--write'])
    return dict(block=block, case=spec['case'], node=node, cmd=command, cwd=worker.ROOT.as_posix(),
        output=spec['output'], signature='sensing-compressibility/' + NAME + '/' + block,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def submit(block, node):
    plan = require_reviews()
    item = descriptor(block, node, plan)
    if Path(f'{BASE}.{block}.submission_intent.json').exists():
        raise RuntimeError('original new L1 block sole actual opportunity consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('original new L1 block identity archived; no replay')
    before = queue_audit(item, records.queue_tasks())
    _, inventory = members()
    if read(Path(f'{BASE}.source.prepared.json').relative_to(LOCAL)) != prepared(inventory):
        raise RuntimeError('new L1 block exclusive source installation not confirmed')
    inputs = dict(worker.source_inputs(block), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save(block + '.submission_intent', dict(item, state='CONSUMED_BEFORE_SOLE_L1_OWNER_BLOCK_NODE_ADMISSION', queue_before=before))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), item['case'], json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain(block + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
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
        raise RuntimeError('fresh L1 owner-block dependency/source/runtime/resource admission incomplete')
    save(block + '.fresh_admission', dict(item, queue_before=before, queue_after=after, input_count=len(inputs),
        owner_plan_task_id='t38233', actual_plan_block=plan['blocks'][block],
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims', capacity_reserved=False,
        **{k: facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EPA L1 unique fault owners ' + block,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'Only direct owners assigned by accepted EPA L1 training-based fault plan; reuse frozen fits/lambda and normal daily scores; preserve all aliases and weights; no future, tuning, peer replay or normal recomputation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(block + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole L1 owner block CLI uncertain; no replay') from exc
    save(block + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    found = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(found) != 1:
        raise RuntimeError('sole L1 owner block submission unconfirmed; no replay')
    task_id = found[0]
    check_row(records.exact_queue_records([task_id])[task_id], item, task_id)
    receipt = dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False)
    save(block + '.receipt', receipt)
    return receipt


def expected_complete(block, task_id, node, plan):
    return dict(bound_spec(block, plan)['expected_complete'], scheduler_task_id=task_id, node=node, uid=1004, gid=1008)


def collect(block):
    plan = require_reviews()
    destination = DESTINATIONS / block
    if Path(f'{BASE}.{block}.readback_intent.json').exists() or destination.exists():
        raise RuntimeError('original L1 owner block small collection consumed')
    receipt = read(Path(f'{BASE}.{block}.receipt.json').relative_to(LOCAL))
    task_id = receipt['task_id']
    item = descriptor(block, receipt['node'], plan)
    if receipt != dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original L1 owner block receipt differs')
    row = records.exact_queue_records([task_id])[task_id]
    check_row(row, item, task_id)
    if not terminal_row(row):
        return dict(state=NOT_TERMINAL, task_id=task_id, status=row.get('status'))
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task_id + '_')
            or row.get('log_path') != '/tmp/sched_' + task_id + '.log'):
        raise RuntimeError('original L1 owner block terminal exit/token/log missing')
    wanted = expected_complete(block, task_id, item['node'], plan)
    save(block + '.readback_intent', dict(task_id=task_id, node=item['node'], original_exit_path=row['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task_id, row['exit_status_path'],
            row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted), environment=ENV)
        result = retain(block + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (result.get('task_id'), result.get('node'), result.get('original_exit_code'), result.get('original_exit_token_matches')) != (
            task_id, item['node'], row['exit_code'], True):
        raise RuntimeError('original L1 owner block exit binding differs')
    if row['exit_code']:
        raise RuntimeError('original L1 owner block failed; bounded log retained, no replay')
    if result.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path') != item['output'] + '/complete.json':
        raise RuntimeError('original L1 owner block report path differs')
    body = base64.b64decode(result['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != result.get('bytes'):
        raise RuntimeError('original L1 owner block small bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('original L1 owner block summary differs from accepted plan')
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('original L1 owner block first small copy differs')
    report = dict(state='EPA_L1_FAULT_OWNER_BLOCK_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task_id,
        block=block, node=item['node'], original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(block + '.first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--block', choices=tuple(worker.BLOCKS))
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv)
    label = args.block or 'source'
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if (args.phase != 'prepare') != (args.block is not None) or (args.phase == 'submit') != (args.node is not None):
            raise ValueError('prepare has no block/node; submit needs block/node; collect needs only block')
        report = prepare() if args.phase == 'prepare' else submit(args.block, args.node) if args.phase == 'submit' else collect(args.block)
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
