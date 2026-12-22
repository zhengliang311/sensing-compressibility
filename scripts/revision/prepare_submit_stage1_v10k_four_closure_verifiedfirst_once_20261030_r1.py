"""Fresh one-shot Scheduleurm admission for four new dependency-ready V10k children."""
import argparse
import ast
import base64
import copy
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_released_targets_verifiedfirst_once_20261026_r1 as retained
import stage1_v10k_four_closure_verifiedfirst_20261030_r1 as fixed
from stage1_v10k_complete_account_source_20261026_r3 import ACCOUNT_SOURCE,ACCOUNT_STDOUT_LIMIT
admission,access,records=retained.admission,retained.access,retained.records
LOCAL,ROOT,PYTHON,NODES=retained.LOCAL,retained.ROOT,retained.PYTHON,retained.NODES
RETAINED_UNKNOWN_NODES,OWN_LEGACY_USERS=retained.RETAINED_UNKNOWN_NODES,retained.OWN_LEGACY_USERS
ENV=dict(retained.ENV);NAME=fixed.NAME;WORKER=fixed.WORKER_NAME;TARGETS=fixed.TARGETS;STARTUP_ORDER=fixed.STARTUP_ORDER
ORDER=tuple(TARGETS);CONFIG=LOCAL/'configs'/ (NAME+'.json')
RESOURCE_REFERENCE='configs/stage1_v10k_seq20_right_verifiedfirst_20261026_r1.json'
save,load,require_fields=retained.save,retained.load,retained.require_fields
require_unattempted,reservation_snapshot,reserved_nodes=retained.require_unattempted,retained.reservation_snapshot,retained.reserved_nodes
INSTALL_SOURCE=retained.INSTALL_SOURCE

TARGET_SOURCE=r'''
import json,os,pathlib,re,socket,subprocess,sys,time
root=pathlib.Path(sys.argv[1]);prefix,snapshot=sys.argv[2:4];installed=sys.argv[4]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new closure host/account differs')
reply=subprocess.run(['squeue','-h','-o','%A|%u|%T|%N|%C'],capture_output=True,text=True,timeout=30)
if reply.returncode or reply.stderr or len(reply.stdout)>8192:raise RuntimeError('complete legacy accounting unavailable')
rows=[]
for line in reply.stdout.splitlines():
 fields=line.strip().split('|')
 if len(fields)!=5 or not fields[4].isdigit():raise RuntimeError('legacy accounting row differs')
 rows.append(dict(job_id=fields[0],user=fields[1],state=fields[2],nodes=fields[3],logical_cpus=int(fields[4])))
coordinate=re.fullmatch(r'all4_w10_(\d+_\d+)_recert_r3',prefix).group(1)
families=('.slurm_runs/stage1_v10k','.direct_runs/stage1_v10k','.direct_dispatches/stage1_v10k',
 '.slurm_claims/stage1_v10k','.slurm_submit_intents/stage1_v10k','.slurm_submit_receipts/stage1_v10k',
 '.direct_claims/stage1_v10k','.direct_launch_intents/stage1_v10k','.direct_transition_claims/stage1_v10k_by_prefix',
 '.scheduleurm_runs/stage1_v10k','.scheduleurm_claims/stage1_v10k','.scheduleurm_launch_intents/stage1_v10k')
existing=[str(p.relative_to(root)) for family in families for p in (root/family).glob('*'+coordinate+'*')]
result=root/'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2'
for parent in (result,root/'logs',root/'code_snapshots'):existing.extend(str(p.relative_to(root)) for p in parent.glob('*'+coordinate+'*'))
if (root/snapshot).exists() and not installed:existing.append(snapshot)
if (root/'.direct_locks/stage1_v10k_orphan_block.json').exists():existing.append('legacy_orphan_block')
existing.extend(str(p.relative_to(root)) for p in (root/'.direct_locks/stage1_v10k_orphans').glob('*.json'))
print(json.dumps(dict(hostname='zndx',uid=1004,gid=1008,captured_at_epoch=time.time(),queue=rows,
 existing=sorted(set(existing)),coordinate_family_complete=True,scientific_execution=False),sort_keys=True))
'''

NODE_SOURCE=r'''
import importlib.util,json,os,pathlib,socket,sys
root=pathlib.Path(sys.argv[1]);node,snapshot,run_id,worker,key=sys.argv[2:7];members=json.loads(sys.argv[7]);eligible=sys.argv[8]=='1'
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new closure node/account differs')
if not(root/snapshot/'SOURCE_READY.json').is_file():raise RuntimeError('new source-ready metadata absent')
for row in members:
 path=root/snapshot/row['name']
 if not path.is_file() or not os.access(path,os.R_OK) or path.stat().st_size!=row['bytes']:raise RuntimeError('new source visibility differs')
spec=importlib.util.spec_from_file_location('new_closure_science',root/snapshot/worker);w=importlib.util.module_from_spec(spec);spec.loader.exec_module(w)
manifest=json.loads((root/snapshot/'configs/target.json').read_text())
if manifest.get('target_key')!=key or w.validate_work_order(manifest)!=run_id:raise RuntimeError('new manifest/run differs')
core=w.core_module();solver=w.imported_source_paths();v3=core.v3
files=[root/w.CORE_REL,solver,root/core.RESOURCE_SNAPSHOT/'scripts/revision/stage1_v10k_seq17_half2_freshcore_worker_20261016.py',v3.PYTHON_BIN]
files += [root/path for path in v3.EXPECTED_HASHES]
if not all(path.is_file() and os.access(path,os.R_OK) for path in files):raise RuntimeError('retained numerical/input dependencies absent')
if (root/v3.CACHE_REL).stat().st_size!=2231800531:raise RuntimeError('original V10k cache size differs')
if pathlib.Path(sys.executable).resolve()!=v3.PYTHON_BIN.resolve() or sys.version.split()[0]!='3.10.14' or v3.np.__version__!='2.1.3':raise RuntimeError('original numerical runtime differs')
report=dict(state='NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED',node=node,scientific_execution=False,accepted_assets_rehashed=False,capacity_reserved=False,dependencies_visible=True)
if eligible:
 try:report.update(state='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY',facts=w.prepare_cpu_selection(root,node,manifest))
 except v3.DirectRunError as exc:report.update(state='NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY',reason=str(exc))
print(json.dumps(report,sort_keys=True))
'''


def context(key):
    if key not in TARGETS:raise RuntimeError('only four new fixed closure children are released')
    t=TARGETS[key];snapshot='code_snapshots/'+NAME+'__'+key
    return dict(key=key,target=t,base=LOCAL/('logs/stage1_v10k_'+key+'_verifiedfirst_20261030_r1.dispatch'),
        snapshot=snapshot,manifest=snapshot+'/configs/target.json',signature='sensing-compressibility/v10k-'+key+'-verifiedfirst-20261030-r1',
        coordinate=re.fullmatch(r'all4_w10_(\d+_\d+)_recert_r3',t['prefix']).group(1))


def read_record(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def validate_local_target(c):
    release=read_record(CONFIG.relative_to(LOCAL));require_fields(release,dict(schema=NAME,release_order=list(ORDER),
        resource_reference=RESOURCE_REFERENCE,numerical_publication_library=fixed.CORE_REL.as_posix(),
        retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),expected_count=None,actual_new_scientific_execution=False),'new release config')
    template=read_record(RESOURCE_REFERENCE)
    # A small accepted summary is a predecessor binding, not a repeated scientific readback.
    binding=c['target']['scientific_binding'];scalar=binding['scalar'];failed=binding['failed_parent'];key=c['key']
    if key=='seq18_upper2':
        left=binding['accepted_lower'];independent=next(row for row in read_record(left['independent_record'])['results'] if row['task_id']==left['task_id'])
        require_fields(independent,dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY',main='PASS',independent='PASS',run_id=left['run_id'],
            interval=left['interval'],observed_eigenpairs=left['count'],eigenvalue_max=left['eigenvalue_max']),'accepted new lower2')
        main=read_record(scalar['main_record']);other=read_record(scalar['independent_record'])
        require_fields(main,dict(state='ACCEPTED_SCALAR_PREDECESSOR_ONLY',main='PASS',task_id='t22204',comparison_passed=True,
            spectral_match_max_abs=scalar['spectral_match_max_abs'],modal_match_max_abs=scalar['modal_match_max_abs'],upper_expected_count=None),'new actual midpoint main')
        require_fields(other,dict(state='PASS_SCALAR_PREDECESSOR_ONLY',independent='PASS',task_id='t22204',scalar_predecessor_accepted=True,
            upper_expected_count=None,independent_completeness_witness=False),'new actual midpoint independent')
        geometry=main['midpoint'];cut=binding['real_cut']
        require_fields(geometry,dict(boundary=cut['boundary'],accepted_lower_max=cut['accepted_left_max'],
            failed_parent_left_neighbor=cut['historical_left_neighbor'],failed_parent_right_neighbor=cut['historical_right_min'],
            near_start_count=0,near_midpoint_count=0,geometry_passed=True),'new actual midpoint geometry')
    else:
        seq=c['target']['sequence'];left=binding['accepted_lower'];main=read_record(scalar['main_record'])['pairs'][str(seq)]
        other=next(row for row in read_record(scalar['independent_record'])['pairs'] if row['sequence']==seq)
        require_fields(main,dict(task=scalar['task_id'],disposition='ACCEPTED_SCALAR_PREDECESSOR_ONLY',count=left['count'],
            spectral_max_abs=scalar['spectral_match_max_abs'],modal_max_abs=scalar['modal_match_max_abs'],geometry_passed=True,
            historical_right_min=binding['real_cut']['historical_right_min']),'retained scalar main')
        require_fields(other,dict(task_id=scalar['task_id'],disposition='ACCEPTED_SCALAR_PREDECESSOR_ONLY',accepted_left_count=left['count'],
            spectral_max_abs=scalar['spectral_match_max_abs'],modal_max_abs=scalar['modal_match_max_abs'],geometry_passed=True),'retained scalar independent')
        old=read_record('configs/stage1_v10k_seq'+str(seq)+'_right_verifiedfirst_20261026_r1.json')['scientific_binding']
        if old['accepted_lower']['run_id']!=left['run_id'] or old['accepted_lower']['eigenvalue_max']!=left['eigenvalue_max'] or old['real_cut']['accepted_left_max']!=binding['real_cut']['accepted_left_max']:
            raise RuntimeError('retained accepted left or real cut differs')
        if seq==20:
            failure=read_record(failed['main_record']);require_fields(failure,dict(state='CONFIRMED_TERMINAL_NUMERICAL_RESIDUAL_FAILURE_NOT_ACCEPTED',
                task_id=failed['task_id'],run_id=failed['run_id'],interval=failed['interval'],scientific_acceptance=False,
                original_exit_code=1,expected_count=None,failed_count_is_completeness_evidence=False),'new seq20 failure')
            require_fields(failure['worker_exit'],dict(exit_code=1,solver_returncode=1,status='solver_failed'),'new seq20 failed worker')
            require_fields(failure['solver'],dict(status='quality_gate_failed',relative_residual_max=failed['max_relative_residual'],
                n_eigenpairs=failed['observed_diagnostic_count'],tol=1e-9,max_relative_residual_allowed=1e-7),'new seq20 numerical failure')
            require_fields(failure['evidence'],dict(main='PASS_FAILURE_CLASSIFICATION_ONLY',independent='PASS_FAILURE_CLASSIFICATION_ONLY'),'new seq20 independent failure classification')
        else:
            failure=next(row for row in read_record(failed['independent_record'])['results'] if row['task_id']==failed['task_id'])
            require_fields(failure,dict(state='CONFIRMED_TERMINAL_NUMERICAL_RESIDUAL_FAILURE_NOT_ACCEPTED',scientific_acceptance=False,
                run_id=failed['run_id'],interval=failed['interval'],worker_exit_code=1,solver_returncode=1,solver_status='quality_gate_failed',
                maximum_relative_residual=failed['max_relative_residual'],observed_diagnostic_eigenpairs=failed['observed_diagnostic_count']),'retained failed child')
    manifest=copy.deepcopy(template);manifest.update({k:v for k,v in c['target'].items() if k!='run_prefix'})
    manifest.update(schema=NAME,target_key=key,execution_protocol='scheduleurm_'+key+'_verifiedfirst_20261030_r1',
        code_snapshot=c['snapshot'],expected_count=None,startup_order=STARTUP_ORDER)
    fixed.validate_scientific_dependency(manifest);return manifest


def require_release_order(c):
    for key in ORDER[:ORDER.index(c['key'])]:
        prior=load(context(key),'receipt')
        if prior.get('state')!='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED' or not prior.get('task_id'):
            raise RuntimeError('earlier released route has no confirmed sole submission; hold later route')


def phase_command(c,run_id):
    return shlex.join(['timeout','86400s','env',*[k+'='+v for k,v in ENV.items()],PYTHON,'-B',ROOT+'/'+c['snapshot']+'/'+WORKER,
        '--target',c['key'],'--manifest',ROOT+'/'+c['manifest'],'--run-id',run_id])+' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def request(c,session,label,source,*args,node=None):
    command=access.transport.python_command(source,*args,environment=ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    save(c,label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>(ACCOUNT_STDOUT_LIMIT if source==ACCOUNT_SOURCE else 262144):
        raise RuntimeError('new selected request incomplete; no later remote or queue or replay')
    return json.loads(reply.stdout)


def prepare(c):
    manifest=validate_local_target(c);require_release_order(c);require_unattempted(c)
    if Path(str(c['base'])+'.preparation_intent.json').exists():raise RuntimeError('new preparation consumed; no replay')
    run_id=c['target']['run_prefix']+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime());manifest['run_id']=run_id
    source=(LOCAL/'scripts/revision'/WORKER).read_bytes();ast.parse(source,feature_version=(3,10));body=(json.dumps(manifest,sort_keys=True,allow_nan=False)+'\n').encode()
    members=[dict(name=WORKER,bytes=len(source)),dict(name='configs/target.json',bytes=len(body))]
    wire=json.dumps([dict(row,body_base64=base64.b64encode(data).decode('ascii')) for row,data in zip(members,(source,body))]).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new worker/manifest exceeds64KiB wire')
    save(c,'preparation_intent',dict(state='CONSUMED_BEFORE_SESSION',target_key=c['key'],run_id=run_id,members=members,
        retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),scientific_execution=False));save(c,'manifest',manifest)
    accounts,decisions,resources,ready={},{},{},[]
    keys={key:Path(r'C:\Users\Liang\.ssh\id_ed25519') for key in ('GPU2','GPU1','311linux','HPC')}
    with access.KeyObservationSession(keys) as session:
        pre=request(c,session,'preinstall_target',TARGET_SOURCE,ROOT,c['target']['prefix'],c['snapshot'],'0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:raise RuntimeError('new coordinate-family occupied/incomplete')
        for node in NODES:
            facts=request(c,session,'account_'+node,ACCOUNT_SOURCE,node,'-1',node=node)
            access.passive_account_bound_summary(facts);accounts[node]=facts
        current=admission.current_records();save(c,'scheduler_after_account',current)
        reservations=reservation_snapshot();save(c,'long_spectrum_reservations_after_account',reservations);held=reserved_nodes(reservations)
        for node in NODES:
            decision=admission.classify_node(node,[row for row in current if row['node']==node],accounts[node])
            if node in held or len(reservations)>=6:decision.update(eligible=False,reason='NODE_RESERVED_BY_QUEUED_OR_ACTIVE_V10K_OR_SIX_INTERVAL_LIMIT',exit_items=[])
            if decision['eligible'] and decision['exit_items']:
                items=[{key:row[key] for key in ('id','exit_status_path','exit_status_token')} for row in decision['exit_items']]
                facts=request(c,session,'original_exits_'+node,admission.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not admission.exits_eligible(node,items,facts):decision.update(eligible=False,reason='NODE_UNKNOWN_ORIGINAL_EXIT_EXCLUDED')
            decisions[node]=decision
        after=admission.current_records();save(c,'scheduler_after_exits',after)
        for node in admission.changed_nodes(current,after):decisions[node].update(eligible=False,reason='NODE_ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT')
        save(c,'node_account_decisions',dict(nodes=decisions,retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),other_projects_queue_modified=False))
        if not any(row['eligible'] for row in decisions.values()):raise RuntimeError('no current account candidate; no installation/submission')
        if any(not 0<=time.time()-row['captured_at_epoch']<=120 for row in accounts.values()):raise RuntimeError('account evidence expired before installation')
        command=access.transport.python_command(INSTALL_SOURCE,ROOT+'/'+c['snapshot'],json.dumps([WORKER,'configs/target.json']),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'new closure install stdout'),access.transport.channel_text(stderr.read(65537),'new closure install stderr'),stdout.channel.recv_exit_status())
        save(c,'installation',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('new installation incomplete; no later request/replay')
        installed=json.loads(reply.stdout)
        if (installed.get('state'),installed.get('members'),installed.get('first_copy_bytes_compared'))!=('NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY',members,True):raise RuntimeError('new installation unconfirmed')
        for node in NODES:
            facts=request(c,session,'resources_'+node,NODE_SOURCE,ROOT,node,c['snapshot'],run_id,WORKER,c['key'],json.dumps(members),'1' if decisions[node]['eligible'] else '0',node=node)
            if facts.get('node')!=node or facts.get('dependencies_visible') is not True or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False:raise RuntimeError('new node visibility scope differs')
            if facts.get('state')=='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' and decisions[node]['eligible']:ready.append(node);resources[node]=facts['facts']
            elif facts.get('state') not in ('NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED','NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY'):raise RuntimeError('new node disposition differs')
        post=request(c,session,'postinstall_target',TARGET_SOURCE,ROOT,c['target']['prefix'],c['snapshot'],'1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True:raise RuntimeError('postinstall coordinate-family occupied/incomplete')
        final=admission.current_records();save(c,'scheduler_at_final',final);reserved=reservation_snapshot();save(c,'long_spectrum_reservations_at_final',reserved)
        blocked=admission.changed_nodes(current,final)|reserved_nodes(reserved);legacy={'RUNNING','COMPLETING','CONFIGURING','RESIZING','SUSPENDED'}
        ready=[node for node in ready if node not in blocked and len(reserved)<6 and not any(row['user'] in OWN_LEGACY_USERS and row['state'] in legacy and access.legacy_contains_node(row['nodes'],node) for row in post['queue'])]
        save(c,'legacy_overlap_decisions',dict(allowed_nodes=ready,blocked_nodes=sorted(blocked),foreign_active_rows_not_whole_node_veto=[row for row in post['queue'] if row['user'] not in OWN_LEGACY_USERS]))
        if any(not 0<=time.time()-row['captured_at_epoch']<=120 for row in accounts.values()):raise RuntimeError('account evidence expired before preparation')
    if not ready:raise RuntimeError('no measured12physical/24logical/96GiB/13lock candidate; actual unattempted')
    selected=ready[0];report=dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=c['key'],run_id=run_id,prefix=c['target']['prefix'],interval=c['target']['interval'],
        signature=c['signature'],command=phase_command(c,run_id),allowed_nodes=[selected],source_members=members,complete_account_nodes=list(NODES),candidate_node_accounts=decisions,
        resource_facts={selected:resources[selected]},account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,
        expected_count=None,startup_order=STARTUP_ORDER,prepared_at_epoch=time.time(),scientific_acceptance=False)
    save(c,'prepared',report);return report


def submission_argv(c,prepared):
    nodes=prepared.get('allowed_nodes',[])
    require_fields(prepared,dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=c['key'],signature=c['signature'],prefix=c['target']['prefix'],interval=c['target']['interval'],
        complete_account_nodes=list(NODES),account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,expected_count=None,startup_order=STARTUP_ORDER),'fresh new child preparation')
    if (re.fullmatch(c['target']['run_prefix']+r'\d{8}T\d{6}Z',prepared.get('run_id','')) is None or len(nodes)!=1 or nodes[0] not in NODES
            or nodes[0] in RETAINED_UNKNOWN_NODES or prepared.get('command')!=phase_command(c,prepared['run_id'])
            or not 0<=time.time()-prepared.get('prepared_at_epoch',0)<=120):raise RuntimeError('fresh singleton command/node preparation required')
    reservations=reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations)>=6:raise RuntimeError('node reserved or six-interval limit; actual not consumed')
    return [records.CLI,'submit','--description','V10k '+c['key']+' frozen verified-first solve','--cmd',prepared['command'],'--cwd',ROOT,
        '--signature',c['signature'],'--project','sensing-compressibility','--cpu','12','--ram-mb','65536','--vram','0','--max-auto-retry','0',
        '--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',nodes[0]]


def submit(c):
    validate_local_target(c);require_release_order(c);require_unattempted(c);prepared=load(c,'prepared');argv=submission_argv(c,prepared)
    save(c,'submission_intent',dict(state='SOLE_NEW_TARGET_CONSUMED_BEFORE_CLI',argv=argv,prepared=prepared,result_sync=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    paths=[Path(str(c['base'])+'.submission_'+key+'.txt') for key in ('stdout','stderr')];uncertain,code=False,None
    try:
        with paths[0].open('x',encoding='utf-8') as out,paths[1].open('x',encoding='utf-8') as err:
            process=subprocess.Popen(argv,cwd=LOCAL,env=environment,stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            try:code=process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                uncertain=True;process.kill()
                try:code=process.wait(timeout=5)
                except subprocess.TimeoutExpired:pass
        bodies=[]
        for path in paths:
            with path.open('rb') as stream:bodies.append(stream.read(65537))
        result=dict(returncode=code,stdout=bodies[0].decode(),stderr=bodies[1].decode(),uncertain=uncertain)
    except Exception as exc:
        save(c,'submission_result',dict(uncertain=True,error_type=type(exc).__name__,error=str(exc)));raise RuntimeError('new CLI outcome uncertain; no replay') from exc
    save(c,'submission_result',result);ids=re.findall(r'submitted (t\d+)',result['stdout'],re.IGNORECASE)
    if uncertain or code or result['stderr'] or any(len(body)>65536 for body in bodies) or len(ids)!=1:raise RuntimeError('sole queue outcome unconfirmed; preserve/no replay')
    actual=records.exact_queue_records(ids)[ids[0]]
    if (actual.get('signature'),actual.get('cmd'),actual.get('cwd'),actual.get('cpu_cores'),actual.get('ram_mb'),actual.get('allowed_nodes'),actual.get('max_auto_retry'))!=(c['signature'],prepared['command'],ROOT,12,65536,prepared['allowed_nodes'],0):raise RuntimeError('actual queue identity/resources differ')
    receipt=dict(prepared,state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',task_id=ids[0],cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False)
    save(c,'receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('target',choices=ORDER);parser.add_argument('phase',choices=('prepare','submit'));args=parser.parse_args(argv);c=context(args.target);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=prepare(c) if args.phase=='prepare' else submit(c);code=0
    except Exception as exc:report=dict(state='HOLD_NEW_TARGET_NO_LATER_REMOTE_OR_QUEUE_NO_REPLAY',target_key=args.target,error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    save(c,args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));return code

if __name__=='__main__':raise SystemExit(main())
