"""One authorized TAMU-only continuation; reuse installed science unchanged."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_three_mature_retained_service_once_20261112_r1 as original

LOCAL, access, records, worker = original.LOCAL, original.access, original.records, original.worker
NAME = 'stage2_tamu_retained_service_continuation_20261112_r1'
CASE = 'tamu_load_l0'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONTROLLER = 'scripts/revision/prepare_submit_stage2_tamu_retained_service_continuation_once_20261112_r1.py'
AUTHORITY = 'logs/stage2_tamu_retained_service_continuation_human_authority_20261112_r1.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
PREVIOUS_INTENT = 'logs/stage2_three_mature_retained_service_20261112_r1.dispatch.tamu_load_l0.submission_intent.json'
PREVIOUS_DISPOSITION = 'logs/stage2_three_mature_retained_service_20261112_r1.dispatch.tamu_load_l0.submit.disposition.json'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def require_reviews():
    original.require_reviews()
    authority, review = original.read(AUTHORITY), original.read(REVIEW)
    wanted = dict(state='HUMAN_AUTHORIZED_NEW_SINGLE_TAMU_CONTINUATION', case=CASE,
        previous_intent=PREVIOUS_INTENT, previous_disposition=PREVIOUS_DISPOSITION,
        reuse_installed_sources=True, no_scientific_or_resource_change=True)
    if (any(type(authority.get(k)) is not type(v) or authority[k] != v for k, v in wanted.items())
            or (review.get('independent'), review.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new TAMU-only authority and actual controller review required')
    old_item = original.descriptor(CASE, 'node001')
    if (original.read(PREVIOUS_INTENT) != dict(old_item, state='CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION')
            or original.read(PREVIOUS_DISPOSITION) != dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type='TimeoutError', error='')):
        raise RuntimeError('retained pre-CLI timeout disposition differs')
    for label in ('visibility', 'fresh_workorder', 'submission_result', 'submission_receipt'):
        if Path(str(original.BASE) + '.' + CASE + '.' + label + '.json').exists():
            raise RuntimeError('old opportunity has later evidence; no continuation')


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed or incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def submit(node):
    require_reviews()
    item = original.descriptor(CASE, node)
    if Path(str(BASE) + '.submission_intent.json').exists():
        raise RuntimeError('new TAMU continuation already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('TAMU task already exists; no duplicate')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream):
                raise RuntimeError('TAMU task archived; no replay')
    _, inventory = original.members()
    if original.read(Path(str(original.BASE) + '.prepared.json').relative_to(LOCAL)) != original.prepared_record(inventory):
        raise RuntimeError('original installed source pair differs; no reinstall')
    inputs = original.inputs_for(CASE)
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_SINGLE_TAMU_ADMISSION',
                                  previous_intent=PREVIOUS_INTENT, authority=AUTHORITY))
    started = time.monotonic()
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command = access.transport.python_command(original.NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), CASE, json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=original.ENV)
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, CASE, 1004, 1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
                or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
                or time.monotonic() - started > 120
                or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
                or facts.get('source_bindings') != {key: (worker.NUMERICAL_SNAPSHOT / 'scripts/revision' / (name + '.py')).as_posix()
                    for key, name in worker.MODULE_NAMES.items()}
                or {r.get('role') for r in facts.get('inputs', [])} != set(inputs) or len(facts['inputs']) != len(inputs)
                or any(r.get('ready') is not True or r.get('path') != inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('fresh original input/runtime/resource admission incomplete')
    save('fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], source_bindings=facts['source_bindings']))
    argv = [records.CLI, 'submit', '--description', 'Fixed-guidance original-unit service ' + CASE,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node]
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole continuation CLI uncertain; no replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole continuation CLI unconfirmed')
    row = records.exact_queue_records(ids)[ids[0]]
    if any(row.get(k) != v for k, v in original.queue_binding(item).items()):
        raise RuntimeError('actual TAMU queue binding differs')
    report = dict(item, state='TAMU_CONTINUATION_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report)
    return report


def collect():
    require_reviews()
    receipt = original.read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL))
    item = original.descriptor(CASE, receipt['node'])
    if receipt != dict(item, state='TAMU_CONTINUATION_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('new TAMU continuation receipt differs')
    task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if any(task.get(k) != v for k, v in original.queue_binding(item).items()):
        raise RuntimeError('new TAMU original task identity differs')
    if not original.terminal_exit_candidate(task):
        return dict(state='SERVICE_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original TAMU terminal exit/token missing')
    wanted = dict(schema=original.NAME, state=original.STATE, case=CASE, scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save('readback_intent', dict(item, task_id=task['id'], expected=wanted))
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command = access.transport.python_command(original.protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted),
            environment={'PYTHONDONTWRITEBYTECODE': '1'})
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original TAMU exit/token differs')
    if task['exit_code']:
        save('failure', value)
        raise RuntimeError('original TAMU task failed; retained small log, no retry')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'):
        raise RuntimeError('original TAMU small-result length differs')
    result = json.loads(body)
    if any(type(result.get(k)) is not type(v) or result[k] != v for k, v in wanted.items()):
        raise RuntimeError('original TAMU result binding differs')
    destination = LOCAL / ('logs/' + original.NAME + '_originals') / CASE
    destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first TAMU small-result copy differs')
    report = dict(state='SERVICE_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE', task_id=task['id'], case=CASE,
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True,
        original_exit_code=0, scientific_acceptance=False)
    save('first_copy', report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('submit', 'collect'))
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if args.phase == 'submit':
            report = submit(args.node)
        else:
            if args.node:
                raise ValueError('collect uses only the new original receipt')
            report = collect()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get('state') != 'SERVICE_NOT_TERMINAL_NO_SESSION':
        save(args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
