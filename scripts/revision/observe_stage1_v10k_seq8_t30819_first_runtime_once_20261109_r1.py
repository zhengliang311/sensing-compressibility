"""Sole new t30819 bounded saved-runtime/early-terminal observation."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq8_inner_true_residual_leaf_once_20261109_r1 as dispatch
import observe_stage1_three_new_v10k_first_runtime_once_20261028_r1 as pure

NAME = 'stage1_v10k_seq8_t30819_first_runtime_20261109_r1'
LOCAL, BASE = dispatch.LOCAL, dispatch.LOCAL / ('logs/' + NAME)
LOG_SOURCE = r'''def stdout_head(path):
    try:
        with path.open('rb') as stream:
            body=stream.read(8192);stream.seek(0,2);size=stream.tell()
    except FileNotFoundError:return dict(present=False,bytes=None,head='')
    return dict(present=True,bytes=size,head=body.decode('utf-8','replace'))


def logged_runtime_evidence(report):
    text=report['tails']['solver.stdout.log'].get('head','')
    binding=None
    for line in text.splitlines():
        try:value=json.loads(line)
        except json.JSONDecodeError:continue
        if isinstance(value,dict) and value.get('event')=='scientific_runtime_binding':binding=value
    marker='SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1 outer=1 inner=1'
    mapped=bool(binding and binding.get('new_slepc_mapped')==
        '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src/test/lib/libslepc.so.3.14.2'
        and binding.get('original_petsc_mapped')=='/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0'
        and binding.get('mapped_before_scientific_cache_and_matrix') is True)
    observed=marker in [line.strip() for line in text.splitlines()]
    return dict(actual_scientific_runtime_binding=binding,new_library_mapping_observed=mapped,
        actual_inner_marker_observed=observed,missing_marker_is_not_failure=True,
        sufficient_for_library_and_inner_runtime_only=mapped and observed,scientific_acceptance=False)
'''
# Only the existing saved metadata reader plus the original scientific log head.
SOURCE = pure.SOURCE.replace("report=dict(state=", LOG_SOURCE + "\nreport=dict(state=", 1)
SOURCE = SOURCE.replace("    report.update(capture_complete=True,observed_at_epoch=time.time())",
    "    report['logged_runtime_evidence']=logged_runtime_evidence(report)\n    report.update(capture_complete=True,observed_at_epoch=time.time())")
SOURCE = SOURCE.replace("    report['tails']={name:tail(path) for name,path in (\n        ('solver.stdout.log',run/'solver.stdout.log'),('solver.stderr.log',run/'solver.stderr.log'),\n        ('scheduler.log',pathlib.Path(log_path)),('solver.time.txt',run/'staging'/(prefix+'.time.txt')))}",
    "    report['tails']={'solver.stdout.log':stdout_head(run/'solver.stdout.log'),'solver.stderr.log':tail(run/'solver.stderr.log')}\n    if report['receipt'] is None:report['tails']['scheduler.log']=tail(pathlib.Path(log_path))")
SOURCE = SOURCE.replace("    report['receipt']=metadata('receipt.json')",
    "    if (task,node,run_id,prefix)!=('t30819','node002','seq8_inner_true_residual_09875000_09906250_r4_scheduleurm_20261109T033917Z','all4_w10_09875000_09906250_recert_r4'):raise RuntimeError('fixed new t30819 observation differs')\n    report['receipt']=metadata('receipt.json')")
TASK, NODE = 't30819', 'node002'
RUN = 'seq8_inner_true_residual_09875000_09906250_r4_scheduleurm_20261109T033917Z'
WORKER_BYTES, SOLVER_BYTES, REMOTE_MANIFEST_BYTES = 22685, 11072, 8382
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
OBSERVER = 'scripts/revision/observe_stage1_v10k_seq8_t30819_first_runtime_once_20261109_r1.py'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def candidate(receipt, task):
    c = dispatch.context(); target = dispatch.worker.TARGET
    expected = dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', target_key=dispatch.worker.KEY,
        task_id=TASK, run_id=RUN, prefix=target['prefix'], interval=target['interval'], signature=c['signature'],
        allowed_nodes=[NODE], cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False,
        scientific_acceptance=False, expected_count=None, startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name=dispatch.WORKER, bytes=WORKER_BYTES), dict(name=dispatch.worker.SOLVER_NAME,bytes=SOLVER_BYTES), dict(name='configs/target.json', bytes=REMOTE_MANIFEST_BYTES)])
    if any(receipt.get(key) != value for key, value in expected.items()) or receipt.get('command') != dispatch.phase_command(c, RUN):
        raise RuntimeError('confirmed sole t30819 receipt/command differs')
    wanted = dict(id=TASK, signature=c['signature'], cmd=receipt['command'], cwd=dispatch.ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[NODE], max_auto_retry=0)
    if any(task.get(key) != value for key, value in wanted.items()): raise RuntimeError('sole t30819 cached identity/resources differ')
    if task.get('status') not in ('running', 'done', 'failed'): return 'NOT_STARTED_NO_SESSION'
    if (task.get('node') != NODE or any(not isinstance(task.get(key), str) or not task[key]
            for key in ('exit_status_path', 'exit_status_token', 'log_path'))
            or not task['exit_status_path'].startswith('/tmp/scheduleurm_exit_' + TASK + '_')
            or task['log_path'] != '/tmp/sched_' + TASK + '.log'):
        raise RuntimeError('sole t30819 actual node/original exit/token/log missing')
    return 'STARTED_CANDIDATE'


def expected_metadata(manifest):
    dispatch.worker.validate_definition(manifest)
    c = dispatch.context(); target = dispatch.worker.TARGET
    if manifest.get('run_id') != RUN: raise RuntimeError('sole installed seq8 run differs')
    binding = manifest['scientific_binding']
    # The true seq7 predecessor is the original release record; its task ID is null.
    return dict(scheduler_task_id=TASK, run_id=RUN, node=NODE, sequence=8, child_index=1,
        prefix=target['prefix'], interval=target['interval'], parent_prefix=target['parent_prefix'],
        dependency_role=target['execution_role'], execution_protocol=manifest['execution_protocol'],
        scientific_binding=binding, dependency_binding=binding, bisection=binding['bisection'], failed_parent=binding['failed_parent'],
        preceding_comparison_task=None, real_boundary=binding['real_cut'], manifest=c['manifest'], heartbeat_seconds=300, watchdog_seconds=82800,
        tol=1e-9, residual_gate=1e-7, virtual_address_limit_bytes=68719476736,
        resource_lock_protocol='one_v10k_per_node_plus_12_cpu_locks_v1', parallel_interval_limit=6,
        startup_order=dispatch.STARTUP_ORDER)


def qualify(value):
    target = dispatch.worker.TARGET
    expected = dict(task_id=TASK, node=NODE, run_id=RUN, prefix=target['prefix'], interval=target['interval'],
        sequence=8, child_index=1, uid=1004, gid=1008, phase='first_runtime', capture_complete=True,
        source_audit=False, arrays_read=False, new_hashes=False, saved_worker_runtime_metadata_only=True,
        live_cpu_fd_chain_observed=False, scientific_execution=False, scientific_acceptance=False)
    if any(value.get(key) != wanted for key, wanted in expected.items()): raise RuntimeError('sole t30819 exact identity/completeness differs')
    if value.get('worker_exit') is not None or value.get('original_scheduler_exit') is not None:
        return dict(state='NEW_TERMINAL_CANDIDATE_REQUIRES_FOCUSED_DISPOSITION_NOT_RUNTIME_ACCEPTANCE',
            worker_receipt_observed=value.get('receipt') is not None, latest_heartbeat_observed=value.get('latest_heartbeat') is not None,
            initial_saved_CPU_lock_AS_affinity_chain_accepted=False, scientific_acceptance=False)
    saved = pure.saved.saved_runtime_summary(value)
    return dict(saved_runtime=saved,logged_runtime_evidence=value.get('logged_runtime_evidence'),
        scientific_acceptance=False)



def observe():
    review = dispatch.read_record(REVIEW)
    if review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER:
        raise RuntimeError('actual new exact observer independent source review required before Session')
    c = dispatch.context(); receipt = dispatch.load(c, 'receipt'); task = dispatch.records.exact_queue_records([TASK])[TASK]
    if candidate(receipt, task) != 'STARTED_CANDIDATE':
        return dict(state='T30819_NOT_STARTED_NO_SESSION', task_id=TASK, cached_status=task.get('status'), remote_requests=0, scientific_acceptance=False)
    wanted = expected_metadata(dispatch.load(c, 'manifest'))
    save('intent', dict(state='CONSUMED_BEFORE_SOLE_T30819_FIRST_BOUNDED_REQUEST', task_id=TASK, node=NODE, run_id=RUN,
        scope='EXACT_SMALL_METADATA_STDOUT_HEAD8192_STDERR_TAIL2048_ORIGINAL_EXIT_AND_SCHEDULER_TAIL_IF_RECEIPT_ABSENT',
        permits_absent_receipt_and_heartbeat=True, saved_worker_runtime_metadata_only=True, live_cpu_fd_chain_observed=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        command = dispatch.access.transport.python_command(SOURCE, NODE, task['exit_status_path'], task['exit_status_token'],
            task['log_path'], json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        reply = session.node(NODE, command, timeout=45)
        save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError('sole t30819 selected request incomplete; no later request/reconnect/replay')
        value = json.loads(reply.stdout); value['saved_runtime_qualification'] = qualify(value)
        save('capture', value)
    return dict(state='T30819_FIRST_BOUNDED_CAPTURED_NOT_SCIENTIFIC_ACCEPTANCE', task_id=TASK,
        capture_complete=True, capture=value, remote_requests=1, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--observe', action='store_true'); args = parser.parse_args(argv)
    if not args.observe: print(json.dumps(dict(state='T30819_FIRST_BOUNDED_SCOPE_PREPARED_ONLY', task_id=TASK, remote_requests=0))); return 0
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        report = observe()
        if report['state'] == 'T30819_NOT_STARTED_NO_SESSION': print(json.dumps(report, sort_keys=True)); return 0
        code = 0
    except Exception as error:
        report = dict(state='HOLD_T30819_FIRST_BOUNDED_NO_LATER_REQUEST_OR_REPLAY', error_type=type(error).__name__, error=str(error), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
