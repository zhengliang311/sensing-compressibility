"""Single named pre-CLI EEA continuation; reuse installed sources, never old submit."""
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
import prepare_submit_stage2_eea_tikhonov_pilot_once_20261125_r1 as original

LOCAL,worker,access,records=original.LOCAL,original.worker,original.access,original.records
NAME='stage2_eea_tikhonov_pilot_resource_accounting_continuation_20261125_r1'
BASE=LOCAL/'logs'/NAME
REVIEW='logs/'+NAME+'_independent_review.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
DESTINATION=original.DESTINATION
SUBMITTED='EEA_K3_NAMED_RESOURCE_HOLD_CONTINUATION_SUBMITTED_NOT_ACCEPTED'
ORIGINAL_INTENT=Path(str(original.BASE)+'.submission_intent.json').relative_to(LOCAL).as_posix()


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def read_local(label):
    return json.loads(Path(str(BASE)+'.'+label+'.json').read_text(encoding='utf-8'))


def require_review():
    original.require_reviews()
    review=original.read(REVIEW)
    if (review.get('independent'),review.get('reviewed_controller'))!=('PASS',CONTROLLER):
        raise RuntimeError('this named continuation independent review required')


def original_hold(read_record=original.read,exists=lambda p:p.exists()):
    """Require the exact observed pre-CLI stop, not an uncertain submit outcome."""
    paths={label:Path(str(original.BASE)+'.'+label+'.json') for label in (
        'submission_intent','visibility','submit.disposition','submission_result','receipt')}
    if any(exists(paths[label]) for label in ('submission_result','receipt')):
        raise RuntimeError('old submit reached CLI or receipt; this continuation is forbidden')
    intent,raw,stop=(read_record(paths[label].relative_to(LOCAL).as_posix())
        for label in ('submission_intent','visibility','submit.disposition'))
    item=original.descriptor(intent['node'])
    if (any(intent.get(key)!=value for key,value in item.items())
            or intent.get('state')!='CONSUMED_BEFORE_SOLE_EEA_K3_NODE_ADMISSION'
            or stop!=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type='RuntimeError',
                error='fresh EEA k3 input/source/runtime/resource admission incomplete')
            or raw.get('returncode')!=0 or raw.get('stderr')!=''):
        raise RuntimeError('original confirmed pre-CLI resource hold differs')
    facts=json.loads(raw['stdout']);check_facts(facts,item,original.required_inputs())
    old=intent['queue_before']
    if not (old['pending_reserved_cpu']+1>facts['affinity_cpu_count']
            or (old['pending_reserved_ram_mib']+4096)*1024>facts['mem_available_kib']):
        raise RuntimeError('recorded old queue-accounting hold is not established')
    return item


def no_existing_task(item):
    if any(row.get('signature')==item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('same EEA pilot already has a current task; no duplicate')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            for line in stream:
                if item['signature'] in line and json.loads(line).get('signature')==item['signature']:
                    raise RuntimeError('same EEA pilot already has an archived task; no duplicate')


def check_facts(facts,item,inputs):
    """Software/input presence and basic live capacity, not scheduler reservation."""
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',item['node'],'eea_l0',1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=original.expected_sources() or facts.get('resource_ready') is not True
            or any(facts.get(key) is not False for key in ('arrays_read','scientific_execution','capacity_reserved'))
            or len(facts.get('inputs',[]))!=len(inputs)
            or {row['role']:row['path'] for row in facts['inputs'] if row.get('ready') is True}!={key:row['path'] for key,row in inputs.items()}
            or facts['mem_available_kib']<4096*1024 or facts['affinity_cpu_count']<1
            or not 0<=facts['load1m']<=facts['affinity_cpu_count']-1):
        raise RuntimeError('fresh EEA input/runtime/basic capacity incomplete; no CLI')


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no subsequent CLI/remote/reconnect/replay')
    return json.loads(reply.stdout)


def receipt_for(item,task_id):
    return dict(item,state=SUBMITTED,task_id=task_id,continued_from_original_submission_intent=ORIGINAL_INTENT,
        result_sync=False,scientific_acceptance=False)


def submit():
    require_review();item=original_hold()
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('named continuation opportunity consumed')
    no_existing_task(item);_,inventory=original.members()
    if original.read(Path(str(original.BASE)+'.prepared.json').relative_to(LOCAL))!=original.prepared(inventory):
        raise RuntimeError('original installed EEA worker/config preparation differs; never reinstall')
    inputs=original.required_inputs()
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_SINGLE_NAMED_EEA_CONTINUATION_ADMISSION',
        original_submission_intent=ORIGINAL_INTENT,original_submit_retired=True,source_reinstallation=False))
    started=time.monotonic()
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.NODE,item['node'],worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),worker.CASE,json.dumps(inventory),json.dumps(inputs),'4096',environment=original.ENV)
        facts=retain('visibility',session.node(item['node'],command,timeout=45),session.selected_gateway)
    check_facts(facts,item,inputs)
    if not 0<=time.monotonic()-started<=120:raise RuntimeError('new basic-capacity observation expired before CLI')
    no_existing_task(item)
    save('fresh_admission',dict(item,input_count=len(inputs),resource_scope='basic_live_precheck_only',
        final_resource_admission='original_Scheduleurm_claim_headroom_and_node_policy_unchanged',
        queued_candidate_requests_not_counted_as_per_node_reservations=True,
        **{key:facts[key] for key in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv=[records.CLI,'submit','--description','EEA original k3 pilot named resource-accounting continuation',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',item['node'],
        '--allow-cpu-training','--cpu-training-justification',
        'Same installed original EEA k3 train-only calibration; old attempt stopped before CLI; no changed scientific allocation or scheduler policy.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('named continuation CLI outcome uncertain; no replay') from exc
    save('submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    ids=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(result.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError('named continuation submit outcome unconfirmed; no replay')
    task_id=ids[0];original.check_row(records.exact_queue_records([task_id])[task_id],item,task_id)
    receipt=receipt_for(item,task_id);save('receipt',receipt);return receipt


def collect():
    require_review()
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():
        raise RuntimeError('named continuation first collection consumed')
    receipt=read_local('receipt');task_id=receipt['task_id'];item=original.descriptor(receipt['node'])
    if receipt!=receipt_for(item,task_id):raise RuntimeError('original named continuation receipt differs')
    row=records.exact_queue_records([task_id])[task_id];original.check_row(row,item,task_id)
    if row.get('status') not in ('done','failed'):
        return dict(state='EEA_K3_CONTINUATION_NOT_TERMINAL_NO_SESSION',task_id=task_id,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task_id+'_')
            or row.get('log_path')!='/tmp/sched_'+task_id+'.log'):
        raise RuntimeError('original continuation terminal exit/token/log missing')
    wanted=original.expected_complete(task_id,item['node'])
    save('readback_intent',dict(task_id=task_id,node=item['node'],original_exit_path=row['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(original.protocol.keys()) as session:
        command=access.transport.python_command(original.protocol.SMALL_SOURCE,item['node'],task_id,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=original.ENV)
        result=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (result.get('task_id'),result.get('node'),result.get('original_exit_code'),result.get('original_exit_token_matches'))!=(
            task_id,item['node'],row['exit_code'],True):raise RuntimeError('original continuation exit binding differs')
    if row['exit_code']:raise RuntimeError('original EEA continuation task failed; bounded log retained, no replay')
    if result.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original continuation small report path differs')
    body=base64.b64decode(result['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=result.get('bytes'):raise RuntimeError('original continuation small bytes differ')
    value=json.loads(body)
    if any(type(value.get(key)) is not type(expected) or value[key]!=expected for key,expected in wanted.items()):
        raise RuntimeError('original continuation small report identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);path=DESTINATION/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first continuation small copy differs')
    report=dict(state='EEA_K3_CONTINUATION_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task_id,node=item['node'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
        original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('submit','collect'))
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        report=submit() if args.phase=='submit' else collect();code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!='EEA_K3_CONTINUATION_NOT_TERMINAL_NO_SESSION':save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
