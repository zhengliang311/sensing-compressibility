"""One original-unit training-reference task, using the settled delivery protocols."""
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
import stage2_webtris_raw_training_mean_20261111_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
WORKER = 'scripts/revision/' + NAME + '.py'
CONFIG = 'configs/' + NAME + '.json'
CONTROLLER = 'scripts/revision/prepare_submit_stage2_webtris_raw_training_mean_once_20261111_r1.py'
REVIEW = 'logs/' + NAME + '_independent_review.json'
WORKORDER = 'logs/' + NAME + '_workorder.json'
AUTHORITY = 'logs/sensing_stage1ab_parallel_continuation_20261111_r1.json'
SCOPE = 'Reuse accepted own-training fits; prepare own service definitions, constraints, physical sets and scoring. Unconfirmed sentinel policies are not production authority.'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x', encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False); stream.write('\n')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def require_reviews():
    review, authority, order = read(REVIEW), read(AUTHORITY), read(WORKORDER)
    if (review.get('independent'),review.get('reviewed_worker'),review.get('reviewed_config'),review.get('reviewed_controller')) != ('PASS',WORKER,CONFIG,CONTROLLER):
        raise RuntimeError('new worker/config/controller independent review required before Session')
    if (authority.get('state') != 'HUMAN_ADOPTED_PARALLEL_ROUTE_IMPLEMENTATION_IN_PROGRESS'
            or authority.get('implementation_scope',{}).get('three_mature_cases') != SCOPE
            or order.get('state') != 'PREPARED_M25_RAW_TRAINING_REFERENCE_PENDING_REVIEW_AND_FIRST_TESTS'
            or (order.get('worker'),order.get('configuration'),order.get('controller')) != (WORKER,CONFIG,CONTROLLER)
            or order.get('authority_scope') != 'three_mature_cases' or read(CONFIG) != worker.binding_definition()):
        raise RuntimeError('adopted mature-case prerequisite authority or actual binding differs')
    accepted = read('logs/stage1b_webtris_t7278_training_boundary_acceptance_20261017_r1.json')
    if (accepted.get('state'),accepted.get('task_id'),accepted.get('original_exit_code')) != ('SCIENTIFICALLY_ACCEPTED_TRAINING_BOUNDARY_ONLY','t7278',0):
        raise RuntimeError('accepted original M25 training boundary required')


def members():
    values=[]
    for path in (WORKER,CONFIG):
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'): ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values).encode('ascii')
    if len(wire)>65536: raise RuntimeError('new source pair exceeds original64KiB delivery')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/replay')
    return json.loads(reply.stdout)


def prepared_record(inventory):
    return dict(state='M25_RAW_REFERENCE_SOURCE_PAIR_INSTALLED_ONLY',snapshot=worker.SNAPSHOT.as_posix(),members=inventory,scientific_execution=False)


def prepare():
    require_reviews(); wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_TWO_MEMBER_INSTALL_ONLY',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'raw-reference installation stdout'),
            access.transport.channel_text(stderr.read(65537),'raw-reference installation stderr'),stdout.channel.recv_exit_status())
        value=retain('installation_result',reply,session.selected_gateway)
        if (value.get('state'),value.get('members'),value.get('first_copy_bytes_compared')) != ('NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',inventory,True):
            raise RuntimeError('new source-pair installation unconfirmed')
    report=prepared_record(inventory);save('prepared',report);return report


def descriptor(node):
    if node not in worker.NODES: raise ValueError('one approved actual CPU node required')
    command=shlex.join(['timeout','300s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),'-B',
        (worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write'])
    return dict(case=worker.CASE,command=command,cwd=worker.ROOT.as_posix(),signature='sensing-compressibility/'+NAME,
        output=(worker.OUTPUT/worker.CASE).as_posix(),node=node,cpu_cores=1,ram_mib=1024,max_auto_retry=0,result_sync=False)


def inputs_for():
    return dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))


def queue_binding(item):
    return dict(signature=item['signature'],cmd=item['command'],cwd=item['cwd'],cpu_cores=1,ram_mb=1024,allowed_nodes=[item['node']],max_auto_retry=0)


def submit(node):
    require_reviews();item=descriptor(node);_,inventory=members()
    if Path(str(BASE)+'.submission_intent.json').exists() or any(row.get('signature')==item['signature'] for row in records.queue_tasks()):
        raise RuntimeError('raw-reference opportunity already consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(item['signature'] in line for line in stream): raise RuntimeError('raw-reference task archived; no replay')
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL)) != prepared_record(inventory):
        raise RuntimeError('confirmed original new source-pair installation required')
    inputs=inputs_for();save('submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_ACTUAL_NODE_ADMISSION'))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),worker.CASE,
            json.dumps(inventory),json.dumps(inputs),'1024',environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
        if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid')) != ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,worker.CASE,1004,1008)
                or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False or facts.get('scientific_execution') is not False
                or facts.get('capacity_reserved') is not False or time.monotonic()-started>120
                or facts.get('runtime') != dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
                or {r.get('role') for r in facts.get('inputs',[])} != set(inputs) or len(facts['inputs'])!=len(inputs)
                or any(r.get('ready') is not True or r.get('path') != inputs[r['role']]['path'] for r in facts['inputs'])):
            raise RuntimeError('actual raw-reference input/runtime/resource admission incomplete')
    save('fresh_workorder',dict(item,captured_epoch=facts['captured_epoch']))
    argv=[records.CLI,'submit','--description','M25 observed original-unit training reference','--cmd',item['command'],
        '--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','1024','--vram','0',
        '--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification','Compute one observed raw-volume mean/count from the accepted M25 training boundary; no fit, validation or future data.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for name in access.PASSWORD_ENVIRONMENTS: environment.pop(name,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole raw-reference CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1: raise RuntimeError('sole raw-reference CLI unconfirmed')
    row=records.exact_queue_records(ids)[ids[0]]
    if any(row.get(k)!=v for k,v in queue_binding(item).items()): raise RuntimeError('actual raw-reference queue binding differs')
    report=dict(item,state='RAW_TRAINING_REFERENCE_SUBMITTED_NOT_ACCEPTED',task_id=ids[0],scientific_acceptance=False)
    save('submission_receipt',report);return report


def terminal_exit_candidate(task):
    return task.get('status') in ('done', 'failed') or (
        task.get('status') == 'running' and task.get('terminal_transition_deferred') is True
        and type(task.get('exit_code')) is int
        and type(task.get('backend_finished_at')) in (int, float) and task['backend_finished_at'] > 0)


def collect():
    require_reviews();receipt=read(Path(str(BASE)+'.submission_receipt.json').relative_to(LOCAL))
    item=descriptor(receipt['node']);task=records.exact_queue_records([receipt['task_id']])[receipt['task_id']]
    if receipt!=dict(item,state='RAW_TRAINING_REFERENCE_SUBMITTED_NOT_ACCEPTED',task_id=receipt['task_id'],scientific_acceptance=False): raise RuntimeError('raw-reference receipt differs')
    if any(task.get(k)!=v for k,v in queue_binding(item).items()): raise RuntimeError('original raw-reference task identity differs')
    if not terminal_exit_candidate(task): return dict(state='RAW_TRAINING_REFERENCE_NOT_TERMINAL_NO_SESSION',task_id=task['id'],status=task.get('status'))
    if (task.get('node')!=item['node'] or type(task.get('exit_code')) is not int or not task.get('exit_status_token')
            or not str(task.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task['id']+'_')
            or task.get('log_path')!='/tmp/sched_'+task['id']+'.log'): raise RuntimeError('original raw-reference exit/token missing')
    wanted=dict(schema=NAME,state='ORIGINAL_UNIT_TRAINING_REFERENCE_PUBLISHED_ONLY',case=worker.CASE,scheduler_task_id=task['id'],node=item['node'],uid=1004,gid=1008)
    save('readback_intent',dict(item,task_id=task['id'],original_exit_path=task['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task['id'],task['exit_status_path'],task['exit_status_token'],
            task['log_path'],item['output'],str(task['exit_code']),json.dumps(wanted),environment={'PYTHONDONTWRITEBYTECODE':'1'})
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(task['id'],item['node'],task['exit_code'],True): raise RuntimeError('original raw-reference terminal binding differs')
    if task['exit_code']:
        save('failure',value);raise RuntimeError('raw-reference original task failed; small log retained')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'): raise RuntimeError('small raw-reference bytes differ')
    original=json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()): raise RuntimeError('original raw-reference summary identity differs')
    destination=LOCAL/('logs/'+NAME+'_originals');destination.mkdir()
    path=destination/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first raw-reference summary copy differs')
    report=dict(state='RAW_TRAINING_REFERENCE_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task['id'],original=path.relative_to(LOCAL).as_posix(),
        original_bytes=len(body),first_copy_bytes_compared=True,original_exit_code=0,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit','collect'));parser.add_argument('--node',choices=worker.NODES)
    args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        if args.phase!='submit' and args.node: raise ValueError('only submission takes an actual node')
        report=prepare() if args.phase=='prepare' else submit(args.node) if args.phase=='submit' else collect();code=0
    except Exception as exc:report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if report.get('state')!='RAW_TRAINING_REFERENCE_NOT_TERMINAL_NO_SESSION':save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
