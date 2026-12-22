"""Install one reviewed pair and run one training-ID task per eligible EPA case."""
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
import stage2_epa_training_placement_ids_20261114_r1 as worker

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
PATHS = ('scripts/revision/'+NAME+'.py', 'configs/'+NAME+'.json')
REVIEW = 'logs/'+NAME+'_source_independent_review.json'
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
NODE = protocol.NODE.replace('worker.binding_definition()', 'worker.definition()')
SUBMITTED = 'TRAINING_PLACEMENT_IDS_SUBMITTED_NOT_ACCEPTED'
INSTALLED = 'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY'


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False)
        stream.write('\n')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def checked_bundle():
    review=read(REVIEW)
    authority=read('logs/sensing_parallel_position_and_simbench_direction_20261114_r1.json')
    if (review.get('independent')!='PASS' or review.get('reviewed_worker')!=PATHS[0]
            or review.get('reviewed_config')!=PATHS[1]
            or review.get('reviewed_controller')!='scripts/revision/'+Path(__file__).name
            or authority.get('state')!='HUMAN_DIRECTED_PARALLEL_POSITION_AND_SIMBENCH_FIRST_CURVE'
            or read(PATHS[1])!=worker.definition()):
        raise RuntimeError('new EPA placement scope or source review differs')
    values=[]
    for path in PATHS:
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'): ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values).encode('ascii')
    if len(wire)>65536: raise RuntimeError('source pair exceeds original installer limit')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in values]


def retain(label, reply, gateway):
    save(label,dict(selected_gateway=gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; no later call or replay')
    return json.loads(reply.stdout)


def prepared(inventory):
    return dict(state=INSTALLED,members=inventory,first_copy_bytes_compared=True,scientific_execution=False)


def prepare():
    wire,inventory=checked_bundle()
    save('installation_intent',dict(state='CONSUMED_BEFORE_EXCLUSIVE_EPA_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result=access.transport.Result(access.transport.channel_text(stdout.read(65537),'EPA installation stdout'),
            access.transport.channel_text(stderr.read(65537),'EPA installation stderr'),stdout.channel.recv_exit_status())
        report=retain('installation_result',result,session.selected_gateway)
    if report!=prepared(inventory): raise RuntimeError('original EPA source installation differs')
    save('prepared',report)
    return report


def descriptor(case,node):
    if case not in worker.CASES or node not in worker.NODES: raise ValueError('fixed case and approved node required')
    cmd=shlex.join(['timeout','600s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--case',case,'--write'])
    return dict(case=case,node=node,cmd=cmd,cwd=worker.ROOT.as_posix(),signature='sensing-compressibility/'+NAME+'/'+case,
        output=(worker.OUTPUT/case).as_posix(),cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def require_unattempted(case,signature):
    if Path(str(BASE)+'.'+case+'.submission_intent.json').exists():
        raise RuntimeError('sole new case opportunity already consumed')
    if any(row.get('signature')==signature for row in records.queue_tasks()):
        raise RuntimeError('sole new case already exists')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(signature in line for line in stream): raise RuntimeError('sole new case archived')


def check_row(row,item):
    keys=('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')
    if any(row.get(k)!=item[k] for k in keys): raise RuntimeError('original task binding differs')


def submit(case,node):
    _,inventory=checked_bundle()
    item=descriptor(case,node)
    require_unattempted(case,item['signature'])
    if read(str(BASE.relative_to(LOCAL))+'.prepared.json')!=prepared(inventory):
        raise RuntimeError('exclusive installation not confirmed')
    inputs=dict(worker.source_inputs(case),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save(case+'.submission_intent',dict(item,state='CONSUMED_BEFORE_SOLE_NEW_EPA_CASE_ADMISSION'))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),case,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain(case+'.visibility',session.node(node,cmd,timeout=45),session.selected_gateway)
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
            or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
            or not 0<=time.monotonic()-start<=120):
        raise RuntimeError('fresh EPA case admission incomplete')
    save(case+'.fresh_admission',dict(item,mem_available_kib=facts['mem_available_kib'],
        affinity_cpu_count=facts['affinity_cpu_count'],load1m=facts['load1m'],input_count=len(inputs)))
    argv=[records.CLI,'submit','--description','EPA training-only matched-budget physical placement IDs '+case,
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification',
        'CPU-only training-period geography and placement identities; no model training or observations read.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
             SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: env.pop(key,None)
    try:
        answer=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',
            timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case+'.submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole EPA CLI uncertain; no replay') from error
    save(case+'.submission_result',dict(returncode=answer.returncode,stdout=answer.stdout,stderr=answer.stderr))
    ids=re.findall(r'submitted (t\d+)',answer.stdout,re.I)
    if answer.returncode or answer.stderr or len(ids)!=1: raise RuntimeError('sole EPA CLI unconfirmed')
    check_row(records.exact_queue_records(ids)[ids[0]],item)
    receipt=dict(item,state=SUBMITTED,task_id=ids[0],result_sync=False,scientific_acceptance=False)
    save(case+'.receipt',receipt)
    return receipt


def collect(case):
    checked_bundle()
    receipt=read(str(BASE.relative_to(LOCAL))+'.'+case+'.receipt.json')
    item=descriptor(case,receipt['node'])
    task=receipt['task_id']
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise RuntimeError('original EPA receipt differs')
    row=records.exact_queue_records([task])[task]; check_row(row,item)
    if not (row.get('status') in ('done','failed') or (row.get('status')=='running'
            and row.get('terminal_transition_deferred') is True and type(row.get('exit_code')) is int
            and (row.get('backend_finished_at') or 0)>0)):
        return dict(state='NOT_TERMINAL_NO_SESSION',task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('terminal EPA token/node/log differs')
    wanted=dict(schema=NAME,state='TRAINING_PLACEMENT_IDS_CREATED_ONLY',case=case,scheduler_task_id=task,
                node=item['node'],uid=1004,gid=1008)
    save(case+'.readback_intent',dict(task_id=task,expected=wanted,exit_status_path=row['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        report=retain(case+'.readback_result',session.node(item['node'],cmd,timeout=35),session.selected_gateway)
    if (report.get('task_id'),report.get('node'),report.get('original_exit_code'),report.get('original_exit_token_matches'))!=(
            task,item['node'],row['exit_code'],True): raise RuntimeError('original EPA terminal exit differs')
    if row['exit_code']:
        save(case+'.failure',report)
        raise RuntimeError('EPA case failed; bounded original log retained')
    body=base64.b64decode(report['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=report.get('bytes'): raise RuntimeError('small EPA original length differs')
    value=json.loads(body)
    if any(value.get(k)!=v for k,v in wanted.items()): raise RuntimeError('small EPA original identity differs')
    dest=LOCAL/'logs'/(NAME+'_originals')/case
    dest.mkdir(parents=True,exist_ok=False)
    path=dest/'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first EPA summary copy differs')
    report=dict(state='NEW_EPA_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task,
                original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True)
    save(case+'.first_copy',report)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase',choices=['prepare','submit','collect'])
    parser.add_argument('--case',choices=list(worker.CASES)); parser.add_argument('--node',choices=worker.NODES)
    args=parser.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve(): raise RuntimeError('canonical project root required')
        if args.phase=='prepare' and not args.case and not args.node: report=prepare()
        elif args.phase=='submit' and args.case and args.node: report=submit(args.case,args.node)
        elif args.phase=='collect' and args.case and not args.node: report=collect(args.case)
        else: raise ValueError('prepare; submit --case --node; or collect --case required')
        code=0
    except Exception as error:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(error).__name__,error=str(error))
        code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS: os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=='__main__':
    raise SystemExit(main())
