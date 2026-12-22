"""Install one new tiny supported-count fixture and submit it once on CPU nodes."""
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

LOCAL = Path(__file__).resolve().parents[2]
BASE = 'logs/stage1_supported_count_microfixture_dispatch_20261017_r2'
SNAPSHOT = 'code_snapshots/stage1_supported_count_microfixture_20261017_r2'
NAME = 'stage1_supported_count_microfixture_20261017_r2.py'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
SIGNATURE = 'sensing-compressibility/supported-count-microfixture-cpu-20261017-r2'
# Reuse the observed shared numerical runtime, not any retired preparation route.
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1',
    PETSC_DIR='/cm/shared/apps/petsc-3.14.0', PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('tiny fixture install host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];name=sys.argv[3]
body=base64.b64decode(sys.argv[4]);snapshot.mkdir(exist_ok=False)
with (snapshot/name).open('xb') as stream:stream.write(body)
print(json.dumps(dict(state='NEW_TINY_FIXTURE_INSTALLED_ONLY',name=name,bytes=len(body),scientific_execution=False),sort_keys=True))
'''
NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];relative=sys.argv[3];size=int(sys.argv[4]);python=pathlib.Path(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('tiny fixture preparation CPU node/account differs')
path=root/relative;deadline=time.monotonic()+15
while not (path.is_file() and path.stat().st_size==size):
    if time.monotonic()>=deadline:raise RuntimeError('new tiny source not visible within original15s bound')
    time.sleep(.5)
if pathlib.Path(sys.executable).resolve()!=python.resolve():
    raise RuntimeError('tiny fixture preparation interpreter differs')
spec=importlib.util.spec_from_file_location('new_supported_count_fixture',path)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
resources=w.prepare_resources()
import numpy
import slepc4py
slepc4py.init([])
from petsc4py import PETSc
from slepc4py import SLEPc
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,
             petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()))
if runtime!=dict(python='3.10.14',numpy='2.1.3',petsc=[3,14,0],slepc=[3,14,2]):
    raise RuntimeError('tiny fixture preparation numerical runtime differs')
if PETSc.COMM_WORLD.getSize()!=1 or not hasattr(SLEPc.EPS,'getKrylovSchurSubcommInfo'):
    raise RuntimeError('tiny fixture preparation rank/supported API differs')
print(json.dumps(dict(state='READY_NEW_TINY_CPU_FIXTURE_ONLY',node=node,uid=1004,gid=1008,
    source_relative=relative,source_bytes=size,runtime=runtime,resources=resources,
    tiny_fixture_run=False,project_scientific_data_read=False),sort_keys=True))
'''


def save(label, value):
    with (LOCAL / (BASE + '.' + label + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def request(connection, label, source, *args, node=None):
    command = access.transport.python_command(source, *args, environment=ENV)
    reply = connection.node(node, command, timeout=60) if node else connection.login(command, timeout=60)
    save(label, dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                    stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + ' incomplete; stop all remote action without reconnect or replay')
    return json.loads(reply.stdout)


def submit_once(command, nodes):
    save('actual_submit_intent', dict(state='SOLE_TINY_SUBMISSION_CONSUMED_BEFORE_CLI',
        command=command, signature=SIGNATURE, allowed_nodes=list(nodes), cpu_cores=1,
        ram_mb=1024, max_auto_retry=0, result_directory_sync=False,
        fixture_only=True, project_scientific_data_read=False))
    args = [CLI, 'submit', '--description', 'CPU-only supported interval-count microfixture',
        '--cmd', command, '--cwd', access.ROOT, '--signature', SIGNATURE,
        '--project', 'sensing-compressibility', '--cpu', '1', '--ram-mb', '1024',
        '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none']
    for node in nodes:
        args += ['--allowed-node', node]
    environment = os.environ.copy()
    environment.update(SCHEDULEURM_STATE_DIR=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state',
        SCHEDULEURM_NODES_FILE=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\nodes.json')
    try:
        reply = subprocess.run(args, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submit_result', dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError('sole new tiny fixture submission uncertain; never replay') from exc
    save('submit_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole new tiny fixture identity unconfirmed; never replay')
    receipt = dict(state='SUBMITTED_NEW_TINY_FIXTURE_ONLY', task_id=ids[0], signature=SIGNATURE,
        allowed_nodes=list(nodes), snapshot=SNAPSHOT, source_name=NAME,
        cpu_cores=1, ram_mb=1024, max_auto_retry=0, result_directory_sync=False,
        fixture_only=True, scientific_acceptance=False, project_scientific_data_read=False)
    save('receipt', receipt)
    return receipt


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    body = (LOCAL / 'scripts/revision' / NAME).read_bytes()
    save('preparation_intent', dict(state='NEW_TINY_PREPARATION_CONSUMED_BEFORE_SESSION',
        snapshot=SNAPSHOT, source_name=NAME, source_bytes=len(body), fixture_only=True,
        old_controller_or_t6373_replayed=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as connection:
        installed = request(connection, 'installation', INSTALL_SOURCE, access.ROOT,
                            SNAPSHOT, NAME, base64.b64encode(body).decode())
        if installed != dict(state='NEW_TINY_FIXTURE_INSTALLED_ONLY', name=NAME,
                             bytes=len(body), scientific_execution=False):
            raise RuntimeError('new tiny fixture exclusive installation differs')
        ready = []
        for node in NODES:
            facts = request(connection, node, NODE_SOURCE, access.ROOT, node,
                            SNAPSHOT + '/' + NAME, str(len(body)), PYTHON, node=node)
            if (facts.get('state') != 'READY_NEW_TINY_CPU_FIXTURE_ONLY' or facts.get('node') != node
                    or facts.get('project_scientific_data_read') is not False
                    or facts.get('tiny_fixture_run') is not False):
                raise RuntimeError('new tiny fixture node preparation incomplete')
            ready.append(node)
    command = 'env ' + ' '.join(shlex.quote(key + '=' + value) for key, value in ENV.items())
    command += ' ' + shlex.join([PYTHON, '-u', access.ROOT + '/' + SNAPSHOT + '/' + NAME])
    return submit_once(command, ready)


if __name__ == '__main__':
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_TINY_FIXTURE_NO_RECONNECT_OR_REPLAY',
                      error_type=type(exc).__name__, error=str(exc))
        try:
            save('disposition', report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
