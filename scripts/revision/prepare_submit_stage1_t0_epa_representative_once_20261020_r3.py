"""Prepare or submit four frozen EPA supra--node representative shards once."""
import argparse
import ast
import base64
import importlib
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
NAME = SCHEMA = 'stage1_t0_epa_representative_20261020_r3'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONFIG = LOCAL / 'configs/stage1_t0_epa_representative_frozen_20261020_r3.json'
SNAPSHOT = ROOT + '/code_snapshots/' + NAME
BINDING = SNAPSHOT + '/' + NAME + '.json'
NAMES = (NAME + '.py', NAME + '.json')
PREFIX = 'sensing-compressibility/t0-epa-representative-20261020-r3/'
OMEGAS = (0.0, 0.001, 1.0, 100.0)
INDICES = tuple(range(4))
MAX_WIRE_BYTES = 131071
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='2', OPENBLAS_NUM_THREADS='2', MKL_NUM_THREADS='2')

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('T0 EPA install account differs')
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(131072)
if len(wire)>131071 or snapshot.exists() or any(pathlib.Path(path).exists() for path in outputs):raise RuntimeError('T0 EPA new source/output occupied or wire oversized')
members=json.loads(wire)
if [member['name'] for member in members]!=names:raise RuntimeError('T0 EPA new worker/config members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('T0 EPA new member length differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('T0 EPA first source/config copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='T0_EPA_WORKER_CONFIG_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot,python=sys.argv[1:4];members=json.loads(sys.argv[4]);inputs=json.loads(sys.argv[5]);outputs=json.loads(sys.argv[6]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('T0 EPA visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('T0 EPA source-ready record missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=member['bytes']:raise RuntimeError('T0 EPA new source/config visibility differs')
observed=[]
for name in inputs:
    path=pathlib.Path(name)
    if not path.is_file() or not os.access(path,os.R_OK):raise RuntimeError('T0 EPA original dependency not visible: '+name)
    size=path.stat().st_size
    if size<=0:raise RuntimeError('T0 EPA original dependency empty: '+name)
    observed.append(dict(path=name,bytes=size))
if not os.access(python,os.X_OK) or any(pathlib.Path(path).exists() for path in outputs):raise RuntimeError('T0 EPA original executable/output differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='T0_EPA_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=2,arrays_read=False,old_input_hashes_recomputed=False,runtime_reimported=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def worker():
    return importlib.import_module(NAME)


def definition():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    worker().validate(config)
    computation = config['computation']
    if (computation['omega_indices'] != list(INDICES) or computation['natural_shards'] != 4
            or computation['supra_eigh_per_shard'] != 61 or computation['total_new_supra_eigh'] != 244
            or (computation['cpu'], computation['ram_mib'], computation['blas_threads'], computation['timeout_seconds'])
                != (2, 4096, 2, 7200)):
        raise RuntimeError('four frozen EPA omega shards with original candidate resources required')
    return config


def outputs():
    return {str(index): ROOT + '/data/' + NAME + '__omega' + str(index) for index in INDICES}


def source_batch():
    members, inventory = [], []
    for name, path in ((NAMES[0], LOCAL / 'scripts/revision' / NAMES[0]), (NAMES[1], CONFIG)):
        body = path.read_bytes()
        if name.endswith('.py'):
            ast.parse(body, filename=name, feature_version=(3, 10))
        inventory.append(dict(name=name, bytes=len(body)))
        members.append(dict(name=name, bytes=len(body), payload_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(members).encode('ascii')
    if len(wire) > MAX_WIRE_BYTES:
        raise RuntimeError('T0 EPA new worker/config stdin batch exceeds128KiB')
    return wire, inventory


def needed_files(config):
    return sorted(set(worker().input_paths(config)))


def require_new_family():
    if any((item.get('signature') or '').startswith(PREFIX) or NAMES[0] in (item.get('cmd') or '')
           for item in shared.records.queue_tasks()):
        raise RuntimeError('T0 EPA shard family already has an actual task; no duplicate')


def task(index, nodes):
    if type(index) is not int or index not in INDICES:
        raise ValueError('only four frozen omega indices are supported')
    command = shlex.join(['timeout', '7200s', 'env', *[key + '=' + value for key, value in ENV.items()],
                          PYTHON, '-B', SNAPSHOT + '/' + NAMES[0], '--omega-index', str(index), '--write'])
    argv = [shared.records.CLI, 'submit', '--description', 'EPA81 frozen supra-node comparison omega-index' + str(index),
        '--cmd', command, '--cwd', ROOT, '--signature', PREFIX + str(index), '--project', 'sensing-compressibility',
        '--cpu', '2', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
        '--allow-cpu-training', '--cpu-training-justification',
        'CPU-only one frozen omega shard:60 path-reflection representatives and one full replica; saved node basis, no graph fit or node eigensolve.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(omega_index=index, omega=OMEGAS[index], signature=PREFIX + str(index), command=command, argv=argv,
        allowed_nodes=list(nodes), output=outputs()[str(index)], cpu_cores=2, ram_mib=4096,
        max_auto_retry=0, result_sync=False, new_supra_eigensolves=61)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('T0 EPA selected request incomplete; no later action or replay')
    return json.loads(reply.stdout)


def prepare():
    config = definition()
    require_new_family()
    wire, inventory = source_batch()
    inputs, targets = needed_files(config), outputs()
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', snapshot=SNAPSHOT, members=inventory,
        outputs=targets, source_bindings=config, arrays_read=False, old_science_revalidated=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        save('installation_intent', dict(state='CONSUMED_BEFORE_INSTALL', snapshot=SNAPSHOT, members=inventory))
        command = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps(list(targets.values())),
            environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537), 'T0 EPA install stdout'),
            shared.transport.channel_text(stderr.read(65537), 'T0 EPA install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != (
                'T0_EPA_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('T0 EPA new worker/config installation unconfirmed')
        for node in NODES:
            save('prepared_' + node + '_intent', dict(state='CONSUMED_BEFORE_VISIBILITY', node=node, inputs=inputs, outputs=targets))
            command = shared.transport.python_command(VISIBILITY, node, SNAPSHOT, PYTHON, json.dumps(inventory),
                json.dumps(inputs), json.dumps(list(targets.values())), environment={'PYTHONDONTWRITEBYTECODE': '1'})
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            observed = facts.get('inputs', [])
            if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != (
                    'T0_EPA_DEPENDENCIES_VISIBLE_ONLY', node, 1004, 1008)
                    or any(facts.get(key) is not False for key in
                        ('arrays_read', 'old_input_hashes_recomputed', 'runtime_reimported', 'scientific_execution'))
                    or [row.get('path') for row in observed] != inputs
                    or any(type(row.get('bytes')) is not int or row['bytes'] <= 0 for row in observed)):
                raise RuntimeError('T0 EPA dependency visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no T0 EPA input-visible node has two CPUs and4GiB at capture')
    prepared = dict(state='FOUR_T0_EPA_SHARDS_PREPARED_NOT_SUBMITTED',
        tasks=[task(index, ready) for index in INDICES], source_bindings=config)
    save('prepared', prepared)
    return dict(state=prepared['state'], tasks=4, allowed_nodes=ready, scientific_execution=False)


def prepared_tasks(prepared, config):
    tasks = prepared.get('tasks', [])
    nodes = tasks[0].get('allowed_nodes', []) if tasks else []
    if (prepared.get('state') != 'FOUR_T0_EPA_SHARDS_PREPARED_NOT_SUBMITTED' or prepared.get('source_bindings') != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or tasks != [task(index, nodes) for index in INDICES]):
        raise RuntimeError('exact four frozen EPA omega tasks required')
    return tasks


def submit():
    config = definition()
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    tasks = prepared_tasks(prepared, config)
    require_new_family()
    save('submission_phase_intent', dict(state='CONSUMED_BEFORE_SOLE_SUBMISSIONS', omega_indices=list(INDICES)))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE),
        SCHEDULEURM_NODES_FILE=str(shared.records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = 'submission_omega' + str(item['omega_index'])
        save(label + '_intent', dict(item, state='SOLE_T0_EPA_SHARD_CONSUMED_BEFORE_CLI'))
        stdout_path = Path(str(BASE) + '.' + label + '.stdout.txt')
        stderr_path = Path(str(BASE) + '.' + label + '.stderr.txt')
        code, uncertain = None, False
        try:
            with stdout_path.open('xb') as out, stderr_path.open('xb') as err:
                process = subprocess.Popen(item['argv'], cwd=LOCAL, env=environment, stdout=out, stderr=err,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                try:
                    code = process.wait(timeout=60)
                except subprocess.TimeoutExpired:
                    uncertain = True
                    try:
                        process.kill()
                    except OSError:
                        pass
                    try:
                        code = process.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        pass
            with stdout_path.open('rb') as stream:
                stdout = stream.read(16385).decode('utf-8')
            with stderr_path.open('rb') as stream:
                stderr = stream.read(16385).decode('utf-8')
        except Exception as exc:
            save(label + '_result', dict(uncertain=True, error_type=type(exc).__name__, error=str(exc)))
            raise RuntimeError('T0 EPA CLI launch/capture uncertain; no replay or later action') from exc
        save(label + '_result', dict(returncode=code, uncertain=uncertain, stdout=stdout, stderr=stderr))
        ids = re.findall(r'submitted (t\d+)', stdout, re.IGNORECASE)
        if uncertain or code or stderr or len(stdout.encode()) > 16384 or len(ids) != 1:
            raise RuntimeError('sole T0 EPA queue outcome uncertain or unconfirmed; no replay')
        receipt = dict(item, state='T0_EPA_SHARD_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
        save(label + '_receipt', receipt)
        receipts.append(receipt)
    save('receipts', receipts)
    return dict(state='FOUR_T0_EPA_SHARDS_SUBMITTED_ONLY', task_ids=[row['task_id'] for row in receipts], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit'))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        report = prepare() if args.phase == 'prepare' else submit()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_T0_EPA_NO_LATER_ACTION_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
