"""One original remaining EEA budget per call; installed numerical source reused."""
import argparse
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
import prepare_submit_stage2_eea_tikhonov_pilot_once_20261125_r1 as original
import stage2_eea_remaining_availability_20261125_r1 as availability

LOCAL,worker,access,records=original.LOCAL,original.worker,original.access,original.records
NAME='stage2_eea_remaining_calibration_20261125_r1'
REVIEW='logs/'+NAME+'_independent_review.json'
AUTHORITY='logs/'+NAME+'_authority.json'
PROFILE_ACCEPTANCE='logs/'+availability.NAME+'.accepted.json'
PROFILE_ORIGINAL='logs/'+availability.NAME+'_originals/complete.json'
K3_ACCEPTANCE='logs/'+worker.NAME+'_k3.accepted.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
SUBMITTED='EEA_REMAINING_ORIGINAL_BUDGET_SUBMITTED_NOT_ACCEPTED'


def base(budget):
    if budget not in availability.BUDGETS:raise ValueError('only remaining original budgets; accepted k3 is excluded')
    return LOCAL/'logs'/(NAME+'.k%04d'%budget)


def save(budget,label,value):
    with Path(str(base(budget))+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def read_receipt(budget):
    return json.loads(Path(str(base(budget))+'.receipt.json').read_text(encoding='utf-8'))


def require_review(read_record=original.read):
    review,authority,k3=(read_record(path) for path in (REVIEW,AUTHORITY,K3_ACCEPTANCE))
    if (review.get('independent'),review.get('reviewed_controller'))!=('PASS',CONTROLLER):
        raise RuntimeError('new remaining-budget controller independent review required')
    if (authority.get('state'),authority.get('remaining_budgets'),authority.get('accepted_k3_task'),authority.get('validation_or_future_read'))!=(
            'HUMAN_AUTHORIZED_EEA_REMAINING_CALIBRATION_AFTER_AVAILABILITY',list(availability.BUDGETS),'t38208',False):
        raise RuntimeError('remaining calibration scope authority differs')
    if (k3.get('independent'),k3.get('main_review'),k3.get('task_id'))!=('PASS','PASS_K3_TRAIN_ONLY_CALIBRATION','t38208'):
        raise RuntimeError('original k3 accepted predecessor required, never rerun')


def admitted_profile(budget,read_record=original.read):
    base(budget);accepted=read_record(PROFILE_ACCEPTANCE)
    if (accepted.get('state'),accepted.get('independent'),accepted.get('main_review'),accepted.get('original'))!=(
            'MAIN_AND_INDEPENDENT_ACCEPTED_REMAINING_TRAINING_AVAILABILITY','PASS','PASS_TRAINING_AVAILABILITY_ONLY',PROFILE_ORIGINAL):
        raise RuntimeError('main and independently accepted actual training availability required')
    profile=read_record(PROFILE_ORIGINAL)
    if (profile.get('schema'),profile.get('state'),profile.get('scheduler_task_id'),profile.get('case'),profile.get('definition'),
            profile.get('coordinates'),profile.get('budget_count'),profile.get('observed_training_cells'),
            profile.get('validation_or_future_read'),profile.get('original_k3_recomputed'))!=(
            availability.NAME,availability.STATE,accepted['task_id'],'eea_l0',availability.binding_definition(),44,11,4949852,False,False):
        raise RuntimeError('accepted original availability identity/scope differs')
    rows=[row for row in profile.get('budget_summaries',[]) if row.get('budget')==budget]
    if (len(rows)!=1 or rows[0].get('within_all_year_limits') is not True
            or not 1<=rows[0].get('maximum_year_patterns',0)<=4096
            or budget not in profile.get('eligible_budgets',[]) or budget in profile.get('blocked_budgets',[])):
        raise RuntimeError('selected budget unavailable under original4096 pattern limit')
    return dict(availability_task_id=accepted['task_id'],budget_summary=rows[0])


def descriptor(budget,node):
    base(budget)
    if node not in worker.NODES:raise ValueError('one approved compute node required')
    command=shlex.join(['timeout','7200s','env',*[key+'='+value for key,value in original.ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(worker.NAME+'.py')).as_posix(),'--budget',str(budget),'--write'])
    return dict(node=node,case=worker.CASE,budget=budget,cmd=command,cwd=worker.ROOT.as_posix(),
        output=(worker.OUTPUT/('k%04d'%budget)).as_posix(),
        signature='sensing-compressibility/'+worker.NAME+'/eea_l0/k%04d'%budget,
        cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def no_existing_task(item):
    if any(row.get('signature')==item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('original budget already has a current task; no duplicate')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line and json.loads(line).get('signature')==item['signature'] for line in stream):
                raise RuntimeError('original budget already archived; no duplicate')


def retain(budget,label,reply,gateway):
    save(budget,label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/reconnect/replay in this run')
    return json.loads(reply.stdout)


def receipt_for(item,task_id,profile):
    return dict(item,state=SUBMITTED,task_id=task_id,profile=profile,result_sync=False,scientific_acceptance=False,
        original_calibration_source_reinstalled=False,accepted_k3_recomputed=False)


def submit(budget,node):
    require_review();profile=admitted_profile(budget);item=descriptor(budget,node)
    if Path(str(base(budget))+'.submission_intent.json').exists():raise RuntimeError('remaining-budget sole opportunity consumed')
    no_existing_task(item);_,inventory=original.members()
    if original.read(Path(str(original.BASE)+'.prepared.json').relative_to(LOCAL))!=original.prepared(inventory):
        raise RuntimeError('original installed calibration source/config differs; no reinstall')
    inputs=original.required_inputs()
    save(budget,'submission_intent',dict(item,state='CONSUMED_BEFORE_REMAINING_BUDGET_ADMISSION',profile=profile,
        source_reinstallation=False,k3_recomputed=False))
    started=time.monotonic()
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.CASE,json.dumps(inventory),json.dumps(inputs),'4096',environment=original.ENV)
        facts=retain(budget,'visibility',session.node(node,command,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=(
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,'eea_l0',1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=original.expected_sources() or facts.get('resource_ready') is not True
            or any(facts.get(key) is not False for key in ('arrays_read','scientific_execution','capacity_reserved'))
            or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={key:r['path'] for key,r in inputs.items()}
            or facts['mem_available_kib']<4096*1024 or facts['affinity_cpu_count']<1
            or not 0<=facts['load1m']<=facts['affinity_cpu_count']-1 or not 0<=time.monotonic()-started<=120):
        raise RuntimeError('new budget actual dependencies/runtime/basic resources incomplete')
    no_existing_task(item)
    save(budget,'fresh_admission',dict(item,profile=profile,input_count=len(inputs),
        final_resource_admission='unchanged_Scheduleurm_claim_headroom_node_policy',
        **{key:facts[key] for key in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv=[records.CLI,'submit','--description','EEA original train-only Tikhonov remaining k%d'%budget,
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt',
        '--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'One original remaining EEA budget after accepted actual mask-pattern limit; same installed numerical source, original7 lambdas and4 training years; no k3, validation or future.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save(budget,'submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('remaining-budget submit uncertain; no replay') from exc
    save(budget,'submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    ids=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(result.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError('remaining-budget submit unconfirmed; no replay')
    task=ids[0];original.check_row(records.exact_queue_records([task])[task],item,task)
    receipt=receipt_for(item,task,profile);save(budget,'receipt',receipt);return receipt


def expected_complete(budget,task,node):
    expected=original.expected_complete(task,node)
    return dict(expected,budget=budget)


def collect(budget):
    require_review();profile=admitted_profile(budget)
    destination=LOCAL/'logs'/(NAME+'_originals')/('k%04d'%budget)
    if Path(str(base(budget))+'.readback_intent.json').exists() or destination.exists():
        raise RuntimeError('remaining-budget original small collection consumed')
    receipt=read_receipt(budget);task=receipt['task_id'];item=descriptor(budget,receipt['node'])
    if receipt!=receipt_for(item,task,profile):raise RuntimeError('original remaining-budget receipt differs')
    row=records.exact_queue_records([task])[task];original.check_row(row,item,task)
    terminal=(row.get('status') in ('done','failed') or
        (row.get('status')=='running' and row.get('terminal_transition_deferred') is True
         and row.get('backend_finished_at',0)>0 and type(row.get('exit_code')) is int))
    if not terminal:
        return dict(state='REMAINING_BUDGET_NOT_TERMINAL_NO_SESSION',budget=budget,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):raise RuntimeError('original remaining-budget terminal identity missing')
    wanted=expected_complete(budget,task,item['node'])
    save(budget,'readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=original.ENV)
        value=retain(budget,'readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(
            task,item['node'],row['exit_code'],True):raise RuntimeError('original remaining-budget exit binding differs')
    if row['exit_code']:raise RuntimeError('original remaining-budget failure retained; no replay')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('remaining-budget original result path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('remaining-budget small bytes differ')
    summary=json.loads(body)
    if any(type(summary.get(key)) is not type(v) or summary[key]!=v for key,v in wanted.items()):
        raise RuntimeError('remaining-budget embedded identity differs')
    destination.mkdir(parents=True,exist_ok=False);path=destination/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first remaining-budget small copy differs')
    report=dict(state='REMAINING_BUDGET_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',budget=budget,task_id=task,node=item['node'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,original_exit_token_matches=True,
        first_copy_bytes_compared=True,scientific_acceptance=False)
    save(budget,'first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('submit','collect'))
    parser.add_argument('--budget',type=int,choices=availability.BUDGETS,required=True);parser.add_argument('--node',choices=worker.NODES)
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if (args.phase=='submit')!=(args.node is not None):raise ValueError('only submit requires a fixed node')
        report=submit(args.budget,args.node) if args.phase=='submit' else collect(args.budget);code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!='REMAINING_BUDGET_NOT_TERMINAL_NO_SESSION':save(args.budget,args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
