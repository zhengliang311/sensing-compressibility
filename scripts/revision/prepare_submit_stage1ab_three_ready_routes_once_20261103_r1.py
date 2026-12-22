"""Fixed six EPA controls, one L2 guidance and one seq20 comparison; no retries."""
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
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_midpoint_scalar_once_20261023_r1 as retained
from readback_tamu_neutral_export_once_20261028_r1 import SOURCE as SMALL_SOURCE

LOCAL, access, records = retained.LOCAL, retained.access, retained.records
NAME = 'stage1ab_three_ready_routes_20261103_r1'
BASE = LOCAL / ('logs/' + NAME)
FAMILIES = {
    'controls': 'stage1b_epa_88101_six_matched_controls_20261103_r1',
    'guidance': 'stage1b_epa_88101_l2_training_guidance_20261103_r1',
    'seq20': 'stage1_v10k_seq20_replacement_tree_scalar_20261103_r1',
}
REVIEWS = {
    'controls': 'logs/stage1b_epa_88101_six_matched_controls_source_independent_review_20261103_r2.json',
    'guidance': 'logs/stage1b_epa_88101_l2_training_guidance_source_independent_review_20261103_r1.json',
    'seq20': 'logs/stage1_v10k_seq20_replacement_tree_scalar_source_independent_review_20261103_r1.json',
}
CONTROLLER_REVIEW = 'logs/stage1ab_three_ready_routes_controller_independent_review_20261103_r1.json'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1')
INSTALL = retained.INSTALL
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python,case=sys.argv[1:6];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[6]);inputs=json.loads(sys.argv[7]);ram=int(sys.argv[8])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new successor actual node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in members):raise RuntimeError('new successor source visibility differs')
rows=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and (os.access(path,os.X_OK) if row.get('kind')=='runtime' else 0<size<=row['max_bytes']) and ('existing_observed_size' not in row or size==row['existing_observed_size'])
 rows.append(dict(role=role,path=row['path'],bytes=size,ready=bool(ready)))
if not all(r['ready'] for r in rows) or pathlib.Path(output).exists():raise RuntimeError('new successor actual dependency absent or output occupied')
spec=importlib.util.spec_from_file_location('new_successor_binding',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);sys.modules[spec.name]=worker;spec.loader.exec_module(worker)
with (snapshot/members[1]['name']).open(encoding='utf-8') as stream:binding=json.load(stream)
if binding!=worker.binding_definition():raise RuntimeError('new successor installed config differs')
if hasattr(worker,'load_math'):worker.load_math()
import numpy,scipy
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or (sys.version.split()[0],numpy.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1'):raise RuntimeError('accepted original numerical environment differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0));load=os.getloadavg()[0]
print(json.dumps(dict(state='NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node=node,uid=1004,gid=1008,case=case,inputs=rows,
 runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__),mem_available_kib=memory,
 affinity_cpu_count=affinity,load1m=load,captured_epoch=time.time(),resource_ready=memory>=ram*1024 and affinity>=1 and load<=affinity-1,
 arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def module(family):
    return importlib.import_module(FAMILIES[family])


def require_reviews(family):
    review = read(REVIEWS[family]); stem = FAMILIES[family]
    if (review.get('independent') != 'PASS' or review.get('reviewed_worker') != 'scripts/revision/' + stem + '.py'
            or review.get('reviewed_config') != 'configs/' + stem + '.json'):
        raise RuntimeError('actual independent new worker/config review required')
    if read(CONTROLLER_REVIEW).get('independent') != 'PASS':
        raise RuntimeError('actual independent fixed controller review required')
    worker = module(family); config = read('configs/' + stem + '.json')
    if config != worker.binding_definition():
        raise RuntimeError('new fixed successor binding differs')
    return worker, config


def members(family):
    stem = FAMILIES[family]; values = []
    for directory, suffix in (('scripts/revision', '.py'), ('configs', '.json')):
        body = (LOCAL / directory / (stem + suffix)).read_bytes()
        if suffix == '.py': ast.parse(body, filename=stem + suffix, feature_version=(3, 10))
        values.append(dict(name=stem + suffix, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new worker/config source wire exceeds original64KiB')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def keys():
    return {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected successor request incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepare(family):
    worker, _ = require_reviews(family); wire, inventory = members(family)
    save(family + '.installation_intent', dict(state='CONSUMED_BEFORE_NEW_SOURCE_INSTALL_ONLY', members=inventory, scientific_execution=False))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(INSTALL, worker.SNAPSHOT.as_posix(), json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new successor installation stdout'),
            access.transport.channel_text(stderr.read(65537), 'new successor installation stderr'), stdout.channel.recv_exit_status())
        value = retain(family + '.installation_result', reply, session.selected_gateway)
        if (value.get('state'), value.get('members'), value.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('new successor source installation unconfirmed')
    report = dict(state='NEW_SUCCESSOR_SOURCE_INSTALLED_ONLY', family=family, members=inventory, scientific_execution=False)
    save(family + '.prepared', report); return report


def descriptor(family, case, node):
    worker = module(family)
    if node not in worker.NODES or (family == 'controls' and case not in worker.CASES) or (family != 'controls' and case != family):
        raise ValueError('one fixed scientific successor and approved CPU node required')
    config = worker.binding_definition(); resources = config['execution']
    arguments = ['--case', case] if family == 'controls' else []
    command = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env', *[k + '=' + v for k, v in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), *arguments, '--write'])
    output = worker.specification(case)['output'] if family == 'controls' else worker.OUTPUT.as_posix()
    return dict(family=family, case=case, command=command, cwd=worker.ROOT.as_posix(), signature='sensing-compressibility/' + worker.NAME + '/' + case,
        output=output, node=node, cpu_cores=resources['cpu_cores'], ram_mib=resources['ram_mib'], max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    label = item['family'] + '.' + item['case']
    if Path(str(BASE) + '.' + label + '.submission_intent.json').exists(): raise RuntimeError('successor opportunity already consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()): raise RuntimeError('successor task already exists')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('successor task archived; no replay')


def submit(family, case, node):
    worker, _ = require_reviews(family); item = descriptor(family, case, node); require_unattempted(item)
    _, inventory = members(family)
    if read(Path(str(BASE) + '.' + family + '.prepared.json').relative_to(LOCAL)) != dict(state='NEW_SUCCESSOR_SOURCE_INSTALLED_ONLY', family=family, members=inventory, scientific_execution=False):
        raise RuntimeError('confirmed original new-source installation required')
    label = family + '.' + case
    inputs = worker.source_inputs(case) if family == 'controls' else worker.source_inputs()
    save(label + '.submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION'))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'], worker.PYTHON.as_posix(), case,
            json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=ENV)
        facts = retain(label + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
        if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False or facts.get('scientific_execution') is not False
                or not 0 <= time.time() - facts.get('captured_epoch', 0) <= 120
                or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
                or {r.get('role') for r in facts.get('inputs', [])} != set(inputs)
                or len(facts['inputs']) != len(inputs) or any(r.get('ready') is not True or r.get('path') != inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('actual new successor input/runtime/resource admission incomplete')
    save(label + '.fresh_workorder', dict(item, captured_epoch=facts['captured_epoch']))
    argv = [records.CLI, 'submit', '--description', 'Sensing fixed scientific successor ' + family + ' ' + case,
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', str(item['cpu_cores']), '--ram-mb', str(item['ram_mib']), '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'Fixed accepted scientific inputs reused for a new control, complete ranking or scalar relationship only; no retraining, future inputs or repeated accepted computation.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(label + '.submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole successor CLI uncertain; no replay') from exc
    save(label + '.submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError('sole successor CLI outcome unconfirmed')
    row = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'], ram_mb=item['ram_mib'], allowed_nodes=[node], max_auto_retry=0)
    if any(row.get(k) != v for k, v in expected.items()): raise RuntimeError('actual successor queue binding differs')
    report = dict(item, state='NEW_SUCCESSOR_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save(label + '.submission_receipt', report); return report


def collect(family, case):
    worker, _ = require_reviews(family); label = family + '.' + case
    receipt = read(Path(str(BASE) + '.' + label + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(family, case, receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_SUCCESSOR_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False): raise RuntimeError('new successor receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(k) != v for k, v in expected.items()): raise RuntimeError('new terminal successor actual identity differs')
    if task.get('status') not in ('done', 'failed'): return dict(state='NEW_SUCCESSOR_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'): raise RuntimeError('original task terminal identity/exit/token missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save(label + '.readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'], expected=wanted))
    with access.KeyObservationSession(keys()) as session:
        command = access.transport.python_command(SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'], task['exit_status_token'],
            task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        value = retain(label + '.readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True): raise RuntimeError('original exit/result binding differs')
    if task['exit_code']:
        save(label + '.failure', value); raise RuntimeError('new successor original task failed; original small log retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('new successor small result bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k, v in wanted.items()): raise RuntimeError('new successor original small-result identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals') / family / case
    destination.mkdir(parents=True)
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first small result copy differs')
    report = dict(state='NEW_SUCCESSOR_ORIGINAL_FIRST_COPIED_PENDING_FOCUSED_ACCEPTANCE', task_id=task['id'], family=family, case=case,
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, original_exit_code=0, scientific_acceptance=False)
    save(label + '.first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--family', choices=tuple(FAMILIES), required=True); parser.add_argument('--case'); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2; label = args.family + '.' + str(args.case or 'source') + '.' + args.phase
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare(args.family)
        elif args.phase == 'submit': report = submit(args.family, args.case or args.family, args.node)
        else: report = collect(args.family, args.case or args.family)
        code = 0
    except Exception as exc: report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'NEW_SUCCESSOR_NOT_TERMINAL_NO_SESSION': save(label + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
