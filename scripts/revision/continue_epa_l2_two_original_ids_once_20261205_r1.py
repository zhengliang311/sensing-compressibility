"""One authorized original-ID release after fresh absence and original admission."""
import argparse
import ast
import copy
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_epa_l2_two_original_launches_once_20261205_r2 as observed

original = observed.original
LOCAL, access, records, worker = original.LOCAL, original.access, original.records, original.worker
NAME = 'stage2_epa_l2_original_id_continuation_20261205_r1'
BASE = LOCAL / 'logs' / NAME
CONTROLLER = Path(__file__).relative_to(LOCAL).as_posix()
AUTHORITY = 'logs/' + NAME + '_authority.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
TESTS = 'logs/' + NAME + '_first_tests.json'
SKILL = Path('C:/Users/Liang/Documents/Codex/tools/scheduleurm/venv/Lib/site-packages/scheduleurm/skill')
STATE = Path('C:/Users/Liang/Documents/Codex/tools/scheduleurm/state')
FIXED = observed.FIXED
IDENTITY_FIELDS = ('id', 'node', 'status', 'launch_ack_uncertain', 'launch_token',
    'exit_status_path', 'exit_status_token', 'launching_started_at', 'dispatch_attempt_count',
    'remote_pids', 'alive_pids', 'process_group', 'started_at', 'finished_at', 'exit_code',
    'log_path', 'cmd', 'cwd', 'signature', 'allowed_nodes', 'cpu_cores', 'ram_mb',
    'max_auto_retry', 'reroute_on_node_down', 'protect_from_auto_eviction', 'skip_launch_staging', 'env_spec')
OLD_LEASE_FIELDS = ('launch_ack_uncertain', 'launching_started_at', 'launch_token',
    'exit_status_path', 'exit_status_token', 'remote_pid_start_ticks', 'remote_pids',
    'alive_pids', 'process_group')
PRINT = 'print(json.dumps(report, sort_keys=True, allow_nan=False))'


def path(label):
    return Path(str(BASE) + '.' + label + '.json')


def save(label, value):
    with path(label).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
        stream.flush()
        os.fsync(stream.fileno())


def observation_command(item):
    """Reuse the settled pure sources, adding only the original launch receipt."""
    source_path = LOCAL / 'scripts/revision' / (item['task_id'] + '_original_launch_readonly_20261205_r1.py')
    tree = ast.parse(source_path.read_text(encoding='utf-8'))
    source = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'REMOTE_SOURCE' for t in n.targets))
    if source.count(PRINT) != 1 or not source.rstrip().endswith(PRINT) or observed.EXTRA.count(PRINT) != 1:
        raise RuntimeError('settled fixed observation source ending differs')
    extra = observed.EXTRA.replace(PRINT,
        "report['original_launch_receipt'] = small_original(Path(str(exit_path) + '.launch'), 4096)\n" + PRINT)
    source = source[:source.rindex(PRINT)] + 'OUTPUT_PATH = ' + repr(item['output']) + '\n' + extra
    return access.transport.python_command(source, environment=original.ENV)


def prepare():
    authority = original.read(AUTHORITY)
    wanted = [dict(task_id=t, node=n, batch=b) for t, n, b, _, _ in FIXED]
    if (authority.get('state'), authority.get('tasks'), authority.get('actual_executed')) != (
            'HUMAN_AUTHORIZED_FIXED_TWO_ORIGINAL_IDS_SINGLE_CONTINUATION', wanted, False):
        raise RuntimeError('explicit fixed original-ID continuation authority differs')
    if records.STATE.resolve() != STATE.resolve():
        raise RuntimeError('original Scheduleurm state directory differs')
    plan = original.require_reviews()
    _, inventory = original.members()
    if original.read(Path(str(original.BASE) + '.source.prepared.json').relative_to(LOCAL)) != original.prepared(inventory):
        raise RuntimeError('original exclusive installation record differs')
    items = observed.prepare()  # Pure commands/data only; never its retired execute().
    for item in items:
        desc = original.descriptor(item['batch'], item['node'], plan)
        receipt = original.read('logs/' + worker.NAME + '.dispatch.' + item['batch'] + '.receipt.json')
        if receipt != dict(desc, state=original.SUBMITTED, task_id=item['task_id'], result_sync=False, scientific_acceptance=False):
            raise RuntimeError('original receipt differs from unchanged descriptor')
        inputs = dict(worker.source_inputs(item['batch']), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
        if len(inputs) != 41 or len(worker.source_bindings_expected()) != 9:
            raise RuntimeError('original input/source inventory changed')
        item.update(descriptor=desc, inputs=inputs, command=observation_command(item))
        item['admission_command'] = access.transport.python_command(original.NODE, item['node'],
            worker.SNAPSHOT.as_posix(), item['output'], worker.PYTHON.as_posix(), desc['case'],
            json.dumps(inventory), json.dumps(inputs), '4096', environment=original.ENV)
    return items


def validate_rows(rows, items):
    baseline = json.loads(observed.SNAPSHOT.read_text(encoding='utf-8'))['rows']
    if set(rows) != {i['task_id'] for i in items}:
        raise RuntimeError('exact original rows missing or duplicated')
    for item in items:
        task = item['task_id']
        row = rows[task]
        original.check_row(row, item['descriptor'], task)
        if any(row.get(k) != baseline[task].get(k) for k in IDENTITY_FIELDS):
            raise RuntimeError('original launch identity/state changed: ' + task)
        if (row.get('status') != 'launching' or row.get('launch_ack_uncertain') is not True
                or row.get('max_auto_retry') != 0 or row.get('remote_pids') or row.get('alive_pids')
                or any(row.get(k) is not None for k in ('started_at', 'finished_at', 'exit_code', 'process_group'))
                or row.get('continuation_history') or row.get('original_id_continuation') or row.get('requeued_as')):
            raise RuntimeError('original row no longer eligible for this sole continuation: ' + task)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later request or state change')
    return json.loads(reply.stdout)


def validate_absence(report, item):
    if ((report.get('task_id'), report.get('batch'), report.get('node'), report.get('uid'), report.get('gid'),
            report.get('expected_launch_token'), report.get('exit_path')) !=
            (item['task_id'], item['batch'], item['node'], 1004, 1008, item['token'], item['exit_path'])
            or report.get('process_scan_complete') is not True
            or any(report.get(k) is not False for k in ('remote_writes', 'arrays_read', 'future_read'))
            or report.get('no_new_computation_or_queue_write') is not True):
        raise RuntimeError('original observation identity/coverage incomplete')
    if (report.get('processes') != [] or report.get('exit_record') is not None
            or report.get('output_directory_exists') is not False
            or any(report.get(k, {}).get('exists') is not False for k in
                ('original_log_tail', 'original_complete_observation', 'original_manifest_observation', 'original_launch_receipt'))):
        raise RuntimeError('original process or artifact observed; stop continuation and follow original evidence')


def validate_admission(facts, item):
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', item['node'], item['descriptor']['case'], 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != worker.source_bindings_expected()
            or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read', 'scientific_execution', 'capacity_reserved'))
            or len(facts.get('inputs', [])) != len(item['inputs'])
            or {r['role']: r['path'] for r in facts['inputs'] if r.get('ready') is True} !=
               {k: r['path'] for k, r in item['inputs'].items()}):
        raise RuntimeError('fresh original source/input/runtime/resource admission incomplete')


def fresh_evidence(items):
    started = time.monotonic()
    facts = {}
    with access.KeyObservationSession(original.protocol.keys()) as session:
        for item in items:
            task = item['task_id']
            observation = retain(task + '.observation_result', session.node(item['node'], item['command'], timeout=45),
                session.selected_gateway)
            validate_absence(observation, item)
            admission = retain(task + '.admission_result', session.node(item['node'], item['admission_command'], timeout=45),
                session.selected_gateway)
            validate_admission(admission, item)
            facts[task] = dict(observation=observation, admission=admission)
    return started, facts


def proposed_state(state, before, items, evidence, started, now_monotonic, now_epoch):
    if not 0 <= now_monotonic - started <= 120:
        raise RuntimeError('fresh pair admission older than 120 seconds')
    current = {i['task_id']: [r for r in state['tasks'] if r.get('id') == i['task_id']] for i in items}
    if any(len(rows) != 1 for rows in current.values()):
        raise RuntimeError('original IDs absent or duplicated in hot queue')
    rows = {task: values[0] for task, values in current.items()}
    validate_rows(rows, items)
    if rows != before:
        raise RuntimeError('original row changed during fresh observation; no release')
    for item in items:
        task = item['task_id']
        validate_absence(evidence[task]['observation'], item)
        validate_admission(evidence[task]['admission'], item)
        if any(r.get('id') != task and (r.get('signature') == item['descriptor']['signature']
                or r.get('cmd') == item['descriptor']['cmd']) for r in state['tasks']):
            raise RuntimeError('another task occupies this original scientific identity')
    result = copy.deepcopy(state)
    for row in result['tasks']:
        if row.get('id') not in rows:
            continue
        old = rows[row['id']]
        history = dict(continuation=NAME, original_record=path('original_rows').relative_to(LOCAL).as_posix(),
            original_node=old['node'], original_launch_token=old['launch_token'],
            original_exit_path=old['exit_status_path'], original_outcome='UNRESOLVED_NO_EXIT_OR_RESULT_OBSERVED',
            released_epoch=now_epoch, authority=AUTHORITY, fresh_evidence=path('fresh_evidence').relative_to(LOCAL).as_posix())
        row['continuation_history'] = [history]
        row['original_id_continuation'] = NAME
        for key in OLD_LEASE_FIELDS:
            row.pop(key, None)
        row['status'] = 'queued'
        row['last_block_reason'] = 'Human-authorized original-ID single continuation; old launch history preserved; awaiting normal live admission'
    return result


def commit_release(before, items, evidence, started):
    # Use the installed scheduler's exact original lock and atomic writer, without
    # importing its CLI/facade or canonicalizing/compacting unrelated task rows.
    sys.path.insert(0, str(SKILL))
    from scheduler_state.locks import state_lock
    from scheduler_state.io import save_scheduler_state
    with state_lock(lock_file=STATE / '.lock', log_dir=STATE / 'logs', timeout_s=10,
            purpose=NAME, shared=False):
        state = json.loads((STATE / 'queue.json').read_text(encoding='utf-8'))
        changed = proposed_state(state, before, items, evidence, started, time.monotonic(), time.time())
        save('original_rows', dict(rows=before, original_outcome='UNRESOLVED_NOT_SYNTHETIC_EXIT'))
        save('fresh_evidence', dict(facts=evidence, elapsed_seconds=time.monotonic() - started,
            final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims', capacity_reserved=False))
        if not 0 <= time.monotonic() - started <= 120:
            raise RuntimeError('fresh admission expired before atomic save')
        save_scheduler_state(changed, queue_file=STATE / 'queue.json',
            allow_env='SCHEDULEURM_ALLOW_EMPTY_QUEUE_RESET', empty_guard_min_tasks=20, empty_guard_min_active=5)
        save('release_committed', dict(state='ORIGINAL_IDS_RELEASED_ONCE_NOT_YET_STARTED_OR_ACCEPTED',
            task_ids=[i['task_id'] for i in items], queue_writes=1, new_task_ids=[], direct_launch_calls=0,
            original_commands_and_resources_unchanged=True, future_read=False))
    return dict(state='ORIGINAL_IDS_RELEASED_ONCE_NOT_YET_STARTED_OR_ACCEPTED',
        task_ids=[i['task_id'] for i in items], final_launch_owner='original Scheduleurm watcher')


def execute(items):
    if path('intent').exists():
        raise RuntimeError('this fixed original-ID continuation is consumed; no replay')
    review, tests = original.read(REVIEW), original.read(TESTS)
    if (review.get('independent'), review.get('reviewed_controller'), tests.get('state'),
            tests.get('controller'), tests.get('exit_code')) != ('PASS', CONTROLLER, 'PASS', CONTROLLER, 0):
        raise RuntimeError('new independent review and first focused tests required')
    before = records.exact_queue_records([i['task_id'] for i in items])
    validate_rows(before, items)
    save('intent', dict(state='CONSUMED_BEFORE_FIXED_PAIR_FRESH_OBSERVATION_AND_SINGLE_RELEASE',
        authority=AUTHORITY, tasks=[{k: i[k] for k in ('task_id', 'node', 'batch', 'token', 'exit_path')} for i in items],
        original_records=before, remote_writes=False, authorized_queue_change='only two original task rows once'))
    started, evidence = fresh_evidence(items)
    return commit_release(before, items, evidence, started)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        items = prepare()
        report = execute(items) if args.execute else dict(state='PREPARED_NOT_EXECUTED',
            task_ids=[i['task_id'] for i in items], remote_requests=0, queue_writes=0)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REQUEST_OR_RELEASE_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
        if args.execute and path('intent').exists() and not path('failure').exists():
            save('failure', report)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
