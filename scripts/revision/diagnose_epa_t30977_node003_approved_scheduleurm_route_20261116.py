"""Check only node003, using Scheduleurm's existing SSH command construction."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


ROOT = Path('C:/Users/Liang/Documents/Codex/tools/scheduleurm')
ROUTES = ('scheduleurm-gpu1', 'scheduleurm-311linux')
TIMEOUT = 30


def as_text(value):
    return value.decode(errors='replace') if isinstance(value, bytes) else value or ''


def probe(runtime, route):
    args = runtime._ssh_base_args_with_proxy('node003', route)
    args = [value.replace(' -o BatchMode=yes ',
        ' -o BatchMode=yes -o StrictHostKeyChecking=yes -o UpdateHostKeys=no ')
        if value.startswith('ProxyCommand=') else value for value in args]
    args[1:1] = ['-n', '-o', 'StrictHostKeyChecking=yes', '-o', 'UpdateHostKeys=no']
    identity = runtime._remote_bash_command_for_node('node003', 'hostname -s; id -u; id -g', timeout=TIMEOUT)
    args.append("printf 'SCHED_LOGIN_OK\\n'; " + identity)
    start = time.monotonic()
    try:
        result = runtime._run_ssh_subprocess(args, capture_output=True, text=True, timeout=TIMEOUT)
        code, stdout, stderr = result.returncode, result.stdout, result.stderr
    except subprocess.TimeoutExpired as error:
        code, stdout, stderr = None, as_text(error.stdout), as_text(error.stderr)
    lines = stdout.strip().splitlines()
    login_ok = lines[:1] == ['SCHED_LOGIN_OK']
    identity_ok = lines == ['SCHED_LOGIN_OK', 'node003', '1004', '1008']
    err = stderr.strip()
    identity_hold = bool(re.search(r'host key verification|host identification has changed|no .* host key is known|permission denied|administratively prohibited', err, re.I))
    transport = bool(re.search(r'kex_exchange_identification|banner exchange|connection (?:timed out|reset|refused|closed)|network is unreachable|no route to host|could not resolve|stdio forwarding failed', err, re.I))
    return dict(route=route, code=code, elapsed_s=round(time.monotonic()-start, 2),
        login_reached=login_ok, identity_confirmed=identity_ok, security_or_policy_hold=identity_hold,
        definite_precommand_transport_failure=not lines and not identity_hold and transport,
        diagnostic_stderr='\n'.join(err.splitlines()[-8:])[:1500])


def main():
    os.environ.update(SCHEDULEURM_STATE_DIR=str(ROOT/'state'),
        SCHEDULEURM_NODES_FILE=str(ROOT/'state/nodes.json'))
    os.environ['PATH'] = str(Path(os.environ['SystemRoot'])/'System32/OpenSSH') + os.pathsep + os.environ['PATH']
    sys.path.insert(0, str(ROOT/'venv/Lib/site-packages/scheduleurm/skill'))
    import scheduler
    rows = []
    for route in ROUTES:
        row = probe(scheduler, route)
        rows.append(row)
        if not row['definite_precommand_transport_failure']:
            break
    print(json.dumps(dict(node='node003', exact_approved_routes_only=True, task_action=False,
        routes=rows), ensure_ascii=True))
    return 0 if rows[-1]['code'] == 0 and rows[-1]['identity_confirmed'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
