"""New EPA L2 pilot and L1 owner plan, each admitted and submitted exactly once."""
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
import stage2_epa_persistent_fault_panel_20261125_r2 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
DESTINATIONS = LOCAL / 'logs' / (NAME + '_originals')
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
CONTROLLER = 'scripts/revision/' + Path(__file__).name
WORKER_REVIEW = 'logs/' + NAME + '_independent_review.json'
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
ACCEPTED_PILOT = 'logs/stage2_epa_persistent_fault_pilot_20261125_r1.accepted.json'
ACTIONS = ('l2_pilot', 'l1_plan')
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
SUBMITTED = 'EPA_FAULT_NEW_TASK_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'EPA_FAULT_ORIGINAL_TASK_NOT_TERMINAL_NO_SESSION'

# Static original visibility protocol; no old actual entry or mutable globals.
_IMPORT = "if hasattr(worker,'load_math'):worker.load_math()"
_LOAD = """loaded=worker.modules(production=True)
source_bindings={role:str(pathlib.Path(module.__file__).resolve()) for role,module in loaded.items()}
if source_bindings!=worker.source_bindings_expected():raise RuntimeError('EPA original source bindings differ')"""
if protocol.NODE.count(_IMPORT) != 1 or protocol.NODE.count('worker.binding_definition()') != 1:
    raise RuntimeError('original visibility interface changed; review new consumer')
NODE = protocol.NODE.replace(
    'ram=int(sys.argv[8])', 'ram=int(sys.argv[8]);sys.path.insert(0,str(snapshot))'
).replace('worker.binding_definition()', 'worker.definition()').replace(_IMPORT, _LOAD).replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def require_reviews(read_record=read):
    source, controller, authority = (read_record(p) for p in (WORKER_REVIEW, REVIEW, AUTHORITY))
    if ((source.get('independent'), source.get('reviewed_worker'), source.get('reviewed_config')) !=
            ('PASS', WORKER, CONFIG) or
            (controller.get('independent'), controller.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new EPA panel worker/config and controller reviews required')
    pilot = read_record(ACCEPTED_PILOT)
    if ((pilot.get('state'), pilot.get('task_id'), pilot.get('case'), pilot.get('original_budget'),
            pilot.get('main'), pilot.get('independent'), pilot.get('original_exit_code')) !=
            ('MAIN_AND_INDEPENDENT_ACCEPTED_FIXED_PLACEMENT_FAULT_PILOT_ONLY', 't38209',
             'L1__full_training', 63, 'PASS_ORIGINAL_FIXED_PLACEMENT_FAULT_PILOT_ONLY',
             'PASS_ORIGINAL_FIXED_PLACEMENT_FAULT_PILOT_ONLY', 0)):
        raise RuntimeError('accepted original L1 pilot required, without new observation or replay')
    if ((authority.get('state'), authority.get('retired_pilot_task_id'), authority.get('new_worker'),
            authority.get('future_read')) !=
            ('HUMAN_AUTHORIZED_EPA_L1_OWNER_PLAN_BATCHES_AND_L2_OWN_PILOT', 't38209', WORKER, False)
            or authority.get('l1', {}).get('owner_plan_first') is not True
            or authority.get('l2_first_pilot', {}).get('original_budget') != 272
            or authority.get('l2_first_pilot', {}).get('later_l2_blocks_released') is not False):
        raise RuntimeError('current EPA owner-plan and L2 own-pilot authority required')
    if read_record(CONFIG) != worker.definition():
        raise RuntimeError('reviewed EPA panel configuration differs')


def members():
    values = []
    for name in (WORKER, CONFIG):
        body = (LOCAL / name).read_bytes()
        if name.endswith('.py'):
            ast.parse(body, filename=name, feature_version=(3, 10))
        values.append(dict(name=Path(name).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values, separators=(',', ':')).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new EPA source pair exceeds unchanged installer bound')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def prepared(inventory):
    return dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
                first_copy_bytes_compared=True, scientific_execution=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote or CLI, reconnect or replay')
    return json.loads(reply.stdout)


def prepare():
    require_reviews()
    wire, inventory = members()
    save('source.installation_intent', dict(state='CONSUMED_BEFORE_NEW_EPA_PANEL_SOURCE_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        reply = access.transport.Result(
            access.transport.channel_text(stdout.read(65537), 'new EPA source stdout'),
            access.transport.channel_text(stderr.read(65537), 'new EPA source stderr'), stdout.channel.recv_exit_status())
        report = retain('source.installation_result', reply, session.selected_gateway)
    if report != prepared(inventory):
        raise RuntimeError('exclusive new EPA source installation unconfirmed')
    save('source.prepared', report)
    return report


def descriptor(action, node):
    if action not in ACTIONS or node not in worker.NODES:
        raise ValueError('only the new L2 pilot or L1 plan and one approved CPU node are released')
    spec = worker.specification(action)
    resources = spec['resources']
    if (resources['cpu_cores'], resources['ram_mib']) != (1, 4096):
        raise RuntimeError('original new-task CPU/RAM allocation differs')
    if action == 'l2_pilot' and (spec['case'], spec['expected_complete'].get('original_budget'),
            resources['timeout_seconds']) != ('L2__full_training', 272, 14400):
        raise RuntimeError('L2 own 272 pilot scope/time limit differs')
    if action == 'l1_plan' and (spec['case'] != 'L1__full_training' or
            not 0 < resources['timeout_seconds'] <= 3600):
        raise RuntimeError('L1 training-only owner plan scope/time limit differs')
    cmd = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env',
        *[k + '=' + v for k, v in ENV.items()], worker.PYTHON.as_posix(), '-B',
        (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--action', action, '--write'])
    return dict(action=action, case=spec['case'], node=node, cmd=cmd, cwd=worker.ROOT.as_posix(),
        output=spec['output'], signature='sensing-compressibility/' + NAME + '/' + action,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def required_inputs(action):
    return dict(worker.source_inputs(action), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))


def queue_audit(item, rows):
    if any(r.get('signature') == item['signature'] for r in rows):
        raise RuntimeError('exact new EPA task identity already exists; no replay')
    active = [r for r in rows if r.get('status') not in ('done', 'failed', 'cancelled')]
    return dict(target_node_bound_task_ids=[r.get('id') for r in active if r.get('node') == item['node']],
        unassigned_eligible_task_ids=[r.get('id') for r in active
            if not r.get('node') and item['node'] in (r.get('allowed_nodes') or [])],
        resource_admission='original_scheduleurm_live_gate_headroom_and_claims', capacity_reserved=False)


def check_row(row, item, task_id):
    if row.get('id') != task_id or any(row.get(k) != item[k] for k in
            ('cmd', 'cwd', 'signature', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')):
        raise RuntimeError('original EPA queue identity/resources differ')


def submit(action, node):
    require_reviews()
    item = descriptor(action, node)
    if Path(f'{BASE}.{action}.submission_intent.json').exists():
        raise RuntimeError('new EPA task sole actual opportunity consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('new EPA task identity archived; no replay')
    before = queue_audit(item, records.queue_tasks())
    _, inventory = members()
    if read(Path(f'{BASE}.source.prepared.json').relative_to(LOCAL)) != prepared(inventory):
        raise RuntimeError('exclusive new EPA source installation not confirmed')
    inputs = required_inputs(action)
    save(action + '.submission_intent', dict(item,
        state='CONSUMED_BEFORE_SOLE_NEW_EPA_TASK_NODE_ADMISSION', queue_before=before))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), item['case'], json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain(action + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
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
        raise RuntimeError('fresh EPA original input/source/runtime/resource admission incomplete')
    save(action + '.fresh_admission', dict(item, queue_before=before, queue_after=after, input_count=len(inputs),
        stage='SOURCE_RUNTIME_VISIBILITY_AND_BASIC_LIVE_CHECK_NOT_CAPACITY_RESERVATION',
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims',
        **{k: facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EPA persistent-fault ' + action,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'New EPA L2 original272 fixed-placement fault pilot or L1 training-only ownership plan; original fits/lambda; accepted L1 pilot reused; no future, tuning or normal prediction recomputation.']
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(action + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole new EPA CLI uncertain; no replay') from exc
    save(action + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    found = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(found) != 1:
        raise RuntimeError('sole new EPA task submit outcome unconfirmed; no replay')
    task_id = found[0]
    check_row(records.exact_queue_records([task_id])[task_id], item, task_id)
    receipt = dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False)
    save(action + '.receipt', receipt)
    return receipt


def expected_complete(action, task_id, node):
    return dict(worker.specification(action)['expected_complete'],
        scheduler_task_id=task_id, node=node, uid=1004, gid=1008)


def terminal_row(row):
    return row.get('status') in ('done', 'failed') or (
        row.get('status') == 'running' and row.get('terminal_transition_deferred') is True
        and type(row.get('backend_finished_at')) in (int, float) and row['backend_finished_at'] > 0
        and type(row.get('exit_code')) is int)


def collect(action):
    require_reviews()
    if action not in ACTIONS:
        raise ValueError('only the new L2 pilot or L1 owner plan is released')
    destination = DESTINATIONS / action
    if Path(f'{BASE}.{action}.readback_intent.json').exists() or destination.exists():
        raise RuntimeError('new EPA original small collection consumed')
    receipt = read(Path(f'{BASE}.{action}.receipt.json').relative_to(LOCAL))
    task_id = receipt['task_id']
    item = descriptor(action, receipt['node'])
    if receipt != dict(item, state=SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original new EPA task receipt differs')
    row = records.exact_queue_records([task_id])[task_id]
    check_row(row, item, task_id)
    if not terminal_row(row):
        return dict(state=NOT_TERMINAL, task_id=task_id, status=row.get('status'))
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task_id + '_')
            or row.get('log_path') != '/tmp/sched_' + task_id + '.log'):
        raise RuntimeError('new EPA original terminal exit/token/log missing')
    wanted = expected_complete(action, task_id, item['node'])
    save(action + '.readback_intent', dict(task_id=task_id, node=item['node'],
        original_exit_path=row['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task_id, row['exit_status_path'],
            row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted), environment=ENV)
        result = retain(action + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (result.get('task_id'), result.get('node'), result.get('original_exit_code'), result.get('original_exit_token_matches')) != (
            task_id, item['node'], row['exit_code'], True):
        raise RuntimeError('new EPA original exit binding differs')
    if row['exit_code']:
        raise RuntimeError('new EPA original task failed; bounded log retained, no replay')
    if result.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path') != item['output'] + '/complete.json':
        raise RuntimeError('new EPA original small report path differs')
    body = base64.b64decode(result['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != result.get('bytes'):
        raise RuntimeError('new EPA original small bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('new EPA original report identity differs')
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first new EPA original small copy differs')
    report = dict(state='EPA_FAULT_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task_id, action=action,
        node=item['node'], original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), original_exit_code=0,
        original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(action + '.first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--action', choices=ACTIONS)
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv)
    code = 2
    label = args.action or 'source'
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if (args.phase != 'prepare') != (args.action is not None) or (args.phase == 'submit') != (args.node is not None):
            raise ValueError('prepare has no task; submit needs action/node; collect needs only action')
        report = prepare() if args.phase == 'prepare' else submit(args.action, args.node) if args.phase == 'submit' else collect(args.action)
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
