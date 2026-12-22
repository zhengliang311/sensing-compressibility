"""Next four unchanged random groups after the first wave's server acceptance."""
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
import prepare_submit_stage2_epa_matched_placement_random_once_20261115_r1 as first

LOCAL,worker,pilot,protocol,access,records=first.LOCAL,first.worker,first.pilot,first.protocol,first.access,first.records
NAME='stage2_epa_matched_placement_random_second_wave_20261115_r1'
BASE=LOCAL/('logs/'+NAME)
CONFIG='configs/'+NAME+'.json'
REVIEW='logs/'+NAME+'_independent_review.json'
VERIFICATION='logs/stage2_epa_matched_placement_random_first_wave_verification_20261115_r1.accepted.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
GROUPS=('random_22_32','random_33_43')
PREVIOUS_TASKS={
    'L1__full_training/random_00_10':'t30960','L1__full_training/random_11_21':'t30962',
    'L2__full_training/random_00_10':'t30959','L2__full_training/random_11_21':'t30961'}
ENV=first.ENV


def definition():
    return dict(schema=NAME,worker=worker.NAME,verification=VERIFICATION,previous_tasks=PREVIOUS_TASKS,
        released_groups=list(GROUPS),cases=list(worker.CASES),total_new_opportunities=4,
        unreleased_groups=list(worker.SHARDS[5:]),max_active_random_per_node=1,max_active_random_total=4,
        cpu_cores=1,ram_mib=4096,timeout_seconds=3600,virtual_limit_bytes=worker.MEMORY_BYTES,
        allowed_nodes=list(worker.NODES),max_auto_retry=0,result_sync=False,
        original_installation_reused=True,first_wave_replayed=False,
        source_and_pilot_acceptance='unchanged_first_wave_require_acceptance',
        queue_resource_rule='unchanged_first_wave_queue_admission_plus_fresh_same_node_reserved_CPU_RAM',
        release_scope='next_four_only; remaining_ten_require_later_review_after_actual_outcomes',
        first_wave_runtime_not_used_as_peak_RSS='missing_L1_peak_remains_unobserved',
        scientific_parameters_changed=False,future_read=False,scientific_acceptance=False)


def read(path):return first.read(path)


def save(case,group,label,value):
    with Path(f'{BASE}.{case}.{group}.{label}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_acceptance():
    review=read(REVIEW)
    if (review.get('independent')!='PASS_NEXT_FOUR_RANDOM_GROUPS_ONLY' or review.get('reviewed_controller')!=CONTROLLER
        or review.get('reviewed_config')!=CONFIG or read(CONFIG)!=definition()):
        raise RuntimeError('next four groups require their exact independent review')
    accepted=read(VERIFICATION)
    required=dict(state='EPA_MATCHED_PLACEMENT_RANDOM_FIRST_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',
        task_ids=['t30959','t30960','t30961','t30962'],first_copy_bytes_verified=True,common_raw_mask_verified=True,
        alias_owners_verified=True,future_read=False)
    if any(type(accepted.get(k)) is not type(v) or accepted[k]!=v for k,v in required.items()):
        raise RuntimeError('actual first random wave and alias owners must be accepted before continuation')
    for key,task in PREVIOUS_TASKS.items():
        case,group=key.split('/')
        receipt=read(str(first.BASE.relative_to(LOCAL))+f'.{case}.{group}.receipt.json')
        item=first.descriptor(case,group,receipt.get('node'))
        if receipt!=dict(item,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=task,
            result_sync=False,source_reinstalled=False,scientific_acceptance=False):
            raise RuntimeError('original first-wave receipt/task differs')
    return first.require_acceptance()


def descriptor(case,group,node):
    if group not in GROUPS:raise ValueError('only groups22-32 and33-43 are newly released')
    item=first.descriptor(case,first.GROUPS[0],node)
    command=shlex.split(item['cmd']);command[command.index('--shard')+1]=group
    item.update(shard=group,cmd=shlex.join(command),
        signature=f'sensing-compressibility/{worker.NAME}/{case}/{group}',output=(worker.OUTPUT/case/group).as_posix())
    return item


def require_unattempted(item):
    case,group=item['case'],item['shard']
    if Path(f'{BASE}.{case}.{group}.submission_intent.json').exists():
        raise RuntimeError('new continuation opportunity consumed; never replay')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):raise RuntimeError('original continuation signature archived')
    return first.queue_admission(item,records.queue_tasks())


def retain(case,group,result,gateway):
    save(case,group,'visibility',dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected continuation request incomplete; no further remote or CLI')
    return json.loads(result.stdout)


def submit(case,group,node):
    inventory=require_acceptance();item=descriptor(case,group,node);before=require_unattempted(item)
    inputs=dict(worker.source_inputs(case),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save(case,group,'submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_NEW_GROUP_ADMISSION',queue_before=before))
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
        raise RuntimeError('same-node reservations plus this group exceed fresh measured resources')
    save(case,group,'fresh_admission',dict(item,queue_before=before,queue_after=after,
        mem_available_kib=facts['mem_available_kib'],affinity_cpu_count=facts['affinity_cpu_count'],
        load1m=facts['load1m'],input_count=len(inputs),source_reinstalled=False))
    argv=[records.CLI,'submit','--description',f'EPA fixed-2022 next random placement scoring {case} {group}',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training',
        '--cpu-training-justification','CPU-only fixed validation scoring using accepted saved fits and frozen placement IDs; no training or checkpoint.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case,group,'submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole continuation CLI uncertain; no replay') from error
    save(case,group,'submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    tasks=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(tasks)!=1:raise RuntimeError('sole continuation CLI unconfirmed; no replay')
    row=records.exact_queue_records(tasks)[tasks[0]]
    if any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('new original continuation task differs; no replay')
    receipt=dict(item,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=tasks[0],
        result_sync=False,source_reinstalled=False,scientific_acceptance=False)
    save(case,group,'receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=worker.CASES,required=True);parser.add_argument('--group',choices=GROUPS,required=True)
    parser.add_argument('--node',choices=worker.NODES,required=True);parser.add_argument('--submit',action='store_true')
    args=parser.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        report=submit(args.case,args.group,args.node) if args.submit else dict(state='NEXT_FOUR_RANDOM_GROUPS_PREPARED_NOT_SUBMITTED',
            descriptor=descriptor(args.case,args.group,args.node),verification=VERIFICATION)
        code=0
    except Exception as error:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(error).__name__,error=str(error));code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
