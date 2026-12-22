"""New seq20 upper2 after accepted real midpoint; unchanged fresh admission."""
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
import prepare_submit_stage1_v10k_four_closure_verifiedfirst_once_20261030_r1 as retained
import stage1_v10k_seq20_upper2_verifiedfirst_20261102_r1 as worker

LOCAL,ROOT,PYTHON,NODES=retained.LOCAL,retained.ROOT,retained.PYTHON,retained.NODES
access,records,admission=retained.access,retained.records,retained.admission
ENV=dict(retained.ENV);NAME=worker.NAME;WORKER=worker.WORKER_NAME
STARTUP_ORDER=worker.STARTUP_ORDER;RETAINED_UNKNOWN_NODES=retained.RETAINED_UNKNOWN_NODES
ACCOUNT_SOURCE,ACCOUNT_STDOUT_LIMIT=retained.ACCOUNT_SOURCE,retained.ACCOUNT_STDOUT_LIMIT
TARGET_SOURCE,INSTALL_SOURCE,NODE_SOURCE=retained.TARGET_SOURCE,retained.INSTALL_SOURCE,retained.NODE_SOURCE
save,load,request=retained.save,retained.load,retained.request
require_unattempted,reservation_snapshot,reserved_nodes=retained.require_unattempted,retained.reservation_snapshot,retained.reserved_nodes


def context():
    return dict(key=worker.KEY,target=dict(worker.TARGET,run_prefix=worker.RUN_PREFIX),
        base=LOCAL/('logs/'+NAME+'.dispatch'),config=LOCAL/('configs/'+NAME+'.json'),snapshot=worker.SNAPSHOT,
        manifest=worker.SNAPSHOT+'/configs/target.json',signature='sensing-compressibility/v10k-seq20-upper2-verifiedfirst-20261102-r1',
        coordinate='10109375_10125000')


def read_record(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def definition(c):
    config=read_record(c['config'].relative_to(LOCAL));worker.validate_definition(config)
    original=read_record('configs/stage1_v10k_seq20_right_verifiedfirst_20261026_r1.json')
    unchanged=('original_files','scientific_dependencies','admission','allocated_logical_cpus','scientific_physical_cores','memory_gib',
        'minimum_live_available_memory_gib','load_is_independent_veto','walltime_seconds','watchdog_seconds','heartbeat_seconds','tol','residual_gate',
        'cpu_resource_policy','max_parallel_jobs','max_jobs_per_node')
    if 'run_id' in config or any(config.get(k)!=original.get(k) for k in unchanged):
        raise RuntimeError('unminted run and original resource/numerical settings required')
    binding=worker.BINDING;left=binding['accepted_lower'];scalar=binding['scalar'];cut=binding['real_cut']
    main_child=read_record(left['main_record']);independent_child=read_record(left['independent_record'])
    for record in (main_child,independent_child):
        retained.require_fields(record,dict(state='SCIENTIFICALLY_ACCEPTED_CHILD_ONLY',task_id=left['task_id'],
            run_id=left['run_id'],prefix=left['prefix'],interval=left['interval'],parent_full_stage1_or_energy_promoted=False),
            'accepted t26107 child-only source')
    retained.require_fields(main_child['original_compute_node_published_validation'],dict(n_eigenpairs=left['observed_count'],
        eigenvalue_min=left['eigenvalue_min'],eigenvalue_max=left['eigenvalue_max'],
        relative_residual_max=left['maximum_relative_residual']),'original accepted lower validation summary')
    retained.require_fields(independent_child,dict(independent_qualification='PASS',scientific_child_acceptance=True,
        n_eigenpairs=left['observed_count'],eigenvalue_min=left['eigenvalue_min'],eigenvalue_max=left['eigenvalue_max'],
        maximum_relative_residual=left['maximum_relative_residual'],expected_count=None),'independent accepted lower46')
    main=read_record(scalar['main_record']);independent=read_record(scalar['independent_record'])
    state='SCIENTIFICALLY_ACCEPTED_SEQ20_MIDPOINT2_SCALAR_BOUNDARY_ONLY'
    retained.require_fields(main,dict(state=state,main='PASS',task_id=scalar['task_id'],accepted_lower_task_id=left['task_id'],
        accepted_lower_run_id=left['run_id'],failed_parent_task_id=binding['failed_parent']['task_id'],
        failed_parent_run_id=binding['failed_parent']['run_id'],comparison_passed=True,accepted_lower_observed_count=46,
        actual_parent_lower_subset_count=46,spectral_match_max_abs=scalar['spectral_match_max_abs'],
        modal_match_max_abs=scalar['modal_match_max_abs'],spectral_atol=1e-8,modal_atol=1e-6,
        upper_interval=worker.TARGET['interval'],upper_expected_count=None,upper_numeric_predecessor_accepted=True,
        upper_execution_admitted_or_submitted=False,failed_parent_accepted=False,parent_full_stage1_or_energy_promoted=False),
        'accepted new midpoint2 main predecessor')
    retained.require_fields(independent,dict(state=state,independent='PASS',task_id=scalar['task_id'],sequence=20,split=cut['boundary'],
        accepted_lower_task=left['task_id'],accepted_lower_run_id=left['run_id'],failed_parent_task=binding['failed_parent']['task_id'],
        failed_parent_run_id=binding['failed_parent']['run_id'],comparison_passed=True,failed_parent_accepted=False,
        upper_interval=worker.TARGET['interval'],upper_expected_count=None,upper_boundary_numerically_eligible=True,
        upper_ready_or_submitted=False,full_stage1_or_energy_promoted=False),'accepted new midpoint2 independent predecessor')
    wanted_cut=dict(boundary=cut['boundary'],boundary_exclusion=1e-8,accepted_lower_max=cut['accepted_left_max'],
        failed_parent_left_neighbor=cut['diagnostic_left_neighbor'],failed_parent_right_neighbor=cut['diagnostic_right_min'],
        actual_shared_gap=cut['actual_shared_gap'],near_start_count=0,near_midpoint_count=0,geometry_passed=True)
    for record in (main,independent):
        retained.require_fields(record['midpoint'],wanted_cut,'original accepted real midpoint geometry')
    retained.require_fields(independent['per_mode_comparison'],dict(accepted_count=46,actual_failed_parent_lower_subset_count=46,
        counts_match=True,spectral_match_max_abs=scalar['spectral_match_max_abs'],spectral_atol=1e-8,
        modal_match_max_abs=scalar['modal_match_max_abs'],modal_atol=1e-6,new_per_mode_comparisons=1),
        'original accepted restricted mode comparison')
    failed=binding['failed_parent'];failure=read_record(failed['main_record'])['t24653']
    retained.require_fields(failure,dict(node='node002',run_id=failed['run_id'],interval=failed['interval'],
        state='CONFIRMED_TERMINAL_NUMERICAL_RESIDUAL_FAILURE_NOT_ACCEPTED',scheduler_and_worker_and_solver_exit_codes=[1,1,1],
        observed_diagnostic_eigenpairs=failed['observed_diagnostic_count'],maximum_relative_residual=failed['maximum_relative_residual'],
        unchanged_tol=1e-9,unchanged_residual_gate=1e-7,solver_status='quality_gate_failed',scientific_acceptance=False),
        'retained failed diagnostic parent')
    other=read_record(failed['independent_record'])['t24653']
    retained.require_fields(other,dict(task_id=failed['task_id'],run_id=failed['run_id'],interval=failed['interval'],
        diagnostic_eigenpairs=failed['observed_diagnostic_count'],maximum_relative_residual=failed['maximum_relative_residual'],
        solver_status='quality_gate_failed',tol=1e-9,unchanged_residual_gate=1e-7,scheduler_exit=1,worker_exit=1,
        solver_exit=1,scientific_acceptance=False),'retained failed parent independent disposition')
    former=read_record('configs/stage1_v10k_seq20_lower2_verifiedfirst_20261101_r1.json')
    retained.require_fields(former,dict(target_key='seq20_lower2',prefix=left['prefix'],interval=left['interval'],expected_count=None),
        'original accepted lower2 target lineage')
    if (former['scientific_binding']['failed_parent']!=failed
            or former['scientific_binding']['failed_ancestor']!=binding['failed_ancestor']):
        raise RuntimeError('failed diagnostic parent/ancestor lineage differs')
    return config

def phase_command(c,run_id):
    return shlex.join(['timeout','86400s','env',*[k+'='+v for k,v in ENV.items()],PYTHON,'-B',ROOT+'/'+c['snapshot']+'/'+WORKER,
        '--target',worker.KEY,'--manifest',ROOT+'/'+c['manifest'],'--run-id',run_id])+' --scheduler-task-id "$SCHEDULEURM_TASK_ID"'


def prepare(c):
    manifest=definition(c);require_unattempted(c)
    if Path(str(c['base'])+'.preparation_intent.json').exists():raise RuntimeError('new upper2 preparation consumed; no replay')
    run_id=worker.RUN_PREFIX+time.strftime('%Y%m%dT%H%M%SZ',time.gmtime());manifest['run_id']=run_id
    source=(LOCAL/'scripts/revision'/WORKER).read_bytes();ast.parse(source,feature_version=(3,10));body=(json.dumps(manifest,sort_keys=True,allow_nan=False)+'\n').encode()
    members=[dict(name=WORKER,bytes=len(source)),dict(name='configs/target.json',bytes=len(body))]
    wire=json.dumps([dict(row,body_base64=base64.b64encode(data).decode('ascii')) for row,data in zip(members,(source,body))]).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new upper2 two-member wire exceeds64KiB')
    save(c,'preparation_intent',dict(state='CONSUMED_BEFORE_NEW_UPPER2_SESSION',target_key=worker.KEY,run_id=run_id,members=members,
        retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES),scientific_execution=False));save(c,'manifest',manifest)
    accounts,decisions,resources,ready={},{},{},[];keys={k:Path(r'C:\Users\Liang\.ssh\id_ed25519') for k in ('GPU2','GPU1','311linux','HPC')}
    with access.KeyObservationSession(keys) as session:
        pre=request(c,session,'preinstall_target',TARGET_SOURCE,ROOT,worker.TARGET['prefix'],c['snapshot'],'0')
        if pre.get('existing') or pre.get('coordinate_family_complete') is not True:raise RuntimeError('new upper2 coordinate-family occupied/incomplete')
        for node in NODES:
            facts=request(c,session,'account_'+node,ACCOUNT_SOURCE,node,'-1',node=node);access.passive_account_bound_summary(facts);accounts[node]=facts
        current=admission.current_records();save(c,'scheduler_after_account',current);reservations=reservation_snapshot();save(c,'long_spectrum_reservations_after_account',reservations);held=reserved_nodes(reservations)
        for node in NODES:
            decision=admission.classify_node(node,[r for r in current if r['node']==node],accounts[node])
            if node in held or len(reservations)>=6:decision.update(eligible=False,reason='NODE_RESERVED_OR_SIX_INTERVAL_LIMIT',exit_items=[])
            if decision['eligible'] and decision['exit_items']:
                items=[{k:r[k] for k in ('id','exit_status_path','exit_status_token')} for r in decision['exit_items']]
                facts=request(c,session,'original_exits_'+node,admission.EXIT_SOURCE,node,json.dumps(items),node=node)
                if not admission.exits_eligible(node,items,facts):decision.update(eligible=False,reason='UNKNOWN_ORIGINAL_EXIT_EXCLUDED')
            decisions[node]=decision
        after=admission.current_records();save(c,'scheduler_after_exits',after)
        for node in admission.changed_nodes(current,after):decisions[node].update(eligible=False,reason='ALLOCATION_IDENTITY_CHANGED_AFTER_ACCOUNT')
        save(c,'node_account_decisions',dict(nodes=decisions,retained_unknown_nodes=list(RETAINED_UNKNOWN_NODES)))
        if not any(row['eligible'] for row in decisions.values()):raise RuntimeError('no fresh complete-account candidate; no installation/submit')
        if any(not 0<=time.time()-r['captured_at_epoch']<=120 for r in accounts.values()):raise RuntimeError('account evidence expired before installation')
        command=access.transport.python_command(INSTALL_SOURCE,ROOT+'/'+c['snapshot'],json.dumps([WORKER,'configs/target.json']),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=60);stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'new upper2 install stdout'),access.transport.channel_text(stderr.read(65537),'new upper2 install stderr'),stdout.channel.recv_exit_status())
        save(c,'installation',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:raise RuntimeError('new upper2 installation incomplete; no later request/replay')
        installed=json.loads(reply.stdout)
        if (installed.get('state'),installed.get('members'),installed.get('first_copy_bytes_compared'))!=('NEW_TARGET_TWO_MEMBERS_INSTALLED_ONLY',members,True):raise RuntimeError('new upper2 installation unconfirmed')
        for node in NODES:
            facts=request(c,session,'resources_'+node,NODE_SOURCE,ROOT,node,c['snapshot'],run_id,WORKER,worker.KEY,json.dumps(members),'1' if decisions[node]['eligible'] else '0',node=node)
            if facts.get('node')!=node or facts.get('dependencies_visible') is not True or facts.get('scientific_execution') is not False or facts.get('accepted_assets_rehashed') is not False:raise RuntimeError('new upper2 source/resource visibility scope differs')
            if facts.get('state')=='NEW_TARGET_READY_MEASURED_CORE_RESOURCES_ONLY' and decisions[node]['eligible']:ready.append(node);resources[node]=facts['facts']
            elif facts.get('state') not in ('NEW_TARGET_DEPENDENCIES_VISIBLE_NODE_EXCLUDED','NEW_TARGET_HELD_MEASURED_CORE_RESOURCES_ONLY'):raise RuntimeError('new upper2 node disposition differs')
        post=request(c,session,'postinstall_target',TARGET_SOURCE,ROOT,worker.TARGET['prefix'],c['snapshot'],'1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True:raise RuntimeError('postinstall new upper2 coordinate-family occupied/incomplete')
        final=admission.current_records();save(c,'scheduler_at_final',final);reserved=reservation_snapshot();save(c,'long_spectrum_reservations_at_final',reserved)
        blocked=admission.changed_nodes(current,final)|reserved_nodes(reserved);legacy={'RUNNING','COMPLETING','CONFIGURING','RESIZING','SUSPENDED'}
        ready=[node for node in ready if node not in blocked and len(reserved)<6 and not any(r['user'] in retained.OWN_LEGACY_USERS and r['state'] in legacy and access.legacy_contains_node(r['nodes'],node) for r in post['queue'])]
        save(c,'legacy_overlap_decisions',dict(allowed_nodes=ready,blocked_nodes=sorted(blocked)))
        if any(not 0<=time.time()-r['captured_at_epoch']<=120 for r in accounts.values()):raise RuntimeError('account evidence expired before singleton preparation')
    if not ready:raise RuntimeError('no measured12physical/24logical/96GiB/13lock candidate; actual unattempted')
    node=ready[0];prepared=dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=worker.KEY,run_id=run_id,prefix=worker.TARGET['prefix'],interval=worker.TARGET['interval'],
        signature=c['signature'],command=phase_command(c,run_id),allowed_nodes=[node],source_members=members,complete_account_nodes=list(NODES),candidate_node_accounts=decisions,
        resource_facts={node:resources[node]},account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,
        expected_count=None,startup_order=STARTUP_ORDER,prepared_at_epoch=time.time(),scientific_acceptance=False)
    save(c,'prepared',prepared);return prepared


def submission_argv(c,prepared):
    retained.require_fields(prepared,dict(state='NEW_TARGET_PREPARED_NOT_SUBMITTED',target_key=worker.KEY,signature=c['signature'],prefix=worker.TARGET['prefix'],interval=worker.TARGET['interval'],
        complete_account_nodes=list(NODES),account_reconciled_for_allowed_nodes=True,worker_reobserves_and_holds_resources=True,expected_count=None,startup_order=STARTUP_ORDER),'fresh new upper2 preparation')
    nodes=prepared.get('allowed_nodes',[])
    if (re.fullmatch(worker.RUN_PREFIX+r'\d{8}T\d{6}Z',prepared.get('run_id','')) is None or len(nodes)!=1 or nodes[0] not in NODES or nodes[0] in RETAINED_UNKNOWN_NODES
            or prepared.get('command')!=phase_command(c,prepared['run_id']) or not 0<=time.time()-prepared.get('prepared_at_epoch',0)<=120):raise RuntimeError('fresh new upper2 singleton command/node required')
    reservations=reservation_snapshot()
    if nodes[0] in reserved_nodes(reservations) or len(reservations)>=6:raise RuntimeError('new upper2 node reserved or six-interval limit')
    return [records.CLI,'submit','--description','V10k seq20 new upper2 after actual midpoint1.0109375','--cmd',prepared['command'],'--cwd',ROOT,'--signature',c['signature'],
        '--project','sensing-compressibility','--cpu','12','--ram-mb','65536','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',nodes[0]]


def submit(c):
    definition(c);require_unattempted(c);prepared=load(c,'prepared');argv=submission_argv(c,prepared)
    save(c,'submission_intent',dict(state='SOLE_NEW_TARGET_CONSUMED_BEFORE_CLI',argv=argv,prepared=prepared,result_sync=False))
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(c,'submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)));raise RuntimeError('new upper2 CLI uncertain; no replay') from exc
    save(c,'submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr,uncertain=False));ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1:raise RuntimeError('new upper2 sole queue outcome unconfirmed; no replay')
    actual=records.exact_queue_records(ids)[ids[0]]
    if tuple(actual.get(k) for k in ('signature','cmd','cwd','cpu_cores','ram_mb','allowed_nodes','max_auto_retry'))!=(c['signature'],prepared['command'],ROOT,12,65536,prepared['allowed_nodes'],0):raise RuntimeError('new upper2 actual queue identity/resources differ')
    receipt=dict(prepared,state='NEW_TARGET_SUBMITTED_NOT_SCIENTIFICALLY_ACCEPTED',task_id=ids[0],cpu_cores=12,ram_mib=65536,max_auto_retry=0,result_sync=False);save(c,'receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit'));args=parser.parse_args(argv);c=context();code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        report=prepare(c) if args.phase=='prepare' else submit(c);code=0
    except Exception as exc:report=dict(state='HOLD_NEW_SEQ20_UPPER2_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',target_key=worker.KEY,error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    save(c,args.phase+'_disposition',report);print(json.dumps(report,sort_keys=True));return code

if __name__=='__main__':raise SystemExit(main())
