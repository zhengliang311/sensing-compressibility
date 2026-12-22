"""One authorized read-only continuation after t44360 gateway establishment failed."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_stage2_epa_l2_fault_remaining_stored_once_20261127_r1 as previous

LOCAL, original, access = previous.LOCAL, previous.original, previous.access
BATCH, TASK, NODE = 'k0094_p011', 't44360', 'node001'
NAME = 'stage2_epa_l2_t44360_stored_continuation_20261205_r1'
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
SCRIPT = 'scripts/revision/' + Path(__file__).name
AUTHORITY = 'logs/' + NAME + '_authority.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
HOLD = 'logs/stage2_epa_l2_wave6_partial_acceptance_and_access_hold_20261205_r1.json'


def previous_path(label):
    return Path(f'{previous.BASE}.{BATCH}.{label}.json')


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def requirements():
    authority, review, old_review, hold = (original.read(p) for p in
                                          (AUTHORITY, REVIEW, previous.REVIEW, HOLD))
    wanted = dict(state='HUMAN_AUTHORIZED_T44360_SINGLE_STORED_CONTINUATION_NEXT_OPPORTUNITY',
                  task_id=TASK, batch=BATCH, node=NODE, prepare_this_turn_only=True,
                  previous_stored_identity_remains_consumed=True,
                  original_small_copy_reused_not_recollected=True,
                  original_stored_command_unchanged=True, future_read=False)
    if (any(type(authority.get(k)) is not type(v) or authority[k] != v for k, v in wanted.items())
            or (review.get('independent'), review.get('reviewed_consumer')) != ('PASS', SCRIPT)
            or (old_review.get('independent'), old_review.get('reviewed_consumer')) != ('PASS', previous.SCRIPT)):
        raise RuntimeError('new fixed continuation authority and both scope reviews required')
    stopped = hold.get('item15', {})
    if (hold.get('state') != 'WAVE6_FIRST14_ACCEPTED_ITEM15_STORED_ESTABLISHMENT_HOLD_NO_NEW_DISPATCH'
            or any(stopped.get(k) != v for k, v in dict(task_id=TASK, batch=BATCH, node=NODE,
                original_exit_code=0, original_exit_token_matches=True, first_copy_completed=True,
                stored_intent_present=True, stored_result_present=False, stored_verified_present=False,
                selected_node_stored_request_reached=False).items())
            or hold.get('failure', {}).get('phase') != 'gateway_connection_before_selected_session_and_node_request'
            or hold.get('failure', {}).get('original_outer_exit') != 2):
        raise RuntimeError('retained original pre-node-request hold differs')
    old_intent = original.read(previous_path('intent').relative_to(LOCAL))
    if any(old_intent.get(k) != v for k, v in dict(
            state='CONSUMED_BEFORE_ONE_ORIGINAL_BATCH_STORED_REQUEST', batch=BATCH,
            task_id=TASK, node=NODE, remote_writes=False).items()):
        raise RuntimeError('original consumed stored intent differs')
    if any(previous_path(label).exists() for label in ('result', 'verified')):
        raise RuntimeError('original stored evidence appeared; no continuation')
    spec = previous.bindings(BATCH)
    expected = spec['expected']
    if (spec['batch'], spec['node'], expected['scheduler_task_id'], expected['original_budget'],
            expected['computed_owner_coordinates'], expected['daily_columns']) != (BATCH, NODE, TASK, 94, 32, 64):
        raise RuntimeError('settled original summary/receipt scope differs')
    return spec, previous.command_for(spec)


def execute(spec, command):
    if Path(f'{BASE}.intent.json').exists():
        raise RuntimeError('new single stored continuation already consumed')
    save('intent', dict(state='CONSUMED_BEFORE_NEW_SINGLE_T44360_STORED_REQUEST', batch=BATCH,
         task_id=TASK, node=NODE, previous_intent=previous_path('intent').relative_to(LOCAL).as_posix(),
         authority=AUTHORITY, command_bytes=len(command.encode()), remote_writes=False))
    try:
        with access.KeyObservationSession(previous.protocol.keys()) as session:
            reply = session.node(NODE, command, timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                                stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 32768:
            raise RuntimeError('selected request failed/incomplete; no later request or replay')
        report = json.loads(reply.stdout)
        if (report.get('state'), report.get('batch'), report.get('task_id'), report.get('node'),
                report.get('uid'), report.get('gid'), report.get('checked_direct_owners'),
                report.get('checked_daily_columns')) != (
                'PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY', BATCH, TASK, NODE, 1004, 1008, 32, 64):
            raise RuntimeError('new stored result identity differs')
        save('verified', report)
        return report
    except Exception as exc:
        save('failure', dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', batch=BATCH,
             task_id=TASK, node=NODE, error_type=type(exc).__name__, error=str(exc)))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        spec, command = requirements()
        report = execute(spec, command) if args.execute else dict(
            state='PREPARED_NEW_SINGLE_STORED_CONTINUATION_NOT_EXECUTED', batch=BATCH,
            task_id=TASK, node=NODE, command_bytes=len(command.encode()), remote_requests=0)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
