"""Release remaining original blocks only after actual first/direct-owner acceptance."""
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
import prepare_submit_stage2_eea_webtris_matched_placement_random_first_once_20261117_r1 as first
import stage2_eea_webtris_matched_placement_random_remaining_20261117_r1 as worker

LOCAL,access,records,protocol=first.LOCAL,first.access,first.records,first.protocol
ENV,NODE=first.ENV,first.NODE
NAME=worker.NAME
BASE=LOCAL/'logs/stage2_eea_webtris_matched_placement_random_remaining_20261117_r1.dispatch'
PATHS=('scripts/revision/'+NAME+'.py','configs/'+NAME+'.json')
CONTROLLER='scripts/revision/'+Path(__file__).name
REVIEW='logs/stage2_eea_webtris_matched_placement_random_remaining_20261117_r1_independent_review.json'
FIRST_ACCEPTED='logs/stage2_eea_webtris_matched_placement_random_first_20261117_r1.accepted.json'
FIRST_PASS='PASS_RANDOM_FIRST_BLOCKS_PERSISTED_DAILY_ONLY'
REMAINING_PASS='PASS_REMAINING_BLOCK_PERSISTED_DAILY_ONLY'
RAM_MIB,TIMEOUT=4096,3600
SUBMITTED='ORIGINAL_RANDOM_REMAINING_BLOCK_SUBMITTED_NOT_ACCEPTED'

PLAN=r'''
import importlib.util,json,os,pathlib,socket,sys,types
import numpy as np
case,node,module_path=sys.argv[1:4]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise ValueError('plan node identity differs')
spec=importlib.util.spec_from_file_location('remaining_original_order_plan',module_path)
w=importlib.util.module_from_spec(spec);sys.modules[spec.name]=w;spec.loader.exec_module(w)
root=w.ROOT/'data'/w.base.PLACEMENT_NAME/case
complete=w.base.read_json(root/'complete.json',32768);record=w.base.read_json(root/'placement_orders.json',512*1024)
# Accepted placement publication already carries its exact physical axis and fixed partition.
binding=types.SimpleNamespace(physical_ids=np.asarray(record['physical_node_ids']),
    complete_ranking=np.asarray(record['candidate_rows']+record['fixed_sentinel_rows'],dtype=np.int64),
    sentinel_rows=np.asarray(record['fixed_sentinel_rows'],dtype=np.int64))
orders=w.base.bind_orders(case,complete,record,binding)
plan=w.dependency_plan(case,orders)
print(json.dumps(dict(state='ORIGINAL_PLACEMENT_METADATA_DEPENDENCIES_ONLY',case=case,node=node,uid=1004,gid=1008,
    placement_task=complete['scheduler_task_id'],plan=plan,arrays_read=False,predictions_read=False,
    validation_or_future_read=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,allow_nan=False);f.write('\n')


def read(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def require_reviews():
    review=read(REVIEW)
    if (review.get('independent')!='PASS_REMAINING_DIRECT_OWNER_RELEASE_ONLY'
            or review.get('reviewed_members')!=[*PATHS,first.FREEZE,CONTROLLER]
            or read(PATHS[1])!=worker.definition()
            or worker.SHARDS!=tuple(worker.ALL_SHARDS)[1:]):
        raise RuntimeError('new remaining-block source/config/controller review required')
    freeze=read(first.FREEZE)
    if freeze.get('future_read') is not False or freeze.get('daily_inference') is not False:
        raise RuntimeError('original validation-only scoring definition differs')
    for case,s in worker.CASES.items():
        if any(freeze['cases'][case].get(k)!=s[k] for k in ('placement_task','fit_task','primary_task','budgets')):
            raise RuntimeError('original fixed scientific case differs')


def checked_bundle():
    require_reviews();values=[]
    for path in PATHS:
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'):ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('source pair exceeds original installer bound')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,r,gateway):
    save(label,dict(selected_gateway=gateway,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    if r.returncode or r.stderr or len(r.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later request or replay')
    return json.loads(r.stdout)


def prepared(inventory):return first.prepared(inventory)


def prepare():
    wire,inventory=checked_bundle()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_REMAINING_SOURCE_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(cmd,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        result=access.transport.Result(access.transport.channel_text(stdout.read(65537),'remaining installation stdout'),
            access.transport.channel_text(stderr.read(65537),'remaining installation stderr'),stdout.channel.recv_exit_status())
        value=retain('installation_result',result,session.selected_gateway)
    if value!=prepared(inventory):raise RuntimeError('exclusive new source installation differs')
    save('prepared',value);return value


def accepted_publication(case,shard):
    if shard=='deterministic':path=first.ACCEPTED;expected='PASS_DETERMINISTIC_PILOTS_PERSISTED_DAILY_ONLY'
    elif shard=='random00_10':path=FIRST_ACCEPTED;expected=FIRST_PASS
    elif shard in worker.SHARDS:path=str(BASE.relative_to(LOCAL))+'.'+case+'.'+shard+'.accepted.json';expected=REMAINING_PASS
    else:raise ValueError('original accepted owner required')
    accepted=read(path)
    if accepted.get('main')!='PASS' or accepted.get('independent')!=expected:
        raise RuntimeError('independent persisted-daily acceptance required: '+shard)
    rows=accepted['cases'] if shard=='deterministic' else accepted['cases'].values()
    matches=[r for r in rows if r.get('case')==case and r.get('shard',shard)==shard]
    if len(matches)!=1:raise RuntimeError('case-specific actual acceptance missing: '+shard)
    row=matches[0]
    if row.get('original_exit_code')!=0 or row.get('original_exit_token_matches') is not True:
        raise RuntimeError('original accepted exit identity missing')
    # This small publication supplies owner facts for a new consumer; no copy recheck or old array read.
    value=read(row['original'])
    schema,state=(worker.base.NAME,worker.base.STATE) if shard=='deterministic' else (
        (worker.first.NAME,worker.first.STATE) if shard=='random00_10' else (worker.NAME,worker.STATE))
    wanted=dict(case=case,shard=shard,scheduler_task_id=row['task_id'],node=row['node'],schema=schema,state=state,
        output=worker.output_for(case,shard).as_posix(),future_read=False,primary_prediction_recomputed=False)
    if any(value.get(k)!=v for k,v in wanted.items()):raise RuntimeError('accepted original publication identity differs')
    if shard=='random00_10' and value['scheduler_task_id']!={'eea_l0':'t30983','webtris_l0':'t30984'}[case]:
        raise RuntimeError('sole original first-block task differs')
    return dict(case=case,shard=shard,task_id=value['scheduler_task_id'],node=value['node'],output=value['output'],
        schema=value['schema'],state=value['state'],daily_columns=value['daily_columns'],ledger_rows=value['ledger_rows'])


def plan(case,node):
    _,inventory=checked_bundle();accepted_publication(case,'random00_10')
    if node not in worker.NODES:raise ValueError('approved metadata node required')
    if read(str(BASE.relative_to(LOCAL))+'.prepared.json')!=prepared(inventory):raise RuntimeError('new installation missing')
    save(case+'.plan_intent',dict(case=case,node=node,scope='original placement order metadata only'))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(PLAN,case,node,(worker.SNAPSHOT/(NAME+'.py')).as_posix(),environment=ENV)
        value=retain(case+'.plan_result',s.node(node,cmd,timeout=45),s.selected_gateway)
    if ((value.get('state'),value.get('case'),value.get('node'),value.get('uid'),value.get('gid'))!=
            ('ORIGINAL_PLACEMENT_METADATA_DEPENDENCIES_ONLY',case,node,1004,1008)
            or value.get('placement_task')!=worker.CASES[case]['placement_task']
            or any(value.get(k) is not False for k in ('arrays_read','predictions_read','validation_or_future_read'))):
        raise RuntimeError('original placement plan incomplete')
    check_plan(case,value['plan']);save(case+'.plan',value);return value


def check_plan(case,p):
    if (p.get('case')!=case or p.get('original_random_orders')!=99 or p.get('first_range')!=[0,11]
            or p.get('method')!='original_sorted_selected_sets_only' or p.get('validation_or_future_read') is not False
            or [r.get('shard') for r in p.get('remaining_ranges',[])]!=list(worker.SHARDS)):
        raise RuntimeError('fixed remaining family plan differs')
    for row in p['remaining_ranges']:
        shard=row['shard'];n=11*len(worker.CASES[case]['budgets'])
        counts=[row[k] for k in ('new_owner_coordinates','local_alias_coordinates','external_alias_coordinates')]
        if row['random_range']!=list(worker.ALL_SHARDS[shard]) or row['ledger_rows']!=n or any(type(x) is not int or x<0 for x in counts) or sum(counts)!=n:
            raise RuntimeError('original block coverage differs')
        for owner,keys in row['external_owner_keys'].items():
            if owner not in worker.OWNER_ORDER or worker.OWNER_ORDER.index(owner)>=worker.OWNER_ORDER.index(shard) or not keys or len(keys)!=len(set(keys)):
                raise RuntimeError('direct external owner plan differs')


def owner_facts(case,shard):
    accepted_publication(case,'random00_10')
    p=read(str(BASE.relative_to(LOCAL))+'.'+case+'.plan.json')['plan'];check_plan(case,p)
    group=next(r for r in p['remaining_ranges'] if r['shard']==shard)
    facts=[accepted_publication(case,owner) for owner in worker.OWNER_ORDER if owner in group['external_owner_keys']]
    worker.receipt_map(case,shard,facts)
    return facts


def descriptor(case,shard,node,facts):
    if case not in worker.CASES or shard not in worker.SHARDS or node not in worker.NODES:raise ValueError('fixed case/shard/node required')
    worker.receipt_map(case,shard,facts)
    cmd=shlex.join(['timeout',str(TIMEOUT)+'s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),'-B',
        (worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--case',case,'--shard',shard,
        '--owner-receipts-json',json.dumps(facts,separators=(',',':')),'--write'])
    return dict(case=case,shard=shard,node=node,cmd=cmd,cwd=worker.ROOT.as_posix(),
        signature='sensing-compressibility/'+NAME+'/'+case+'/'+shard,output=worker.output_for(case,shard).as_posix(),
        owner_publication_facts=facts,cpu_cores=1,ram_mb=RAM_MIB,allowed_nodes=[node],max_auto_retry=0)


def label(case,shard):return case+'.'+shard


def require_unattempted(case,shard,item):
    if Path(str(BASE)+'.'+label(case,shard)+'.submission_intent.json').exists():raise RuntimeError('original remaining block already consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as f:
            if any(json.dumps(item['signature']) in line for line in f):raise RuntimeError('original remaining block archived')
    return first.pending_reservations(item,records.queue_tasks())


def submit(case,shard,node):
    _,inventory=checked_bundle();facts=owner_facts(case,shard);item=descriptor(case,shard,node,facts);key=label(case,shard)
    before=require_unattempted(case,shard,item)
    if read(str(BASE.relative_to(LOCAL))+'.prepared.json')!=prepared(inventory):raise RuntimeError('new exclusive installation missing')
    inputs=dict(worker.source_inputs(case,shard,facts),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save(key+'.submission_intent',dict(item,state='CONSUMED_BEFORE_SOLE_REMAINING_BLOCK_ADMISSION',queue_before=before))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            case,json.dumps(inventory),json.dumps(inputs),str(RAM_MIB),environment=ENV)
        observed=retain(key+'.visibility',s.node(node,cmd,timeout=45),s.selected_gateway)
    after=first.pending_reservations(item,records.queue_tasks())
    if ((observed.get('state'),observed.get('node'),observed.get('case'),observed.get('uid'),observed.get('gid'))!=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
            or observed.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or observed.get('source_bindings')!=worker.expected_source_bindings() or observed.get('resource_ready') is not True
            or any(observed.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or len(observed.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in observed['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
            or not 0<=time.monotonic()-start<=120):raise RuntimeError('fresh block input/runtime/resource admission incomplete')
    if (observed['mem_available_kib']<(after['pending_reserved_ram_mib']+RAM_MIB)*1024
            or observed['affinity_cpu_count']<after['pending_reserved_cpu']+1):raise RuntimeError('measured resources minus current reservations insufficient')
    save(key+'.fresh_admission',dict(item,mem_available_kib=observed['mem_available_kib'],affinity_cpu_count=observed['affinity_cpu_count'],
        load1m=observed['load1m'],input_count=len(inputs),captured_epoch=observed['captured_epoch'],queue_before=before,queue_after=after))
    argv=[records.CLI,'submit','--description','EEA/WebTRIS original random placement '+case+' '+shard,
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb',str(RAM_MIB),'--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification','CPU-only original random placement scores; accepted fit and direct owner reuse; no future data.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS:env.pop(name,None)
    try:r=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as ex:
        save(key+'.submission_result',dict(uncertain=True,stdout=repr(ex.stdout),stderr=repr(ex.stderr)))
        raise RuntimeError('sole remaining CLI uncertain; no replay') from ex
    save(key+'.submission_result',dict(returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
    ids=re.findall(r'submitted (t\d+)',r.stdout,re.I)
    if r.returncode or r.stderr or len(r.stdout.encode())>65536 or len(ids)!=1:raise RuntimeError('sole remaining CLI unconfirmed')
    first.check_row(records.exact_queue_records(ids)[ids[0]],item)
    receipt=dict(item,state=SUBMITTED,task_id=ids[0],result_sync=False,scientific_acceptance=False)
    save(key+'.receipt',receipt);return receipt


def collect(case,shard):
    checked_bundle();key=label(case,shard);dest=LOCAL/'logs'/(NAME+'_originals')/case/shard
    if Path(str(BASE)+'.'+key+'.readback_intent.json').exists() or dest.exists():raise RuntimeError('original block collection consumed')
    receipt=read(str(BASE.relative_to(LOCAL))+'.'+key+'.receipt.json');task=receipt['task_id']
    item=descriptor(case,shard,receipt['node'],receipt['owner_publication_facts'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):raise RuntimeError('original block receipt differs')
    row=records.exact_queue_records([task])[task];first.check_row(row,item)
    if not (row.get('status') in ('done','failed') or (row.get('status')=='running' and row.get('terminal_transition_deferred') is True
            and type(row.get('exit_code')) is int and (row.get('backend_finished_at') or 0)>0)):
        return dict(state='NOT_TERMINAL_NO_SESSION',task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_') or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('original block terminal identity differs')
    wanted=dict(schema=NAME,state=worker.STATE,case=case,shard=shard,scheduler_task_id=task,node=item['node'],uid=1004,gid=1008,
        random_range=list(worker.ALL_SHARDS[shard]),owner_publication_facts=item['owner_publication_facts'],random_scoring_performed=True,
        future_read=False,retraining=False,primary_prediction_recomputed=False,inference_or_count_selection=False,scientific_acceptance=False)
    save(key+'.readback_intent',dict(task_id=task,expected=wanted,exit_status_path=row['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        report=retain(key+'.readback_result',s.node(item['node'],cmd,timeout=35),s.selected_gateway)
    if (report.get('task_id'),report.get('node'),report.get('original_exit_code'),report.get('original_exit_token_matches'))!=(task,item['node'],row['exit_code'],True):
        raise RuntimeError('original block exit differs')
    if row['exit_code']:
        if report.get('state')!='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY':raise RuntimeError('failure disposition differs')
        save(key+'.failure',report);raise RuntimeError('original block failed; small original log retained')
    if report.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or report.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original block publication path differs')
    body=base64.b64decode(report['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=report.get('bytes'):raise RuntimeError('original small summary length differs')
    value=json.loads(body)
    if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):raise RuntimeError('original small block identity differs')
    dest.mkdir(parents=True,exist_ok=False);path=dest/'complete.json'
    with path.open('xb') as f:f.write(body)
    if path.read_bytes()!=body:raise RuntimeError('original first copy differs')
    result=dict(state='REMAINING_ORIGINAL_COPIED_PENDING_SERVER_VERIFICATION',task_id=task,case=case,shard=shard,node=item['node'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True,
        original_exit_code=0,original_exit_token_matches=True,scientific_acceptance=False)
    save(key+'.first_copy',result);return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=['prepare','plan','submit','collect'])
    p.add_argument('--case',choices=worker.CASES);p.add_argument('--shard',choices=worker.SHARDS);p.add_argument('--node',choices=worker.NODES)
    args=p.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        if args.phase=='prepare' and not any((args.case,args.shard,args.node)):out=prepare()
        elif args.phase=='plan' and args.case and args.node and not args.shard:out=plan(args.case,args.node)
        elif args.phase=='submit' and args.case and args.shard and args.node:out=submit(args.case,args.shard,args.node)
        elif args.phase=='collect' and args.case and args.shard and not args.node:out=collect(args.case,args.shard)
        else:raise ValueError('phase-specific fixed case/shard/node required')
        code=0
    except Exception as ex:out=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(ex).__name__,error=str(ex));code=2
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    print(json.dumps(out,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
