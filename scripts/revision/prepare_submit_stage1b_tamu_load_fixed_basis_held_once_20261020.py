"""Prepare and submit the two fixed TAMU held views once, without science on login."""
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
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1b_tamu_load_fixed_basis_held_dispatch_20261020_r1'
ROOT = records.ROOT
PYTHON = records.PYTHON
NODES = records.NODES
VIEWS = records.VIEWS[:2]
NEW = 'stage1b_tamu_load_fixed_basis_held_20261020_r1.py'
SNAPSHOT = ROOT + '/code_snapshots/stage1b_tamu_load_fixed_basis_held_20261020_r1'
SHARED = ROOT + '/code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1'
PANEL = LOCAL / 'configs/stage1b_pems_tamu_matched_controls_20261020_r1.json'
PREFIX = 'sensing-compressibility/tamu-load-fixed-basis-held-20261020-r1/'
OUTPUTS = {view: ROOT + '/data/stage1b_tamu_load_fixed_basis_held_20261020_r1__' + view for view in VIEWS}
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
           MKL_NUM_THREADS='1', PYTHONPATH=SNAPSHOT + ':' + SHARED)

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('TAMU held install account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);member=json.loads(sys.stdin.buffer.read(65537))
if snapshot.exists() or any(pathlib.Path(name).exists() for name in outputs):raise RuntimeError('TAMU new held source/output already occupied')
body=base64.b64decode(member['payload_b64'],validate=True)
if member['name']!='stage1b_tamu_load_fixed_basis_held_20261020_r1.py' or len(body)!=member['bytes'] or len(body)>49152:raise RuntimeError('new TAMU held member differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('TAMU new held first source copy differs')
report=dict(state='TAMU_HELD_NEW_SOURCE_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,root,snapshot,name,size=sys.argv[1:6];root=pathlib.Path(root);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('TAMU held visibility account differs')
paths=[snapshot/'SOURCE_READY.json',snapshot/name,root/'code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py',pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')]
for view in ('train_janfeb_hold_marapr','train_janapr_hold_mayjun'):
    boundary=root/'data/stage1b_tamu_load_calendar_boundary_20261018_r1'/view
    graph=root/('data/stage1b_tamu_load_training_graph_20261018_r1__'+view)
    paths += [boundary/n for n in ('manifest.json','held_training_model_input_centered_mw.npy','held_training_observed.npy','held_training_timestamps_us.npy','node_ids.npy')]
    paths += [graph/n for n in ('complete.json','node_basis.npy','analysis_center_mw.npy','node_ids.npy')]
    if (root/('data/stage1b_tamu_load_fixed_basis_held_20261020_r1__'+view)).exists():raise RuntimeError('new TAMU held output occupied')
if not all(p.is_file() and os.access(p,os.R_OK) for p in paths) or (snapshot/name).stat().st_size!=int(size):raise RuntimeError('TAMU held actual dependency/source visibility incomplete')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='TAMU_HELD_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def panel():
    value = json.loads(PANEL.read_text(encoding='utf-8'))
    if value.get('frozen_before_new_tamu_held_scores') is not True:
        raise RuntimeError('new three-fold comparison definition must be frozen before TAMU scores')
    return value


def require_new_family():
    tasks = records.queue_tasks()
    if any((item.get('signature') or '').startswith(PREFIX) or NEW in (item.get('cmd') or '') for item in tasks):
        raise RuntimeError('TAMU held actual family already exists; no duplicate')


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected TAMU held request incomplete; no later remote or queue action')
    return json.loads(reply.stdout)


def task(view, nodes):
    command = shlex.join(['timeout', '1800s', 'env', *[k + '=' + v for k, v in ENV.items()],
                          PYTHON, '-B', SNAPSHOT + '/' + NEW, '--view', view, '--write'])
    argv = [records.CLI, 'submit', '--description', 'TAMU load fixed MW held projection ' + view,
            '--cmd', command, '--cwd', ROOT, '--signature', PREFIX + view, '--project', 'sensing-compressibility',
            '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
            '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
            '--allow-cpu-training', '--cpu-training-justification',
            'CPU-only fixed-basis projection of an already constructed training-internal MW view; no fit or eigensolve.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(view=view, signature=PREFIX + view, command=command, argv=argv, allowed_nodes=list(nodes),
                output=OUTPUTS[view], cpu_cores=1, ram_mib=4096, result_sync=False, max_auto_retry=0)


def prepare():
    frozen = panel()
    require_new_family()
    body = (LOCAL / 'scripts/revision' / NEW).read_bytes()
    ast.parse(body, filename=NEW, feature_version=(3, 10))
    member = dict(name=NEW, bytes=len(body), payload_b64=base64.b64encode(body).decode('ascii'))
    wire = json.dumps(member).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('TAMU one-source wire exceeds bound')
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', worker=NEW, source_bytes=len(body),
         snapshot=SNAPSHOT, outputs=OUTPUTS, comparison_panel=frozen, scoring_not_executed=True))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with KeyObservationSession(keys) as session:
        command = transport.python_command(INSTALL, SNAPSHOT, json.dumps(list(OUTPUTS.values())),
                                           environment={'PYTHONDONTWRITEBYTECODE': '1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = transport.Result(transport.channel_text(stdout.read(65537), 'TAMU install stdout'),
                                 transport.channel_text(stderr.read(65537), 'TAMU install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'), installed.get('name'), installed.get('bytes'), installed.get('first_copy_bytes_compared')) != (
                'TAMU_HELD_NEW_SOURCE_INSTALLED_ONLY', NEW, len(body), True):
            raise RuntimeError('new TAMU source installation unconfirmed')
        for node in NODES:
            command = transport.python_command(VISIBILITY, node, ROOT, SNAPSHOT, NEW, str(len(body)),
                                               environment={'PYTHONDONTWRITEBYTECODE': '1'})
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            if (facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid'), facts.get('arrays_read'),
                    facts.get('scientific_execution')) != ('TAMU_HELD_DEPENDENCIES_VISIBLE_ONLY', node, 1004, 1008, False, False):
                raise RuntimeError('TAMU held visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no input-visible node has one CPU and4GiB at capture')
    prepared = dict(state='TWO_TAMU_HELD_TASKS_PREPARED_NOT_SUBMITTED', tasks=[task(view, ready) for view in VIEWS],
                    original_runtime_reused=True, arrays_read=False, comparison_panel=frozen)
    save('prepared', prepared)
    return dict(state=prepared['state'], allowed_nodes=ready, tasks=2, scientific_execution=False)


def submit():
    frozen = panel()
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    require_new_family()
    tasks = prepared['tasks']
    nodes = tasks[0]['allowed_nodes']
    if (prepared.get('state') != 'TWO_TAMU_HELD_TASKS_PREPARED_NOT_SUBMITTED' or prepared.get('comparison_panel') != frozen
            or not nodes or any(node not in NODES for node in nodes) or tasks != [task(view, nodes) for view in VIEWS]):
        raise RuntimeError('exact prepared TAMU two tasks/frozen panel required')
    receipts = []
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(records.STATE),
                       SCHEDULEURM_NODES_FILE=str(records.STATE / 'nodes.json'), SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    for item in tasks:
        label = 'submission_' + item['view']
        save(label + '_intent', dict(item, state='SOLE_TASK_CONSUMED_BEFORE_CLI'))
        try:
            reply = subprocess.run(item['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label + '_result', dict(uncertain=True, stdout=repr(exc.stdout), stderr=repr(exc.stderr)))
            raise RuntimeError('TAMU queue outcome uncertain; no replay or later queue action') from exc
        save(label + '_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
        if reply.returncode or len(ids) != 1:
            raise RuntimeError('sole new TAMU queue outcome unconfirmed; no replay')
        receipt = dict(item, state='TAMU_HELD_SUBMITTED_NOT_ACCEPTED', task_id=ids[0], scientific_acceptance=False)
        save(label + '_receipt', receipt)
        receipts.append(receipt)
    save('receipts', receipts)
    return dict(state='TWO_TAMU_HELD_TASKS_SUBMITTED_ONLY', task_ids=[r['task_id'] for r in receipts], scientific_acceptance=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('prepare', 'submit'))
    args = parser.parse_args()
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        report = prepare() if args.phase == 'prepare' else submit()
        code = 0
    except Exception as exc:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY', error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(args.phase + '_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    sys.exit(main())
