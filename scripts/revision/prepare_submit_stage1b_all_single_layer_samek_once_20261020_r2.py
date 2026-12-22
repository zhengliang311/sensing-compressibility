"""Prepare or submit the eleven original-fold same-K single-layer tasks once."""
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
NAME = SCHEMA = 'stage1b_all_single_layer_samek_20261020_r2'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONFIG = LOCAL / ('configs/' + NAME + '.json')
SNAPSHOT = ROOT + '/code_snapshots/' + NAME
BINDING = SNAPSHOT + '/' + NAME + '.json'
NAMES = (NAME + '.py', NAME + '.json')
PREFIX = 'sensing-compressibility/all-single-layer-samek-20261020-r2/'
OLD_SOURCES = (
    ROOT + '/code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py',
    ROOT + '/code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision/stage2_actionable_node_bandwidth.py',
)
ACCEPTANCES = (
    ('old_eight_fold_followup_separate', 'logs/stage1b_fixed_basis_paired_controls_scientific_acceptance_20261019_r1.json',
     'SCIENTIFICALLY_ACCEPTED_EIGHT_EXPLORATORY_TRAINING_INTERNAL_PAIRED_CONTROLS_ONLY', 'tasks'),
    ('new_three_fold_followup_separate', 'logs/stage1b_pems_tamu_matched_controls_scientific_acceptance_20261020_r1.json',
     'SCIENTIFICALLY_ACCEPTED_NEW_THREE_FOLD_MATCHED_CONTROLS_ONLY', 'accepted_task_ids'),
)
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
           MKL_NUM_THREADS='1', PYTHONPATH=SNAPSHOT)
MAX_WIRE_BYTES = 131071

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('single-layer install account differs')
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(131072)
if len(wire)>131071 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('single-layer source/output occupied or wire oversized')
members=json.loads(wire)
if [m['name'] for m in members]!=names:raise RuntimeError('single-layer worker/config members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('single-layer new member length differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('single-layer first source/config copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='SINGLE_LAYER_WORKER_CONFIG_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot=sys.argv[1:3];members=json.loads(sys.argv[3]);inputs=json.loads(sys.argv[4]);outputs=json.loads(sys.argv[5]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('single-layer visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('single-layer source-ready record missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes'] or not os.access(path,os.R_OK):raise RuntimeError('single-layer new source/config visibility differs')
if not all(pathlib.Path(p).is_file() and os.access(p,os.R_OK) for p in inputs) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('single-layer actual dependencies/output differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='SINGLE_LAYER_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def definition():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    if (config.get('schema') != SCHEMA or config.get('root') != ROOT
            or len(config.get('cases', {})) != 11):
        raise RuntimeError('eleven original-fold single-layer definitions required')
    return config


def worker():
    return importlib.import_module(NAME)


def accepted_dependencies(config):
    references = []
    for panel, relative, state, key in ACCEPTANCES:
        value = json.loads((LOCAL / relative).read_text(encoding='utf-8'))
        tasks = [item['control_task'] for item in config['cases'].values() if item['panel'] == panel]
        if (value.get('state') != state or value.get(key) != tasks
                or (panel == 'new_three_fold_followup_separate' and value.get('independent_review_passed') is not True)):
            raise RuntimeError('named accepted control dependency mapping differs')
        references.append(dict(panel=panel, record=relative, state=state, task_ids=tasks))
    return references


def outputs(config):
    return {case: ROOT + '/data/' + NAME + '__' + case for case in config['cases']}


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
        raise RuntimeError('new worker/config stdin batch exceeds128KiB')
    return wire, inventory


def needed_files(config):
    module = worker()
    needed = [PYTHON, *OLD_SOURCES]
    for case in config['cases']:
        needed.extend(module.input_paths(config, case))
    return sorted(set(str(path) for path in needed))


def require_new_family():
    if any((item.get('signature') or '').startswith(PREFIX) or NAMES[0] in (item.get('cmd') or '')
           for item in shared.records.queue_tasks()):
        raise RuntimeError('single-layer task family already exists; no duplicate')


def task(case, nodes):
    command = shlex.join(['timeout', '7200s', 'env', *[key + '=' + value for key, value in ENV.items()],
                          PYTHON, '-B', SNAPSHOT + '/' + NAMES[0], '--case', case, '--write'])
    argv = [shared.records.CLI, 'submit', '--description', 'Original-fold all primary single layers at main K ' + case,
            '--cmd', command, '--cwd', ROOT, '--signature', PREFIX + case, '--project', 'sensing-compressibility',
            '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
            '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
            '--allow-cpu-training', '--cpu-training-justification',
            'CPU-only original training-fold single-layer eigenspaces at the accepted main K; fixed held projection, no tuning.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(case=case, signature=PREFIX + case, command=command, argv=argv, allowed_nodes=list(nodes),
                output=ROOT + '/data/' + NAME + '__' + case, cpu_cores=1, ram_mib=4096,
                max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('single-layer selected request incomplete; no later action or replay')
    return json.loads(reply.stdout)


def prepare():
    config = definition()
    references = accepted_dependencies(config)
    require_new_family()
    wire, inventory = source_batch()
    inputs, targets = needed_files(config), outputs(config)
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', snapshot=SNAPSHOT, members=inventory,
         outputs=targets, source_bindings=config, accepted_dependency_references=references, arrays_read=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        save('installation_intent', dict(state='CONSUMED_BEFORE_INSTALL', snapshot=SNAPSHOT, members=inventory))
        command = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps(list(targets.values())),
                                                   environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537), 'single-layer install stdout'),
            shared.transport.channel_text(stderr.read(65537), 'single-layer install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != (
                'SINGLE_LAYER_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('single-layer worker/config installation unconfirmed')
        for node in NODES:
            save('prepared_' + node + '_intent', dict(state='CONSUMED_BEFORE_VISIBILITY', node=node,
                 inputs=inputs, outputs=targets))
            command = shared.transport.python_command(VISIBILITY, node, SNAPSHOT, json.dumps(inventory),
                json.dumps(inputs), json.dumps(list(targets.values())), environment={'PYTHONDONTWRITEBYTECODE': '1'})
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid'), facts.get('arrays_read'),
                    facts.get('scientific_execution')) != ('SINGLE_LAYER_DEPENDENCIES_VISIBLE_ONLY', node, 1004, 1008, False, False):
                raise RuntimeError('single-layer visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no input-visible node has one CPU and4GiB at capture')
    prepared = dict(state='ELEVEN_SINGLE_LAYER_TASKS_PREPARED_NOT_SUBMITTED',
        tasks=[task(case, ready) for case in config['cases']], source_bindings=config,
        accepted_dependency_references=references)
    save('prepared', prepared)
    return dict(state=prepared['state'], tasks=11, allowed_nodes=ready, scientific_execution=False)


def prepared_tasks(prepared, config):
    tasks = prepared.get('tasks', [])
    nodes = tasks[0].get('allowed_nodes', []) if tasks else []
    if (prepared.get('state') != 'ELEVEN_SINGLE_LAYER_TASKS_PREPARED_NOT_SUBMITTED'
            or prepared.get('source_bindings') != config or not nodes or len(set(nodes)) != len(nodes)
            or any(node not in NODES for node in nodes)
            or tasks != [task(case, nodes) for case in config['cases']]):
        raise RuntimeError('exact eleven original-fold prepared tasks required')
    return tasks


def submit():
    config = definition()
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    tasks = prepared_tasks(prepared, config)
    require_new_family()
    save('submission_phase_intent', dict(state='CONSUMED_BEFORE_SOLE_SUBMISSIONS', cases=list(config['cases'])))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE),
        SCHEDULEURM_NODES_FILE=str(shared.records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = 'submission_' + item['case']
        save(label + '_intent', dict(item, state='SOLE_SINGLE_LAYER_TASK_CONSUMED_BEFORE_CLI'))
        try:
            reply = subprocess.run(item['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + '_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError('single-layer queue outcome uncertain; no replay or later action') from exc
        save(label + '_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
        if reply.returncode or len(ids) != 1:
            raise RuntimeError('sole single-layer queue outcome unconfirmed; no replay')
        receipt = dict(item, state='SINGLE_LAYER_TASK_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
        save(label + '_receipt', receipt)
        receipts.append(receipt)
    save('receipts', receipts)
    return dict(state='ELEVEN_SINGLE_LAYER_TASKS_SUBMITTED_ONLY', task_ids=[r['task_id'] for r in receipts], scientific_acceptance=False)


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
        report = dict(state='HOLD_SINGLE_LAYER_NO_LATER_ACTION_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
