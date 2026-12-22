"""Sole new t28708 bounded saved-runtime/early-terminal observation."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq8_lower1_verifiedfirst_once_20261104_r1 as dispatch
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as pure

NAME = 'stage1_v10k_seq8_t28708_first_runtime_20261104_r1'
LOCAL, BASE = dispatch.LOCAL, dispatch.LOCAL / ('logs/' + NAME)
SOURCE = pure.SOURCE  # Unchanged parameterized small reader only, never its old observer.
TASK, NODE = 't28708', 'node002'
RUN = 'seq8_lower1_newdirection_09875000_09937500_r3_scheduleurm_20261104T074346Z'
WORKER_BYTES, REMOTE_MANIFEST_BYTES = 8600, 6317
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
OBSERVER = 'scripts/revision/observe_stage1_v10k_seq8_t28708_first_runtime_once_20261104_r1.py'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def candidate(receipt, task):
    c = dispatch.context(); target = dispatch.worker.TARGET
    expected = dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', target_key=dispatch.worker.KEY,
        task_id=TASK, run_id=RUN, prefix=target['prefix'], interval=target['interval'], signature=c['signature'],
        allowed_nodes=[NODE], cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False,
        scientific_acceptance=False, expected_count=None, startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name=dispatch.WORKER, bytes=WORKER_BYTES), dict(name='configs/target.json', bytes=REMOTE_MANIFEST_BYTES)])
    if any(receipt.get(key) != value for key, value in expected.items()) or receipt.get('command') != dispatch.phase_command(c, RUN):
        raise RuntimeError('confirmed sole t28708 receipt/command differs')
    wanted = dict(id=TASK, signature=c['signature'], cmd=receipt['command'], cwd=dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[NODE], max_auto_retry=0)
    if any(task.get(key) != value for key, value in wanted.items()): raise RuntimeError('sole t28708 cached identity/resources differ')
    if task.get('status') not in ('running', 'done', 'failed'): return 'NOT_STARTED_NO_SESSION'
    if (task.get('node') != NODE or any(not isinstance(task.get(key), str) or not task[key]
            for key in ('exit_status_path', 'exit_status_token', 'log_path'))
            or not task['exit_status_path'].startswith('/tmp/scheduleurm_exit_' + TASK + '_')
            or task['log_path'] != '/tmp/sched_' + TASK + '.log'):
        raise RuntimeError('sole t28708 actual node/original exit/token/log missing')
    return 'STARTED_CANDIDATE'


def expected_metadata(manifest):
    dispatch.worker.validate_definition(manifest)
    c = dispatch.context(); target = dispatch.worker.TARGET
    if manifest.get('run_id') != RUN: raise RuntimeError('sole installed seq8 run differs')
    binding = manifest['scientific_binding']
    # This seq7 predecessor is an original release record, not a scalar task ID.
    # Do not invent a task_id to satisfy the consumed core's metadata assumption.
    return dict(scheduler_task_id=TASK, run_id=RUN, node=NODE, sequence=8, child_index=1,
        prefix=target['prefix'], interval=target['interval'], parent_prefix=target['parent_prefix'],
        dependency_role=target['execution_role'], execution_protocol=manifest['execution_protocol'],
        scientific_binding=binding, dependency_binding=binding, bisection=binding['bisection'], failed_parent=binding['failed_parent'],
        real_boundary=binding['real_cut'], manifest=c['manifest'], heartbeat_seconds=300, watchdog_seconds=82800,
        tol=1e-9, residual_gate=1e-7, virtual_address_limit_bytes=68719476736,
        resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1', parallel_interval_limit=6,
        startup_order=dispatch.STARTUP_ORDER)


def qualify(value):
    target = dispatch.worker.TARGET
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=target['prefix'], interval=target['interval'],
        sequence=8, child_index=1, uid=1004, gid=1008, phase='first_runtime', capture_complete=True,
        source_audit=False, arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != wanted for key, wanted in expected.items()): raise RuntimeError('sole t28708 exact identity/completeness differs')
    if value.get('worker_exit') is not None or value.get('original_scheduler_exit') is not None:
        return dict(state='NEW_TERMINAL_CANDIDATE_REQUIRES_FOCUSED_DISPOSITION_NOT_RUNTIME_ACCEPTANCE',
            worker_receipt_observed=value.get('receipt') is not None, latest_heartbeat_observed=value.get('latest_heartbeat') is not None,
            initial_saved_CPU_lock_AS_affinity_chain_accepted=False, scientific_acceptance=False)
    return pure.saved.saved_runtime_summary(value)


def observe():
    review = dispatch.read_record(REVIEW)
    if review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER:
        raise RuntimeError('actual new exact observer independent source review required before Session')
    c = dispatch.context(); receipt = dispatch.load(c, 'receipt'); task = dispatch.records.exact_queue_records([TASK])[TASK]
    if candidate(receipt, task) != 'STARTED_CANDIDATE':
        return dict(state='T28708_NOT_STARTED_NO_SESSION', task_id=TASK, cached_status=task.get('status'), remote_requests=0, scientific_acceptance=False)
    wanted = expected_metadata(dispatch.load(c, 'manifest'))
    save('intent', dict(state='CONSUMED_BEFORE_SOLE_T28708_FIRST_BOUNDED_REQUEST', task_id=TASK, node=NODE, run_id=RUN,
        scope='EXACT_WORKER_RECEIPT_EXIT_LATEST_HEARTBEAT_COUNT_FOUR_2048B_TAILS_ORIGINAL_EXIT_TOKEN',
        permits_absent_receipt_and_heartbeat=True, saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, NODE, task['exit_status_path'], task['exit_status_token'],
            task['log_path'], json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        reply = session.node(NODE, command, timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError('sole t28708 selected request incomplete; no later request/reconnect/replay')
        value = json.loads(reply.stdout); value['saved_runtime_qualification'] = qualify(value)
        save('capture', value)
    return dict(state='T28708_FIRST_BOUNDED_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE', task_id=TASK,
        capture_complete=True, capture=value, remote_requests=1, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--observe', action='store_true'); args = parser.parse_args(argv)
    if not args.observe: print(json.dumps(dict(state='T28708_FIRST_BOUNDED_SCOPE_PREPARED_ONLY', task_id=TASK, remote_requests=0))); return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        report = observe()
        if report['state'] == 'T28708_NOT_STARTED_NO_SESSION': print(json.dumps(report, sort_keys=True)); return 0
        code = 0
    except Exception as error:
        report = dict(state='HOLD_T28708_FIRST_BOUNDED_NO_LATER_REQUEST_OR_REPLAY', error_type=type(error).__name__, error=str(error), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
