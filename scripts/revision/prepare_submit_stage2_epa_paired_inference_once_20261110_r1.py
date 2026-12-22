"""One reviewed EPA common inference job; held until actual daily acceptance."""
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

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = 'stage2_epa_88101_paired_inference_20261110_r1'
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
REVIEW = 'logs/' + NAME + '_bound_source_independent_review.json'
ADOPTION = 'logs/' + NAME + '_workorder.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage2_epa_paired_inference_once_20261110_r1.py'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
_tree = ast.parse((LOCAL / 'scripts/revision/stage2_pems_l1_ordinary_scheduleurm_coordinator_20261030.py').read_text(encoding='utf-8'))
INSTALL = ast.literal_eval(next(n.value for n in _tree.body if isinstance(n, ast.Assign)
    and any(isinstance(t, ast.Name) and t.id == 'INSTALL_SOURCE' for t in n.targets)))
NODE = protocol.NODE.replace("not(snapshot/'SOURCE_READY.json').is_file() or ", '').replace(
    "if hasattr(worker,'load_math'):worker.load_math()", 'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'source_bindings=source_bindings,arrays_read=False,scientific_execution=False,capacity_reserved=False)')


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def worker():
    return importlib.import_module(NAME)


def require_reviews():
    module = worker()
    if not isinstance(module.DAILY_TASK, str) or not re.fullmatch(r't\d+', module.DAILY_TASK):
        raise RuntimeError('actual accepted daily task unbound; hold before Session')
    review = read(REVIEW)
    if (review.get('independent') != 'PASS' or review.get('reviewed_controller') != CONTROLLER
            or review.get('reviewed_worker') != 'scripts/revision/' + NAME + '.py'
            or review.get('reviewed_config') != 'configs/' + NAME + '.json'
            or review.get('reviewed_math') != 'scripts/revision/' + module.MATH_NAME + '.py'):
        raise RuntimeError('independent new production bundle review required before Session')
    adoption = read(ADOPTION)
    if (adoption.get('state') != 'ADOPTED_PAIRED_RESEARCH_INFERENCE_PENDING_DAILY_ACCEPTANCE_AND_SOURCE_REVIEW'
            or adoption.get('daily_task') != module.DAILY_TASK):
        raise RuntimeError('actual paired research workorder required')
    if read(module.METHOD_REVIEW).get('independent') != 'PASS_RESEARCH_METHOD_ADOPTION_ONLY':
        raise RuntimeError('actual research method review required')
    if read(module.MATH_REVIEW).get('independent') != 'PASS' or read(module.MATH_TESTS).get('first_execution', {}).get('python_exit') != 0:
        raise RuntimeError('reviewed and first-tested original pure math required')
    accepted = read(module.DAILY_ACCEPTANCE)
    if (accepted.get('state') != 'ACCEPTED_DAILY_SUFFICIENT_STATISTICS_ONLY' or accepted.get('main') != 'PASS'
            or accepted.get('task_id') != module.DAILY_TASK or accepted.get('original') != module.DAILY_ORIGINAL):
        raise RuntimeError('actual main daily acceptance and original source binding required')
    independent = read(accepted['independent'])
    if (independent.get('independent') != 'PASS' or independent.get('task_id') != module.DAILY_TASK
            or independent.get('original') != module.DAILY_ORIGINAL):
        raise RuntimeError('actual independent daily acceptance required')
    module.validate_daily_record(read(module.DAILY_ORIGINAL))
    if read('configs/' + NAME + '.json') != module.binding_definition():
        raise RuntimeError('new paired production worker/config differs')
    return module

def members():
    bodies = [(NAME + '.py', (LOCAL / 'scripts/revision' / (NAME + '.py')).read_bytes()),
        (NAME + '.json', (LOCAL / 'configs' / (NAME + '.json')).read_bytes()),
        (worker().MATH_NAME + '.py', (LOCAL / 'scripts/revision' / (worker().MATH_NAME + '.py')).read_bytes())]
    for filename, body in bodies:
        if filename.endswith('.py'): ast.parse(body, feature_version=(3, 10))
    wire = json.dumps([dict(relative_path=name, body_b64=base64.b64encode(body).decode('ascii')) for name, body in bodies]).encode('ascii')
    if len(wire) > 2097152: raise RuntimeError('source bundle exceeds original installer bound')
    return wire, [dict(name=name, bytes=len(body)) for name, body in bodies]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared(module, inventory):
    return dict(state='NEW_EPA_PAIRED_INFERENCE_SOURCE_INSTALLED_ONLY', snapshot=module.SNAPSHOT.as_posix(), members=inventory)


def prepare():
    module = require_reviews(); wire, inventory = members()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_PAIRED_INFERENCE_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(INSTALL, module.SNAPSHOT.as_posix(), module.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'paired inference source stdout'),
            access.transport.channel_text(stderr.read(65537), 'paired inference source stderr'), stdout.channel.recv_exit_status())
        result = retain('installation_result', reply, session.selected_gateway)
    if (result.get('state'), result.get('snapshot'), result.get('members'), result.get('first_copy_bytes_compared')) != (
            'NEW_ORDINARY_SOURCE_BUNDLE_EXCLUSIVELY_INSTALLED', module.SNAPSHOT.as_posix(),
            [dict(relative_path=r['name'], byte_count=r['bytes']) for r in inventory], True):
        raise RuntimeError('new paired inference installation not confirmed')
    report = prepared(module, inventory); save('prepared', report); return report


def descriptor(node):
    module = worker(); resources = module.binding_definition()['execution']
    if node not in module.NODES: raise ValueError('approved CPU node required')
    command = shlex.join(['timeout', str(resources['timeout_seconds']) + 's', 'env', *[k + '=' + v for k, v in ENV.items()],
        module.PYTHON.as_posix(), '-B', (module.SNAPSHOT / (NAME + '.py')).as_posix(), '--write'])
    return dict(node=node, case='two_cases', command=command, cwd=module.ROOT.as_posix(),
        output=(module.OUTPUT / 'two_cases').as_posix(), signature='sensing-compressibility/' + NAME + '/two_cases',
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def task_binding(item):
    return dict(signature=item['signature'], cmd=item['command'], cwd=item['cwd'], cpu_cores=item['cpu_cores'],
        ram_mb=item['ram_mib'], allowed_nodes=[item['node']], max_auto_retry=0)


def inputs(module):
    return dict(module.source_inputs(), runtime=dict(path=module.PYTHON.as_posix(), kind='runtime'),
        mathematical_core=dict(path=module.MATH_PATH.as_posix(), max_bytes=32768))

def submit(node):
    module = require_reviews(); item = descriptor(node)
    if Path(str(BASE) + '.submission_intent.json').exists(): raise RuntimeError('new paired inference opportunity consumed')
    if any(row.get('signature') == item['signature'] for row in records.queue_tasks()): raise RuntimeError('paired inference already in queue')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('paired inference already archived')
    _, inventory = members()
    if read(Path(str(BASE) + '.prepared.json').relative_to(LOCAL)) != prepared(module, inventory):
        raise RuntimeError('actual new paired inference installation required')
    required = inputs(module)
    save('submission_intent', dict(item, state='CONSUMED_BEFORE_NEW_NODE_ADMISSION'))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, module.SNAPSHOT.as_posix(), item['output'], module.PYTHON.as_posix(),
            'two_cases', json.dumps(inventory), json.dumps(required), '4096', environment=ENV)
        started = time.monotonic()
        facts = retain('visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) != (
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, 'two_cases', 1004, 1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False or facts.get('scientific_execution') is not False
            or not 0 <= time.monotonic() - started <= 120
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('source_bindings') != dict(mathematical_core=module.MATH_PATH.as_posix())
            or len(facts.get('inputs', [])) != len(required) or {r.get('role') for r in facts['inputs']} != set(required)
            or any(r.get('ready') is not True or r.get('path') != required[r['role']]['path'] for r in facts['inputs'])):
        raise RuntimeError('fresh paired inference input/runtime/resource admission incomplete; no later remote/CLI')
    save('fresh_workorder', dict(item, captured_epoch=facts['captured_epoch'], local_admission_elapsed_seconds=time.monotonic()-started))
    argv = [records.CLI, 'submit', '--description', 'Sensing EPA9999 common paired inference',
        '--cmd', item['command'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node, '--allow-cpu-training',
        '--cpu-training-justification', 'One common9999-replicate paired inference from the accepted365day sufficient-statistics table, retaining all132 outcomes and complete feasible curves; no fitting, prediction, future data or final deployment.']
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        reply = subprocess.run(argv, cwd=LOCAL, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole paired inference CLI uncertain; no later remote/CLI/replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536 or len(ids) != 1:
        raise RuntimeError('sole paired inference CLI unconfirmed; no replay')
    task = records.exact_queue_records(ids)[ids[0]]
    if any(task.get(k) != v for k, v in task_binding(item).items()): raise RuntimeError('paired inference queue identity differs')
    report = dict(item, state='NEW_EPA_PAIRED_INFERENCE_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
    save('submission_receipt', report); return report


def collect():
    module = require_reviews(); receipt = read(Path(str(BASE) + '.submission_receipt.json').relative_to(LOCAL))
    item = descriptor(receipt['node']); task = records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt != dict(item, state='NEW_EPA_PAIRED_INFERENCE_SUBMITTED_NOT_ACCEPTED', task_id=receipt['task_id'], scientific_acceptance=False):
        raise RuntimeError('original paired inference receipt differs')
    if any(task.get(k) != v for k, v in task_binding(item).items()): raise RuntimeError('original paired inference task identity differs')
    if task.get('status') not in ('done', 'failed'):
        return dict(state='PAIRED_INFERENCE_NOT_TERMINAL_NO_SESSION', task_id=task['id'], status=task.get('status'))
    if (task.get('node') != item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path', '')).startswith('/tmp/scheduleurm_exit_' + task['id'] + '_')
            or task.get('log_path') != '/tmp/sched_' + task['id'] + '.log'):
        raise RuntimeError('original paired inference terminal identity missing')
    wanted = dict(schema=NAME, scheduler_task_id=task['id'], node=item['node'], uid=1004, gid=1008)
    save('readback_intent', dict(item, task_id=task['id'], original_exit_path=task['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.SMALL_SOURCE, item['node'], task['id'], task['exit_status_path'], task['exit_status_token'],
            task['log_path'], item['output'], str(task['exit_code']), json.dumps(wanted), environment=ENV)
        value = retain('readback_result', session.node(item['node'], command, timeout=35), session.selected_gateway)
    if (value.get('task_id'), value.get('node'), value.get('original_exit_code'), value.get('original_exit_token_matches')) != (task['id'], item['node'], task['exit_code'], True):
        raise RuntimeError('original paired inference exit/result differs')
    if task['exit_code']:
        save('failure', value); raise RuntimeError('paired inference original failure retained')
    body = base64.b64decode(value['data_base64'], validate=True)
    if not 0 < len(body) <= 32768 or len(body) != value.get('bytes'): raise RuntimeError('small paired inference original bytes differ')
    original = json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k] != v for k,v in wanted.items()):
        raise RuntimeError('original paired inference result identity differs')
    destination = LOCAL / ('logs/' + NAME + '_originals')
    destination.mkdir(); path = destination / 'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes() != body: raise RuntimeError('first paired inference copy differs')
    report = dict(state='NEW_PAIRED_INFERENCE_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE', task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(), original_bytes=len(body), first_copy_bytes_compared=True, scientific_acceptance=False)
    save('first_copy', report); return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit', 'collect')); parser.add_argument('--node')
    args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        report = prepare() if args.phase == 'prepare' else submit(args.node) if args.phase == 'submit' else collect()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NEW_PAIRED_INFERENCE_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    if report.get('state') != 'PAIRED_INFERENCE_NOT_TERMINAL_NO_SESSION': save(args.phase + '.disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
