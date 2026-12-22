"""Prepare or submit eleven original-fold fixed-weight layer-dropout tasks once."""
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
import stage1b_all_single_layer_samek_20261020_r2 as single

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
NAME = SCHEMA = 'stage1b_layer_dropout_samek_20261020_r4'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONFIG = LOCAL / ('configs/' + NAME + '.json')
BASE_CONFIG_LOCAL = LOCAL / ('configs/' + single.NAME + '.json')
SNAPSHOT = ROOT + '/code_snapshots/' + NAME
BINDING = SNAPSHOT + '/' + NAME + '.json'
NAMES = (NAME + '.py', NAME + '.json')
PREFIX = 'sensing-compressibility/layer-dropout-samek-20261020-r4/'
ACCEPTANCE = 'logs/stage1b_all_single_layer_samek_scientific_acceptance_20261020_r3.json'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
           MKL_NUM_THREADS='1', PYTHONPATH=SNAPSHOT)
MAX_WIRE_BYTES = 131071

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('layer-dropout install account differs')
snapshot=pathlib.Path(sys.argv[1]);names=json.loads(sys.argv[2]);outputs=json.loads(sys.argv[3]);wire=sys.stdin.buffer.read(131072)
if len(wire)>131071 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('layer-dropout source/output occupied or wire oversized')
members=json.loads(wire)
if [member['name'] for member in members]!=names:raise RuntimeError('layer-dropout new worker/config members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('layer-dropout new member length differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('layer-dropout first source/config copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='LAYER_DROPOUT_WORKER_CONFIG_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot=sys.argv[1:3];members=json.loads(sys.argv[3]);inputs=json.loads(sys.argv[4]);outputs=json.loads(sys.argv[5]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('layer-dropout visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('layer-dropout source-ready record missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes'] or not os.access(path,os.R_OK):raise RuntimeError('layer-dropout new source/config visibility differs')
if not all(pathlib.Path(p).is_file() and os.access(p,os.R_OK) for p in inputs) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('layer-dropout actual dependencies/output differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='LAYER_DROPOUT_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def worker():
    return importlib.import_module(NAME)


def definition():
    config = json.loads(CONFIG.read_text(encoding='utf-8'))
    base = json.loads(BASE_CONFIG_LOCAL.read_text(encoding='utf-8'))
    if (config.get('schema') != SCHEMA or config.get('root') != ROOT or len(config.get('cases', {})) != 11):
        raise RuntimeError('eleven original-fold fixed-weight layer-dropout definitions required')
    worker().validate(config, base)
    return config, base


def accepted_dependencies(config, base):
    value = json.loads((LOCAL / ACCEPTANCE).read_text(encoding='utf-8'))
    if (value.get('state') != 'SCIENTIFICALLY_ACCEPTED_COMPLETE_SAME_K_SINGLE_LAYER_COMPARISONS_ONLY'
            or value.get('main') != 'PASS' or value.get('coordinates') != 54 or value.get('original_files') != 11
            or type(value.get('old_eight_fold_panel')) is not dict or type(value.get('new_three_fold_panel')) is not dict
            or list(config['cases']) != list(base['cases'])):
        raise RuntimeError('named accepted complete single-layer dependency scope differs')
    mapping = []
    for case, original in base['cases'].items():
        item = config['cases'][case]
        keys = ('panel', 'graph_task', 'primary_task', 'control_task', 'view', 'N', 'K', 'rows')
        if any(item.get(key) != original[key] for key in ('graph_task', 'primary_task')):
            raise RuntimeError('layer-dropout must preserve all eleven original graph/main/control/panel bindings')
        mapping.append(dict(case=case, **{key: original[key] for key in keys}))
    if ([item['panel'] for item in mapping] != ['old_eight_fold_followup_separate'] * 8
            + ['new_three_fold_followup_separate'] * 3):
        raise RuntimeError('old-eight and new-three dependency panels must remain separate')
    return dict(record=ACCEPTANCE, state=value['state'], main='PASS', coordinates=54, original_files=11,
                downstream_panels_retained_separately=True, original_case_bindings=mapping)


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
        raise RuntimeError('layer-dropout worker/config stdin batch exceeds128KiB')
    return wire, inventory


def needed_files(config, base):
    module = worker()
    needed = [PYTHON, str(module.BASE_SOURCE), str(module.BASE_CONFIG)]
    for case in config['cases']:
        needed.extend(module.input_paths(config, base, case, single))
    return sorted(set(str(path) for path in needed))


def require_new_family():
    if any((item.get('signature') or '').startswith(PREFIX) or NAMES[0] in (item.get('cmd') or '')
           for item in shared.records.queue_tasks()):
        raise RuntimeError('layer-dropout task family already exists; no duplicate')


def task(case, nodes):
    command = shlex.join(['timeout', '7200s', 'env', *[key + '=' + value for key, value in ENV.items()],
                          PYTHON, '-B', SNAPSHOT + '/' + NAMES[0], '--case', case, '--write'])
    argv = [shared.records.CLI, 'submit', '--description', 'Original-fold fixed-weight main-K layer dropout ' + case,
        '--cmd', command, '--cwd', ROOT, '--signature', PREFIX + case, '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
        '--allow-cpu-training', '--cpu-training-justification',
        'CPU-only every prescribed primary-layer dropout at original weights and main K; fixed held projection, no main refit or selection.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(case=case, signature=PREFIX + case, command=command, argv=argv, allowed_nodes=list(nodes),
                output=ROOT + '/data/' + NAME + '__' + case, cpu_cores=1, ram_mib=4096,
                max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('layer-dropout selected request incomplete; no later action or replay')
    return json.loads(reply.stdout)


def prepare():
    config, base = definition()
    references = accepted_dependencies(config, base)
    require_new_family()
    wire, inventory = source_batch()
    inputs, targets = needed_files(config, base), outputs(config)
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', snapshot=SNAPSHOT, members=inventory,
        outputs=targets, source_bindings=config, base_source_bindings=base, accepted_dependency_reference=references, arrays_read=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        save('installation_intent', dict(state='CONSUMED_BEFORE_INSTALL', snapshot=SNAPSHOT, members=inventory))
        command = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), json.dumps(list(targets.values())),
            environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537), 'layer-dropout install stdout'),
            shared.transport.channel_text(stderr.read(65537), 'layer-dropout install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != (
                'LAYER_DROPOUT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('layer-dropout worker/config installation unconfirmed')
        for node in NODES:
            save('prepared_' + node + '_intent', dict(state='CONSUMED_BEFORE_VISIBILITY', node=node, inputs=inputs, outputs=targets))
            command = shared.transport.python_command(VISIBILITY, node, SNAPSHOT, json.dumps(inventory), json.dumps(inputs),
                json.dumps(list(targets.values())), environment={'PYTHONDONTWRITEBYTECODE': '1'})
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid'), facts.get('arrays_read'),
                    facts.get('scientific_execution')) != ('LAYER_DROPOUT_DEPENDENCIES_VISIBLE_ONLY', node, 1004, 1008, False, False):
                raise RuntimeError('layer-dropout visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no layer-dropout input-visible node has one CPU and4GiB at capture')
    prepared = dict(state='ELEVEN_LAYER_DROPOUT_TASKS_PREPARED_NOT_SUBMITTED',
        tasks=[task(case, ready) for case in config['cases']], source_bindings=config, base_source_bindings=base,
        accepted_dependency_reference=references)
    save('prepared', prepared)
    return dict(state=prepared['state'], tasks=11, allowed_nodes=ready, scientific_execution=False)


def prepared_tasks(prepared, config, base):
    tasks = prepared.get('tasks', [])
    nodes = tasks[0].get('allowed_nodes', []) if tasks else []
    if (prepared.get('state') != 'ELEVEN_LAYER_DROPOUT_TASKS_PREPARED_NOT_SUBMITTED'
            or prepared.get('source_bindings') != config or prepared.get('base_source_bindings') != base
            or not nodes or len(set(nodes)) != len(nodes) or any(node not in NODES for node in nodes)
            or tasks != [task(case, nodes) for case in config['cases']]):
        raise RuntimeError('exact eleven original-fold prepared layer-dropout tasks required')
    return tasks


def submit():
    config, base = definition()
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    tasks = prepared_tasks(prepared, config, base)
    require_new_family()
    save('submission_phase_intent', dict(state='CONSUMED_BEFORE_SOLE_SUBMISSIONS', cases=list(config['cases'])))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(shared.records.STATE),
        SCHEDULEURM_NODES_FILE=str(shared.records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    receipts = []
    for item in tasks:
        label = 'submission_' + item['case']
        save(label + '_intent', dict(item, state='SOLE_LAYER_DROPOUT_TASK_CONSUMED_BEFORE_CLI'))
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
            raise RuntimeError('layer-dropout CLI launch/capture uncertain; no replay or later action') from exc
        save(label + '_result', dict(returncode=code, uncertain=uncertain, stdout=stdout, stderr=stderr))
        ids = re.findall(r'submitted (t\d+)', stdout, re.IGNORECASE)
        if uncertain or code or stderr or len(stdout.encode()) > 16384 or len(ids) != 1:
            raise RuntimeError('sole layer-dropout queue outcome uncertain or unconfirmed; no replay')
        receipt = dict(item, state='LAYER_DROPOUT_TASK_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
        save(label + '_receipt', receipt)
        receipts.append(receipt)
    save('receipts', receipts)
    return dict(state='ELEVEN_LAYER_DROPOUT_TASKS_SUBMITTED_ONLY', task_ids=[row['task_id'] for row in receipts], scientific_acceptance=False)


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
        report = dict(state='HOLD_LAYER_DROPOUT_NO_LATER_ACTION_OR_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
