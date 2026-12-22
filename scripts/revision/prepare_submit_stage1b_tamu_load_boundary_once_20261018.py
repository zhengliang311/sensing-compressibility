"""Prepare two new TAMU load sources; submit one separately authorized queue write."""
from __future__ import annotations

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
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1b_tamu_load_boundary_dispatch_20261018_r1'
UPLOAD = LOCAL / 'logs/stage1b_tamu_load_source_stream_upload_20261018_r1.disposition.json'
ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
RAW = ROOT + '/data/stage1b_tamu_load_raw_20261018_r1'
SNAPSHOT = ROOT + '/code_snapshots/stage1b_tamu_load_training_boundary_20261018_r1'
OUTPUT = ROOT + '/data/stage1b_tamu_load_calendar_boundary_20261018_r1'
SHARED_HELPER_DIR = ROOT + '/code_snapshots/stage1b_epa_calendar_boundary_20261017_r1'
SHARED_HELPER_FILE = SHARED_HELPER_DIR + '/stage1b_epa_calendar_boundary_core_20261017.py'
NAMES = ('stage1b_tamu_load_training_boundary_adapter_20261018.py',
         'run_stage1b_tamu_load_training_boundary_20261018.py')
ORIGINAL_FILES = (('Time Series/ACTIVISg2000_load_time_series_MW.csv', 106703681),
                  ('branch.csv', 266519), ('bus.csv', 145710))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
STATE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state')
SIGNATURE = 'sensing-compressibility/tamu-load-calendar-boundary-20261018-r1'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', PYTHONPATH=SNAPSHOT + ':' + SHARED_HELPER_DIR)
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('new TAMU boundary install account differs')
snapshot=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536:raise RuntimeError('new TAMU two-source batch exceeds bound')
members=json.loads(wire)
if output.exists() or not snapshot.parent.is_dir() or not output.parent.is_dir():
    raise RuntimeError('new TAMU boundary parent/output differs')
snapshot.mkdir();installed=[]
for member in members:
    name=member['name'];body=base64.b64decode(member['payload_b64'])
    if pathlib.PurePosixPath(name).name!=name or len(body)!=member['bytes']:
        raise RuntimeError('new TAMU boundary source member differs')
    path=snapshot/name
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new TAMU boundary sent/source bytes differ')
    installed.append(dict(name=name,bytes=len(body)))
report=dict(state='NEW_TAMU_BOUNDARY_TWO_SOURCES_INSTALLED_ONLY',installed=installed,
    copied_byte_comparison=True,accepted_helper_or_environment_reinstalled=False,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''
NODE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);members=json.loads(sys.argv[3])
raw=pathlib.Path(sys.argv[4]);helper=pathlib.Path(sys.argv[5]);output=pathlib.Path(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new TAMU boundary preparation node/account differs')
visible=(snapshot/'SOURCE_READY.json').is_file() and all((snapshot/name).is_file()
    and (snapshot/name).stat().st_size==size for name,size in members.items())
inputs=[raw/'complete.json',raw/'Time Series/ACTIVISg2000_load_time_series_MW.csv',raw/'bus.csv',raw/'branch.csv']
input_visible=all(path.is_file() and os.access(path,os.R_OK) for path in inputs)
helper_visible=helper.is_file() and os.access(helper,os.R_OK)
if not visible or not input_visible or not helper_visible or output.exists():
    raise RuntimeError('new TAMU boundary source/input/helper/output visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines()
    if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_TAMU_BOUNDARY_VISIBILITY_AND_RESOURCE_ONLY',node=node,uid=1004,gid=1008,
    new_source_visibility=True,published_raw_source_visible=True,existing_forward_helper_file_visible=True,
    output_unoccupied=True,mem_available_kib=memory,affinity_cpu_count=affinity,load1m=os.getloadavg()[0],
    resource_ready_at_capture=memory>=4194304 and affinity>=1,accepted_environment_import_repeated=False,
    raw_payload_or_header_reparsed=False,old_source_hashed=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def source_publication():
    """Bind the actual original transfer, not a new approval flag or source probe."""
    retained = json.loads(UPLOAD.read_text(encoding='utf-8'))
    exact = dict(state='TAMU_EXISTING_SOURCE_STREAM_TRANSFER_AND_HEADER_CONFIRMED_ONLY',
        destination=RAW, owner='stage1b_tamu_load_source_stream_upload_20261018_r1',
        files_sent=3, payload_bytes_sent=107115910, scientific_execution=False)
    published = retained.get('publication', {})
    publication = dict(schema='stage1b_tamu_existing_load_source_transfer_20261018_r1',
        state='TAMU_EXISTING_LOAD_SOURCE_TRANSFER_COMPLETE', owner=exact['owner'], target=RAW,
        file_count=3, payload_bytes=107115910, destination_readback_digests_match=True,
        complete_published_last=True, payload_fields_numerically_parsed=False,
        full_year_scanned=False, training_missingness_observed=False,
        calendar_continuity_observed=False, old_source_paths_modified=False, scientific_execution=False)
    header = dict(first_header_columns=1356, second_header_columns=1356, MW_contribution_columns=1350,
        distinct_BUS_I=1125, duplicate_contribution_keys=0, multiple_contribution_bus_count=180,
        maximum_contributions_per_bus=5, date_index=0, time_index=1,
        metadata_labels=['Date', 'Time', 'Num Load', 'Total MW Load', 'Total Mvar Load'],
        first_calendar_label=dict(Date='1/1/2016', Time='12:00:00 AM'))
    if (any(retained.get(key) != value for key, value in exact.items())
            or any(published.get(key) != value for key, value in publication.items())
            or published.get('load_header') != header):
        raise RuntimeError('actual TAMU source publication/header incomplete; stop before intent or Session')
    return dict(upload_record=UPLOAD.relative_to(LOCAL).as_posix(), destination=RAW,
        publication=published, original_files=[dict(relative_path=name, bytes=size) for name, size in ORIGINAL_FILES],
        candidate_header_not_training_eligibility=True)


def source_batch():
    inventory, bodies = [], []
    for name in NAMES:
        body = (LOCAL / 'scripts/revision' / name).read_bytes()
        ast.parse(body, filename=name, feature_version=(3, 10))
        inventory.append(dict(name=name, bytes=len(body)))
        bodies.append(body)
    wire = json.dumps([dict(item, payload_b64=base64.b64encode(body).decode('ascii'))
        for item, body in zip(inventory, bodies)]).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new TAMU two-source batch exceeds64KiB')
    return wire, inventory


def require_absence():
    queue = json.loads((STATE / 'queue.json').read_text(encoding='utf-8'))
    if any(task.get('signature') == SIGNATURE or NAMES[-1] in task.get('cmd', '') for task in queue['tasks']):
        raise RuntimeError('this new TAMU boundary already has a Scheduleurm identity')


def task_description(nodes):
    command = shlex.join(['timeout', '3600s', 'env', *[key + '=' + value for key, value in ENV.items()],
        PYTHON, '-B', SNAPSHOT + '/' + NAMES[-1], '--write'])
    args = [CLI, 'submit', '--description', 'TAMU load Jan-Jun fit-only calendar boundary with two independent inner folds',
        '--cmd', command, '--cwd', ROOT, '--signature', SIGNATURE, '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0',
        '--protect-from-auto-eviction', '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none',
        '--allow-cpu-training', '--cpu-training-justification',
        'CPU-only one-pass CSV contributions and fitting-only MW preprocessing for three views; no graph, eigensolve or neural training.']
    for node in nodes:
        args += ['--allowed-node', node]
    return dict(command=command, argv=args, allowed_nodes=list(nodes), output=OUTPUT,
        cpu_cores=1, ram_mib=4096, max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8')) > 65536:
        raise RuntimeError('new TAMU selected request incomplete; stop all later action without replay')
    return json.loads(reply.stdout)


def prepare_remote():
    source = source_publication()
    wire, inventory = source_batch()
    require_absence()
    save('preparation_intent', dict(state='NEW_TAMU_BOUNDARY_PREPARATION_CONSUMED_BEFORE_SESSION',
        snapshot=SNAPSHOT, output=OUTPUT, new_members=inventory, source_publication=source))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    ready = []
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(INSTALL_SOURCE, SNAPSHOT, OUTPUT, environment=ENV)
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537), 'TAMU install stdout'),
            access.transport.channel_text(stderr.read(65537), 'TAMU install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state') != 'NEW_TAMU_BOUNDARY_TWO_SOURCES_INSTALLED_ONLY'
                or installed.get('installed') != inventory or installed.get('copied_byte_comparison') is not True):
            raise RuntimeError('new TAMU exclusive installation differs')
        for node in NODES:
            command = access.transport.python_command(NODE_SOURCE, node, SNAPSHOT,
                json.dumps({item['name']: item['bytes'] for item in inventory}), RAW, SHARED_HELPER_FILE, OUTPUT, environment=ENV)
            facts = retain('prepared_' + node, session.node(node, command, timeout=35), session.selected_gateway)
            if ((facts.get('state'), facts.get('node'), facts.get('uid'), facts.get('gid')) != (
                    'NEW_TAMU_BOUNDARY_VISIBILITY_AND_RESOURCE_ONLY', node, 1004, 1008)
                    or any(facts.get(key) is not True for key in ('new_source_visibility', 'published_raw_source_visible',
                        'existing_forward_helper_file_visible', 'output_unoccupied'))
                    or any(facts.get(key) is not False for key in ('accepted_environment_import_repeated',
                        'raw_payload_or_header_reparsed', 'old_source_hashed', 'scientific_execution'))
                    or 'resource_ready_at_capture' not in facts):
                raise RuntimeError('new TAMU preparation scope differs; stop all later requests')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no currently measured ready TAMU input-visible CPU node')
    prepared = dict(state='NEW_TAMU_LOAD_BOUNDARY_PREPARED_NOT_SUBMITTED', snapshot=SNAPSHOT,
        source_inventory=inventory, source_publication=source, task=task_description(ready),
        capacity_reserved=False, worker_runtime_resource_check_required=True)
    save('prepared', prepared)
    return prepared


def submit_prepared():
    source = source_publication()
    prepared = json.loads(Path(str(BASE) + '.prepared.json').read_text(encoding='utf-8'))
    task = prepared['task']; nodes = task['allowed_nodes']
    if (prepared.get('state') != 'NEW_TAMU_LOAD_BOUNDARY_PREPARED_NOT_SUBMITTED'
            or prepared.get('snapshot') != SNAPSHOT or prepared.get('source_publication') != source
            or not nodes or len(nodes) != len(set(nodes)) or any(node not in NODES for node in nodes)
            or task != task_description(nodes) or prepared.get('capacity_reserved') is not False
            or prepared.get('worker_runtime_resource_check_required') is not True):
        raise RuntimeError('new TAMU prepared source/resource/sole command differs')
    require_absence()
    save('submission_intent', dict(task, state='SOLE_NEW_TAMU_BOUNDARY_CONSUMED_BEFORE_CLI'))
    environment = dict(os.environ, SCHEDULEURM_STATE_DIR=str(STATE), SCHEDULEURM_NODES_FILE=str(STATE / 'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:
        environment.pop(name, None)
    try:
        reply = subprocess.run(task['argv'], cwd=LOCAL, env=environment, capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submission_result', dict(uncertain=True,
            stdout=None if exc.stdout is None else access.transport.channel_text(exc.stdout, 'TAMU CLI stdout'),
            stderr=None if exc.stderr is None else access.transport.channel_text(exc.stderr, 'TAMU CLI stderr')))
        raise RuntimeError('sole TAMU boundary queue outcome uncertain; never replay') from exc
    save('submission_result', dict(returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    ids = re.findall(r'submitted (t\d+)', reply.stdout, re.IGNORECASE)
    if reply.returncode or len(ids) != 1:
        raise RuntimeError('sole TAMU boundary queue outcome unconfirmed; never replay')
    receipt = dict(state='NEW_TAMU_LOAD_BOUNDARY_SUBMITTED_ONLY', task_id=ids[0], signature=SIGNATURE,
        output=OUTPUT, allowed_nodes=nodes, source_upload_record=UPLOAD.relative_to(LOCAL).as_posix(), scientific_acceptance=False)
    save('receipt', receipt)
    return receipt


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--prepare-remote', action='store_true')
    group.add_argument('--submit-prepared', action='store_true')
    args = parser.parse_args(argv)
    report, code = dict(state='LOCAL_NEW_TAMU_BOUNDARY_SCOPE_ONLY', scientific_acceptance=False), 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical project cwd required')
        if not args.prepare_remote and not args.submit_prepared:
            print(json.dumps(dict(report, snapshot=SNAPSHOT, output=OUTPUT, new_sources=NAMES)))
            return 0
        report = prepare_remote() if args.prepare_remote else submit_prepared()
        code = 0
    except Exception as exc:
        report.update(state='HOLD_NEW_TAMU_BOUNDARY_NO_LATER_REMOTE_OR_QUEUE_ACTION_NO_REPLAY',
            error_type=type(exc).__name__, error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save('submission_disposition' if args.submit_prepared else 'preparation_disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
