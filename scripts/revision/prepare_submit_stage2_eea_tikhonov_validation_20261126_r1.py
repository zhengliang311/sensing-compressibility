"""New EEA fixed-lambda k3 validation pilot; no old actual entry is invoked."""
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
import stage2_eea_tikhonov_validation_20261126_r1 as worker

LOCAL,access,records=protocol.LOCAL,protocol.access,protocol.records
NAME=worker.NAME
BASE=LOCAL/'logs'/(NAME+'.pilot')
DESTINATION=LOCAL/'logs'/(NAME+'_originals')/'k0003'
WORKER,CONFIG='scripts/revision/'+NAME+'.py','configs/'+NAME+'.json'
DESIGN='configs/stage2_eea_decoder_comparison_20261126_r1.json'
CONTROLLER='scripts/revision/'+Path(__file__).name
REVIEW='logs/'+NAME+'_controller_independent_review.json'
WORKER_REVIEW='logs/'+NAME+'_independent_review.json'
AUTHORITY='logs/'+NAME+'_authority.json'
NEW_MAIN='logs/sensing_eea_epa_progress_20261126_r1.json'
NEW_INDEPENDENT='logs/stage2_eea_remaining_seven_calibration_independent_review_20261126_r1.json'
ENV=dict(protocol.ENV,PYTHONNOUSERSITE='1')
SUBMITTED='EEA_FIXED_LAMBDA_K3_VALIDATION_SUBMITTED_NOT_ACCEPTED'
NOT_TERMINAL='EEA_FIXED_LAMBDA_K3_NOT_TERMINAL_NO_SESSION'
NODE=protocol.NODE.replace("if hasattr(worker,'load_math'):worker.load_math()",'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'arrays_read=False,scientific_execution=False,capacity_reserved=False,source_bindings=source_bindings)')


def read(path):return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,allow_nan=False);f.write('\n')


def accepted_parameters(read_record=read):
    for i,b in enumerate(worker.BUDGETS[:5]):
        path=('logs/stage2_eea_train_only_tikhonov_calibration_20261125_r1_k3.accepted.json' if b==3 else
            'logs/stage2_eea_remaining_calibration_20261125_r1.k%04d.accepted.json'%b)
        r=read_record(path);main='PASS_K3_TRAIN_ONLY_CALIBRATION' if b==3 else 'PASS_ORIGINAL_REMAINING_TRAIN_ONLY_CALIBRATION'
        if (r.get('independent'),r.get('main_review'),r.get('case'),r.get('budget'),r.get('task_id'),r.get('selected_lambda'))!=(
                'PASS',main,worker.CASE,b,worker.CALIBRATION_TASKS[i],0.0001):raise RuntimeError('prior accepted own-budget parameter missing')
    main,ind=read_record(NEW_MAIN),read_record(NEW_INDEPENDENT)
    expected={str(b):t for b,t in zip(worker.BUDGETS[5:],worker.CALIBRATION_TASKS[5:])}
    if (main.get('eea',{}).get('main_review')!='PASS_SEVEN_ORIGINAL_TRAIN_ONLY_CALIBRATION_RESULTS'
            or main['eea'].get('new_budget_tasks')!=expected or main['eea'].get('independent_review')!=NEW_INDEPENDENT
            or ind.get('independent')!='PASS_SEVEN_ORIGINAL_TRAIN_ONLY_CALIBRATION_RESULTS'
            or [(r.get('budget'),r.get('task_id'),r.get('selected_lambda')) for r in ind.get('tasks',[])]!=
               [(b,t,0.0001) for b,t in zip(worker.BUDGETS[5:],worker.CALIBRATION_TASKS[5:])]):
        raise RuntimeError('remaining accepted own-budget parameter table missing')
    return worker.binding_definition()['budget_parameters']


def require_reviews(read_record=read):
    r,c,a=(read_record(p) for p in (WORKER_REVIEW,REVIEW,AUTHORITY))
    if ((r.get('independent'),r.get('reviewed_worker'),r.get('reviewed_config'),r.get('reviewed_design'))!=('PASS',WORKER,CONFIG,DESIGN)
            or (c.get('independent'),c.get('reviewed_controller'))!=('PASS',CONTROLLER)):
        raise RuntimeError('new EEA worker/design/controller independent reviews required')
    if (a.get('state'),a.get('case'),a.get('budget'),a.get('remaining_budgets_released'),a.get('future_read'),a.get('sample_prediction_recomputed'))!=(
            'HUMAN_AUTHORIZED_EEA_FIXED_LAMBDA_VALIDATION_PILOT',worker.CASE,3,False,False,False):raise RuntimeError('fixed k3-only authority required')
    if read_record(CONFIG)!=worker.binding_definition():raise RuntimeError('new fixed validation config differs')
    d=read_record(DESIGN)
    if (d.get('case'),d.get('methods'),d.get('budgets'),d.get('views'),d.get('contrast_count'),d.get('block_days'),d.get('replicates'),
            d.get('seed'),d.get('critical_order_one_based'),d.get('future_read'),d.get('sample_prediction_recomputed'),d.get('inference_executed'))!=(
            worker.CASE,['sample_lmmse','tikhonov'],list(worker.BUDGETS),list(worker.VIEWS),24,14,9999,20261120,9500,False,False,False):
        raise RuntimeError('frozen EEA decoder comparison differs')
    return accepted_parameters(read_record)


def members():
    entries=[]
    for path in (WORKER,CONFIG):
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'):ast.parse(body,filename=path,feature_version=(3,10))
        entries.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(entries,separators=(',',':')).encode('ascii')
    if len(wire)>65536:raise RuntimeError('source pair exceeds original installer bound')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in entries]


def retain(label,result,gateway):
    save(label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later remote/CLI/reconnect/replay')
    return json.loads(result.stdout)


def prepared(inventory):return dict(state='NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY',members=inventory,first_copy_bytes_compared=True,scientific_execution=False)


def prepare():
    require_reviews();wire,inventory=members()
    save('installation_intent',dict(state='CONSUMED_BEFORE_NEW_VALIDATION_SOURCE_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(cmd,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'EEA install stdout'),
            access.transport.channel_text(stderr.read(65537),'EEA install stderr'),stdout.channel.recv_exit_status())
        result=retain('installation_result',reply,session.selected_gateway)
    if result!=prepared(inventory):raise RuntimeError('new exclusive source installation unconfirmed')
    save('prepared',result);return result


def descriptor(node):
    if node not in worker.NODES:raise ValueError('original approved node required')
    command=shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),'-B',
        (worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--budget','3','--write'])
    return dict(case=worker.CASE,budget=3,node=node,cmd=command,cwd=worker.ROOT.as_posix(),output=worker.specification(3)['output'],
        signature='sensing-compressibility/'+NAME+'/eea_l0/k0003',cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def no_existing_task(item):
    if any(r.get('signature')==item['signature'] for r in records.queue_tasks()):raise RuntimeError('current original task already exists')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as f:
            if any(item['signature'] in line and json.loads(line).get('signature')==item['signature'] for line in f):
                raise RuntimeError('archived original task already exists')


def check_row(row,item,task):
    if row.get('id')!=task or any(row.get(k)!=item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')):
        raise RuntimeError('original task identity/resources differ')


def submit(node):
    parameters=require_reviews();item=descriptor(node);_,inventory=members()
    if Path(str(BASE)+'.submission_intent.json').exists():raise RuntimeError('sole pilot actual opportunity consumed')
    no_existing_task(item)
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=prepared(inventory):raise RuntimeError('original new installation unconfirmed')
    inputs=dict(worker.source_inputs(3),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save('submission_intent',dict(item,state='CONSUMED_BEFORE_NEW_K3_VALIDATION_ADMISSION',parameters=parameters))
    started=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),worker.CASE,
            json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain('visibility',session.node(node,cmd,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=(
            'NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,worker.CASE,1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=worker.source_bindings_expected() or facts.get('resource_ready') is not True
            or any(facts.get(k) is not False for k in ('arrays_read','scientific_execution','capacity_reserved'))
            or len(facts.get('inputs',[]))!=len(inputs) or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!=
                {k:r['path'] for k,r in inputs.items()}
            or facts['mem_available_kib']<4096*1024 or facts['affinity_cpu_count']<1
            or not 0<=facts['load1m']<=facts['affinity_cpu_count']-1 or not 0<=time.monotonic()-started<=120):
        raise RuntimeError('fresh pilot actual dependencies/runtime/basic resources incomplete')
    no_existing_task(item)
    save('fresh_admission',dict(item,input_count=len(inputs),final_resource_admission='unchanged_Scheduleurm_claim_headroom_node_policy',
        **{k:facts[k] for k in ('captured_epoch','mem_available_kib','affinity_cpu_count','load1m')}))
    argv=[records.CLI,'submit','--description','EEA fixed-lambda Tikhonov validation k3 pilot','--cmd',item['cmd'],'--cwd',item['cwd'],
        '--signature',item['signature'],'--project','sensing-compressibility','--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0',
        '--protect-from-auto-eviction','--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification','Fixed accepted EEA lambda and original k3 placement; new validation score only; reuse original sample daily losses; no retuning or future.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for k in access.PASSWORD_ENVIRONMENTS:env.pop(k,None)
    try:
        reply=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=repr(exc.stdout),stderr=repr(exc.stderr)))
        raise RuntimeError('sole pilot CLI uncertain; no replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.I)
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536 or len(ids)!=1:raise RuntimeError('sole pilot CLI unconfirmed')
    task=ids[0];check_row(records.exact_queue_records([task])[task],item,task)
    result=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False)
    save('receipt',result);return result


def expected_complete(task,node):
    return dict(schema=NAME,state=worker.STATE,case=worker.CASE,budget=3,scheduler_task_id=task,node=node,uid=1004,gid=1008,
        output=worker.specification(3)['output'],calibration_task='t38208',selected_lambda=0.0001,sample_daily_task='t30981',
        sample_daily_source=worker.SAMPLE.as_posix(),calendar_days=365,validation_rows=8760,
        paired_daily_counts_equal=True,matched_reference_equal=True,raw_valid_truth_only=True,sample_prediction_read=False,
        sample_prediction_recomputed=False,parameter_selection=False,graph_or_ranking_refit=False,
        inference_performed=False,future_read=False,deployment_selection=False)


def collect():
    require_reviews()
    if Path(str(BASE)+'.readback_intent.json').exists() or DESTINATION.exists():raise RuntimeError('original small collection consumed')
    receipt=read(Path(str(BASE)+'.receipt.json').relative_to(LOCAL));task=receipt['task_id'];item=descriptor(receipt['node'])
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):raise RuntimeError('original pilot receipt differs')
    row=records.exact_queue_records([task])[task];check_row(row,item,task)
    terminal=row.get('status') in ('done','failed') or (row.get('status')=='running' and row.get('terminal_transition_deferred') is True
        and row.get('backend_finished_at',0)>0 and type(row.get('exit_code')) is int)
    if not terminal:return dict(state=NOT_TERMINAL,task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_') or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('original terminal exit/token/log missing')
    wanted=expected_complete(task,item['node']);save('readback_intent',dict(task_id=task,node=item['node'],expected=wanted))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],row['exit_status_token'],
            row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        result=retain('readback_result',session.node(item['node'],cmd,timeout=35),session.selected_gateway)
    if (result.get('task_id'),result.get('node'),result.get('original_exit_code'),result.get('original_exit_token_matches'))!=(task,item['node'],row['exit_code'],True):
        raise RuntimeError('original task exit identity differs')
    if row['exit_code']:raise RuntimeError('original task failed; bounded evidence retained, no replay')
    if result.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or result.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('original small report path differs')
    body=base64.b64decode(result['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=result.get('bytes'):raise RuntimeError('original small byte count differs')
    value=json.loads(body)
    if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):raise RuntimeError('original embedded identity differs')
    DESTINATION.mkdir(parents=True,exist_ok=False);path=DESTINATION/'complete.json'
    with path.open('xb') as f:f.write(body)
    if path.read_bytes()!=body:raise RuntimeError('original first small copy differs')
    report=dict(state='EEA_VALIDATION_PILOT_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task,node=item['node'],budget=3,
        original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),original_exit_code=0,original_exit_token_matches=True,
        first_copy_bytes_compared=True,scientific_acceptance=False)
    save('first_copy',report);return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('phase',choices=('prepare','submit','collect'));p.add_argument('--node',choices=worker.NODES)
    a=p.parse_args(argv);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project cwd required')
        if (a.phase=='submit')!=(a.node is not None):raise ValueError('only submit requires node')
        result=prepare() if a.phase=='prepare' else submit(a.node) if a.phase=='submit' else collect();code=0
    except Exception as exc:result=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for k in access.PASSWORD_ENVIRONMENTS:os.environ.pop(k,None)
    if result.get('state')!=NOT_TERMINAL:save(a.phase+'.disposition',result)
    print(json.dumps(result,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
