"""Only original random placements 00--10 for each accepted European pilot."""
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
import prepare_submit_stage2_eea_webtris_matched_placement_pilots_once_20261117_r1 as original
import stage2_eea_webtris_matched_placement_random_20261117_r1 as worker

LOCAL, access, records, protocol = original.LOCAL, original.access, original.records, original.protocol
ENV, NODE = original.ENV, original.NODE
NAME = worker.NAME
BASE = LOCAL/'logs/stage2_eea_webtris_matched_placement_random_first_20261117_r1.dispatch'
PATHS = ('scripts/revision/'+NAME+'.py', 'configs/'+NAME+'.json')
REVIEW = 'logs/stage2_eea_webtris_matched_placement_random_first_20261117_r1_independent_review.json'
FREEZE = original.FREEZE
ACCEPTED = 'logs/stage2_eea_webtris_matched_placement_pilots_20261117_r1.accepted.json'
CONTROLLER = 'scripts/revision/'+Path(__file__).name
SHARD, RAM_MIB, TIMEOUT = 'random00_10', 4096, 3600
SUBMITTED = 'ORIGINAL_RANDOM_00_10_SUBMITTED_NOT_ACCEPTED'


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x', encoding='utf-8') as f:
        json.dump(value, f, sort_keys=True, allow_nan=False); f.write('\n')


def read(path):
    return json.loads((LOCAL/path).read_text(encoding='utf-8'))


def require_reviews():
    review, freeze, accepted = read(REVIEW), read(FREEZE), read(ACCEPTED)
    if (review.get('independent') != 'PASS_RANDOM_FIRST_BLOCKS_ONLY'
            or review.get('reviewed_members') != [*PATHS, FREEZE, CONTROLLER]
            or read(PATHS[1]) != worker.definition() or worker.SHARDS != (SHARD,)
            or freeze.get('state') != 'FROZEN_VALIDATION_SCORING_DETERMINISTIC_PILOTS_ONLY'
            or freeze.get('authorized_phase') != 'deterministic_pilots_only'
            or any(freeze.get(k) is not False for k in ('future_read','random_dispatch','daily_inference'))
            or accepted.get('main') != 'PASS'
            or accepted.get('independent') != 'PASS_DETERMINISTIC_PILOTS_PERSISTED_DAILY_ONLY'):
        raise RuntimeError('review of the new random first blocks and accepted pilots required')
    prior = {r['case']: r for r in accepted['cases']}
    for case, task in [('eea_l0','t30981'), ('webtris_l0','t30982')]:
        p = prior[case]; s = worker.specification(case)
        if (p['task_id'] != task or p['original_exit_code'] != 0
                or p['original_exit_token_matches'] is not True
                or s['random_start'] != 0 or s['random_stop'] != 11
                or any(freeze['cases'][case].get(k) != worker.CASES[case][k]
                       for k in ('placement_task','fit_task','primary_task','budgets'))):
            raise RuntimeError('original case, pilot or random range differs')


def checked_bundle():
    require_reviews(); values = []
    for path in PATHS:
        body = (LOCAL/path).read_bytes()
        if path.endswith('.py'): ast.parse(body, filename=path, feature_version=(3,10))
        values.append(dict(name=Path(path).name, bytes=len(body), body_b64=base64.b64encode(body).decode('ascii')))
    wire = json.dumps(values, separators=(',',':')).encode('ascii')
    if len(wire) > 65536: raise RuntimeError('new source pair exceeds original installer limit')
    return wire, [dict(name=r['name'], bytes=r['bytes']) for r in values]


def retain(label, reply, gateway):
    save(label, dict(selected_gateway=gateway, returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 65536:
        raise RuntimeError('selected request incomplete; no later request or replay')
    return json.loads(reply.stdout)


def prepared(inventory):
    return original.prepared(inventory)


def prepare():
    wire, inventory = checked_bundle()
    save('installation_intent', dict(state='CONSUMED_BEFORE_NEW_RANDOM_FIRST_INSTALL', members=inventory))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd = access.transport.python_command(protocol.INSTALL, worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in inventory]), worker.OUTPUT.as_posix(), environment=ENV)
        stdin, stdout, stderr = s.hpc.exec_command(cmd, timeout=45)
        stdin.write(wire); stdin.flush(); stdin.channel.shutdown_write(); stdin.close()
        reply = access.transport.Result(access.transport.channel_text(stdout.read(65537),'random installation stdout'),
            access.transport.channel_text(stderr.read(65537),'random installation stderr'), stdout.channel.recv_exit_status())
        report = retain('installation_result', reply, s.selected_gateway)
    if report != prepared(inventory): raise RuntimeError('new source installation differs')
    save('prepared', report); return report


def descriptor(case, node):
    if case not in worker.CASES or node not in worker.NODES: raise ValueError('fixed case and approved node required')
    cmd = shlex.join(['timeout',str(TIMEOUT)+'s','env',*[k+'='+v for k,v in ENV.items()],worker.PYTHON.as_posix(),
        '-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--case',case,'--shard',SHARD,'--write'])
    return dict(case=case, shard=SHARD, node=node, cmd=cmd, cwd=worker.ROOT.as_posix(),
        signature='sensing-compressibility/'+NAME+'/'+case+'/'+SHARD,
        output=(worker.OUTPUT/case/SHARD).as_posix(), cpu_cores=1, ram_mb=RAM_MIB,
        allowed_nodes=[node], max_auto_retry=0)


def required_inputs(case):
    return dict(worker.source_inputs(case), runtime=dict(path=worker.PYTHON.as_posix(), kind='runtime'))


def pending_reservations(item, rows):
    return original.pending_reservations(item, rows)


def check_row(row, item):
    return original.check_row(row, item)


def require_unattempted(case, item):
    if Path(str(BASE)+'.'+case+'.submission_intent.json').exists():
        raise RuntimeError('sole random first block already consumed')
    archive = records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as f:
            if any(json.dumps(item['signature']) in line for line in f): raise RuntimeError('sole random first block archived')
    return pending_reservations(item, records.queue_tasks())


def submit(case, node):
    _, inventory = checked_bundle(); item = descriptor(case,node)
    before = require_unattempted(case,item)
    if read(str(BASE.relative_to(LOCAL))+'.prepared.json') != prepared(inventory):
        raise RuntimeError('exclusive source installation not confirmed')
    inputs = required_inputs(case)
    save(case+'.submission_intent', dict(item,state='CONSUMED_BEFORE_SOLE_RANDOM_FIRST_ADMISSION',queue_before=before))
    start = time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd = access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],worker.PYTHON.as_posix(),
            case,json.dumps(inventory),json.dumps(inputs),str(RAM_MIB),environment=ENV)
        facts = retain(case+'.visibility',s.node(node,cmd,timeout=45),s.selected_gateway)
    after = pending_reservations(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid')) !=
            ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,case,1004,1008)
            or facts.get('runtime') != dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
            or facts.get('source_bindings') != worker.expected_source_bindings()
            or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
            or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
            or len(facts.get('inputs',[])) != len(inputs)
            or {r['role']:r['path'] for r in facts['inputs'] if r.get('ready') is True} != {k:r['path'] for k,r in inputs.items()}
            or not 0 <= time.monotonic()-start <= 120):
        raise RuntimeError('fresh random first-block admission incomplete')
    if (facts['mem_available_kib'] < (after['pending_reserved_ram_mib']+RAM_MIB)*1024
            or facts['affinity_cpu_count'] < after['pending_reserved_cpu']+1):
        raise RuntimeError('current peer reservations plus first block exceed measured resources')
    save(case+'.fresh_admission',dict(item,mem_available_kib=facts['mem_available_kib'],affinity_cpu_count=facts['affinity_cpu_count'],
        load1m=facts['load1m'],input_count=len(inputs),captured_epoch=facts['captured_epoch'],queue_before=before,queue_after=after))
    argv = [records.CLI,'submit','--description','EEA/WebTRIS original random placements 00-10 '+case,
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',item['signature'],'--project','sensing-compressibility',
        '--cpu','1','--ram-mb',str(RAM_MIB),'--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,
        '--allow-cpu-training','--cpu-training-justification',
        'CPU-only frozen validation scores of original fixed random placements from accepted fits; no refit or future read.']
    env = dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: env.pop(key,None)
    try:
        answer = subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as ex:
        save(case+'.submission_result',dict(uncertain=True,stdout=repr(ex.stdout),stderr=repr(ex.stderr)))
        raise RuntimeError('sole random first-block CLI uncertain; no replay') from ex
    save(case+'.submission_result',dict(returncode=answer.returncode,stdout=answer.stdout,stderr=answer.stderr))
    ids = re.findall(r'submitted (t\d+)',answer.stdout,re.I)
    if answer.returncode or answer.stderr or len(answer.stdout.encode())>65536 or len(ids)!=1:
        raise RuntimeError('sole random first-block CLI unconfirmed')
    check_row(records.exact_queue_records(ids)[ids[0]],item)
    receipt = dict(item,state=SUBMITTED,task_id=ids[0],result_sync=False,scientific_acceptance=False)
    save(case+'.receipt',receipt); return receipt


def collect(case):
    checked_bundle(); dest=LOCAL/'logs'/(NAME+'_originals')/case/SHARD
    if Path(str(BASE)+'.'+case+'.readback_intent.json').exists() or dest.exists():
        raise RuntimeError('original random first-block collection already consumed')
    receipt=read(str(BASE.relative_to(LOCAL))+'.'+case+'.receipt.json'); item=descriptor(case,receipt['node']); task=receipt['task_id']
    if receipt != dict(item,state=SUBMITTED,task_id=task,result_sync=False,scientific_acceptance=False):
        raise RuntimeError('original first-block receipt differs')
    row=records.exact_queue_records([task])[task]; check_row(row,item)
    if not (row.get('status') in ('done','failed') or (row.get('status')=='running'
            and row.get('terminal_transition_deferred') is True and type(row.get('exit_code')) is int
            and (row.get('backend_finished_at') or 0)>0)):
        return dict(state='NOT_TERMINAL_NO_SESSION',task_id=task,status=row.get('status'))
    if (row.get('node')!=item['node'] or type(row.get('exit_code')) is not int or not row.get('exit_status_token')
            or not str(row.get('exit_status_path','')).startswith('/tmp/scheduleurm_exit_'+task+'_')
            or row.get('log_path')!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('terminal first-block token/node/log differs')
    wanted=dict(schema=NAME,state=worker.STATE,case=case,shard=SHARD,scheduler_task_id=task,node=item['node'],
        uid=1004,gid=1008,random_range=[0,11],random_scoring_performed=True,future_read=False,retraining=False,
        primary_prediction_recomputed=False,inference_or_count_selection=False,scientific_acceptance=False)
    save(case+'.readback_intent',dict(task_id=task,expected=wanted,exit_status_path=row['exit_status_path']))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,item['node'],task,row['exit_status_path'],
            row['exit_status_token'],row['log_path'],item['output'],str(row['exit_code']),json.dumps(wanted),environment=ENV)
        report=retain(case+'.readback_result',s.node(item['node'],cmd,timeout=35),s.selected_gateway)
    if (report.get('task_id'),report.get('node'),report.get('original_exit_code'),report.get('original_exit_token_matches')) != (
            task,item['node'],row['exit_code'],True): raise RuntimeError('original first-block exit differs')
    if row['exit_code']:
        if report.get('state')!='NEUTRAL_EXPORT_ORIGINAL_FAILURE_LOG_ONLY': raise RuntimeError('failure disposition differs')
        save(case+'.failure',report); raise RuntimeError('random first block failed; bounded original log retained')
    if report.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or report.get('remote_path')!=item['output']+'/complete.json':
        raise RuntimeError('first-block publication path differs')
    body=base64.b64decode(report['data_base64'],validate=True)
    if not 0<len(body)<=32768 or len(body)!=report.get('bytes'): raise RuntimeError('small original length differs')
    value=json.loads(body)
    if any(type(value.get(k)) is not type(v) or value[k]!=v for k,v in wanted.items()): raise RuntimeError('small original identity differs')
    dest.mkdir(parents=True,exist_ok=False); path=dest/'complete.json'
    with path.open('xb') as f:f.write(body)
    if path.read_bytes()!=body: raise RuntimeError('first summary copy differs')
    report=dict(state='RANDOM_FIRST_ORIGINAL_COPIED_PENDING_SERVER_VERIFICATION',task_id=task,case=case,shard=SHARD,
        node=item['node'],original=path.relative_to(LOCAL).as_posix(),original_bytes=len(body),first_copy_bytes_compared=True,
        original_exit_code=0,original_exit_token_matches=True,scientific_acceptance=False)
    save(case+'.first_copy',report);return report


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('phase',choices=['prepare','submit','collect'])
    p.add_argument('--case',choices=list(worker.CASES));p.add_argument('--node',choices=worker.NODES)
    args=p.parse_args(argv)
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical project root required')
        if args.phase=='prepare' and not args.case and not args.node:report=prepare()
        elif args.phase=='submit' and args.case and args.node:report=submit(args.case,args.node)
        elif args.phase=='collect' and args.case and not args.node:report=collect(args.case)
        else:raise ValueError('prepare; submit --case --node; or collect --case required')
        code=0
    except Exception as ex:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(ex).__name__,error=str(ex));code=2
    finally:
        for key in access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
