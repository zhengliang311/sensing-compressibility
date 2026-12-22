"""One adopted EPA L1/63 fault pilot: install, admit, submit once, collect originals."""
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
import stage2_epa_persistent_fault_pilot_20261125_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / 'logs' / (NAME + '.pilot.dispatch')
DESTINATION = LOCAL / 'logs' / (NAME + '_pilot_originals') / 'L1__full_training' / 'k0063'
WORKER, CONFIG = 'scripts/revision/'+NAME+'.py', 'configs/'+NAME+'.json'
HELPER = 'scripts/revision/'+worker.HELPER+'.py'
CONTROLLER = 'scripts/revision/'+Path(__file__).name
WORKER_REVIEW = 'logs/'+NAME+'_independent_review.json'
REVIEW = 'logs/stage2_epa_persistent_fault_pilot_20261125_r1_controller_independent_review.json'
AUTHORITY = 'logs/stage2_epa_service_fault_protocol_adoption_20261125_r1.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
SUBMITTED = 'EPA_L1_K63_FAULT_PILOT_SUBMITTED_NOT_ACCEPTED'

# Consume only static protocols, not an old actual prepare/submit/collect entry.
# EPA uses definition(), has no load_math(), and needs its new helper beside it.
_IMPORT = "if hasattr(worker,'load_math'):worker.load_math()"
_CHECK_AND_LOAD = """loaded=worker.modules(production=True)
if set(loaded)!={'files','service','scoring','daily','fault'}:raise RuntimeError('EPA fixed imported-source roles differ')
source_bindings={role:str(pathlib.Path(module.__file__).resolve()) for role,module in loaded.items()}"""
if protocol.NODE.count(_IMPORT)!=1 or protocol.NODE.count('worker.binding_definition()')!=1:
    raise RuntimeError('original visibility import boundary changed; review this consumer')
NODE = protocol.NODE.replace(
    "ram=int(sys.argv[8])", "ram=int(sys.argv[8]);sys.path.insert(0,str(snapshot))"
).replace('worker.binding_definition()', 'worker.definition()').replace(_IMPORT,_CHECK_AND_LOAD).replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(f'{BASE}.{label}.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_reviews(read_record=read):
    source,controller,authority = (read_record(p) for p in (WORKER_REVIEW,REVIEW,AUTHORITY))
    if ((source.get('independent'),source.get('reviewed_worker'),source.get('reviewed_config'),source.get('reviewed_helper'))
            != ('PASS',WORKER,CONFIG,HELPER)
            or (controller.get('independent'),controller.get('reviewed_controller')) != ('PASS',CONTROLLER)):
        raise RuntimeError('EPA worker/config/helper and new pilot controller reviews required')
    pilot=authority.get('first_pilot',{})
    if ((authority.get('state'),authority.get('remaining_blocks_released'),authority.get('future_read')) !=
            ('HUMAN_ADOPTED_RESEARCH_FAULT_FIRST_PILOT_ONLY',False,False)
            or (pilot.get('case'),pilot.get('original_budget'),pilot.get('methods'),pilot.get('families'),
                pilot.get('random_replicate'),pilot.get('nominal_positive_percents'),pilot.get('failed_counts')) !=
            ('L1__full_training',63,['sample_lmmse','tikhonov'],['uniform_random_fixed_count','highest_training_leverage'],
                0,[5,10,20,30],[4,7,13,19])):
        raise RuntimeError('adopted EPA L1/63 first pilot only required')
    if read_record(CONFIG) != worker.definition():
        raise RuntimeError('reviewed original EPA pilot configuration differs')


def members():
    values=[]
    for name in (WORKER,CONFIG,HELPER):
        body=(LOCAL/name).read_bytes()
        if name.endswith('.py'):ast.parse(body,filename=name,feature_version=(3,10))
        values.append(dict(name=Path(name).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('new EPA source triple exceeds original installer bound')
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
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_EPA_L1_K63_FAULT_PILOT_SOURCE_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'EPA L1 k63 fault pilot install stdout'),
            access.transport.channel_text(stderr.read(65537),'EPA L1 k63 fault pilot install stderr'),stdout.channel.recv_exit_status())
        report=retain('installation_result',reply,session.selected_gateway)
    if report!=prepared(inventory):raise RuntimeError('exclusive EPA L1 k63 fault pilot worker/config installation unconfirmed')
    save('prepared',report);return report


def descriptor(node):
    if node not in worker.NODES:raise ValueError('one original approved CPU node required')
    definition=worker.definition();resources=definition['execution']
    if (definition['case'],definition['original_budget'],resources['cpu_cores'],resources['ram_mib'],resources['timeout_seconds']) != (
            'L1__full_training',63,1,4096,14400):
        raise RuntimeError('fixed first-pilot scope/allocation differs')
    command=shlex.join(['timeout','14400s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write'])
    return dict(node=node,case=worker.CASE,original_budget=worker.BUDGET,cmd=command,cwd=worker.ROOT.as_posix(),
        output=worker.RESULT.as_posix(),signature='sensing-compressibility/'+NAME+'/L1__full_training/k0063',
        cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def required_inputs():
    return dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))


def expected_sources():
    result={role:(worker.SERVICE_SNAPSHOT/'scripts/revision'/(name+'.py')).as_posix()
        for role,name in worker.MODULE_NAMES.items()}
    result.update(daily=worker.DAILY_SOURCE.as_posix(),fault=(worker.SNAPSHOT/(worker.HELPER+'.py')).as_posix())
    return result


def queue_audit(item,rows):
    """Audit placement and duplicate identity; do not infer node reservations.

    An allowed node is eligibility, not a reservation. Live MemAvailable already
    reflects resident workloads; original Scheduleurm owns remaining admission,
    headroom and launch claims.
    """
    if any(r.get('signature')==item['signature'] for r in rows):raise RuntimeError('EPA L1 k63 fault pilot original identity already exists')
    active=[r for r in rows if r.get('status') not in ('done','failed','cancelled')]
    return dict(target_node_bound_task_ids=[r.get('id') for r in active if r.get('node')==item['node']],
        unassigned_eligible_task_ids=[r.get('id') for r in active if not r.get('node') and item['node'] in (r.get('allowed_nodes') or [])],
        resource_admission='original_scheduleurm_live_gate_headroom_and_claims',capacity_reserved=False)


def check_row(row,item,task_id):
    if row.get('id')!=task_id or any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('original EPA L1 k63 fault pilot queue identity/resources differ')


def submit(node):
    require_reviews();item=descriptor(node);_,inventory=members()
    if Path(f'{BASE}.submission_intent.json').exists():raise RuntimeError('EPA L1 k63 fault pilot sole actual opportunity consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):raise RuntimeError('EPA L1 k63 fault pilot identity archived; no replay')
    before=queue_audit(item,records.queue_tasks())
    if read(Path(f'{BASE}.prepared.json').relative_to(LOCAL))!=prepared(inventory):
        raise RuntimeError('new EPA source installation not confirmed')
    inputs=required_inputs()
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_SOLE_EPA_L1_K63_FAULT_PILOT_NODE_ADMISSION',queue_before=before))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.CASE,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    after=queue_audit(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,'L1__full_training',1004,1008)
            or facts.get('runtime') != dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings') != expected_sources() or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or not 0<=time.monotonic()-started<=120 or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}):
        raise RuntimeError('fresh EPA L1 k63 fault pilot input/source/runtime/resource admission incomplete')
    save('fresh_admission',dict(item,queue_before=before,queue_after=after,input_count=len(inputs),
        stage='SOURCE_RUNTIME_VISIBILITY_AND_BASIC_LIVE_CHECK_NOT_CAPACITY_RESERVATION',
        final_resource_admission='original_scheduleurm_live_gate_headroom_and_claims',
        **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    # The existing CLI exposes zero retries, no staging/sync and node restriction.
    argv=[records.CLI,'submit','--description','EPA original L1 k63 persistent-fault first pilot',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification',
        'Only adopted EPA L1 k63 persistent-loss pilot: original fits, lambda and placement; random00 and training leverage; validation2022 only; no future or normal prediction recomputation.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole EPA L1 k63 fault pilot CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    found=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(found)!=1:
        raise RuntimeError('sole EPA L1 k63 fault pilot submit outcome unconfirmed; no replay')
    task_id=found[0];check_row(records.exact_queue_records([task_id])[task_id],item,task_id)
    receipt=dict(item,state=SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False)
    save('receipt',receipt);return receipt


def expected_complete(task_id,node):
    return dict(schema=NAME,state=worker.STATE,case=worker.CASE,original_budget=worker.BUDGET,
        scheduler_task_id=task_id,node=node,uid=1004,gid=1008,coordinates=16,daily_columns=32,scenarios=8,
        fixed_sentinel_count=13,original_calibration_task='t30696',normal_daily_task='t30919',
        normal_prediction_recomputed=False,truth_counts_exactly_equal_to_original_daily=True,
        training_or_lambda_refit=False,remaining_blocks_released=False,formal_inference_or_selection=False,future_read=False)


def collect():
    require_reviews()
    if Path(f'{BASE}.readback_intent.json').exists() or DESTINATION.exists():
        raise RuntimeError('EPA L1 k63 fault pilot original small collection consumed')
    receipt=read(Path(f'{BASE}.receipt.json').relative_to(LOCAL));task_id=receipt['task_id'];item=descriptor(receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task_id,result_sync=False,scientific_acceptance=False):
        raise RuntimeError('original EPA L1 k63 fault pilot receipt differs')
    row=records.exact_queue_records([task_id])[task_id];check_row(row,item,task_id)
    deferred_terminal=(row.get('status')=='running' and row.get('terminal_transition_deferred') is True
        and type(row.get('backend_finished_at')) in (int,float) and row['backend_finished_at']>0
        and type(row.get('exit_code')) is int)
    if row.get('status') not in ('done','failed') and not deferred_terminal:
        return dict(state='EPA_L1_K63_FAULT_PILOT_NOT_TERMINAL_NO_SESSION',task_id=task_id,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task_id+'_')
            or row.get('log_path')!='/tmp/sched_'+task_id+'.log'):
        raise RuntimeError('EPA L1 k63 fault pilot original terminal exit/token/log missing')
    wanted=expected_complete(task_id,item['node'])
    save('readback_intent',dict(task_id=task_id,node=item['node'],original_exit_path=row['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task_id,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        result=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (result.get('task_id'),result.get('node'),result.get('original_exit_code'),result.get('original_exit_token_matches')) != (
            task_id,item['node'],row['exit_code'],True):raise RuntimeError('original EPA L1 k63 fault pilot exit binding differs')
    if row['exit_code']:
        raise RuntimeError('original EPA L1 k63 fault pilot task failed; bounded log retained, no replay')
    if result.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original EPA L1 k63 fault pilot small report path differs')
    body=base64.b64decode(result['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=result.get('bytes'):raise RuntimeError('EPA L1 k63 fault pilot small bytes differ')
    original=json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()):
        raise RuntimeError('original EPA L1 k63 fault pilot small report identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);path=DESTINATION/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first EPA L1 k63 fault pilot small copy differs')
    report=dict(state='EPA_L1_K63_FAULT_PILOT_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task_id,node=item['node'],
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
    if report.get('state')!='EPA_L1_K63_FAULT_PILOT_NOT_TERMINAL_NO_SESSION':save(args.phase+'.disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
