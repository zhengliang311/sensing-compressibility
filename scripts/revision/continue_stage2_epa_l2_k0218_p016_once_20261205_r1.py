"""One authorized continuation after local state access failed before task creation."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as original

LOCAL, access, records, worker = original.LOCAL, original.access, original.records, original.worker
BATCH, NODE = 'k0218_p016', 'node002'
NAME = 'stage2_epa_l2_k0218_p016_continuation_20261205_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
PREVIOUS_BASE = Path(str(original.BASE) + '.' + BATCH)
CONTROLLER = 'scripts/revision/' + Path(__file__).name
AUTHORITY = 'logs/' + NAME + '_authority.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
STATE_ACCESS = 'logs/' + NAME + '_state_access.json'
FAILURE = 'logs/stage2_epa_l2_remaining_wave7_execution_20261205_r1.json'
FAILURE_REVIEW = 'logs/stage2_epa_l2_remaining_wave7_failure_independent_qualification_20261205_r1.json'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def previous_path(label):
    return Path(str(PREVIOUS_BASE) + '.' + label + '.json')


def requirements(read_record=original.read):
    if any(Path(str(BASE) + '.' + label + '.json').exists()
           for label in ('submission_intent', 'submit.disposition')):
        raise RuntimeError('new fixed continuation already consumed; no replay')
    plan = original.require_reviews(read_record)
    authority, review, failure, independent = (read_record(p) for p in
                                               (AUTHORITY, REVIEW, FAILURE, FAILURE_REVIEW))
    wanted = dict(state='HUMAN_AUTHORIZED_SINGLE_K0218_P016_AFTER_ORIGINAL_STATE_ACCESS',
                  batch=BATCH, node=NODE, prior_consumed_identity_remains_consumed=True,
                  original_state_access_required=True, future_read=False)
    if (any(type(authority.get(k)) is not type(v) or authority[k] != v for k, v in wanted.items())
            or (review.get('independent'), review.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new fixed continuation authority and independent source review required')
    first, stopped = failure.get('first_item', {}), independent.get('local_submission_failure', {})
    if (failure.get('state') != 'FINAL80_FIRST_ITEM_LOCAL_STATE_PERMISSION_FAILURE_BEFORE_TASK_CREATION'
            or failure.get('main') != 'PASS_FAILURE_STAGE_AND_STOP_BOUNDARY_QUALIFICATION'
            or any(first.get(k) != v for k, v in dict(batch=BATCH, node=NODE, budget=218, owners=32,
                original_cli_invoked=True, cli_exit=1, receipt_created=False, task_created_by_this_attempt=False).items())
            or (independent.get('independent'), independent.get('batch'), independent.get('node')) != ('PASS', BATCH, NODE)
            or any(stopped.get(k) != v for k, v in dict(original_cli_exit=1, original_cli_stdout_empty=True,
                own_task_creation_reached=False, own_queue_append_or_save_reached=False, receipt_present=False).items())):
        raise RuntimeError('retained original pre-task-creation failure qualification differs')
    item = original.descriptor(BATCH, NODE, plan)
    old = read_record(previous_path('submission_intent').relative_to(LOCAL))
    result = read_record(previous_path('submission_result').relative_to(LOCAL))
    disposition = read_record(previous_path('submit.disposition').relative_to(LOCAL))
    if (old.get('state') != 'CONSUMED_BEFORE_SOLE_L2_OWNER_BLOCK_NODE_ADMISSION'
            or any(old.get(k) != v for k, v in item.items())
            or result.get('returncode') != 1 or result.get('stdout') != ''
            or not all(marker in result.get('stderr', '') for marker in ('PermissionError', 'state_lock', 'path.touch()', '.lock'))
            or disposition != dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type='RuntimeError',
                                   error='sole L2 owner batch submission unconfirmed; no replay')):
        raise RuntimeError('retained original intent or CLI permission-failure records differ')
    if (previous_path('receipt').exists()
            or not all(previous_path(label).exists() for label in ('visibility', 'fresh_admission'))):
        raise RuntimeError('original target receipt or prerequisite evidence differs; no continuation')
    return plan, item


def require_state_access(read_record=original.read):
    record = read_record(STATE_ACCESS)
    wanted = dict(state='ORIGINAL_SCHEDULEURM_STATE_ACCESS_CONFIRMED', state_directory=str(records.STATE),
                  existing_lock_open_readwrite=True, acl_or_config_changed=False,
                  granted_for_new_single_continuation=True)
    if any(type(record.get(k)) is not type(v) or record[k] != v for k, v in wanted.items()):
        raise RuntimeError('confirmed approved access to the original Scheduleurm state is required')


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI or replay')
    return json.loads(reply.stdout)


def submit():
    plan, item = requirements()
    require_state_access()
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('original target identity archived; no replay')
    before = original.queue_audit(item, records.queue_tasks())
    _, inventory = original.members()
    if original.read(Path(str(original.BASE) + '.source.prepared.json').relative_to(LOCAL)) != original.prepared(inventory):
        raise RuntimeError('original installed source pair differs; no reinstall')
    inputs = dict(worker.source_inputs(BATCH), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_SINGLE_K0218_P016_ADMISSION',
        previous_intent=previous_path('submission_intent').relative_to(LOCAL).as_posix(),
        authority=AUTHORITY, state_access=STATE_ACCESS, queue_before=before))
    started = time.monotonic()
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command = access.transport.python_command(original.NODE, NODE, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), item['case'], json.dumps(inventory), json.dumps(inputs), '4096', environment=original.ENV)
        facts = retain('visibility', session.node(NODE, command, timeout=45), session.selected_gateway)
    after = original.queue_audit(item, records.queue_tasks())
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', NODE, item['case'], 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != worker.source_bindings_expected()
            or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read', 'scientific_execution', 'capacity_reserved'))
            or not 0 <= time.monotonic() - started <= 120 or len(facts.get('inputs', [])) != len(inputs)
            or {r['role']: r['path'] for r in facts['inputs'] if r.get('ready') is True} !=
            {k: r['path'] for k, r in inputs.items()}):
        raise RuntimeError('fresh original dependency/source/runtime/resource admission incomplete')
    save('fresh_admission', dict(item, queue_before=before, queue_after=after, input_count=len(inputs),
        owner_plan_task_id='t39085', actual_plan_batch=next(r for r in plan['batch_rows'] if r[0] == BATCH),
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims', capacity_reserved=False,
        **{k: facts[k] for k in ('captured_epoch', 'mem_available_kib', 'affinity_cpu_count', 'load1m')}))
    argv = [records.CLI, 'submit', '--description', 'EPA L2 unique fault owners ' + BATCH,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', NODE,
        '--allow-cpu-training', '--cpu-training-justification',
        'Only direct owners assigned by accepted EPA L2 training-based fault plan; reuse frozen fits/lambda and normal daily scores; preserve all aliases and weights; no future, tuning, peer replay or normal recomputation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole continuation CLI uncertain; no replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    found = re.findall(r'submitted (t\d+)', reply.stdout, re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(found) != 1:
        raise RuntimeError('sole continuation submission unconfirmed; no replay')
    task_id = found[0]
    original.check_row(records.exact_queue_records([task_id])[task_id], item, task_id)
    receipt = dict(item, state=original.SUBMITTED, task_id=task_id, result_sync=False, scientific_acceptance=False)
    save('receipt', receipt)
    # Publish only the absent original-format receipt needed by original collectors.
    with previous_path('receipt').open('x', encoding='utf-8') as stream:
        json.dump(receipt, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    save('collection_binding', dict(batch=BATCH, task_id=task_id,
        original_receipt=previous_path('receipt').relative_to(LOCAL).as_posix(),
        continuation_receipt=Path(str(BASE) + '.receipt.json').relative_to(LOCAL).as_posix(),
        original_collection_controller=original.CONTROLLER,
        old_intent_and_failure_preserved=True, scientific_acceptance=False))
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--submit', action='store_true')
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if args.submit:
            report = submit()
        else:
            requirements()
            report = dict(state='PREPARED_FIXED_K0218_P016_CONTINUATION_NOT_SUBMITTED', batch=BATCH, node=NODE,
                          required_actual_state_access=STATE_ACCESS, remote_requests=0, scheduler_calls=0)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if args.submit and not Path(str(BASE) + '.submit.disposition.json').exists():
        save('submit.disposition', report)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
