"""One new t30639 terminal diagnostic; no submission or old observer execution."""
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq14_local_monotonic_once_20261107_r1 as dispatch
import observe_stage1_v10k_t28740_terminal_status_20261105_r1 as template

NAME = 'stage1_v10k_seq14_t30639_terminal_status_20261107_r1'
OBSERVER = 'scripts/revision/observe_stage1_v10k_seq14_t30639_terminal_status_20261107_r1.py'
BASE = dispatch.LOCAL / ('logs/' + NAME)
TASK, NODE = 't30639', 'node002'
RUN = 'seq14_upper1_counted_20261106_r1_scheduleurm_20261107T004114Z'
EXIT = '/tmp/scheduleurm_exit_t30639_b582aa0e25de68b7db1c9f39.status'
TOKEN = '1794012202559948400:18300:13176'
SOURCE = template.SOURCE.replace("task_id='t28740'", "task_id='t30639'")
SOURCE = SOURCE.replace(
    'stream.seek(0,2);size=stream.tell();stream.seek(max(0,size-2048));body=stream.read(2048)',
    "stream.seek(0,2);size=stream.tell();full=path.name in ('solver.stdout.log','solver.stderr.log') and size<=8192;stream.seek(0 if full else max(0,size-2048));body=stream.read(8192 if full else 2048)")
SOURCE = SOURCE.replace("dict(present=True,bytes=size,tail=body.decode('utf-8','replace'))",
    "dict(present=True,bytes=size,bytes_read=len(body),complete_small_log=bool(full or size<=2048),tail=body.decode('utf-8','replace'))")


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def main():
    code = 2
    try:
        if Path.cwd().resolve() != dispatch.LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        review = dispatch.retained.read_record('logs/' + NAME + '_source_independent_review.json')
        if review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER:
            raise RuntimeError('this new exact terminal scope needs independent review')
        c = dispatch.context(); receipt = dispatch.load(c, 'receipt')
        row = dispatch.records.exact_queue_records([TASK])[TASK]
        expected_row = dict(id=TASK, node=NODE, status='failed', exit_code=1,
            signature=dispatch.SIGNATURE, cmd=receipt['command'], cwd=dispatch.ROOT,
            exit_status_path=EXIT, exit_status_token=TOKEN, log_path='/tmp/sched_' + TASK + '.log')
        if (any(type(row.get(k)) is not type(v) or row[k] != v for k,v in expected_row.items())
                or (receipt['task_id'],receipt['run_id'],receipt['prefix'],receipt['interval']) !=
                (TASK,RUN,'all4_w10_09187500_09250000_recert_r3',[.91875,.925])):
            raise RuntimeError('new terminal receipt/cache identity differs')
        wanted = dict(scheduler_task_id=TASK,node=NODE,run_id=RUN,prefix=receipt['prefix'],
            interval=receipt['interval'],sequence=14,child_index=2)
        save('intent', dict(state='CONSUMED_BEFORE_ONE_NEW_T30639_TERMINAL_DIAGNOSTIC',
            expected=wanted, original_exit=EXIT, original_token=TOKEN,
            scheduler_exit_max_bytes=4096, worker_json_max_bytes=65536,
            complete_solver_log_max_bytes=8192, other_tail_max_bytes=2048,
            response_max_bytes=65536, initial_chain_arrays_source_or_science=False))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with dispatch.access.KeyObservationSession(keys) as session:
            command = dispatch.access.transport.python_command(SOURCE,json.dumps(wanted),EXIT,TOKEN,
                expected_row['log_path'],environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply = session.node(NODE,command,timeout=45)
            save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
                stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError('new selected diagnostic incomplete; no later remote/CLI/replay')
        value=json.loads(reply.stdout)
        if (value.get('task_id'),value.get('node'),value.get('run_id'),value.get('interval'),
            value.get('capture_complete'),value.get('uid'),value.get('gid')) != (TASK,NODE,RUN,[.91875,.925],True,1004,1008):
            raise RuntimeError('new terminal capture identity/completeness differs')
        if value.get('original_scheduler_exit',{}).get('exit_code')!=1:
            raise RuntimeError('new original terminal exit differs')
        save('capture',value)
        report=dict(state='NEW_TERMINAL_FAILURE_CAPTURED_PENDING_CAUSE_DISPOSITION',task_id=TASK,
            capture='logs/'+NAME+'.capture.json',scientific_acceptance=False)
        code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,
            error=str(exc),scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS: os.environ.pop(name,None)
    save('disposition',report); print(json.dumps(report,sort_keys=True)); return code


if __name__=='__main__': raise SystemExit(main())
