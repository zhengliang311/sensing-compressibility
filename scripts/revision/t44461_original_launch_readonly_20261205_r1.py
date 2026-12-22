"""One read-only snapshot of the original t44461 exit and live-process identity."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_remaining_once_20261127_r1 as original

LOCAL, access = original.LOCAL, original.access
TASK, NODE, BATCH = 't44461', 'node003', 'k0136_p017'
TOKEN = '1796444570856838500:36368:4700'
EXIT = '/tmp/scheduleurm_exit_t44461_24bcae847c9fc5fdf38f39f4.status'
BASE = LOCAL / 'logs/t44461_original_launch_readonly_20261205_r1'
PREVIOUS = LOCAL / 'logs/stage2_epa_l2_wave7_t44461_original_launch_reconciliation_hold_20261205_r1.json'
REMOTE_SOURCE = r'''
import json, os, socket, time
from pathlib import Path
task, batch, token = 't44461', 'k0136_p017', '1796444570856838500:36368:4700'
exit_path = Path('/tmp/scheduleurm_exit_t44461_24bcae847c9fc5fdf38f39f4.status')
worker = b'/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/code_snapshots/stage2_epa_l2_fault_remaining_20261127_r1/stage2_epa_l2_fault_remaining_20261127_r1.py'
node = socket.gethostname().split('.', 1)[0]
if (node, os.getuid(), os.getgid()) != ('node003', 1004, 1008):
    raise RuntimeError('original node/UID/GID differs')
report = dict(state='ORIGINAL_TASK_READONLY_SNAPSHOT', task_id=task, batch=batch,
    node=node, uid=os.getuid(), gid=os.getgid(), captured_epoch=time.time(),
    expected_launch_token=token, exit_path=str(exit_path), exit_record=None,
    processes=[], process_scan_complete=True, vanished_processes=0,
    unreadable_processes=0, remote_writes=False, arrays_read=False, future_read=False)
try:
    with exit_path.open('rb') as stream:
        raw = stream.read(4097)
    if len(raw) > 4096:
        raise RuntimeError('original exit record exceeds 4096B')
    rc, ended, observed_token = raw.decode('utf-8').strip().split('\t')
    report['exit_record'] = dict(exit_code=int(rc), finished_epoch=float(ended),
        launch_token=observed_token, token_matches=(observed_token == token))
except FileNotFoundError:
    pass
deadline = time.monotonic() + 12
for directory in Path('/proc').iterdir():
    if not directory.name.isdigit():
        continue
    if time.monotonic() > deadline or len(report['processes']) >= 64:
        report['process_scan_complete'] = False
        break
    try:
        if directory.stat().st_uid != os.getuid():
            continue
        with (directory / 'environ').open('rb') as stream:
            raw_env = stream.read(65537)
        with (directory / 'cmdline').open('rb') as stream:
            raw_cmd = stream.read(16385)
        if len(raw_env) > 65536 or len(raw_cmd) > 16384:
            report['process_scan_complete'] = False
            continue
        markers = dict(field.split(b'=', 1) for field in raw_env.split(b'\0')
            if field.startswith((b'SCHEDULEURM_TASK_ID=', b'SCHEDULEURM_LAUNCH_TOKEN=')))
        task_match = markers.get(b'SCHEDULEURM_TASK_ID') == task.encode()
        worker_match = worker in raw_cmd and b'--batch k0136_p017 --write' in raw_cmd.replace(b'\0', b' ')
        if not (task_match or worker_match):
            continue
        stat = (directory / 'stat').read_text().rsplit(')', 1)[1].split()
        status = (directory / 'status').read_text().splitlines()
        rss = next((int(line.split()[1]) for line in status if line.startswith('VmRSS:')), 0)
        observed_token = markers.get(b'SCHEDULEURM_LAUNCH_TOKEN', b'').decode('utf-8', 'replace')
        report['processes'].append(dict(pid=int(directory.name), ppid=int(stat[1]),
            pgid=int(stat[2]), sid=int(stat[3]), state=stat[0], start_ticks=int(stat[19]),
            rss_kib=rss, task_marker_matches=task_match, launch_token=observed_token,
            token_matches=(observed_token == token), worker_match=worker_match))
    except (FileNotFoundError, ProcessLookupError):
        report['vanished_processes'] += 1
    except PermissionError:
        report['unreadable_processes'] += 1
        report['process_scan_complete'] = False
report['absence_does_not_prove_never_started'] = True
print(json.dumps(report, sort_keys=True, allow_nan=False))
'''


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def original_record():
    prior = json.loads(PREVIOUS.read_text(encoding='utf-8'))
    row, _ = json.JSONDecoder().raw_decode(prior['scheduleurm_show_task']['stdout'])
    if (row.get('id'), row.get('node'), row.get('launch_token'), row.get('exit_status_path')) != (TASK, NODE, TOKEN, EXIT):
        raise RuntimeError('retained original launch identity differs')
    fields = ('id', 'node', 'status', 'launch_ack_uncertain', 'dispatch_attempt_count',
        'remote_pids', 'started_at', 'finished_at', 'launching_started_at', 'launch_token',
        'exit_status_path', 'exit_status_token', 'last_block_reason')
    return dict(source=PREVIOUS.relative_to(LOCAL).as_posix(), historical_snapshot=True,
        fields={key: row.get(key) for key in fields})


def execute(command, retained_original):
    save('intent', dict(state='CONSUMED_BEFORE_ORIGINAL_T44461_READONLY_SNAPSHOT',
        task_id=TASK, node=NODE, batch=BATCH, launch_token=TOKEN, exit_path=EXIT,
        command_bytes=len(command.encode()), retained_original=retained_original, remote_writes=False))
    try:
        with access.KeyObservationSession(original.protocol.keys()) as session:
            reply = session.node(NODE, command, timeout=45)
            save('result', dict(selected_gateway=session.selected_gateway,
                returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
            raise RuntimeError('selected request failed/incomplete; no later remote/CLI or replay')
        report = json.loads(reply.stdout)
        if ((report.get('state'), report.get('task_id'), report.get('batch'), report.get('node'),
                report.get('uid'), report.get('gid'), report.get('expected_launch_token'), report.get('exit_path')) !=
                ('ORIGINAL_TASK_READONLY_SNAPSHOT', TASK, BATCH, NODE, 1004, 1008, TOKEN, EXIT)
                or report.get('process_scan_complete') is not True
                or any(report.get(key) is not False for key in ('remote_writes', 'arrays_read', 'future_read'))
                or (report.get('exit_record') is not None and report['exit_record'].get('token_matches') is not True)):
            raise RuntimeError('original snapshot identity/coverage incomplete; retain without inference')
        save('observed', report)
        return report
    except Exception as exc:
        save('failure', dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',
            error_type=type(exc).__name__, error=str(exc)))
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--execute', action='store_true')
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        retained_original = original_record()
        command = access.transport.python_command(REMOTE_SOURCE, environment=original.ENV)
        report = execute(command, retained_original) if args.execute else dict(state='PREPARED_READONLY_T44461_NOT_EXECUTED',
            task_id=TASK, node=NODE, command_bytes=len(command.encode()), remote_requests=0,
            retained_original=retained_original)
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)
    print(json.dumps(report, sort_keys=True, allow_nan=False))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
