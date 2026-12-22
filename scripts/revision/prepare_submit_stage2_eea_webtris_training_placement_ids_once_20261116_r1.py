"""One training-only geographic-placement task per fixed EEA or WebTRIS case."""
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
import stage2_eea_webtris_training_placement_ids_20261115_r1 as worker
import prepare_submit_stage2_epa_matched_placement_random_once_20261115_r1 as reservations

LOCAL, access, records = protocol.LOCAL, protocol.access, protocol.records
NAME = worker.NAME
BASE = LOCAL / ('logs/' + NAME + '.dispatch')
PATHS = ('scripts/revision/'+NAME+'.py', 'configs/'+NAME+'.json')
REVIEW = 'logs/stage2_eea_webtris_training_placement_ids_20261116_r1_controller_independent_review.json'
FIRST = 'logs/'+NAME+'_FIRST.json'
CONTROLLER = 'scripts/revision/'+Path(__file__).name
ENV = dict(protocol.ENV, PYTHONNOUSERSITE='1')
NODE = protocol.NODE.replace('worker.binding_definition()', 'worker.definition()').replace(
    "if hasattr(worker,'load_math'):worker.load_math()",'source_bindings=worker.load_math()').replace(
    'arrays_read=False,scientific_execution=False,capacity_reserved=False)',
    'source_bindings=source_bindings,arrays_read=False,scientific_execution=False,capacity_reserved=False)')
SUBMITTED = 'TRAINING_PLACEMENT_IDS_SUBMITTED_NOT_ACCEPTED'
INSTALLED = 'NEW_MIDPOINT_WORKER_CONFIG_INSTALLED_ONLY'


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False)
        stream.write('\n')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def require_reviews():
    review=read(REVIEW);first=read(FIRST)
    if (review.get('independent')!='PASS_TRAINING_ONLY_TWO_CASE_PLACEMENT_CONTROLLER'
            or review.get('reviewed_worker')!=PATHS[0] or review.get('reviewed_config')!=PATHS[1]
            or review.get('reviewed_controller')!=CONTROLLER or read(PATHS[1])!=worker.definition()
            or first.get('state')!='PASS_NEW_TWO_CASE_BINDING_AND_SYNTHETIC_PATH_ONLY'
            or first.get('worker')!=PATHS[0] or first.get('config')!=PATHS[1]
            or first.get('first',{}).get('python_exit')!=0):
        raise RuntimeError('reviewed fixed training-only source/config and first tests required')
    partition=read('logs/stage2_three_mature_random_sentinel_ids_20261111_r1_terminal_acceptance.json')
    if (partition.get('state')!='MAIN_AND_INDEPENDENT_ACCEPTED_FIXED_RANDOM_SENTINEL_PARTITIONS_ONLY'
            or partition.get('task_id')!='t30932' or partition.get('original_exit_code')!=0
            or partition.get('original_exit_token_matches') is not True or partition.get('future_read') is not False):
        raise RuntimeError('accepted original fixed partition prerequisite missing')
    independent=read(partition['independent'])
    if (independent.get('independent')!='PASS_FIXED_RANDOM_SENTINEL_PARTITIONS_ONLY'
            or independent.get('task_id')!='t30932' or independent.get('original')!=partition.get('original')):
        raise RuntimeError('original partition independent acceptance differs')


def checked_bundle():
    require_reviews()
    values=[]
    for path in PATHS:
        body=(LOCAL/path).read_bytes()
        if path.endswith('.py'): ast.parse(body,filename=path,feature_version=(3,10))
        values.append(dict(name=Path(path).name,bytes=len(body),body_b64=base64.b64encode(body).decode('ascii')))
    wire=json.dumps(values,separators=(',',':')).encode('ascii')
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
    save('installation_intent',dict(state='CONSUMED_BEFORE_EXCLUSIVE_GEOGRAPHIC_PLACEMENT_INSTALL',members=inventory))
    with access.KeyObservationSession(protocol.keys()) as session:
        command=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=session.hpc.exec_command(command,timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        result=access.transport.Result(access.transport.channel_text(stdout.read(65537),'geographic placement installation stdout'),
            access.transport.channel_text(stderr.read(65537),'geographic placement installation stderr'),stdout.channel.recv_exit_status())
        report=retain('installation_result',result,session.selected_gateway)
    if report!=prepared(inventory): raise RuntimeError('original geographic placement source installation differs')
    save('prepared',report)
    return report


def descriptor(case,node):
    if case not in worker.CASES or node not in worker.NODES: raise ValueError('fixed case and approved node required')
    cmd=shlex.join(['timeout','600s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--case',case,'--write'])
    return dict(case=case,node=node,cmd=cmd,cwd=worker.ROOT.as_posix(),signature='sensing-compressibility/'+NAME+'/'+case,
        output=(worker.OUTPUT/case).as_posix(),cpu_cores=1,ram_mb=4096,allowed_nodes=[node],max_auto_retry=0)


def pending_reservations(item,rows):
    if any(row.get('signature')==item['signature'] for row in rows):
        raise RuntimeError('sole new case already exists')
    same=[row for row in rows if reservations.pending_on_node(row,item['node'])]
    cpu=ram=0
    for row in same:
        cores,memory=row.get('cpu_cores'),row.get('ram_mb')
        if type(cores) not in (int,float) or cores<0 or type(memory) not in (int,float) or memory<0:
            raise RuntimeError('current peer resource reservation unobserved')
        cpu+=cores;ram+=memory
    return dict(same_node_task_ids=[r.get('id') for r in same],pending_reserved_cpu=cpu,pending_reserved_ram_mib=ram)


def require_unattempted(case,item):
    if Path(str(BASE)+'.'+case+'.submission_intent.json').exists():
        raise RuntimeError('sole new case opportunity already consumed')
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(item['signature']) in line for line in stream):
                raise RuntimeError('sole new case archived')
    return pending_reservations(item,records.queue_tasks())


def required_inputs(case):
    return dict(worker.source_inputs(case),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))


def check_row(row,item):
    keys=('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry')
    if any(row.get(k)!=item[k] for k in keys): raise RuntimeError('original task binding differs')


def submit(case,node):
    _,inventory=checked_bundle()
    item=descriptor(case,node)
    before=require_unattempted(case,item)
    if read(str(BASE.relative_to(LOCAL))+'.prepared.json')!=prepared(inventory):
        raise RuntimeError('exclusive installation not confirmed')
    inputs=required_inputs(case)
    save(case+'.submission_intent',dict(item,state='CONSUMED_BEFORE_SOLE_NEW_GEOGRAPHIC_CASE_ADMISSION',queue_before=before))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),case,json.dumps(inventory),json.dumps(inputs),'4096',environment=ENV)
        facts=retain(case+'.visibility',session.node(node,cmd,timeout=45),session.selected_gateway)
    after=pending_reservations(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
            or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings')!=dict(epa=worker.EPA_SOURCE.as_posix(),ranking=worker.RANK_SOURCE.as_posix())
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
            or len(facts.get('inputs',[]))!=len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True}!={k:r['path'] for k,r in inputs.items()}
            or not 0<=time.monotonic()-start<=120):
        raise RuntimeError('fresh geographic case admission incomplete')
    if (facts['mem_available_kib']<(after['pending_reserved_ram_mib']+4096)*1024
            or facts['affinity_cpu_count']<after['pending_reserved_cpu']+1):
        raise RuntimeError('current peer reservations plus placement exceed measured resources')
    save(case+'.fresh_admission',dict(item,mem_available_kib=facts['mem_available_kib'],
        affinity_cpu_count=facts['affinity_cpu_count'],load1m=facts['load1m'],input_count=len(inputs),
        captured_epoch=facts['captured_epoch'],queue_before=before,queue_after=after))
    argv=[records.CLI,'submit','--description','EEA/WebTRIS training-only geographic placement IDs '+case,
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification',
        'CPU-only original training geography and fixed placement IDs; no model fitting, score, validation or future observations read.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
             SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: env.pop(key,None)
    try:
        answer=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',
            timeout=60,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as error:
        save(case+'.submission_result',dict(uncertain=True,stdout=repr(error.stdout),stderr=repr(error.stderr)))
        raise RuntimeError('sole geographic placement CLI uncertain; no replay') from error
    save(case+'.submission_result',dict(returncode=answer.returncode,stdout=answer.stdout,stderr=answer.stderr))
    ids=re.findall(r'submitted (t\d+)',answer.stdout,re.I)
    if answer.returncode or answer.stderr or len(answer.stdout.encode())>65536 or len(ids)!=1: raise RuntimeError('sole geographic placement CLI unconfirmed')
    check_row(records.exact_queue_records(ids)[ids[0]],item)
    receipt=dict(item,state=SUBMITTED,task_id=ids[0],result_sync=False,scientific_acceptance=False)
    save(case+'.receipt',receipt)
    return receipt


def collect(case):
    checked_bundle()
    dest=LOCAL/'logs'/(NAME+'_originals')/case
    if Path(str(BASE)+'.'+case+'.readback_intent.json').exists() or dest.exists():
        raise RuntimeError('original placement collection already consumed')
    receipt=read(str(BASE.relative_to(LOCAL))+'.'+case+'.receipt.json')
    item=descriptor(case,receipt['node'])
    task=receipt['task_id']
    if receipt!=dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise RuntimeError('original geographic placement receipt differs')
    row=records.exact_queue_records([task])[task]; check_row(row,item)
    if not (row.get('status') in ('done','failed') or (row.get('status')=='running'
            and row.get('terminal_transition_deferred') is True and type(row.get('exit_code')) is int
            and (row.get('backend_finished_at') or 0)>0)):
        return dict(state='NOT_TERMINAL_NO_SESSION',task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('terminal placement token/node/log differs')
    wanted=dict(schema=NAME,state=worker.STATE,case=case,scheduler_task_id=task,
                node=item['node'],uid=1004,gid=1008,partition_task='t30932',graph_task=worker.CASES[case]['graph_task'],
                validation_or_future_read=False,score_or_fit_read=False,primary_order_reused=True,
                service_acceptance=False,scientific_acceptance=False)
    save(case+'.readback_intent',dict(task_id=task,expected=wanted,exit_status_path=row['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as session:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        report=retain(case+'.readback_result',session.node(item['node'],cmd,timeout=35),session.selected_gateway)
    if (report.get('task_id'),report.get('node'),report.get('original_exit_code'),report.get('original_exit_token_matches'))!=(
            task,item['node'],row['exit_code'],True): raise RuntimeError('original placement terminal exit differs')
    if row['exit_code']:
        if report.get('state')!='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY':
            raise RuntimeError('original failure-log disposition differs')
        save(case+'.failure',report)
        raise RuntimeError('geographic case failed; bounded original log retained')
    if (report.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY'
            or report.get('remote_path')!=item['output']+'/complete.json'):
        raise RuntimeError('original placement publication path differs')
    body=base64.b64decode(report['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=report.get('bytes'): raise RuntimeError('small geographic placement original length differs')
    value=json.loads(body)
    if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()):
        raise RuntimeError('small geographic placement original identity differs')
    dest.mkdir(parents=True,exist_ok=False)
    path=dest/'complete.json'
    with path.open('xb') as stream: stream.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first geographic placement summary copy differs')
    report=dict(state='NEW_GEOGRAPHIC_PLACEMENT_ORIGINAL_FIRST_COPIED_PENDING_ACCEPTANCE',task_id=task,
                case=case,node=item['node'],original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),
                first_copy_bytes_compared=True,original_exit_code=0,original_exit_token_matches=True,
                scientific_acceptance=False)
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
