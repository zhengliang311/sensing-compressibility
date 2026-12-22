"""New single EEA44 opportunity after proven pre-task-creation lock failure."""
import argparse
import base64
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_eea_remaining_calibration_once_20261125_r1 as prior

original=prior.original
LOCAL,worker,access,records=prior.LOCAL,prior.worker,prior.access,prior.records
BUDGET=44
NAME='stage2_eea_k44_precreation_continuation_20261125_r1'
BASE=LOCAL/'logs'/NAME
DESTINATION=LOCAL/'logs'/(NAME+'_originals')/'k0044'
CONTROLLER='scripts/revision/'+Path(__file__).name
REVIEW='logs/'+NAME+'_independent_review.json'
AUTHORITY='logs/'+NAME+'_authority.json'
FAILURE='logs/stage2_eea_remaining_calibration_20261125_r1.k0044.failure_disposition.json'
OLD_INTENT='logs/stage2_eea_remaining_calibration_20261125_r1.k0044.submission_intent.json'
OLD_RESULT='logs/stage2_eea_remaining_calibration_20261125_r1.k0044.submission_result.json'
OLD_RECEIPT=LOCAL/'logs/stage2_eea_remaining_calibration_20261125_r1.k0044.receipt.json'
SUBMITTED='EEA_K44_NEW_SINGLE_CONTINUATION_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL='EEA_K44_CONTINUATION_NOT_TERMINAL_NO_SESSION'


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_review(read_record=original.read):
    prior.require_review(read_record)
    review,authority,failure,old_intent,old_result=(read_record(p) for p in (REVIEW,AUTHORITY,FAILURE,OLD_INTENT,OLD_RESULT))
    if (review.get('independent'),review.get('reviewed_controller'))!=('PASS',CONTROLLER):
        raise RuntimeError('new fixed44 continuation independent review required')
    if (authority.get('state'),authority.get('budget'),authority.get('failure_disposition'),authority.get('new_controller'),authority.get('future_read'))!=(
            'HUMAN_AUTHORIZED_NEW_SINGLE_EEA_K44_PRECREATION_CONTINUATION',44,FAILURE,CONTROLLER,False):
        raise RuntimeError('explicit new single44 continuation authority required')
    if ((failure.get('state'),failure.get('main'),failure.get('independent'),failure.get('budget'),
            failure.get('new_task_created_by_this_invocation'),failure.get('new_task_id_emitted'),failure.get('cli_returncode'))!=(
            'CONFIRMED_LOCAL_SUBMIT_LOCK_ERROR_BEFORE_TASK_CREATION','PASS_NEW_FAILURE_ORDER_ONLY',
            'PASS_NEW_FAILURE_ORDER_ONLY',44,False,False,1)
            or old_result.get('returncode')!=1 or old_result.get('stdout')!=''
            or 'PermissionError' not in old_result.get('stderr','') or 'state' not in old_result['stderr']
            or '.lock' not in old_result['stderr'] or OLD_RECEIPT.exists()):
        raise RuntimeError('old pre-task-creation failure proof or old receipt absence differs')
    original_item=prior.descriptor(44,old_intent['node'])
    if any(old_intent.get(k)!=original_item[k] for k in ('budget','case','cmd','cwd','signature','output','cpu_cores','ram_mb','max_auto_retry')):
        raise RuntimeError('original failed44 logical identity/resources differ')


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected continuation request incomplete; no later remote/CLI/reconnect/replay')
    return json.loads(reply.stdout)


def receipt_for(item,task,profile):
    return dict(prior.receipt_for(item,task,profile),state=SUBMITTED,continuation=NAME,
        original_failed_intent=OLD_INTENT,original_failed_entry_replayed=False)


def submit(node):
    require_review();profile=prior.admitted_profile(44);item=prior.descriptor(44,node)
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('new44 single continuation opportunity consumed')
    prior.no_existing_task(item)
    _,inventory=original.members()
    if original.read(Path(str(original.BASE)+'.prepared.json').relative_to(LOCAL))!=original.prepared(inventory):
        raise RuntimeError('original installed calibration source/config differs; no reinstall')
    inputs=original.required_inputs()
    if len(inputs)!=18:raise RuntimeError('original18 dependency/runtime roles differ')
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_NEW_SINGLE_K44_NODE_ADMISSION',profile=profile,
        original_failed_intent=OLD_INTENT,original_failed_entry_replayed=False,source_reinstallation=False))
    started=time.monotonic()
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.CASE,json.dumps(inventory),json.dumps(inputs),'4096',environment=original.ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=(
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,'eea_l0',1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=original.expected_sources() or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
            or facts['mem_available_kib']<4096*1024 or facts['affinity_cpu_count']<1
            or not 0<=facts['load1m']<=facts['affinity_cpu_count']-1 or not 0<=time.monotonic()-started<=120):
        raise RuntimeError('new44 actual original inputs/runtime/basic resources incomplete')
    prior.no_existing_task(item)
    save('fresh_admission',dict(item,profile=profile,input_count=len(inputs),
        final_resource_admission='unchanged_Scheduleurm_claim_headroom_node_policy',original_state_directory=str(records.STATE),
        **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv=[records.CLI,'submit','--description','EEA original train-only Tikhonov k44 new precreation continuation',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt',
        '--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'New named continuation after confirmed pre-task-creation local lock refusal only; same installed EEA44 source, original7 lambdas and4 training years; no k3, validation or future.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('new44 CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    ids=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(result.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError('new44 CLI outcome unconfirmed; no replay')
    task=ids[0];original.check_row(records.exact_queue_records([task])[task],item,task)
    receipt=receipt_for(item,task,profile);save('receipt',receipt);return receipt


def collect():
    require_review();profile=prior.admitted_profile(44)
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():
        raise RuntimeError('new44 original small collection consumed')
    receipt=json.loads(Path(str(BASE)+'.receipt.json').read_text(encoding='utf-8'))
    task=receipt['task_id'];item=prior.descriptor(44,receipt['node'])
    if receipt!=receipt_for(item,task,profile):raise RuntimeError('new44 original receipt differs')
    row=records.exact_queue_records([task])[task];original.check_row(row,item,task)
    terminal=(row.get('status') in ('done','failed') or
        (row.get('status')=='running' and row.get('terminal_transition_deferred') is True
         and row.get('backend_finished_at',0)>0 and type(row.get('exit_code')) is int))
    if not terminal:return dict(state=NOT_TERMINAL,budget=44,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):raise RuntimeError('new44 original terminal identity missing')
    wanted=prior.expected_complete(44,task,item['node'])
    save('readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=original.ENV)
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(
            task,item['node'],row['exit_code'],True):raise RuntimeError('new44 original exit binding differs')
    if row['exit_code']:raise RuntimeError('new44 original task failure retained; no replay')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('new44 original result path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('new44 original small bytes differ')
    summary=json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k]!=v for k,v in wanted.items()):
        raise RuntimeError('new44 original summary identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);path=DESTINATION/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first new44 original small copy differs')
    report=dict(state='EEA_K44_CONTINUATION_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',budget=44,task_id=task,node=item['node'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,original_exit_token_matches=True,
        first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('submit','collect'))
    parser.add_argument('--node',choices=worker.NODES);args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if (args.phase=='submit')!=(args.node is not None):raise ValueError('only submit requires one fixed node')
        report=submit(args.node) if args.phase=='submit' else collect();code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!=NOT_TERMINAL:save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
