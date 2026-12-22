"""Install one new adapter and submit the frozen three-fold controls once."""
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
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared
import stage1b_pems_tamu_matched_controls_20261020_r1 as worker

LOCAL, ROOT, PYTHON, NODES = shared.LOCAL, shared.ROOT, shared.PYTHON, shared.NODES
BASE = LOCAL / 'logs/stage1b_pems_tamu_matched_controls_dispatch_20261020_r1'
NEW = worker.SCHEMA + '.py'
SNAPSHOT = str(worker.SNAPSHOT)
OLD = str(worker.OLD_CORE)
CASES = tuple(worker.CASES)
PRIMARY = dict(pems_l0='t9762', tamu_janfeb='t11423', tamu_janapr='t11424')
PREFIX = 'sensing-compressibility/pems-tamu-matched-controls-20261020-r1/'
MAIN_ACCEPTANCE = LOCAL / 'logs/stage1b_tamu_load_fixed_basis_held_scientific_acceptance_20261020_r1.json'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
           PYTHONPATH=SNAPSHOT + ':' + str(worker.OLD_CORE.parent))

INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new control install account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new control source/output occupied or wire oversized')
member=json.loads(wire);body=base64.b64decode(member['payload_b64'],validate=True)
if member['name']!='stage1b_pems_tamu_matched_controls_20261020_r1.py' or len(body)!=member['bytes']:raise RuntimeError('new control member differs')
snapshot.mkdir();path=snapshot/member['name']
with path.open('xb') as stream:stream.write(body)
if path.read_bytes()!=body:raise RuntimeError('new control first source copy differs')
report=dict(state='NEW_THREE_FOLD_CONTROL_ADAPTER_INSTALLED_ONLY',name=member['name'],bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY = r'''
import json,os,pathlib,socket,sys
node,snapshot,name,size=sys.argv[1:5];needed=json.loads(sys.argv[5]);outputs=json.loads(sys.argv[6]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new control visibility node/account differs')
paths=[snapshot/'SOURCE_READY.json',snapshot/name]+[pathlib.Path(p) for p in needed]
if not all(p.is_file() and os.access(p,os.R_OK) for p in paths) or (snapshot/name).stat().st_size!=int(size) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new controls actual input/source/output visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='NEW_THREE_FOLD_CONTROL_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def prerequisites():
    frozen = shared.panel()
    before = json.loads(Path(str(shared.BASE) + '.prepared.json').read_text(encoding='utf-8'))
    accepted = json.loads(MAIN_ACCEPTANCE.read_text(encoding='utf-8'))
    if (before.get('comparison_panel') != frozen
            or accepted.get('state') != 'SCIENTIFICALLY_ACCEPTED_FIXED_BASIS_HELD_DIAGNOSTICS_ONLY'
            or accepted.get('accepted_task_ids') != ['t11423', 't11424'] or accepted.get('independent_review_passed') is not True):
        raise RuntimeError('original pre-score frozen panel and both actual accepted TAMU main results required')
    return frozen


def require_new_family():
    if any((t.get('signature') or '').startswith(PREFIX) or NEW in (t.get('cmd') or '') for t in shared.records.queue_tasks()):
        raise RuntimeError('new three-fold control family already has actual queue identity')


def inputs():
    needed = [PYTHON, OLD]
    outputs = []
    for case in CASES:
        item = worker.CASES[case]
        source, graph, primary, output = worker.paths_for(case)
        needed += [str(source / p) for p in ('manifest.json', item['axis'], item['held'], 'held_training_observed.npy', 'held_training_timestamps_us.npy')]
        needed += [str(graph / p) for p in ('complete.json', item['axis'], item['center'], 'node_basis.npy', 'eigenvalues.npy', item['physical'])]
        if case == 'pems_l0':
            needed += [str(graph / 'fitting_impute_log1p.npy')]
        needed.append(str(primary))
        outputs.append(str(output))
    return sorted(set(needed)), outputs


def task(case, nodes):
    command = shlex.join(['timeout', '7200s', 'env', *[k + '=' + v for k,v in ENV.items()], PYTHON, '-B',
        SNAPSHOT + '/' + NEW, '--case', case, '--primary-task', PRIMARY[case], '--write'])
    argv = [shared.records.CLI, 'submit', '--description', 'New physical plus99 conditional random controls ' + case,
        '--cmd', command, '--cwd', ROOT, '--signature', PREFIX + case, '--project', 'sensing-compressibility',
        '--cpu', '1', '--ram-mb', '4096', '--vram', '0', '--max-auto-retry', '0', '--protect-from-auto-eviction',
        '--allow-no-ckpt', '--skip-launch-staging', '--env-spec', 'none', '--allow-cpu-training',
        '--cpu-training-justification', 'CPU-only predeclared physical and conditional random matched controls with accepted fixed training graph and held summary; no neural training.']
    for node in nodes:
        argv += ['--allowed-node', node]
    return dict(case=case, primary_task=PRIMARY[case], signature=PREFIX + case, command=command, argv=argv,
                allowed_nodes=list(nodes), output=str(worker.paths_for(case)[3]), cpu_cores=1, ram_mib=4096,
                max_auto_retry=0, result_sync=False)


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('new control selected request incomplete; no later remote or queue action')
    return json.loads(reply.stdout)


def prepare():
    frozen = prerequisites()
    require_new_family()
    body = (LOCAL / 'scripts/revision' / NEW).read_bytes()
    ast.parse(body, filename=NEW, feature_version=(3,10))
    member = dict(name=NEW, bytes=len(body), payload_b64=base64.b64encode(body).decode('ascii'))
    wire = json.dumps(member).encode('ascii')
    if len(wire) > 65536:
        raise RuntimeError('new single control adapter wire exceeds64KiB')
    needed, outputs = inputs()
    save('preparation_intent', dict(state='CONSUMED_BEFORE_SESSION', new_member=dict(name=NEW, bytes=len(body)),
                                   outputs=outputs, primary_tasks=PRIMARY, comparison_panel=frozen))
    keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    ready = []
    with shared.KeyObservationSession(keys) as session:
        command = shared.transport.python_command(INSTALL, SNAPSHOT, json.dumps(outputs), environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin, stdout, stderr = session.hpc.exec_command(command, timeout=60)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = shared.transport.Result(shared.transport.channel_text(stdout.read(65537),'controls install stdout'),
            shared.transport.channel_text(stderr.read(65537),'controls install stderr'), stdout.channel.recv_exit_status())
        installed = retain('installation_result', reply, session.selected_gateway)
        if (installed.get('state'),installed.get('name'),installed.get('bytes'),installed.get('first_copy_bytes_compared')) != (
                'NEW_THREE_FOLD_CONTROL_ADAPTER_INSTALLED_ONLY',NEW,len(body),True):
            raise RuntimeError('new control adapter source install unconfirmed')
        for node in NODES:
            command = shared.transport.python_command(VISIBILITY,node,SNAPSHOT,NEW,str(len(body)),json.dumps(needed),json.dumps(outputs),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            facts = retain('prepared_'+node,session.node(node,command,timeout=35),session.selected_gateway)
            if (facts.get('state'),facts.get('node'),facts.get('uid'),facts.get('gid'),facts.get('arrays_read'),facts.get('scientific_execution')) != (
                    'NEW_THREE_FOLD_CONTROL_DEPENDENCIES_VISIBLE_ONLY',node,1004,1008,False,False):
                raise RuntimeError('new three-fold control visibility scope differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no measured input-visible CPU node ready for new control tasks')
    prepared = dict(state='THREE_FOLD_CONTROLS_PREPARED_NOT_SUBMITTED',tasks=[task(case,ready) for case in CASES],comparison_panel=frozen)
    save('prepared',prepared)
    return dict(state=prepared['state'],tasks=3,allowed_nodes=ready,scientific_execution=False)


def submit():
    frozen = prerequisites()
    prepared = json.loads(Path(str(BASE)+'.prepared.json').read_text(encoding='utf-8'))
    require_new_family()
    tasks = prepared['tasks']; nodes = tasks[0]['allowed_nodes']
    if (prepared.get('state') != 'THREE_FOLD_CONTROLS_PREPARED_NOT_SUBMITTED' or prepared.get('comparison_panel') != frozen
            or not nodes or any(n not in NODES for n in nodes) or tasks != [task(case,nodes) for case in CASES]):
        raise RuntimeError('exact three frozen prepared control tasks required')
    environment = dict(os.environ,SCHEDULEURM_STATE_DIR=str(shared.records.STATE),SCHEDULEURM_NODES_FILE=str(shared.records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in shared.PASSWORD_ENVIRONMENTS:
        environment.pop(name,None)
    receipts = []
    for item in tasks:
        label = 'submission_'+item['case']
        save(label+'_intent',dict(item,state='SOLE_CONTROL_TASK_CONSUMED_BEFORE_CLI'))
        try:
            reply = subprocess.run(item['argv'],cwd=LOCAL,env=environment,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label+'_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
            raise RuntimeError('control queue outcome uncertain; no replay or later queue action') from exc
        save(label+'_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        ids = re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
        if reply.returncode or len(ids)!=1:
            raise RuntimeError('sole control queue outcome unconfirmed; no replay')
        receipt = dict(item,state='CONTROL_TASK_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False)
        save(label+'_receipt',receipt); receipts.append(receipt)
    save('receipts',receipts)
    return dict(state='THREE_FOLD_CONTROL_TASKS_SUBMITTED_ONLY',task_ids=[r['task_id'] for r in receipts],scientific_acceptance=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit'));args=parser.parse_args();code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=prepare() if args.phase=='prepare' else submit();code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));sys.exit(code)
