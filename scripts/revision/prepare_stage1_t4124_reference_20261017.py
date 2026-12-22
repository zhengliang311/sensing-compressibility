"""Prepare a new reference snapshot/fixture, then submit its sole reviewed solve."""
import argparse
import base64
import hashlib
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

LOCAL = Path(__file__).resolve().parents[2]
BASE = 'logs/stage1_t4124_reference_preparation_20261017_r1'
SNAPSHOT = 'code_snapshots/stage1_t4124_reference_20261017_r1'
NAMES = ('stage1_t4124_reference_worker_20261017.py',
         'stage1_t4124_reference_solver_20261017.py',
         'stage1_interval_reference_diagnostics_20261017.py')
PREFIX = 't4124_reference_20261017_r1'
NODES = tuple(f'node{i:03d}' for i in range(1, 7))
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1',
    MKL_NUM_THREADS='1', PETSC_DIR='/cm/shared/apps/petsc-3.14.0', PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
ACCOUNT_SOURCE = r'''
import json,os,pathlib,socket,subprocess,sys,time
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('reference admission login/account differs')
root=pathlib.Path(sys.argv[1]);prefix=sys.argv[2];run_id=sys.argv[3]
reply=subprocess.run(['squeue','-h','-u','zhengliang01','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:raise RuntimeError('current own legacy accounting incomplete')
rows=[]
for line in reply.stdout.splitlines():
    fields=line.split('|')
    if len(fields)!=5 or not fields[4].isdigit():raise RuntimeError('legacy own accounting row differs')
    rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
paths=[root/'.scheduleurm_claims/stage1_v10k_reference'/prefix,root/'.scheduleurm_runs/stage1_v10k_reference'/run_id]
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,at_epoch=time.time(),own_legacy_queue=rows,
 new_reference_existing=[str(p) for p in paths if p.exists()],old_scientific_coordinates_read=False),sort_keys=True))
'''
INSTALL_SOURCE = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('reference install host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];members=json.loads(sys.argv[3])
snapshot.mkdir(exist_ok=False);installed=[]
for name,encoded in members:
    body=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(body)
    installed.append(dict(name=name,bytes=len(body)))
print(json.dumps(dict(state='REFERENCE_SNAPSHOT_INSTALLED_ONLY',members=installed,scientific_execution=False),sort_keys=True))
'''
NODE_SOURCE = r'''
import importlib.util,json,os,pathlib,socket,sys,time
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];relative=sys.argv[3];run_id=sys.argv[4]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('new reference preparation node/account differs')
spec=importlib.util.spec_from_file_location('new_reference_worker',root/relative)
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.MANIFEST_REL).read_text())
w.check_manifest(root,manifest,node,run_id,'t0')
import numpy
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,executable=sys.executable)
if runtime['python']!='3.10.14' or runtime['numpy']!='2.1.3' or pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve():
    raise RuntimeError('original reference runtime unavailable')
try:
    logical,selected,facts=w.prepare_cpu_selection(root,node,run_id)
    result=dict(state='READY_REFERENCE_CPU_PREPARATION_ONLY',node=node,logical_cpus=logical,physical_cpus=selected,facts=facts)
except w.v3.DirectRunError as exc:
    result=dict(state='HELD_REFERENCE_CPU_PREPARATION_ONLY',node=node,reason=str(exc))
print(json.dumps(dict(result,runtime=runtime,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with (LOCAL / (BASE + '.' + label + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True); stream.write('\n')


def session():
    return access.KeyObservationSession({name: Path(r'C:\Users\Liang\.ssh\id_ed25519')
        for name in ('GPU2', 'GPU1', '311linux', 'HPC')})


def request(connection, label, source, *args, node=None):
    command = access.transport.python_command(source, *args, environment=ENV)
    reply = connection.node(node, command, timeout=60) if node else connection.login(command, timeout=60)
    save(label, dict(selected_gateway=connection.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError(label + ' incomplete; stop all remote action without replay')
    return json.loads(reply.stdout)


def account(connection, label, run_id):
    queue = json.loads(access.QUEUE_PATH.read_text())
    active = [{key: task.get(key) for key in ('id','status','node','cpu_cores','signature')}
        for task in queue['tasks'] if task.get('project') == 'sensing-compressibility'
        and task.get('status') in ('queued','launching','running','running?')]
    save(label + '_local_scheduler', dict(project_active=active, at_epoch=time.time()))
    facts = request(connection, label, ACCOUNT_SOURCE, access.ROOT, PREFIX, run_id)
    if facts.get('new_reference_existing') != []:
        raise RuntimeError('new reference coordinate occupied; no solve replay')


def submit(label, command, signature, cpu, memory, nodes):
    save(label + '_intent', dict(state='SOLE_SUBMISSION_CONSUMED_BEFORE_CLI', command=command,
        signature=signature, allowed_nodes=list(nodes), cpu_cores=cpu, ram_mb=memory,
        max_auto_retry=0, result_directory_sync=False))
    args = [CLI,'submit','--description',label,'--cmd',command,'--cwd',access.ROOT,
        '--signature',signature,'--project','sensing-compressibility','--cpu',str(cpu),
        '--ram-mb',str(memory),'--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none']
    for node in nodes: args += ['--allowed-node',node]
    try:
        result = subprocess.run(args,cwd=LOCAL,capture_output=True,text=True,timeout=60)
    except subprocess.TimeoutExpired as exc:
        save(label + '_result',dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
        raise RuntimeError('new reference submit uncertain; never replay') from exc
    save(label + '_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    ids = re.findall(r'submitted (t\d+)',result.stdout,re.IGNORECASE)
    if result.returncode or len(ids)!=1:
        raise RuntimeError('sole reference task identity unconfirmed; never replay')
    receipt = dict(state='SUBMITTED_ONLY',task_id=ids[0],signature=signature,
        allowed_nodes=list(nodes),scientific_acceptance=False)
    save(label + '_receipt',receipt)
    return receipt


def environment_command(arguments):
    return 'env ' + ' '.join(shlex.quote(key+'='+value) for key,value in ENV.items()) + ' ' + shlex.join(arguments)


def prepare():
    old = json.loads((LOCAL/'logs/stage1_seq17_half2_freshcore_dispatch_20261016_r1.manifest.json').read_text())
    failure = json.loads((LOCAL/'logs/stage1_t4124_numerical_failure_disposition_20261017_r1.json').read_text())
    diagnostic = json.loads((LOCAL/'logs/stage1_t6241_scalar_diagnostic_summary_20261017_r1.json').read_text())
    run_id = 't4124_reference_20261017_' + time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    files = dict(old['files']); members=[]
    for name in NAMES:
        body=(LOCAL/'scripts/revision'/name).read_bytes()
        files[SNAPSHOT+'/'+name]=hashlib.sha256(body).hexdigest()
        members.append((name,base64.b64encode(body).decode()))
    manifest = dict(execution_protocol='scheduleurm_t4124_reference_v1',source_task='t4124',
        source_diagnostic_task='t6241',scope='NUMERICAL_REFERENCE_ONLY',prefix=PREFIX,
        interval=[.95625,.9625],requested_node=None,allowed_nodes=list(NODES),logical_cpu_list=None,
        code_snapshot=SNAPSHOT,run_id=run_id,scheduler_task_id=None,noncanonical=True,
        scientific_acceptance_or_merge_performed=False,files=files,
        scientific_dependencies=old['scientific_dependencies'],admission=old['admission'],
        failure_provenance=failure,diagnostic_provenance=diagnostic,
        allocated_logical_cpus=24,scientific_physical_cores=12,memory_gib=64,
        minimum_live_available_memory_gib=96,load_is_independent_veto=False,
        walltime_seconds=86400,watchdog_seconds=82800,heartbeat_seconds=300,tol=1e-9,
        residual_gate=1e-7,cpu_resource_policy='human_authorized_measured_cpu_pool_20261016_r3',
        max_parallel_jobs=6,max_jobs_per_node=1)
    save('preparation_intent',dict(state='NEW_PREPARATION_CONSUMED_BEFORE_SESSION',run_id=run_id))
    save('manifest',manifest)
    members.append(('direct_execution.json',base64.b64encode(json.dumps(manifest,sort_keys=True).encode()).decode()))
    with session() as connection:
        account(connection,'preinstall_account',run_id)
        installed=request(connection,'installation',INSTALL_SOURCE,access.ROOT,SNAPSHOT,json.dumps(members))
        if installed.get('members') != [dict(name=name,bytes=len(base64.b64decode(body))) for name,body in members]:
            raise RuntimeError('reference source installation differs')
        ready=[]
        for node in NODES:
            facts=request(connection,'prepared_'+node,NODE_SOURCE,access.ROOT,node,SNAPSHOT+'/'+NAMES[0],run_id,node=node)
            if facts['state']=='READY_REFERENCE_CPU_PREPARATION_ONLY':ready.append(node)
        if not ready:raise RuntimeError('no measured eligible reference CPU node; stop without submission')
    save('prepared',dict(state='NEW_REFERENCE_INSTALLED_FIXTURE_READY',run_id=run_id,ready_nodes=ready))
    command=environment_command([PYTHON,'-u',access.ROOT+'/'+SNAPSHOT+'/'+NAMES[1],'--fixture-only'])
    return submit('fixture',command,'sensing-compressibility/t4124-reference-interface-20261017',1,1024,ready)


def submit_reference():
    fixture=json.loads((LOCAL/'logs/stage1_t4124_reference_fixture_qualified_20261017_r1.json').read_text())
    if fixture.get('state')!='PASS_SAME_RUNTIME_SMALL_INTERFACE_FIXTURE' or fixture.get('original_exit_code')!=0:
        raise RuntimeError('actual same-runtime fixture and exit qualification required')
    manifest=json.loads((LOCAL/(BASE+'.manifest.json')).read_text())
    save('reference_intent',dict(state='NEW_SOLE_REFERENCE_OPPORTUNITY_CONSUMED_BEFORE_SESSION',run_id=manifest['run_id']))
    with session() as connection:
        account(connection,'actual_account',manifest['run_id'])
        ready=[]
        for node in NODES:
            facts=request(connection,'actual_'+node,NODE_SOURCE,access.ROOT,node,SNAPSHOT+'/'+NAMES[0],manifest['run_id'],node=node)
            if facts['state']=='READY_REFERENCE_CPU_PREPARATION_ONLY':ready.append(node)
        if not ready:raise RuntimeError('no current measured eligible reference CPU node; no submit')
    command=environment_command([PYTHON,'-u',access.ROOT+'/'+SNAPSHOT+'/'+NAMES[0],
        '--manifest',access.ROOT+'/'+SNAPSHOT+'/direct_execution.json','--run-id',manifest['run_id']])
    command += ' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'
    return submit('reference',command,'sensing-compressibility/t4124-interval-reference-20261017',12,65536,ready)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('prepare-fixture','submit-reference'))
    args=parser.parse_args();code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        print(json.dumps(prepare() if args.phase=='prepare-fixture' else submit_reference(),sort_keys=True));code=0
    except Exception as exc:
        report=dict(state='HOLD_REFERENCE_NO_RECONNECT_OR_REPLAY',phase=args.phase,error_type=type(exc).__name__,error=str(exc))
        try:save(args.phase+'_disposition',report)
        except FileExistsError:pass
        print(json.dumps(report,sort_keys=True))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    raise SystemExit(code)
