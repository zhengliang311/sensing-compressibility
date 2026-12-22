"""One Scheduleurm task for the newly frozen 44 EPA decoder contrasts."""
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

import prepare_submit_stage2_epa_matched_placement_full_inference_once_20261116_r1 as original
import stage2_epa_88101_matched_decoder_contrast_20261116_r1 as worker

protocol, access, records, LOCAL = original.protocol, original.access, original.records, original.LOCAL
NAME, ENV, read = worker.NAME, original.ENV, original.read
BASE = LOCAL/'logs'/(NAME+'.dispatch')
WORKER, CONFIG = 'scripts/revision/'+NAME+'.py','configs/'+NAME+'.json'
CONTROLLER = 'scripts/revision/'+Path(__file__).name
SIGNATURE = 'sensing-compressibility/'+NAME+'/two_cases'
REVIEW = 'logs/'+NAME+'_independent_review.json'
NODE = original.NODE.replace("if binding!=worker.definition():raise RuntimeError('new successor installed config differs')",
    'worker.validate_design(binding)')


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def require():
    review=read(REVIEW)
    if (review.get('independent'),review.get('worker'),review.get('config'),review.get('controller'))!=(
        'PASS_FIXED_DECODER_ONLY',WORKER,CONFIG,CONTROLLER):
        raise RuntimeError('new independent worker, design and controller review required')
    d=read(CONFIG)
    worker.validate_design(d)
    if read('logs/'+NAME+'_FIRST.json').get('state')!='NEW_SYNTHETIC_PAIRING_AND_LOCAL_ROUTE_GUARDS_PASSED':
        raise RuntimeError('new synthetic comparison and interface evidence required')
    a=read(d['source_acceptance']);b=read(a['independent'])
    if (a['task_id'],a['state'],a['original_exit_code'],a['original_exit_token_matches'],
        b['task_id'],b['independent'],b['original'])!=(
        't30919','ACCEPTED_DAILY_SUFFICIENT_STATISTICS_ONLY',0,True,'t30919','PASS',a['original']):
        raise RuntimeError('accepted original daily result required')


def bundle():
    rows=[]
    for p in (WORKER,CONFIG):
        path=LOCAL/p; data=path.read_bytes()
        if p.endswith('.py'): ast.parse(data,feature_version=(3,10))
        rows.append(dict(name=path.name,bytes=len(data),body_b64=base64.b64encode(data).decode('ascii')))
    wire=json.dumps(rows,separators=(',',':')).encode('ascii')
    if len(wire)>65536: raise ValueError('installation wire bound exceeded')
    return wire,[dict(name=r['name'],bytes=r['bytes']) for r in rows]


def retain(label,result,gateway):
    save(label,dict(selected_gateway=gateway,returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    if result.returncode or result.stderr or len(result.stdout.encode())>65536:
        raise RuntimeError('selected request incomplete; stop without replay')
    return json.loads(result.stdout)


def prepare():
    require();wire,members=bundle()
    save('installation_intent',dict(members=members))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(protocol.INSTALL,worker.SNAPSHOT.as_posix(),
            json.dumps([r['name'] for r in members]),worker.OUTPUT.as_posix(),environment=ENV)
        stdin,stdout,stderr=s.hpc.exec_command(cmd,timeout=45)
        stdin.write(wire);stdin.flush();stdin.channel.shutdown_write();stdin.close()
        reply=access.transport.Result(access.transport.channel_text(stdout.read(65537),'decoder source stdout'),
            access.transport.channel_text(stderr.read(65537),'decoder source stderr'),stdout.channel.recv_exit_status())
        facts=retain('installation_result',reply,s.selected_gateway)
    if facts!=original.prepared(members): raise RuntimeError('exclusive source installation mismatch')
    save('prepared',facts);return facts


def descriptor(node):
    if node not in worker.NODES: raise ValueError('approved CPU node required')
    return dict(node=node, cmd=shlex.join(['timeout','3600s','env',*[k+'='+v for k,v in ENV.items()],
        worker.PYTHON.as_posix(),'-B',(worker.SNAPSHOT/(NAME+'.py')).as_posix(),'--write']),
        cwd=worker.ROOT.as_posix(),signature=SIGNATURE,cpu_cores=1,ram_mb=4096,
        allowed_nodes=[node],max_auto_retry=0,output=(worker.OUTPUT/worker.CASE).as_posix())


def binding(item,row):
    return all(row.get(k)==item[k] for k in ('cmd','cwd','signature','cpu_cores','ram_mb','allowed_nodes','max_auto_retry'))


def submit(node):
    require();item=descriptor(node);_,members=bundle()
    archive=records.STATE/'queue_archive.jsonl'
    if archive.exists():
        with archive.open(encoding='utf-8') as stream:
            if any(json.dumps(SIGNATURE) in line for line in stream): raise RuntimeError('original signature already archived')
    before=original.pending_reservations(item,records.queue_tasks())
    if read(Path(str(BASE)+'.prepared.json').relative_to(LOCAL))!=original.prepared(members):
        raise RuntimeError('original installation receipt required')
    sources=dict(worker.source_inputs(),runtime=dict(path=worker.PYTHON.as_posix(),kind='runtime'))
    save('submission_intent',dict(item,queue_before=before))
    start=time.monotonic()
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(NODE,node,worker.SNAPSHOT.as_posix(),item['output'],
            worker.PYTHON.as_posix(),worker.CASE,json.dumps(members),json.dumps(sources),'4096',environment=ENV)
        facts=retain('visibility',s.node(node,cmd,timeout=45),s.selected_gateway)
    peers=original.pending_reservations(item,records.queue_tasks())
    if ((facts.get('state'),facts.get('node'),facts.get('case'),facts.get('uid'),facts.get('gid'))!=
        ('NEW_SUCCESSOR_INPUT_RUNTIME_RESOURCE_ONLY',node,worker.CASE,1004,1008)
        or facts.get('resource_ready') is not True or facts.get('arrays_read') is not False
        or facts.get('scientific_execution') is not False or facts.get('capacity_reserved') is not False
        or facts.get('runtime')!=dict(python='3.10.14',numpy='2.1.3',scipy='1.13.1')
        or facts.get('source_bindings')!=dict(reader=worker.READER.as_posix(),sampler=worker.SAMPLER.as_posix())
        or len(facts.get('inputs',[]))!=len(sources)
        or {r.get('role'):r.get('path') for r in facts['inputs'] if r.get('ready') is True}!={k:v['path'] for k,v in sources.items()}
        or facts['mem_available_kib']<(peers['pending_reserved_ram_mib']+4096)*1024
        or facts['affinity_cpu_count']<peers['pending_reserved_cpu']+1 or time.monotonic()-start>120):
        raise RuntimeError('fresh node resource, input or runtime admission incomplete')
    save('fresh_workorder',dict(item,inputs=len(sources),current_peer_reservations=peers,
        captured_epoch=facts['captured_epoch'],mem_available_kib=facts['mem_available_kib'],
        affinity_cpu_count=facts['affinity_cpu_count'],load1m=facts['load1m']))
    argv=[records.CLI,'submit','--description','EPA 44 fixed placement direct decoder contrasts',
        '--cmd',item['cmd'],'--cwd',item['cwd'],'--signature',SIGNATURE,'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none','--allowed-node',node,'--allow-cpu-training',
        '--cpu-training-justification','One inference on 365 days of accepted losses only. No training or prediction.']
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(records.STATE),SCHEDULEURM_NODES_FILE=str(records.STATE/'nodes.json'),
        SCHEDULEURM_RESULT_SYNC_MAX_ATTEMPTS='0')
    for key in access.PASSWORD_ENVIRONMENTS: env.pop(key,None)
    try:
        result=subprocess.run(argv,cwd=LOCAL,env=env,capture_output=True,text=True,encoding='utf-8',timeout=60,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired as e:
        save('submission_result',dict(uncertain=True,stdout=repr(e.stdout),stderr=repr(e.stderr)));raise
    save('submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
    ids=re.findall(r'submitted (t\d+)',result.stdout,re.I)
    if result.returncode or result.stderr or len(ids)!=1 or not binding(item,records.exact_queue_records(ids)[ids[0]]):
        raise RuntimeError('sole submission not confirmed; no replay')
    receipt=dict(item,state='SUBMITTED_NOT_ACCEPTED',task_id=ids[0]);save('submission_receipt',receipt);return receipt


def collect():
    require();receipt=read(Path(str(BASE)+'.submission_receipt.json').relative_to(LOCAL))
    task=receipt['task_id'];node=receipt['node'];item=descriptor(node)
    row=records.exact_queue_records([task])[task]
    if receipt!=dict(item,state='SUBMITTED_NOT_ACCEPTED',task_id=task) or not binding(item,row):
        raise RuntimeError('original task binding differs')
    terminal=row.get('status') in ('done','failed') or (row.get('status')=='running' and
        row.get('terminal_transition_deferred') is True and (row.get('backend_finished_at') or 0)>0 and type(row.get('exit_code')) is int)
    if not terminal: return dict(state='NOT_TERMINAL_NO_REQUEST',task_id=task,status=row.get('status'))
    exit_code=row.get('exit_code');exit_path=row.get('exit_status_path');log=row.get('log_path')
    if (row.get('node')!=node or type(exit_code) is not int or not row.get('exit_status_token')
        or not str(exit_path).startswith('/tmp/scheduleurm_exit_'+task+'_') or log!='/tmp/sched_'+task+'.log'):
        raise RuntimeError('original terminal evidence incomplete')
    wanted=dict(schema=NAME,state=worker.STATE,output=item['output'],scheduler_task_id=task,node=node,uid=1004,gid=1008)
    save('readback_intent',dict(task_id=task,node=node,original_exit_path=exit_path))
    with access.KeyObservationSession(protocol.keys()) as s:
        cmd=access.transport.python_command(protocol.SMALL_SOURCE,node,task,exit_path,row['exit_status_token'],log,
            item['output'],str(exit_code),json.dumps(wanted),environment=ENV)
        v=retain('readback_result',s.node(node,cmd,timeout=35),s.selected_gateway)
    if (v.get('task_id'),v.get('node'),v.get('original_exit_code'),v.get('original_exit_token_matches'))!=(task,node,exit_code,True):
        raise RuntimeError('original exit/token mismatch')
    if exit_code:
        save('failure',v);raise RuntimeError('original task exit not zero')
    b=base64.b64decode(v['data_base64'],validate=True); result=json.loads(b)
    if (v.get('state')!='NEUTRAL_EXPORT_SMALL_COMPLETE_CAPTURED_ONLY' or v.get('remote_path')!=item['output']+'/complete.json'
        or not 0<len(b)<=32768 or len(b)!=v['bytes'] or any(result.get(k)!=x for k,x in wanted.items())):
        raise RuntimeError('original small summary binding differs')
    dest=LOCAL/'logs'/(NAME+'_originals');dest.mkdir(exist_ok=False)
    path=dest/'complete.json'
    with path.open('xb') as stream: stream.write(b)
    if path.read_bytes()!=b: raise RuntimeError('original small copy differs')
    out=dict(state='FIRST_ORIGINAL_COPIED_PENDING_ACCEPTANCE',task_id=task,node=node,original_exit_code=0,
        original_exit_token_matches=True,original_bytes=len(b),original=path.relative_to(LOCAL).as_posix())
    save('first_copy',out);return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('prepare','submit','collect'));p.add_argument('--node',choices=worker.NODES)
    args=p.parse_args()
    if (args.node is not None)!=(args.action=='submit'): p.error('only submit requires one node')
    code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve(): raise RuntimeError('canonical cwd required')
        result=prepare() if args.action=='prepare' else submit(args.node) if args.action=='submit' else collect()
        code=0
    except Exception as e:
        result=dict(state='STOP_NO_LATER_REQUEST_OR_REPLAY',error_type=type(e).__name__,error=str(e))
    finally:
        for k in access.PASSWORD_ENVIRONMENTS: os.environ.pop(k,None)
    print(json.dumps(result,sort_keys=True,allow_nan=False));return code


if __name__=='__main__': raise SystemExit(main())
