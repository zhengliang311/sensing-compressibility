"""Read-only seq19 installed-source continuation after cached-account mismatch."""
import json
import os
from pathlib import Path
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage1_v10k_seq19_scheduleurm_once_20261020_r3 as original

BASE=original.LOCAL/'logs/stage1_v10k_seq19_installed_account_continuation_20261020_r4'
STATUS_SOURCE=r'''
import json,math,os,pathlib,socket,sys,time
node=sys.argv[1];items=json.loads(sys.argv[2])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('seq19 original task-exit node/account differs')
observed=[];complete=True
for item in items:
    record=dict(task_id=item['id'],node=node,terminal=False)
    path=pathlib.Path(item['exit_status_path'])
    if not path.is_file():
        record['reason']='original_exit_absent';observed.append(record);complete=False;break
    with path.open('rb') as stream:body=stream.read(4097)
    if not 0<len(body)<=4096:
        record['reason']='original_exit_missing_or_oversized';observed.append(record);complete=False;break
    raw=body.decode();fields=raw.strip().split('\t');record['original_exit']=raw
    if len(fields)!=3 or fields[2]!=item['exit_status_token']:
        record['reason']='original_exit_token_unknown_or_different';observed.append(record);complete=False;break
    code=int(fields[0]);finished=float(fields[1])
    if not math.isfinite(finished) or finished<=0:raise RuntimeError('original task-exit time differs')
    record.update(terminal=True,original_exit_code=code,original_exit_token_matches=True,finished_epoch=finished)
    observed.append(record)
report=dict(state='ORIGINAL_TASK_EXITS_RECONCILED_FOR_RESOURCE_ACCOUNT_ONLY' if complete else 'UNKNOWN_ORIGINAL_TASK_EXIT_HOLD',
    node=node,uid=1004,gid=1008,observed=observed,complete=complete,captured_at_epoch=time.time(),
    log_or_scientific_output_read=False,queue_modified=False,scientific_acceptance=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>262144:raise RuntimeError('original task-exit batch exceeds256KiB')
print(encoded)
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def request(session,label,source,*args,node=None):
    command=original.access.transport.python_command(source,*args,environment=original.ENV)
    reply=session.node(node,command,timeout=60) if node else session.login(command,timeout=60)
    save(label,dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    limit=524288 if source==original.access.ACCOUNT_BOUND_SOURCE else 262144
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>limit:
        raise RuntimeError('seq19 continuation selected request incomplete; no later request or replay')
    return json.loads(reply.stdout)


def current_records():
    keys=('id','node','status','cpu_cores','remote_pids','process_group','started_at','launching_started_at','exit_status_path','exit_status_token')
    return [{key:row.get(key) for key in keys} for row in original.records.queue_tasks()
        if row.get('node') in original.ACCOUNT_NODES and row.get('status') in ('running','launching','running?')]


def actual_roots(row,facts):
    roots=set(row.get('remote_pids') or [])|({row['process_group']} if row.get('process_group') else set())
    processes=facts['processes'];known=set(roots)
    while True:
        expanded=known|{item['pid'] for item in processes if item['ppid'] in known
            or (row.get('process_group') and item['pgid']==row['process_group'])}
        if expanded==known:break
        known=expanded
    return sorted(known.intersection(item['pid'] for item in processes))


def classify_records(records,accounts):
    live=[];need_exit={node:[] for node in original.ACCOUNT_NODES}
    for row in records:
        facts=accounts[row['node']];pids=actual_roots(row,facts)
        if pids:
            started=row.get('started_at') or row.get('launching_started_at')
            if not isinstance(started,(int,float)) or started>facts['captured_at_epoch']:
                raise RuntimeError('actual live allocation began after its kernel account capture')
            live.append(dict(task_id=row['id'],node=row['node'],actual_live_pids=pids))
        else:
            if not row.get('exit_status_path') or not row.get('exit_status_token'):
                raise RuntimeError('absent-root or unknown launching task has no original exit/token binding')
            need_exit[row['node']].append(row)
    return live,need_exit


def validate_terminal_batch(node,items,result):
    if (result.get('state')!='ORIGINAL_TASK_EXITS_RECONCILED_FOR_RESOURCE_ACCOUNT_ONLY'
            or result.get('node')!=node or result.get('uid')!=1004 or result.get('gid')!=1008
            or result.get('complete') is not True or result.get('queue_modified') is not False
            or result.get('log_or_scientific_output_read') is not False
            or len(result.get('observed',[]))!=len(items)):
        raise RuntimeError('unknown original task exit; preserve capture and stop continuation')
    for item,observed in zip(items,result['observed']):
        fields=observed.get('original_exit','').strip().split('\t')
        if (observed.get('task_id')!=item['id'] or observed.get('node')!=node or observed.get('terminal') is not True
                or observed.get('original_exit_token_matches') is not True or len(fields)!=3
                or fields[2]!=item['exit_status_token'] or int(fields[0])!=observed.get('original_exit_code')):
            raise RuntimeError('original task-exit captured identity differs')
    return result['observed']


def installed_prerequisites():
    if Path.cwd().resolve()!=original.LOCAL.resolve():raise RuntimeError('canonical project cwd required')
    for label in ('prepared','submission_intent','receipt'):
        if Path(str(original.BASE)+'.'+label+'.json').exists():raise RuntimeError('seq19 preparation/submission already completed or attempted')
    original.require_unattempted();original.validate_local_target()
    disposition=original.load('prepare_disposition')
    if (disposition.get('state')!='HOLD_SEQ19_NO_LATER_REQUEST_OR_REPLAY'
            or disposition.get('error')!='current Scheduleurm allocation is not reconciled to actual own processes'):
        raise RuntimeError('this continuation requires the exact retained cached-account mismatch')
    install=original.load('installation')
    if install.get('returncode')!=0 or install.get('stderr'):raise RuntimeError('original source installation not confirmed')
    installed=json.loads(install['stdout'])
    if installed.get('state')!='SEQ19_NEW_TWO_MEMBERS_INSTALLED_ONLY' or installed.get('first_copy_bytes_compared') is not True:
        raise RuntimeError('original new source first installation differs')
    members=installed['members'];manifest=original.load('manifest')
    if [item['name'] for item in members]!=[original.WORKER,'configs/seq19.json']:
        raise RuntimeError('exact original installed two members required')
    return manifest,members


def run():
    manifest,members=installed_prerequisites();run_id=manifest['run_id']
    save('intent',dict(state='READ_ONLY_INSTALLED_SOURCE_CONTINUATION_CONSUMED_BEFORE_SESSION',
        original_dispatch=str(original.BASE.relative_to(original.LOCAL)),run_id=run_id,source_installation_replayed=False,
        original_exit_bytes_max=4096,scientific_execution=False,queue_modified=False))
    before=current_records();save('scheduler_before',before)
    accounts={};terminal=[];ready=[]
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with original.access.KeyObservationSession(keys) as session:
        account=request(session,'preaccount_target',original.ACCOUNT_SOURCE,original.ROOT,original.PREFIX,original.SNAPSHOT,'1')
        if account.get('existing') or account.get('coordinate_family_complete') is not True:
            raise RuntimeError('original seq19 installed coordinate family occupied/incomplete')
        for node in original.ACCOUNT_NODES:
            facts=request(session,'account_'+node,original.access.ACCOUNT_BOUND_SOURCE,node,'-1',node=node)
            original.access.passive_account_bound_summary(facts);accounts[node]=facts
        after=current_records();save('scheduler_after_account',after)
        live,needed=classify_records(after,accounts)
        save('account_classification',dict(actual_live=live,original_exit_needed={node:[row['id'] for row in rows] for node,rows in needed.items()}))
        for node,items in needed.items():
            if not items:continue
            selected=[{key:item[key] for key in ('id','exit_status_path','exit_status_token')} for item in items]
            facts=request(session,'original_exits_'+node,STATUS_SOURCE,node,json.dumps(selected),node=node)
            terminal.extend(validate_terminal_batch(node,items,facts))
        current=current_records();save('scheduler_after_exits',current)
        confirmed={row['task_id'] for row in terminal};known={row['id']:row for row in after}
        for row in current:
            earlier=known.get(row['id'])
            if earlier is None or any(row.get(key)!=earlier.get(key) for key in ('node','remote_pids','process_group','exit_status_token')):
                raise RuntimeError('new allocation identity appeared after complete account capture')
            if row['id'] not in confirmed and not actual_roots(row,accounts[row['node']]):
                raise RuntimeError('cached allocation is neither observed live nor proven original terminal')
        save('original_terminal_account_resolution',dict(state='ACTUAL_LIVE_AND_ORIGINAL_TERMINAL_TASKS_RECONCILED_ONLY',
            original_terminal=terminal,actual_live=live,queue_modified=False,scientific_acceptance=False))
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
        scientific_acceptance=False,complete_account_nodes=list(original.ACCOUNT_NODES),account_reconciled=True,
        worker_reobserves_resources=True,installed_readonly_continuation=str(BASE.relative_to(original.LOCAL)),
        cached_original_terminal_tasks=len(terminal),actual_live_account_tasks=len(live))
    original.save('prepared',prepared)  # First and only creation; never overwrite r3 evidence.
    report=dict(state='SEQ19_INSTALLED_READONLY_CONTINUATION_PREPARED_NOT_SUBMITTED',run_id=run_id,allowed_nodes=ready,
        original_terminal_tasks=len(terminal),actual_live_account_tasks=len(live),source_installation_replayed=False,queue_modified=False,
        scientific_acceptance=False,next='Original still-unconsumed --scheduleurm-seq19 submit once')
    save('disposition',report);return report


if __name__=='__main__':
    code=2
    try:
        if sys.argv[1:]!=['--execute']:raise RuntimeError('explicit execute required')
        report=run();code=0
    except Exception as exc:
        report=dict(state='HOLD_SEQ19_INSTALLED_CONTINUATION_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc));save('failure_disposition',report)
    finally:
        for name in original.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(report,sort_keys=True));sys.exit(code)
