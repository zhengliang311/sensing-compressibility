"""One fixed small terminal diagnostic for t30819; no science or resubmission."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq8_inner_true_residual_leaf_once_20261109_r1 as dispatch
import observe_stage1_v10k_seq14_t30639_terminal_status_20261107_r1 as template

NAME = 'stage1_v10k_t30819_terminal_status_20261110_r1'
OBSERVER = 'scripts/revision/observe_stage1_v10k_t30819_terminal_status_20261110_r1.py'
BASE = dispatch.LOCAL / ('logs/' + NAME)
TASK, NODE = 't30819', 'node002'
RUN = 'seq8_inner_true_residual_09875000_09906250_r4_scheduleurm_20261109T033917Z'
PREFIX, INTERVAL = 'all4_w10_09875000_09906250_recert_r4', [0.9875, 0.990625]
EXIT = '/tmp/scheduleurm_exit_t30819_89b32a1ec27ee423a6955ea1.status'
TOKEN = '1794196251026274700:18300:13176'
SOURCE = template.SOURCE.replace("task_id='t30639'", "task_id='t30819'")
SOURCE = SOURCE.replace("'finished_at','cleanup_error'", "'started_at','finished_at','cleanup_error'")


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        review = dispatch.read_record('logs/' + NAME + '_source_independent_review.json')
        if review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER:
            raise RuntimeError('this new fixed terminal scope requires independent review')
        receipt = dispatch.load(dispatch.context(), 'receipt')
        row = dispatch.records.exact_queue_records([TASK])[TASK]
        expected_row = dict(id=TASK, node=NODE, status='failed', exit_code=124,
            signature=receipt['signature'], cmd=receipt['command'], cwd=dispatch.ROOT,
            exit_status_path=EXIT, exit_status_token=TOKEN, log_path='/tmp/sched_t30819.log')
        if (any(type(row.get(k)) is not type(v) or row[k] != v for k, v in expected_row.items())
                or (receipt['task_id'], receipt['run_id'], receipt['prefix'], receipt['interval']) !=
                (TASK, RUN, PREFIX, INTERVAL)):
            raise RuntimeError('confirmed t30819 original receipt/cache identity differs')
        wanted = dict(scheduler_task_id=TASK, node=NODE, run_id=RUN, prefix=PREFIX,
            interval=INTERVAL, sequence=8, child_index=1)
        save('intent', dict(state='CONSUMED_BEFORE_ONE_NEW_T30819_TERMINAL_DIAGNOSTIC',
            expected=wanted, original_exit=EXIT, original_token=TOKEN,
            scheduler_exit_max_bytes=4096, worker_json_max_bytes=65536,
            complete_solver_log_max_bytes=8192, other_tail_max_bytes=2048,
            response_max_bytes=65536, initial_chain_arrays_source_or_science=False,
            cached_status=row['status'], cached_exit_code=row['exit_code'],
            cached_backend_finished_at=row.get('backend_finished_at'),
            cached_dispatch_attempt_count=row.get('dispatch_attempt_count')))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            command = dispatch.access.transport.python_command(SOURCE, json.dumps(wanted), EXIT, TOKEN,
                expected_row['log_path'], environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply = session.node(NODE, command, timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError('selected diagnostic incomplete; no later remote/CLI/replay')
        value = json.loads(reply.stdout)
        if (value.get('task_id'), value.get('node'), value.get('run_id'), value.get('interval'),
            value.get('capture_complete'), value.get('uid'), value.get('gid')) != (TASK,NODE,RUN,INTERVAL,True,1004,1008):
            raise RuntimeError('new terminal capture identity/completeness differs')
        if (value.get('original_scheduler_exit') or {}).get('exit_code') != 124:
            raise RuntimeError('new original terminal exit differs')
        save('capture', value)
        report = dict(state='NEW_TERMINAL_124_CAPTURED_PENDING_CAUSE_DISPOSITION', task_id=TASK,
            capture='logs/' + NAME + '.capture.json', scientific_acceptance=False)
        code = 0
    except Exception as error:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(error).__name__,
            error=str(error), scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
