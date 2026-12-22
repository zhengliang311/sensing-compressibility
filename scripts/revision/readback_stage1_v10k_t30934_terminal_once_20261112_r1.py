"""First seven small originals of only t30934; no scientific acceptance."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq14_upper2_once_20261112_r1 as dispatch
import readback_stage1_v10k_seq20lower_seq16upper_terminal_once_20261031_r1 as small

LOCAL, ROOT = dispatch.LOCAL, dispatch.ROOT
NAME = 'stage1_v10k_t30934_terminal_20261112_r1'
BASE = LOCAL / ('logs/' + NAME)
DESTINATION = LOCAL / ('logs/' + NAME + '_originals')
COLLECTOR = 'scripts/revision/readback_stage1_v10k_t30934_terminal_once_20261112_r1.py'
REVIEW = 'logs/' + NAME + '_source_independent_review.json'
TASK, NODE = 't30934', 'node002'
RUN = 'seq14_upper2_interface_09218750_09250000_r3_scheduleurm_20261112T010743Z'
PREFIX, INTERVAL = 'all4_w10_09218750_09250000_recert_r3', [0.921875, 0.925]
EXIT_PATH = '/tmp/scheduleurm_exit_t30934_2f4d5ce3ba8350cc00421cba.status'
EXIT_TOKEN = '1794445928564773600:18368:18372'
ITEM = dict(key='seq14_upper2_09218750_09250000_20261112_r1', task=TASK, node=NODE, run=RUN)
SOURCE, NAMES = small.SOURCE, small.NAMES


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def bind_candidate(receipt, task, manifest):
    c = dispatch.context()
    small.require(receipt, dict(state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED', target_key=ITEM['key'],
        task_id=TASK, run_id=RUN, prefix=PREFIX, interval=INTERVAL, signature=c['signature'],
        command=dispatch.phase_command(c, RUN), allowed_nodes=[NODE], cpu_cores=12, ram_mib=65536,
        max_auto_retry=0, result_sync=False, scientific_acceptance=False, expected_count=None,
        startup_order=dispatch.STARTUP_ORDER,
        source_members=[dict(name='stage1_v10k_seq14_upper2_20261112_r1.py', bytes=12109),
            dict(name='stage1_v10k_seq14_upper2_counted_entry_20261112_r1.py', bytes=7414),
            dict(name='configs/target.json', bytes=9108)]), 'sole t30934 original submission receipt')
    small.require(task, dict(id=TASK, node=NODE, status='done', exit_code=0, signature=c['signature'],
        cmd=receipt['command'], cwd=ROOT, cpu_cores=12, ram_mb=65536, allowed_nodes=[NODE], max_auto_retry=0,
        exit_status_path=EXIT_PATH, exit_status_token=EXIT_TOKEN, log_path='/tmp/sched_t30934.log'),
        'sole t30934 current terminal queue identity')
    small.require(manifest, dict(target_key=ITEM['key'], run_id=RUN, sequence=14, child_index=2,
        prefix=PREFIX, interval=INTERVAL, parent_prefix='all4_w10_09187500_09250000_recert_r3',
        code_snapshot='code_snapshots/stage1_v10k_seq14_upper2_20261112_r1',
        execution_protocol='scheduleurm_seq14_upper2_20261112_r1',
        execution_role='new_upper_child_after_accepted_seq14_lower2_and_diagnostic_cut',
        scientific_binding=dispatch.worker.BINDING, expected_count=None, tol=1e-9, residual_gate=1e-7),
        'sole t30934 original installed workorder')
    return dict(scheduler_task_id=TASK, node=NODE, run_id=RUN, sequence=14, child_index=2,
        prefix=PREFIX, interval=INTERVAL, parent_prefix=manifest['parent_prefix'],
        execution_protocol=manifest['execution_protocol'], dependency_role=manifest['execution_role'],
        scientific_binding=manifest['scientific_binding'],
        preceding_comparison_task=manifest['scientific_binding']['scalar']['task_id'],
        dependency_sha256=manifest['scientific_dependencies'], real_boundary=manifest['scientific_binding']['real_cut'],
        manifest=manifest['code_snapshot'] + '/configs/target.json', tol=1e-9, residual_gate=1e-7,
        virtual_address_limit_bytes=68719476736)


def collect(task, manifest, wanted, session):
    command = dispatch.access.transport.python_command(SOURCE, NODE, TASK, EXIT_PATH, EXIT_TOKEN, ROOT,
        RUN, PREFIX, '0', json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE': '1'})
    reply = session.node(NODE, command, timeout=45)
    save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError('sole first-original request incomplete; no later request/reconnect/replay')
    observed = json.loads(reply.stdout)
    files = small.decode_files(ITEM, task, manifest, observed)
    DESTINATION.mkdir()
    for name, body in files.items():
        path = DESTINATION / name
        with path.open('xb') as stream: stream.write(body)
        if path.read_bytes() != body: raise RuntimeError('first original byte comparison differs; no replay')
    paths = small.paths(ITEM, manifest)
    report = dict(state='T30934_FIRST_ORIGINALS_COPIED_PENDING_FOCUSED_CHILD_REVIEW', task_id=TASK,
        node=NODE, run_id=RUN, prefix=PREFIX, interval=INTERVAL, original_exit_code=0,
        original_exit_token_matches=True, original_scheduler_exit=observed['original_scheduler_exit'],
        files=[dict(name=name, remote_path=paths[name], bytes=len(body), first_copy_bytes_compared=True)
            for name, body in files.items()], original_bytes=sum(map(len, files.values())),
        destination=DESTINATION.relative_to(LOCAL).as_posix(), arrays_read=False, initial_chain_read=False,
        new_hashes=False, scientific_execution=False, scientific_acceptance=False)
    save('first_copy', report)
    return report


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or small.LOCAL != LOCAL or small.ROOT != ROOT
            or DESTINATION.exists() or Path(str(BASE) + '.intent.json').exists()
            or Path(str(BASE) + '.disposition.json').exists()):
        raise RuntimeError('canonical cwd and unused sole t30934 first-read identity/destination required')
    review = dispatch.read_record(REVIEW)
    small.require(review, dict(independent='PASS', reviewed_collector=COLLECTOR), 'sole new collector review')
    c = dispatch.context()
    receipt, manifest = dispatch.load(c, 'receipt'), dispatch.load(c, 'manifest')
    task = dispatch.records.exact_queue_records([TASK])[TASK]
    wanted = bind_candidate(receipt, task, manifest)
    save('intent', dict(state='CONSUMED_BEFORE_SOLE_T30934_FIRST_ORIGINAL_READ', expected=wanted,
        original_exit_path=EXIT_PATH, original_exit_token=EXIT_TOKEN, files=list(NAMES),
        scheduler_exit_max_bytes=4096, per_file_max_bytes=65536, aggregate_max_bytes=360448,
        response_max_bytes=524288, remote_requests_max=1, arrays_read=False, source_audit=False,
        initial_chain_read=False, new_hashes=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        return collect(task, manifest, wanted, session)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    if not parser.parse_args(argv).execute:
        print(json.dumps(dict(state='SOLE_T30934_TERMINAL_READ_PREPARED_ONLY', remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_T30934_NO_LATER_REQUEST_OR_REPLAY', error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
