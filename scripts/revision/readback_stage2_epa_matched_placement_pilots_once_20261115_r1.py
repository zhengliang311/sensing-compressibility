"""One original exit and small completion summary per new EPA placement pilot."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_matched_placement_pilots_once_20261115_r1 as control

LOCAL, worker, protocol = control.LOCAL, control.worker, control.protocol
REVIEW = 'logs/' + worker.NAME + '_readback_independent_review.json'
DESTINATION = LOCAL / 'logs' / (worker.NAME + '_pilot_originals')
READER = 'scripts/revision/' + Path(__file__).name


def save(case, label, value):
    control.save(case + '.' + label, value)


def bind_task(case, receipt, row):
    task = receipt.get('task_id', '')
    if not re.fullmatch(r't\d+', task):
        raise RuntimeError('original pilot task identity is absent')
    item = control.descriptor(case, receipt.get('node'))
    if receipt != dict(item, state='DETERMINISTIC_SCORING_PILOT_SUBMITTED_NOT_ACCEPTED',
                       task_id=task, result_sync=False, scientific_acceptance=False):
        raise RuntimeError('original pilot receipt differs')
    expected = {key: item[key] for key in ('cmd', 'cwd', 'signature', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')}
    if row.get('id') != task or any(row.get(key) != value for key, value in expected.items()):
        raise RuntimeError('original pilot task/resources differ')
    terminal = row.get('status') in ('done', 'failed') or (
        row.get('status') == 'running' and row.get('terminal_transition_deferred') is True
        and type(row.get('exit_code')) is int and (row.get('backend_finished_at') or 0) > 0)
    if not terminal:
        return None
    if (row.get('node') != item['node'] or type(row.get('exit_code')) is not int
            or not isinstance(row.get('exit_status_token'), str) or not row['exit_status_token']
            or not str(row.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task + '_')
            or row.get('log_path') != '/tmp/sched_' + task + '.log'):
        raise RuntimeError('original pilot terminal node/token/paths are incomplete')
    return item


def wanted_summary(case, item, task):
    return dict(schema=worker.NAME, state=worker.STATE, case=case, shard='deterministic',
        scheduler_task_id=task, node=item['node'], uid=1004, gid=1008, output=item['output'],
        placement_task=worker.CASES[case]['placement_task'], order_names=list(worker.DETERMINISTIC),
        budgets=worker.CASES[case]['budgets'], ledger_rows=44, views=list(worker.VIEWS),
        primary_daily_task=worker.PRIMARY_DAILY_TASK, primary_metadata_unchanged=True,
        fitted_again=False, future_read=False, predictions_archived=False,
        inference_or_selection=False, scientific_acceptance=False)


def check_summary(value, wanted):
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError('original pilot summary identity/scope differs')
    counts = value.get('status_counts', {})
    if (set(counts) != {'computed', 'primary_reuse', 'exact_set_alias', 'unavailable'}
            or any(type(v) is not int or v < 0 for v in counts.values())
            or sum(counts.values()) != 44 or counts['primary_reuse'] != 11
            or counts['unavailable'] != (11 if wanted['case'] == 'L2__full_training' else 0)
            or counts['exact_set_alias'] < (2 if wanted['case'] == 'L2__full_training' else 3)
            or type(value.get('daily_columns')) is not int or value['daily_columns'] != 2*counts['computed']):
        raise RuntimeError('original pilot ledger-count or unavailable summary differs')
    ncol = value['daily_columns']
    artifacts = {name + '.npy': dict(shape=[365, ncol], dtype=dtype) for name, dtype in (
        ('model_sse', 'float64'), ('matched_reference_sse', 'float64'), ('valid_count', 'int64'))}
    artifacts['day_start_us.npy'] = dict(shape=[365], dtype='int64')
    if (value.get('artifacts') != artifacts
            or value.get('json_outputs') != ['ledger.json', 'columns.json', 'point_totals.json']):
        raise RuntimeError('original pilot declared retained statistic shapes differ')
    return counts


def collect(case):
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project root required')
    review = control.read(REVIEW)
    if (review.get('independent') != 'PASS' or review.get('reviewed_reader') != READER):
        raise RuntimeError('new original-only readback review absent')
    intent = Path(str(control.BASE) + '.' + case + '.readback_intent.json')
    destination = DESTINATION / case / 'deterministic'
    if intent.exists() or destination.exists():
        raise RuntimeError('original pilot readback already consumed; no replay or new destination')
    receipt = control.read(str(control.BASE.relative_to(LOCAL)) + '.' + case + '.receipt.json')
    task = receipt.get('task_id', '')
    if not re.fullmatch(r't\d+', task):
        raise RuntimeError('no confirmed original pilot receipt; stop before Session')
    row = control.records.exact_queue_records([task])[task]
    item = bind_task(case, receipt, row)
    if item is None:
        return dict(state='PILOT_NOT_TERMINAL_NO_SESSION', task_id=task, cached_status=row.get('status'))
    wanted = wanted_summary(case, item, task)
    save(case, 'readback_intent', dict(state='CONSUMED_BEFORE_ONE_PILOT_SMALL_ORIGINAL_REQUEST',
        task_id=task, node=item['node'], original_exit_path=row['exit_status_path'], expected=wanted,
        maximum_exit_bytes=4096, maximum_complete_bytes=32768, maximum_failure_log_bytes=4096,
        daily_or_prediction_arrays_read=False))
    with control.access.KeyObservationSession(protocol.keys()) as session:
        command = control.access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task,
            row['exit_status_path'], row['exit_status_token'], row['log_path'], item['output'],
            str(row['exit_code']), json.dumps(wanted), environment=control.ENV)
        result = session.node(item['node'], command, timeout=35)
        observed = control.retain(case + '.readback_result', result, session.selected_gateway)
    if (observed.get('task_id'), observed.get('node'), observed.get('original_exit_code'),
            observed.get('original_exit_token_matches')) != (task, item['node'], row['exit_code'], True):
        raise RuntimeError('pilot original exit identity differs')
    if row['exit_code']:
        save(case, 'failure', observed)
        raise RuntimeError('original pilot failed; bounded log retained; no further action this run')
    if (observed.get('state') != 'NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY'
            or observed.get('remote_path') != item['output'] + '/complete.json'):
        raise RuntimeError('pilot original summary location differs')
    body = base64.b64decode(observed['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != observed.get('bytes'):
        raise RuntimeError('pilot original small summary length differs')
    counts = check_summary(json.loads(body), wanted)
    destination.mkdir(parents=True, exist_ok=False)
    path = destination / 'complete.json'
    with path.open('xb') as stream:
        stream.write(body)
    if path.read_bytes() != body:
        raise RuntimeError('first pilot original copy differs')
    copied = dict(state='PILOT_SMALL_ORIGINAL_FIRST_COPIED_NOT_DAILY_STATISTICS_ACCEPTANCE',
        task_id=task, original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body),
        first_copy_bytes_compared=True, original_exit_code=0, original_exit_token_matches=True,
        summary_status_counts=counts, daily_arrays_or_ledger_bodies_read=False, scientific_acceptance=False)
    save(case, 'first_copy', copied)
    return copied


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=worker.CASES, required=True)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    code = 0
    try:
        report = collect(args.case) if args.execute else dict(state='NEW_PILOT_SMALL_ORIGINAL_SCOPE_PREPARED_NOT_EXECUTED', case=args.case)
    except Exception as error:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_REPLAY', error_type=type(error).__name__, error=str(error)); code = 2
    finally:
        for key in control.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__':
    raise SystemExit(main())
