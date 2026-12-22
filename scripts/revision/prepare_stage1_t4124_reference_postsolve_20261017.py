"""Prepare the new conditional-count reference; queue it once in a separate step."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import stage1_t4124_reference_postsolve_worker_20261017 as worker

LOCAL = Path(__file__).resolve().parents[2]
BASE = 'logs/stage1_t4124_reference_postsolve_preparation_20261017_r2'
SNAPSHOT = worker.SNAPSHOT_REL.as_posix()
NAMES = (worker.WORKER_NAME, worker.SOLVER_NAME, worker.DIAGNOSTICS_NAME)
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
SIGNATURE = 'sensing-compressibility/t4124-postsolve-interval-reference-20261017-r2'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1',
    PETSC_DIR='/cm/shared/apps/petsc-3.14.0', PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
TARGET_SOURCE = r'''
import json,os,pathlib,socket,sys,time
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new postsolve reference target host/account differs')
root=pathlib.Path(sys.argv[1]);prefix=sys.argv[2];run_id=sys.argv[3];snapshot=sys.argv[4];installed=sys.argv[5]=='1'
paths=[root/'.scheduleurm_claims/stage1_v10k_reference'/prefix,
       root/'.scheduleurm_runs/stage1_v10k_reference'/run_id]
if not installed:paths.append(root/snapshot)
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,at_epoch=time.time(),
    current_target_existing=[str(path.relative_to(root)) for path in paths if path.exists()],
    accepted_children_or_scientific_contents_read=False),sort_keys=True))
'''
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new postsolve reference install host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];members=json.loads(sys.argv[3])
snapshot.mkdir(exist_ok=False);installed=[]
for name,encoded in members:
    body=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(body)
    installed.append(dict(name=name,bytes=len(body)))
print(json.dumps(dict(state='NEW_POSTSOLVE_REFERENCE_INSTALLED_ONLY',members=installed,
    scientific_execution=False),sort_keys=True))
'''
NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];relative=sys.argv[3];run_id=sys.argv[4];members=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new postsolve reference preparation node/account differs')
deadline=time.monotonic()+15
while not all((root/path).is_file() and (root/path).stat().st_size==size for path,size in members):
    if time.monotonic()>=deadline:raise RuntimeError('new reference members not visible within original15s bound')
    time.sleep(.5)
spec=importlib.util.spec_from_file_location('new_postsolve_reference_worker',root/relative)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.MANIFEST_REL).read_text())
w.check_manifest(root,manifest,node,run_id,'t0')
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve():
    raise RuntimeError('new reference actual preparation interpreter differs')
try:
    logical,selected,facts=w.prepare_cpu_selection(root,node,run_id)
    result=dict(state='READY_NEW_POSTSOLVE_REFERENCE_RESOURCE_ONLY',node=node,
        logical_cpus=logical,physical_cpus=selected,facts=facts)
except w.v3.DirectRunError as exc:
    result=dict(state='HELD_NEW_POSTSOLVE_REFERENCE_RESOURCE_ONLY',node=node,reason=str(exc))
print(json.dumps(dict(result,scientific_execution=False,
    settled_petsc_api_or_fixture_repeated=False),sort_keys=True))
'''


def save(label, value):
    with (LOCAL / (BASE + '.' + label + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def session():
    return access.KeyObservationSession({name: Path(r'C:\Users\Liang\.ssh\id_ed25519')
        for name in ('GPU2', 'GPU1', '311linux', 'HPC')})


def request(connection, label, source, *args, node=None):
    command = access.transport.python_command(source, *args, environment=ENV)
    reply = connection.node(node, command, timeout=60) if node else connection.login(command, timeout=60)
    save(label, dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
                    stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + ' incomplete; stop all remote action without reconnect or replay')
    return json.loads(reply.stdout)


def target(connection, label, run_id, installed):
    queue = json.loads(access.QUEUE_PATH.read_text())
    active = [{key: task.get(key) for key in ('id', 'status', 'node', 'cpu_cores', 'signature')}
        for task in queue['tasks'] if task.get('project') == 'sensing-compressibility'
        and task.get('status') in ('queued', 'launching', 'running', 'running?')]
    save(label + '_local_scheduler', dict(project_active=active, at_epoch=time.time(),
                                        historical_48_cpu_limit_applied=False))
    if any(task.get('signature') == SIGNATURE for task in queue['tasks']):
        raise RuntimeError('new reference signature already has an actual scheduler identity')
    facts = request(connection, label, TARGET_SOURCE, access.ROOT, worker.PREFIX,
                    run_id, SNAPSHOT, '1' if installed else '0')
    if facts.get('current_target_existing') != []:
        raise RuntimeError('new reference target occupied; no replay')


def reference_command(run_id):
    environment = dict(ENV, OMP_NUM_THREADS='12', MKL_NUM_THREADS='12', OPENBLAS_NUM_THREADS='12')
    command = 'env ' + ' '.join(shlex.quote(key + '=' + value) for key, value in environment.items())
    command += ' ' + shlex.join([PYTHON, '-u', access.ROOT + '/' + SNAPSHOT + '/' + worker.WORKER_NAME,
        '--manifest', access.ROOT + '/' + worker.MANIFEST_REL.as_posix(), '--run-id', run_id])
    return command + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare_reference():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    fixture = json.loads((LOCAL / 'logs/stage1_t7156_postsolve_fixture_qualified_20261017_r1.json').read_text())
    worker.validate_supported_fixture(fixture)
    independent = json.loads((LOCAL / 'logs/stage1_t7156_postsolve_fixture_independent_qualification_20261017_r1.json').read_text())
    if independent.get('state') != 'PASS_SOFTWARE_ONLY_ACCEPTED_POSTSOLVE_COUNT_FIXTURE' or independent.get('task_id') != 't7156':
        raise RuntimeError('independent accepted supported-count fixture required')
    old = json.loads((LOCAL / 'logs/stage1_t4124_reference_preparation_20261017_r1.manifest.json').read_text())
    run_id = worker.RUN_ID_PREFIX + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    files = dict(worker.ORIGINAL_FILES)
    members = []
    for name in NAMES:
        body = (LOCAL / 'scripts/revision' / name).read_bytes()
        files[SNAPSHOT + '/' + name] = hashlib.sha256(body).hexdigest()
        members.append((name, base64.b64encode(body).decode()))
    manifest = dict(execution_protocol=worker.PROTOCOL, source_task='t4124', source_diagnostic_task='t6241',
        scope='NUMERICAL_REFERENCE_POSTSOLVE_COUNT_ONLY', prefix=worker.PREFIX,
        interval=worker.INTERVAL, requested_node=None, allowed_nodes=list(NODES), logical_cpu_list=None,
        code_snapshot=SNAPSHOT, run_id=run_id, scheduler_task_id=None, noncanonical=True,
        scientific_acceptance_or_merge_performed=False, files=files,
        scientific_dependencies=old['scientific_dependencies'], admission=old['admission'],
        failure_provenance=old['failure_provenance'], diagnostic_provenance=old['diagnostic_provenance'],
        software_fixture_provenance=fixture, **worker.SETTINGS)
    save('preparation_intent', dict(state='NEW_POSTSOLVE_REFERENCE_PREPARATION_CONSUMED_BEFORE_SESSION',
                                  run_id=run_id, signature=SIGNATURE, scientific_execution=False))
    save('manifest', manifest)
    members.append(('direct_execution.json', base64.b64encode(json.dumps(manifest, sort_keys=True).encode()).decode()))
    sizes = [(SNAPSHOT + '/' + name, len(base64.b64decode(body))) for name, body in members]
    with session() as connection:
        target(connection, 'preinstall_target', run_id, False)
        installed = request(connection, 'installation', INSTALL_SOURCE, access.ROOT, SNAPSHOT, json.dumps(members))
        if installed != dict(state='NEW_POSTSOLVE_REFERENCE_INSTALLED_ONLY',
                members=[dict(name=name, bytes=size) for (name, _), (_, size) in zip(members, sizes)],
                scientific_execution=False):
            raise RuntimeError('new postsolve reference exclusive installation differs')
        ready = []
        for node in NODES:
            facts = request(connection, 'prepared_' + node, NODE_SOURCE, access.ROOT, node,
                SNAPSHOT + '/' + worker.WORKER_NAME, run_id, json.dumps(sizes), node=node)
            if facts.get('node') != node or facts.get('scientific_execution') is not False:
                raise RuntimeError('new reference node resource observation incomplete')
            if facts.get('state') == 'READY_NEW_POSTSOLVE_REFERENCE_RESOURCE_ONLY':
                ready.append(node)
            elif facts.get('state') != 'HELD_NEW_POSTSOLVE_REFERENCE_RESOURCE_ONLY':
                raise RuntimeError('new reference resource preparation state differs')
        if not ready:
            raise RuntimeError('no current measured reference node ready; stop before queue write')
        target(connection, 'postinstall_target', run_id, True)
    prepared = dict(state='PREPARED_NEW_POSTSOLVE_REFERENCE_NO_SUBMISSION',
        scope='NUMERICAL_REFERENCE_POSTSOLVE_COUNT_ONLY', run_id=run_id, signature=SIGNATURE,
        snapshot=SNAPSHOT, source_names=list(NAMES), manifest=worker.MANIFEST_REL.as_posix(),
        command=reference_command(run_id), allowed_nodes=ready,
        scientific_acceptance=False, queue_write_performed=False, result_directory_sync=False)
    save('prepared', prepared)
    return prepared


def submit_reference_once():
    """Queue write only: invoke separately with the required local-state permission."""
    prepared = json.loads((LOCAL / (BASE + '.prepared.json')).read_text())
    expected = dict(state='PREPARED_NEW_POSTSOLVE_REFERENCE_NO_SUBMISSION',
        scope='NUMERICAL_REFERENCE_POSTSOLVE_COUNT_ONLY', signature=SIGNATURE,
        snapshot=SNAPSHOT, source_names=list(NAMES), manifest=worker.MANIFEST_REL.as_posix())
    nodes, run_id = prepared.get('allowed_nodes', []), prepared.get('run_id', '')
    if (any(prepared.get(key) != value for key, value in expected.items())
            or not nodes or any(node not in NODES for node in nodes)
            or re.fullmatch(worker.RUN_ID_PREFIX + r'\d{8}T\d{6}Z', run_id) is None
            or prepared.get('command') != reference_command(run_id)):
        raise RuntimeError('sole queue write must match the exact prepared new reference scope')
    save('actual_submit_intent', dict(state='SOLE_NEW_POSTSOLVE_REFERENCE_SUBMISSION_CONSUMED_BEFORE_CLI',
        command=prepared['command'], signature=SIGNATURE, run_id=run_id,
        allowed_nodes=nodes, cpu_cores=12, ram_mb=65536, max_auto_retry=0, result_directory_sync=False))
    args = [CLI, 'submit', '--description', 'CPU-only failed-interval conditional-count reference',
        '--cmd', prepared['command'], '--cwd', access.ROOT, '--signature', SIGNATURE,
        '--project', 'sensing-compressibility', '--cpu', '12', '--ram-mb', '65536',
        '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none']
    for node in nodes:
        args += ['--allowed-node', node]
    environment = os.environ.copy()
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    environment.update(SCHEDULEURM_STATE_DIR=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state',
        SCHEDULEURM_NODES_FILE=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state\nodes.json')
    try:
        reply = subprocess.run(args, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submit_result', dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError('sole new reference queue write uncertain; never replay') from exc
    save('submit_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole new reference task unconfirmed; never replay')
    receipt = dict(state='SUBMITTED_NEW_POSTSOLVE_REFERENCE_ONLY', task_id=ids[0],
        run_id=run_id, prefix=worker.PREFIX, interval=worker.INTERVAL, signature=SIGNATURE,
        allowed_nodes=nodes, snapshot=SNAPSHOT, reference_only=True, scientific_acceptance=False)
    save('receipt', receipt)
    return receipt


if __name__ == '__main__':
    code = 2
    try:
        print(json.dumps(prepare_reference(), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_POSTSOLVE_REFERENCE_NO_RECONNECT_OR_REPLAY',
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
