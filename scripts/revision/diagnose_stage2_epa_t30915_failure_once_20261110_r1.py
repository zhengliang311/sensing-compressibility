"""One fixed t30915 failure log capture using its already observed original exit."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_validation_daily_statistics_once_20261110_r1 as control

LOCAL, access, records = control.LOCAL, control.access, control.records
BASE = LOCAL / 'logs/stage2_epa_t30915_failure_diagnostic_20261110_r1'
PRIOR = 'logs/stage1_v10k_seq14_lower2_20261110_r1.dispatch.original_exits_node003.json'
TASK, NODE = 't30915', 'node003'
EXIT_PATH = '/tmp/scheduleurm_exit_t30915_3dea5d7d11ae33db74a6707f.status'
TOKEN = '1794301550056322900:18300:13176'
ORIGINAL_EXIT = '1\t1794301574\t1794301550056322900:18300:13176\n'
LOG_PATH = '/tmp/sched_t30915.log'


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def diagnose():
    prior = control.read(PRIOR)
    if (prior.get('returncode') != 0 or prior.get('stderr') != '' or prior.get('selected_gateway') != 'GPU2'):
        raise RuntimeError('retained original-exit Result is not the fixed successful capture')
    original = json.loads(prior['stdout'])
    expected_exit = dict(original_exit=ORIGINAL_EXIT, original_exit_code=1,
        original_exit_token_matches=True, task_id=TASK, terminal=True)
    if (original.get('state') != 'NODE_ORIGINAL_EXITS_TERMINAL' or original.get('complete') is not True
            or (original.get('node'), original.get('uid'), original.get('gid')) != (NODE,1004,1008)
            or original.get('observed') != [expected_exit]
            or original.get('queue_modified') is not False
            or original.get('log_or_scientific_output_read') is not False):
        raise RuntimeError('fixed already-observed original terminal evidence differs')
    control.require_reviews()
    item = control.descriptor(NODE)
    receipt = control.read(Path(str(control.BASE) + '.submission_receipt.json').relative_to(LOCAL))
    if receipt != dict(item, state='NEW_EPA_VALIDATION_DAILY_STATISTICS_SUBMITTED_NOT_ACCEPTED',
            task_id=TASK, scientific_acceptance=False):
        raise RuntimeError('original daily-stat receipt differs')
    task = records.exact_queue_records([TASK])[TASK]
    if (task.get('id') != TASK or task.get('node') != NODE
            or any(task.get(k) != v for k,v in control.task_binding(item).items())
            or (task.get('exit_status_path'),task.get('exit_status_token'),task.get('log_path')) != (EXIT_PATH,TOKEN,LOG_PATH)):
        raise RuntimeError('current queue identity is not the originally admitted t30915')
    save('intent', dict(state='CONSUMED_BEFORE_SOLE_FAILURE_LOG_REQUEST', task_id=TASK, node=NODE,
        original_exit_path=EXIT_PATH, original_exit=ORIGINAL_EXIT, log_path=LOG_PATH, log_tail_max_bytes=4096,
        prior_terminal_evidence=PRIOR, scheduler_cache_status=task.get('status'),
        scheduler_cache_exit_code=task.get('exit_code'), queue_modified=False, arrays_read=False))
    wanted = dict(schema=control.NAME,scheduler_task_id=TASK,node=NODE,uid=1004,gid=1008)
    with access.KeyObservationSession(control.protocol.keys()) as session:
        # The immutable original consumer's expected exit is the observed1, not
        # an assertion that the scheduler cache has updated. Exit1 takes only its log branch.
        command = access.transport.python_command(control.protocol.SMALL_SOURCE, NODE,TASK,EXIT_PATH,TOKEN,
            LOG_PATH,item['output'],'1',json.dumps(wanted),environment=control.ENV)
        reply = session.node(NODE,command,timeout=35)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
            raise RuntimeError('sole selected request incomplete; no later request or replay')
        value = json.loads(reply.stdout)
    if ((value.get('state'),value.get('task_id'),value.get('node'),value.get('uid'),value.get('gid'),
            value.get('original_exit_code'),value.get('original_exit_token_matches'),value.get('original_exit')) !=
            ('NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY',TASK,NODE,1004,1008,1,True,ORIGINAL_EXIT)
            or value.get('cache_or_neutral_array_bodies_read') is not False
            or not isinstance(value.get('log_tail'),str) or 'data_base64' in value):
        raise RuntimeError('fixed failure-only capture identity or scope differs')
    report = dict(state='ORIGINAL_EXIT1_AND_BOUNDED_FAILURE_LOG_CAPTURED_NOT_ACCEPTED',
        task_id=TASK,node=NODE,original_exit_code=1,log_bytes=value['log_bytes'],log_tail=value['log_tail'],
        scheduler_cache_status=task.get('status'),scheduler_cache_exit_code=task.get('exit_code'),
        cache_update_inferred=False,queue_modified=False,scientific_acceptance=False,
        arrays_read=False,source_consumer_unchanged=True)
    save('failure',report)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--diagnose',action='store_true')
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if not args.diagnose:
            report=dict(state='PREPARED_FIXED_DIAGNOSTIC_NOT_EXECUTED',task_id=TASK);code=0
        else:
            report=diagnose();code=0
    except Exception as exc:
        report=dict(state='HOLD_SOLE_FAILURE_DIAGNOSTIC_NO_LATER_REQUEST_OR_REPLAY',
            task_id=TASK,error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if args.diagnose:save('disposition',dict(report,python_exit=code))
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
