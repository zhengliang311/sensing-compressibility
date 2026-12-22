"""One-shot fixed EPA validation shards; retain only each original small summary."""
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
sys.path.insert(0, str(LOCAL))
NAME = 'stage2_epa_88101_validation_service_20261109_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage2_epa_88101_validation_service_once_20261109_r1.py'
REVIEW = 'logs/' + NAME + '_source_bundle_independent_review.json'
ADOPTION = 'logs/stage2_epa_official_guideline_adoption_20261109_r1.json'
PREPARATION = 'logs/stage2_epa_guideline_scoring_and_file_binding_preparation_20261109_r1.json'
INPUT = 'logs/stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1_input_'
IDS = 'logs/stage2_epa_88101_baseline_sentinel_ids_'
L1 = 'logs/stage2_epa_88101_L1_train_only_tikhonov_calibration_independent_qualification_20261108_r1.json'
L2 = 'logs/stage2_epa_88101_L2_train_only_tikhonov_calibration_scientific_main_20261108_r1.json'
L2_INDEPENDENT = 'logs/stage2_epa_88101_L2_lazy_tikhonov_calibration_independent_qualification_20261108_r1.json'
PACKAGE_ROOTS = ('stage2_epa_88101_service_file_binding_20261109_r1',
    'stage2_epa_88101_retained_prediction_service_20261108_r1', 'stage2_epa_guideline_scoring_20261109_r1')
_installer_tree = ast.parse((LOCAL / 'scripts/revision/stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030.py').read_text(encoding='utf-8'))
INSTALL_SOURCE = ast.literal_eval(next(n.value for n in _installer_tree.body if isinstance(n, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == 'INSTALL_SOURCE' for t in n.targets)))
# Retain the original node/resource protocol, replacing only its obsolete ready
# marker and adding the new worker's actual three-module import-location result.
NODE = protocol.NODE.replace("not(snapshot/'SOURCE_READY.json').is_file() or ", '').replace(
    "if hasattr(worker,'load_math'):worker.load_math()", "source_bindings=worker.load_math()").replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'source_bindings=source_bindings,arrays_read=False,scientific_execution=False,capacity_reserved=False)')


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module():
    return importlib.import_module(NAME)


def require_predecessors(worker, read_record=read):
    adoption = read_record(ADOPTION)
    daily = adoption.get('daily_secondary', {})
    if (adoption.get('state') != 'METHOD_ADOPTED_IMPLEMENTATION_AND_PRODUCTION_PENDING'
            or adoption.get('hourly_primary', {}).get('views') != ['all_network', 'fixed_sentinel']
            or (daily.get('RMSE_ug_m3_max'), daily.get('NRMSE_percent_max'), daily.get('error_combination')) != (7, 30, 'OR; both reported')):
        raise RuntimeError('the adopted hourly and secondary daily definition is required')
    if read_record(PREPARATION).get('disposition') != 'LOCAL_SOFTWARE_PREPARATION_ACCEPTED_NOT_SCIENTIFIC_EXECUTION':
        raise RuntimeError('accepted new scoring/file-binding preparation required')
    main, independent = read_record(INPUT + 'main_acceptance.json'), read_record(INPUT + 'independent_acceptance.json')
    if ((main.get('state'), main.get('main'), main.get('task_id'), main.get('input_acceptance')) !=
            ('PASS_FIXED_EPA2022_INPUT_CONSTRUCTION_ONLY', 'PASS', 't28622', True)
            or (independent.get('state'), independent.get('independent'), independent.get('task_id')) !=
            ('INPUT_ACCEPTED', 'PASS_FIXED_COHORT_2022_INPUT_ONLY', 't28622')):
        raise RuntimeError('accepted original fixed2022 input is required, not new input construction')
    main = read_record(IDS + 'scientific_main_20261108_r1.json')
    independent = read_record(IDS + 'independent_qualification_20261108_r1.json')
    if (main.get('main') != 'PASS_FIXED_BASELINE_CANDIDATE_AND_SENTINEL_ID_BINDING_ONLY'
            or independent.get('independent') != main.get('main')
            or main.get('task_id') != 't30664' or independent.get('task_id') != 't30664'
            or {r.get('case'): (r.get('baseline_candidate_capacity'), r.get('fixed_sentinel_count')) for r in main.get('cases', [])}
                != {'L1__full_training': (63, 13), 'L2__full_training': (272, 40)}):
        raise RuntimeError('accepted unchanged physical candidate/sentinel IDs required')
    l1, l2, l2_ind = (read_record(path) for path in (L1, L2, L2_INDEPENDENT))
    if ((l1.get('state'), l1.get('task_id'), l1.get('independent')) !=
            ('PASS_L1_TRAIN_ONLY_TIKHONOV_CALIBRATION_NOT_SERVICE_ACCEPTANCE', 't30696', True)
            or l2.get('main') != 'PASS_COMPLETE_EPA_L2_TRAIN_ONLY_CALIBRATION'
            or l2_ind.get('independent') != l2.get('main')
            or l2.get('case') != 'L2__full_training' or l2_ind.get('case') != l2.get('case')
            or l2.get('source_tasks') != ['t30759', 't30760', 't30762', 't30763', 't30765', 't30766']):
        raise RuntimeError('complete original two-cohort training calibration required')
    selected = l1['focused_scalar_verification']
    if selected.get('selected_lambda') != {'budget_2': 10.0, 'all_other_ten_budgets': 0.0001}:
        raise RuntimeError('accepted L1 selected parameters differ')
    expected = {'L1__full_training': {str(k): (10.0 if k == 2 else 0.0001) for k in selected['unique_budgets']},
        'L2__full_training': {str(r['budget']): r['selected_lambda'] for r in l2['selected_lambda_by_budget']}}
    config = worker.binding_definition()
    if any(config['cases'][case]['selected_lambda_by_budget'] != values for case, values in expected.items()):
        raise RuntimeError('validation must reuse the original selected training lambdas')


def require_reviews():
    review = read(REVIEW); worker = worker_module()
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or review.get('reviewed_worker') != 'scripts/revision/' + NAME + '.py'
            or review.get('reviewed_config') != 'configs/' + NAME + '.json'):
        raise RuntimeError('actual new worker/config/controller independent review required before Session')
    require_predecessors(worker)
    if read('configs/' + NAME + '.json') != worker.binding_definition():
        raise RuntimeError('fixed validation worker/config binding differs')
    return worker


def members():
    """Install the actual package-import closure, not the old repository package."""
    bodies = [(NAME + '.py', (LOCAL / 'scripts/revision' / (NAME + '.py')).read_bytes()),
        (NAME + '.json', (LOCAL / 'configs' / (NAME + '.json')).read_bytes()),
        ('scripts/__init__.py', b''), ('scripts/revision/__init__.py', b'')]
    pending, found = list(PACKAGE_ROOTS), set()
    while pending:
        name = pending.pop(0)
        if name in found: continue
        found.add(name)
        relative = 'scripts/revision/' + name + '.py'
        body = (LOCAL / relative).read_bytes()
        tree = ast.parse(body, filename=relative, feature_version=(3, 10))
        bodies.append((relative, body))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == 'scripts.revision':
                pending.extend(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and (node.module or '').startswith('scripts.revision.'):
                pending.append(node.module.removeprefix('scripts.revision.'))
            elif isinstance(node, ast.Import):
                pending.extend(alias.name.removeprefix('scripts.revision.') for alias in node.names
                    if alias.name.startswith('scripts.revision.'))
    values = []
    for name, body in bodies:
        if name.endswith('.py'): ast.parse(body, filename=name, feature_version=(3, 10))
        values.append(dict(relative_path=name, body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 2097152: raise RuntimeError('new service source closure exceeds original2MiB installer')
    return wire, [dict(name=name, bytes=len(body)) for name, body in bodies]


def expected_source_bindings(worker):
    return {role: (worker.SNAPSHOT / 'scripts/revision' / (name + '.py')).as_posix()
        for role, name in zip(('file_binding', 'service', 'scoring'), PACKAGE_ROOTS)}


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(worker, inventory):
    return dict(state='NEW_EPA_VALIDATION_SOURCE_CLOSURE_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False)


def prepare():
    worker = require_reviews(); wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_FIRST_NEW_VALIDATION_SOURCE_BUNDLE', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(INSTALL_SOURCE, worker.SNAPSHOT.as_posix(), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA validation source stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA validation source stderr'), stdout.channel.recv_exit_status())
        result = retain('installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('snapshot'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED', worker.SNAPSHOT.as_posix(),
            [dict(relative_path=r['name'], byte_count=r['bytes']) for r in inventory], True):
        raise RuntimeError('new validation source installation unconfirmed; no replay')
    report = prepared_record(worker, inventory); save('prepared', report); return report


def descriptor(case, method, shard, node):
    worker = worker_module()
    if case not in worker.CASES or method not in worker.METHODS or shard not in worker.SHARDS or node not in worker.NODES:
        raise ValueError('one fixed case/method/whole-budget shard and approved CPU node required')
    resources = worker.binding_definition()['execution']
    environment = dict(ENV, PYTHONPATH=worker.SNAPSHOT.as_posix(), PYTHONNOUSERSITE='1')
    command = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env', *[k + '=' + v for k, v in environment.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(),
        '--case', case, '--method', method, '--shard', shard, '--write'])
    return dict(case=case, method=method, shard=shard, node=node, command=command, cwd=worker.ROOT.as_posix(),
        output=worker.specification(case, method, shard)['output'],
        signature='sensing-compressibility/' + NAME + '/' + case + '/' + method + '/' + shard,
        cpu_cores=resources['cpu_cores'], ram_mib=resources['ram_mib'], max_auto_retry=0, result_sync=False)


def label_for(item):
    return '.'.join(item[key] for key in ('case', 'method', 'shard'))


def require_unattempted(item):
    if Path(str(BASE) + '.' + label_for(item) + '.submission_intent.json').exists():
        raise RuntimeError('this new validation coordinate already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('validation coordinate already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('validation coordinate archived; no replay')


def task_binding(item):
    return dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'],
        ram_mb=item['ram_mib'], allowed_nodes=[item['node']], max_auto_retry=0)


def submit(case, method, shard, node):
    worker = require_reviews(); item = descriptor(case, method, shard, node); require_unattempted(item)
    _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != prepared_record(worker, inventory):
        raise RuntimeError('this new complete installed source closure required')
    label = label_for(item); inputs = worker.source_inputs(case)
    save(label + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_VALIDATION_NODE_ADMISSION'))
    environment = dict(ENV, PYTHONPATH=worker.SNAPSHOT.as_posix(), PYTHONNOUSERSITE='1')
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), case, json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=environment)
        started = time.monotonic()
        facts = retain(label + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or not 0 <= time.monotonic() - started <= 120
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != expected_source_bindings(worker)
            or len(facts.get('inputs', [])) != len(inputs) or {row.get('role') for row in facts['inputs']} != set(inputs)
            or any(row.get('ready') is not True or row.get('path') != inputs[row['role']]['path'] for row in facts['inputs'])):
        raise RuntimeError('actual selected-node input/source/runtime/resource admission incomplete; no later remote/CLI')
    save(label + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'],
        local_admission_elapsed_seconds=time.monotonic() - started, freshness_clock='LOCAL_MONOTONIC_NOT_REMOTE_WALLCLOCK'))
    argv = [records.CLI, 'submit', '--description', 'Sensing EPA fixed2022 service ' + case + '/' + method + '/' + shard,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Fixed2022 whole-year validation at original training-ranked budgets; reuse accepted fits and lambdas, retained inputs only before scoring, no retraining, future observations or deployment selection.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole validation CLI uncertain; no later remote/CLI/replay') from exc
    save(label + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole validation CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    if any(task.get(k) != v for k, v in task_binding(item).items()): raise RuntimeError('actual validation queue binding differs')
    report = dict(item, state='NEW_EPA_VALIDATION_SERVICE_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(label + '.submission_receipt', report); return report


def collect(case, method, shard):
    worker = require_reviews(); label = '.'.join((case, method, shard))
    receipt = read(Path(str(BASE) + '.' + label + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(case, method, shard, receipt['node'])
    task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_EPA_VALIDATION_SERVICE_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original validation submission receipt differs')
    if any(task.get(k) != v for k, v in task_binding(item).items()): raise RuntimeError('original validation terminal identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='EPA_VALIDATION_SERVICE_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original validation terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], case=case, method=method, shard=shard, node=item['node'], uid=1004, gid=1008)
    save(label + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(label + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original validation exit/result differs')
    if task['exit_code']:
        save(label + '.failure', value); raise RuntimeError('new validation failure retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small validation original bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('new original validation scope differs')
    worker.validate_shard_report(original)
    destination = LOCAL / ('logs/' + NAME + '_originals') / case / method / shard
    destination.mkdir(parents=True); path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first validation original copy differs')
    report = dict(state='NEW_EPA_VALIDATION_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', case=case, method=method, shard=shard,
        task_id=task['id'], original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body),
        first_copy_bytes_compared=True, scientific_acceptance=False)
    save(label + '.first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--case'); parser.add_argument('--method'); parser.add_argument('--shard'); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2
    label = '.'.join((args.case or 'source', args.method or 'all', args.shard or 'bundle', args.phase))
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare()
        elif args.phase == 'submit': report = submit(args.case, args.method, args.shard, args.node)
        else: report = collect(args.case, args.method, args.shard)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_EPA_VALIDATION_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'EPA_VALIDATION_SERVICE_NOT_TERMINAL_NO_SESSION': save(label + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
