"""One new SimBench own-training source pair, Scheduleurm fit and small readback."""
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
import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as protocol
import stage2_simbench_l0_train_only_covariance_20261111_r1 as worker

LOCAL,access,records=protocol.LOCAL,protocol.access,protocol.records
NAME=worker.NAME
BASE=LOCAL/('logs/'+NAME+'.dispatch')
WORKER_PATH='scripts/revision/'+NAME+'.py'
CONFIG_PATH='configs/'+NAME+'.json'
CONTROLLER_PATH='scripts/revision/prepare_submit_stage2_simbench_l0_train_only_covariance_once_20261111_r1.py'
REVIEW='logs/'+NAME+'_source_independent_review.json'
WORKORDER='logs/'+NAME+'_workorder.json'
AUTHORITY='logs/sensing_stage1ab_parallel_continuation_20261111_r1.json'
ENV=dict(protocol.ENV,PYTHONNOUSERSITE='1')
NODE=protocol.NODE.replace("if hasattr(worker,'load_math'):worker.load_math()","source_bindings=worker.load_math()").replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def require_reviews():
    review=read(REVIEW)
    if ((review.get('independent'),review.get('reviewed_worker'),review.get('reviewed_config'),review.get('reviewed_controller'))
            !=('PASS',WORKER_PATH,CONFIG_PATH,CONTROLLER_PATH)):
        raise RuntimeError('new actual own-training worker/config/controller independent review required')
    order,authority=read(WORKORDER),read(AUTHORITY)
    if (order.get('state')!='SIMBENCH_OWN_TRAINING_COVARIANCE_PREPARED_NOT_EXECUTED'
            or order.get('worker')!=WORKER_PATH or order.get('configuration')!=CONFIG_PATH
            or authority.get('state')!='HUMAN_ADOPTED_PARALLEL_ROUTE_IMPLEMENTATION_IN_PROGRESS'
            or authority.get('adopted_workorder')!='logs/sensing_stage1ab_evidence_and_next_workorder_20261111_r1.json'
            or not authority.get('implementation_scope',{}).get('simbench_L0')
            or read(CONFIG_PATH)!=worker.binding_definition()):
        raise RuntimeError('adopted own-training SimBench scope/configuration differs')
    original=read('configs/stage2_roll_forward_mechanism_simbench_input_binding_20261015_r1.json')
    if (original.get('scale_id'),original.get('training_graph_input'),original.get('training_manifest_identity_sha256'))!=(
            worker.SPEC['scale_id'],worker.TRAINING.as_posix(),worker.TRAINING_ID):
        raise RuntimeError('original recorded SimBench training source binding differs')
    math_review=read('logs/'+worker.MATH_NAME+'_source_independent_review.json')
    installed=read('logs/'+worker.MATH_NAME+'.dispatch.covariance.prepared.json')
    if (math_review.get('independent')!='PASS' or math_review.get('reviewed_worker')!='scripts/revision/'+worker.MATH_NAME+'.py'
            or installed.get('state')!='NEW_TRAIN_ONLY_COVARIANCE_SOURCE_PAIR_INSTALLED_ONLY'
            or installed.get('snapshot')!=worker.MATH_PATH.parent.as_posix()
            or not any(row.get('name')==worker.MATH_NAME+'.py' for row in installed.get('members',[]))):
        raise RuntimeError('accepted installed direct numerical source binding missing')


def members():
    values=[]
    for path in (WORKER_PATH,CONFIG_PATH):
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'): ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values).encode('ascii')
    if len(wire)>65536: raise RuntimeError('new source-pair wire exceeds original64KiB')
    return wire,[dict(name=row['name'],bytes=row['bytes']) for row in values]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='SIMBENCH_OWN_TRAINING_SOURCE_PAIR_INSTALLED_ONLY',members=inventory,
        snapshot=worker.SNAPSHOT.as_posix(),scientific_execution=False)


def prepare():
    require_reviews(); wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_TWO_MEMBER_INSTALL_ONLY',members=inventory,scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'own-training installation stdout'),
            access.transport.channel_text(stderr.read(65537),'own-training installation stderr'),stdout.channel.recv_exit_status())
        value=retain('installation_result',reply,session.selected_gateway)
        if (value.get('state'),value.get('members'),value.get('first_copy_bytes_compared'))!=('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',inventory,True):
            raise RuntimeError('new own-training source installation unconfirmed')
    report=prepared_record(inventory); save('prepared',report); return report


def descriptor(node):
    if node not in worker.NODES: raise ValueError('approved CPU node required')
    resources=worker.binding_definition()['execution']
    command=shlex.join(['timeout',str(resources['timeout_seconds'])+'s','env',*[k+'='+v for k,v in ENV.items()],
        worker.PYTHON.as_posix(),'-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write'])
    return dict(case='simbench_l0',command=command,cwd=worker.ROOT.as_posix(),signature='sensing-compressibility/'+NAME,
        output=worker.OUTPUT.as_posix(),node=node,cpu_cores=resources['cpu_cores'],ram_mib=resources['ram_mib'],max_auto_retry=0,result_sync=False)


def inputs_for():
    return dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))


def require_unattempted(item):
    if Path(str(BASE)+'.submission_intent.json').exists(): raise RuntimeError('own-training opportunity already consumed')
    if any(row.get('signature')==item['signature'] for row in records.queue_tasks()): raise RuntimeError('own-training task already exists')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('own-training task archived; no replay')


def submit(node):
    require_reviews(); item=descriptor(node); require_unattempted(item)
    _,inventory=members()
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=prepared_record(inventory):
        raise RuntimeError('confirmed new source-pair installation required')
    inputs=inputs_for(); save('submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION')); started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),item['case'],
            json.dumps(inventory),json.dumps(inputs),str(item['ram_mib']),environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
        if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,item['case'],1004,1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False or facts.get('scientific_execution') is not False
                or facts.get('capacity_reserved') is not False or time.monotonic()-started>120
                or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
                or facts.get('source_bindings')!=dict(numerical_source=worker.MATH_PATH.as_posix(),numerical_function='fit_training_covariance')
                or {r.get('role') for r in facts.get('inputs',[])}!=set(inputs) or len(facts['inputs'])!=len(inputs)
                or any(r.get('ready') is not True or r.get('path')!=inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('actual own-training source/input/runtime/resource admission incomplete')
    save('fresh_workorder',dict(item,captured_epoch=facts['captured_epoch'],source_bindings=facts['source_bindings']))
    argv=[records.CLI,'submit','--description','SimBench L0 own-training analytic covariance','--cmd',item['command'],
        '--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu',str(item['cpu_cores']),'--ram-mb',str(item['ram_mib']),'--vram','0','--max-auto-retry','0',
        '--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification','Own SimBench training voltage covariance with the existing analytic estimator; no other-case fits, validation or future observations.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole own-training CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1: raise RuntimeError('sole own-training CLI outcome unconfirmed')
    row=records.exact_queue_records(ids)[ids[0]]
    expected=dict(signature=item['signature'],cmd=item['command'],cwd=item['cwd'],cpu_cores=item['cpu_cores'],ram_mb=item['ram_mib'],allowed_nodes=[node],max_auto_retry=0)
    if any(row.get(k)!=v for k,v in expected.items()): raise RuntimeError('actual own-training queue binding differs')
    report=dict(item,state='OWN_TRAINING_FIT_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False)
    save('submission_receipt',report); return report


def terminal_exit_candidate(task):
    return task.get('status') in ('done', 'failed') or (
        task.get('status') == 'running' and task.get('terminal_transition_deferred') is True
        and type(task.get('exit_code')) is int
        and type(task.get('backend_finished_at')) in (int, float) and task['backend_finished_at'] > 0)


def collect():
    require_reviews(); receipt=read(Path(str(BASE)+'.submission_receipt.json').relative_to(LOCAL)); item=descriptor(receipt['node'])
    task=records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt!=dict(item,state='OWN_TRAINING_FIT_SUBMITTED_NOT_ACCEPTED',task_id=receipt['task_id'],scientific_acceptance=False): raise RuntimeError('own-training receipt differs')
    expected=dict(signature=item['signature'],cmd=item['command'],cwd=item['cwd'],cpu_cores=item['cpu_cores'],ram_mb=item['ram_mib'],allowed_nodes=[item['node']],max_auto_retry=0)
    if any(task.get(k)!=v for k,v in expected.items()): raise RuntimeError('own-training actual terminal identity differs')
    if not terminal_exit_candidate(task): return dict(state='OWN_TRAINING_FIT_NOT_TERMINAL_NO_SESSION',task_id=task['id'],status=task.get('status'))
    if (task.get('node')!=item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task['id']+'_')
            or task.get('log_path')!='/tmp/sched_'+task['id']+'.log'): raise RuntimeError('original terminal exit/token identity missing')
    wanted=dict(schema=NAME,state='OWN_TRAINING_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',case=item['case'],
        scheduler_task_id=task['id'],node=item['node'],uid=1004,gid=1008)
    save('readback_intent',dict(item,task_id=task['id'],original_exit_path=task['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task['id'],task['exit_status_path'],task['exit_status_token'],
            task['log_path'],item['output'],str(task['exit_code']),json.dumps(wanted),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(task['id'],item['node'],task['exit_code'],True):
        raise RuntimeError('original own-training exit/result differs')
    if task['exit_code']:
        save('failure',value); raise RuntimeError('original own-training task failed; small log retained')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'): raise RuntimeError('own-training small result bytes differ')
    original=json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()): raise RuntimeError('own-training original result identity differs')
    destination=LOCAL/('logs/'+NAME+'_originals'); destination.mkdir(parents=True); path=destination/'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first own-training small copy differs')
    report=dict(state='OWN_TRAINING_FIT_ORIGINAL_COPIED_PENDING_FOCUSED_ACCEPTANCE',task_id=task['id'],case=item['case'],
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True,original_exit_code=0,scientific_acceptance=False)
    save('first_copy',report); return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('phase',choices=('prepare','submit','collect')); parser.add_argument('--node',choices=worker.NODES)
    args=parser.parse_args(argv); code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve(): raise RuntimeError('canonical project cwd required')
        if args.phase=='submit': report=submit(args.node)
        else:
            if args.node: raise ValueError('node is permitted only for the sole submit phase')
            report=prepare() if args.phase=='prepare' else collect()
        code=0
    except Exception as exc: report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name,None)
    if report.get('state')!='OWN_TRAINING_FIT_NOT_TERMINAL_NO_SESSION': save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True)); return code


if __name__=='__main__': raise SystemExit(main())
