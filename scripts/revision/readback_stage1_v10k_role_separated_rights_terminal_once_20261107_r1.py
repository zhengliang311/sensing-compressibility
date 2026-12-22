"""First seven small originals of only t28940/41; no scientific acceptance."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_role_separated_rights_once_20261106_r1 as dispatch
import readback_stage1_v10k_seq20lower_seq16upper_terminal_once_20261031_r1 as small

LOCAL, ROOT = dispatch.LOCAL, dispatch.ROOT
NAME = 'stage1_v10k_role_separated_rights_terminal_20261107_r1'
BASE, DESTINATION = LOCAL / ('logs/' + NAME), LOCAL / ('logs/' + NAME + '_originals')
COLLECTOR = 'scripts/revision/readback_stage1_v10k_role_separated_rights_terminal_once_20261107_r1.py'
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
SOURCE, NAMES = small.SOURCE, small.NAMES
TARGETS = (
    dict(key='seq10_right', task='t28940', node='node002',
        run='seq10_right_counted_20261106_r1_scheduleurm_20261105T234044Z', manifest_bytes=5886,
        exit_path='/tmp/scheduleurm_exit_t28940_cf5adb744bb6f75015c0e2fb.status',
        exit_token='1793922161953554900:30084:26976'),
    dict(key='seq12_right', task='t28941', node='node003',
        run='seq12_right_counted_20261106_r1_scheduleurm_20261105T234124Z', manifest_bytes=5887,
        exit_path='/tmp/scheduleurm_exit_t28941_1fe364b3b2c3a8d429a0b44b.status',
        exit_token='1793922161959275100:30084:26976'),
)
WAIT = 'TWO_RIGHTS_NOT_CACHED_SUCCESS_TERMINAL_NO_SESSION'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def expected_metadata(item, manifest):
    dispatch.worker.validate_definition(manifest)
    if manifest.get('target_key') != item['key'] or manifest.get('run_id') != item['run']:
        raise RuntimeError('new terminal target/manifest run differs')
    return dict(scheduler_task_id=item['task'], node=item['node'], run_id=item['run'],
        sequence=manifest['sequence'], child_index=2, prefix=manifest['prefix'], interval=manifest['interval'],
        parent_prefix=manifest['parent_prefix'], execution_protocol=manifest['execution_protocol'],
        dependency_role=manifest['execution_role'], scientific_binding=manifest['scientific_binding'],
        preceding_comparison_task=manifest['scientific_binding']['scalar']['task_id'],
        dependency_sha256=manifest['scientific_dependencies'], real_boundary=manifest['scientific_binding']['real_cut'],
        manifest=manifest['code_snapshot'] + '/configs/target.json', tol=1e-9, residual_gate=1e-7,
        virtual_address_limit_bytes=68719476736)


def bind_candidate(item, receipt, task, manifest):
    c, target = dispatch.context(item['key']), dispatch.worker.TARGETS[item['key']]
    small.require(receipt, dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', target_key=item['key'],
        task_id=item['task'], run_id=item['run'], prefix=target['prefix'], interval=target['interval'],
        signature=c['signature'], command=dispatch.phase_command(c, item['run']), allowed_nodes=[item['node']],
        cpu_cores=12, ram_mib=65536, max_auto_retry=0, result_sync=False, scientific_acceptance=False,
        expected_count=None, startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name=dispatch.WORKER, bytes=10090), dict(name=dispatch.worker.ENTRY_NAME, bytes=7355),
            dict(name=dispatch.worker.COUNT_NAME, bytes=5740), dict(name='configs/target.json', bytes=item['manifest_bytes'])]),
        'new right original submission receipt')
    small.require(task, dict(id=item['task'], signature=c['signature'], cmd=receipt['command'], cwd=ROOT,
        cpu_cores=12, ram_mb=65536, allowed_nodes=[item['node']], max_auto_retry=0), 'new right cached task identity')
    if task.get('status') != 'done' or type(task.get('exit_code')) is not int or task['exit_code'] != 0:
        return None
    small.require(task, dict(node=item['node'], exit_status_path=item['exit_path'], exit_status_token=item['exit_token'],
        log_path='/tmp/sched_' + item['task'] + '.log'), 'new right original exit/token/node')
    return expected_metadata(item, manifest)


def collect(item, task, manifest, wanted, session):
    command = dispatch.access.transport.python_command(SOURCE, item['node'], item['task'], item['exit_path'],
        item['exit_token'], ROOT, item['run'], manifest['prefix'], '0', json.dumps(wanted),
        environment={'PYTHONDONTWRITEBYTECODE': '1'})
    reply = session.node(item['node'], command, timeout=45)
    save(item['task'] + '_result', dict(selected_gateway=session.selected_gateway,
        returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError('selected first-original request incomplete; no later request/reconnect/replay')
    observed = json.loads(reply.stdout)
    files = small.decode_files(item, task, manifest, observed)
    destination = DESTINATION / item['task']; destination.mkdir()
    for name, body in files.items():
        path = destination / name
        with path.open('xb') as stream: stream.write(body)
        if path.read_bytes() != body: raise RuntimeError('first original byte comparison differs; no replay')
    expected_paths = small.paths(item, manifest)
    report = dict(state='FIRST_COPIED_PENDING_REVIEW', task_id=item['task'], target_key=item['key'], node=item['node'],
        run_id=item['run'], prefix=manifest['prefix'], interval=manifest['interval'], original_exit_code=0,
        original_exit_token_matches=True, original_scheduler_exit=observed['original_scheduler_exit'],
        files=[dict(name=name, remote_path=expected_paths[name], bytes=len(body), first_copy_bytes_compared=True)
            for name, body in files.items()], original_bytes=sum(map(len, files.values())),
        destination=destination.relative_to(LOCAL).as_posix(), arrays_read=False, initial_chain_read=False,
        new_hashes=False, scientific_execution=False, scientific_acceptance=False)
    save(item['task'] + '_first_copy', report)
    return report


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or small.LOCAL != LOCAL or small.ROOT != ROOT
            or DESTINATION.exists() or Path(str(BASE) + '.intent.json').exists()
            or Path(str(BASE) + '.disposition.json').exists()):
        raise RuntimeError('canonical cwd and unused exact two-task first-read identity/destination required')
    review = dispatch.read_record(REVIEW)
    small.require(review, dict(independent='PASS', reviewed_collector=COLLECTOR), 'new only-two collector source review')
    tasks = dispatch.records.exact_queue_records([item['task'] for item in TARGETS]); fixed = []
    for item in TARGETS:
        c = dispatch.context(item['key']); receipt, manifest = dispatch.load(c, 'receipt'), dispatch.load(c, 'manifest')
        task = tasks[item['task']]; wanted = bind_candidate(item, receipt, task, manifest)
        if wanted is None: return dict(state=WAIT, task_id=item['task'], remote_requests=0, scientific_acceptance=False)
        fixed.append((item, task, manifest, wanted))
    save('intent', dict(state='CONSUMED_BEFORE_TWO_NEW_TERMINAL_FIRST_READS', tasks=[item['task'] for item in TARGETS],
        files=list(NAMES), scheduler_exit_max_bytes=4096, per_file_max_bytes=65536, aggregate_max_bytes=360448,
        response_max_bytes=524288, remote_requests_max=2, arrays_read=False, source_audit=False,
        initial_chain_read=False, new_hashes=False, scientific_execution=False))
    DESTINATION.mkdir(); results = []
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        for item, task, manifest, wanted in fixed:
            results.append(collect(item, task, manifest, wanted, session))
    return dict(state='FIRST_COPIED_PENDING_REVIEW', tasks=[item['task'] for item in TARGETS], results=results,
        remote_requests=2, original_bytes=sum(item['original_bytes'] for item in results),
        arrays_read=False, initial_chain_read=False, scientific_execution=False, scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='PREPARED_ONLY_TWO_NEW_TERMINAL_FIRST_READS', remote_requests=0))); return 0
    code = 2
    try: report = execute(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_TWO_RIGHTS_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != WAIT: save('disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
