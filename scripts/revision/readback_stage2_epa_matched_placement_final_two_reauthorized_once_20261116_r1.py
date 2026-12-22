"""One reauthorized session for the two missing EPA original summaries."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import readback_stage2_epa_matched_placement_random_final_wave_once_20261116_r1 as originals

control, first, protocol, LOCAL = originals.control, originals.first, originals.protocol, originals.LOCAL
NAME = 'stage2_epa_matched_placement_final_two_reauthorized_20261116_r1'
BASE = LOCAL / 'logs' / NAME
READER = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/' + NAME + '_independent_review.json'
AUTHORITY = 'logs/' + NAME + '_user_scope.json'
PRIOR_HOLD = 'logs/stage2_epa_matched_placement_random_final3_20261116_r1_readback_access_hold.json'
TARGETS = {'t30975': ('L1__full_training', 'random_77_87', 'node003'),
           't30976': ('L1__full_training', 'random_88_98', 'node006')}


def first_copy_path(task):
    if task not in TARGETS:
        raise ValueError('only the two missing originals are authorized')
    return originals.first_copy_path(task)


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def old_stem(task):
    case, group, _ = TARGETS[task]
    return str(control.BASE.relative_to(LOCAL)) + '.' + case + '.' + group


def request_intent(task, row, wanted):
    return dict(state='CONSUMED_BEFORE_ONE_RANDOM_SMALL_ORIGINAL_REQUEST', task_id=task,
        node=TARGETS[task][2], original_exit_path=row['exit_status_path'], expected=wanted,
        maximum_exit_bytes=4096, maximum_complete_bytes=32768, maximum_failure_log_bytes=4096,
        daily_or_prediction_arrays_read=False)


def prerequisites():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project root required')
    review, authority, hold = (control.read(path) for path in (REVIEW, AUTHORITY, PRIOR_HOLD))
    if (review.get('independent') != 'PASS_REAUTHORIZED_TWO_MISSING_ORIGINALS_ONLY'
            or review.get('reviewed_reader') != READER or review.get('task_ids') != list(TARGETS)):
        raise RuntimeError('exact two-original reader review required')
    if (authority.get('state') != 'USER_REAUTHORIZED_ONLY_THE_TWO_MISSING_ORIGINAL_READBACKS'
            or authority.get('task_ids') != list(TARGETS) or authority.get('prior_hold') != PRIOR_HOLD):
        raise RuntimeError('exact new human scope required')
    if (hold.get('state') != 'ONE_ORIGINAL_FIRST_COPIED_TWO_UNVERIFIED_ACCESS_HOLD_BEFORE_ANY_INFERENCE'
            or any(hold.get('t30975', {}).get(key) is not value for key, value in {
                'original_first_copy': False, 'original_readback_intent_consumed': True,
                'selected_session_or_remote_result': False, 'actual_original_command_issued': False}.items())
            or any(hold.get('t30976', {}).get(key) is not False for key in
                   ('original_first_copy', 'readback_intent_created'))):
        raise RuntimeError('prior hold does not establish two missing unrequested originals')
    if Path(str(BASE) + '.intent.json').exists():
        raise RuntimeError('new two-original opportunity already consumed')
    rows = control.records.exact_queue_records(list(TARGETS))
    prepared = []
    for task, (case, group, node) in TARGETS.items():
        stem = old_stem(task)
        destination = originals.DESTINATION / case / group
        forbidden = ['readback_result', 'failure', 'first_copy']
        if task == 't30976':
            forbidden.append('readback_intent')
        if destination.exists() or any((LOCAL / (stem + '.' + label + '.json')).exists() for label in forbidden):
            raise RuntimeError('old original result or destination already exists; no duplicate readback')
        receipt = control.read(stem + '.receipt.json')
        row = rows[task]
        item = originals.bind_task(task, receipt, row)
        if item is None:
            raise RuntimeError('both exact tasks must be terminal before this session')
        wanted = first.wanted_summary(item, task)
        if task == 't30975' and control.read(stem + '.readback_intent.json') != request_intent(task, row, wanted):
            raise RuntimeError('preserved unissued original intent differs')
        prepared.append((task, item, row, wanted, destination))
    return prepared


def capture(session, task, item, row, wanted, destination):
    case, group, node = TARGETS[task]
    save(task + '.request_intent', dict(request_intent(task, row, wanted),
        current_scope=NAME, selected_gateway=session.selected_gateway))
    command = control.access.transport.python_command(protocol.SMALL_SOURCE, node, task,
        row['exit_status_path'], row['exit_status_token'], row['log_path'], item['output'],
        str(row['exit_code']), json.dumps(wanted), environment=control.ENV)
    result = session.node(node, command, timeout=35)
    save(task + '.result', dict(selected_gateway=session.selected_gateway, returncode=result.returncode,
        stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
        raise RuntimeError('selected original request incomplete; no later request or replay')
    observed = json.loads(result.stdout)
    if (observed.get('task_id'), observed.get('node'), observed.get('original_exit_code'),
            observed.get('original_exit_token_matches')) != (task, node, row['exit_code'], True):
        raise RuntimeError('original exit identity differs')
    resources = first.resource_observations(row, observed)
    if row['exit_code']:
        if observed.get('state') != 'NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY':
            raise RuntimeError('original failure log result differs')
        save(task + '.failure', dict(observed, resource_observations=resources))
        raise RuntimeError('original task failed; stop after retained bounded failure log')
    if (observed.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY'
            or observed.get('remote_path') != item['output'] + '/complete.json'):
        raise RuntimeError('original summary path differs')
    body = base64.b64decode(observed['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != observed.get('bytes'):
        raise RuntimeError('original summary length differs')
    counts = first.check_summary(json.loads(body), wanted)
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first original copy differs')
    copied = dict(state='RANDOM_SMALL_ORIGINAL_FIRST_COPIED_NOT_DAILY_STATISTICS_ACCEPTANCE',
        task_id=task, case=case, shard=group, node=node, original=path.relative_to(LOCAL).as_posix(),
        original_bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0,
        original_exit_token_matches=True, summary_status_counts=counts, resource_observations=resources,
        daily_arrays_or_ledger_bodies_read=False, daily_axis_counts_alias_owners_verified=False,
        scientific_acceptance=False, current_scope=NAME,
        retained_result='logs/' + NAME + '.' + task + '.result.json')
    save(task + '.first_copy', copied)
    # Populate the original, still-unused catalog path required by the final-three verifier.
    control.save(case, group, 'first_copy', copied)
    return copied


def collect():
    prepared = prerequisites()
    save('intent', dict(state='CONSUMED_NEW_TWO_ORIGINAL_READBACK_SCOPE_BEFORE_SESSION',
        task_ids=list(TARGETS), authority=AUTHORITY, prior_hold=PRIOR_HOLD,
        old_t30975_intent_preserved=True, one_session=True, scientific_acceptance=False))
    selected = None
    current = None
    copied = []
    try:
        with control.access.KeyObservationSession(protocol.keys()) as session:
            selected = session.selected_gateway
            save('session_established', dict(state='APPROVED_PINNED_SESSION_ESTABLISHED_BEFORE_FIRST_READ',
                selected_gateway=selected, task_ids=list(TARGETS), remote_command_issued=False))
            for task, item, row, wanted, destination in prepared:
                current = task
                copied.append(capture(session, task, item, row, wanted, destination))
        report = dict(state='TWO_MISSING_SMALL_ORIGINALS_FIRST_COPIED_NOT_SERVER_VERIFICATION',
            task_ids=list(TARGETS), selected_gateway=selected, originals=copied, scientific_acceptance=False)
        save('complete', report)
        return report
    except Exception as error:
        save('stopped', dict(state='STOPPED_NO_LATER_REMOTE_OR_REPLAY', error_type=type(error).__name__,
            selected_gateway=selected, current_task=current, completed_tasks=[v['task_id'] for v in copied],
            session_established=selected is not None, scientific_acceptance=False))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = collect() if args.execute else dict(state='TWO_ORIGINAL_SCOPE_PREPARED_ONLY', task_ids=list(TARGETS))
        code = 0
    except Exception as error:
        report = dict(state='HOLD_STOP_RUN_NO_LATER_REMOTE_OR_REPLAY', error_type=type(error).__name__, error=str(error))
        code = 2
    finally:
        for key in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
