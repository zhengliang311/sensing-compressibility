"""Prepare or submit one seq17 replacement-tree scalar comparison once."""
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
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
NAME = SCHEMA = 'stage1_v10k_seq17_replacement_tree_scalar_20261020_r3'
ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007'
SNAPSHOT = ROOT + '/code_snapshots/' + NAME
BINDING = SNAPSHOT + '/' + NAME + '.json'
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
OLD_COMPARISON = ROOT + '/code_snapshots/stage1_v10k_parent_reconciliation_scheduleurm_20261020_r1/stage1_v10k_postpilot_parent_comparison_20261007.py'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONFIG = LOCAL / ('configs/' + NAME + '.json')
OUTPUT = ROOT + '/logs/' + NAME
NAMES = (NAME + '.py', NAME + '.json')
NODES = records.NODES
SIGNATURE = 'sensing-compressibility/v10k-seq17-replacement-tree-20261020-r3'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
           MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1')
MAX_WIRE_BYTES = 131071

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('seq17 install account differs')
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);output=pathlib.Path(sys.argv[3]);wire=sys.stdin.buffer.read(131072)
if len(wire)>131071 or snapshot.exists() or output.exists():raise RuntimeError('seq17 new source/output occupied or wire oversized')
members=json.loads(wire)
if [member['name'] for member in members]!=names:raise RuntimeError('seq17 new worker/config members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('seq17 new member length differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('seq17 first source/config copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='SEQ17_NEW_WORKER_CONFIG_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot,output,python,oldcore=sys.argv[1:6];members=json.loads(sys.argv[6]);inputs=json.loads(sys.argv[7]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq17 visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('seq17 source-ready record missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=member['bytes']:raise RuntimeError('seq17 new source/config visibility differs')
for name in (python,oldcore):
    path=pathlib.Path(name)
    if not path.is_file() or not os.access(path,os.R_OK):raise RuntimeError('seq17 existing runtime/comparison source not visible')
if not os.access(python,os.X_OK):raise RuntimeError('seq17 original Python not executable')
observed=[]
for role,record in inputs.items():
    path=pathlib.Path(record['path'])
    if not path.is_file() or not os.access(path,os.R_OK):raise RuntimeError('seq17 original scalar file not visible: '+role)
    size=path.stat().st_size
    if not 0<size<=record['max_bytes']:raise RuntimeError('seq17 original scalar file size outside bound: '+role)
    if 'existing_observed_size' in record and size!=record['existing_observed_size']:raise RuntimeError('seq17 fixed known original scalar size differs: '+role)
    observed.append(dict(role=role,path=record['path'],bytes=size,max_bytes=record['max_bytes']))
if pathlib.Path(output).exists():raise RuntimeError('seq17 new comparison output occupied')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='SEQ17_SCALAR_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,inputs=observed,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=1048576 and affinity>=1,capacity_reserved=False,arrays_read=False,old_input_hashes_recomputed=False,runtime_reimported=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def load(label):
    return json.loads(Path(str(BASE) + '.' + label + '.json').read_text(encoding='utf-8'))


def definition():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if (config.get('schema') != SCHEMA or config.get('root') != ROOT or config.get('sequence') != 17
            or len(config.get('files', {})) != 10):
        raise RuntimeError('actual seq17 ten-file scalar comparison binding required')
    return config


def worker():
    return importlib.import_module(NAME)


def require_new_family():
    if any(item.get('signature') == SIGNATURE or NAMES[0] in (item.get('cmd') or '') for item in records.queue_tasks()):
        raise RuntimeError('seq17 comparison family already has an actual task; no duplicate')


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
        raise RuntimeError('seq17 new worker/config stdin batch exceeds128KiB')
    return wire, inventory


def task(nodes):
    command = shlex.join(['timeout', '300s', 'env', *[key + '=' + value for key, value in ENV.items()],
                          PYTHON, '-B', SNAPSHOT + '/' + NAMES[0], '--write'])
    argv = [records.CLI, 'submit', '--description', 'V10k seq17 accepted-leaf replacement-tree scalar comparison',
        '--cmd', command, '--cwd', ROOT, '--signature', SIGNATURE, '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '1024', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allow-cpu-training',
        '--cpu-training-justification', 'CPU-only fixed original scalar eigenvalue/modal comparison; no eigensolve or residual recomputation.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(sequence=17, signature=SIGNATURE, command=command, argv=argv, allowed_nodes=list(nodes),
                output=OUTPUT, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('seq17 selected request incomplete; no later action or replay')
    return json.loads(reply.stdout)


def prepare():
    config = definition()
    require_new_family()
    wire, inventory = source_batch()
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', snapshot=SNAPSHOT, members=inventory,
        output=OUTPUT, source_binding=config, arrays_read=False, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with KeyObservationSession(keys) as session:
        save('installation_intent', dict(state='CONSUMED_BEFORE_INSTALL', snapshot=SNAPSHOT, members=inventory))
        command = transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT,
                                           environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), 'seq17 install stdout'),
            transport.channel_text(stderr.read(65537), 'seq17 install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != (
                'SEQ17_NEW_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('seq17 worker/config installation unconfirmed')
        for node in NODES:
            save('prepared_' + node + '_intent', dict(state='CONSUMED_BEFORE_VISIBILITY', node=node, output=OUTPUT))
            command = transport.python_command(VISIBILITY, node, SNAPSHOT, OUTPUT, PYTHON, OLD_COMPARISON,
                json.dumps(inventory), json.dumps(config['files']), environment={'PYTHONDONTWRITEBYTECODE': '1'})
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            observed = facts.get('inputs', [])
            if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != (
                    'SEQ17_SCALAR_DEPENDENCIES_VISIBLE_ONLY', node, 1004, 1008)
                    or any(facts.get(key) is not False for key in
                        ('arrays_read', 'old_input_hashes_recomputed', 'runtime_reimported', 'scientific_execution'))
                    or len(observed) != 10 or {row.get('role') for row in observed} != set(config['files'])
                    or any(row.get('path') != config['files'][row['role']]['path']
                        or row.get('max_bytes') != config['files'][row['role']]['max_bytes']
                        or type(row.get('bytes')) is not int or not 0 < row['bytes'] <= row['max_bytes']
                        or ('existing_observed_size' in config['files'][row['role']]
                            and row['bytes'] != config['files'][row['role']]['existing_observed_size']) for row in observed)):
                raise RuntimeError('seq17 scalar metadata visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no scalar-input-visible CPU node has one CPU and1GiB at capture')
    prepared = dict(state='SEQ17_COMPARISON_PREPARED_NOT_SUBMITTED', tasks=[task(ready)], source_binding=config,
                    arrays_read=False, original_runtime_reused=True, capacity_reserved=False)
    save('prepared', prepared)
    return dict(state=prepared['state'], tasks=1, allowed_nodes=ready, scientific_execution=False)


def prepared_task(prepared, config):
    tasks = prepared.get('tasks', [])
    nodes = tasks[0].get('allowed_nodes', []) if len(tasks) == 1 else []
    if (prepared.get('state') != 'SEQ17_COMPARISON_PREPARED_NOT_SUBMITTED' or prepared.get('source_binding') != config
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or tasks != [task(nodes)]):
        raise RuntimeError('exact sole prepared seq17 comparison task required')
    return tasks[0]


def submit():
    config = definition()
    item = prepared_task(load('prepared'), config)
    require_new_family()
    save('submission_intent', dict(item, state='SOLE_SEQ17_TASK_CONSUMED_BEFORE_CLI'))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
        SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(item['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('seq17 queue outcome uncertain; no replay or later action') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(ids) != 1:
        raise RuntimeError('sole seq17 queue outcome unconfirmed; no replay')
    receipt = dict(item, state='SEQ17_COMPARISON_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', receipt)
    save('receipts', [receipt])
    return dict(state='SEQ17_COMPARISON_SUBMITTED_ONLY', task_id=ids[0], scientific_acceptance=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit'))
    args = parser.parse_args(argv)
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        report = prepare() if args.phase == 'prepare' else submit()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_SEQ17_NO_LATER_ACTION_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
