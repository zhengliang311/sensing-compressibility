"""First exact upper-child terminal small originals; read-only on the server."""
import base64
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_submit_stage1b_tamu_load_training_graph_once_20261018 as records
import prepare_stage1_t4124_bisect_20261018 as controller
import pull_hpc_files_nonoverwriting as pull

LOCAL = controller.LOCAL
BASE = LOCAL / 'logs/stage1_t10575_upper_terminal_readback_20261020_r1'
DESTINATION = 'logs/stage1_t10575_upper_terminal_originals_20261020_r1'
ROOT = '/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007'
TASK, NODE = 't10575', 'node006'
RUN = 't4124_cut09593750_upper_20261018_20261019T082056Z'
PREFIX = 'all4_w10_09593750_09625000_recert_r3'
EXIT_PATH = '/tmp/scheduleurm_exit_t10575_ad3ece617908499ed7430b9e.status'
TOKEN = '1792398264399881900:52052:33888'
RUN_DIRECTORY = ROOT + '/.scheduleurm_runs/stage1_v10k/' + RUN
CANONICAL = ROOT + '/figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2/' + PREFIX
FILES = ((RUN_DIRECTORY+'/exit.json', 'run_exit.json'),
    (RUN_DIRECTORY+'/published.json', 'run_published.json'),
    (ROOT+'/.scheduleurm_claims/stage1_v10k/'+PREFIX+'/complete.json', 'claim_complete.json'),
    (CANONICAL+'.json', PREFIX+'.json'), (CANONICAL+'.time.txt', PREFIX+'.time.txt'),
    (RUN_DIRECTORY+'/solver.stdout.log', 'run_solver.stdout.log'),
    (RUN_DIRECTORY+'/solver.stderr.log', 'run_solver.stderr.log'))
EXPECTED = dict(execution_protocol='scheduleurm_t4124_bisect_v1',scheduler_task_id=TASK,
    run_id=RUN,node=NODE,phase='upper',sequence=17,half=2,prefix=PREFIX,interval=[.959375,.9625],
    failed_source_task_id='t4124',reference_diagnostic_task_id='t7322',
    recovery_parent_interval=[.95625,.9625],boundary=.959375,accepted_midpoint_task_id='t8400',
    tol=1e-9,residual_gate=1e-7)
SOURCE = 'FILES='+repr(FILES)+'\nEXPECTED='+repr(EXPECTED)+'\n' + r'''
import base64,hashlib,json,os,pathlib,socket
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node006',1004,1008):
    raise RuntimeError('exact new upper node/account differs')
def small(path,limit,empty=False):
    with pathlib.Path(path).open('rb') as stream:body=stream.read(limit+1)
    if len(body)>limit or (not body and not empty):raise RuntimeError('upper small original missing/oversized')
    return body
exit_body=small('/tmp/scheduleurm_exit_t10575_ad3ece617908499ed7430b9e.status',4096)
fields=exit_body.decode().strip().split('\t')
if len(fields)!=3 or fields[2]!='1792398264399881900:52052:33888' or int(fields[0])!=0:
    raise RuntimeError('upper original scheduler exit/token differs')
originals=[];total=0
for remote,name in FILES:
    body=small(remote,65536,empty=name=='run_solver.stderr.log');total+=len(body)
    if total>360448:raise RuntimeError('upper aggregate original bound exceeded')
    if name in ('run_exit.json','run_published.json','claim_complete.json'):
        value=json.loads(body)
        if any(value.get(k)!=v for k,v in EXPECTED.items()):raise RuntimeError('upper original metadata identity differs')
    originals.append(dict(name=name,remote_path=remote,bytes=len(body),
        sha256=hashlib.sha256(body).hexdigest(),data_base64=base64.b64encode(body).decode('ascii')))
report=dict(state='NEW_UPPER_SEVEN_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE',task_id='t10575',
    node='node006',uid=1004,gid=1008,original_scheduler_exit=exit_body.decode(),
    original_bytes=total,originals=originals,arrays_read=False,scientific_execution=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>524288:raise RuntimeError('upper response bound exceeded')
print(encoded)
'''


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False)
        stream.write('\n')


def run_once():
    if Path.cwd().resolve()!=LOCAL.resolve() or (LOCAL/DESTINATION).exists():
        raise RuntimeError('canonical cwd and unused upper destination required')
    receipt=json.loads((LOCAL/(controller.BASE+'.upper.receipt.json')).read_text())
    prepared=json.loads((LOCAL/(controller.BASE+'.upper.prepared.json')).read_text())
    task=records.exact_queue_records([TASK])[TASK]
    if (receipt.get('task_id'),receipt.get('run_id'),receipt.get('phase'),receipt.get('prefix'),receipt.get('interval'))!=(TASK,RUN,'upper',PREFIX,[.959375,.9625]):
        raise RuntimeError('sole original upper receipt differs')
    if (task.get('status'),task.get('exit_code'),task.get('node'),task.get('exit_status_path'),task.get('exit_status_token'),task.get('cwd'),task.get('cmd'),task.get('signature'))!=('done',0,NODE,EXIT_PATH,TOKEN,ROOT,prepared['command'],controller.signature('upper')):
        raise RuntimeError('exact original upper terminal identity differs')
    save('intent',dict(state='CONSUMED_BEFORE_SESSION',task_id=TASK,node=NODE,files=FILES,
        destination=DESTINATION,remote_requests_max=1,arrays_read=False))
    keys={name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with controller.access.KeyObservationSession(keys) as session:
        reply=session.node(NODE,controller.access.transport.python_command(SOURCE,
            environment={'PYTHONDONTWRITEBYTECODE':'1'}),timeout=45)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode())>524288:
            raise RuntimeError('upper selected request incomplete; no later request or replay')
        observed=json.loads(reply.stdout)
    if (observed.get('state'),observed.get('task_id'),observed.get('node'),observed.get('uid'),observed.get('gid'),observed.get('arrays_read'),observed.get('scientific_execution'))!=('NEW_UPPER_SEVEN_ORIGINALS_CAPTURED_PENDING_ACCEPTANCE',TASK,NODE,1004,1008,False,False):
        raise RuntimeError('retained upper original scope differs')
    if tuple((i['remote_path'],i['name']) for i in observed['originals'])!=FILES:
        raise RuntimeError('retained upper original file list differs')
    for item in observed['originals']:
        body=base64.b64decode(item['data_base64'],validate=True)
        if len(body)!=item['bytes'] or len(body)>65536:raise RuntimeError('upper original byte count differs')
        spec=pull.make_spec(remote_path=item['remote_path'],local_path=DESTINATION+'/'+item['name'],
            expected_sha256=item['sha256'],expected_bytes=item['bytes'],repo_root=LOCAL,
            origin='first t10575 upper terminal originals')
        temporary=pull.create_owned_temp(spec.local_path,LOCAL)
        try:
            with temporary.open('wb') as stream:stream.write(body)
            pull.verify_download(temporary,spec,len(body));pull.install_exclusively(temporary,spec,LOCAL)
        finally:temporary.unlink(missing_ok=True)
    if sum(i['bytes'] for i in observed['originals'])!=observed['original_bytes']:
        raise RuntimeError('upper aggregate byte count differs')
    return dict(state='SEVEN_UPPER_ORIGINALS_FIRST_COPY_BYTE_VERIFIED_PENDING_ACCEPTANCE',
        task_id=TASK,node=NODE,run_id=RUN,prefix=PREFIX,interval=[.959375,.9625],
        original_files=7,original_bytes=observed['original_bytes'],destination=DESTINATION,
        original_scheduler_exit_code=0,arrays_read=False,scientific_acceptance=False)


if __name__=='__main__':
    code=2
    try:
        if sys.argv[1:]!=['--execute']:raise RuntimeError('explicit execute required')
        report=run_once();code=0
    except Exception as exc:
        report=dict(state='HOLD_UPPER_READBACK_NO_LATER_REMOTE_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in controller.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report)
    print(json.dumps(report,sort_keys=True))
    raise SystemExit(code)
