"""One EEA remaining training-mask profile through original Scheduleurm admission."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import stage2_eea_remaining_availability_20261125_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.dispatch')
DESTINATION = LOCAL / 'logs' / (NAME + '_originals')
WORKER, CONFIG = 'scripts/revision/'+NAME+'.py', 'configs/'+NAME+'.json'
CONTROLLER = 'scripts/revision/'+Path(__file__).name
WORKER_REVIEW = 'logs/'+NAME+'_independent_review.json'
REVIEW = 'logs/'+NAME+'_independent_review.json'
AUTHORITY = 'logs/'+NAME+'_authority.json'
K3_ACCEPTANCE = 'logs/stage2_eea_train_only_tikhonov_calibration_20261125_r1_k3.accepted.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
SUBMITTED = 'EEA_REMAINING_AVAILABILITY_SUBMITTED_NOT_ACCEPTED'

# Pure original protocol, with this new worker's real software import result.
_IMPORT="if hasattr(worker,'load_math'):worker.load_math()"
if protocol.NODE.count(_IMPORT)!=1:raise RuntimeError('original visibility import boundary changed')
NODE=protocol.NODE.replace(_IMPORT,'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(f'{BASE}.{label}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_reviews(read_record=read):
    review,authority,accepted=(read_record(p) for p in (REVIEW,AUTHORITY,K3_ACCEPTANCE))
    if (review.get('independent'),review.get('reviewed_worker'),review.get('reviewed_config'),review.get('reviewed_controller'))!=(
            'PASS',WORKER,CONFIG,CONTROLLER):
        raise RuntimeError('new EEA profile worker/config/controller review required')
    if (authority.get('state'),authority.get('accepted_k3_task'),authority.get('remaining_budgets'),
            authority.get('validation_or_future_read'))!=(
            'HUMAN_AUTHORIZED_EEA_REMAINING_TRAINING_AVAILABILITY','t38208',list(worker.BUDGETS),False):
        raise RuntimeError('remaining training-mask profile authority differs')
    if (accepted.get('state'),accepted.get('independent'),accepted.get('main_review'),accepted.get('task_id'))!=(
            'MAIN_AND_INDEPENDENT_ACCEPTED_K3_TRAIN_ONLY_CALIBRATION','PASS','PASS_K3_TRAIN_ONLY_CALIBRATION','t38208'):
        raise RuntimeError('original k3 acceptance required, without recomputation')
    if read_record(CONFIG)!=worker.binding_definition():raise RuntimeError('new profile config differs')


def members():
    values=[]
    for name in (WORKER,CONFIG):
        body=(LOCAL/name).read_bytes()
        if name.endswith('.py'):ast.parse(body,filename=name,feature_version=(3,10))
        values.append(dict(name=Path(name).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new EEA profile source pair exceeds original installer bound')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request failed/incomplete; no later remote or CLI, reconnect or replay')
    return json.loads(reply.stdout)


def prepared(inventory):
    return dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',members=inventory,
        first_copy_bytes_compared=True,scientific_execution=False)


def prepare():
    require_reviews();wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_EEA_REMAINING_AVAILABILITY_SOURCE_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'EEA remaining availability install stdout'),
            access.transport.channel_text(stderr.read(65537),'EEA remaining availability install stderr'),stdout.channel.recv_exit_status())
        report=retain('installation_result',reply,session.selected_gateway)
    if report!=prepared(inventory):raise RuntimeError('exclusive EEA remaining availability worker/config installation unconfirmed')
    save('prepared',report);return report


def descriptor(node):
    if node not in worker.NODES:raise ValueError('one approved compute node required')
    config=worker.binding_definition()['execution']
    if (config['cpu_cores'],config['ram_mib'],config['timeout_seconds'])!=(1,4096,300):
        raise RuntimeError('fixed small profile allocation differs')
    command=shlex.join(['timeout','300s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write'])
    return dict(node=node,case=worker.CASE,cmd=command,cwd=worker.ROOT.as_posix(),output=worker.OUTPUT.as_posix(),
        signature='sensing-compressibility/'+NAME+'/eea_l0',cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def required_inputs():
    return dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))


def expected_sources():
    return dict(original_calibration_source=worker.ORIGINAL_SOURCE.as_posix(),
        training_binding_source=worker.TRAIN_BINDER.as_posix(),mathematical_core=worker.CORE.as_posix(),
        original_pattern_limit=4096)


def queue_audit(item,rows):
    # Queue eligibility is not a per-node reservation.
    if any(row.get('signature')==item['signature'] for row in rows):
        raise RuntimeError('same profile signature already exists; no duplicate')
    return dict(exact_signature_absent=True,final_resource_admission='unchanged_Scheduleurm_claim_headroom_node_policy')


def check_row(row,item,task_id):
    if row.get('id')!=task_id or any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('original EEA remaining availability queue identity/resources differ')


def submit(node):
    require_reviews();item=descriptor(node);_,inventory=members()
    if Path(f'{BASE}.submission_intent.json').exists():raise RuntimeError('EEA remaining availability sole actual opportunity consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):raise RuntimeError('EEA remaining availability identity archived; no replay')
    before=queue_audit(item,records.queue_tasks())
    if read(Path(f'{BASE}.prepared.json').relative_to(LOCAL))!=prepared(inventory):
        raise RuntimeError('new EEA profile source installation not confirmed')
    inputs=required_inputs()
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_SOLE_EEA_REMAINING_AVAILABILITY_NODE_ADMISSION',queue_before=before))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.CASE,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    after=queue_audit(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,'eea_l0',1004,1008)
            or facts.get('runtime') != dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings') != expected_sources() or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or not 0<=time.monotonic()-started<=120 or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
            or facts['mem_available_kib']<4096*1024 or facts['affinity_cpu_count']<1
            or not 0<=facts['load1m']<=facts['affinity_cpu_count']-1):
        raise RuntimeError('fresh EEA remaining availability input/source/runtime/resource admission incomplete')
    save('fresh_admission',dict(item,queue_before=before,queue_after=after,input_count=len(inputs),
        stage='SOURCE_RUNTIME_VISIBILITY_AND_BASIC_LIVE_CHECK_NOT_CAPACITY_RESERVATION',
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims',
        **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    # The existing CLI exposes zero retries, no staging/sync and node restriction.
    argv=[records.CLI,'submit','--description','EEA remaining11 training-mask availability profile only',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification',
        'Only original training mask and physical/time axes for remaining11 budgets; no model values, operator, calibration, prediction, validation or future; original4096 pattern cap.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole EEA remaining availability CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('sole EEA remaining availability submit outcome unconfirmed; no replay')
    task_id=found[0];check_row(records.exact_queue_records([task_id])[task_id],item,task_id)
    receipt=dict(item,state=SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False)
    save('receipt',receipt);return receipt


def expected_complete(task_id,node):
    return dict(schema=NAME,state=worker.STATE,case=worker.CASE,scheduler_task_id=task_id,node=node,uid=1004,gid=1008,
        definition=worker.binding_definition(),original_k3_task='t38208',coordinates=44,budget_count=11,
        observed_training_cells=4949852,no_model_values_or_operator_read=True,no_calibration_or_prediction=True,
        validation_or_future_read=False,original_k3_recomputed=False,remaining_calibration_released=False)


def collect():
    require_reviews()
    if Path(f'{BASE}.readback_intent.json').exists() or DESTINATION.exists():
        raise RuntimeError('EEA remaining availability original small collection consumed')
    receipt=read(Path(f'{BASE}.receipt.json').relative_to(LOCAL));task_id=receipt['task_id'];item=descriptor(receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False):
        raise RuntimeError('original EEA remaining availability receipt differs')
    row=records.exact_queue_records([task_id])[task_id];check_row(row,item,task_id)
    deferred_terminal=(row.get('status')=='running' and row.get('terminal_transition_deferred') is True
        and type(row.get('backend_finished_at')) in (int,float) and row['backend_finished_at']>0
        and type(row.get('exit_code')) is int)
    if row.get('status') not in ('done','failed') and not deferred_terminal:
        return dict(state='EEA_REMAINING_AVAILABILITY_NOT_TERMINAL_NO_SESSION',task_id=task_id,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task_id+'_')
            or row.get('log_path')!='/tmp/sched_'+task_id+'.log'):
        raise RuntimeError('EEA remaining availability original terminal exit/token/log missing')
    wanted=expected_complete(task_id,item['node'])
    save('readback_intent',dict(task_id=task_id,node=item['node'],original_exit_path=row['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task_id,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        result=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (result.get('task_id'),result.get('node'),result.get('original_exit_code'),result.get('original_exit_token_matches')) != (
            task_id,item['node'],row['exit_code'],True):raise RuntimeError('original EEA remaining availability exit binding differs')
    if row['exit_code']:
        raise RuntimeError('original EEA remaining availability task failed; bounded log retained, no replay')
    if result.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original EEA remaining availability small report path differs')
    body=base64.b64decode(result['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=result.get('bytes'):raise RuntimeError('EEA remaining availability small bytes differ')
    original=json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()):
        raise RuntimeError('original EEA remaining availability small report identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);path=DESTINATION/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first EEA remaining availability small copy differs')
    report=dict(state='EEA_REMAINING_AVAILABILITY_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task_id,node=item['node'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
        original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=('prepare','submit','collect'));parser.add_argument('--node',choices=worker.NODES)
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if (args.phase=='submit') != (args.node is not None):raise ValueError('only submit requires one explicit node')
        report=prepare() if args.phase=='prepare' else submit(args.node) if args.phase=='submit' else collect()
        code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!='EEA_REMAINING_AVAILABILITY_NOT_TERMINAL_NO_SESSION':save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
