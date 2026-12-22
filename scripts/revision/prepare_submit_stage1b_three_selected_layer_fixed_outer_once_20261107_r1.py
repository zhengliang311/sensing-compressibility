"""The three actually selected families; fixed outer comparison, no reselection."""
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
NAME = 'stage1b_three_selected_layer_fixed_outer_20261107_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage1b_three_selected_layer_fixed_outer_once_20261107_r1.py'
FAMILIES = {'selected': NAME}
CASES = {'selected': ('eea_l0', 'webtris_l0', 'tamu_load_l0')}
SOURCE_REVIEW = 'logs/' + NAME + '_source_independent_review.json'
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
SELECTION_MAIN = 'logs/stage1b_three_case_train_inner_layer_selection_scientific_main_20261107_r1.json'
SELECTION_INDEPENDENT = 'logs/stage1b_three_case_train_inner_layer_selection_scientific_independent_qualification_20261107_r1.json'
SELECTED = {'eea_l0': 'W_layer5', 'webtris_l0': 'W_corr', 'tamu_load_l0': 'W_mi'}
NODE = protocol.NODE.replace('worker.load_math()', 'worker.load_math(case)')
PAIR_NAME = 'stage1b_selected_layer_uncreated_pair_continuation_20261107_r1'
PAIR_BASE = LOCAL / ('logs/' + PAIR_NAME + '.dispatch')
PAIR_AUTHORITY = 'logs/stage1b_selected_layer_uncreated_pair_continuation_human_authority_20261107_r1.json'
PAIR_REVIEW = 'logs/' + PAIR_NAME + '_controller_independent_review.json'
PAIR_CASES = ('webtris_l0', 'tamu_load_l0')


def save(label, value, base=BASE):
    with Path(str(base) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module(family):
    return importlib.import_module(FAMILIES[family])


def require_reviews(family):
    if family not in FAMILIES: raise ValueError('one fixed selected-layer family only')
    review, source, authority = read(REVIEW), read(SOURCE_REVIEW), read(AUTHORITY)
    if review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER:
        raise RuntimeError('actual independent new selected-layer controller review required')
    if (source.get('independent') != 'PASS' or source.get('reviewed_worker') != 'scripts/revision/' + NAME + '.py'
            or source.get('reviewed_config') != 'configs/' + NAME + '.json'):
        raise RuntimeError('actual independent selected-layer worker/config review required')
    if (authority.get('state') != 'HUMAN_AUTHORIZED_SECTION70_THREE_SELECTED_LAYER_FIXED_OUTER'
            or authority.get('fixed_cases') != SELECTED or authority.get('max_auto_retry') != 0
            or authority.get('result_sync') is not False):
        raise RuntimeError('exact human-selected three-case outer scope required')
    main, independent = read(SELECTION_MAIN), read(SELECTION_INDEPENDENT)
    if (main.get('state') != 'SCIENTIFICALLY_ACCEPTED_TRAIN_INNER_LAYER_FAMILIES_ONLY'
            or independent.get('independent') != 'PASS_TRAIN_INNER_LAYER_FAMILY_SELECTION_ONLY'
            or any(record.get('task_id') != 't30638' or record.get('selected_layers') != SELECTED for record in (main, independent))):
        raise RuntimeError('both real accepted t30638 selections required before any Session')
    worker = worker_module(family)
    if read('configs/' + worker.NAME + '.json') != worker.binding_definition():
        raise RuntimeError('fixed new selected-layer scientific binding differs')
    return worker


def members(family):
    values = []
    for directory, suffix in (('scripts/revision', '.py'), ('configs', '.json')):
        body = (LOCAL / directory / (FAMILIES[family] + suffix)).read_bytes()
        if suffix == '.py': ast.parse(body, feature_version=(3, 10))
        values.append(dict(name=FAMILIES[family] + suffix, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new source pair exceeds retained64KiB wire')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def retain(label, reply, gateway, base=BASE):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr), base)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepare(family):
    worker = require_reviews(family); wire, inventory = members(family)
    save(family + '.installation_intent', dict(state='CONSUMED_BEFORE_FIRST_NEW_SOURCE_PAIR', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([row['name'] for row in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'selected-layer fixed outer source stdout'),
            access.transport.channel_text(stderr.read(65537), 'selected-layer fixed outer source stderr'), stdout.channel.recv_exit_status())
        result = retain(family + '.installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
        raise RuntimeError('new source installation unconfirmed; no replay')
    report = dict(state='NEW_SELECTED_LAYER_FIXED_OUTER_SOURCE_PAIR_INSTALLED_ONLY', family=family, members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False)
    save(family + '.prepared', report); return report


def descriptor(family, case, node):
    worker = worker_module(family)
    if case not in CASES[family] or node not in worker.NODES: raise ValueError('fixed validation case/CPU node required')
    resources = worker.binding_definition()['execution']
    command = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), '--case', case, '--write'])
    return dict(family=family, case=case, node=node, command=command, cwd=worker.ROOT.as_posix(),
        output=worker.specification(case)['output'], signature='sensing-compressibility/' + worker.NAME + '/' + case,
        cpu_cores=resources['cpu_cores'], ram_mib=resources['ram_mib'], max_auto_retry=0, result_sync=False)


def require_unattempted(item, base=BASE):
    label = item['family'] + '.' + item['case']
    if Path(str(base) + '.' + label + '.submission_intent.json').exists():
        raise RuntimeError('this new selected-layer fixed outer already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('selected-layer fixed outer already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('selected-layer fixed outer archived; no replay')


def installed_inventory(family, worker):
    _, inventory = members(family); prepared = read(Path(str(BASE) + '.' + family + '.prepared.json').relative_to(LOCAL))
    if prepared != dict(state='NEW_SELECTED_LAYER_FIXED_OUTER_SOURCE_PAIR_INSTALLED_ONLY', family=family, members=inventory,
            snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False):
        raise RuntimeError('this new installed source pair required')
    return inventory


def submit(family, case, node):
    worker = require_reviews(family)
    return submit_once(family, case, node, worker, installed_inventory(family, worker), BASE)


def submit_once(family, case, node, worker, inventory, base):
    item = descriptor(family, case, node); require_unattempted(item, base)
    label = family + '.' + case; inputs = worker.source_inputs(case)
    save(label + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_SELECTED_LAYER_FIXED_OUTER_NODE_ADMISSION'), base)
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), case, json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=ENV)
        started = time.monotonic()
        facts = retain(label + '.visibility', session.node(node, command, timeout=45), session.selected_gateway, base)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or not 0 <= time.monotonic() - started <= 120
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or len(facts.get('inputs', [])) != len(inputs) or {row.get('role') for row in facts['inputs']} != set(inputs)
            or any(row.get('ready') is not True or row.get('path') != inputs[row['role']]['path'] for row in facts['inputs'])):
        raise RuntimeError('selected-layer fixed outer actual selected-node admission incomplete; no later remote/CLI')
    save(label + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], local_admission_elapsed_seconds=time.monotonic() - started, freshness_clock='LOCAL_MONOTONIC_NOT_REMOTE_WALLCLOCK'), base)
    # MCP submit lacks explicit retry0/protection/sync controls; use the original CLI.
    argv = [records.CLI, 'submit', '--description', 'Sensing fixed-cohort selected-layer fixed outer ' + case,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Compare exactly one accepted training-inner-selected layer per case at its original full-training K and original outer full denominator; no reselection, main refit, decoder or future inputs.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)), base)
        raise RuntimeError('sole selected-layer fixed outer CLI uncertain; no later remote/CLI/replay') from exc
    save(label + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr), base)
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole selected-layer fixed outer CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('actual selected-layer fixed outer queue binding differs')
    report = dict(item, state='NEW_SELECTED_LAYER_FIXED_OUTER_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(label + '.submission_receipt', report, base); return report


def require_pair_review():
    review, authority = read(PAIR_REVIEW), read(PAIR_AUTHORITY)
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or review.get('reviewed_mode') != 'continue-uncreated-pair-once'):
        raise RuntimeError('new uncreated-pair mode independent review required')
    if (authority.get('state') != 'HUMAN_AUTHORIZED_SECTION73_UNCREATED_WEBTRIS_TAMU_PAIR_ONCE'
            or authority.get('fixed_cases') != {case: SELECTED[case] for case in PAIR_CASES}
            or authority.get('source_reinstallation') is not False
            or authority.get('max_auto_retry') != 0 or authority.get('result_sync') is not False):
        raise RuntimeError('exact new human uncreated WebTRIS/TAMU pair direction required')


def require_original_pair_uncreated():
    """Bind the one pre-command Web failure and the untouched TAMU coordinate."""
    old_web = descriptor('selected', 'webtris_l0', 'node004')
    if read(Path(str(BASE) + '.selected.webtris_l0.submission_intent.json').relative_to(LOCAL)) != dict(
            old_web, state='CONSUMED_BEFORE_ONE_SELECTED_LAYER_FIXED_OUTER_NODE_ADMISSION'):
        raise RuntimeError('original Web identity differs; no continuation')
    if read(Path(str(BASE) + '.selected.webtris_l0.submit.disposition.json').relative_to(LOCAL)) != dict(
            state='HOLD_NEW_SELECTED_LAYER_FIXED_OUTER_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',
            error_type='AuthenticationException', error='Authentication failed: transport shut down or saw EOF'):
        raise RuntimeError('original pre-command Web establishment failure differs')
    for case in PAIR_CASES:
        forbidden = ['visibility', 'fresh_workorder', 'submission_result', 'submission_receipt']
        if case == 'tamu_load_l0': forbidden.append('submission_intent')
        if any(Path(str(BASE) + '.selected.' + case + '.' + suffix + '.json').exists() for suffix in forbidden):
            raise RuntimeError('old pair target has a later/uncertain attempt; no continuation')
    eea = read(Path(str(BASE) + '.selected.eea_l0.submission_receipt.json').relative_to(LOCAL))
    if eea != dict(descriptor('selected', 'eea_l0', 'node003'),
            state='NEW_SELECTED_LAYER_FIXED_OUTER_SUBMITTED_NOT_ACCEPTED', task_id='t30640', scientific_acceptance=False):
        raise RuntimeError('already-created EEA identity must remain excluded')


def continue_uncreated_pair_once(family, web_node, tamu_node):
    worker = require_reviews(family); require_pair_review(); require_original_pair_uncreated()
    inventory = installed_inventory(family, worker)
    installation = read(Path(str(BASE) + '.' + family + '.installation_result.json').relative_to(LOCAL))
    installed = json.loads(installation['stdout'])
    if (installation.get('returncode') != 0 or installation.get('stderr')
            or installed != dict(first_copy_bytes_compared=True, members=inventory, scientific_execution=False,
                                 state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY')):
        raise RuntimeError('original source installation must be confirmed; never reinstall')
    items = [descriptor(family, case, node) for case, node in zip(PAIR_CASES, (web_node, tamu_node))]
    for item in items: require_unattempted(item, PAIR_BASE)
    save('pair.continuation_intent', dict(state='CONSUMED_BEFORE_FIRST_UNCREATED_PAIR_NODE_ADMISSION',
        items=items, old_web_intent_consumed=True, eea_t30640_excluded=True, source_reinstallation=False), PAIR_BASE)
    reports = []
    for item in items:
        reports.append(submit_once(family, item['case'], item['node'], worker, inventory, PAIR_BASE))
    return dict(state='UNCREATED_SELECTED_LAYER_PAIR_SUBMITTED_NOT_ACCEPTED',
                task_receipts=reports, source_reinstallation=False, scientific_acceptance=False)


def collect(family, case, base=BASE):
    worker = require_reviews(family); label = family + '.' + case
    receipt = read(Path(str(base) + '.' + label + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(family, case, receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_SELECTED_LAYER_FIXED_OUTER_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original selected-layer fixed outer receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('original selected-layer fixed outer terminal identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='SELECTED_LAYER_FIXED_OUTER_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original selected-layer fixed outer terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], case=case, node=item['node'], uid=1004, gid=1008)
    save(label + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted), base)
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(label + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway, base)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original selected-layer fixed outer exit/result differs')
    if task['exit_code']:
        save(label + '.failure', value, base); raise RuntimeError('new selected-layer fixed outer failure retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small selected-layer fixed outer original bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('new original selected-layer fixed outer scope differs')
    destination = LOCAL / ('logs/' + NAME + '_originals') / family / case; destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first selected-layer fixed outer original copy differs')
    report = dict(state='NEW_SELECTED_LAYER_FIXED_OUTER_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', family=family, case=case, task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save(label + '.first_copy', report, base); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=(
        'prepare', 'submit', 'collect', 'continue-uncreated-pair-once', 'collect-uncreated-pair-once'))
    parser.add_argument('--family', choices=tuple(FAMILIES), required=True); parser.add_argument('--case'); parser.add_argument('--node')
    parser.add_argument('--web-node'); parser.add_argument('--tamu-node')
    args = parser.parse_args(argv); code = 2; label = args.family + '.' + str(args.case or 'source') + '.' + args.phase
    continuation = args.phase in ('continue-uncreated-pair-once', 'collect-uncreated-pair-once')
    base = PAIR_BASE if continuation else BASE
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare(args.family)
        elif args.phase == 'submit': report = submit(args.family, args.case, args.node)
        elif args.phase == 'continue-uncreated-pair-once':
            if args.case or args.node: raise ValueError('fixed two-case continuation uses only --web-node and --tamu-node')
            report = continue_uncreated_pair_once(args.family, args.web_node, args.tamu_node)
        elif args.phase == 'collect-uncreated-pair-once':
            require_pair_review()
            if args.case not in PAIR_CASES: raise ValueError('only the two new pair receipts may be collected')
            report = collect(args.family, args.case, PAIR_BASE)
        else: report = collect(args.family, args.case)
        code = 0
    except Exception as exc: report = dict(state='HOLD_NEW_SELECTED_LAYER_FIXED_OUTER_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'SELECTED_LAYER_FIXED_OUTER_NOT_TERMINAL_NO_SESSION': save(label + '.disposition', report, base)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
