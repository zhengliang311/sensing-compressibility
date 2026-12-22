"""Candidate-CPU-only seq19 continuation; retain noncandidate node007 UNKNOWN."""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import continue_stage1_v10k_seq19_installed_account_once_20261020_r4 as retained
original=retained.original
BASE=original.LOCAL/'logs/stage1_v10k_seq19_candidate_cpu_installed_continuation_20261020_r5'


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def request(session,label,source,*args,node=None):
    command=original.access.transport.python_command(source,*args,environment=original.ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    save(label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    limit=524288 if source==original.access.ACCOUNT_BOUND_SOURCE else 262144
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>limit:
        raise RuntimeError('seq19 candidate-CPU selected request incomplete; no later request or replay')
    return json.loads(reply.stdout)


def candidate_records(records=None):
    records=retained.current_records() if records is None else records
    return [row for row in records if row['node'] in original.NODES]


def excluded_unknowns(records,captured_at):
    return [dict(task_id=row['id'],node='node007',state_at_retained_capture='UNKNOWN_LAUNCHING_NO_EXIT_BINDING',
        retained_capture_epoch=captured_at,current_state_reobserved=False,terminal_claimed=False,resource_released=False)
        for row in records if row['node']=='node007' and not row.get('remote_pids') and not row.get('process_group')
        and (not row.get('exit_status_path') or not row.get('exit_status_token'))]


def prerequisites():
    manifest,members=retained.installed_prerequisites()
    failure=json.loads(Path(str(retained.BASE)+'.failure_disposition.json').read_text())
    if (failure.get('state')!='HOLD_SEQ19_INSTALLED_CONTINUATION_NO_LATER_REQUEST_OR_REPLAY'
            or failure.get('error')!='absent-root or unknown launching task has no original exit/token binding'):
        raise RuntimeError('candidate scope requires the exact retained r4 noncandidate-binding failure')
    rows=json.loads(Path(str(retained.BASE)+'.scheduler_after_account.json').read_text())
    capture=json.loads(Path(str(retained.BASE)+'.account_node007.json').read_text())
    facts=json.loads(capture['stdout']);excluded=excluded_unknowns(rows,facts['captured_at_epoch'])
    candidate_accounts={}
    for node in original.NODES:
        capture=json.loads(Path(str(retained.BASE)+'.account_'+node+'.json').read_text())
        candidate_accounts[node]=json.loads(capture['stdout'])
    for row in candidate_records(rows):
        if (not retained.actual_roots(row,candidate_accounts[row['node']])
                and (not row.get('exit_status_path') or not row.get('exit_status_token'))):
            raise RuntimeError('retained missing binding was not limited to noncandidate node007')
    if [row['task_id'] for row in excluded]!=['t12229','t12230','t12231','t12232','t12233','t12234']:
        raise RuntimeError('exact six retained noncandidate UNKNOWN records required')
    return manifest,members,excluded


def run():
    manifest,members,excluded=prerequisites();run_id=manifest['run_id']
    save('intent',dict(state='READ_ONLY_INSTALLED_SOURCE_CONTINUATION_CONSUMED_BEFORE_SESSION',
        original_dispatch=str(original.BASE.relative_to(original.LOCAL)),run_id=run_id,source_installation_replayed=False,
        candidate_nodes=list(original.NODES),excluded_node007_unknown=excluded,whole_seven_node_terminal_resolution_claimed=False,
        original_exit_bytes_max=4096,scientific_execution=False,queue_modified=False))
    before=candidate_records();save('scheduler_before',before)
    accounts={};terminal=[];ready=[]
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with original.access.KeyObservationSession(keys) as session:
        account=request(session,'preaccount_target',original.ACCOUNT_SOURCE,original.ROOT,original.PREFIX,original.SNAPSHOT,'1')
        if account.get('existing') or account.get('coordinate_family_complete') is not True:
            raise RuntimeError('original seq19 installed coordinate family occupied/incomplete')
        for node in original.NODES:
            facts=request(session,'account_'+node,original.access.ACCOUNT_BOUND_SOURCE,node,'-1',node=node)
            original.access.passive_account_bound_summary(facts);accounts[node]=facts
        after=candidate_records();save('scheduler_after_account',after)
        live,needed=retained.classify_records(after,accounts)
        save('account_classification',dict(actual_live=live,original_exit_needed={node:[row['id'] for row in rows] for node,rows in needed.items()}))
        for node,items in needed.items():
            if not items:continue
            selected=[{key:item[key] for key in ('id','exit_status_path','exit_status_token')} for item in items]
            facts=request(session,'original_exits_'+node,retained.STATUS_SOURCE,node,json.dumps(selected),node=node)
            terminal.extend(retained.validate_terminal_batch(node,items,facts))
        current=candidate_records();save('scheduler_after_exits',current)
        confirmed={row['task_id'] for row in terminal};known={row['id']:row for row in after}
        for row in current:
            earlier=known.get(row['id'])
            if earlier is None or any(row.get(key)!=earlier.get(key) for key in ('node','remote_pids','process_group','exit_status_token')):
                raise RuntimeError('new allocation identity appeared after complete account capture')
            if row['id'] not in confirmed and not retained.actual_roots(row,accounts[row['node']]):
                raise RuntimeError('cached allocation is neither observed live nor proven original terminal')
        save('original_terminal_account_resolution',dict(state='ACTUAL_LIVE_AND_ORIGINAL_TERMINAL_TASKS_RECONCILED_ONLY',
            original_terminal=terminal,actual_live=live,excluded_node007_unknown=excluded,
            candidate_cpu_account_complete=True,whole_seven_node_terminal_resolution_claimed=False,queue_modified=False,scientific_acceptance=False))
        for node in original.NODES:
            facts=request(session,'resources_'+node,original.NODE,original.ROOT,node,original.SNAPSHOT,run_id,json.dumps(members),node=node)
            if facts.get('node')!=node or facts.get('scientific_execution') is not False:raise RuntimeError('seq19 resource scope differs')
            if facts.get('state')=='SEQ19_READY_MEASURED_CORE_RESOURCES_ONLY':ready.append(node)
            elif facts.get('state')!='SEQ19_HELD_MEASURED_CORE_RESOURCES_ONLY':raise RuntimeError('seq19 resource state differs')
        post=request(session,'postaccount_target',original.ACCOUNT_SOURCE,original.ROOT,original.PREFIX,original.SNAPSHOT,'1')
        if post.get('existing') or post.get('coordinate_family_complete') is not True:raise RuntimeError('seq19 post-target family occupied/incomplete')
        states={'RUNNING','COMPLETING','CONFIGURING','RESIZING','SUSPENDED'}
        ready=[node for node in ready if not any(row['state'] in states and original.access.legacy_contains_node(row['nodes'],node) for row in post['queue'])]
        if any(not 0<=time.time()-facts['captured_at_epoch']<=120 for facts in accounts.values()):
            raise RuntimeError('fresh complete account capture expired before preparation')
    if not ready:raise RuntimeError('seq19 has no eligible current measured core/memory/lock node')
    prepared=dict(state='SEQ19_PREPARED_NOT_SUBMITTED',run_id=run_id,prefix=original.PREFIX,interval=[1.,1.00625],
        command=original.phase_command(run_id),signature=original.SIGNATURE,allowed_nodes=ready,source_members=members,
        scientific_acceptance=False,complete_account_nodes=list(original.NODES),account_reconciled=True,
        worker_reobserves_resources=True,installed_readonly_continuation=str(BASE.relative_to(original.LOCAL)),
        cached_original_terminal_tasks=len(terminal),actual_live_account_tasks=len(live),
        excluded_node007_unknown=excluded,whole_seven_node_terminal_resolution_claimed=False)
    original.save('prepared',prepared)  # First and only creation; never overwrite r3 evidence.
    report=dict(state='SEQ19_CANDIDATE_CPU_INSTALLED_CONTINUATION_PREPARED_NOT_SUBMITTED',run_id=run_id,allowed_nodes=ready,
        original_terminal_tasks=len(terminal),actual_live_account_tasks=len(live),excluded_node007_unknown=excluded,
        candidate_cpu_account_complete=True,whole_seven_node_terminal_resolution_claimed=False,source_installation_replayed=False,queue_modified=False,
        scientific_acceptance=False,next='Original still-unconsumed --scheduleurm-seq19 submit once')
    save('disposition',report);return report


if __name__=='__main__':
    code=2
    try:
        if sys.argv[1:]!=['--execute']:raise RuntimeError('explicit execute required')
        report=run();code=0
    except Exception as exc:
        report=dict(state='HOLD_SEQ19_CANDIDATE_CPU_CONTINUATION_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc));save('failure_disposition',report)
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));sys.exit(code)

