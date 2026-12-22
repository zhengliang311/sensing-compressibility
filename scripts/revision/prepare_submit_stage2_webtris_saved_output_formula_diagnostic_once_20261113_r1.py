"""One sparse WebTRIS saved-output formula diagnostic; no model replacement."""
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
import stage2_webtris_saved_output_formula_diagnostic_20261113_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
CASE = 'webtris_l0'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage2_webtris_saved_output_formula_diagnostic_once_20261113_r1.py'
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
WORKORDER = 'logs/' + NAME + '_workorder.json'
AUTHORITY = 'logs/sensing_webtris_diagnosis_parallel_direction_20261113_r1.json'
ORIGINAL_COMPLETE = 'logs/stage2_three_mature_retained_service_20261112_r1_originals/webtris_l0/complete.json'
LOCALIZATION = 'logs/webtris_high_budget_site_error_20261113_r1.summary.json'
LOCALIZATION_REVIEW = 'logs/webtris_high_budget_site_error_capture_independent_qualification_20261113_r1.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
NODE = protocol.NODE.replace("if hasattr(worker,'load_math'):worker.load_math()", 'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def require_reviews():
    review, authority, order = read(REVIEW), read(AUTHORITY), read(WORKORDER)
    if ((review.get('independent'), review.get('reviewed_worker'), review.get('reviewed_config'), review.get('reviewed_controller'))
            != ('PASS', WORKER, CONFIG, CONTROLLER)):
        raise RuntimeError('actual sparse-diagnostic worker/config/controller independent review required')
    if (authority.get('state') != 'HUMAN_ADOPTED_EXISTING_WEBTRIS_ERROR_DIAGNOSIS_AND_INDEPENDENT_READY_WORK'
            or order.get('state') != 'PREPARED_ONE_SPARSE_WEBTRIS_SAVED_FORMULA_DIAGNOSTIC_NOT_EXECUTED'
            or (order.get('worker'), order.get('configuration'), order.get('controller'), order.get('authority'))
                != (WORKER, CONFIG, CONTROLLER, AUTHORITY)
            or order.get('original_complete') != ORIGINAL_COMPLETE or order.get('localization') != LOCALIZATION
            or read(CONFIG) != worker.binding_definition()):
        raise RuntimeError('adopted saved-output diagnostic direction or actual workorder differs')
    source, localized, qualification = read(ORIGINAL_COMPLETE), read(LOCALIZATION), read(LOCALIZATION_REVIEW)
    if ((source.get('schema'), source.get('case'), source.get('scheduler_task_id'), source.get('N'))
                != ('stage2_three_mature_retained_service_20261112_r1', CASE, 't30945', 743)
            or (localized.get('state'), localized.get('case'), localized.get('budgets'))
                != ('EXISTING_WEBTRIS_SITE_SCORE_LOCALIZATION_ONLY', CASE, [372,492,520])
            or localized.get('all_three_original_view_totals_agree') is not True
            or localized.get('physical_axes_and_sentinel_sets_agree') is not True
            or qualification.get('independent') != 'PASS'):
        raise RuntimeError('original saved-panel and accepted localization binding required')


def members():
    values = []
    for path in (WORKER, CONFIG):
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'):
            ast.parse(body, filename=path, feature_version=(3,10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new diagnostic source pair exceeds original64KiB installation bound')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='SPARSE_WEBTRIS_DIAGNOSTIC_SOURCE_PAIR_INSTALLED_ONLY', members=inventory,
                snapshot=worker.SNAPSHOT.as_posix(), diagnostic_executed=False)


def prepare():
    require_reviews()
    wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_DIAGNOSTIC_SOURCE_PAIR_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'formula installation stdout'),
            access.transport.channel_text(stderr.read(65537), 'formula installation stderr'), stdout.channel.recv_exit_status())
        value = retain('installation_result', reply, session.selected_gateway)
        if (value.get('state'), value.get('members'), value.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('new diagnostic source-pair installation unconfirmed')
    report = prepared_record(inventory)
    save('prepared', report)
    return report


def descriptor(node):
    if node not in worker.NODES:
        raise ValueError('one approved CPU node required')
    command = shlex.join(['timeout', '3600s', 'env', *[k + '=' + v for k,v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (NAME + '.py')).as_posix(), '--write'])
    return dict(case=CASE, node=node, command=command, cwd=worker.ROOT.as_posix(),
        signature='sensing-compressibility/' + NAME, output=worker.specification(CASE)['output'],
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def queue_binding(item):
    return dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'],
                cpu_cores=1, ram_mb=4096, allowed_nodes=[item['node']], max_auto_retry=0)


def inputs_for():
    return dict(worker.source_inputs(CASE), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))


def submit(node):
    require_reviews()
    item = descriptor(node)
    if Path(str(BASE) + '.submission_intent.json').exists() or any(r.get('signature') == item['signature'] for r in records.queue_tasks()):
        raise RuntimeError('new diagnostic opportunity already consumed')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream):
                raise RuntimeError('new diagnostic task archived; no replay')
    _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != prepared_record(inventory):
        raise RuntimeError('confirmed original new diagnostic source-pair installation required')
    inputs = inputs_for()
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_DIAGNOSTIC_NODE_ADMISSION'))
    started = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), CASE, json.dumps(inventory), json.dumps(inputs), '4096', environment=ENV)
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid'))
                    != ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, CASE, 1004, 1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
                or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
                or not 0 <= time.monotonic() - started <= 120
                or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
                or facts.get('source_bindings') != dict(numpy='2.1.3', diagnostic_worker=(worker.SNAPSHOT / (NAME + '.py')).as_posix())
                or len(facts.get('inputs', [])) != len(inputs) or {r.get('role') for r in facts.get('inputs', [])} != set(inputs)
                or any(r.get('ready') is not True or r.get('path') != inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('fresh exact diagnostic dependency/runtime/resource admission incomplete')
    save('fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], source_bindings=facts['source_bindings']))
    argv = [records.CLI, 'submit', '--description', 'WebTRIS sparse saved-output formula diagnostic',
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node]
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole diagnostic CLI uncertain; no replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole diagnostic CLI unconfirmed')
    task = records.exact_queue_records(ids)[ids[0]]
    if any(task.get(k) != v for k,v in queue_binding(item).items()):
        raise RuntimeError('actual new diagnostic queue binding differs')
    report = dict(item, state='SPARSE_WEBTRIS_DIAGNOSTIC_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report)
    return report


def terminal_exit_candidate(task):
    return task.get('status') in ('done','failed') or (task.get('status') == 'running'
        and task.get('terminal_transition_deferred') is True and type(task.get('exit_code')) is int
        and type(task.get('backend_finished_at')) in (int,float) and task['backend_finished_at'] > 0)


def collect():
    require_reviews()
    receipt = read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(receipt['node'])
    if receipt != dict(item, state='SPARSE_WEBTRIS_DIAGNOSTIC_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original diagnostic receipt differs')
    task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if any(task.get(k) != v for k,v in queue_binding(item).items()):
        raise RuntimeError('original diagnostic task identity differs')
    if not terminal_exit_candidate(task):
        return dict(state='SPARSE_DIAGNOSTIC_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original diagnostic terminal exit/token/log missing')
    wanted = dict(schema=NAME, state=worker.STATE, case=CASE, scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save('readback_intent', dict(item, task_id=task['id'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted),
            environment={'PYTHONDONTWRITEBYTECODE':'1'})
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original diagnostic exit/token differs')
    if task['exit_code']:
        save('failure', value)
        raise RuntimeError('original diagnostic failed; small log retained, no replay')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'):
        raise RuntimeError('original diagnostic small-result length differs')
    result = json.loads(body)
    if any(type(result.get(k)) is not type(v) or result[k] != v for k,v in wanted.items()):
        raise RuntimeError('original diagnostic result identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals')
    destination.mkdir()
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first diagnostic summary copy differs')
    report = dict(state='SPARSE_DIAGNOSTIC_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True,
        original_exit_code=0, scientific_acceptance=False)
    save('first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare','submit','collect'))
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if args.phase != 'submit' and args.node:
            raise ValueError('only submit accepts one approved node')
        report = prepare() if args.phase == 'prepare' else submit(args.node) if args.phase == 'submit' else collect()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get('state') != 'SPARSE_DIAGNOSTIC_NOT_TERMINAL_NO_SESSION':
        save(args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
