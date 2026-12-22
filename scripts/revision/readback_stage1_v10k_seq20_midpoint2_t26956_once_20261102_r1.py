"""One original small scalar result for the fixed completed midpoint task t26956."""
import argparse
import base64
import json
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq20_midpoint2_once_20261102_r1 as control
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as PURE_SMALL_SOURCE

TASK_ID, NODE = 't26956', 'node002'
EXIT_PATH = '/tmp/scheduleurm_exit_t26956_3da684999f64d962c7e333d1.status'
EXIT_TOKEN = '1793588401693423300:14252:14256'
LOG_PATH = '/tmp/sched_t26956.log'
BASE = control.LOCAL / 'logs/stage1_v10k_seq20_midpoint2_t26956_readback_20261102_r1'
DESTINATION = control.LOCAL / 'logs/stage1_v10k_seq20_midpoint2_t26956_originals_20261102_r1'
SUMMARY_BOUND, RESULT_BOUND = 16384, 65536
WAIT = 'T26956_NOT_CACHED_TERMINAL_NO_SESSION'
SOURCE = (PURE_SMALL_SOURCE.replace('NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY', 'MIDPOINT2_ORIGINAL_FAILURE_LOG_ONLY')
    .replace('NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY', 'MIDPOINT2_SMALL_COMPLETE_CAPTURED_ONLY')
    .replace('cache_or_neutral_array_bodies_read', 'array_bodies_read').replace('32769', '16385').replace('32768', '16384'))


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def bind_task(prepared, receipt, row, config):
    item = control.task([NODE])
    if (prepared.get('state') != 'NEW_SEQ20_MIDPOINT2_PREPARED_NOT_SUBMITTED' or prepared.get('target_node') != NODE
            or prepared.get('source_binding') != config or prepared.get('task') != item
            or receipt != dict(item, state='NEW_SEQ20_MIDPOINT2_SUBMITTED_NOT_ACCEPTED', task_id=TASK_ID, scientific_acceptance=False)):
        raise RuntimeError('original exact midpoint2 preparation and sole task receipt required')
    wanted = dict(id=TASK_ID, signature=control.SIGNATURE, cmd=item['command'], cwd=control.ROOT,
        cpu_cores=1, ram_mb=1024, allowed_nodes=[NODE], max_auto_retry=0)
    if any(row.get(key) != value for key, value in wanted.items()): raise RuntimeError('fixed midpoint2 cached task/command/resources differ')
    if row.get('status') not in ('done', 'failed'): return None
    if (row.get('status') != 'done' or type(row.get('exit_code')) is not int or row['exit_code'] != 0
            or row.get('node') != NODE or row.get('exit_status_path') != EXIT_PATH or row.get('exit_status_token') != EXIT_TOKEN
            or row.get('log_path') != LOG_PATH): raise RuntimeError('fixed actual midpoint2 terminal identity differs')
    return item


def expected_complete(config):
    worker = control.worker
    return dict(schema=control.NAME, state='NEW_SEQ20_MIDPOINT2_SCALAR_COMPARISON_FINISHED', sequence=20,
        split=worker.SPLIT, scheduler_task_id=TASK_ID, node=NODE, uid=1004, gid=1008,
        accepted_lower_task=worker.LOWER['task_id'], accepted_lower_run_id=worker.LOWER['run_id'],
        failed_parent_task=worker.PARENT['task_id'], failed_parent_run_id=worker.PARENT['run_id'],
        original_sources=config['original_sources'], runtime=dict(python='3.10.14', numpy='2.1.3'),
        original_scalar_files=config['files'], scalar_fields_read=['eigenvalues', 'modal_energy'],
        relative_residual_source='original_summary_maximum_not_recomputed', arrays_returned_to_local=False,
        residual_validator_eigensolver_or_accepted_leaf_revalidation=False, new_hashes_computed=False,
        other_accepted_or_failed_arrays_read=False, scientific_acceptance=False,
        exit_zero_means_comparison_executed_not_scientific_agreement=True)


def decode_complete(observed, item, wanted):
    fields = observed.get('original_exit', '').strip().split('\t')
    if (len(fields) != 3 or fields[2] != EXIT_TOKEN or int(fields[0]) != 0 or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0
            or (observed.get('state'), observed.get('task_id'), observed.get('node'), observed.get('uid'), observed.get('gid'),
                observed.get('original_exit_code'), observed.get('original_exit_token_matches'), observed.get('array_bodies_read'))
                != ('MIDPOINT2_SMALL_COMPLETE_CAPTURED_ONLY', TASK_ID, NODE, 1004, 1008, 0, True, False)
            or observed.get('remote_path') != item['output'] + '/complete.json'):
        raise RuntimeError('fixed midpoint2 original raw exit/token/path/scope differs')
    body = base64.b64decode(observed['data_base64'], validate=True)
    if len(body) != observed.get('bytes') or not 0 < len(body) <= SUMMARY_BOUND: raise RuntimeError('fixed midpoint2 small original bytes differ')
    value = json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise RuntimeError('fixed midpoint2 embedded identity/source/math scope differs')
    comparison, resources = value.get('comparison'), value.get('start_resources', {})
    if (not isinstance(comparison, dict) or type(value.get('comparison_passed')) is not bool
            or type(comparison.get('comparison_passed')) is not bool or value['comparison_passed'] != comparison['comparison_passed']
            or (resources.get('cpu'), resources.get('virtual_limit_bytes')) != (1, 1073741824)):
        raise RuntimeError('new midpoint2 report outcome/resources missing')
    return body, value


def execute():
    if Path.cwd().resolve() != control.LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE) + '.intent.json').exists():
        raise RuntimeError('canonical cwd and unused fixed t26956 original collector required')
    prepared = control.read_record(Path(str(control.BASE) + '.prepared.json').relative_to(control.LOCAL))
    receipt = control.read_record(Path(str(control.BASE) + '.submission_receipt.json').relative_to(control.LOCAL))
    config = control.read_record(control.CONFIG.relative_to(control.LOCAL)); control.worker.validate_binding(config, control.contract)
    item = bind_task(prepared, receipt, control.records.exact_queue_records([TASK_ID])[TASK_ID], config)
    if item is None: return dict(state=WAIT, task_id=TASK_ID, remote_requests=0, scientific_acceptance=False)
    wanted = expected_complete(config)
    save('intent', dict(state='CONSUMED_BEFORE_ONE_FIXED_T26956_SMALL_ORIGINAL_REQUEST', task_id=TASK_ID, node=NODE,
        original_exit_path=EXIT_PATH, original_exit_token=EXIT_TOKEN, output=item['output'], expected=wanted,
        maximum_original_exit_bytes=4096, maximum_complete_bytes=SUMMARY_BOUND, maximum_failure_log_bytes=4096,
        arrays_read=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with control.access.KeyObservationSession(keys) as session:
        command = control.access.transport.python_command(SOURCE, NODE, TASK_ID, EXIT_PATH, EXIT_TOKEN, LOG_PATH,
            item['output'], '0', json.dumps(wanted, sort_keys=True), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        reply = session.node(NODE, command, timeout=35)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > RESULT_BOUND:
            raise RuntimeError('fixed midpoint2 selected request incomplete; no later request/replay')
        body, value = decode_complete(json.loads(reply.stdout), item, wanted)
    DESTINATION.mkdir(); path = DESTINATION / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first midpoint2 original copy differs; no replay')
    return dict(state='T26956_ORIGINAL_FIRST_COPIED_PENDING_MAIN_AND_INDEPENDENT_INTERPRETATION', task_id=TASK_ID, node=NODE,
        original=str(path.relative_to(control.LOCAL)).replace('\\', '/'), original_files=1, original_bytes=len(body),
        original_exit_code=0, original_exit_token_matches=True, first_copy_bytes_compared=True,
        comparison_reported_passed=value['comparison_passed'], arrays_read=False, scientific_acceptance=False,
        upper_ready_or_submitted=False, parent_full_stage1_or_energy_promoted=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--execute', action='store_true'); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='FIXED_T26956_COLLECTOR_PREPARED_ONLY', task_id=TASK_ID, remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_T26956_ORIGINAL_NO_LATER_REMOTE_OR_REPLAY', task_id=TASK_ID,
            error_type=type(exc).__name__, error=str(exc), scientific_acceptance=False)
    finally:
        for name in control.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != WAIT: save('disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
