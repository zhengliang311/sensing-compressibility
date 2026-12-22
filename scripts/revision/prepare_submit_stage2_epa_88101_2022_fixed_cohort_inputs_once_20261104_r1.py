"""One shared EPA2022 input construction, with fixed source and no future reads."""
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
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol

LOCAL, access, records, ENV = protocol.LOCAL, protocol.access, protocol.records, protocol.ENV
NAME = 'stage2_epa_88101_2022_fixed_cohort_inputs_20261104_r1'
CONTROLLER = 'scripts/revision/prepare_submit_stage2_epa_88101_2022_fixed_cohort_inputs_once_20261104_r1.py'
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
REVIEW = 'logs/' + NAME + '_source_bundle_independent_review.json'
AUTHORITY = 'logs/' + NAME + '_human_authority.json'
SIGNATURE = 'sensing-compressibility/' + NAME + '/shared'
NODE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);inputs=json.loads(sys.argv[6]);ram=int(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new shared EPA input node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in members):raise RuntimeError('new shared EPA source visibility differs')
rows=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and (os.access(path,os.X_OK) if row.get('kind')=='runtime' else 0<size<=row['max_bytes']) and ('existing_observed_size' not in row or size==row['existing_observed_size'])
 rows.append(dict(role=role,path=row['path'],bytes=size,ready=bool(ready)))
if not all(r['ready'] for r in rows) or pathlib.Path(output).exists():raise RuntimeError('new shared EPA dependency absent or output occupied')
spec=importlib.util.spec_from_file_location('new_epa2022_input_binding',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);sys.modules[spec.name]=worker;spec.loader.exec_module(worker)
with (snapshot/members[1]['name']).open(encoding='utf-8') as stream:binding=json.load(stream)
if binding!=worker.binding_definition():raise RuntimeError('new shared EPA config differs')
import numpy,pandas,scipy
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or (sys.version.split()[0],numpy.__version__,pandas.__version__,scipy.__version__)!=('3.10.14','2.1.3','2.2.3','1.13.1'):raise RuntimeError('original EPA numerical environment differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0));load=os.getloadavg()[0]
print(json.dumps(dict(state='EPA2022_SHARED_INPUT_METADATA_RESOURCE_ONLY',node=node,uid=1004,gid=1008,inputs=rows,
 runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__,scipy=scipy.__version__),
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=load,captured_epoch=time.time(),
 resource_ready=memory>=ram*1024 and affinity>=1 and load<=affinity-1,
 measurement_arrays_or_archives_opened=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker_module():
    return importlib.import_module(NAME)


def require_reviews():
    review, authority = read(REVIEW), read(AUTHORITY)
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or review.get('reviewed_worker') != WORKER or review.get('reviewed_config') != CONFIG):
        raise RuntimeError('actual independent shared EPA worker/config/controller review required')
    if (authority.get('state') != 'HUMAN_AUTHORIZED_SECTION60_FIXED_EPA2022_INPUT_CONSTRUCTION'
            or authority.get('worker') != NAME or authority.get('fixed_tasks') != 1
            or authority.get('cohorts') != ['L1__full_training', 'L2__full_training']
            or authority.get('max_auto_retry') != 0 or authority.get('automatic_result_directory_sync') is not False):
        raise RuntimeError('human-authorized sole shared EPA2022 input scope required')
    worker = worker_module()
    if read(CONFIG) != worker.binding_definition(): raise RuntimeError('fixed EPA2022 source/cohort binding differs')
    if worker.binding_definition()['execution'] != dict(cpu_cores=1, ram_mib=8192, timeout_seconds=7200,
            allowed_nodes=list(worker.NODES), blas_threads=1, max_auto_retry=0, result_sync=False):
        raise RuntimeError('fixed original proposed EPA input resources differ')
    return worker


def members():
    values = []
    for path in (WORKER, CONFIG):
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'): ast.parse(body, feature_version=(3, 10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new shared EPA source pair exceeds retained64KiB wire')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected EPA request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepare():
    worker = require_reviews(); wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_SHARED_EPA_SOURCE_PLACEMENT', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix()))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([row['name'] for row in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA input source stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA input source stderr'), stdout.channel.recv_exit_status())
        result = retain('installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
        raise RuntimeError('new shared EPA source placement unconfirmed; no replay')
    report = dict(state='NEW_SHARED_EPA_INPUT_SOURCE_INSTALLED_ONLY', members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False)
    save('prepared', report); return report


def descriptor(node):
    worker = worker_module()
    if node not in worker.NODES: raise ValueError('one approved actual EPA input CPU node required')
    command = shlex.join(['timeout', '7200s', 'env', *[key + '=' + value for key, value in ENV.items()],
        worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (worker.NAME + '.py')).as_posix(), '--write'])
    return dict(case='shared', node=node, command=command, cwd=worker.ROOT.as_posix(), output=worker.OUTPUT.as_posix(),
        signature=SIGNATURE, cpu_cores=1, ram_mib=8192, max_auto_retry=0, result_sync=False)


def require_unattempted(item):
    if Path(str(BASE) + '.submission_intent.json').exists(): raise RuntimeError('shared EPA input actual opportunity consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('shared EPA input already exists in original queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('shared EPA input archived; no replay')


def submit(node):
    worker = require_reviews(); item = descriptor(node); require_unattempted(item)
    _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != dict(state='NEW_SHARED_EPA_INPUT_SOURCE_INSTALLED_ONLY',
            members=inventory, snapshot=worker.SNAPSHOT.as_posix(), output=worker.OUTPUT.as_posix(), scientific_execution=False):
        raise RuntimeError('sole new installed EPA source pair required')
    inputs = worker.source_inputs()
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_ONE_SHARED_EPA_NODE_ADMISSION'))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), json.dumps(inventory), json.dumps(inputs), str(item['ram_mib']), environment=ENV)
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != ('EPA2022_SHARED_INPUT_METADATA_RESOURCE_ONLY', node, 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('measurement_arrays_or_archives_opened') is not False
            or facts.get('scientific_execution') is not False or not 0 <= time.time() - facts.get('captured_epoch', 0) <= 120
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', pandas='2.2.3', scipy='1.13.1')
            or len(facts.get('inputs', [])) != len(inputs) or {row.get('role') for row in facts['inputs']} != set(inputs)
            or any(row.get('ready') is not True or row.get('path') != inputs[row['role']]['path'] for row in facts['inputs'])):
        raise RuntimeError('selected-node EPA input admission incomplete; no later remote/CLI')
    save('fresh_workorder', dict(item, captured_epoch=facts['captured_epoch']))
    # The original CLI exposes retry0/protection/sync controls unavailable in MCP submit.
    argv = [records.CLI, 'submit', '--description', 'EPA88101 sole shared2022 fixed-cohort input construction',
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '8192', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification', 'One shared parse of approved2021GMT2022 tail and2022 validation records under fixed training cohorts; no future data, graph refit or decoder science.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole shared EPA CLI uncertain; no later remote/CLI/replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole shared EPA CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1, ram_mb=8192, allowed_nodes=[node], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError('actual shared EPA queue binding differs')
    report = dict(item, state='SHARED_EPA2022_INPUT_TASK_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report); return report


def collect():
    worker = require_reviews(); receipt = read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='SHARED_EPA2022_INPUT_TASK_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('sole original shared EPA receipt differs')
    expected = dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=1, ram_mb=8192, allowed_nodes=[item['node']], max_auto_retry=0)
    if any(task.get(key) != value for key, value in expected.items()): raise RuntimeError('original shared EPA task identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='SHARED_EPA_INPUT_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original shared EPA terminal exit/token/log missing')
    wanted = dict(schema=worker.NAME, scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save('readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path'],
        original_exit_token=task['exit_status_token'], expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'],
            task['exit_status_token'], task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original shared EPA exit/result differs')
    if task['exit_code']:
        save('failure', value); raise RuntimeError('shared EPA input original failure retained; no replay')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small shared EPA complete bytes differ')
    original = json.loads(body)
    if any(type(original.get(key)) is not type(expected) or original[key] != expected for key, expected in wanted.items()):
        raise RuntimeError('shared EPA original embedded identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals'); destination.mkdir()
    path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first small EPA original copy differs')
    report = dict(state='SHARED_EPA_INPUT_FIRST_SMALL_ORIGINAL_COPIED_PENDING_ACCEPTANCE', task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save('first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit', 'collect'))
    parser.add_argument('--node'); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase == 'prepare': report = prepare()
        elif args.phase == 'submit': report = submit(args.node)
        else: report = collect()
        code = 0
    except Exception as exc: report = dict(state='HOLD_SHARED_EPA_INPUT_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'SHARED_EPA_INPUT_NOT_TERMINAL_NO_SESSION': save(args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
