"""Install, admit, submit and first-collect the new complete L2 daily join once."""
import argparse
import base64
import inspect
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_join_and_l2_plan_once_20261126_r1 as prior
import stage2_epa_l2_fault_join_20261205_r1 as worker

LOCAL,access,records,protocol=prior.LOCAL,prior.access,prior.records,prior.protocol
ENV=prior.ENV
NAME=worker.NAME
BASE=LOCAL/'logs'/(NAME+'.dispatch')
WORKER='scripts/revision/'+NAME+'.py'
CONFIG='configs/'+NAME+'.json'
ACCEPTANCE='configs/'+NAME+'.accepted_batches.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
REVIEW='logs/'+NAME+'_controller_independent_review.json'
TESTS='logs/'+NAME+'_controller_tests.json'
AUTHORITY='logs/stage2_epa_l2_full245_join_and_joint792_authority_20261205_r1.json'
DESTINATION=LOCAL/'logs'/(NAME+'_originals')
SUBMITTED='L2_FULL_NOMINAL_JOIN_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL='L2_ORIGINAL_JOIN_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_reviews(read_record=read):
    source=read_record('logs/'+NAME+'_independent_review.json')
    tests=read_record('logs/'+NAME+'_tests.json')
    control=read_record(REVIEW);control_tests=read_record(TESTS);authority=read_record(AUTHORITY)
    if ((source.get('independent'),source.get('reviewed_worker'),source.get('reviewed_config'))!=('PASS',WORKER,CONFIG)
        or (tests.get('main'),tests.get('python_exit'),tests.get('tests'))!=('PASS',0,6)
        or (control.get('independent'),control.get('reviewed_controller'))!=('PASS',CONTROLLER)
        or (control_tests.get('main'),control_tests.get('python_exit'),control_tests.get('test_module'))
            !=('PASS',0,'tests.test_stage2_epa_l2_fault_join_controller_20261205_r1')):
        raise RuntimeError('new worker/config/controller review and first focused tests required')
    if (authority.get('state'),authority.get('future_read'))!=('HUMAN_AUTHORIZED_L2_FULL_JOIN_AND_JOINT792',False):
        raise RuntimeError('current complete-L2 join authority required')
    if read_record(CONFIG)!=worker.definition():raise RuntimeError('reviewed new join definition differs')


def accepted_bindings(read_record=read, record_exists=None):
    """Bind existing acceptance metadata, without revalidating old science."""
    exists=(lambda path:(LOCAL/path).is_file()) if record_exists is None else record_exists
    acceptance=read_record(ACCEPTANCE);items=worker.bind_acceptance(acceptance)
    main=read_record(acceptance['coverage_main_record'])
    independent=read_record(acceptance['coverage_independent_record'])
    if main.get('main')!='PASS' or independent.get('independent')!='PASS':
        raise RuntimeError('all245 metadata coverage needs main and independent PASS')
    fields=('batch','task_id','node','owners')
    expected={tuple(row[k] for k in fields) for row in items.values()}
    rows=main.get('items',[])
    if len(rows)!=245 or {tuple(row[k] for k in fields) for row in rows}!=expected:
        raise RuntimeError('main245 accepted identity coverage differs')
    ids=independent.get('accepted_task_ids',[])
    if len(ids)!=245 or set(ids)!={r['task_id'] for r in items.values()}:
        raise RuntimeError('independent245 accepted identity coverage differs')
    for row in items.values():
        group=acceptance['groups'][row['group']]
        # Original group paths stay in the binding; the new two coverage records
        # bind their differing historical layouts once, rather than rejudge them.
        if not all(exists(group[k]) for k in ('main_record','independent_record')):
            raise RuntimeError('original acceptance evidence reference absent')
        saved=read_record(group['stored_record_prefix']+row['stored_record'])
        if ((saved.get('state'),saved.get('task_id'),saved.get('batch'),saved.get('node'),
            saved.get('checked_direct_owners'),saved.get('checked_daily_columns'),saved.get('owner_plan_task'),
            saved.get('original_random_weight_denominator'),saved.get('future_read'))
            !=('PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY',row['task_id'],row['batch'],row['node'],
                row['owners'],2*row['owners'],'t39085',99,False)
            or any(saved.get(k) is not True for k in ('stored_daily_counts_exact','stored_fault_minus_normal_exact',
                'original_column_ownership_equal','leverage_kept_separate'))):
            raise RuntimeError('original stored acceptance identity/count/ownership binding differs')
    body=(json.dumps(acceptance,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if len(body)>65536:raise RuntimeError('accepted binding exceeds unchanged64KiB single-file wire')
    return acceptance,body


def members():
    values=[]
    for path in (WORKER,CONFIG):
        body=(LOCAL/path).read_bytes()
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new source/config wire exceeds original64KiB')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request failed or incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


ACCEPT_INSTALL=r'''
import importlib.util,json,os,pathlib,socket,sys
snapshot=pathlib.Path(sys.argv[1]);size=int(sys.argv[2]);body=sys.stdin.buffer.read(65537)
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('original install host/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or not 0<len(body)==size<=65536:raise RuntimeError('new source ready or accepted metadata size differs')
value=json.loads(body)
if value.get('state')!='ALL_245_ORIGINAL_L2_BATCHES_ACCEPTED_FOR_JOIN' or len(value.get('items',[]))!=245:raise RuntimeError('full accepted metadata absent')
target=snapshot/'accepted_batches.json'
with target.open('xb') as stream:stream.write(body)
if target.read_bytes()!=body:raise RuntimeError('first accepted binding copy differs')
print(json.dumps(dict(state='ALL245_ACCEPTANCE_BINDING_INSTALLED_ONLY',name=target.name,bytes=len(body),first_copy_bytes_compared=True,scientific_execution=False)))
'''


def send_install(session,command,body,label):
    stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
    stdin.write(body);stdin.flush();stdin.channel.shutdown_write();stdin.close()
    reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'new join install stdout'),
        access.transport.channel_text(stderr.read(65537),'new join install stderr'),stdout.channel.recv_exit_status())
    return retain(label,reply,session.selected_gateway)


def install():
    require_reviews();_,accepted_body=accepted_bindings();wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_JOIN_SOURCE_AND_ACCEPTANCE_INSTALL',members=inventory,
        accepted_bytes=len(accepted_body),scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,str(worker.SNAPSHOT),json.dumps([r['name'] for r in inventory]),
            str(worker.OUTPUT),environment=ENV)
        source=send_install(session,command,wire,'installation_result')
        if source!=prior.retained.prepared(inventory):raise RuntimeError('exclusive new join source installation unconfirmed')
        command=access.transport.python_command(ACCEPT_INSTALL,str(worker.SNAPSHOT),str(len(accepted_body)),environment=ENV)
        accepted=send_install(session,command,accepted_body,'acceptance_installation_result')
        expected=dict(state='ALL245_ACCEPTANCE_BINDING_INSTALLED_ONLY',name='accepted_batches.json',bytes=len(accepted_body),
            first_copy_bytes_compared=True,scientific_execution=False)
        if accepted!=expected:raise RuntimeError('exclusive accepted binding installation unconfirmed')
    result=dict(state='NEW_L2_JOIN_SOURCE_AND_ACCEPTANCE_INSTALLED_ONLY',source=source,acceptance=accepted)
    save('prepared',result);return result


def input_specs(worker):
    """Every file the join reads; paths expand on-node, not through a huge wire."""
    inputs=dict(worker.source_inputs(),runtime=dict(path=str(worker.PYTHON),kind='runtime'),
        helper=dict(path=str(worker.HELPER_SOURCE),kind='source',max_bytes=65536))
    for role,directory,width in [('normal',worker.NORMAL,88),('pilot',worker.PILOT,32)]+[
        (b,worker.BATCH_ROOT/b,2*n) for b,_,n in worker.BATCH_ROWS]:
        if role not in ('normal','pilot'):
            inputs[role+'_complete']=dict(path=str(directory/'complete.json'),kind='json',max_bytes=32768)
        if role!='normal':
            inputs[role+'_columns']=dict(path=str(directory/'columns.json'),kind='json',max_bytes=65536)
        for name in ('model_sse','matched_reference_sse','valid_count','day_start_us'):
            elements=365 if name=='day_start_us' else 365*width
            inputs[role+'_'+name]=dict(path=str(directory/(name+'.npy')),kind='array',max_bytes=elements*8+65536)
    return inputs


NODE=r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python=sys.argv[1:5];snapshot=pathlib.Path(snapshot);members=json.loads(sys.argv[5]);accepted_bytes=int(sys.argv[6])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('original node/account differs')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in members):raise RuntimeError('new source installation visibility differs')
if pathlib.Path(output).exists():raise RuntimeError('new join output occupied')
spec=importlib.util.spec_from_file_location('new_l2_join',snapshot/members[0]['name']);worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
if json.loads((snapshot/members[1]['name']).read_text())!=worker.definition():raise RuntimeError('installed fixed definition differs')
binding_path=snapshot/'accepted_batches.json'
if binding_path.stat().st_size!=accepted_bytes:raise RuntimeError('installed acceptance size differs')
acceptance=json.loads(binding_path.read_text());worker.bind_acceptance(acceptance)
loaded=worker.modules(production=True)
source_bindings={k:str(pathlib.Path(m.__file__).resolve()) for k,m in loaded.items()}
if source_bindings!=worker.source_bindings_expected():raise RuntimeError('retained pure IO source differs')
import numpy,scipy
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or (sys.version.split()[0],numpy.__version__,scipy.__version__)!=('3.10.14','2.1.3','1.13.1'):raise RuntimeError('accepted numerical environment differs')
'''+inspect.getsource(input_specs)+r'''
inputs=input_specs(worker);kinds={};total_bytes=0
for role,row in inputs.items():
 p=pathlib.Path(row['path'])
 if not p.is_file() or not os.access(p,os.R_OK):raise RuntimeError('required input absent/unreadable: '+role)
 size=p.stat().st_size
 if row['kind']=='runtime':
  if not os.access(p,os.X_OK):raise RuntimeError('runtime not executable')
 elif not 0<size<=row['max_bytes']:raise RuntimeError('required input size differs: '+role)
 kinds[row['kind']]=kinds.get(row['kind'],0)+1;total_bytes+=size
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));load=os.getloadavg()[0]
print(json.dumps(dict(state='ALL245_L2_JOIN_INPUT_RUNTIME_RESOURCE_ONLY',node=node,uid=1004,gid=1008,case=worker.CASE,
 input_count=len(inputs),input_kinds=kinds,input_bytes=total_bytes,all_required_files_ready=True,
 accepted_batches=245,accepted_new_owners=7782,source_bindings=source_bindings,
 runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,scipy=scipy.__version__),
 mem_available_kib=memory,affinity_cpu_count=affinity,load1m=load,captured_epoch=time.time(),
 resource_ready=memory>=4096*1024 and affinity>=1 and load<=affinity-1,
 arrays_read=False,scientific_execution=False,capacity_reserved=False),sort_keys=True))
'''


def descriptor(node):
    if node not in worker.NODES:raise ValueError('one approved node required')
    if worker.specification()['resources']!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=900):
        raise RuntimeError('fixed join resource scope differs')
    cmd=shlex.join(['timeout','900s','env',*[k+'='+v for k,v in ENV.items()],str(worker.PYTHON),'-B',
        str(worker.SNAPSHOT/(NAME+'.py')),'--write'])
    return dict(case=worker.CASE,node=node,output=str(worker.OUTPUT),cmd=cmd,cwd=str(worker.ROOT),
        signature='sensing-compressibility/'+NAME,cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def check_admission(facts,node,elapsed):
    """Freshness uses one local monotonic clock; node epoch is audit only."""
    expected_kinds={}
    for r in input_specs(worker).values():expected_kinds[r['kind']]=expected_kinds.get(r['kind'],0)+1
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))
        !=('ALL245_L2_JOIN_INPUT_RUNTIME_RESOURCE_ONLY',node,worker.CASE,1004,1008)
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or facts.get('source_bindings')!=worker.source_bindings_expected()
        or facts.get('input_count')!=len(input_specs(worker)) or facts.get('input_kinds')!=expected_kinds
        or (facts.get('accepted_batches'),facts.get('accepted_new_owners'))!=(245,7782)
        or any(facts.get(k) is not True for k in ('resource_ready','all_required_files_ready'))
        or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
        or not 0<=elapsed<=120):
        raise RuntimeError('complete source/runtime/live-resource admission failed')


def submit(node):
    require_reviews();_,accepted_body=accepted_bindings();item=descriptor(node)
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('sole new join submission opportunity consumed')
    prior.no_existing(item);_,inventory=members()
    prepared=read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))
    if (prepared.get('state')!='NEW_L2_JOIN_SOURCE_AND_ACCEPTANCE_INSTALLED_ONLY'
        or prepared.get('source')!=prior.retained.prepared(inventory)
        or prepared.get('acceptance')!=dict(state='ALL245_ACCEPTANCE_BINDING_INSTALLED_ONLY',name='accepted_batches.json',
            bytes=len(accepted_body),first_copy_bytes_compared=True,scientific_execution=False)):
        raise RuntimeError('original exclusive new installation required')
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_FULL_INPUT_AND_RESOURCE_ADMISSION'))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,str(worker.SNAPSHOT),item['output'],str(worker.PYTHON),
            json.dumps(inventory),str(len(accepted_body)),environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    check_admission(facts,node,time.monotonic()-started)
    prior.no_existing(item)
    save('fresh_admission',dict(item,visibility='ALL245_L2_JOIN_INPUT_RUNTIME_RESOURCE_ONLY',captured_epoch=facts['captured_epoch'],
        final_resource_admission='unchanged_Scheduleurm_live_claim_headroom_node_policy',capacity_reserved=False))
    argv=[records.CLI,'submit','--description','EPA L2 accepted245 nominal daily join','--cmd',item['cmd'],'--cwd',item['cwd'],
        '--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','4096','--vram','0',
        '--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none',
        '--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'Join accepted original daily statistics with fixed99 nominal weights; no prediction, training, future or task replay.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('new join CLI uncertain; no later request or replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('new join submission unconfirmed; no replay')
    task=found[0];prior.retained.check_row(records.exact_queue_records([task])[task],item,task)
    receipt=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save('receipt',receipt);return receipt


def collect():
    require_reviews()
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():raise RuntimeError('original small collection consumed')
    receipt=read(Path(str(BASE)+'.receipt.json').relative_to(LOCAL));task=receipt['task_id'];item=descriptor(receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):raise RuntimeError('original receipt differs')
    row=records.exact_queue_records([task])[task];prior.retained.check_row(row,item,task)
    if not prior.retained.terminal_row(row):return dict(state=NOT_TERMINAL,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
        or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
        or row.get('log_path')!='/tmp/sched_'+task+'.log'):raise RuntimeError('original terminal identity incomplete')
    wanted=dict(worker.specification()['expected_complete'],scheduler_task_id=task,node=item['node'],uid=1004,gid=1008)
    save('readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if ((value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))
        !=(task,item['node'],row['exit_code'],True)):raise RuntimeError('original small exit binding differs')
    if row['exit_code']:raise RuntimeError('original join failure retained; no replay')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original summary path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('original small result size differs')
    summary=json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k]!=v for k,v in wanted.items()):raise RuntimeError('original summary identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);target=DESTINATION/'complete.json'
    with target.open('xb') as stream:stream.write(body)
    if target.read_bytes()!=body:raise RuntimeError('first small copy differs')
    result=dict(state='FIRST_ORIGINAL_L2_JOIN_COPIED_PENDING_ACCEPTANCE',task_id=task,node=item['node'],
        original=target.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,original_exit_token_matches=True,
        first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',result);return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('install','submit','collect'))
    parser.add_argument('--node',choices=worker.NODES);args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve() or (args.phase=='submit')!=(args.node is not None):
            raise ValueError('canonical cwd; only submit requires node')
        result=install() if args.phase=='install' else submit(args.node) if args.phase=='submit' else collect();code=0
    except Exception as exc:
        result=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    if result.get('state')!=NOT_TERMINAL:save(args.phase+'.disposition',result)
    print(json.dumps(result,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
