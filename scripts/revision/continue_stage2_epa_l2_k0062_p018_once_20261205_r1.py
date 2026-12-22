"""One authorized continuation after gateway establishment failed before submission."""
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
BATCH, NODE = 'k0062_p018', 'node003'
NAME = 'stage2_epa_l2_k0062_p018_continuation_20261205_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
PREVIOUS_BASE = Path(str(original.BASE) + '.' + BATCH)
CONTROLLER = 'scripts/revision/' + Path(__file__).name
AUTHORITY = 'logs/' + NAME + '_authority.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
FAILURE = 'logs/stage2_epa_l2_remaining_wave7_tail79_execution_20261205_r1.json'
FAILURE_REVIEW = 'logs/stage2_epa_l2_remaining_wave7_tail79_actual_independent_qualification_20261205_r1.json'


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
    wanted = dict(state='HUMAN_AUTHORIZED_SINGLE_K0062_P018_AFTER_GATEWAY_ESTABLISHMENT_FAILURE',
                  batch=BATCH, node=NODE, prior_consumed_identity_remains_consumed=True,
                  original_state_access_required=True, actual_deferred_to_next_execution_opportunity=True,
                  actual_execution_context='approved access to original Scheduleurm state directory',
                  future_read=False)
    if (any(type(authority.get(k)) is not type(v) or authority[k] != v for k, v in wanted.items())
            or (review.get('independent'), review.get('reviewed_controller')) != ('PASS', CONTROLLER)):
        raise RuntimeError('new fixed continuation authority and independent source review required')
    first, stopped = failure.get('failed_item', {}), independent.get('stopped_item', {})
    expected = dict(batch=BATCH, node=NODE, budget=62, owners=32)
    absent = ('visibility', 'fresh_admission', 'submission_result', 'receipt')
    if (failure.get('state') != 'PASS_MAIN_24_TAIL_SUBMISSIONS_WITH_FIRST_GATEWAY_FAILURE_AND_54_UNTOUCHED'
            or failure.get('main') != 'PASS' or independent.get('independent') != 'PASS'
            or any(first.get(k) != v or stopped.get(k) != v for k, v in expected.items())
            or any(first.get('artifact_presence', {}).get(k) is not False for k in absent)
            or any(stopped.get(k) is not False for k in
                   ('selected_node_command_reached', 'scheduleurm_submit_reached', 'task_created_by_this_attempt'))):
        raise RuntimeError('retained original pre-submission gateway failure qualification differs')
    item = original.descriptor(BATCH, NODE, plan)
    old = read_record(previous_path('submission_intent').relative_to(LOCAL))
    disposition = read_record(previous_path('submit.disposition').relative_to(LOCAL))
    expected_hold = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type='JumpChainUnavailable',
        error='authorized jump connections unavailable (GPU2:gateway_connection:SSHException; GPU1:gateway_connection:SSHException; 311linux:gateway_connection:SSHException)')
    if (old.get('state') != 'CONSUMED_BEFORE_SOLE_L2_OWNER_BLOCK_NODE_ADMISSION'
            or any(old.get(k) != v for k, v in item.items())
            or disposition != expected_hold or first.get('error') != expected_hold
            or stopped.get('disposition') != expected_hold):
        raise RuntimeError('retained original intent or gateway-establishment failure records differ')
    if any(previous_path(label).exists() for label in absent):
        raise RuntimeError('original target acquired a request/CLI/receipt record; reconcile without replay')
    return plan, item


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI or replay')
    return json.loads(reply.stdout)


def submit():
    plan, item = requirements()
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
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_SINGLE_K0062_P018_ADMISSION',
        previous_intent=previous_path('submission_intent').relative_to(LOCAL).as_posix(),
        authority=AUTHORITY, execution_context='approved original Scheduleurm state access', queue_before=before))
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
            report = dict(state='PREPARED_FIXED_K0062_P018_CONTINUATION_NOT_SUBMITTED', batch=BATCH, node=NODE,
                          actual_execution='next opportunity in approved original state-access context',
                          remote_requests=0, scheduler_calls=0)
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
