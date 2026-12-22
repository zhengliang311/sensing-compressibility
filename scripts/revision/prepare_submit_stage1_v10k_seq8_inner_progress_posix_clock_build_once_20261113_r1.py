"""One new POSIX-clock declaration repair build; preserve the failed build and never solve."""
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
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import prepare_submit_stage1_v10k_seq20_lower2_verifiedfirst_once_20261101_r1 as numerical
import stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1 as worker

LOCAL,access,records=protocol.LOCAL,protocol.access,protocol.records
NAME=worker.NAME; BASE=LOCAL/('logs/'+NAME+'.dispatch')
CONTROLLER='scripts/revision/prepare_submit_stage1_v10k_seq8_inner_progress_posix_clock_build_once_20261113_r1.py'
ENV=dict(numerical.ENV,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1')
AUTHORITY='logs/stage1_v10k_seq8_inner_diagnostic_human_authority_20261112_r1.json'
PREVIOUS='logs/stage1_v10k_seq8_inner_true_residual_exclusive_build_20261108_r1_originals/complete.json'
SOURCE_FACTS='logs/stage1_v10k_seq8_inner_convergence_source_disposition_20261111_r1.json'
REVIEW='logs/'+NAME+'_source_bundle_independent_review.json'
FIRST='logs/'+NAME+'_FIRST.json'
WORKORDER='logs/'+NAME+'_workorder.json'
FAILED_NAME='stage1_v10k_seq8_inner_progress_exclusive_build_20261112_r1'
FAILED_BASE='logs/'+FAILED_NAME+'.dispatch'
FAILED_EXIT='1\t1794571194\t1794571149587031500:38740:37612\n'
NODE=r'''
import importlib.util,json,os,pathlib,socket,sys,time
node,snapshot,output,python,base=sys.argv[1:6];snapshot=pathlib.Path(snapshot);inventory=json.loads(sys.argv[6]);inputs=json.loads(sys.argv[7])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('exact new progress-build node/account differs')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path(python).resolve() or sys.version.split()[0]!='3.10.14':raise RuntimeError('original interpreter required')
if not(snapshot/'SOURCE_READY.json').is_file() or any(not(snapshot/r['name']).is_file() or (snapshot/r['name']).stat().st_size!=r['bytes'] for r in inventory):raise RuntimeError('new progress-build bundle absent or different')
if pathlib.Path(output).exists() or pathlib.Path(base).exists():raise RuntimeError('new progress-build output/base occupied; no overwrite')
rows=[]
for role,row in inputs.items():
 p=pathlib.Path(row['path']);size=p.stat().st_size if p.is_file() else None
 ready=size is not None and 0<size<=row['max_bytes'] and os.access(p,os.R_OK) and (not row.get('executable') or os.access(p,os.X_OK)) and ('existing_observed_size' not in row or size==row['existing_observed_size']) and ('expected_derived_size' not in row or size==row['expected_derived_size'])
 rows.append(dict(role=role,path=row['path'],bytes=size,ready=bool(ready)))
if not all(r['ready'] for r in rows):raise RuntimeError('preserved source or original build toolchain unavailable')
spec=importlib.util.spec_from_file_location('new_progress_build',snapshot/inventory[0]['name']);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
if json.loads((snapshot/inventory[1]['name']).read_text())!=module.binding_definition():raise RuntimeError('actual installed progress-build definition differs')
mem=next(int(s.split()[1]) for s in pathlib.Path('/proc/meminfo').read_text().splitlines() if s.startswith('MemAvailable:'));affinity=len(os.sched_getaffinity(0));load=os.getloadavg()[0]
print(json.dumps(dict(state='NEW_PROGRESS_SOFTWARE_BUILD_ADMISSION_ONLY',node=node,uid=1004,gid=1008,inputs=rows,
 mem_available_kib=mem,affinity_cpu_count=affinity,load1m=load,captured_epoch=time.time(),
 resource_ready=mem>=8192*1024 and affinity>=4 and load<=affinity-4,capacity_reserved=False,
 original_software_facts_requeried=False,source_copied=False,build_or_science_executed=False),sort_keys=True))
'''


def read(path): return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False); stream.write('\n')



def require_failed_build_continuation():
    order,receipt,failure,capture=[read(p) for p in (WORKORDER,FAILED_BASE+'.submission_receipt.json',
        FAILED_BASE+'.failure.json',FAILED_BASE+'.readback_result.json')]
    if (order.get('state')!='LOCAL_MINIMAL_BUILD_REPAIR_PREPARED_NOT_INSTALLED_OR_EXECUTED'
            or order.get('name')!=NAME or order.get('original_authority')!=AUTHORITY
            or order.get('failure')!=FAILED_BASE+'.failure.json' or order.get('preserved_failed_task')!='t30950'
            or order.get('worker')!='scripts/revision/'+NAME+'.py' or order.get('configuration')!='configs/'+NAME+'.json'
            or order.get('new_exclusive_build')!=worker.BUILD.as_posix()
            or order.get('accepted_source_baseline')!=worker.ORIGINAL.as_posix()
            or order.get('installation')!='NOT_RUN' or order.get('submission')!='NOT_RUN'
            or order.get('diagnostic_solve')!='NOT_RUN_AND_NOT_RELEASED_BY_THIS_SOFTWARE_BUILD'
            or order.get('old_environment_or_failed_tree_modified') is not False
            or order.get('old_task_or_entry_replayed') is not False):
        raise RuntimeError('new scoped continuation workorder differs; no Session')
    if (receipt.get('task_id')!='t30950' or receipt.get('node')!='node004' or receipt.get('case')!='build'
            or receipt.get('state')!='EXCLUSIVE_PROGRESS_BUILD_SUBMITTED_NOT_ACCEPTED'
            or receipt.get('signature')!='sensing-compressibility/'+FAILED_NAME+'/build'
            or receipt.get('output')!=(worker.ROOT/'data'/FAILED_NAME/'build').as_posix()
            or receipt.get('cpu_cores')!=4 or receipt.get('ram_mib')!=8192
            or receipt.get('max_auto_retry')!=0 or receipt.get('result_sync') is not False):
        raise RuntimeError('preserved failed t30950 receipt differs; no Session')
    if (failure.get('state')!='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY'
            or (failure.get('task_id'),failure.get('node'),failure.get('uid'),failure.get('gid'))!=('t30950','node004',1004,1008)
            or failure.get('original_exit_code')!=1 or failure.get('original_exit_token_matches') is not True
            or failure.get('original_exit')!=FAILED_EXIT or 'exclusive progress build phase failed: make' not in failure.get('log_tail','')
            or capture.get('returncode')!=0 or capture.get('stderr')!='' or json.loads(capture.get('stdout','null'))!=failure):
        raise RuntimeError('original t30950 exit1/current token or successful failure capture differs; no Session')


def require_prepared():
    review,first,authority,previous,facts=[read(p) for p in (REVIEW,FIRST,AUTHORITY,PREVIOUS,SOURCE_FACTS)]
    if (review.get('independent')!='PASS' or review.get('reviewed_worker')!='scripts/revision/'+NAME+'.py'
            or review.get('reviewed_config')!='configs/'+NAME+'.json' or review.get('reviewed_controller')!=CONTROLLER
            or first.get('state')!='PASS_FIRST_NEW_POSIX_CLOCK_SOURCE_DELTA_CONTRACTS_ONLY' or first.get('python_exit')!=0):
        raise RuntimeError('new progress source/controller independent review and FIRST required before Session')
    if (authority.get('state')!='HUMAN_AUTHORIZED_INDEPENDENT_BOUNDED_INNER_DIAGNOSTIC_COPY_AND_SINGLE_RUN'
            or authority.get('interval')!=[.9875,.9890625]
            or authority.get('preserved')!=dict(old_environment_untouched=True,old_tasks_not_replayed=True,
                solver_tolerance=1e-9,final_residual_max=1e-7,boundary_exclusion=1e-8,watchdog_seconds=82800,resource_policy_unchanged=True)
            or previous.get('scheduler_task_id')!='t30790'
            or previous.get('state')!='EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_COMPLETE_INNER_RUNTIME_STILL_UNOBSERVED'
            or previous.get('patch_marker')!=worker.PREVIOUS_MARKER
            or previous.get('binding',{}).get('new_slepc_mapped')!=(worker.ORIGINAL/worker.ARCH/'lib/libslepc.so.3.14.2').as_posix()
            or previous.get('binding',{}).get('original_petsc_mapped')!=worker.PETSC_LIBRARY.as_posix()
            or facts.get('state')!='NEW_INSTALLED_SOURCE_FACTS_ACCEPTED_NO_NEW_SOLVER_OR_LIBRARY_CHANGE'
            or facts.get('main_source_disposition')!='PASS'):
        raise RuntimeError('new direct diagnostic authority and preserved actual source/library facts required')
    if read('configs/'+NAME+'.json')!=worker.binding_definition(): raise RuntimeError('new progress-build config differs')
    require_failed_build_continuation()


def members():
    rows=[]
    for directory,suffix in [('scripts/revision','.py'),('configs','.json')]:
        body=(LOCAL/directory/(NAME+suffix)).read_bytes()
        if suffix=='.py': ast.parse(body,feature_version=(3,10))
        rows.append(dict(name=NAME+suffix,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(rows).encode('ascii')
    if len(wire)>65536: raise RuntimeError('new progress build pair exceeds existing64KiB installer')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in rows]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected progress-build request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='NEW_PROGRESS_BUILD_WORKER_CONFIG_INSTALLED_ONLY',members=inventory,snapshot=worker.SNAPSHOT.as_posix(),build_executed=False)


def prepare():
    require_prepared(); wire,inventory=members()
    save('installation_intent',dict(state='NEW_PROGRESS_BUILD_INSTALLATION_OPPORTUNITY_CONSUMED',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'progress build source stdout'),access.transport.channel_text(stderr.read(65537),'progress build source stderr'),stdout.channel.recv_exit_status())
        value=retain('installation_result',reply,session.selected_gateway)
    if (value.get('state'),value.get('members'),value.get('first_copy_bytes_compared'))!=('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',inventory,True):
        raise RuntimeError('first progress build source pair installation unconfirmed; no replay')
    report=prepared_record(inventory); save('prepared',report); return report


def descriptor(node):
    if node not in worker.NODES: raise ValueError('approved compute node required')
    command=shlex.join(['/usr/bin/timeout','--kill-after=30s',str(worker.TIMEOUT)+'s','env',*[k+'='+v for k,v in ENV.items()],
        worker.PYTHON.as_posix(),'-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--case','build','--write'])
    return dict(case='build',node=node,command=command,cwd=worker.ROOT.as_posix(),output=(worker.OUTPUT/'build').as_posix(),
        signature='sensing-compressibility/'+NAME+'/build',cpu_cores=worker.CPU,ram_mib=worker.RAM_MIB,max_auto_retry=0,result_sync=False)


def require_unattempted(item):
    if Path(str(BASE)+'.submission_intent.json').exists(): raise RuntimeError('new progress build actual already consumed')
    if any(r.get('signature')==item['signature'] for r in records.queue_tasks()): raise RuntimeError('new progress build already queued')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('new progress build archived; no replay')


def match_task(task,item):
    wanted=dict(signature=item['signature'],cmd=item['command'],cwd=item['cwd'],allowed_nodes=[item['node']],
        cpu_cores=worker.CPU,ram_mb=worker.RAM_MIB,max_auto_retry=0)
    if any(task.get(k)!=v for k,v in wanted.items()): raise RuntimeError('exact original progress-build task binding differs')


def submit(node):
    require_prepared(); item=descriptor(node); require_unattempted(item); _,inventory=members()
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=prepared_record(inventory):
        raise RuntimeError('original new progress build source installation required')
    inputs=worker.source_inputs(); save('submission_intent',dict(item,state='CONSUMED_BEFORE_NEW_PROGRESS_BUILD_NODE_ADMISSION'))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.BUILD.as_posix(),json.dumps(inventory),json.dumps(inputs),environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    elapsed=time.monotonic()-started
    if ((facts.get('state'),facts.get('node'),facts.get('uid'),facts.get('gid'))!=('NEW_PROGRESS_SOFTWARE_BUILD_ADMISSION_ONLY',node,1004,1008)
            or facts.get('resource_ready') is not True or not 0<=elapsed<=120 or facts.get('build_or_science_executed') is not False
            or facts.get('source_copied') is not False or facts.get('capacity_reserved') is not False
            or len(facts.get('inputs',[]))!=len(inputs) or {r.get('role') for r in facts.get('inputs',[])}!=set(inputs)
            or any(r.get('ready') is not True or r.get('path')!=inputs[r['role']]['path'] for r in facts['inputs'])):
        raise RuntimeError('fresh progress build dependencies/resources not admitted; no later remote/CLI')
    save('fresh_workorder',dict(item,local_monotonic_elapsed_seconds=elapsed,captured_epoch=facts['captured_epoch'],capacity_reserved=False))
    argv=[records.CLI,'submit','--description','Sensing new exclusive POSIX-clock declaration SLEPc build only','--cmd',item['command'],
        '--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility','--cpu',str(worker.CPU),
        '--ram-mb',str(worker.RAM_MIB),'--vram','0','--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt',
        '--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'Software-only new POSIX-clock declaration build and actual-library import mapping; preserve failed t30950 and no EPS, scientific matrix, factorization or numerical solve.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: environment.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole new progress build CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError('sole progress build CLI unconfirmed; no replay')
    match_task(records.exact_queue_records(ids)[ids[0]],item)
    report=dict(item,state='EXCLUSIVE_PROGRESS_BUILD_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False)
    save('submission_receipt',report); return report


def terminal_exit_candidate(task):
    return task.get('status') in ('done','failed') or (task.get('status')=='running'
        and task.get('terminal_transition_deferred') is True and type(task.get('exit_code')) is int
        and type(task.get('backend_finished_at')) in (int,float) and task['backend_finished_at']>0)


def collect():
    require_prepared(); receipt=read(Path(str(BASE)+'.submission_receipt.json').relative_to(LOCAL)); item=descriptor(receipt['node'])
    if receipt!=dict(item,state='EXCLUSIVE_PROGRESS_BUILD_SUBMITTED_NOT_ACCEPTED',task_id=receipt['task_id'],scientific_acceptance=False):
        raise RuntimeError('original new progress build receipt differs')
    task=records.exact_queue_records([receipt['task_id']])[receipt['task_id']]; match_task(task,item)
    if not terminal_exit_candidate(task): return dict(state='PROGRESS_BUILD_NOT_TERMINAL_NO_SESSION',task_id=task['id'],status=task.get('status'))
    if (task.get('node')!=item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task['id']+'_')
            or task.get('log_path')!='/tmp/sched_'+task['id']+'.log'):
        raise RuntimeError('original new progress build terminal exit/token/log absent')
    wanted=dict(schema=NAME,state='EXCLUSIVE_PROGRESS_BUILD_AND_IMPORT_COMPLETE_HOOK_RUNTIME_UNOBSERVED',
        scheduler_task_id=task['id'],case='build',node=item['node'],uid=1004,gid=1008)
    save('readback_intent',dict(item,task_id=task['id'],original_exit_path=task['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task['id'],task['exit_status_path'],task['exit_status_token'],
            task['log_path'],item['output'],str(task['exit_code']),json.dumps(wanted),environment=ENV)
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(task['id'],item['node'],task['exit_code'],True):
        raise RuntimeError('original new progress build exit identity differs')
    if task['exit_code']:
        save('failure',value); raise RuntimeError('new progress build failed; preserve original evidence without replay')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'): raise RuntimeError('small new progress build summary bytes differ')
    original=json.loads(body)
    if (any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items())
            or original.get('progress_runtime_observed') is not False or original.get('scientific_solve_released') is not False):
        raise RuntimeError('software-only new progress build result scope differs')
    destination=LOCAL/('logs/'+NAME+'_originals'); destination.mkdir(exist_ok=False); path=destination/'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first progress build summary copy differs')
    report=dict(state='NEW_PROGRESS_BUILD_SUMMARY_FIRST_COPIED_PENDING_SOFTWARE_REVIEW',task_id=task['id'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',report); return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('phase',choices=['prepare','submit','collect']); parser.add_argument('--node')
    args=parser.parse_args(argv); code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase!='submit' and args.node: raise ValueError('only submit accepts its one approved node')
        report=prepare() if args.phase=='prepare' else submit(args.node) if args.phase=='submit' else collect(); code=0
    except Exception as exc:
        report=dict(state='HOLD_NEW_PROGRESS_BUILD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key,None)
    if report.get('state')!='PROGRESS_BUILD_NOT_TERMINAL_NO_SESSION': save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True)); return code


if __name__=='__main__': raise SystemExit(main())
