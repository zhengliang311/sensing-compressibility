"""One shared adopted EPA training-ID binding; no observation or prediction input."""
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
NAME = 'stage2_epa_88101_baseline_sentinel_ids_20261107_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage2_epa_88101_baseline_sentinel_ids_once_20261107_r1.py'
FAMILIES = {'ids': NAME}
CASES = {'ids': ('two_cases',)}
REVIEW = 'logs/' + NAME + '_controller_independent_review.json'
# Direct human-adopted rule is the authority; only12 exact training-ID metadata inputs.
NODE = protocol.NODE


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module(family):
    return importlib.import_module(FAMILIES[family])


def require_adoption(value):
    expected = {
        'L1__full_training': dict(physical_training_stations=76, unchanged_guidance_task='t26964', fixed_sentinel_count=13,
            sentinel_rank_slice_zero_based=[63, 76], baseline_candidate_rank_slice_zero_based=[0, 63], baseline_candidate_capacity=63),
        'L2__full_training': dict(physical_training_stations=312, unchanged_guidance_task='t28489', fixed_sentinel_count=40,
            sentinel_rank_slice_zero_based=[272, 312], baseline_candidate_rank_slice_zero_based=[0, 272], baseline_candidate_capacity=272)}
    if (value.get('state') != 'DIRECT_HUMAN_ADOPTED_EPA_BASELINE_FIXED_TRAIN_RANKING_TAIL_SENTINELS_BEFORE_VALIDATION_ERRORS'
            or value.get('baseline_extra_mandatory_physical_ids') != []
            or value.get('training_graph_K_order_center_scale_or_fit_changed') is not False
            or value.get('validation_2022_observations_or_errors_used') is not False
            or value.get('future_2023_2024_read') is not False or set(value.get('cases', {})) != set(expected)
            or any(any(value['cases'][case].get(key) != item for key, item in row.items()) for case, row in expected.items())):
        raise RuntimeError('direct adopted baseline and exact13/40 tails required before Session')


def require_reviews(family):
    if family not in FAMILIES: raise ValueError('only one shared ID-only task')
    review = read(REVIEW); worker = worker_module(family)
    source = read('logs/' + worker.NAME + '_source_independent_review.json')
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or source.get('independent') != 'PASS'
            or source.get('reviewed_worker') != 'scripts/revision/' + worker.NAME + '.py'
            or source.get('reviewed_config') != 'configs/' + worker.NAME + '.json'):
        raise RuntimeError('actual new ID-only source/config/controller reviews required before Session')
    require_adoption(read(worker.ADOPTION))
    l1, l2 = [read(path) for path in worker.binding_definition()['accepted_guidance_records']]
    fitted = read(worker.binding_definition()['accepted_fit_record'])
    if (l1.get('main') != 'PASS' or (l1.get('task_id'), l1.get('case'), l1.get('N'), l1.get('K_op')) != ('t26964', 'L1__full_training', 76, 63)
            or l1.get('state') != 'SCIENTIFICALLY_ACCEPTED_EPA_L1_88101_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_INTERFACE_ONLY'
            or l2.get('main') != 'PASS' or l2.get('guidance', {}).get('state') != 'ACCEPTED_EPA_L2_COMPLETE_RANKING_AND_TRAIN_ONLY_GUIDANCE_ONLY'
            or l2.get('guidance', {}).get('task_id') != 't28489'
            or fitted.get('main') != 'PASS_TWO_BUDGET_INDEPENDENT_TRAIN_ONLY_COVARIANCE_PRECURSORS'
            or {case: row.get('task_id') for case, row in fitted.get('cases', {}).items()} != {'L1__full_training': 't28712', 'L2__full_training': 't28713'}):
        raise RuntimeError('existing exact guidance/fit acceptances required before Session; no re-fit or re-ranking')
    if read('configs/' + worker.NAME + '.json') != worker.binding_definition():
        raise RuntimeError('fixed new training-ID binding differs')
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


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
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
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA training-ID binding source stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA training-ID binding source stderr'), stdout.channel.recv_exit_status())
        result = retain(family + '.installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
        raise RuntimeError('new source installation unconfirmed; no replay')
    report = dict(state='NEW_EPA_BASELINE_SENTINEL_IDS_SOURCE_PAIR_INSTALLED_ONLY', family=family, members=inventory,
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


def require_unattempted(item):
    label = item['family'] + '.' + item['case']
    if Path(str(BASE) + '.' + label + '.submission_intent.json').exists():
        raise RuntimeError('this new EPA training-ID binding already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('EPA training-ID binding already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('EPA training-ID binding archived; no replay')


def fresh_local_request(started, checked):
    return 0 <= checked - started <= 120


def submit(family, case, node):
    worker = require_reviews(family); item = descriptor(family, case, node); require_unattempted(item)
    _, inventory = members(family); prepared = read(Path(str(BASE) + '.' + family + '.prepared.json').relative_to(LOCAL))
    if prepared != dict(state='NEW_EPA_BASELINE_SENTINEL_IDS_SOURCE_PAIR_INSTALLED_ONLY', family=family, members=inventory,
            snapshot=worker.SNAPSHOT.as_posix(), scientific_execution=False):
        raise RuntimeError('this new installed source pair required')
    label = family + '.' + case; inputs = worker.source_inputs(case)
    save(label + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_TRAINING_ID_ONLY_NODE_ADMISSION'))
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
        raise RuntimeError('EPA training-ID binding actual selected-node admission incomplete; no later remote/CLI')
    save(label + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], local_admission_elapsed_seconds=time.monotonic() - visibility_started, freshness_clock='LOCAL_MONOTONIC_NOT_REMOTE_WALLCLOCK'))
    # MCP submit lacks explicit retry0/protection/sync controls; use the original CLI.
    argv = [records.CLI, 'submit', '--description', 'Sensing adopted EPA training-only station IDs ' + case,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Join the two accepted training physical-ID axes and saved rankings to the explicitly adopted baseline candidates and fixed13/40 tail sentinels; only identity/ranking metadata arrays, no scientific observations, fit means/covariances, validation, predictions or future read.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole EPA training-ID binding CLI uncertain; no later remote/CLI/replay') from exc
    save(label + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole EPA training-ID binding CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('actual EPA training-ID binding queue binding differs')
    report = dict(item, state='NEW_EPA_BASELINE_SENTINEL_IDS_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(label + '.submission_receipt', report); return report


def collect(family, case):
    worker = require_reviews(family); label = family + '.' + case
    receipt = read(Path(str(BASE) + '.' + label + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(family, case, receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_EPA_BASELINE_SENTINEL_IDS_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original EPA training-ID binding receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('original EPA training-ID binding terminal identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='EPA_BASELINE_SENTINEL_IDS_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original EPA training-ID binding terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], case=case, node=item['node'], uid=1004, gid=1008)
    save(label + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain(label + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original EPA training-ID binding exit/result differs')
    if task['exit_code']:
        save(label + '.failure', value); raise RuntimeError('new EPA training-ID binding failure retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small EPA training-ID binding original bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()):
        raise RuntimeError('new original EPA training-ID binding scope differs')
    destination = LOCAL / ('logs/' + NAME + '_originals') / family / case; destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first EPA training-ID binding original copy differs')
    report = dict(state='NEW_EPA_BASELINE_SENTINEL_IDS_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', family=family, case=case, task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save(label + '.first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--family', choices=tuple(FAMILIES), required=True); parser.add_argument('--case'); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2; label = args.family + '.' + str(args.case or 'source') + '.' + args.phase
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare(args.family)
        elif args.phase == 'submit': report = submit(args.family, args.case, args.node)
        else: report = collect(args.family, args.case)
        code = 0
    except Exception as exc: report = dict(state='HOLD_NEW_EPA_BASELINE_SENTINEL_IDS_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'EPA_BASELINE_SENTINEL_IDS_NOT_TERMINAL_NO_SESSION': save(label + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
