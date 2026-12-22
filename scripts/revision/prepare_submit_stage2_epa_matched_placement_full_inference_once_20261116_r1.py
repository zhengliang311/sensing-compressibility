"""One original EPA full-panel inference; no scoring, retry or automatic sync."""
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
import prepare_submit_stage2_epa_matched_placement_random_once_20261115_r1 as reservations
import stage2_epa_matched_placement_full_inference_20261116_r1 as worker

LOCAL,access,records=protocol.LOCAL,protocol.access,protocol.records
NAME=worker.NAME
BASE=LOCAL/('logs/'+NAME+'.dispatch')
CONTROLLER='scripts/revision/'+Path(__file__).name
FILES=('scripts/revision/'+NAME+'.py','configs/'+NAME+'.json')
REVIEW='logs/'+NAME+'_controller_independent_review.json'
SOURCE_REVIEW='logs/'+NAME+'_source_independent_review.json'
FIRST='logs/'+NAME+'_FIRST.json'
ENV=dict(protocol.ENV,PYTHONNOUSERSITE='1')
CHAIN=(
    ('stage2_epa_matched_placement_pilot_verification_20261115_r1','EPA_MATCHED_PLACEMENT_BOTH_PILOTS_ACCEPTED_FOR_RANDOM_SCORING_ONLY',['t30957','t30958']),
    ('stage2_epa_matched_placement_random_first_wave_verification_20261115_r1','EPA_MATCHED_PLACEMENT_RANDOM_FIRST_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',['t30959','t30960','t30961','t30962']),
    ('stage2_epa_matched_placement_random_second_wave_verification_20261115_r1','EPA_MATCHED_PLACEMENT_RANDOM_SECOND_WAVE_ACCEPTED_FOR_CONTINUATION_ONLY',['t30963','t30964','t30965']),
    ('stage2_epa_matched_placement_random_remaining_batch1_verification_20261115_r1','EPA_MATCHED_PLACEMENT_RANDOM_REMAINING_BATCH1_ACCEPTED_FOR_CONTINUATION_ONLY',['t30966','t30967','t30968','t30969']),
    ('stage2_epa_matched_placement_random_remaining_batch2_verification_20261115_r1','EPA_MATCHED_PLACEMENT_RANDOM_REMAINING_BATCH2_ACCEPTED_FOR_CONTINUATION_ONLY',['t30970','t30971','t30972','t30973']),
    ('stage2_epa_matched_placement_random_final3_verification_20261116_r1','EPA_MATCHED_PLACEMENT_RANDOM_FINAL3_ACCEPTED_FOR_FULL_PANEL_MERGE_ONLY',['t30974','t30975','t30976']))
NODE=protocol.NODE.replace('worker.binding_definition()','worker.definition()').replace(
    "if hasattr(worker,'load_math'):worker.load_math()",'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'source_bindings=source_bindings,arrays_read=False,scientific_execution=False,capacity_reserved=False)')


def read(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require_reviews():
    source,review=read(SOURCE_REVIEW),read(REVIEW)
    if (source.get('independent')!='PASS_LOCAL_FULL_PANEL_MERGE_AND_FROZEN_PAIRED_INFERENCE_SOURCE_ONLY'
            or source.get('worker')!=FILES[0] or source.get('config')!=FILES[1]
            or review.get('independent')!='PASS_ONE_FULL_PANEL_INFERENCE_CONTROLLER_ONLY'
            or review.get('reviewed_controller')!=CONTROLLER or review.get('reviewed_worker')!=FILES[0]
            or review.get('reviewed_config')!=FILES[1]):
        raise RuntimeError('actual full-family source and controller independent review required')
    first=read(FIRST)
    if (first.get('state')!='PASS_NEW_SYNTHETIC_FULL_FAMILY_INTEGRATION_ONLY' or first.get('python_exit')!=0
            or read(FILES[1])!=worker.definition()):
        raise RuntimeError('new full-path tests or exact worker/config binding absent')
    observed=[]
    for stem,state,tasks in CHAIN:
        accepted=read('logs/'+stem+'.accepted.json')
        actual=accepted.get('task_ids') if stem!=CHAIN[0][0] else list(accepted.get('case_tasks',{}).values())
        if (accepted.get('state')!=state or sorted(actual or [])!=tasks
                or any(accepted.get(k) is not True for k in ('first_copy_bytes_verified','common_raw_mask_verified','alias_owners_verified'))
                or accepted.get('future_read') is not False):
            raise RuntimeError('all twenty original scoring outputs must be accepted before this task: '+stem)
        if stem==CHAIN[-1][0] and any(accepted.get(k) is not False for k in ('settled_loss_arrays_read','scientific_inference_performed')):
            raise RuntimeError('final-three verification scope differs')
        observed.extend(tasks)
    if sorted(observed)!=sorted(t for groups in worker.TASKS.values() for t,n in groups.values()):
        raise RuntimeError('accepted panel differs from the twenty bound originals')
    primary=read('logs/stage2_epa_88101_validation_daily_statistics_terminal_acceptance_20261110_r2.json')
    if (primary.get('state')!='ACCEPTED_DAILY_SUFFICIENT_STATISTICS_ONLY' or primary.get('main')!='PASS'
            or primary.get('task_id')!='t30919' or primary.get('original_exit_code')!=0
            or primary.get('original_exit_token_matches') is not True):
        raise RuntimeError('accepted original primary daily source missing')
    independent=read(primary['independent'])
    if independent.get('independent')!='PASS' or independent.get('task_id')!='t30919' or independent.get('original')!=primary.get('original'):
        raise RuntimeError('original primary independent acceptance differs')


def members():
    values=[]
    for path in FILES:
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'):ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('worker/config pair exceeds original installer bound')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label,result,gateway):
    save(label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/replay')
    return json.loads(result.stdout)


def prepared(inventory):
    return dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',members=inventory,
        first_copy_bytes_compared=True,scientific_execution=False)


def prepare():
    require_reviews();wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_FULL_INFERENCE_PAIR_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        result=access.transport.Result(access.transport.channel_text(stdout.read(65537),'full inference install stdout'),
            access.transport.channel_text(stderr.read(65537),'full inference install stderr'),stdout.channel.recv_exit_status())
        report=retain('installation_result',result,session.selected_gateway)
    if report!=prepared(inventory):raise RuntimeError('exclusive new source pair installation unconfirmed')
    save('prepared',report);return report


def descriptor(node):
    if node not in worker.NODES:raise ValueError('approved CPU node required')
    command=shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write'])
    return dict(node=node,case=worker.CASE,cmd=command,cwd=worker.ROOT.as_posix(),
        output=worker.specification()['output'],signature='sensing-compressibility/'+NAME+'/'+worker.CASE,
        cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def pending_reservations(item,rows):
    if any(r.get('signature')==item['signature'] for r in rows):raise RuntimeError('inference signature already created')
    same=[r for r in rows if reservations.pending_on_node(r,item['node'])];cpu=ram=0
    for row in same:
        cores,memory=row.get('cpu_cores'),row.get('ram_mb')
        if type(cores) not in (int,float) or cores<0 or type(memory) not in (int,float) or memory<0:
            raise RuntimeError('current peer resource reservation unobserved')
        cpu+=cores;ram+=memory
    return dict(same_node_task_ids=[r.get('id') for r in same],pending_reserved_cpu=cpu,pending_reserved_ram_mib=ram)


def required_inputs():
    required=dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    required.update({'source_'+k:dict(path=p.as_posix(),max_bytes=65536) for k,p in worker.SOURCES.items()})
    return required


def submit(node):
    require_reviews();item=descriptor(node)
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('sole inference opportunity consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):raise RuntimeError('inference signature already archived')
    before=pending_reservations(item,records.queue_tasks());_,inventory=members()
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=prepared(inventory):
        raise RuntimeError('actual exclusive worker/config installation required')
    required=required_inputs()
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_ONE_FULL_INFERENCE_ADMISSION',queue_before=before))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            worker.CASE,json.dumps(inventory),json.dumps(required),'4096',environment=ENV)
        facts=retain('visibility',session.node(node,command,timeout=45),session.selected_gateway)
    after=pending_reservations(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,worker.CASE,1004,1008)
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=dict(numpy='2.1.3',**{k:p.as_posix() for k,p in worker.SOURCES.items()})
            or not 0<=time.monotonic()-started<=120 or len(facts.get('inputs',[]))!=len(required)
            or {r.get('role'):r.get('path') for r in facts['inputs'] if r.get('ready') is True}!={k:v['path'] for k,v in required.items()}):
        raise RuntimeError('fresh full-panel source/input/runtime/resource admission incomplete')
    if (facts['mem_available_kib']<(after['pending_reserved_ram_mib']+4096)*1024
            or facts['affinity_cpu_count']<after['pending_reserved_cpu']+1):
        raise RuntimeError('current peer reservations plus inference exceed measured resources')
    save('fresh_workorder',dict(item,queue_before=before,queue_after=after,input_roles=len(required),
        captured_epoch=facts['captured_epoch'],mem_available_kib=facts['mem_available_kib'],
        affinity_cpu_count=facts['affinity_cpu_count'],load1m=facts['load1m']))
    argv=[records.CLI,'submit','--description','EPA full frozen placement family paired inference',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training',
        '--cpu-training-justification','One fixed9999-replicate paired inference over accepted daily losses; no training, scoring, future data or budget selection.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS:env.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save('submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole inference CLI uncertain; no replay') from error
    save('submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    tasks=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(tasks)!=1:raise RuntimeError('sole inference CLI unconfirmed; no replay')
    row=records.exact_queue_records(tasks)[tasks[0]]
    if any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('original inference queue identity differs')
    receipt=dict(item,state='FULL_PANEL_INFERENCE_SUBMITTED_NOT_ACCEPTED',task_id=tasks[0],result_sync=False,scientific_acceptance=False)
    save('submission_receipt',receipt);return receipt


def collect():
    require_reviews();destination=LOCAL/'logs'/(NAME+'_originals')
    if Path(str(BASE)+'.readback_intent.json').exists() or destination.exists():raise RuntimeError('original inference collection consumed')
    receipt=read(Path(str(BASE)+'.submission_receipt.json').relative_to(LOCAL));item=descriptor(receipt['node'])
    task=receipt['task_id'];row=records.exact_queue_records([task])[task]
    if (receipt!=dict(item,state='FULL_PANEL_INFERENCE_SUBMITTED_NOT_ACCEPTED',task_id=task,result_sync=False,scientific_acceptance=False)
            or row.get('id')!=task or any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry'))):
        raise RuntimeError('original inference receipt/task differs')
    terminal=row.get('status') in ('done','failed') or (row.get('status')=='running'
        and row.get('terminal_transition_deferred') is True and type(row.get('exit_code')) is int and (row.get('backend_finished_at') or 0)>0)
    if not terminal:return dict(state='FULL_INFERENCE_NOT_TERMINAL_NO_SESSION',task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('original inference terminal node/token/paths missing')
    wanted=dict(schema=NAME,state=worker.STATE,scheduler_task_id=task,node=item['node'],uid=1004,gid=1008,output=item['output'])
    save('readback_intent',dict(item,task_id=task,original_exit_path=row['exit_status_path'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        value=retain('readback_result',session.node(item['node'],command,timeout=35),session.selected_gateway)
    if (value.get('task_id'),value.get('node'),value.get('original_exit_code'),value.get('original_exit_token_matches'))!=(task,item['node'],row['exit_code'],True):
        raise RuntimeError('original inference exit/token/result differs')
    if row['exit_code']:
        if value.get('state')!='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY':raise RuntimeError('original failure log disposition differs')
        save('failure',value);raise RuntimeError('original inference failure retained; stop run')
    if value.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or value.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original inference small summary path differs')
    body=base64.b64decode(value['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=value.get('bytes'):raise RuntimeError('original inference small summary byte count differs')
    original=json.loads(body)
    if any(type(original.get(k)) is not type(v) or original[k]!=v for k,v in wanted.items()):raise RuntimeError('original inference summary identity differs')
    destination.mkdir(parents=True,exist_ok=False);path=destination/'complete.json'
    with path.open('xb') as stream:stream.write(body)
    if path.read_bytes()!=body:raise RuntimeError('first original inference copy differs')
    report=dict(state='FULL_INFERENCE_FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',task_id=task,original=path.relative_to(LOCAL).as_posix(),
        original_bytes=len(body),first_copy_bytes_compared=True,original_exit_code=0,original_exit_token_matches=True,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('phase',choices=('prepare','submit','collect'))
    parser.add_argument('--node',choices=worker.NODES);args=parser.parse_args(argv)
    if (args.node is not None)!=(args.phase=='submit'):parser.error('only submit requires an explicit node')
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        report=prepare() if args.phase=='prepare' else submit(args.node) if args.phase=='submit' else collect();code=0
    except Exception as error:report=dict(state='HOLD_STOP_RUN_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(error).__name__,error=str(error))
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True,allow_nan=False));return code


if __name__=='__main__':raise SystemExit(main())
