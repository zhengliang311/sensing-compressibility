"""Eleven pending original random groups, one case-ordered admission per call."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_matched_placement_random_second_wave_once_20261115_r1 as second

first=second.first
LOCAL,worker,pilot,protocol,access,records=second.LOCAL,second.worker,second.pilot,second.protocol,second.access,second.records
NAME='stage2_epa_matched_placement_random_remaining_20261115_r1'
BASE=LOCAL/('logs/'+NAME)
CONFIG='configs/'+NAME+'.json'
REVIEW='logs/'+NAME+'_independent_review.json'
VERIFICATION='logs/stage2_epa_matched_placement_random_second_wave_verification_20261115_r1.accepted.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
PENDING={'L1__full_training':tuple(worker.SHARDS[4:]),'L2__full_training':tuple(worker.SHARDS[5:])}
SECOND_TASKS={'L1__full_training/random_22_32':'t30964',
    'L2__full_training/random_22_32':'t30963','L2__full_training/random_33_43':'t30965'}
ACCEPTED_TASKS=dict(second.PREVIOUS_TASKS,**SECOND_TASKS)
ENV=first.ENV


def definition():
    return dict(schema=NAME,worker=worker.NAME,verification=VERIFICATION,
        pending_case_groups={case:list(groups) for case,groups in PENDING.items()},total_new_opportunities=11,
        accepted_predecessors=ACCEPTED_TASKS,max_active_random_per_node=1,max_active_random_total=4,
        cpu_cores=1,ram_mib=4096,timeout_seconds=3600,virtual_limit_bytes=worker.MEMORY_BYTES,
        allowed_nodes=list(worker.NODES),max_auto_retry=0,result_sync=False,source_reinstalled=False,
        predecessor_rule='case_local_earlier_groups_accepted_or_original_receipt_and_current_archive_task_confirmed_without_known_failure',
        confirmation_is_scientific_acceptance=False,monitoring_or_automatic_dispatch=False,
        one_call='one_explicit_case_group_node; no loops and no changes to old entries',
        resource_rule='unchanged_first_queue_admission_plus_fresh_same_node_CPU_RAM_reservations',
        source_and_old_acceptance='unchanged_second_require_acceptance',
        scientific_parameters_changed=False,future_read=False,scientific_acceptance=False)


def read(path):return first.read(path)


def save(case,group,label,value):
    with Path(f'{BASE}.{case}.{group}.{label}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def descriptor(case,group,node):
    if case not in PENDING or group not in PENDING[case]:
        raise ValueError('only one of the eleven still-pending original case/groups is released')
    item=first.descriptor(case,first.GROUPS[0],node)
    command=shlex.split(item['cmd']);command[command.index('--shard')+1]=group
    item.update(shard=group,cmd=shlex.join(command),
        signature=f'sensing-compressibility/{worker.NAME}/{case}/{group}',output=(worker.OUTPUT/case/group).as_posix())
    return item


def require_acceptance():
    review=read(REVIEW)
    if (review.get('independent')!='PASS_ELEVEN_PENDING_GROUPS_CASE_ORDERED_ONLY'
        or review.get('reviewed_controller')!=CONTROLLER or review.get('reviewed_config')!=CONFIG
        or read(CONFIG)!=definition()):
        raise RuntimeError('eleven pending groups require their exact independent review')
    accepted=read(VERIFICATION)
    expected=dict(state='EPA_MATCHED_PLACEMENT_RANDOM_SECOND_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',
        task_ids=['t30963','t30964','t30965'],first_copy_bytes_verified=True,common_raw_mask_verified=True,
        alias_owners_verified=True,future_read=False)
    if any(type(accepted.get(k)) is not type(v) or accepted[k]!=v for k,v in expected.items()):
        raise RuntimeError('three actual second-wave originals and owner closure must be accepted first')
    terminal=accepted.get('original_terminal')
    if not isinstance(terminal,dict) or set(terminal)!=set(expected['task_ids']):
        raise RuntimeError('second-wave original terminal provenance absent')
    for key,task in SECOND_TASKS.items():
        case,group=key.split('/')
        receipt=read(str(second.BASE.relative_to(LOCAL))+f'.{case}.{group}.receipt.json')
        item=second.descriptor(case,group,receipt.get('node'))
        if receipt!=dict(item,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=task,
            result_sync=False,source_reinstalled=False,scientific_acceptance=False):
            raise RuntimeError('original second-wave task receipt differs')
    return second.require_acceptance()


def require_case_order(item):
    case,group=item['case'],item['shard'];earlier=worker.SHARDS[1:worker.SHARDS.index(group)]
    ledger=[]
    for previous in earlier:
        key=case+'/'+previous
        if key in ACCEPTED_TASKS:
            ledger.append(dict(case_group=key,task_id=ACCEPTED_TASKS[key],state='ACCEPTED_PREDECESSOR_REFERENCE'))
            continue
        path=str(BASE.relative_to(LOCAL))+f'.{case}.{previous}.receipt.json'
        if not (LOCAL/path).exists():
            raise RuntimeError('earlier case-local group has no confirmed original receipt: '+key)
        receipt=read(path);task=receipt.get('task_id','')
        if not re.fullmatch(r't\d+',task):raise RuntimeError('earlier group task identity is absent')
        original=descriptor(case,previous,receipt.get('node'))
        if receipt!=dict(original,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=task,
            result_sync=False,source_reinstalled=False,scientific_acceptance=False):
            raise RuntimeError('earlier group receipt differs')
        row=records.exact_queue_records([task])[task]
        if row.get('id')!=task or any(row.get(k)!=original[k] for k in (
            'cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
            raise RuntimeError('earlier original task current/archive binding differs')
        code=row.get('exit_code')
        if row.get('status') in ('failed','cancelled') or (code is not None and code!=0) or (row.get('status')=='done' and code!=0):
            raise RuntimeError('earlier group has a known failure or incomplete terminal status; hold dependent continuation')
        ledger.append(dict(case_group=key,task_id=task,state='ORIGINAL_TASK_CONFIRMED_NOT_SCIENTIFIC_ACCEPTANCE',
            scheduler_status=row.get('status'),exit_code=code))
    return ledger


def require_unattempted(item):
    case,group=item['case'],item['shard']
    for old_base in (BASE,first.BASE,second.BASE):
        if Path(f'{old_base}.{case}.{group}.submission_intent.json').exists():
            raise RuntimeError('this coordinate has a consumed current/earlier opportunity; no replay or submitter switch')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):raise RuntimeError('original random coordinate archived')
    return first.queue_admission(item,records.queue_tasks())


def retain(case,group,result,gateway):
    save(case,group,'visibility',dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected original request incomplete; no later remote or CLI')
    return json.loads(result.stdout)


def submit(case,group,node):
    inventory=require_acceptance();item=descriptor(case,group,node)
    predecessors=require_case_order(item);before=require_unattempted(item)
    inputs=dict(worker.source_inputs(case),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save(case,group,'submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_PENDING_RANDOM_GROUP_ADMISSION',
        predecessors=predecessors,queue_before=before))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(pilot.NODE,node,worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),case,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain(case,group,session.node(node,command,timeout=45),session.selected_gateway)
    after=first.queue_admission(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
        ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
        or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
        or len(facts.get('inputs',[]))!=len(inputs)
        or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
        or not 0<=time.monotonic()-start<=120):
        raise RuntimeError('fresh original source/input/runtime/resource admission incomplete')
    if (facts['mem_available_kib']<(after['pending_reserved_ram_mib']+4096)*1024
        or facts['affinity_cpu_count']<after['pending_reserved_cpu']+1):
        raise RuntimeError('current peer reservations plus this group exceed measured node resources')
    save(case,group,'fresh_admission',dict(item,predecessors=predecessors,queue_before=before,queue_after=after,
        mem_available_kib=facts['mem_available_kib'],affinity_cpu_count=facts['affinity_cpu_count'],
        load1m=facts['load1m'],input_count=len(inputs),source_reinstalled=False))
    argv=[records.CLI,'submit','--description',f'EPA fixed-2022 pending random placement scoring {case} {group}',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training',
        '--cpu-training-justification','CPU-only fixed validation scoring using accepted saved fits and original placement IDs; no training or checkpoint.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case,group,'submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole pending-group CLI uncertain; no replay') from error
    save(case,group,'submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    tasks=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(tasks)!=1:raise RuntimeError('sole pending-group CLI unconfirmed; no replay')
    row=records.exact_queue_records(tasks)[tasks[0]]
    if any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('new original pending-group task differs; no replay')
    receipt=dict(item,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=tasks[0],
        result_sync=False,source_reinstalled=False,scientific_acceptance=False)
    save(case,group,'receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=PENDING,required=True)
    parser.add_argument('--group',choices=tuple(worker.SHARDS[4:]),required=True)
    parser.add_argument('--node',choices=worker.NODES,required=True);parser.add_argument('--submit',action='store_true')
    args=parser.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        report=submit(args.case,args.group,args.node) if args.submit else dict(state='ELEVEN_PENDING_ORIGINAL_GROUPS_PREPARED_NOT_SUBMITTED',
            descriptor=descriptor(args.case,args.group,args.node),verification=VERIFICATION)
        code=0
    except Exception as error:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(error).__name__,error=str(error));code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
