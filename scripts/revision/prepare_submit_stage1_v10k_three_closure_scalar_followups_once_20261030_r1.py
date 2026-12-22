"""First bounded stat/install/visibility and three sole scalar Scheduleurm tasks."""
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

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq18_midpoint2_once_20261029_r1 as retained
import stage1_v10k_three_closure_scalar_followups_20261030_r1 as worker

LOCAL,access,records,contract=retained.LOCAL,retained.access,retained.records,retained.contract
NAME,ROOT,PYTHON=worker.NAME,str(worker.ROOT),str(worker.PYTHON)
SNAPSHOT=str(worker.SNAPSHOT);OUTPUT_NAMESPACE=str(worker.ROOT/'logs'/NAME)
BASE=LOCAL/'logs'/(NAME+'.dispatch');CONFIG=LOCAL/'configs'/(NAME+'.json')
NAMES=(NAME+'.py',NAME+'.json');NODES=worker.NODES;ENV=dict(retained.ENV)
PREFIX='sensing-compressibility/v10k-closure-scalar-followups-20261030-r1/'
INSTALL,NODE=retained.INSTALL,retained.NODE
INPUT_STAT=r'''
import json,os,pathlib,socket,sys
inputs=json.loads(sys.argv[1]);snapshot=pathlib.Path(sys.argv[2]);outputs=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new scalar source-stat host/account differs')
observed=[]
for role,row in inputs.items():
 path=pathlib.Path(row['path']);present=path.is_file();size=path.stat().st_size if present else None;readable=present and os.access(path,os.R_OK)
 ready=readable and 0<size<=row['max_bytes'] and ('existing_observed_size' not in row or size==row['existing_observed_size'])
 observed.append(dict(role=role,path=row['path'],present=present,readable=readable,bytes=size,max_bytes=row['max_bytes'],ready=bool(ready)))
print(json.dumps(dict(state='THREE_CLOSURE_SCALAR_FIRST_SOURCE_STAT_ONLY',hostname='zndx',uid=1004,gid=1008,inputs=observed,
 all_sources_bounded_and_readable=all(row['ready'] for row in observed),new_snapshot_exists=snapshot.exists(),
 existing_new_outputs=[p for p in outputs if pathlib.Path(p).exists()],arrays_read=False,
 accepted_originals_rehashed_or_copied=False,scientific_execution=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def read_record(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def definition():
    config=read_record(CONFIG.relative_to(LOCAL));worker.validate_binding(config,contract)
    expected_execution=dict(cpu_cores=1,ram_mib=1024,timeout_seconds=300,blas_threads=1,allowed_nodes=list(NODES),max_auto_retry=0,result_sync=False)
    if config.get('execution')!=expected_execution:raise RuntimeError('fixed three scalar execution resources differ')
    independent=read_record(config['child_independent_acceptance']);main=read_record(config['child_main_acceptance'])
    if independent.get('state')!='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY' or independent.get('independent')!='PASS':raise RuntimeError('three new accepted children required')
    for key,row in worker.CASES.items():
        child=row['accepted'];ir=next(x for x in independent['results'] if x['task_id']==child['task_id'])
        mr=next(x for x in main['results'] if x['task_id']==child['task_id'])
        contract.same(ir,dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY',main='PASS',independent='PASS',task_id=child['task_id'],
            run_id=child['run_id'],prefix=child['prefix'],interval=child['interval'],n_eigenpairs=child['observed_count'],
            eigenvalue_min=child['eigenvalue_min'],eigenvalue_max=child['eigenvalue_max'],max_relative_residual=child['maximum_relative_residual'],expected_count=None),'accepted child-only review')
        contract.same(mr,dict(state='MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE',task_id=child['task_id'],interval=child['interval'],
            n_eigenpairs=child['observed_count'],max_relative_residual=child['maximum_relative_residual'],canonical_stdout_publication_claim_worker_time_agree=True),'retained main child observation')
        failed=row['failed']
        if row['sequence'] in (14,16):
            failure=next(x for x in read_record('logs/stage1_three_v10k_terminal_independent_disposition_20261029_r1.json')['results'] if x['task_id']==failed['task_id'])
            contract.same(failure,dict(state='CONFIRMED_TERMINAL_NUMERICAL_RESIDUAL_FAILURE_NOT_ACCEPTED',scientific_acceptance=False,
                run_id=failed['run_id'],prefix=failed['prefix'],interval=failed['interval'],maximum_relative_residual=failed['maximum_relative_residual'],
                observed_diagnostic_eigenpairs=failed['observed_diagnostic_count']),'failed child diagnostic identity')
        else:
            old=read_record('configs/stage1_v10k_seq18_midpoint2_20261029_r1.json')['failed_parent']
            contract.same(old,dict(task_id=failed['task_id'],run_id=failed['run_id'],prefix=failed['prefix'],interval=failed['interval'],
                maximum_relative_residual=failed['maximum_relative_residual'],observed_diagnostic_eigenpairs=failed['observed_diagnostic_count'],scientific_acceptance=False),'retained failed inner parent')
            lower=row['settled_lower'];lm=read_record(lower['main']);li=read_record(lower['independent'])
            contract.same(lm,dict(state='ACCEPTED_SCALAR_PREDECESSOR_ONLY',main='PASS',task_id='t22204',accepted_lower='t21122',
                failed_diagnostic_parent='t19717',comparison_passed=True,spectral_match_max_abs=lower['spectral_match_max_abs'],modal_match_max_abs=lower['modal_match_max_abs'],
                matched_observed_lower_count=lower['observed_count'],upper_expected_count=None),'settled lower comparison main')
            contract.same(li,dict(state='PASS_SCALAR_PREDECESSOR_ONLY',independent='PASS',task_id='t22204',scalar_predecessor_accepted=True,
                upper_expected_count=None,independent_completeness_witness=False),'settled lower comparison independent')
            contract.same(lm['midpoint'],dict(boundary=row['split'],accepted_lower_max=lower['eigenvalue_max'],
                failed_parent_left_neighbor=lower['failed_parent_left_neighbor'],failed_parent_right_neighbor=lower['failed_parent_right_neighbor'],
                geometry_passed=True,near_start_count=0,near_midpoint_count=0),'settled lower actual geometry')
    return config


def source_inputs(config):
    return dict({case+'__'+role:record for case,items in config['files'].items() for role,record in items.items()},
        comparator=dict(path=str(worker.ORIGINAL),max_bytes=65536),tree=dict(path=str(worker.TREE),max_bytes=65536,existing_observed_size=18217))


def require_new_family():
    if any((row.get('signature') or '').startswith(PREFIX) or NAMES[0] in (row.get('cmd') or '') for row in records.queue_tasks()):
        raise RuntimeError('new scalar family already has an actual; no replay')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(PREFIX in line or NAMES[0] in line for line in stream):raise RuntimeError('new scalar family already archived; no replay')
    if any(Path(str(BASE)+'.submission_'+key+'_intent.json').exists() for key in worker.CASES):raise RuntimeError('sole scalar submit identity consumed')


def task(key,nodes):
    command=shlex.join(['timeout','300s','env',*[k+'='+v for k,v in ENV.items()],PYTHON,'-B',SNAPSHOT+'/'+NAMES[0],'--case',key,'--write'])
    argv=[records.CLI,'submit','--description','V10k new scalar closure '+key,'--cmd',command,'--cwd',ROOT,
        '--signature',PREFIX+key,'--project','sensing-compressibility','--cpu','1','--ram-mb','1024','--vram','0','--max-auto-retry','0',
        '--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allow-cpu-training',
        '--cpu-training-justification','New fixed scalar mode/boundary comparison only; no eigensolve, fitting, residual validator or settled match repeated.']
    for node in nodes:argv+=['--allowed-node',node]
    return dict(case=key,command=command,argv=argv,signature=PREFIX+key,allowed_nodes=list(nodes),output=str(worker.output(key)),
        cpu_cores=1,ram_mib=1024,max_auto_retry=0,result_sync=False)


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('new scalar selected request incomplete; no later remote/queue/replay')
    return json.loads(reply.stdout)


def validate_inputs(observed,inputs,with_ready=False):
    if len(observed)!=len(inputs) or {row.get('role') for row in observed}!=set(inputs):raise RuntimeError('fixed scalar/source input roles differ')
    for row in observed:
        wanted=inputs[row['role']]
        if (row.get('path')!=wanted['path'] or row.get('max_bytes')!=wanted['max_bytes'] or type(row.get('bytes')) is not int
                or not 0<row['bytes']<=row['max_bytes'] or ('existing_observed_size' in wanted and row['bytes']!=wanted['existing_observed_size'])
                or (with_ready and any(row.get(k) is not True for k in ('present','readable','ready')))):
            raise RuntimeError('new required scalar/source absent, unreadable or outside retained bound')


def prepare():
    config=definition();require_new_family();members=[]
    for name in NAMES:
        body=(LOCAL/('configs' if name.endswith('.json') else 'scripts/revision')/name).read_bytes()
        if name.endswith('.py'):ast.parse(body,filename=name,feature_version=(3,10))
        members.append(dict(name=name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(members).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new scalar installation wire exceeds64KiB')
    inventory=[dict(name=row['name'],bytes=row['bytes']) for row in members];inputs=source_inputs(config);ready=[]
    save('preparation_intent',dict(state='CONSUMED_BEFORE_NEW_SCALAR_FIRST_STAT_SESSION',source_binding=config,members=inventory,
        excluded_unknown_nodes=['node001','node004','node005'],scientific_execution=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with access.KeyObservationSession(keys) as session:
        command=access.transport.python_command(INPUT_STAT,json.dumps(inputs),SNAPSHOT,json.dumps([str(worker.output(key)) for key in worker.CASES]),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        facts=retain('first_input_stat',session.login(command,timeout=35),session.selected_gateway)
        if ((facts.get('state'),facts.get('hostname'),facts.get('uid'),facts.get('gid'))!=('THREE_CLOSURE_SCALAR_FIRST_SOURCE_STAT_ONLY','zndx',1004,1008)
                or facts.get('all_sources_bounded_and_readable') is not True or facts.get('new_snapshot_exists') is not False
                or facts.get('existing_new_outputs')!=[] or any(facts.get(k) is not False for k in ('arrays_read','accepted_originals_rehashed_or_copied','scientific_execution'))):
            raise RuntimeError('new scalar inputs absent or namespace occupied; no later action')
        validate_inputs(facts['inputs'],inputs,True)
        command=access.transport.python_command(INSTALL,SNAPSHOT,json.dumps(NAMES),OUTPUT_NAMESPACE,environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'new scalar install stdout'),access.transport.channel_text(stderr.read(65537),'new scalar install stderr'),stdout.channel.recv_exit_status())
        installed=retain('installation_result',reply,session.selected_gateway)
        if (installed.get('state'),installed.get('members'),installed.get('first_copy_bytes_compared'))!=('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',inventory,True):raise RuntimeError('new scalar installation unconfirmed')
        for node in NODES:
            command=access.transport.python_command(NODE,node,SNAPSHOT,OUTPUT_NAMESPACE,PYTHON,json.dumps(inventory),json.dumps(inputs),environment={'PYTHONDONTWRITEBYTECODE':'1'})
            facts=retain('visibility_'+node,session.node(node,command,timeout=35),session.selected_gateway)
            if ((facts.get('state'),facts.get('node'),facts.get('uid'),facts.get('gid'))!=('NEW_MIDPOINT_SOURCES_SCALARS_RUNTIME_VISIBLE_ONLY',node,1004,1008)
                    or any(facts.get(k) is not False for k in ('arrays_read','runtime_import_repeated','old_hashes_computed','scientific_execution'))):raise RuntimeError('new scalar visibility scope differs')
            validate_inputs(facts['inputs'],inputs)
            if facts.get('resource_ready_at_capture') is True:ready.append(node)
    if not ready:raise RuntimeError('no scalar source/runtime-visible1CPU/1GiB candidate')
    report=dict(state='THREE_NEW_SCALAR_FOLLOWUPS_PREPARED_NOT_SUBMITTED',source_binding=config,tasks=[task(key,ready) for key in worker.CASES],
        members=inventory,prepared_at_epoch=time.time(),capacity_reserved=False,scientific_execution=False)
    save('prepared',report);return dict(state=report['state'],tasks=3,allowed_nodes=ready,scientific_acceptance=False)


def submit():
    config=definition();require_new_family();prepared=read_record(Path(str(BASE)+'.prepared.json').relative_to(LOCAL));items=prepared.get('tasks',[])
    nodes=items[0].get('allowed_nodes',[]) if len(items)==3 else []
    if (prepared.get('state')!='THREE_NEW_SCALAR_FOLLOWUPS_PREPARED_NOT_SUBMITTED' or prepared.get('source_binding')!=config or not nodes
            or len(set(nodes))!=len(nodes) or any(node not in NODES for node in nodes) or items!=[task(key,nodes) for key in worker.CASES]
            or not 0<=time.time()-prepared.get('prepared_at_epoch',0)<=120):raise RuntimeError('fresh exact three scalar tasks required')
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:environment.pop(name,None)
    receipts=[]
    for item in items:
        label='submission_'+item['case'];save(label+'_intent',dict(item,state='SOLE_NEW_SCALAR_SUBMISSION_CONSUMED_BEFORE_CLI'))
        try:reply=subprocess.run(item['argv'],cwd=LOCAL,env=environment,capture_output=True,text=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
        except subprocess.TimeoutExpired as exc:
            save(label+'_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)));raise RuntimeError('new scalar CLI uncertain; no later task/replay') from exc
        save(label+'_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr));ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1:raise RuntimeError('new scalar sole queue outcome unconfirmed; no later task/replay')
        actual=records.exact_queue_records(ids)[ids[0]]
        if tuple(actual.get(k) for k in ('signature','cmd','cwd','cpu_cores','ram_mb','allowed_nodes','max_auto_retry'))!=(item['signature'],item['command'],ROOT,1,1024,nodes,0):raise RuntimeError('new scalar actual queue identity/resources differ')
        receipt=dict(item,state='NEW_SCALAR_FOLLOWUP_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False);save(label+'_receipt',receipt);receipts.append(receipt)
    save('receipts',receipts);return dict(state='THREE_NEW_SCALAR_FOLLOWUPS_SUBMITTED_ONLY',task_ids=[r['task_id'] for r in receipts],scientific_acceptance=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit'));args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=prepare() if args.phase=='prepare' else submit();code=0
    except Exception as exc:report=dict(state='HOLD_NEW_SCALAR_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save(args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));return code

if __name__=='__main__':raise SystemExit(main())
