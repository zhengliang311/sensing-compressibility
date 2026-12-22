"""New Log-only metadata opportunity; the earlier inertia capture is not repeated."""
import json
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route

BASE = route.LOCAL / 'logs/stage1_v10k_seq8_reference_log_binding_20261117_r1'
NODE = 'node003'
PROBE = r'''
import json,pathlib,re,sys
import numpy
import petsc4py
petsc4py.init([])
from petsc4py import PETSc
expected_python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python3.10'
if (str(pathlib.Path(sys.executable).resolve())!=expected_python or sys.version.split()[0]!='3.10.14'
 or numpy.__version__!='2.1.3' or tuple(PETSc.Sys.getVersion())!=(3,14,0)):
 raise RuntimeError('original runtime differs')
with open('/proc/self/maps') as stream: maps=stream.read(262145)
if len(maps.encode())>262144:raise RuntimeError('runtime map exceeds bound')
paths={line.split(None,5)[5].strip() for line in maps.splitlines() if len(line.split(None,5))==6}
petsc=sorted(str(pathlib.Path(p).resolve()) for p in paths if re.search(r'/libpetsc[^/ ]*\.so',p))
if petsc!=['/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0']:
 raise RuntimeError('original PETSc mapping differs')
rows={}
for name in ('Log','LogEvent','LogStage'):
 obj=getattr(PETSc,name,None)
 rows[name]=None if obj is None else {key:{'callable':callable(getattr(obj,key,None)),
   'doc':str(getattr(getattr(obj,key,None),'__doc__',''))[:1000]}
   for key in ('Event','Stage','getPerfInfo','getId','getActive','getTime','begin','end') if hasattr(obj,key)}
print(json.dumps(dict(state='LOG_BINDING_METADATA_ONLY',python=str(pathlib.Path(sys.executable).resolve()),
 petsc_binding=PETSc.__file__,original_petsc_mapped=petsc[0],interfaces=rows,
 event_or_matrix_created=False,solver_executed=False)))
'''
SOURCE = r'''
import json,os,socket,subprocess,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
 raise RuntimeError('original compute node/account differs')
# PYTHONPATH is the original t30952 submission command's binding, not a new environment.
env=dict(os.environ,PETSC_DIR='/cm/shared/apps/petsc-3.14.0',PETSC_ARCH='test',
 SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src',
 PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',CUDA_VISIBLE_DEVICES='-1',
 OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
env['PATH']=env['PETSC_DIR']+'/test/bin:'+env.get('PATH','')
env['LD_LIBRARY_PATH']=env['SLEPC_DIR']+'/test/lib:'+env['PETSC_DIR']+'/test/lib:'+env.get('LD_LIBRARY_PATH','')
python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
r=subprocess.run([python,'-B','-c',sys.argv[1]],env=env,stdin=subprocess.DEVNULL,
 capture_output=True,text=True,encoding='utf-8',timeout=25,check=False)
print(json.dumps(dict(state='LOG_BINDING_ONLY_CAPTURE',node='node003',uid=1004,gid=1008,
 binding_result=dict(returncode=r.returncode,stdout=r.stdout,stderr=r.stderr),
 inertia_source_reread=False,source_modified=False,compiled=False,solver_executed=False)),flush=True)
raise SystemExit(0 if r.returncode==0 and not r.stderr else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def main():
    try:
        if Path.cwd().resolve() != route.LOCAL.resolve():
            raise RuntimeError('canonical repository required')
        save('intent', dict(node=NODE, scope='Log binding import/doc metadata only'))
        with route.access.KeyObservationSession(route.keys()) as session:
            result = session.node(NODE, route.access.transport.python_command(SOURCE, PROBE), timeout=40)
            save('result', dict(gateway=session.selected_gateway, returncode=result.returncode,
                               stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > 32768:
            raise RuntimeError('selected request incomplete; no further remote action or replay')
        report = json.loads(result.stdout)
        if (report.get('state'), report.get('node'), report.get('uid'), report.get('gid')) != (
                'LOG_BINDING_ONLY_CAPTURE', NODE, 1004, 1008):
            raise RuntimeError('original metadata identity differs')
        child = report['binding_result']
        if child['returncode'] or child['stderr']:
            raise RuntimeError('Log metadata child incomplete; no replay')
        binding = json.loads(child['stdout'])
        if (binding.get('state') != 'LOG_BINDING_METADATA_ONLY'
                or binding.get('event_or_matrix_created') is not False
                or binding.get('solver_executed') is not False
                or any(report.get(key) is not False for key in (
                    'inertia_source_reread', 'source_modified', 'compiled', 'solver_executed'))):
            raise RuntimeError('original binding metadata scope differs')
        report['binding'] = binding
        save('observed', report)
        print(json.dumps(report, sort_keys=True))
        return 0
    finally:
        for key in route.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)


if __name__ == '__main__':
    raise SystemExit(main())
