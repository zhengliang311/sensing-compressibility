"""Prepare the distinct fixture; queue-write once in the separate permitted step."""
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
BASE = 'logs/stage1_supported_count_postsolve_fixture_dispatch_20261017_r3'
SNAPSHOT = 'code_snapshots/stage1_supported_count_postsolve_fixture_20261017_r3'
NAME = 'stage1_supported_count_microfixture_20261017_r3.py'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
SIGNATURE = 'sensing-compressibility/supported-count-postsolve-fixture-cpu-20261017-r3'
PROOF = 'logs/stage1_t7135_supported_count_microfixture_failure_qualified_20261017_r1.json'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1',
    PETSC_DIR='/cm/shared/apps/petsc-3.14.0', PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('postsolve fixture install host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];name=sys.argv[3]
body=base64.b64decode(sys.argv[4]);snapshot.mkdir(exist_ok=False)
with (snapshot/name).open('xb') as stream:stream.write(body)
print(json.dumps(dict(state='NEW_POSTSOLVE_FIXTURE_INSTALLED_ONLY',name=name,bytes=len(body),scientific_execution=False),sort_keys=True))
'''
NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];relative=sys.argv[3];size=int(sys.argv[4]);python=pathlib.Path(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('postsolve fixture fresh preparation CPU node/account differs')
path=root/relative;deadline=time.monotonic()+15
while not (path.is_file() and path.stat().st_size==size):
    if time.monotonic()>=deadline:raise RuntimeError('new postsolve source not visible within original15s bound')
    time.sleep(.5)
if pathlib.Path(sys.executable).resolve()!=python.resolve():
    raise RuntimeError('postsolve fixture preparation interpreter differs')
spec=importlib.util.spec_from_file_location('new_postsolve_fixture',path)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
resources=w.prepare_resources()
print(json.dumps(dict(state='READY_NEW_POSTSOLVE_FIXTURE_RESOURCE_ONLY',node=node,uid=1004,gid=1008,
    source_relative=relative,source_bytes=size,resources=resources,
    settled_runtime_and_api_imports_repeated=False,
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
    prepared = json.loads((LOCAL / (BASE + '.prepared.json')).read_text())
    expected = dict(state='PREPARED_NO_SUBMISSION',
        scope='NEW_POSTSOLVE_TINY_FIXTURE_PREPARED_NO_SUBMISSION',
        signature=SIGNATURE, snapshot=SNAPSHOT, source_name=NAME,
        command=command, allowed_nodes=list(nodes))
    if (any(prepared.get(key) != value for key, value in expected.items())
            or not nodes or any(node not in NODES for node in nodes)):
        raise RuntimeError('sole queue write must match the exact new prepared fixture scope')
    save('actual_submit_intent', dict(state='SOLE_NEW_POSTSOLVE_SUBMISSION_CONSUMED_BEFORE_CLI',
        command=command, signature=SIGNATURE, allowed_nodes=list(nodes), cpu_cores=1,
        ram_mb=1024, max_auto_retry=0, result_directory_sync=False,
        prior_failure_proof=PROOF, fixture_only=True, project_scientific_data_read=False))
    args = [CLI, 'submit', '--description', 'CPU-only postsolve supported interval-count microfixture',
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
        raise RuntimeError('sole new postsolve fixture submission uncertain; never replay') from exc
    save('submit_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole new postsolve fixture identity unconfirmed; never replay')
    receipt = dict(state='SUBMITTED_NEW_POSTSOLVE_FIXTURE_ONLY', task_id=ids[0], signature=SIGNATURE,
        allowed_nodes=list(nodes), snapshot=SNAPSHOT, source_name=NAME,
        cpu_cores=1, ram_mb=1024, max_auto_retry=0, result_directory_sync=False,
        prior_failure_proof=PROOF, fixture_only=True, scientific_acceptance=False,
        project_scientific_data_read=False)
    save('receipt', receipt)
    return receipt


def run_once():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    proof = json.loads((LOCAL / PROOF).read_text())
    expected = dict(state='PASS_ORIGINAL_T7135_PRE_SOLVE_GETTER_FAILURE', task_id='t7135',
        original_exit_code=1, original_exit_identity_matches=True, source_task='t7135',
        fixture_only=True, project_scientific_data_read=False)
    if any(proof.get(key) != value for key, value in expected.items()):
        raise RuntimeError('original t7135 failed exit and identity proof required before Session')
    body = (LOCAL / 'scripts/revision' / NAME).read_bytes()
    save('preparation_intent', dict(state='NEW_POSTSOLVE_PREPARATION_CONSUMED_BEFORE_SESSION',
        snapshot=SNAPSHOT, source_name=NAME, source_bytes=len(body), fixture_only=True,
        prior_failure_proof=PROOF, old_controller_or_t7135_replayed=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as connection:
        installed = request(connection, 'installation', INSTALL_SOURCE, access.ROOT,
                            SNAPSHOT, NAME, base64.b64encode(body).decode())
        if installed != dict(state='NEW_POSTSOLVE_FIXTURE_INSTALLED_ONLY', name=NAME,
                             bytes=len(body), scientific_execution=False):
            raise RuntimeError('new postsolve fixture exclusive installation differs')
        ready = []
        for node in NODES:
            facts = request(connection, node, NODE_SOURCE, access.ROOT, node,
                            SNAPSHOT + '/' + NAME, str(len(body)), PYTHON, node=node)
            if (facts.get('state') != 'READY_NEW_POSTSOLVE_FIXTURE_RESOURCE_ONLY' or facts.get('node') != node
                    or facts.get('project_scientific_data_read') is not False
                    or facts.get('tiny_fixture_run') is not False):
                raise RuntimeError('new postsolve fixture resource preparation incomplete')
            ready.append(node)
    command = 'env ' + ' '.join(shlex.quote(key + '=' + value) for key, value in ENV.items())
    command += ' ' + shlex.join([PYTHON, '-u', access.ROOT + '/' + SNAPSHOT + '/' + NAME])
    prepared = dict(state='PREPARED_NO_SUBMISSION',
        scope='NEW_POSTSOLVE_TINY_FIXTURE_PREPARED_NO_SUBMISSION',
        command=command, signature=SIGNATURE, allowed_nodes=ready,
        snapshot=SNAPSHOT, source_name=NAME, source_bytes=len(body),
        prior_failure_proof=PROOF, fixture_only=True,
        scientific_acceptance=False, project_scientific_data_read=False,
        queue_write_performed=False)
    save('prepared', prepared)
    return prepared


if __name__ == '__main__':
    code = 2
    try:
        print(json.dumps(run_once(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_POSTSOLVE_FIXTURE_NO_RECONNECT_OR_REPLAY',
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
