"""One authorized pre-CLI continuation; reuse the installed original L2 join."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import prepare_submit_stage2_epa_l2_fault_join_once_20261205_r1 as original

LOCAL,access,records,protocol=original.LOCAL,original.access,original.records,original.protocol
worker=original.worker
NAME='stage2_epa_l2_join_continuation_20261206_r1'
BASE=LOCAL/'logs'/NAME
SOURCE='scripts/revision/'+Path(__file__).name
AUTHORITY='logs/'+NAME+'_authority.json'
REVIEW='logs/'+NAME+'_independent_review.json'
TESTS='logs/'+NAME+'_tests.json'
PRIOR_PROGRESS='logs/stage2_epa_l2_join_and_joint792_progress_20261205_r1.json'
FAILURE_REVIEW='logs/stage2_epa_l2_fault_join_clock_domain_failure_independent_20261205_r1.json'
FIX_REVIEW='logs/stage2_epa_l2_fault_join_clock_fix_independent_20261205_r1.json'
ORIGINAL_RECEIPT=Path(str(original.BASE)+'.receipt.json')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_history(authority,intent,disposition,visibility,failure,fix,fix_tests,occupied):
    """Bind the observed pre-CLI defect, never use old facts as fresh capacity."""
    if ((authority.get('state'),authority.get('fixed_signature'),authority.get('future_read'))
        !=('HUMAN_AUTHORIZED_NEW_L2_JOIN_SINGLE_CONTINUATION',original.descriptor('node003')['signature'],False)
        or authority.get('unchanged_resources')!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=900)
        or any(authority.get(k) is not True for k in ('preserve_consumed_original_intent','no_reinstall',
            'no_accepted_task_rerun_or_duplicate_dispatch'))):
        raise RuntimeError('new direct single-continuation authority missing')
    old=original.descriptor(intent['node'])
    if intent!=dict(old,state='CONSUMED_BEFORE_ONE_FULL_INPUT_AND_RESOURCE_ADMISSION'):
        raise RuntimeError('original consumed admission intent differs')
    if disposition!=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type='RuntimeError',
        error='complete source/runtime/live-resource admission failed'):
        raise RuntimeError('original pre-CLI hold differs')
    if (failure.get('independent')!='PASS_FAILURE_CAUSE_QUALIFICATION' or failure.get('old_submission_intent_remains_consumed') is not True
        or (fix.get('independent'),fix.get('source'))!=('PASS',original.CONTROLLER)
        or (fix_tests.get('main'),fix_tests.get('first_new_tests'),fix_tests.get('tests_exit'),fix_tests.get('independent'))
            !=('PASS',2,0,FIX_REVIEW)):
        raise RuntimeError('qualified pre-CLI clock failure and narrow tested fix required')
    if visibility.get('returncode')!=0 or visibility.get('stderr')!='':
        raise RuntimeError('original retained selected request was not complete')
    facts=json.loads(visibility['stdout'])
    if ((facts.get('node'),facts.get('uid'),facts.get('gid'),facts.get('input_count'))!=(intent['node'],1004,1008,1486)
        or facts.get('arrays_read') is not False or facts.get('scientific_execution') is not False):
        raise RuntimeError('original small capture identity differs')
    if any(occupied.values()):
        raise RuntimeError('original fresh-admission, CLI-result or receipt exists; reconcile read-only, no continuation')
    return old


def prepare(node):
    original.require_reviews()
    review=read(REVIEW);tests=read(TESTS)
    if ((review.get('independent'),review.get('reviewed_controller'))!=('PASS',SOURCE)
        or (tests.get('main'),tests.get('python_exit'),tests.get('test_module'))
            !=('PASS',0,'tests.test_stage2_epa_l2_join_continuation_20261206_r1')):
        raise RuntimeError('new continuation source review and focused tests required')
    label=lambda suffix:Path(str(original.BASE)+'.'+suffix+'.json').relative_to(LOCAL).as_posix()
    require_history(read(AUTHORITY),read(label('submission_intent')),read(label('submit.disposition')),
        read(label('visibility')),read(FAILURE_REVIEW),read(FIX_REVIEW),read(PRIOR_PROGRESS)['fix'],
        {suffix:(LOCAL/label(suffix)).exists() for suffix in ('fresh_admission','submission_result','receipt')})
    _,accepted_body=original.accepted_bindings();_,inventory=original.members()
    prepared=read(label('prepared'))
    if (prepared.get('state')!='NEW_L2_JOIN_SOURCE_AND_ACCEPTANCE_INSTALLED_ONLY'
        or prepared.get('source')!=original.prior.retained.prepared(inventory)
        or prepared.get('acceptance')!=dict(state='ALL245_ACCEPTANCE_BINDING_INSTALLED_ONLY',name='accepted_batches.json',
            bytes=len(accepted_body),first_copy_bytes_compared=True,scientific_execution=False)):
        raise RuntimeError('existing installed source/accepted binding differs; do not reinstall')
    return original.descriptor(node),inventory,len(accepted_body)


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('new selected request failed/incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def original_receipt_bytes(item,task):
    receipt=dict(item,state=original.SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    body=(json.dumps(receipt,sort_keys=True,allow_nan=False)+'\n').encode()
    return receipt,body


def execute(node):
    item,inventory,accepted_bytes=prepare(node)
    if Path(str(BASE)+'.intent.json').exists():raise RuntimeError('new continuation opportunity consumed')
    original.prior.no_existing(item)
    save('intent',dict(item,state='CONSUMED_BEFORE_NEW_SINGLE_CONTINUATION_ADMISSION',authority=AUTHORITY,
        reused_installed_source=True,original_intent_preserved=True,no_reinstall=True))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(original.NODE,node,str(worker.SNAPSHOT),item['output'],str(worker.PYTHON),
            json.dumps(inventory),str(accepted_bytes),environment=original.ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    original.check_admission(facts,node,time.monotonic()-started)
    original.prior.no_existing(item)
    if ORIGINAL_RECEIPT.exists():raise RuntimeError('original receipt appeared; no CLI')
    save('fresh_admission',dict(item,captured_epoch=facts['captured_epoch'],input_count=facts['input_count'],
        final_resource_admission='unchanged_Scheduleurm_live_claim_headroom_node_policy',capacity_reserved=False))
    argv=[records.CLI,'submit','--description','EPA L2 accepted245 nominal daily join','--cmd',item['cmd'],'--cwd',item['cwd'],
        '--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','4096','--vram','0',
        '--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none',
        '--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'Join accepted original daily statistics with fixed99 nominal weights; no prediction, training, future or task replay.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('continuation CLI uncertain; no later request/replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('continuation submission unconfirmed; preserve new intent, no replay')
    task=found[0];original.prior.retained.check_row(records.exact_queue_records([task])[task],item,task)
    receipt,body=original_receipt_bytes(item,task)
    result=dict(state='NEW_SINGLE_L2_JOIN_CONTINUATION_SUBMITTED_NOT_ACCEPTED',task_id=task,node=node,
        original_receipt=receipt,original_receipt_path=ORIGINAL_RECEIPT.relative_to(LOCAL).as_posix(),
        original_intent_preserved=True,source_reinstalled=False,scientific_acceptance=False)
    save('receipt',result)
    # The original collect entry expects this exact schema. It has never existed:
    # exclusive first creation is permitted; no old intent/receipt is replaced.
    with ORIGINAL_RECEIPT.open('xb') as stream:stream.write(body)
    save('original_receipt_first_write',dict(task_id=task,path=ORIGINAL_RECEIPT.relative_to(LOCAL).as_posix(),
        exclusive_first_write=True,original_collect_entry_reused=True))
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--node',choices=worker.NODES,required=True)
    parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if args.execute:result=execute(args.node)
        else:
            item,inventory,accepted_bytes=prepare(args.node)
            result=dict(state='NEW_CONTINUATION_PREPARED_NOT_EXECUTED',item=item,members=inventory,accepted_bytes=accepted_bytes)
        code=0
    except Exception as exc:
        result=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    if args.execute:save('disposition',result)
    print(json.dumps(result,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
