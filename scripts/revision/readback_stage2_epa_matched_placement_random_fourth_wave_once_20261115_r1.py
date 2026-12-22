"""One small original per exact four submitted fourth-wave EPA random tasks."""
import argparse
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_matched_placement_random_remaining_once_20261115_r1 as control
import readback_stage2_epa_matched_placement_random_first_wave_once_20261115_r1 as first

LOCAL, worker, protocol = control.LOCAL, control.worker, control.protocol
READER = 'scripts/revision/' + Path(__file__).name
REVIEW = 'logs/stage2_epa_matched_placement_random_fourth_wave_20261115_r1_readback_independent_review.json'
DESTINATION = LOCAL / 'logs' / (worker.NAME + '_random_fourth_wave_originals')
TARGETS = {
    't30970': ('L2__full_training', 'random_66_76', 'node004'),
    't30971': ('L1__full_training', 'random_55_65', 'node003'),
    't30972': ('L2__full_training', 'random_77_87', 'node002'),
    't30973': ('L1__full_training', 'random_66_76', 'node001'),
}


def first_copy_path(task):
    case, group, _ = TARGETS[task]
    return Path(str(control.BASE) + '.' + case + '.' + group + '.first_copy.json')


def save(task, label, value):
    case, group, _ = TARGETS[task]
    control.save(case, group, label, value)


def bind_task(task, receipt, row):
    case, group, node = TARGETS[task]
    item = control.descriptor(case, group, node)
    if receipt != dict(item, state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED', task_id=task,
                       result_sync=False, source_reinstalled=False, scientific_acceptance=False):
        raise RuntimeError('exact fourth-wave original receipt differs')
    expected = dict(id=task, **{key: item[key] for key in
        ('cmd', 'cwd', 'signature', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')})
    if any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError('original fourth-wave task/resource identity differs')
    terminal = row.get('status') in ('done', 'failed') or (
        row.get('status') == 'running' and row.get('terminal_transition_deferred') is True
        and type(row.get('exit_code')) is int and (row.get('backend_finished_at') or 0) > 0)
    if not terminal:
        return None
    if (row.get('node') != node or type(row.get('exit_code')) is not int
            or not isinstance(row.get('exit_status_token'), str) or not row['exit_status_token']
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task + '_')
            or row.get('log_path') != '/tmp/sched_' + task + '.log'):
        raise RuntimeError('original fourth-wave terminal node/token/paths are incomplete')
    return item


def collect(task):
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project root required')
    review = control.read(REVIEW)
    if (review.get('independent') != 'PASS_FOUR_FOURTH_WAVE_SMALL_ORIGINALS_ONLY'
            or review.get('reviewed_reader') != READER or review.get('task_ids') != list(TARGETS)):
        raise RuntimeError('exact four fourth-wave original-only review absent')
    case, group, node = TARGETS[task]
    stem = str(control.BASE.relative_to(LOCAL)) + '.' + case + '.' + group
    destination = DESTINATION / case / group
    if (LOCAL / (stem + '.readback_intent.json')).exists() or destination.exists():
        raise RuntimeError('original fourth-wave readback already consumed; no replay or new destination')
    receipt = control.read(stem + '.receipt.json')
    row = control.records.exact_queue_records([task])[task]
    item = bind_task(task, receipt, row)
    if item is None:
        return dict(state='RANDOM_TASK_NOT_TERMINAL_NO_SESSION', task_id=task, cached_status=row.get('status'))
    wanted = first.wanted_summary(item, task)
    save(task, 'readback_intent', dict(state='CONSUMED_BEFORE_ONE_RANDOM_SMALL_ORIGINAL_REQUEST',
        task_id=task, node=node, original_exit_path=row['exit_status_path'], expected=wanted,
        maximum_exit_bytes=4096, maximum_complete_bytes=32768, maximum_failure_log_bytes=4096,
        daily_or_prediction_arrays_read=False))
    with control.access.KeyObservationSession(protocol.keys()) as session:
        command = control.access.transport.python_command(protocol.SMALL_SOURCE, node, task,
            row['exit_status_path'], row['exit_status_token'], row['log_path'], item['output'],
            str(row['exit_code']), json.dumps(wanted), environment=control.ENV)
        result = session.node(node, command, timeout=35)
        save(task, 'readback_result', dict(selected_gateway=session.selected_gateway,
            returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
            raise RuntimeError('selected fourth-wave request incomplete; stop without replay')
        observed = json.loads(result.stdout)
    if (observed.get('task_id'), observed.get('node'), observed.get('original_exit_code'),
            observed.get('original_exit_token_matches')) != (task, node, row['exit_code'], True):
        raise RuntimeError('original fourth-wave exit identity differs')
    resources = first.resource_observations(row, observed)
    if row['exit_code']:
        if observed.get('state') != 'NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY':
            raise RuntimeError('original fourth-wave failure log result differs')
        save(task, 'failure', dict(observed, resource_observations=resources))
        raise RuntimeError('original fourth-wave task failed; bounded log retained; stop this run')
    if (observed.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY'
            or observed.get('remote_path') != item['output'] + '/complete.json'):
        raise RuntimeError('original fourth-wave summary path differs')
    body = base64.b64decode(observed['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != observed.get('bytes'):
        raise RuntimeError('original fourth-wave small summary length differs')
    counts = first.check_summary(json.loads(body), wanted)
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first original fourth-wave copy differs')
    copied = dict(state='RANDOM_SMALL_ORIGINAL_FIRST_COPIED_NOT_DAILY_STATISTICS_ACCEPTANCE',
        task_id=task, case=case, shard=group, node=node, original=path.relative_to(LOCAL).as_posix(),
        original_bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0,
        original_exit_token_matches=True, summary_status_counts=counts, resource_observations=resources,
        daily_arrays_or_ledger_bodies_read=False, daily_axis_counts_alias_owners_verified=False,
        scientific_acceptance=False)
    save(task, 'first_copy', copied)
    return copied


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task', choices=TARGETS, required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    try:
        report = collect(args.task) if args.execute else dict(state='FOUR_FOURTH_WAVE_ORIGINAL_SCOPE_PREPARED_ONLY', task_id=args.task)
        code = 0
    except Exception as error:
        report = dict(state='HOLD_STOP_RUN_NO_LATER_REMOTE_OR_REPLAY', error_type=type(error).__name__, error=str(error)); code = 2
    finally:
        for key in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False)); return code


if __name__ == '__main__':
    raise SystemExit(main())
