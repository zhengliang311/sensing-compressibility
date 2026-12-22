"""One new Scheduleurm service bounds 1496 inference from three actual accepted inputs."""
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
import prepare_submit_stage2_epa_join_and_l2_plan_once_20261126_r1 as prior
import stage2_epa_service_bounds_20261213_r1 as worker

LOCAL,access,records,protocol=prior.LOCAL,prior.access,prior.records,prior.protocol
ENV=prior.ENV
NAME=worker.NAME
BASE=LOCAL/'logs'/(NAME+'.dispatch')
WORKER='scripts/revision/'+NAME+'.py';CONFIG='configs/'+NAME+'.json'
ACCEPTANCE='configs/stage2_epa_joint792_inference_20261205_r1.accepted_inputs.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
REVIEW='logs/'+NAME+'_controller_independent_review.json'
TESTS='logs/'+NAME+'_controller_tests.json'
AUTHORITY='logs/'+NAME+'_scope.json'
DESTINATION=LOCAL/'logs'/(NAME+'_originals')
SUBMITTED='EPA_SERVICE_BOUNDS1496_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL='EPA_SERVICE_BOUNDS1496_ORIGINAL_NOT_TERMINAL_NO_SESSION'


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_reviews(read_record=read):
    source=read_record('logs/'+NAME+'_independent_review.json');tests=read_record('logs/'+NAME+'_tests.json')
    review=read_record(REVIEW);tested=read_record(TESTS);authority=read_record(AUTHORITY)
    if ((source.get('independent'),source.get('worker'),source.get('config'))!=('PASS',WORKER,CONFIG)
        or (tests.get('main'),tests.get('python_exit'),tests.get('test_module'))
            !=('PASS',0,'tests.test_stage2_epa_service_bounds_20261213_r1')
        or (review.get('independent'),review.get('reviewed_controller'))!=('PASS',CONTROLLER)
        or (tested.get('main'),tested.get('python_exit'),tested.get('test_module'))
            !=('PASS',0,'tests.test_stage2_epa_service_bounds_controller_20261213_r1')):
        raise RuntimeError('new service bounds worker/config/controller reviews and focused tests required')
    if (authority.get('state'),authority.get('future_read'))!=('EPA_ORIGINAL_PLACEMENT_RMSE_AND_DEGRADATION_ONLY',False):
        raise RuntimeError('current service bounds inference authority required')
    if read_record(CONFIG)!=worker.definition():raise RuntimeError('new frozen service bounds definition differs')


def accepted_bindings(read_record=read,record_exists=None):
    """Read only acceptance metadata; no old predictions or repeated validation."""
    exists=(lambda path:(LOCAL/path).is_file()) if record_exists is None else record_exists
    binding=read_record(ACCEPTANCE);inputs=worker.accepted_binding(binding)
    main=read_record(binding['coverage_main_record']);independent=read_record(binding['coverage_independent_record'])
    if main.get('main')!='PASS' or independent.get('independent')!='PASS':
        raise RuntimeError('three actual input acceptances require main and independent coverage PASS')
    expected={(role,row['task_id'],row['source_directory']) for role,row in inputs.items()}
    rows=main.get('items',[]);ids=independent.get('accepted_task_ids',[])
    if (len(rows)!=3 or {(r['role'],r['task_id'],r['source_directory']) for r in rows}!=expected
        or len(ids)!=3 or set(ids)!={r['task_id'] for r in inputs.values()}):
        raise RuntimeError('three accepted source identities do not match actual coverage')
    if not all(exists(r['acceptance_record']) for r in inputs.values()):
        raise RuntimeError('original normal/L1/L2 acceptance record absent')
    body=(json.dumps(binding,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
    if not 0<len(body)<=32768:raise RuntimeError('small actual input binding exceeds32KiB')
    return binding,body


def members(accepted_body):
    values=[]
    for path in (WORKER,CONFIG):
        body=(LOCAL/path).read_bytes()
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    values.append(dict(name='accepted_inputs.json',bytes=len(accepted_body),body_b64=base64.b64encode(accepted_body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('three new source/input members exceed original64KiB wire')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,reply,gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request failed/incomplete; stop all later remote/CLI, no replay')
    return json.loads(reply.stdout)


def install():
    require_reviews();_,body=accepted_bindings();wire,inventory=members(body)
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_SERVICE_BOUNDS1496_SOURCE_INSTALL',members=inventory,scientific_execution=False))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,str(worker.SNAPSHOT),json.dumps([r['name'] for r in inventory]),
            str(worker.OUTPUT),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'new service bounds install stdout'),
            access.transport.channel_text(stderr.read(65537),'new service bounds install stderr'),stdout.channel.recv_exit_status())
        result=retain('installation_result',reply,session.selected_gateway)
    if result!=prior.retained.prepared(inventory):raise RuntimeError('exclusive service bounds source installation unconfirmed')
    save('prepared',result);return result


def descriptor(node):
    if node not in worker.NODES:raise ValueError('one approved CPU node required')
    if worker.specification()['resources']!=dict(cpu_cores=1,ram_mib=4096,timeout_seconds=3600):
        raise RuntimeError('fixed service bounds inference resource scope differs')
    cmd=shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],str(worker.PYTHON),'-B',
        str(worker.SNAPSHOT/(NAME+'.py')),'--write'])
    return dict(case='two_cases',node=node,output=str(worker.OUTPUT),cmd=cmd,cwd=str(worker.ROOT),
        signature='sensing-compressibility/'+NAME,cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def required_inputs():
    return dict(worker.source_inputs(),runtime=dict(path=str(worker.PYTHON),kind='runtime'),
        mathematical_core=dict(path=str(worker.MATH_PATH),kind='source',max_bytes=65536),
        accepted_binding=dict(path=str(worker.SNAPSHOT/'accepted_inputs.json'),kind='json',max_bytes=32768))


def submit(node):
    require_reviews();_,body=accepted_bindings();item=descriptor(node);_,inventory=members(body)
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('new service bounds submission opportunity consumed')
    prior.no_existing(item)
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=prior.retained.prepared(inventory):
        raise RuntimeError('original exclusive three-member installation required')
    inputs=required_inputs();save('submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_SERVICE_BOUNDS_ADMISSION'))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(prior.retained.NODE,node,str(worker.SNAPSHOT),item['output'],str(worker.PYTHON),
            item['case'],json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))
        !=('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,'two_cases',1004,1008)
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or facts.get('source_bindings')!=worker.source_bindings_expected() or facts.get('resource_ready') is not True
        or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
        or not 0<=time.monotonic()-started<=120
        or len(facts.get('inputs',[]))!=len(inputs)
        or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}):
        raise RuntimeError('new service bounds source/runtime/input/live-resource admission incomplete')
    prior.no_existing(item)
    save('fresh_admission',dict(item,captured_epoch=facts['captured_epoch'],input_count=len(inputs),capacity_reserved=False,
        final_resource_admission='unchanged_Scheduleurm_live_claim_headroom_node_policy'))
    argv=[records.CLI,'submit','--description','EPA accepted two-case service bounds 1496 paired inference','--cmd',item['cmd'],'--cwd',item['cwd'],
        '--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','4096','--vram','0',
        '--max-auto-retry','0','--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none',
        '--allowed-node',node,'--allow-cpu-training','--cpu-training-justification',
        'Fixed service bounds 1496 inference from three accepted daily-statistic inputs only; no prediction, training or future.']
    environment=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:environment.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=environment,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('new service bounds CLI uncertain; no later request/replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('new service bounds original submission unconfirmed; no replay')
    task=found[0];prior.retained.check_row(records.exact_queue_records([task])[task],item,task)
    result=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save('receipt',result);return result


def collect():
    require_reviews()
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():raise RuntimeError('original small collection consumed')
    receipt=read(Path(str(BASE)+'.receipt.json').relative_to(LOCAL));task=receipt['task_id'];item=descriptor(receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):raise RuntimeError('original service bounds receipt differs')
    row=records.exact_queue_records([task])[task];prior.retained.check_row(row,item,task)
    if not prior.retained.terminal_row(row):return dict(state=NOT_TERMINAL,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
        or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
        or row.get('log_path')!='/tmp/sched_'+task+'.log'):raise RuntimeError('original service bounds terminal identity incomplete')
    wanted=dict(worker.specification()['expected_complete'],scheduler_task_id=task,node=item['node'],uid=1004,gid=1008)
    save('readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if ((value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))
        !=(task,item['node'],row['exit_code'],True)):raise RuntimeError('original service bounds exit binding differs')
    if row['exit_code']:raise RuntimeError('original service bounds compute failure retained; no replay')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original service bounds small-summary path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('original service bounds small-summary size differs')
    summary=json.loads(body)
    if any(type(summary.get(k)) is not type(v) or summary[k]!=v for k,v in wanted.items()):raise RuntimeError('original service bounds summary identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);target=DESTINATION/'complete.json'
    with target.open('xb') as stream:stream.write(body)
    if target.read_bytes()!=body:raise RuntimeError('first original service bounds small-copy differs')
    result=dict(state='FIRST_ORIGINAL_SERVICE_BOUNDS1496_SMALL_COPIED_PENDING_ACCEPTANCE',task_id=task,node=item['node'],
        original=target.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,
        original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',result);return result


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('install','submit','collect'))
    parser.add_argument('--node',choices=worker.NODES);args=parser.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve() or (args.phase=='submit')!=(args.node is not None):
            raise ValueError('canonical cwd; only submit requires node')
        result=install() if args.phase=='install' else submit(args.node) if args.phase=='submit' else collect();code=0
    except Exception as exc:
        result=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    if result.get('state')!=NOT_TERMINAL:save(args.phase+'.disposition',result)
    print(json.dumps(result,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
