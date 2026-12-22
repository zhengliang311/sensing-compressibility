"""One exclusive scoring installation and one deterministic pilot per EPA case."""
import argparse
import ast
import base64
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
import stage2_epa_matched_placement_scoring_20261115_r1 as worker


LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
sys.path.insert(0, str(LOCAL))
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.pilots')
FILES = ('scripts/revision/' + NAME + '.py', 'configs/' + NAME + '.json')
DESIGN = 'configs/stage2_epa_88101_matched_placement_scoring_20261115_r1.json'
REVIEW = 'logs/' + NAME + '_pilot_independent_review.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
SHARD = 'deterministic'
RAM_MIB = 4096
TIMEOUT = 3600
NODE = protocol.NODE.replace('worker.binding_definition()', 'worker.definition()').replace(
    "if hasattr(worker,'load_math'):worker.load_math()", "worker.modules(production=True)")


def save(label, value):
    with Path(f'{BASE}.{label}.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def read(path):
    return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def bundle():
    review = read(REVIEW)
    if (review.get('independent') != 'PASS_PRE_ERROR_DETERMINISTIC_PILOTS_ONLY'
            or review.get('reviewed_members') != [*FILES, DESIGN, 'scripts/revision/' + Path(__file__).name]
            or review.get('new_validation_errors_read') is not False or read(FILES[1]) != worker.definition()):
        raise RuntimeError('actual pre-error deterministic pilot review or installed design missing')
    values = []
    for path in FILES:
        body = (LOCAL / path).read_bytes()
        if path.endswith('.py'):
            ast.parse(body, filename=path, feature_version=(3, 10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('source pair exceeds original bounded installer')
    return wire, [dict(name=row['name'], bytes=row['bytes']) for row in values]


def retain(label, result, gateway):
    save(label, dict(selected_gateway=gateway, returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
        raise RuntimeError('selected request incomplete; stop, do not replay')
    return json.loads(result.stdout)


def prepared(inventory):
    return dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', members=inventory,
                first_copy_bytes_compared=True, scientific_execution=False)


def prepare():
    wire, inventory = bundle()
    save('installation_intent', dict(state='CONSUMED_BEFORE_EXCLUSIVE_PILOT_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([row['name'] for row in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire)
        stdin.flush()
        stdin.channel.shutdown_write()
        stdin.close()
        result = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'EPA scoring install stdout'),
            access.transport.channel_text(stderr.read(65537), 'EPA scoring install stderr'), stdout.channel.recv_exit_status())
        report = retain('installation_result', result, session.selected_gateway)
    if report != prepared(inventory):
        raise RuntimeError('exclusive installation record differs')
    save('prepared', report)
    return report


def descriptor(case, node):
    if case not in worker.CASES or node not in worker.NODES:
        raise ValueError('fixed EPA case and an approved node required')
    cmd = shlex.join(['timeout', f'{TIMEOUT}s', 'env', *[k + '=' + v for k, v in ENV.items()],
                      worker.PYTHON.as_posix(), '-B', (worker.SNAPSHOT / (NAME + '.py')).as_posix(),
                      '--case', case, '--shard', SHARD, '--write'])
    return dict(case=case, shard=SHARD, node=node, cmd=cmd, cwd=worker.ROOT.as_posix(),
                signature=f'sensing-compressibility/{NAME}/{case}/{SHARD}',
                output=(worker.OUTPUT / case / SHARD).as_posix(), cpu_cores=1, ram_mb=RAM_MIB,
                allowed_nodes=[node], max_auto_retry=0)


def require_unattempted(case, signature):
    if Path(f'{BASE}.{case}.submission_intent.json').exists():
        raise RuntimeError('sole case pilot opportunity already consumed')
    if any(row.get('signature') == signature for row in records.queue_tasks()):
        raise RuntimeError('case pilot already in current scheduler state')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(signature in line for line in stream):
                raise RuntimeError('case pilot already in historical scheduler state')


def pilot(case, node):
    _, inventory = bundle()
    item = descriptor(case, node)
    if read(str(BASE.relative_to(LOCAL)) + '.prepared.json') != prepared(inventory):
        raise RuntimeError('exclusive installed pilot members are not confirmed')
    require_unattempted(case, item['signature'])
    inputs = dict(worker.source_inputs(case), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))
    save(case + '.submission_intent', dict(item, state='CONSUMED_BEFORE_SINGLE_PILOT_ADMISSION'))
    start = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command = access.transport.python_command(NODE, node, worker.SNAPSHOT.as_posix(), item['output'],
            worker.PYTHON.as_posix(), case, json.dumps(inventory), json.dumps(inputs), str(RAM_MIB), environment=ENV)
        facts = retain(case + '.visibility', session.node(node, command, timeout=45), session.selected_gateway)
    if ((facts.get('state'), facts.get('node'), facts.get('case'), facts.get('uid'), facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY', node, case, 1004, 1008)
            or facts.get('runtime') != dict(python='3.10.14', numpy='2.1.3', scipy='1.13.1')
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
            or len(facts.get('inputs', [])) != len(inputs)
            or {r['role']: r['path'] for r in facts['inputs'] if r.get('ready') is True} != {k: r['path'] for k, r in inputs.items()}
            or not 0 <= time.monotonic() - start <= 120):
        raise RuntimeError('fresh case pilot resource/input admission incomplete')
    save(case + '.fresh_admission', dict(item, mem_available_kib=facts['mem_available_kib'],
        affinity_cpu_count=facts['affinity_cpu_count'], load1m=facts['load1m'], input_count=len(inputs)))
    argv = [records.CLI, 'submit', '--description', 'EPA fixed-2022 matched placement deterministic scoring pilot ' + case,
        '--cmd', item['cmd'], '--cwd', item['cwd'], '--signature', item['signature'], '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', str(RAM_MIB), '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allowed-node', node,
        '--allow-cpu-training', '--cpu-training-justification',
        'CPU-only fixed validation scoring using a saved fit; no model training or checkpoint.']
    env = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'),
               SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:
        env.pop(key, None)
    try:
        answer = subprocess.run(argv, cwd=LOCAL, env=env, capture_output=True, text=True, encoding='utf-8',
                                timeout=60, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case + '.submission_result', dict(uncertain=True, stdout=repr(error.stdout), stderr=repr(error.stderr)))
        raise RuntimeError('sole CLI uncertain; no replay') from error
    save(case + '.submission_result', dict(returncode=answer.returncode, stdout=answer.stdout, stderr=answer.stderr))
    ids = re.findall(r'submitted (t\d+)', answer.stdout, re.I)
    if answer.returncode or answer.stderr or len(ids) != 1:
        raise RuntimeError('sole CLI submission unconfirmed; no replay')
    row = records.exact_queue_records(ids)[ids[0]]
    if any(row.get(k) != item[k] for k in ('cmd', 'cwd', 'signature', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')):
        raise RuntimeError('original scheduler task binding differs; no replay')
    receipt = dict(item, state='DETERMINISTIC_SCORING_PILOT_SUBMITTED_NOT_ACCEPTED', task_id=ids[0],
                   result_sync=False, scientific_acceptance=False)
    save(case + '.receipt', receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_mutually_exclusive_group(required=True)
    actions.add_argument('--prepare', action='store_true')
    actions.add_argument('--pilot', choices=worker.CASES)
    parser.add_argument('--node', choices=worker.NODES)
    args = parser.parse_args()
    if (args.node is None) != args.prepare:
        parser.error('prepare takes no node; a case pilot requires an explicit node')
    print(json.dumps(prepare() if args.prepare else pilot(args.pilot, args.node), sort_keys=True))


if __name__ == '__main__':
    try:
        main()
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
