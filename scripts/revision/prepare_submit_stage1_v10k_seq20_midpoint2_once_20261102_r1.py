"""Prepare and submit the sole new seq20 1.0109375 scalar prerequisite."""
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
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
import prepare_submit_stage1_v10k_seq18_midpoint_scalar_once_20261023_r1 as retained
import stage1_v10k_postpilot_parent_comparison_20261007 as contract
import stage1_v10k_seq20_midpoint2_20261102_r1 as worker

LOCAL = Path(__file__).resolve().parents[2]
NAME, ROOT, PYTHON = worker.NAME, str(worker.ROOT), str(worker.PYTHON)
SNAPSHOT, OUTPUT = str(worker.SNAPSHOT), str(worker.OUTPUT)
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
CONFIG = LOCAL / ('configs/' + NAME + '.json')
NAMES, NODES = (NAME + '.py', NAME + '.json'), worker.NODES
SIGNATURE = 'sensing-compressibility/v10k-seq20-midpoint2-20261102-r1'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1', CUDA_VISIBLE_DEVICES='-1')
# Pure fixed source interfaces, not a call to a consumed preparation/submit entry.
INSTALL, NODE = retained.INSTALL, retained.NODE
INPUT_STAT = r'''
import json,os,pathlib,socket,sys
inputs=json.loads(sys.argv[1]);snapshot=pathlib.Path(sys.argv[2]);output=pathlib.Path(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new midpoint2 stat account differs')
rows=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes'] and ('existing_observed_size' not in row or size==row['existing_observed_size'])
 rows.append(dict(role=role,path=row['path'],present=present,readable=readable,bytes=size,max_bytes=row['max_bytes'],ready=bool(ready)))
print(json.dumps(dict(state='NEW_SEQ20_MIDPOINT2_FIRST_INPUT_STAT_ONLY',hostname='zndx',uid=1004,gid=1008,inputs=rows,
 all_sources_bounded_and_readable=all(r['ready'] for r in rows),new_snapshot_exists=snapshot.exists(),new_output_exists=output.exists(),
 arrays_read=False,accepted_originals_rehashed_or_copied=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def read_record(path): return json.loads((LOCAL / path).read_text(encoding='utf-8'))


def definition():
    config = json.loads(CONFIG.read_text(encoding='utf-8')); worker.validate_binding(config, contract)
    expected = dict(cpu_cores=1, ram_mib=1024, timeout_seconds=300, blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False)
    if config.get('execution') != expected or config.get('upper_expected_count') is not None or config.get('upper_solve_included') is not False:
        raise RuntimeError('fixed small scalar resources/count policy differ')
    main = read_record(config['child_acceptance']['main']); independent = read_record(config['child_acceptance']['independent'])
    for row in (main, independent):
        contract.same(row, dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY', task_id=worker.LOWER['task_id'],
            run_id=worker.LOWER['run_id'], prefix=worker.LOWER['prefix'], interval=worker.LOWER['interval']), 'accepted original lower child')
        if row.get('parent_full_stage1_or_energy_promoted') is not False: raise RuntimeError('child-only evidence scope differs')
    contract.same(main['original_compute_node_published_validation'], dict(n_eigenpairs=worker.LOWER['observed_count'],
        eigenvalue_min=worker.LOWER['eigenvalue_min'], eigenvalue_max=worker.LOWER['eigenvalue_max'],
        relative_residual_max=worker.LOWER['maximum_relative_residual']), 'original lower validation summary')
    contract.same(independent, dict(independent_qualification='PASS', scientific_child_acceptance=True,
        n_eigenpairs=worker.LOWER['observed_count'], maximum_relative_residual=worker.LOWER['maximum_relative_residual'],
        eigenvalue_min=worker.LOWER['eigenvalue_min'], eigenvalue_max=worker.LOWER['eigenvalue_max'], expected_count=None), 'independent lower child')
    failed = read_record(config['failure_record'])['t24653']
    contract.same(failed, dict(task_id=worker.PARENT['task_id'], run_id=worker.PARENT['run_id'], interval=worker.PARENT['interval'],
        diagnostic_eigenpairs=worker.PARENT['observed_diagnostic_count'], solver_status='quality_gate_failed',
        maximum_relative_residual=worker.PARENT['maximum_relative_residual'], scientific_acceptance=False), 'failed diagnostic-only parent')
    return config


def require_unattempted():
    rows = records.queue_tasks()
    if any(row.get('signature') == SIGNATURE or NAMES[0] in (row.get('cmd') or '') for row in rows):
        raise RuntimeError('new midpoint2 family already queued; no replay')
    archive = records.STATE / 'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(SIGNATURE in line or NAMES[0] in line for line in stream): raise RuntimeError('new midpoint2 family archived; no replay')
    if Path(str(BASE) + '.submission_intent.json').exists(): raise RuntimeError('new midpoint2 actual intent consumed')
    return [dict(task_id=row.get('id'), status=row.get('status'), node=row.get('node'), cpu_cores=row.get('cpu_cores'), ram_mb=row.get('ram_mb'))
        for row in rows if row.get('status') not in ('done', 'failed', 'cancelled')]


def source_inputs(config):
    return dict(config['files'], comparator=dict(path=str(worker.ORIGINAL), max_bytes=65536),
        tree=dict(path=str(worker.TREE), max_bytes=65536, existing_observed_size=18217))


def task(nodes):
    if len(nodes) != 1 or nodes[0] not in NODES: raise RuntimeError('one explicit original-pool node required; no fallback polling')
    command = shlex.join(['timeout', '300s', 'env', *[k + '=' + v for k, v in ENV.items()], PYTHON, '-B', SNAPSHOT + '/' + NAMES[0], '--write'])
    argv = [records.CLI, 'submit', '--description', 'V10k new real midpoint1.0109375 and lower46 per-mode comparison',
        '--cmd', command, '--cwd', ROOT, '--signature', SIGNATURE, '--project', 'sensing-compressibility', '--cpu', '1', '--ram-mb', '1024',
        '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
        '--allow-cpu-training', '--cpu-training-justification', 'One new compute-node scalar comparison and actual midpoint neighbors; no eigensolve or residual validator.']
    for node in nodes: argv += ['--allowed-node', node]
    return dict(sequence=20, split=worker.SPLIT, command=command, argv=argv, signature=SIGNATURE, allowed_nodes=list(nodes),
        output=OUTPUT, cpu_cores=1, ram_mib=1024, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536: raise RuntimeError('new midpoint2 selected request incomplete; no later action/replay')
    return json.loads(reply.stdout)


def validate_inputs(observed, inputs, ready=False):
    if len(observed) != len(inputs) or {row.get('role') for row in observed} != set(inputs): raise RuntimeError('fixed six scalar/source inputs differ')
    for row in observed:
        expected = inputs[row['role']]
        if (row.get('path') != expected['path'] or row.get('max_bytes') != expected['max_bytes'] or type(row.get('bytes')) is not int
                or not 0 < row['bytes'] <= expected['max_bytes'] or ('existing_observed_size' in expected and row['bytes'] != expected['existing_observed_size'])
                or (ready and any(row.get(k) is not True for k in ('present', 'readable', 'ready')))):
            raise RuntimeError('new midpoint2 source missing, unreadable or outside original bound')


def prepare(node):
    if node not in NODES: raise RuntimeError('explicit original-pool target node required')
    config = definition(); account = require_unattempted(); members = []
    for name in NAMES:
        body = (LOCAL / ('configs' if name.endswith('.json') else 'scripts/revision') / name).read_bytes()
        if name.endswith('.py'): ast.parse(body, filename=name, feature_version=(3, 10))
        members.append(dict(name=name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(members).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new midpoint2 installation wire exceeds64KiB')
    inventory = [dict(name=row['name'], bytes=row['bytes']) for row in members]; inputs = source_inputs(config); ready = []
    save('preparation_intent', dict(state='CONSUMED_BEFORE_NEW_SEQ20_MIDPOINT2_FIRST_INPUT_STAT', target_node=node, source_binding=config, members=inventory,
        scheduler_account_at_preparation=account, scientific_execution=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INPUT_STAT, json.dumps(inputs), SNAPSHOT, OUTPUT, environment={'PYTHONDONTWRITEBYTECODE': '1'})
        facts = retain('first_input_stat', session.login(command, timeout=35), session.selected_gateway)
        if ((facts.get('state'), facts.get('hostname'), facts.get('uid'), facts.get('gid')) != ('NEW_SEQ20_MIDPOINT2_FIRST_INPUT_STAT_ONLY', 'zndx', 1004, 1008)
                or facts.get('all_sources_bounded_and_readable') is not True or facts.get('new_snapshot_exists') is not False
                or facts.get('new_output_exists') is not False or any(facts.get(k) is not False for k in ('arrays_read', 'accepted_originals_rehashed_or_copied', 'scientific_execution'))):
            raise RuntimeError('new midpoint2 inputs or exclusive namespace unavailable')
        validate_inputs(facts['inputs'], inputs, True)
        command = access.transport.python_command(INSTALL, SNAPSHOT, json.dumps(NAMES), OUTPUT, environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'new midpoint2 install stdout'),
            access.transport.channel_text(stderr.read(65537), 'new midpoint2 install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('members'), installed.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY', inventory, True):
            raise RuntimeError('new midpoint2 installation unconfirmed')
        command = access.transport.python_command(NODE, node, SNAPSHOT, OUTPUT, PYTHON, json.dumps(inventory), json.dumps(inputs), environment={'PYTHONDONTWRITEBYTECODE': '1'})
        facts = retain('visibility_' + node, session.node(node, command, timeout=35), session.selected_gateway)
        if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != ('NEW_MIDPOINT_SOURCES_SCALARS_RUNTIME_VISIBLE_ONLY', node, 1004, 1008)
                or any(facts.get(k) is not False for k in ('arrays_read', 'runtime_import_repeated', 'old_hashes_computed', 'scientific_execution'))):
            raise RuntimeError('new midpoint2 compute-node source visibility scope differs')
        validate_inputs(facts['inputs'], inputs)
        if facts.get('resource_ready_at_capture') is True: ready.append(node)
    if not ready: raise RuntimeError('no source-visible CPU/1GiB node available; no actual')
    report = dict(state='NEW_SEQ20_MIDPOINT2_PREPARED_NOT_SUBMITTED', target_node=node, source_binding=config, task=task(ready), members=inventory,
        prepared_at_epoch=time.time(), capacity_reserved=False, scientific_execution=False)
    save('prepared', report); return report


def submit(node):
    config = definition(); account = require_unattempted(); prepared = read_record(Path(str(BASE) + '.prepared.json').relative_to(LOCAL))
    item = prepared.get('task', {}); nodes = item.get('allowed_nodes', [])
    if (prepared.get('state') != 'NEW_SEQ20_MIDPOINT2_PREPARED_NOT_SUBMITTED' or prepared.get('source_binding') != config
            or node not in NODES or prepared.get('target_node') != node or nodes != [node] or item != task([node])
            or not 0 <= time.time() - prepared.get('prepared_at_epoch', 0) <= 120): raise RuntimeError('fresh exact scalar preparation required')
    save('submission_intent', dict(item, state='SOLE_NEW_SEQ20_MIDPOINT2_CLI_CONSUMED', scheduler_account_at_submit=account))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE), SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name, None)
    try:
        result = subprocess.run(item['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
        raise RuntimeError('sole new midpoint2 CLI uncertain; no replay') from exc
    save('submission_result', dict(returncode=result.returncode, stdout=result.stdout, stderr=result.stderr))
    ids = re.findall(r'submitted (t\d+)', result.stdout, re.IGNORECASE)
    if result.returncode or result.stderr or len(result.stdout.encode()) > 65536 or len(ids) != 1: raise RuntimeError('sole new midpoint2 queue result unconfirmed')
    actual = records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(k) for k in ('signature', 'cmd', 'cwd', 'cpu_cores', 'ram_mb', 'allowed_nodes', 'max_auto_retry')) != (SIGNATURE, item['command'], ROOT, 1, 1024, nodes, 0):
        raise RuntimeError('actual new midpoint2 queue identity/resources differ')
    receipt = dict(item, task_id=ids[0], state='NEW_SEQ20_MIDPOINT2_SUBMITTED_NOT_ACCEPTED', scientific_acceptance=False)
    save('submission_receipt', receipt); return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('phase', choices=('prepare', 'submit'))
    parser.add_argument('--node', choices=NODES, required=True); args = parser.parse_args(argv); code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        report = prepare(args.node) if args.phase == 'prepare' else submit(args.node); code = 0
    except Exception as exc: report = dict(state='HOLD_NEW_SEQ20_MIDPOINT2_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name, None)
    save(args.phase + '_disposition', report); print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__': raise SystemExit(main())
