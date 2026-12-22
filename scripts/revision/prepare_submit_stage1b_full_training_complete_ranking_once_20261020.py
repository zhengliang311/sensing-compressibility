"""Five full-training node orders, using original math and actual file/task bindings."""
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

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_fixed_basis_held_once_20261020 as shared

LOCAL,ROOT,PYTHON,NODES=shared.LOCAL,shared.ROOT,shared.PYTHON,shared.NODES
SCHEMA='stage1b_full_training_complete_ranking_20261020_r1'
BASE=LOCAL/('logs/'+SCHEMA+'.dispatch')
CONFIG=LOCAL/('configs/'+SCHEMA+'.json')
SNAPSHOT=ROOT+'/code_snapshots/'+SCHEMA
NAMES=(SCHEMA+'.py','stage2_stage1_guided_complete_ranking.py')
CASES=('pems_l0','epa_l0','eea_l0','webtris_l0','tamu_load')
PREFIX='sensing-compressibility/full-training-complete-ranking-20261020-r1/'
OUTPUTS={case:ROOT+'/data/'+SCHEMA+'__'+case for case in CASES}
ENV=dict(PYTHONDONTWRITEBYTECODE='1',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONPATH=SNAPSHOT)

INSTALL=r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new ranking install account differs')
snapshot=pathlib.Path(sys.argv[1]);outputs=json.loads(sys.argv[2]);wire=sys.stdin.buffer.read(98305)
if len(wire)>98304 or snapshot.exists() or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('new ranking source/output occupied or wire oversized')
members=json.loads(wire)
if [m['name'] for m in members]!=['stage1b_full_training_complete_ranking_20261020_r1.py','stage2_stage1_guided_complete_ranking.py']:raise RuntimeError('new ranking two source members differ')
snapshot.mkdir();installed=[]
for member in members:
    body=base64.b64decode(member['payload_b64'],validate=True)
    if len(body)!=member['bytes']:raise RuntimeError('new ranking source length differs')
    path=snapshot/member['name']
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('new ranking first source copy differs')
    installed.append(dict(name=member['name'],bytes=len(body)))
report=dict(state='NEW_RANKING_TWO_SOURCES_INSTALLED_ONLY',members=installed,first_copy_bytes_compared=True,scientific_execution=False)
with (snapshot/'SOURCE_READY.json').open('x') as stream:json.dump(report,stream,sort_keys=True)
print(json.dumps(report,sort_keys=True))
'''

VISIBILITY=r'''
import json,os,pathlib,socket,sys
node,snapshot=sys.argv[1:3];members=json.loads(sys.argv[3]);inputs=json.loads(sys.argv[4]);outputs=json.loads(sys.argv[5]);snapshot=pathlib.Path(snapshot)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('ranking visibility node/account differs')
if not (snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new ranking source ready missing')
for member in members:
    path=snapshot/member['name']
    if not path.is_file() or path.stat().st_size!=member['bytes'] or not os.access(path,os.R_OK):raise RuntimeError('new ranking source visibility differs')
if not all(pathlib.Path(p).is_file() and os.access(p,os.R_OK) for p in inputs) or any(pathlib.Path(p).exists() for p in outputs):raise RuntimeError('full-training ranking actual dependencies/output differ')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0))
print(json.dumps(dict(state='FIVE_RANKING_DEPENDENCIES_VISIBLE_ONLY',node=node,uid=1004,gid=1008,mem_available_kib=memory,affinity_cpu_count=affinity,resource_ready_at_capture=memory>=4194304 and affinity>=1,arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def definition():
    value=json.loads(CONFIG.read_text(encoding='utf-8'))
    if value.get('schema')!=SCHEMA or set(value.get('release_cases',[]))!=set(CASES):
        raise RuntimeError('actual five full-training source/task/axis bindings must be released, not the old hash-wrapper hold')
    return value


def require_new_family():
    if any((t.get('signature') or '').startswith(PREFIX) or NAMES[0] in (t.get('cmd') or '') for t in shared.records.queue_tasks()):
        raise RuntimeError('full-training ranking actual family already exists; no duplicate')


def source_batch():
    members=[];inventory=[]
    for name in NAMES:
        body=(LOCAL/'scripts/revision'/name).read_bytes();ast.parse(body,filename=name,feature_version=(3,10))
        inventory.append(dict(name=name,bytes=len(body)))
        members.append(dict(name=name,bytes=len(body),payload_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(members).encode('ascii')
    if len(wire)>98304:raise RuntimeError('two ranking source members exceed bounded96KiB wire')
    return wire,inventory


def needed_files(config):
    needed=[PYTHON]
    for case in CASES:
        item=config['cases'][case]
        graph=ROOT+'/'+item['graph_relative_directory'];source=ROOT+'/'+item['boundary_relative_directory']
        needed += [graph+'/complete.json',graph+'/'+item['basis_filename'],graph+'/'+item['axis_filename'],
                   source+'/manifest.json',source+'/'+item['axis_filename']]
    return sorted(set(needed))


def task(case,nodes):
    timeout='3600s' if case=='tamu_load' else '600s'
    command=shlex.join(['timeout',timeout,'env',*[k+'='+v for k,v in ENV.items()],PYTHON,'-B',SNAPSHOT+'/'+NAMES[0],'--case',case,'--write'])
    argv=[shared.records.CLI,'submit','--description','Full-training fixed-method complete node order '+case,
        '--cmd',command,'--cwd',ROOT,'--signature',PREFIX+case,'--project','sensing-compressibility','--cpu','1',
        '--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt',
        '--skip-launch-staging','--env-spec','none','--allow-cpu-training','--cpu-training-justification',
        'CPU-only deterministic complete node ordering from an accepted full-training low-frequency basis; no graph construction, eigensolve or held data.']
    for node in nodes:argv+=['--allowed-node',node]
    return dict(case=case,signature=PREFIX+case,command=command,argv=argv,allowed_nodes=list(nodes),output=OUTPUTS[case],cpu_cores=1,ram_mib=4096,max_auto_retry=0,result_sync=False)


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('new ranking selected request incomplete; no later remote or queue action')
    return json.loads(reply.stdout)


def prepare():
    config=definition();require_new_family();wire,inventory=source_batch();inputs=needed_files(config)
    save('preparation_intent',dict(state='CONSUMED_BEFORE_SESSION',snapshot=SNAPSHOT,members=inventory,outputs=OUTPUTS,source_bindings=config,arrays_read=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')};ready=[]
    with shared.KeyObservationSession(keys) as session:
        command=shared.transport.python_command(INSTALL,SNAPSHOT,json.dumps(list(OUTPUTS.values())),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=shared.transport.Result(shared.transport.channel_text(stdout.read(65537),'ranking install stdout'),shared.transport.channel_text(stderr.read(65537),'ranking install stderr'),stdout.channel.recv_exit_status())
        installed=retain('installation_result',reply,session.selected_gateway)
        if (installed.get('state'),installed.get('members'),installed.get('first_copy_bytes_compared'))!=('NEW_RANKING_TWO_SOURCES_INSTALLED_ONLY',inventory,True):raise RuntimeError('ranking new source installation unconfirmed')
        for node in NODES:
            command=shared.transport.python_command(VISIBILITY,node,SNAPSHOT,json.dumps(inventory),json.dumps(inputs),json.dumps(list(OUTPUTS.values())),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            facts=retain('prepared_'+node,session.node(node,command,timeout=35),session.selected_gateway)
            if (facts.get('state'),facts.get('node'),facts.get('uid'),facts.get('gid'),facts.get('arrays_read'),facts.get('scientific_execution'))!=('FIVE_RANKING_DEPENDENCIES_VISIBLE_ONLY',node,1004,1008,False,False):raise RuntimeError('new ranking visibility scope differs')
            if facts['resource_ready_at_capture']:ready.append(node)
    if not ready:raise RuntimeError('no input-visible CPU node has one CPU and4GiB')
    prepared=dict(state='FIVE_RANKING_TASKS_PREPARED_NOT_SUBMITTED',tasks=[task(case,ready) for case in CASES],source_bindings=config)
    save('prepared',prepared);return dict(state=prepared['state'],tasks=5,allowed_nodes=ready,scientific_execution=False)


def submit():
    config=definition();prepared=json.loads(Path(str(BASE)+'.prepared.json').read_text(encoding='utf-8'));require_new_family()
    tasks=prepared['tasks'];nodes=tasks[0]['allowed_nodes']
    if (prepared.get('state')!='FIVE_RANKING_TASKS_PREPARED_NOT_SUBMITTED' or prepared.get('source_bindings')!=config
            or not nodes or any(n not in NODES for n in nodes) or tasks!=[task(case,nodes) for case in CASES]):raise RuntimeError('exact five actual full-training ranking tasks required')
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(shared.records.STATE),SCHEDULEURM_NODES_FILE=str(shared.records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in shared.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    receipts=[]
    for item in tasks:
        label='submission_'+item['case'];save(label+'_intent',dict(item,state='SOLE_RANKING_TASK_CONSUMED_BEFORE_CLI'))
        try:reply=subprocess.run(item['argv'],cwd=LOCAL,env=environment,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired as exc:
            save(label+'_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)));raise RuntimeError('ranking queue outcome uncertain; no replay or later queue action') from exc
        save(label+'_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr));ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
        if reply.returncode or len(ids)!=1:raise RuntimeError('sole ranking queue outcome unconfirmed; no replay')
        receipt=dict(item,state='RANKING_TASK_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False);save(label+'_receipt',receipt);receipts.append(receipt)
    save('receipts',receipts);return dict(state='FIVE_RANKING_TASKS_SUBMITTED_ONLY',task_ids=[r['task_id'] for r in receipts],scientific_acceptance=False)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit'));args=parser.parse_args();code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=prepare() if args.phase=='prepare' else submit();code=0
    except Exception as exc:report=dict(state='HOLD_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in shared.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));sys.exit(code)
