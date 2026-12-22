"""Eleven fixed EEA validation successors; reuse the installed worker, never k3."""
import argparse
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
import prepare_submit_stage2_eea_tikhonov_validation_20261126_r1 as original

LOCAL, access, protocol, records, worker = original.LOCAL, original.access, original.protocol, original.records, original.worker
NAME = 'stage2_eea_remaining_validation_20261127_r1'
BUDGETS = (7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129)
CONTROLLER = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
AUTHORITY = 'logs/sensing_eea_l2_parallel_authority_20261127_r1.json'
ACCEPTANCE = 'logs/sensing_three_successors_result_acceptance_20261127_r1.json'
STORED_REVIEW = 'logs/stage2_eea_t39083_stored_result_independent_review_20261127_r1.json'
PREPARED = 'logs/' + worker.NAME + '.pilot.prepared.json'
ENV, NODE = original.ENV, original.NODE
SUBMITTED = 'EEA_REMAINING_FIXED_LAMBDA_VALIDATION_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL = 'EEA_REMAINING_VALIDATION_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def prefix(budget):
    if budget not in BUDGETS:raise ValueError('only the eleven remaining original budgets are released')
    return LOCAL / 'logs' / (NAME + '.k%04d' % budget)


def destination(budget):
    prefix(budget)
    return LOCAL / 'logs' / (NAME + '_originals') / ('k%04d' % budget)


def record_path(budget, label):
    return Path(str(prefix(budget))+'.'+label+'.json')


def save(budget, label, value):
    with record_path(budget, label).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False);stream.write('\n')


def require_release(read_record=None):
    read_record = read if read_record is None else read_record
    parameters = original.require_reviews(read_record)  # Pure prior review/parameter binding, not an old actual entry.
    review, authority, main, independent = (read_record(p) for p in (REVIEW, AUTHORITY, ACCEPTANCE, STORED_REVIEW))
    if (review.get('independent'), review.get('reviewed_controller')) != ('PASS', CONTROLLER):
        raise RuntimeError('new remaining-budget controller independent review required')
    if (authority.get('state'), authority.get('future_read'), authority.get('eea_remaining_budgets')) != (
            'HUMAN_AUTHORIZED_EEA_REMAINING11_AND_L2_FIRST_THREE_ONLY', False, list(BUDGETS)):
        raise RuntimeError('new exact eleven-budget human authority required')
    pilot = main.get('tasks', {}).get('t39083', {})
    if (main.get('main'), pilot.get('main'), pilot.get('node'), pilot.get('original_exit_code'),
            pilot.get('stored_independent_review'), pilot.get('stored_daily_counts_exact'),
            pilot.get('same_information_reference_equal'), pilot.get('column_ownership_equal')) != (
            'PASS_ORIGINAL_EXITS_SMALL_RESULTS_AND_REQUIRED_SCOPE_CHECKS',
            'PASS_ORIGINAL_K3_VALIDATION_AND_STORED_DAILY_PAIR_ONLY', 'node002', 0, STORED_REVIEW, True, True, True):
        raise RuntimeError('accepted original k3 calculation and stored-output main review required')
    checks = independent.get('stored_checks', {})
    if (independent.get('independent'), independent.get('task_id'), independent.get('node'), independent.get('budget'),
            checks.get('daily_counts_exact'), checks.get('same_information_reference_equal'),
            checks.get('original_column_ownership_equal')) != (
            'PASS_FIXED_K3_STORED_DAILY_ARTIFACTS', 't39083', 'node002', 3, True, True, True):
        raise RuntimeError('accepted original k3 stored-output independent review required')
    prepared = read_record(PREPARED)
    inventory = prepared.get('members', [])
    if (prepared != original.prepared(inventory) or len(inventory) != 2
            or [r.get('name') for r in inventory] != [worker.NAME+'.py', worker.NAME+'.json']
            or any(type(r.get('bytes')) is not int or r['bytes'] <= 0 for r in inventory)):
        raise RuntimeError('original installed worker/config evidence required; do not reinstall')
    return parameters, inventory


def descriptor(budget, node):
    prefix(budget)
    if node not in worker.NODES:raise ValueError('original approved node required')
    command = shlex.join(['timeout', '3600s', 'env', *[k+'='+v for k, v in ENV.items()], worker.PYTHON.as_posix(), '-B',
        (worker.SNAPSHOT/(worker.NAME+'.py')).as_posix(), '--budget', str(budget), '--write'])
    return dict(case=worker.CASE, budget=budget, node=node, cmd=command, cwd=worker.ROOT.as_posix(),
        output=worker.specification(budget)['output'], signature='sensing-compressibility/'+worker.NAME+'/eea_l0/k%04d' % budget,
        cpu_cores=1, ram_mb=4096, allowed_nodes=[node], max_auto_retry=0)


def retain(budget, label, result, gateway):
    save(budget, label, dict(selected_gateway=gateway, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/reconnect/replay')
    return json.loads(result.stdout)


def submit(budget, node):
    parameters, inventory = require_release()
    item = descriptor(budget, node)
    if record_path(budget, 'submission_intent').exists():raise RuntimeError('sole budget submission opportunity consumed')
    original.no_existing_task(item)
    inputs = dict(worker.source_inputs(budget), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save(budget, 'submission_intent', dict(item, state='CONSUMED_BEFORE_REMAINING_BUDGET_FRESH_ADMISSION',
        parameter=next(r for r in parameters if r['budget'] == budget), installed_preparation=PREPARED))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), worker.CASE, json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain(budget, 'visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, worker.CASE, 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != worker.source_bindings_expected() or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read', 'scientific_execution', 'capacity_reserved'))
            or len(facts.get('inputs', [])) != len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True} != {k:r['path'] for k,r in inputs.items()}
            or facts['mem_available_kib'] < 4096*1024 or facts['affinity_cpu_count'] < 1
            or not 0 <= facts['load1m'] <= facts['affinity_cpu_count']-1
            or not 0 <= time.monotonic()-started <= 120):
        raise RuntimeError('fresh budget dependencies/runtime/basic resources incomplete')
    original.no_existing_task(item)
    save(budget, 'fresh_admission', dict(item, input_count=len(inputs),
        final_resource_admission='unchanged_Scheduleurm_claim_headroom_node_policy',
        **{k:facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EEA fixed-lambda Tikhonov validation k%d' % budget,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'Fixed accepted own-budget EEA lambda and original placement; reuse sample daily losses; no retuning or future.']
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(budget, 'submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole budget CLI uncertain; no replay') from exc
    save(budget, 'submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole budget CLI unconfirmed; no replay')
    task = ids[0];original.check_row(records.exact_queue_records([task])[task], item, task)
    result = dict(item, state=SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
    save(budget, 'receipt', result)
    return result


def expected_complete(budget, task, node):
    prefix(budget)
    wanted = original.expected_complete(task, node)
    spec = worker.specification(budget)
    wanted.update(budget=budget, output=spec['output'], calibration_task=spec['calibration_task'], selected_lambda=spec['lambda_value'])
    return wanted


def collect(budget):
    require_release()
    target = destination(budget)
    if record_path(budget, 'readback_intent').exists() or target.exists():raise RuntimeError('original budget small collection consumed')
    receipt = read(record_path(budget, 'receipt').relative_to(LOCAL))
    task = receipt['task_id'];item = descriptor(budget, receipt['node'])
    if receipt != dict(item, state=SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original remaining-budget receipt differs')
    row = records.exact_queue_records([task])[task];original.check_row(row, item, task)
    terminal = row.get('status') in ('done', 'failed') or (row.get('status') == 'running'
        and row.get('terminal_transition_deferred') is True and row.get('backend_finished_at', 0) > 0 and type(row.get('exit_code')) is int)
    if not terminal:return dict(state=NOT_TERMINAL, task_id=task, budget=budget, status=row.get('status'))
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path') != '/tmp/sched_'+task+'.log'):
        raise RuntimeError('original terminal exit/token/log missing')
    wanted = expected_complete(budget, task, item['node'])
    save(budget, 'readback_intent', dict(task_id=task, budget=budget, node=item['node'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task, row['exit_status_path'],
            row['exit_status_token'], row['log_path'], item['output'], str(row['exit_code']), json.dumps(wanted), environment=ENV)
        result = retain(budget, 'readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (result.get('task_id'), result.get('node'), result.get('original_exit_code'), result.get('original_exit_token_matches')) != (
            task, item['node'], row['exit_code'], True):raise RuntimeError('original budget exit identity differs')
    if row['exit_code']:raise RuntimeError('original budget failed; bounded evidence retained, no replay')
    if (result.get('state'), result.get('remote_path')) != ('NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY', item['output']+'/complete.json'):
        raise RuntimeError('original budget small report path differs')
    body = base64.b64decode(result['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != result.get('bytes'):raise RuntimeError('original small byte count differs')
    value = json.loads(body)
    if any(type(value.get(k)) is not type(v) or value[k] != v for k,v in wanted.items()):raise RuntimeError('original embedded budget identity differs')
    target.mkdir(parents=True, exist_ok=False);path = target/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes() != body:raise RuntimeError('original first small copy differs')
    report = dict(state='EEA_REMAINING_VALIDATION_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task,
        node=item['node'], budget=budget, original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    save(budget, 'first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('submit', 'collect'))
    parser.add_argument('--budget', type=int, choices=BUDGETS, required=True)
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv);code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if (args.phase == 'submit') != (args.node is not None):raise ValueError('only submit requires node')
        result = submit(args.budget, args.node) if args.phase == 'submit' else collect(args.budget)
        code = 0
    except Exception as exc:
        result = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key, None)
    if result.get('state') != NOT_TERMINAL:save(args.budget, args.phase+'.disposition', result)
    print(json.dumps(result, sort_keys=True));return code


if __name__ == '__main__':raise SystemExit(main())
