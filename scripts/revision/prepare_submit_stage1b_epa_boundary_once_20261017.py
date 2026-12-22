"""Install two new EPA files and submit the sole training-boundary preparation."""
import base64
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from observe_stage1_confirmed_19391_19395_scheduler_key_once_20261015 import KeyObservationSession,PASSWORD_ENVIRONMENTS
import dispatch_stage1_v10k_parallel_v3_via_gpu2 as transport

LOCAL=Path(__file__).resolve().parents[2]
BASE=LOCAL/'logs/stage1b_epa_boundary_dispatch_20261017_r1'
ROOT='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2'
SNAPSHOT='code_snapshots/stage1b_epa_calendar_boundary_20261017_r1'
OUTPUT=ROOT+'/data/stage1b_epa_california_calendar_boundary_20261017_r1'
NAMES=('stage1b_epa_calendar_boundary_core_20261017.py','run_stage1b_epa_calendar_boundary_20261017.py')
PYTHON='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
CLI=r'C:\Users\Liang\Documents\Codex\tools\scheduleurm\scheduleurm.cmd'
NODES=tuple(f'node{i:03d}' for i in range(1,7))
INSTALL_SOURCE=r'''
import base64,json,os,pathlib,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('EPA install host/account differs')
root=pathlib.Path(sys.argv[1]);snapshot=root/sys.argv[2];output=pathlib.Path(sys.argv[3]);members=json.loads(sys.argv[4])
if output.exists():raise RuntimeError('EPA output identity occupied; no replay')
if not (root/'data').is_dir():raise RuntimeError('formal data parent absent')
snapshot.mkdir(exist_ok=False);installed=[]
for name,encoded in members:
    data=base64.b64decode(encoded)
    with (snapshot/name).open('xb') as stream:stream.write(data)
    if (snapshot/name).read_bytes()!=data:raise RuntimeError('new EPA source copied-byte comparison failed')
    installed.append(dict(name=name,bytes=len(data)))
print(json.dumps(dict(state='NEW_EPA_SOURCE_INSTALLED_ONLY',installed=installed),sort_keys=True))
'''
NODE_SOURCE=r'''
import json,os,pathlib,socket,sys
node=sys.argv[1];snapshot=pathlib.Path(sys.argv[2]);expected=json.loads(sys.argv[3])
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
    raise RuntimeError('EPA node preparation host/account differs')
import numpy,pandas
runtime=dict(python=sys.version.split()[0],numpy=numpy.__version__,pandas=pandas.__version__)
if (runtime['python'],runtime['numpy'])!=('3.10.14','2.1.3'):raise RuntimeError('EPA original runtime differs')
visible=all((snapshot/name).is_file() and (snapshot/name).stat().st_size==size for name,size in expected.items())
source=pathlib.Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-node007/data/epa/hourly_pm25_2018_2024/series')
inputs=all((source/name).is_file() for name in ('california_L0_2018_2024_gmt_site_hourly_arrays.pkl','california_L0_2018_2024_gmt_site_metadata.csv'))
mem=next(int(line.split()[1]) for line in pathlib.Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
affinity=len(os.sched_getaffinity(0));ready=visible and inputs and mem>=4194304 and affinity>=1
print(json.dumps(dict(state='READY_NEW_EPA_PREPARATION_ONLY' if ready else 'HELD_NEW_EPA_PREPARATION_ONLY',
 node=node,runtime=runtime,new_sources_visible=visible,input_files_visible=inputs,
 mem_available_kib=mem,affinity_logical_cpu_count=affinity,scientific_execution=False),sort_keys=True))
'''


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True);stream.write('\n')


def request(connection,label,source,*args,node=None):
    command=transport.python_command(source,*args,environment={'PYTHONDONTWRITEBYTECODE':'1','OMP_NUM_THREADS':'1','OPENBLAS_NUM_THREADS':'1','MKL_NUM_THREADS':'1'})
    reply=connection.node(node,command,timeout=45) if node else connection.login(command,timeout=45)
    save(label,dict(selected_gateway=connection.selected_gateway,returncode=reply.returncode,stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode())>65536:
        raise RuntimeError(label+' incomplete; no further remote action or replay')
    return json.loads(reply.stdout)


def main():
    report=dict(state='EPA_PREPARATION_PENDING',scientific_acceptance=False);code=2
    try:
        if Path.cwd().resolve()!=LOCAL.resolve():raise RuntimeError('canonical cwd required')
        members=[(name,base64.b64encode((LOCAL/'scripts/revision'/name).read_bytes()).decode()) for name in NAMES]
        expected={name:len(base64.b64decode(data)) for name,data in members}
        save('preparation_intent',dict(state='CONSUMED_BEFORE_SESSION',snapshot=SNAPSHOT,output=OUTPUT,
             created_utc=datetime.datetime.now(datetime.timezone.utc).isoformat()))
        keys={label:Path(r'C:\Users\Liang\.ssh\id_ed25519') for label in ('GPU2','GPU1','311linux','HPC')}
        ready=[]
        with KeyObservationSession(keys) as connection:
            installed=request(connection,'installation_result',INSTALL_SOURCE,ROOT,SNAPSHOT,OUTPUT,json.dumps(members))
            if installed.get('installed')!=[dict(name=name,bytes=expected[name]) for name in NAMES]:
                raise RuntimeError('new EPA installation result differs')
            for node in NODES:
                result=request(connection,'prepared_'+node,NODE_SOURCE,node,ROOT+'/'+SNAPSHOT,json.dumps(expected),node=node)
                if result.get('state')=='READY_NEW_EPA_PREPARATION_ONLY':ready.append(node)
        if not ready:raise RuntimeError('no current node can consume the new EPA prerequisites; no submission')
        command=shlex.join(['timeout','3600s','env','PYTHONDONTWRITEBYTECODE=1','OMP_NUM_THREADS=1',
            'MKL_NUM_THREADS=1','OPENBLAS_NUM_THREADS=1',PYTHON,'-B',ROOT+'/'+SNAPSHOT+'/'+NAMES[1],'--write'])
        signature='sensing-compressibility/epa-calendar-boundary-20261017-r1'
        save('submission_intent',dict(state='SOLE_EPA_SUBMISSION_CONSUMED_BEFORE_CLI',command=command,
             allowed_nodes=ready,cpu_cores=1,ram_mb=4096,max_auto_retry=0,result_sync=False))
        args=[CLI,'submit','--description','EPA training-only calendar boundary and three training folds',
              '--cmd',command,'--cwd',ROOT,'--signature',signature,'--project','sensing-compressibility',
              '--cpu','1','--ram-mb','4096','--vram','0','--max-auto-retry','0','--protect-from-auto-eviction',
              '--allow-no-ckpt','--skip-launch-staging','--env-spec','none']
        for node in ready:args.extend(['--allowed-node',node])
        try:
            result=subprocess.run(args,cwd=LOCAL,capture_output=True,text=True,timeout=60)
        except subprocess.TimeoutExpired as exc:
            save('submission_result',dict(uncertain=True,stdout=str(exc.stdout),stderr=str(exc.stderr)))
            raise RuntimeError('EPA submission outcome uncertain; never replay') from exc
        save('submission_result',dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr))
        ids=re.findall(r'submitted (t\d+)',result.stdout,re.IGNORECASE)
        if result.returncode or len(ids)!=1:raise RuntimeError('EPA sole submission unconfirmed; never replay')
        report.update(state='EPA_BOUNDARY_SUBMITTED_ONLY',task_id=ids[0],signature=signature,
                      allowed_nodes=ready,output=OUTPUT,snapshot=SNAPSHOT)
        save('receipt',report);code=0
    except Exception as exc:
        report.update(state='HOLD_EPA_NO_RECONNECT_OR_REPLAY',error_type=type(exc).__name__,error=str(exc))
    finally:
        for name in PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report)
    print(json.dumps(report,sort_keys=True))
    return code


if __name__=='__main__':sys.exit(main())
