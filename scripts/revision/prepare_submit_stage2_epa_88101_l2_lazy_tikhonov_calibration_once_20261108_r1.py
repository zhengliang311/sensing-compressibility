"""Six L2 budget shards after the retained pattern-limit failure; one shot each."""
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
NAME = 'stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage2_epa_88101_l2_lazy_tikhonov_calibration_once_20261108_r1.py'
FAMILIES = {'calibration': NAME}
CASES = {'calibration': ('L2__full_training',)}
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
# Reuse only the existing2MiB installer literal, not the ordinary consumer or its
# package imports. No change to the old source or to any older64KiB scope.
_installer_tree = ast.parse((LOCAL / 'scripts/revision/stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030.py').read_text(encoding='utf-8'))
INSTALL_SOURCE = ast.literal_eval(next(n.value for n in _installer_tree.body if isinstance(n,ast.Assign)
    and any(isinstance(t,ast.Name) and t.id=='INSTALL_SOURCE' for t in n.targets)))
# This installer publishes no SOURCE_READY marker; every actual bundle member is
# checked directly by the original NODE protocol before import/runtime admission.
NODE = protocol.NODE.replace("not(snapshot/'SOURCE_READY.json').is_file() or ", "")
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
FAILURE = 'logs/stage2_epa_88101_L2_train_only_tikhonov_calibration_failure_independent_qualification_20261108_r1.json'
ROUND = 'logs/sensing_stage1ab_round_status_20261108_r2.json'
CORE_REVIEW = 'logs/stage2_epa_l2_lazy_tikhonov_core_independent_review_20261108_r1.json'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module(family):
    return importlib.import_module(FAMILIES[family])


def require_predecessors(worker, read_record=read):
    authority = read_record(AUTHORITY)
    if (authority.get('state') != 'HUMAN_ADOPTED_NEW_L2_LAZY_GROUPING_SIX_SHARD_REPAIR_NOT_OLD_REPLAY'
            or authority.get('fixed_cases') != list(CASES['calibration'])
            or authority.get('fixed_shards') != {k:list(v) for k,v in worker.SHARDS.items()}
            or authority.get('failed_predecessor') != 't30697'
            or authority.get('actual_ID_task') != 't30664'
            or authority.get('training_calendar_years') != [2018,2019,2020,2021]
            or authority.get('max_auto_retry') != 0 or authority.get('result_sync') is not False):
        raise RuntimeError('this new L2 six-shard training-only actual authority required before Session')
    failure = read_record(FAILURE); failed_main = read_record(ROUND).get('main_qualification',{}).get('EPA_L2',{})
    if (failure.get('state') != 'PASS_L2_ORIGINAL_FAILURE_DISPOSITION_NO_COMPLETE_CALIBRATION_ACCEPTANCE'
            or failure.get('task_id') != 't30697' or failure.get('original_exit_code') != 1
            or failure.get('original_exit_token_matches') is not True or failure.get('scientific_acceptance') is not False
            or failed_main.get('state') != 'CONFIRMED_IMPLEMENTATION_PATTERN_LIMIT_FAILURE_NOT_ACCEPTED'
            or failed_main.get('task_id') != 't30697' or failed_main.get('original_worker_exit') != 1):
        raise RuntimeError('original failed predecessor disposition required; no prior partial row acceptance')
    main, independent = [read_record(path) for path in worker.ID_ACCEPTANCES]
    accepted = 'PASS_FIXED_BASELINE_CANDIDATE_AND_SENTINEL_ID_BINDING_ONLY'
    if (main.get('main') != accepted or independent.get('independent') != accepted
            or main.get('task_id') != 't30664' or independent.get('task_id') != 't30664'
            or main.get('state') != 'SCIENTIFICALLY_ACCEPTED_EPA_BASELINE_SENTINEL_TRAINING_IDS_ONLY'
            or independent.get('state') != 'ACCEPTED_EPA_FIXED_TRAINING_ID_METADATA_ONLY'
            or {r.get('case'): (r.get('baseline_candidate_capacity'),r.get('fixed_sentinel_count')) for r in main.get('cases',[])}
                != {'L1__full_training':(63,13),'L2__full_training':(272,40)}):
        raise RuntimeError('accepted original actual IDs/capacity/tails required before Session')
    rule = read_record(worker.STATION_RULE)
    if (rule.get('state') != 'DIRECT_HUMAN_ADOPTED_EPA_BASELINE_FIXED_TRAIN_RANKING_TAIL_SENTINELS_BEFORE_VALIDATION_ERRORS'
            or rule.get('baseline_extra_mandatory_physical_ids') != []
            or rule.get('validation_2022_observations_or_errors_used') is not False
            or rule.get('future_2023_2024_read') is not False):
        raise RuntimeError('direct station rule must precede any calibration Session')
    definition = read_record(worker.CALIBRATION)
    if (definition.get('state') != 'HUMAN_SECTION73_ADOPTED_TRAINING_CALIBRATION_DEFINITION_ONLY_NOT_EXECUTED'
            or definition.get('training_calendar') != dict(basis='GMT',start_inclusive='2018-01-01T00:00:00',stop_exclusive='2022-01-01T00:00:00',hour_count=35064)
            or definition.get('tikhonov_lambda_grid') != list(worker.LAMBDAS)
            or definition.get('objective') != worker.binding_definition()['objective']
            or [(r.get('id'),r.get('row_slice')) for r in definition.get('nonoverlapping_calibration_blocks',[])]
                != [(i,[a,b]) for i,a,b in worker.BLOCKS]):
        raise RuntimeError('adopted exact four training blocks/seven lambdas/pooled objective required')


def require_reviews(family):
    if family not in FAMILIES: raise ValueError('only the new calibration family')
    review = read(REVIEW); worker = worker_module(family)
    source = read('logs/' + worker.NAME + '_source_independent_review.json')
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or source.get('independent') != 'PASS'
            or source.get('reviewed_worker') != 'scripts/revision/' + worker.NAME + '.py'
            or source.get('reviewed_config') != 'configs/' + worker.NAME + '.json'):
        raise RuntimeError('new worker/config/controller source reviews required before Session')
    core_review = read(CORE_REVIEW)
    if (core_review.get('independent') != 'PASS' or core_review.get('reviewed_core') != 'scripts/revision/' + worker.CORE_NAME + '.py'):
        raise RuntimeError('new lazy mathematical core independent review required before Session')
    require_predecessors(worker)
    if read('configs/' + worker.NAME + '.json') != worker.binding_definition():
        raise RuntimeError('fixed new training calibration binding differs')
    return worker


def members(family):
    values = []
    paths = [('scripts/revision', FAMILIES[family]+'.py'), ('configs', FAMILIES[family]+'.json'),
        ('scripts/revision','stage2_epa_l2_lazy_tikhonov_core_20261108_r1.py')]
    for directory, name in paths:
        body = (LOCAL / directory / name).read_bytes()
        if name.endswith('.py'): ast.parse(body, filename=name, feature_version=(3,10))
        values.append(dict(relative_path=name,body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 2097152: raise RuntimeError('new three-member bundle exceeds original2MiB installer')
    inventory = [dict(name=row['relative_path'],bytes=len(base64.b64decode(row['body_b64']))) for row in values]
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepare(family):
    worker = require_reviews(family); wire, inventory = members(family)
    save(family + '.installation_intent', dict(state='CONSUMED_BEFORE_FIRST_NEW_SOURCE_BUNDLE', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(INSTALL_SOURCE, worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA training-only calibration source stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA training-only calibration source stderr'), stdout.channel.recv_exit_status())
        result = retain(family + '.installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('snapshot'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED', worker.SNAPSHOT.as_posix(),
            [dict(relative_path=r['name'],byte_count=r['bytes']) for r in inventory], True):
        raise RuntimeError('new source installation unconfirmed; no replay')
    report = dict(state='NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_SOURCE_BUNDLE_INSTALLED_ONLY', family=family, members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False)
    save(family + '.prepared', report); return report


def descriptor(family, case, shard, node):
    worker = worker_module(family)
    if case not in CASES[family] or shard not in worker.SHARDS or node not in worker.NODES: raise ValueError('fixed training calibration case/CPU node required')
    resources = worker.binding_definition()['execution']
    command = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), '--case', case, '--shard', shard, '--write'])
    return dict(family=family, case=case, shard=shard, node=node, command=command, cwd=worker.ROOT.as_posix(),
        output=worker.specification(case,shard)['output'], signature='sensing-compressibility/' + worker.NAME + '/' + case + '/' + shard,
        cpu_cores=resources['cpu_cores'], ram_mib=resources['ram_mib'], max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    label = item['family'] + '.' + item['case'] + '.' + item['shard']
    if Path(str(BASE) + '.' + label + '.submission_intent.json').exists():
        raise RuntimeError('this new EPA training-only calibration already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('EPA training-only calibration already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('EPA training-only calibration archived; no replay')


def fresh_local_request(started, checked):
    return 0 <= checked - started <= 120


def submit(family, case, shard, node):
    worker = require_reviews(family); item = descriptor(family, case, shard, node); require_unattempted(item)
    _, inventory = members(family); prepared = read(Path(str(BASE) + '.' + family + '.prepared.json').relative_to(LOCAL))
    if prepared != dict(state='NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_SOURCE_BUNDLE_INSTALLED_ONLY', family=family, members=inventory,
            snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False):
        raise RuntimeError('this new installed source bundle required')
    label = family + '.' + case + '.' + shard; inputs = worker.source_inputs(case)
    save(label + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_TRAIN_ONLY_CALIBRATION_NODE_ADMISSION'))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), case, json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=ENV)
        visibility_started = time.monotonic()
        facts = retain(label + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or not fresh_local_request(visibility_started, time.monotonic())
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or len(facts.get('inputs', [])) != len(inputs) or {row.get('role') for row in facts['inputs']} != set(inputs)
            or any(row.get('ready') is not True or row.get('path') != inputs[row['role']]['path'] for row in facts['inputs'])):
        raise RuntimeError('EPA training-only calibration actual selected-node admission incomplete; no later remote/CLI')
    save(label + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], local_admission_elapsed_seconds=time.monotonic() - visibility_started, freshness_clock='LOCAL_MONOTONIC_NOT_REMOTE_WALLCLOCK'))
    # MCP submit lacks explicit retry0/protection/sync controls; use the original CLI.
    argv = [records.CLI, 'submit', '--description', 'Sensing EPA L2 lazy Tikhonov calibration ' + case + '/' + shard,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Calibrate the original Tikhonov seven lambdas on four fixed2018-2021 training blocks, pooling raw-observed unretained centered-transformed SSE/count for the fixed whole-budget shard, never divide a budget lambda decision; reuse original graph and accepted actual candidate/sentinel IDs, no annual refit,2022 validation or future read.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole EPA training-only calibration CLI uncertain; no later remote/CLI/replay') from exc
    save(label + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole EPA training-only calibration CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('actual EPA training-only calibration queue binding differs')
    report = dict(item, state='NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(label + '.submission_receipt', report); return report


def collect(family, case, shard):
    worker = require_reviews(family)
    if case not in CASES[family] or shard not in worker.SHARDS: raise ValueError('fixed L2 shard required')
    label = family + '.' + case + '.' + shard
    receipt = read(Path(str(BASE) + '.' + label + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(family, case, shard, receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original EPA training-only calibration receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('original EPA training-only calibration terminal identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original EPA training-only calibration terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], case=case, shard=shard, node=item['node'], uid=1004, gid=1008)
    save(label + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(label + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original EPA training-only calibration exit/result differs')
    if task['exit_code']:
        save(label + '.failure', value); raise RuntimeError('new EPA training-only calibration failure retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small EPA training-only calibration original bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('new original EPA training-only calibration scope differs')
    destination = LOCAL / ('logs/' + NAME + '_originals') / family / case / shard; destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first EPA training-only calibration original copy differs')
    report = dict(state='NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', family=family, case=case, shard=shard, task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save(label + '.first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--family', choices=tuple(FAMILIES), required=True); parser.add_argument('--case'); parser.add_argument('--shard'); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2; label = args.family + '.' + str(args.case or 'source') + '.' + str(args.shard or 'bundle') + '.' + args.phase
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare(args.family)
        elif args.phase == 'submit': report = submit(args.family, args.case, args.shard, args.node)
        else: report = collect(args.family, args.case, args.shard)
        code = 0
    except Exception as exc: report = dict(state='HOLD_NEW_EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'EPA_TRAIN_ONLY_TIKHONOV_CALIBRATION_NOT_TERMINAL_NO_SESSION': save(label + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())


