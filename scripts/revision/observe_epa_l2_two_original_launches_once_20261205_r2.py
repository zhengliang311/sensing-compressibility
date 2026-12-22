"""New authorized observation of two unresolved original launches and small artifacts."""
import argparse
import ast
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as original

LOCAL, access = original.LOCAL, original.access
BASE = LOCAL / 'logs/stage2_epa_l2_two_original_launches_20261205_r2'
SNAPSHOT = LOCAL / 'logs/stage2_epa_l2_t44461_t44521_new_original_snapshot_20261205_r2.json'
REVIEW = LOCAL / 'logs/stage2_epa_l2_two_original_launches_20261205_r2_independent_review.json'
FIXED = (
    ('t44461', 'node003', 'k0136_p017', '1796444570856838500:36368:4700',
     '/tmp/scheduleurm_exit_t44461_24bcae847c9fc5fdf38f39f4.status'),
    ('t44521', 'node004', 'k0094_p019', '1796453278007093000:36368:4700',
     '/tmp/scheduleurm_exit_t44521_4a0ab7948847106596264d63.status'),
)
EXTRA = r'''
def small_original(path, limit, tail=False):
    try:
        with path.open('rb') as stream:
            size = os.fstat(stream.fileno()).st_size
            if tail:
                stream.seek(max(0, size - limit))
            raw = stream.read(limit + 1)
        if len(raw) > limit:
            raise RuntimeError('fixed small artifact exceeds bound: ' + path.name)
        return dict(path=str(path), exists=True, size=size,
                    tail_only=tail, text=raw.decode('utf-8', 'replace'))
    except FileNotFoundError:
        return dict(path=str(path), exists=False)

output = Path(OUTPUT_PATH)
report['output_directory_exists'] = output.is_dir()
report['original_log_tail'] = small_original(Path('/tmp/sched_' + task + '.log'), 2048, True)
report['original_complete_observation'] = small_original(output / 'complete.json', 32768)
report['original_manifest_observation'] = small_original(output / 'batch_manifest.json', 8192)
report['small_artifacts_are_observations_not_verified_copies'] = True
report['no_new_computation_or_queue_write'] = True
print(json.dumps(report, sort_keys=True, allow_nan=False))
'''


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def prepare():
    rows = json.loads(SNAPSHOT.read_text(encoding='utf-8'))['rows']
    items = []
    for task, node, batch, token, exit_path in FIXED:
        row = rows[task]
        receipt = original.read('logs/stage2_epa_l2_fault_remaining_20261127_r1.dispatch.' + batch + '.receipt.json')
        if ((row['id'], row['node'], row['launch_token'], row['exit_status_path'], row['exit_status_token'])
                != (task, node, token, exit_path, token)
                or (receipt['task_id'], receipt['node'], receipt['batch']) != (task, node, batch)
                or row['signature'] != receipt['signature'] or row['cmd'] != receipt['cmd']
                or row['log_path'] != '/tmp/sched_' + task + '.log'):
            raise RuntimeError('original identity or receipt differs')
        expected_output = receipt['cwd'] + '/data/stage2_epa_l2_fault_plan_20261126_r1/L2__full_training/batches/' + batch
        if receipt['output'] != expected_output:
            raise RuntimeError('original result path differs')
        source_path = LOCAL / ('scripts/revision/' + task + '_original_launch_readonly_20261205_r1.py')
        tree = ast.parse(source_path.read_text(encoding='utf-8'))
        source = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                      and any(isinstance(t, ast.Name) and t.id == 'REMOTE_SOURCE' for t in n.targets))
        final_print = 'print(json.dumps(report, sort_keys=True, allow_nan=False))'
        if source.count(final_print) != 1 or not source.rstrip().endswith(final_print):
            raise RuntimeError('reviewed remote source ending differs')
        source = source[:source.rindex(final_print)] + 'OUTPUT_PATH = ' + repr(expected_output) + '\n' + EXTRA
        compile(source, '<new fixed small-artifact observation>', 'exec')
        items.append(dict(task_id=task, node=node, batch=batch, token=token, exit_path=exit_path,
                          output=expected_output, command=access.transport.python_command(source, environment=original.ENV)))
    return items


def execute(items):
    review = json.loads(REVIEW.read_text(encoding='utf-8'))
    if review.get('independent') != 'PASS' or review.get('controller') != Path(__file__).relative_to(LOCAL).as_posix():
        raise RuntimeError('new observation independent review required')
    save('intent', dict(state='CONSUMED_NEW_ORIGINAL_PAIR_OBSERVATION',
         tasks=[{k: v for k, v in item.items() if k != 'command'} for item in items],
         source_snapshot=SNAPSHOT.relative_to(LOCAL).as_posix(), remote_writes=False))
    observations = []
    with access.KeyObservationSession(original.protocol.keys()) as session:
        for item in items:
            task = item['task_id']
            reply = session.node(item['node'], item['command'], timeout=45)
            save(task + '.result', dict(selected_gateway=session.selected_gateway,
                 returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
            if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
                raise RuntimeError('selected request failed/incomplete; stop all later remote/CLI')
            report = json.loads(reply.stdout)
            if ((report.get('task_id'), report.get('batch'), report.get('node'), report.get('uid'), report.get('gid'),
                 report.get('expected_launch_token'), report.get('exit_path')) !=
                    (task, item['batch'], item['node'], 1004, 1008, item['token'], item['exit_path'])
                    or report.get('process_scan_complete') is not True
                    or any(report.get(k) is not False for k in ('remote_writes', 'arrays_read', 'future_read'))
                    or report.get('no_new_computation_or_queue_write') is not True
                    or (report.get('exit_record') is not None and report['exit_record'].get('token_matches') is not True)):
                raise RuntimeError('original observation identity/coverage incomplete; stop later requests')
            save(task + '.observed', report)
            observations.append(report)
    return dict(state='ORIGINAL_PAIR_OBSERVATIONS_COMPLETE_NOT_SCIENTIFIC_ACCEPTANCE',
                observations=observations, remote_requests=2, redispatch=False, future_read=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        items = prepare()
        report = execute(items) if args.execute else dict(state='PREPARED_NOT_EXECUTED',
            tasks=[dict(task_id=i['task_id'], node=i['node'], batch=i['batch'], command_bytes=len(i['command'].encode())) for i in items],
            remote_requests=0)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
        if args.execute and Path(f'{BASE}.intent.json').exists():
            save('failure', report)
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
