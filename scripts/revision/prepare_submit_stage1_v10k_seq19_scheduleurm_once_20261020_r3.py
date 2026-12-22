"""Fixed seq19 Scheduleurm preparation and its separate sole submission."""
import argparse
import ast
import base64
import csv
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records

LOCAL=Path(__file__).resolve().parents[2]
ROOT=access.ROOT
NAME='stage1_v10k_seq19_scheduleurm_20261020_r3'
BASE=LOCAL/('logs/'+NAME+'.dispatch')
SNAPSHOT='code_snapshots/'+NAME
CONFIG=LOCAL/('configs/'+NAME+'.json')
WORKER=NAME+'.py'
MANIFEST=SNAPSHOT+'/configs/seq19.json'
PREFIX='all4_w10_10000000_10062500_recert_r2'
SIGNATURE='sensing-compressibility/v10k-seq19-first-child-20261020-r3'
NODES=records.NODES
ACCOUNT_NODES=NODES+('node007',)
PYTHON='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
ENV=dict(PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='12',OPENBLAS_NUM_THREADS='12',MKL_NUM_THREADS='12',
    CUDA_VISIBLE_DEVICES='-1',PETSC_DIR='/cm/shared/apps/petsc-3.14.0',PETSC_ARCH='test',
    SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2',
    PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',
    LD_LIBRARY_PATH='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/test/lib:/cm/shared/apps/petsc-3.14.0/test/lib')
ACCOUNT_SOURCE=access.ACCOUNT_SOURCE.replace(
    "if (root/snapshot).exists() and not installed: existing.append(snapshot)",
    """existing.extend(str(p.relative_to(root)) for p in (root/'logs').glob('*'+coordinate+'*'))
legacy_snapshot=root/'code_snapshots/stage1_v10k_remaining_first_child_seq19_20261006'
if legacy_snapshot.exists():existing.append(str(legacy_snapshot.relative_to(root)))
existing.extend(str(p.relative_to(root)) for p in (root/'code_snapshots').glob('*'+coordinate+'*'))
if (root/snapshot).exists() and not installed: existing.append(snapshot)""")

INSTALL=r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('seq19 install host/account differs')
snapshot=pathlib.Path(sys.argv[1]);wire=sys.stdin.buffer.read(65537)
if len(wire)>65536 or snapshot.exists():raise RuntimeError('seq19 source wire too large or snapshot occupied')
members=json.loads(wire)
if [m['name'] for m in members]!=['stage1_v10k_seq19_scheduleurm_20261020_r3.py','configs/seq19.json']:
    raise RuntimeError('fixed seq19 new source/config members differ')
snapshot.mkdir();(snapshot/'configs').mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['body_base64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('seq19 new source size differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('seq19 first source copy bytes differ')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='SEQ19_NEW_TWO_MEMBERS_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

NODE=r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node=sys.argv[2];snapshot=sys.argv[3];run_id=sys.argv[4];members=json.loads(sys.argv[5])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq19 node/account differs')
for member in members:
    path=root/snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes']:raise RuntimeError('seq19 new members not visible')
spec=importlib.util.spec_from_file_location('new_seq19_fixed_worker',root/snapshot/'stage1_v10k_seq19_scheduleurm_20261020_r3.py')
w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/w.MANIFEST_REL).read_text())
if w.validate_work_order(manifest)!=run_id:raise RuntimeError('seq19 new manifest/run differs')
solver=w.imported_source_paths()
files=[solver,root/w.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',w.v3.PYTHON_BIN]
files += [root/path for path in w.v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('seq19 original scientific dependencies not visible')
if (root/w.v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('seq19 original cache size differs')
if pathlib.Path(sys.executable).resolve()!=w.v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or w.v3.np.__version__!='2.1.3':
    raise RuntimeError('seq19 accepted runtime binding differs')
try:
    facts=w.prepare_cpu_selection(root,node,run_id)
    report=dict(state='SEQ19_READY_MEASURED_CORE_RESOURCES_ONLY',node=node,facts=facts)
except w.v3.DirectRunError as exc:
    report=dict(state='SEQ19_HELD_MEASURED_CORE_RESOURCES_ONLY',node=node,reason=str(exc))
print(json.dumps(dict(report,scientific_execution=False,accepted_assets_rehashed=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def load(label):return json.loads(Path(str(BASE)+'.'+label+'.json').read_text(encoding='utf-8'))


def validate_local_target():
    config=json.loads(CONFIG.read_text(encoding='utf-8'))
    frozen=json.loads((LOCAL/'configs/stage1_v10k_remaining_children_binding_20261006.json').read_text(encoding='utf-8'))
    task=next(row for row in frozen['tasks'] if row['sequence']==19)
    with (LOCAL/'configs/stage1_v10k_parallel_batch_20260901.csv').open(encoding='utf-8-sig',newline='') as stream:
        row=next(row for row in csv.DictReader(stream) if row['sequence']=='19')
    expected=dict(sequence=19,prefix=PREFIX,interval=[1.,1.00625],parent_prefix='all4_w10_10000_10125',
        child_index=1,execution_role='parallel_v3_regular',dependency_sequence=None,dependency_prefix=None)
    if (any(config.get(k)!=v or task.get(k)!=v for k,v in expected.items())
            or row['proposed_prefix']!=PREFIX or [float(row['lower']),float(row['upper'])]!=expected['interval']
            or row['depends_on']!='parallel_v3_three_way_pilot_terminal_pass'):
        raise RuntimeError('new seq19 Scheduleurm binding must equal original frozen target')
    release=json.loads((LOCAL/config['pilot_release_record']).read_text(encoding='utf-8'))
    if release['state']!='RELEASE_VERIFIED' or release['pilot_release']['logical_sequences']!=[3,5,7]:
        raise RuntimeError('original accepted three-pilot release required')
    if (config.get('schema')!=NAME or config.get('execution_protocol')!='scheduleurm_fixed_first_child19_20261020_r3'
            or config.get('pilot_release_state')!='RELEASE_VERIFIED' or config.get('pilot_release_sequences')!=[3,5,7]):
        raise RuntimeError('fixed seq19 schema/release differs')
    return config


def require_unattempted():
    for suffix in ('intent','receipt'):
        if (LOCAL/f'logs/stage1_v10k_remaining_first_child_seq19_actual_20261006.{suffix}.json').exists():
            raise RuntimeError('original seq19 actual identity already consumed; no submitter switch')
    for task in records.queue_tasks():
        if task.get('signature')==SIGNATURE or '10000000_10062500' in (task.get('cmd') or ''):
            raise RuntimeError('seq19 already has a current queue coordinate')


def retain(label,reply,gateway,limit=131072):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>limit:
        raise RuntimeError('seq19 selected request failed/incomplete; no later request or replay')
    return json.loads(reply.stdout)


def request(session,label,source,*args,node=None):
    command=access.transport.python_command(source,*args,environment=ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    return retain(label,reply,session.selected_gateway,limit=524288 if source==access.ACCOUNT_BOUND_SOURCE else 131072)


def current_active():
    return [{key:row.get(key) for key in ('id','node','status','cpu_cores','remote_pids','process_group','started_at','launching_started_at')}
        for row in records.queue_tasks() if row.get('node') in ACCOUNT_NODES and row.get('status') in ('running','launching','running?')]


def reconcile_account(before,after,observed):
    earlier={row['id']:row for row in before}
    for row in after:
        facts=observed[row['node']];old=earlier.get(row['id'])
        changed=old is None or any(old.get(key)!=row.get(key) for key in ('node','remote_pids','process_group'))
        started=row.get('started_at') or row.get('launching_started_at')
        if changed and (not isinstance(started,(int,float)) or started>facts['captured_at_epoch']):
            raise RuntimeError('scheduler allocation changed after its actual account capture')
        roots=set(row.get('remote_pids') or [])|({row['process_group']} if row.get('process_group') else set())
        if not roots or not roots.intersection(item['pid'] for item in facts['processes']):
            raise RuntimeError('current Scheduleurm allocation is not reconciled to actual own processes')


def phase_command(run_id):
    return 'env '+' '.join(shlex.quote(key+'='+value) for key,value in ENV.items())+' '+shlex.join([
        PYTHON,'-u',ROOT+'/'+SNAPSHOT+'/'+WORKER,'--manifest',ROOT+'/'+MANIFEST,'--run-id',run_id
    ])+' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare():
    require_unattempted();config=validate_local_target()
    run_id='seq19_10000000_10062500_r2_scheduleurm_'+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime())
    manifest=dict(config,run_id=run_id)
    source=(LOCAL/'scripts/revision'/WORKER).read_bytes();ast.parse(source,feature_version=(3,10))
    bodies=((WORKER,source),('configs/seq19.json',(json.dumps(manifest,sort_keys=True)+'\n').encode()))
    members=[dict(name=name,bytes=len(body)) for name,body in bodies]
    wire=json.dumps([dict(name=name,bytes=len(body),body_base64=base64.b64encode(body).decode()) for name,body in bodies]).encode()
    if len(wire)>65536:raise RuntimeError('seq19 two-member wire exceeds64KiB')
    save('preparation_intent',dict(state='CONSUMED_BEFORE_SESSION',run_id=run_id,prefix=PREFIX,source_members=members,scientific_execution=False))
    save('manifest',manifest)
    before=current_active();save('scheduler_before',before)
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    ready=[];accounts={}
    with access.KeyObservationSession(keys) as session:
        pre=request(session,'preinstall_account_target',ACCOUNT_SOURCE,ROOT,PREFIX,SNAPSHOT,'0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:raise RuntimeError('seq19 original coordinate family occupied/incomplete')
        command=access.transport.python_command(INSTALL,ROOT+'/'+SNAPSHOT,environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'seq19 install stdout'),
            access.transport.channel_text(stderr.read(65537),'seq19 install stderr'),stdout.channel.recv_exit_status())
        installed=retain('installation',reply,session.selected_gateway)
        if (installed.get('state'),installed.get('members'),installed.get('first_copy_bytes_compared'))!=('SEQ19_NEW_TWO_MEMBERS_INSTALLED_ONLY',members,True):
            raise RuntimeError('seq19 exclusive new installation differs')
        for node in ACCOUNT_NODES:
            facts=request(session,'account_'+node,access.ACCOUNT_BOUND_SOURCE,node,'-1',node=node)
            access.passive_account_bound_summary(facts)
            accounts[node]=facts
        after=current_active();reconcile_account(before,after,accounts);save('scheduler_after',after)
        for node in NODES:
            facts=request(session,'resources_'+node,NODE,ROOT,node,SNAPSHOT,run_id,json.dumps(members),node=node)
            if facts.get('node')!=node or facts.get('scientific_execution') is not False:raise RuntimeError('seq19 resource scope differs')
            if facts.get('state')=='SEQ19_READY_MEASURED_CORE_RESOURCES_ONLY':ready.append(node)
            elif facts.get('state')!='SEQ19_HELD_MEASURED_CORE_RESOURCES_ONLY':raise RuntimeError('seq19 resource state differs')
        post=request(session,'postinstall_account_target',ACCOUNT_SOURCE,ROOT,PREFIX,SNAPSHOT,'1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True:raise RuntimeError('seq19 postinstall coordinate family occupied/incomplete')
        states={'RUNNING','COMPLETING','CONFIGURING','RESIZING','SUSPENDED'}
        ready=[node for node in ready if not any(row['state'] in states and access.legacy_contains_node(row['nodes'],node) for row in post['queue'])]
        if any(not 0<=time.time()-facts['captured_at_epoch']<=120 for facts in accounts.values()):
            raise RuntimeError('seq19 complete account capture expired before preparation')
    if not ready:raise RuntimeError('no seq19 CPU node meets current core/memory/lock/legacy allocation admission')
    prepared=dict(state='SEQ19_PREPARED_NOT_SUBMITTED',run_id=run_id,prefix=PREFIX,interval=[1.,1.00625],
        command=phase_command(run_id),signature=SIGNATURE,allowed_nodes=ready,source_members=members,scientific_acceptance=False,
        complete_account_nodes=list(ACCOUNT_NODES),account_reconciled=True,worker_reobserves_resources=True)
    save('prepared',prepared);return prepared


def submit():
    require_unattempted();validate_local_target();prepared=load('prepared');nodes=prepared.get('allowed_nodes',[])
    if (prepared.get('state')!='SEQ19_PREPARED_NOT_SUBMITTED' or prepared.get('signature')!=SIGNATURE
            or prepared.get('prefix')!=PREFIX or prepared.get('interval')!=[1.,1.00625]
            or not nodes or len(set(nodes))!=len(nodes) or any(node not in NODES for node in nodes)
            or re.fullmatch(r'seq19_10000000_10062500_r2_scheduleurm_\d{8}T\d{6}Z',prepared.get('run_id','')) is None
            or prepared.get('command')!=phase_command(prepared['run_id']) or prepared.get('account_reconciled') is not True):
        raise RuntimeError('sole seq19 submit must match its actual fixed preparation')
    argv=[records.CLI,'submit','--description','V10k original first-child19 SLEPc solve','--cmd',prepared['command'],
        '--cwd',ROOT,'--signature',SIGNATURE,'--project','sensing-compressibility','--cpu','12','--ram-mb','65536','--vram','0',
        '--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none']
    for node in nodes:argv+=['--allowed-node',node]
    save('submission_intent',dict(state='SOLE_SEQ19_CONSUMED_BEFORE_CLI',argv=argv,prepared=prepared,result_sync=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    try:reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
        raise RuntimeError('sole seq19 queue outcome uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(ids)!=1:raise RuntimeError('sole seq19 queue outcome unconfirmed; no replay')
    receipt=dict(prepared,state='SEQ19_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',task_id=ids[0],cpu_cores=12,ram_mib=65536,
        max_auto_retry=0,result_sync=False,scientific_acceptance=False)
    save('receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit'))
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        report=prepare() if args.phase=='prepare' else submit();code=0
    except Exception as exc:report=dict(state='HOLD_SEQ19_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
