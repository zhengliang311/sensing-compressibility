"""One new scalar comparison preparation; a separate sole Scheduleurm write."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access
import stage1_t4124_lower_shared_boundary_20261018 as worker

LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / 'logs/stage1_t4124_shared_boundary_dispatch_20261018_r1'
STATE = Path(r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\state')
CLI = r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
NAME = 'stage1_t4124_lower_shared_boundary_20261018.py'
SIGNATURE = 'sensing-compressibility/t4124-lower-shared-boundary-20261018-r1'
NODES = tuple('node%03d'%i for i in range(1,7))
ENV = dict(PYTHONDONTWRITEBYTECODE='1', OMP_NUM_THREADS='1', OPENBLAS_NUM_THREADS='1', MKL_NUM_THREADS='1',
    PYTHONPATH=':'.join(path.as_posix() for path in (worker.SNAPSHOT, worker.BISECT,
        worker.ROOT/'code_snapshots/stage1_v10k_seq17_half2_freshcore_20261016/scripts/revision',
        worker.ROOT/'code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision')))
INSTALL = r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):raise RuntimeError('new comparison install host/account differs')
snapshot,output=map(pathlib.Path,sys.argv[1:3]);members=json.loads(sys.argv[3])
if output.exists() or not output.parent.is_dir():raise RuntimeError('new scalar comparison output unavailable')
snapshot.mkdir();installed=[]
for name,encoded in members:
    body=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(body)
    if (snapshot/name).read_bytes()!=body:raise RuntimeError('new comparison source copy differs')
    installed.append(dict(name=name,bytes=len(body)))
print(json.dumps(dict(state='NEW_SCALAR_COMPARISON_MEMBERS_INSTALLED_ONLY',installed=installed),sort_keys=True))
'''
VISIBLE = r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];members=json.loads(sys.argv[2]);inputs=json.loads(sys.argv[3]);output=pathlib.Path(sys.argv[4])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('new comparison node/account differs')
def readable(p):return pathlib.Path(p).is_file() and os.access(p,os.R_OK)
if output.exists() or not all(readable(p) and pathlib.Path(p).stat().st_size==size for p,size in members) or not all(readable(p) for p in inputs):raise RuntimeError('new comparison input/source/output visibility differs')
memory=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
print(json.dumps(dict(state='NEW_SCALAR_COMPARISON_VISIBILITY_ONLY',node=node,uid=1004,gid=1008,
 source_and_inputs_visible=True,output_unoccupied=True,mem_available_kib=memory,
 affinity_cpu_count=len(os.sched_getaffinity(0)),resource_ready_at_capture=memory>=1048576 and len(os.sched_getaffinity(0))>=1,
 scalar_payloads_read=False,scientific_execution=False),sort_keys=True))
'''


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def absent():
    queue = json.loads((STATE/'queue.json').read_text())
    if any(task.get('signature')==SIGNATURE or NAME in task.get('cmd','') for task in queue['tasks']):
        raise RuntimeError('new comparison task identity already exists')


def request(session, label, source, *args, node=None):
    cmd = access.transport.python_command(source, *args, environment=ENV)
    reply = session.node(node,cmd,timeout=45) if node else session.login(cmd,timeout=45)
    save(label, dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
        stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError('new comparison request incomplete; stop all further remote action')
    return json.loads(reply.stdout)


def prepared_task(pool):
    command = shlex.join(['timeout','300s','env',*[key+'='+value for key,value in ENV.items()],
        worker.PYTHON,'-B',(worker.SNAPSHOT/NAME).as_posix()])
    argv = [CLI,'submit','--description','TAMU new lower scalar shared-boundary comparison',
        '--cmd',command,'--cwd',worker.ROOT.as_posix(),'--signature',SIGNATURE,'--project','sensing-compressibility',
        '--cpu','1','--ram-mb','1024','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
        '--allow-no-ckpt','--skip-launch-staging','--env-spec','none']
    for node in pool:
        argv.extend(('--allowed-node',node))
    return dict(command=command,argv=argv,allowed_nodes=list(pool),output=worker.OUTPUT.as_posix())


def prepare():
    absent()
    acceptance = json.loads((LOCAL/'logs/stage1_t8405_lower_scientific_child_acceptance_20261018_r1.json').read_text())
    independent = json.loads((LOCAL/'logs/stage1_t8405_lower_child_independent_qualification_20261018_r1.json').read_text())
    if (acceptance.get('state'),acceptance.get('task_id'),acceptance.get('interval'),independent.get('state')) != (
            'SCIENTIFICALLY_ACCEPTED_CHILD_ONLY','t8405',[.95625,.959375],'PASS_SCIENTIFICALLY_ACCEPTED_CHILD_ONLY'):
        raise RuntimeError('real lower main and independent acceptance required')
    body = (LOCAL/'scripts/revision'/NAME).read_bytes()
    ast.parse(body,feature_version=(3,10))
    binding = json.dumps(dict(lower_acceptance=acceptance,source_reference_task='t7322',
        reference_is_failed_diagnostic_only=True),sort_keys=True).encode()
    members = [(NAME,body),('binding.json',binding)]
    save('preparation_intent',dict(state='CONSUMED_BEFORE_SESSION',snapshot=worker.SNAPSHOT.as_posix(),
        output=worker.OUTPUT.as_posix(),lower_task='t8405',scientific_execution=False))
    keys = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    ready=[]
    with access.KeyObservationSession(keys) as session:
        wire=json.dumps([(name,base64.b64encode(data).decode()) for name,data in members])
        installed=request(session,'installation',INSTALL,worker.SNAPSHOT.as_posix(),worker.OUTPUT.as_posix(),wire)
        expected=[dict(name=name,bytes=len(data)) for name,data in members]
        if installed!=dict(state='NEW_SCALAR_COMPARISON_MEMBERS_INSTALLED_ONLY',installed=expected):
            raise RuntimeError('new scalar comparison member installation differs')
        sizes=[((worker.SNAPSHOT/name).as_posix(),len(data)) for name,data in members]
        inputs=[prefix.with_suffix(ext).as_posix() for prefix in (worker.LOWER,worker.REFERENCE) for ext in ('.json','.npz')]
        inputs += [(worker.BISECT/'stage1_t4124_bisect_midpoint_20261018.py').as_posix()]
        for node in NODES:
            facts=request(session,node,VISIBLE,node,json.dumps(sizes),json.dumps(inputs),worker.OUTPUT.as_posix(),node=node)
            if (facts.get('state'),facts.get('node'),facts.get('source_and_inputs_visible'),facts.get('output_unoccupied'),
                    facts.get('scalar_payloads_read'),facts.get('scientific_execution')) != (
                    'NEW_SCALAR_COMPARISON_VISIBILITY_ONLY',node,True,True,False,False):
                raise RuntimeError('new scalar comparison visibility capture differs')
            if facts['resource_ready_at_capture']:
                ready.append(node)
    if not ready:
        raise RuntimeError('no resource-ready scalar comparison node; no queue write')
    prepared=dict(state='NEW_SCALAR_COMPARISON_PREPARED_NOT_SUBMITTED',task=prepared_task(ready),
        capacity_reserved=False,existing_runtime_reused=True)
    save('prepared',prepared)
    return prepared


def submit():
    p=json.loads(Path(str(BASE)+'.prepared.json').read_text())
    task=p['task'];pool=task['allowed_nodes']
    if (p.get('state')!='NEW_SCALAR_COMPARISON_PREPARED_NOT_SUBMITTED' or not pool
            or any(node not in NODES for node in pool) or task!=prepared_task(pool)):
        raise RuntimeError('sole queue write must match the actually prepared comparison')
    absent()
    save('submission_intent',dict(task,state='SOLE_COMPARISON_SUBMISSION_CONSUMED_BEFORE_CLI'))
    env=dict(os.environ,SCHEDULEURM_STATE_DIR=str(STATE),SCHEDULEURM_NODES_FILE=str(STATE/'nodes.json'))
    for name in access.PASSWORD_ENVIRONMENTS:
        env.pop(name,None)
    try:
        reply=subprocess.run(task['argv'],cwd=LOCAL,env=env,capture_output=True,text=True,timeout=60)
    except subprocess.TimeoutExpired as exc:
        save('submission_result',dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
        raise RuntimeError('comparison submit uncertain; never replay') from exc
    save('submission_result',dict(returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    ids=re.findall(r'submitted (t\d+)',reply.stdout,re.IGNORECASE)
    if reply.returncode or len(ids)!=1:
        raise RuntimeError('comparison submission unconfirmed; never replay')
    report=dict(state='NEW_SCALAR_COMPARISON_SUBMITTED_ONLY',task_id=ids[0],signature=SIGNATURE,
        output=worker.OUTPUT.as_posix(),scientific_acceptance=False,upper_submitted=False)
    save('receipt',report)
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--prepare-remote',action='store_true');mode.add_argument('--submit-prepared',action='store_true')
    args=parser.parse_args();code=2
    try:
        if Path.cwd().resolve()!=LOCAL:
            raise RuntimeError('canonical cwd required')
        if not args.prepare_remote and not args.submit_prepared:
            print(json.dumps(dict(state='LOCAL_NEW_COMPARISON_SCOPE_ONLY',scientific_execution=False)))
            return 0
        report=prepare() if args.prepare_remote else submit();code=0
    except Exception as exc:
        report=dict(state='HOLD_COMPARISON_NO_FURTHER_ACTION_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name,None)
    save('submission_disposition' if args.submit_prepared else 'preparation_disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':
    sys.exit(main())
