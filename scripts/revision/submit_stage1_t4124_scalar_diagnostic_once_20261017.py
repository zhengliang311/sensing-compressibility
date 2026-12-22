"""Install two new small diagnostic files and submit one non-retrying CPU task."""
import base64
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

ROOT = Path(__file__).resolve().parents[2]
BASE = 'logs/stage1_t4124_scalar_diagnostic_dispatch_20261017_r1'
SNAPSHOT = 'code_snapshots/stage1_t4124_scalar_diagnostic_20261017_r1'
NAMES = ('stage1_failed_slice_scalar_diagnostic_20261017.py',
         'run_stage1_t4124_scalar_diagnostic_20261017.py')
SIGNATURE = 'sensing-compressibility/t4124-failed-scalar-diagnostic-20261017'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('established installation host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];members=json.loads(sys.argv[3])
snapshot.mkdir(exist_ok=False)
installed=[]
for name,encoded in members:
    body=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(body)
    installed.append(dict(name=name,bytes=len(body)))
print(json.dumps(dict(state='NEW_DIAGNOSTIC_FILES_INSTALLED_ONLY',members=installed,
 scientific_arrays_read=False,solver_invoked=False),sort_keys=True))
'''


def save(label, value):
    with (ROOT / (BASE + '.' + label + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def run_once():
    if Path.cwd().resolve() != ROOT.resolve():
        raise RuntimeError('canonical project cwd required')
    failure = json.loads((ROOT / 'logs/stage1_t4124_numerical_failure_disposition_20261017_r1.json').read_text())
    if (failure['state'] != 'TERMINAL_NUMERICAL_SCIENTIFIC_FAILURE_NOT_ACCEPTED'
            or failure['task_id'] != 't4124' or failure['scientific_child_acceptance']):
        raise RuntimeError('retained exact failed-source evidence required')
    members = [(name, base64.b64encode((ROOT / 'scripts/revision' / name).read_bytes()).decode())
               for name in NAMES]
    save('intent', dict(state='NEW_DIAGNOSTIC_OPPORTUNITY_CONSUMED', source_task='t4124',
        signature=SIGNATURE, scope='READ_ONLY_FAILED_SCALARS_NO_SOLVE_NO_ACCEPTANCE',
        prior_actual_or_observer_replayed=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        reply = session.login(access.transport.python_command(INSTALL,
            access.ROOT, SNAPSHOT, json.dumps(members), environment={'PYTHONDONTWRITEBYTECODE': '1'}), timeout=60)
        save('install_result', dict(selected_gateway=session.selected_gateway,
            returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr:
            raise RuntimeError('new diagnostic installation incomplete; stop without replay')
        installed = json.loads(reply.stdout)
        if installed.get('members') != [dict(name=name, bytes=len(base64.b64decode(body))) for name, body in members]:
            raise RuntimeError('diagnostic installation response differs')
    python = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
    command = 'env PYTHONDONTWRITEBYTECODE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 ' + shlex.join([
        python, '-u', access.ROOT + '/' + SNAPSHOT + '/' + NAMES[1]])
    args = [CLI, 'submit', '--description', 't4124 existing failed-scalar numerical diagnosis; no eigensolve',
        '--cmd', command, '--cwd', access.ROOT, '--signature', SIGNATURE,
        '--project', 'sensing-compressibility', '--cpu', '1', '--ram-mb', '1024', '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt',
        '--skip-launch-staging', '--env-spec', 'none']
    for number in range(1, 7):
        args += ['--allowed-node', f'node{number:03d}']
    save('submit_intent', dict(state='SOLE_DIAGNOSTIC_SUBMIT_CONSUMED_BEFORE_CLI', command=command,
        signature=SIGNATURE, automatic_retry=False, local_result_sync=False,
        cli_reason='MCP submit interface lacks allowed-node pool and zero-auto-retry controls'))
    try:
        reply = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submit_result', dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError('sole diagnostic submit timed out; never replay') from exc
    save('submit_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole diagnostic submit failed or uncertain; never replay')
    report = dict(state='SUBMITTED_SCALAR_DIAGNOSTIC_ONLY', task_id=ids[0], signature=SIGNATURE,
        source_task='t4124', allowed_nodes=[f'node{i:03d}' for i in range(1, 7)],
        cpu_cores=1, ram_mb=1024, scientific_acceptance=False, solver_invoked=False)
    save('receipt', report)
    return report


if __name__ == '__main__':
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True)); code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_DIAGNOSTIC_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
        try:
            save('disposition', report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
