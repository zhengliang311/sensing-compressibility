"""Separate new PeMS held-source preparation from one sole Scheduleurm submission."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession, PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1b_pems_l0_fixed_basis_held_dispatch_20261018_r1'
ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
SNAPSHOT = ROOT + '/code_snapshots/stage1b_pems_l0_fixed_basis_held_20261018_r1'
BOUNDARY = ROOT + '/data/stage1b_pems_d4_us101_training_boundary_20261018_r1/train1w_hold1w'
GRAPH = ROOT + '/data/stage1b_pems_l0_training_graph_20261018_r1__train1w_hold1w'
OUTPUT = ROOT + '/data/stage1b_pems_l0_fixed_basis_held_20261018_r1'
SHARED = ROOT + '/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1'
SCORING = SHARED + '/stage1b_epa_fixed_basis_held_operational_20261017.py'
NEW = 'run_stage1b_pems_l0_fixed_basis_held_20261018.py'
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
STATE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state')
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
SIGNATURE = 'sensing-compressibility/pems-l0-fixed-basis-held-20261018-r1'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
           MKL_NUM_THREADS='1', PYTHONPATH=SNAPSHOT + ':' + SHARED)
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new PeMS held install account differs')
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new PeMS held source exceeds bound')
member=json.loads(wire)
if member['path']!='run_stage1b_pems_l0_fixed_basis_held_20261018.py':raise RuntimeError('new PeMS worker differs')
if output.exists() or not output.parent.is_dir() or not snapshot.parent.is_dir():raise RuntimeError('new PeMS held output or parents differ')
data=base64.b64decode(member['payload_b64'])
if len(data)!=member['bytes']:raise RuntimeError('new PeMS held source size differs')
snapshot.mkdir();path=snapshot/member['path']
with path.open('xb') as stream:stream.write(data)
if path.read_bytes()!=data:raise RuntimeError('new PeMS held installed source byte comparison failed')
report=dict(state='NEW_PEMS_L0_HELD_ONE_SOURCE_INSTALLED_ONLY',installed=dict(path=member['path'],bytes=len(data)),
 copied_byte_comparison=True,old_environment_or_science_repeated=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3]);boundary=pathlib.Path(sys.argv[4]);graph=pathlib.Path(sys.argv[5]);output=pathlib.Path(sys.argv[6]);scoring=pathlib.Path(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new PeMS held visibility account differs')
def readable(path):return path.is_file() and os.access(path,os.R_OK)
worker=snapshot/expected['path']
source_visible=(snapshot/'SOURCE_READY.json').is_file() and readable(worker) and worker.stat().st_size==expected['bytes']
held_names=('manifest.json','held_training_target_flow.npy','held_training_observed.npy','held_training_timestamps_us.npy','detector_ids.npy')
fit_names=('complete.json','node_basis.npy','analysis_center_log1p.npy','fitting_impute_log1p.npy','detector_ids.npy')
inputs=all(readable(boundary/name) for name in held_names) and all(readable(graph/name) for name in fit_names)
if not source_visible or not inputs or not readable(scoring) or output.exists():raise RuntimeError('new PeMS held source/input/output visibility incomplete')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_PEMS_L0_HELD_SOURCE_INPUT_RESOURCE_ONLY',node=node,uid=1004,gid=1008,
 new_source_visibility=True,held_and_fitted_input_visibility=True,existing_scoring_visible=True,output_unoccupied=True,
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],resource_ready_at_capture=memory>=4194304 and affinity>=1,
 payloads_read=False,old_environment_or_science_repeated=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def source_batch():
    data = (LOCAL / 'scripts/revision' / NEW).read_bytes()
    ast.parse(data, filename=NEW, feature_version=(3, 10))
    inventory = dict(path=NEW, bytes=len(data))
    wire = json.dumps(dict(inventory, payload_b64=base64.b64encode(data).decode('ascii'))).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new PeMS held source batch exceeds bound')
    return wire, inventory


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
        raise RuntimeError('new PeMS selected request incomplete; no further remote or CLI action/replay')
    return json.loads(reply.stdout)


def require_new_task_absence():
    queue = json.loads((STATE / 'queue.json').read_text(encoding='utf-8'))
    if any(item.get('signature') == SIGNATURE or NEW in item.get('cmd', '') for item in queue['tasks']):
        raise RuntimeError('new PeMS held identity already exists; no duplicate')


def prepare_task(pool):
    command = shlex.join(['timeout', '1800s', 'env', *[key + '=' + value for key, value in ENV.items()],
        PYTHON, '-B', SNAPSHOT + '/' + NEW, '--fixed-k', '33', '--write'])
    argv = [CLI, 'submit', '--description', 'PeMS L0 fixed early-week K33 held log1p input diagnostic',
        '--cmd', command, '--cwd', ROOT, '--signature', SIGNATURE, '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
        '--allow-cpu-training', '--cpu-training-justification',
        'CPU-only fixed-subspace projection of a training-internal held week; no fit, eigensolve, rank selection or neural training.']
    for node in pool:
        argv.extend(('--allowed-node', node))
    return dict(command=command, argv=argv, allowed_nodes=list(pool), output=OUTPUT, fixed_K=33,
                physical_nodes=320, cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def prepare_remote():
    wire, inventory = source_batch()
    require_new_task_absence()
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', snapshot=SNAPSHOT, new_worker=inventory,
        output=OUTPUT, graph_task='t8514', fixed_K=33, physical_nodes=320, held_rows=2016,
        energy_signal='fit_median_filled_log1p_minus_original_analysis_center_scale_ones', validation_or_future_read=False))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with KeyObservationSession(keys) as connection:
        command = transport.python_command(INSTALL_SOURCE, SNAPSHOT, OUTPUT, environment=ENV)
        stdin, stdout, stderr = connection.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), 'new PeMS install stdout'),
            transport.channel_text(stderr.read(65537), 'new PeMS install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, connection.selected_gateway)
        if (installed.get('state') != 'NEW_PEMS_L0_HELD_ONE_SOURCE_INSTALLED_ONLY'
                or installed.get('installed') != inventory or installed.get('copied_byte_comparison') is not True):
            raise RuntimeError('new PeMS held installation incomplete')
        for node in NODES:
            command = transport.python_command(NODE_SOURCE, node, SNAPSHOT, json.dumps(inventory), BOUNDARY, GRAPH,
                OUTPUT, SCORING, environment=ENV)
            facts = retain('prepared_' + node, connection.node(node, command, timeout=35), connection.selected_gateway)
            if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != (
                    'NEW_PEMS_L0_HELD_SOURCE_INPUT_RESOURCE_ONLY', node, 1004, 1008)
                    or any(facts.get(key) is not True for key in ('new_source_visibility', 'held_and_fitted_input_visibility',
                        'existing_scoring_visible', 'output_unoccupied'))
                    or any(facts.get(key) is not False for key in ('payloads_read', 'old_environment_or_science_repeated', 'scientific_execution'))
                    or 'resource_ready_at_capture' not in facts):
                raise RuntimeError('new PeMS held visibility scope incomplete; stop all later requests')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('new PeMS held has no measured resource-ready node; no queue action')
    prepared = dict(state='PEMS_L0_FIXED_HELD_PREPARED_NOT_SUBMITTED', snapshot=SNAPSHOT,
        visible_node_pool=list(NODES), resource_ready_node_pool=ready, task=prepare_task(ready),
        capacity_reserved=False, original_runtime_reused=True)
    save('prepared', prepared)
    return prepared


def submit_prepared():
    """Root alone invokes this phase via exec_command require_escalated; no Session."""
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    pool = prepared.get('resource_ready_node_pool', [])
    if (prepared.get('state') != 'PEMS_L0_FIXED_HELD_PREPARED_NOT_SUBMITTED' or prepared.get('snapshot') != SNAPSHOT
            or prepared.get('visible_node_pool') != list(NODES) or not pool or any(node not in NODES for node in pool)
            or prepared.get('task') != prepare_task(pool) or prepared.get('capacity_reserved') is not False):
        raise RuntimeError('exact new PeMS held prepared task and measured pool required')
    require_new_task_absence()
    task = prepared['task']
    save('submission_intent', dict(task, state='SOLE_TASK_CONSUMED_BEFORE_CLI'))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / 'nodes.json'),
                       SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    try:
        reply = subprocess.run(task['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True,
            stdout=None if exc.stdout is None else transport.channel_text(exc.stdout, 'new PeMS CLI stdout'),
            stderr=None if exc.stderr is None else transport.channel_text(exc.stderr, 'new PeMS CLI stderr')))
        raise RuntimeError('sole PeMS held queue outcome uncertain; no replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole PeMS held queue outcome unconfirmed; no replay')
    receipt = dict(state='PEMS_L0_FIXED_HELD_SUBMITTED_ONLY', task_id=ids[0], output=OUTPUT, fixed_K=33,
        physical_nodes=320, signature=SIGNATURE, scientific_acceptance=False)
    save('receipt', receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    phase = parser.add_mutually_exclusive_group()
    phase.add_argument('--prepare-remote', action='store_true')
    phase.add_argument('--submit-prepared', action='store_true')
    args = parser.parse_args(argv)
    report, code = dict(state='LOCAL_PEMS_L0_FIXED_HELD_PREPARATION_ONLY', scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        if not args.prepare_remote and not args.submit_prepared:
            print(json.dumps(dict(report, new_worker=NEW, output=OUTPUT, fixed_K=33, physical_nodes=320)))
            return 0
        report = prepare_remote() if args.prepare_remote else submit_prepared()
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NO_FURTHER_REMOTE_OR_CLI_ACTION_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('submission_disposition' if args.submit_prepared else 'preparation_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
