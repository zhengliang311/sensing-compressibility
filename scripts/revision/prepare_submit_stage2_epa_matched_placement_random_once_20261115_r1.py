"""First four original random scoring groups; reuse the installed EPA worker."""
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
import prepare_submit_stage2_epa_matched_placement_pilots_once_20261115_r1 as pilot

LOCAL,worker,protocol,access,records=pilot.LOCAL,pilot.worker,pilot.protocol,pilot.access,pilot.records
NAME='stage2_epa_matched_placement_random_first_wave_20261115_r1'
BASE=LOCAL/('logs/'+NAME)
CONFIG='configs/'+NAME+'.json'
REVIEW='logs/'+NAME+'_independent_review.json'
VERIFICATION='logs/stage2_epa_matched_placement_pilot_verification_20261115_r1.accepted.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
GROUPS=('random_00_10','random_11_21')
CASE_TASKS={'L1__full_training':'t30957','L2__full_training':'t30958'}
COUNTS={'L1__full_training':30,'L2__full_training':20}
ENV=pilot.ENV


def definition():
    return dict(schema=NAME,worker=worker.NAME,verification=VERIFICATION,case_tasks=CASE_TASKS,
        computed_counts=COUNTS,cases=list(worker.CASES),released_groups=list(GROUPS),
        total_new_opportunities=4,max_active_random_per_node=1,max_active_random_total=4,
        remaining_groups=list(worker.SHARDS[3:]),source_installation='REUSE_ORIGINAL_PILOT_INSTALLATION_NO_INSTALLER',
        cpu_cores=1,ram_mib=4096,timeout_seconds=3600,virtual_limit_bytes=worker.MEMORY_BYTES,
        allowed_nodes=list(worker.NODES),max_auto_retry=0,result_sync=False,
        all_calls='ONE_CASE_GROUP_NODE_PER_CALL_WITH_FRESH_ADMISSION',
        local_pending_resource_policy='sum_reserved_CPU_and_RAM_of_all_nonterminal_tasks_on_chosen_node_before_new_1CPU_4GiB',
        pilot_elapsed_seconds={'L1__full_training':151.7,'L2__full_training':308.7},
        projected_seconds_for_max110_new_coordinates={'L1__full_training':556.2333333333333,'L2__full_training':1697.85},
        timing_interpretation='planning_linear_extrapolation_not_measured_random_runtime_or_completion_guarantee',
        numerical_or_scientific_parameters_changed=False,future_read=False,scientific_acceptance=False)


def save(case,group,label,value):
    with Path(f'{BASE}.{case}.{group}.{label}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def read(path):return pilot.read(path)


def require_acceptance():
    review=read(REVIEW)
    if (review.get('independent')!='PASS_FIRST_FOUR_RANDOM_GROUPS_ONLY'
        or review.get('reviewed_controller')!=CONTROLLER or review.get('reviewed_config')!=CONFIG
        or read(CONFIG)!=definition()):
        raise RuntimeError('first four random groups require the exact independent review')
    accepted=read(VERIFICATION)
    expected=dict(state='EPA_MATCHED_PLACEMENT_BOTH_PILOTS_ACCEPTED_FOR_RANDOM_SCORING_ONLY',
        case_tasks=CASE_TASKS,computed_counts=COUNTS,first_copy_bytes_verified=True,
        common_raw_mask_verified=True,alias_owners_verified=True,future_read=False)
    if any(type(accepted.get(k)) is not type(v) or accepted[k]!=v for k,v in expected.items()):
        raise RuntimeError('both original pilots must pass on-server verification before random scoring')
    for case,task in CASE_TASKS.items():
        stem=str(pilot.BASE.relative_to(LOCAL))+'.'+case
        receipt=read(stem+'.receipt.json');item=pilot.descriptor(case,receipt.get('node'))
        if receipt!=dict(item,state='DETERMINISTIC_SCORING_PILOT_SUBMITTED_NOT_ACCEPTED',task_id=task,
                         result_sync=False,scientific_acceptance=False):
            raise RuntimeError('original pilot receipt differs from accepted case/task')
        copied=read(stem+'.first_copy.json');capture=read(stem+'.readback_result.json')
        if capture.get('returncode')!=0 or capture.get('stderr')!='':
            raise RuntimeError('original pilot terminal capture incomplete')
        observed=json.loads(capture['stdout'])
        if (observed.get('task_id'),observed.get('node'),observed.get('original_exit_code'),
            observed.get('original_exit_token_matches'))!=(task,item['node'],0,True):
            raise RuntimeError('original pilot exit/token differs')
        if (observed.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY'
            or observed.get('remote_path')!=item['output']+'/complete.json'):
            raise RuntimeError('original pilot result path differs')
        expected_copy=f'logs/{worker.NAME}_pilot_originals/{case}/deterministic/complete.json'
        if (copied.get('state')!='PILOT_SMALL_ORIGINAL_FIRST_COPIED_NOT_DAILY_STATISTICS_ACCEPTANCE'
            or copied.get('original')!=expected_copy or copied.get('task_id')!=task or copied.get('first_copy_bytes_compared') is not True
            or copied.get('original_exit_code')!=0 or copied.get('original_exit_token_matches') is not True
            or copied.get('summary_status_counts',{}).get('computed')!=COUNTS[case]):
            raise RuntimeError('original pilot first-copy identity/count differs')
    _,inventory=pilot.bundle()
    if read(str(pilot.BASE.relative_to(LOCAL))+'.prepared.json')!=pilot.prepared(inventory):
        raise RuntimeError('original installed source pair no longer agrees; no reinstallation')
    return inventory


def descriptor(case,group,node):
    if case not in worker.CASES or group not in GROUPS or node not in worker.NODES:
        raise ValueError('only one of the first four fixed case/groups and an approved node is released')
    if group not in worker.SHARDS:raise RuntimeError('original worker group definition differs')
    cmd=shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(worker.NAME+'.py')).as_posix(),'--case',case,'--shard',group,'--write'])
    return dict(case=case,shard=group,node=node,cmd=cmd,cwd=worker.ROOT.as_posix(),
        signature=f'sensing-compressibility/{worker.NAME}/{case}/{group}',
        output=(worker.OUTPUT/case/group).as_posix(),cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def pending_on_node(row,node):
    if row.get('status') in ('done','failed','cancelled'):return False
    if row.get('node')==node:return True
    allowed=row.get('allowed_nodes') or []
    return not row.get('node') and node in allowed


def queue_admission(item,rows):
    signature=item['signature'];node=item['node']
    if any(row.get('signature')==signature for row in rows):raise RuntimeError('original random signature already created')
    random_prefix=f'sensing-compressibility/{worker.NAME}/'
    active_random=[row for row in rows if row.get('status') not in ('done','failed','cancelled')
        and str(row.get('signature','')).startswith(random_prefix) and '/random_' in str(row.get('signature',''))]
    if len(active_random)>=4 or any(pending_on_node(row,node) for row in active_random):
        raise RuntimeError('first-wave aggregate four or one-random-per-node limit reached')
    same=[row for row in rows if pending_on_node(row,node)]
    cpu=ram=0
    for row in same:
        cores,memory=row.get('cpu_cores'),row.get('ram_mb')
        if type(cores) not in (int,float) or cores<0 or type(memory) not in (int,float) or memory<0:
            raise RuntimeError('current same-node task has unobserved resource reservation')
        cpu+=cores;ram+=memory
    return dict(node=node,active_random_total=len(active_random),same_node_task_ids=[r.get('id') for r in same],
        pending_reserved_cpu=cpu,pending_reserved_ram_mib=ram,maximum_active_random_total=4,maximum_active_random_per_node=1)


def require_unattempted(item):
    case,group=item['case'],item['shard']
    if Path(f'{BASE}.{case}.{group}.submission_intent.json').exists():
        raise RuntimeError('this random opportunity already consumed; no replay')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        needle=json.dumps(item['signature'])
        with archive.open(encoding='utf-8') as stream:
            if any(needle in line for line in stream):raise RuntimeError('original random signature archived; no replay')
    return queue_admission(item,records.queue_tasks())


def retain(case,group,label,result,gateway):
    save(case,group,label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later request or CLI')
    return json.loads(result.stdout)


def submit(case,group,node):
    inventory=require_acceptance();item=descriptor(case,group,node)
    queue_before=require_unattempted(item)
    inputs=dict(worker.source_inputs(case),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save(case,group,'submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_RANDOM_GROUP_ADMISSION',queue_before=queue_before))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(pilot.NODE,node,worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),case,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain(case,group,'visibility',session.node(node,command,timeout=45),session.selected_gateway)
    queue_after=queue_admission(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
        ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
        or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
        or len(facts.get('inputs',[]))!=len(inputs)
        or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
        or not 0<=time.monotonic()-start<=120):
        raise RuntimeError('fresh original source/input/runtime/resource admission incomplete')
    if (facts['mem_available_kib']<(queue_after['pending_reserved_ram_mib']+4096)*1024
        or facts['affinity_cpu_count']<queue_after['pending_reserved_cpu']+1):
        raise RuntimeError('fresh measured resources do not cover current same-node reservations plus this group')
    save(case,group,'fresh_admission',dict(item,queue_before=queue_before,queue_after=queue_after,
        mem_available_kib=facts['mem_available_kib'],affinity_cpu_count=facts['affinity_cpu_count'],
        load1m=facts['load1m'],input_count=len(inputs),source_reinstalled=False))
    argv=[records.CLI,'submit','--description',f'EPA fixed-2022 saved-fit random placement scoring {case} {group}',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training',
        '--cpu-training-justification','CPU-only fixed validation scoring using accepted saved fits and frozen placement IDs; no training or checkpoint.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        answer=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case,group,'submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole random CLI uncertain; no replay') from error
    save(case,group,'submission_result',dict(returncode=answer.returncode,stdout=answer.stdout,stderr=answer.stderr))
    tasks=re.findall(r'submitted (t\d+)',answer.stdout,re.I)
    if answer.returncode or answer.stderr or len(tasks)!=1:raise RuntimeError('sole random CLI unconfirmed; no replay')
    row=records.exact_queue_records(tasks)[tasks[0]]
    if any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('new original random task differs; no replay')
    receipt=dict(item,state='ORIGINAL_RANDOM_GROUP_SUBMITTED_NOT_ACCEPTED',task_id=tasks[0],
        result_sync=False,source_reinstalled=False,scientific_acceptance=False)
    save(case,group,'receipt',receipt);return receipt


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=worker.CASES,required=True)
    parser.add_argument('--group',choices=GROUPS,required=True)
    parser.add_argument('--node',choices=worker.NODES,required=True)
    parser.add_argument('--submit',action='store_true');args=parser.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        report=submit(args.case,args.group,args.node) if args.submit else dict(state='FIRST_FOUR_RANDOM_GROUPS_PREPARED_NOT_SUBMITTED',
            descriptor=descriptor(args.case,args.group,args.node),verification=VERIFICATION)
        code=0
    except Exception as error:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(error).__name__,error=str(error));code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
