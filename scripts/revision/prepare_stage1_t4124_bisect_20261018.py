"""Prepare one fixed bisection phase; submit only its separate sole queue write."""
import argparse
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
import stage1_t4124_bisect_worker_20261018 as worker

LOCAL = Path(__file__).resolve().parents[2]
BASE = 'logs/stage1_t4124_bisect_20261018_r1'
SNAPSHOT = worker.SNAPSHOT_REL.as_posix()
NAMES = (worker.WORKER_NAME, worker.MIDPOINT_HELPER_NAME)
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
ACCEPTANCE_PATHS = dict(
    midpoint='logs/stage1_t4124_cut09593750_midpoint_acceptance_20261018_r1.json',
    lower='logs/stage1_t8405_lower_scientific_child_acceptance_20261018_r1.json',
    shared_boundary='logs/stage1_t4124_bisect_shared_boundary_acceptance_20261018_r1.json')
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1', PETSC_DIR='/cm/shared/apps/petsc-3.14.0',
    PETSC_ARCH='test', SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
TARGET_SOURCE = r'''
import json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new bisection target host/account differs')
root=pathlib.Path(sys.argv[1]);phase=sys.argv[2];run_id=sys.argv[3];prefix=sys.argv[4]
snapshot=root/sys.argv[5];config=root/sys.argv[6];installed=sys.argv[7]=='1'
if phase=='midpoint':paths=[root/'.scheduleurm_runs/stage1_v10k_bisect_midpoint'/run_id]
else:
    paths=[root/'.scheduleurm_runs/stage1_v10k'/run_id,root/'.scheduleurm_claims/stage1_v10k'/prefix]
    canonical=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'/prefix
    paths += [canonical.with_suffix('.json'),canonical.with_suffix('.npz'),pathlib.Path(str(canonical)+'.time.txt')]
if not installed:
    paths.append(snapshot if phase=='midpoint' else config)
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,phase=phase,
    current_target_existing=[str(path.relative_to(root)) for path in paths if path.exists()],
    scientific_contents_read=False),sort_keys=True))
'''
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new bisection installation host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];phase=sys.argv[3];members=json.loads(sys.argv[4])
if phase=='midpoint':snapshot.mkdir(exist_ok=False);(snapshot/'configs').mkdir()
installed=[]
for relative,encoded in members:
    body=base64.b64decode(encoded)
    with (root/relative).open('xb') as stream:stream.write(body)
    installed.append(dict(relative=relative,bytes=len(body)))
print(json.dumps(dict(state='NEW_PHASE_MEMBERS_EXCLUSIVELY_INSTALLED_ONLY',members=installed),sort_keys=True))
'''
NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];snapshot=sys.argv[3];phase=sys.argv[4];run_id=sys.argv[5]
members=json.loads(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new bisection preparation node/account differs')
deadline=time.monotonic()+15
while not all((root/path).is_file() and (root/path).stat().st_size==size for path,size in members):
    if time.monotonic()>=deadline:raise RuntimeError('new phase members not visible within original15s bound')
    time.sleep(.5)
spec=importlib.util.spec_from_file_location('new_bisection_worker',root/snapshot/'stage1_t4124_bisect_worker_20261018.py')
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.manifest_relative(phase)).read_text())
target=w.phase_target(phase)
fixed=dict(execution_protocol=w.PROTOCOL,phase=phase,run_id=run_id,
    prefix=target['prefix'],interval=target['interval'],code_snapshot=snapshot)
if any(manifest.get(key)!=value for key,value in fixed.items()):
    raise RuntimeError('new phase preparation manifest identity differs')
w.validate_phase_prerequisites(manifest,phase)
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve() or w.v3.np.__version__!='2.1.3':
    raise RuntimeError('fixed existing phase preparation runtime differs')
try:
    if phase=='midpoint':
        spec=importlib.util.spec_from_file_location('new_midpoint_helper',root/snapshot/w.MIDPOINT_HELPER_NAME)
        helper=importlib.util.module_from_spec(spec);spec.loader.exec_module(helper)
        facts=helper.prepare_midpoint_resources(root,node)
    else:
        logical,selected,facts=w.prepare_cpu_selection(root,node,run_id,phase)
        facts.update(logical_cpus=logical,scientific_cpus=selected)
    result=dict(state='READY_NEW_FIXED_PHASE_RESOURCES_ONLY',node=node,phase=phase,facts=facts)
except w.v3.DirectRunError as exc:
    result=dict(state='HELD_NEW_FIXED_PHASE_RESOURCES_ONLY',node=node,phase=phase,reason=str(exc))
print(json.dumps(dict(result,scientific_execution=False),sort_keys=True))
'''


def signature(phase):
    worker.run_id_prefix(phase)
    return 'sensing-compressibility/t4124-cut09593750-' + phase + '-20261018-r1'


def save(phase, label, value):
    with (LOCAL / (BASE + '.' + phase + '.' + label + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True)
        stream.write('\n')


def request(session, phase, label, source, *args, node=None):
    command = access.transport.python_command(source, *args, environment=ENV)
    reply = session.node(node, command, timeout=60) if node else session.login(command, timeout=60)
    save(phase, label, dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
                           stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + ' incomplete; stop all remote action without replay')
    return json.loads(reply.stdout)


def phase_command(phase, run_id):
    threads = '1' if phase == 'midpoint' else '12'
    environment = dict(ENV, OMP_NUM_THREADS=threads, MKL_NUM_THREADS=threads, OPENBLAS_NUM_THREADS=threads)
    command = 'env ' + ' '.join(shlex.quote(key + '=' + value) for key, value in environment.items())
    command += ' ' + shlex.join([PYTHON, '-u', access.ROOT + '/' + SNAPSHOT + '/' + worker.WORKER_NAME,
        '--phase', phase, '--manifest', access.ROOT + '/' + worker.manifest_relative(phase).as_posix(),
        '--run-id', run_id])
    return command + ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare_phase(phase):
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    worker.run_id_prefix(phase)
    failure = json.loads((LOCAL / 'logs/stage1_t7322_terminal_reference_disposition_20261018_r1.json').read_text())
    dependencies = json.loads((LOCAL / 'logs/stage1_t4124_reference_postsolve_preparation_20261017_r2.manifest.json').read_text())
    run_id = worker.run_id_prefix(phase) + time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    target = worker.phase_target(phase)
    if phase == 'midpoint':
        files = dict(worker.ORIGINAL_FILES)
        members = []
        for name in NAMES:
            body = (LOCAL / 'scripts/revision' / name).read_bytes()
            files[SNAPSHOT + '/' + name] = hashlib.sha256(body).hexdigest()
            members.append((SNAPSHOT + '/' + name, body))
    else:
        installed = json.loads((LOCAL / (BASE + '.midpoint.manifest.json')).read_text())
        files, members = installed['files'], []
    manifest = dict(execution_protocol=worker.PROTOCOL, phase=phase, source_task='t4124',
        source_reference_task='t7322', parent_interval=worker.PARENT_INTERVAL, cut=worker.CUT,
        prefix=target['prefix'], interval=target['interval'], requested_node=None, allowed_nodes=list(NODES),
        logical_cpu_list=None, code_snapshot=SNAPSHOT, run_id=run_id, scheduler_task_id=None,
        files=files, scientific_dependencies=dependencies['scientific_dependencies'], failure_provenance=failure)
    if phase != 'midpoint':
        manifest.update(worker.SETTINGS, admission=dependencies['admission'],
            midpoint_acceptance=json.loads((LOCAL / ACCEPTANCE_PATHS['midpoint']).read_text()))
    if phase == 'upper':
        manifest.update(preceding_child_acceptance=json.loads((LOCAL / ACCEPTANCE_PATHS['lower']).read_text()),
            shared_boundary_acceptance=json.loads((LOCAL / ACCEPTANCE_PATHS['shared_boundary']).read_text()))
    # Missing actual midpoint/lower/shared-boundary evidence stops before intent,
    # Session or installation; no later phase is created as a placeholder.
    worker.validate_phase_prerequisites(manifest, phase)
    config = worker.manifest_relative(phase).as_posix()
    members.append((config, json.dumps(manifest, sort_keys=True).encode() + b'\n'))
    save(phase, 'preparation_intent', dict(state='NEW_FIXED_PHASE_PREPARATION_CONSUMED_BEFORE_SESSION',
        phase=phase, run_id=run_id, signature=signature(phase), scientific_execution=False))
    save(phase, 'manifest', manifest)
    items = [(relative, base64.b64encode(body).decode()) for relative, body in members]
    sizes = [(relative, len(body)) for relative, body in members]
    queue = json.loads(access.QUEUE_PATH.read_text())
    if any(task.get('signature') == signature(phase) for task in queue['tasks']):
        raise RuntimeError('this new phase already has an actual Scheduleurm identity')
    save(phase, 'scheduler_before', dict(active=[{key: task.get(key) for key in ('id','status','node','cpu_cores','signature')}
        for task in queue['tasks'] if task.get('project') == 'sensing-compressibility'
        and task.get('status') in ('queued','launching','running','running?')]))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    ready = []
    with access.KeyObservationSession(keys) as session:
        captured = request(session, phase, 'preinstall_target', TARGET_SOURCE, access.ROOT, phase, run_id,
                           target['prefix'], SNAPSHOT, config, '0')
        if captured.get('current_target_existing') != []:
            raise RuntimeError('fixed new phase target already occupied')
        installed = request(session, phase, 'installation', INSTALL_SOURCE,
                            access.ROOT, SNAPSHOT, phase, json.dumps(items))
        if installed != dict(state='NEW_PHASE_MEMBERS_EXCLUSIVELY_INSTALLED_ONLY',
                members=[dict(relative=relative, bytes=size) for relative, size in sizes]):
            raise RuntimeError('exclusive phase source/config installation differs')
        for node in NODES:
            facts = request(session, phase, node, NODE_SOURCE, access.ROOT, node, SNAPSHOT,
                            phase, run_id, json.dumps(sizes), node=node)
            if facts.get('node') != node or facts.get('phase') != phase or facts.get('scientific_execution') is not False:
                raise RuntimeError('new phase resource capture identity differs')
            if facts.get('state') == 'READY_NEW_FIXED_PHASE_RESOURCES_ONLY':
                ready.append(node)
            elif facts.get('state') != 'HELD_NEW_FIXED_PHASE_RESOURCES_ONLY':
                raise RuntimeError('new phase resource capture incomplete')
        if not ready:
            raise RuntimeError('no current measured CPU node ready; stop without queue write')
        captured = request(session, phase, 'postinstall_target', TARGET_SOURCE, access.ROOT, phase,
                           run_id, target['prefix'], SNAPSHOT, config, '1')
        if captured.get('current_target_existing') != []:
            raise RuntimeError('new phase target changed during preparation')
    prepared = dict(state='PREPARED_NEW_FIXED_PHASE_NO_SUBMISSION', phase=phase,
        prefix=target['prefix'], interval=target['interval'], snapshot=SNAPSHOT, source_names=list(NAMES),
        manifest=config, run_id=run_id, command=phase_command(phase, run_id), allowed_nodes=ready,
        signature=signature(phase), scientific_acceptance=False, queue_write_performed=False,
        next_phase_automatically_authorized=False)
    save(phase, 'prepared', prepared)
    return prepared


def submit_phase_once(phase):
    """Only the sole permitted queue write; never opens a Session or next phase."""
    prepared = json.loads((LOCAL / (BASE + '.' + phase + '.prepared.json')).read_text())
    target = worker.phase_target(phase)
    expected = dict(state='PREPARED_NEW_FIXED_PHASE_NO_SUBMISSION', phase=phase,
        prefix=target['prefix'], interval=target['interval'], snapshot=SNAPSHOT,
        source_names=list(NAMES), manifest=worker.manifest_relative(phase).as_posix(), signature=signature(phase))
    nodes, run_id = prepared.get('allowed_nodes', []), prepared.get('run_id', '')
    if (any(prepared.get(key) != value for key, value in expected.items())
            or not nodes or any(node not in NODES for node in nodes)
            or re.fullmatch(worker.run_id_prefix(phase) + r'\d{8}T\d{6}Z', run_id) is None
            or prepared.get('command') != phase_command(phase, run_id)):
        raise RuntimeError('sole queue write must match this exact prepared phase')
    cpu, memory = (1, 1024) if phase == 'midpoint' else (12, 65536)
    save(phase, 'actual_submit_intent', dict(state='SOLE_NEW_FIXED_PHASE_SUBMISSION_CONSUMED_BEFORE_CLI',
        phase=phase, command=prepared['command'], signature=signature(phase), run_id=run_id,
        allowed_nodes=nodes, cpu_cores=cpu, ram_mb=memory, max_auto_retry=0, result_directory_sync=False))
    args = [CLI, 'submit', '--description', 'CPU-only fixed failed-half bisection ' + phase,
        '--cmd', prepared['command'], '--cwd', access.ROOT, '--signature', signature(phase),
        '--project', 'sensing-compressibility', '--cpu', str(cpu), '--ram-mb', str(memory), '--vram', '0',
        '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt',
        '--skip-launch-staging', '--env-spec', 'none']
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
        save(phase, 'submit_result', dict(uncertain=True, stdout=str(exc.stdout), stderr=str(exc.stderr)))
        raise RuntimeError('sole phase queue write uncertain; never replay') from exc
    save(phase, 'submit_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    identities = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(identities) != 1:
        raise RuntimeError('sole new phase task unconfirmed; never replay')
    receipt = dict(state='SUBMITTED_NEW_FIXED_PHASE_ONLY', phase=phase, task_id=identities[0], run_id=run_id,
        prefix=target['prefix'], interval=target['interval'], signature=signature(phase), allowed_nodes=nodes,
        snapshot=SNAPSHOT, scientific_acceptance=False, next_phase_automatically_authorized=False)
    save(phase, 'receipt', receipt)
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('midpoint','lower','upper'))
    phase = parser.parse_args().phase
    code = 2
    try:
        print(json.dumps(prepare_phase(phase), sort_keys=True))
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_FIXED_PHASE_NO_RECONNECT_OR_REPLAY', phase=phase,
                      error_type=type(exc).__name__, error=str(exc))
        try:
            save(phase, 'disposition', report)
        except FileExistsError:
            pass
        print(json.dumps(report, sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    raise SystemExit(code)
