"""One missing event-registration/statistics observation; no matrix or solver."""
import json
import math
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route

NAME = 'stage1_v10k_seq8_reference_event_stats_20261125_r1'
BASE = route.LOCAL / ('logs/' + NAME)
NODE = 'node003'
SCRIPT = 'scripts/revision/observe_stage1_v10k_seq8_reference_event_stats_once_20261125_r1.py'
CONFIG = 'configs/' + NAME + '.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
SOURCE_FILES = (
    'src/mat/interface/dlregismat.c',
    'src/ksp/ksp/interface/dlregisksp.c',
    'src/ksp/pc/interface/dlregispc.c',
)
EMPTY_EVENT = 'SCOMP_Seq8_EmptyStats_20261125_R1'

PROBE = r'''
import json,pathlib,re,sys,time
import numpy
import petsc4py
petsc4py.init([])
from petsc4py import PETSc
expected_python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python3.10'
if (str(pathlib.Path(sys.executable).resolve())!=expected_python or sys.version.split()[0]!='3.10.14'
 or numpy.__version__!='2.1.3' or tuple(PETSc.Sys.getVersion())!=(3,14,0)):
 raise RuntimeError('original runtime differs')
with open('/proc/self/maps') as stream: maps=stream.read(262145)
if len(maps.encode())>262144:raise RuntimeError('runtime map exceeds fixed bound')
paths={line.split(None,5)[5].strip() for line in maps.splitlines() if len(line.split(None,5))==6}
petsc=sorted(str(pathlib.Path(p).resolve()) for p in paths if re.search(r'/libpetsc[^/ ]*\.so',p))
if petsc!=['/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0']:
 raise RuntimeError('original PETSc mapping differs')
PETSc.Log.begin()
event=PETSc.Log.Event('SCOMP_Seq8_EmptyStats_20261125_R1')
before=event.getPerfInfo()
print(json.dumps(dict(state='EMPTY_EVENT_BEFORE',perf_type=type(before).__name__,perf_info=before),allow_nan=False),flush=True)
started=time.monotonic()
event.begin()
event.end()
elapsed=time.monotonic()-started
after=event.getPerfInfo()
print(json.dumps(dict(state='EMPTY_EVENT_STATS_READY',event_name='SCOMP_Seq8_EmptyStats_20261125_R1',
 perf_type=type(after).__name__,perf_info=after,wall_seconds=elapsed,
 begin_end_pairs=1,matrix_constructed=False,solver_executed=False),allow_nan=False),flush=True)
# The parent must receive the flushed statistics before allowing this child to exit.
# This does NOT test asynchronous flush from inside a long PETSc C call.
if sys.stdin.readline()!='finish\n':raise RuntimeError('statistics-received acknowledgement absent')
print(json.dumps(dict(state='EMPTY_EVENT_CHILD_COMPLETE',acknowledgement_received=True,
 original_petsc_mapped=petsc[0],python=str(pathlib.Path(sys.executable).resolve()),
 matrix_constructed=False,solver_executed=False),allow_nan=False),flush=True)
'''

SOURCE = r'''
import json,os,pathlib,re,resource,socket,subprocess,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
 raise RuntimeError('approved original compute node/account differs')
root=pathlib.Path('/cm/shared/apps/petsc-3.14.0')
files=json.loads(sys.argv[2]);registrations={}
symbols=r'\b(?:MAT_CholeskyFactor\w*|MAT_Solve|KSP_SetUp|KSP_Solve|PC_SetUp|PC_Apply)\b'
for rel in files:
 path=root/rel
 if not path.is_file():
  registrations[rel]=dict(state='not_present',rows=[]);continue
 with path.open('rb') as stream:data=stream.read(262145)
 if len(data)>262144:raise RuntimeError('registration source exceeds fixed256KiB bound')
 body=data.decode('utf-8');rows=[]
 for match in re.finditer(r'PetscLogEventRegister\([^;]{0,1000};',body):
  if re.search(symbols,match.group()):
   rows.append(dict(line=body.count('\n',0,match.start())+1,statement=match.group().strip()))
 if len(rows)>24:raise RuntimeError('registration matches exceed fixed bound')
 registrations[rel]=dict(state='observed',rows=rows)
env=dict(os.environ,PETSC_DIR='/cm/shared/apps/petsc-3.14.0',PETSC_ARCH='test',
 SLEPC_DIR='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src',
 PYTHONPATH='/home/zhengliang01/scheduleurm_work/python_pkgs/slepc314-current',CUDA_VISIBLE_DEVICES='-1',
 OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
env['PATH']=env['PETSC_DIR']+'/test/bin:'+env.get('PATH','')
env['LD_LIBRARY_PATH']=env['SLEPC_DIR']+'/test/lib:'+env['PETSC_DIR']+'/test/lib:'+env.get('LD_LIBRARY_PATH','')
_,hard=resource.getrlimit(resource.RLIMIT_AS)
resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,hard))
python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
argv=['/usr/bin/timeout','--kill-after=10s','240s',python,'-B','-c',sys.argv[1]]
process=subprocess.Popen(argv,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
 text=True,encoding='utf-8')
lines=[];received_live=False;handshake_error=None
try:
 for unused in range(2):
  line=process.stdout.readline(16385);lines.append(line)
  if not line or len(line.encode())>16384 or not line.endswith('\n'):
   raise RuntimeError('bounded empty-event record absent or incomplete')
 ready=json.loads(lines[1])
 if ready.get('state')!='EMPTY_EVENT_STATS_READY':raise RuntimeError('empty-event statistics are not ready')
 received_live=process.poll() is None
 if not received_live:raise RuntimeError('statistics were not received before child termination')
 process.stdin.write('finish\n');process.stdin.flush()
except Exception as error:
 handshake_error=type(error).__name__+': '+str(error)
finally:
 process.stdin.close();process.stdin=None
 try:rest,stderr=process.communicate(timeout=255)
 except subprocess.TimeoutExpired:
  process.kill();rest,stderr=process.communicate()
  handshake_error='bounded timeout child did not terminate'
 lines.append(rest)
child=dict(returncode=process.returncode,stdout=''.join(lines),stderr=stderr,
 stats_received_while_child_waited=received_live,handshake_error=handshake_error)
report=dict(state='EVENT_REGISTRATION_EMPTY_STATS_CAPTURE',node='node003',uid=1004,gid=1008,
 registrations=registrations,child_result=child,inertia_body_reread=False,interface_existence_requeried=False,
 source_modified=False,compiled=False,matrix_constructed=False,solver_executed=False,
 long_call_interruption_flush_verified=False,independent_inertia_timing_bound=False)
print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True)
raise SystemExit(0 if child['returncode']==0 and not stderr and not handshake_error else 2)
'''


def binding_definition():
    return dict(schema=NAME,node=NODE,source_files=list(SOURCE_FILES),empty_event=EMPTY_EVENT,
        original_python='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python',
        original_petsc='/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0',
        limits=dict(request_seconds=300,child_seconds=240,kill_after_seconds=10,
            address_space_bytes=4294967296,threads=1,source_bytes_per_file=262144,result_bytes=65536),
        purpose='Observe missing registered event names and actual empty-event statistics plus acknowledged pre-exit flush.',
        no_matrix_or_solver=True,no_build_or_environment_modification=True,
        inertia_body_and_interface_existence_queries_retired=True,
        long_call_interruption_flush='UNRESOLVED_NOT_TESTED',
        independent_inertia_timing='UNRESOLVED_NOT_TESTED',
        reference_255dim_32_modes='NOT_RUN_NOT_RELEASED_BY_THIS_QUERY')


def save(label,value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as stream:
        json.dump(value,stream,sort_keys=True,allow_nan=False);stream.write('\n')


def qualify(report):
    if (report.get('state'),report.get('node'),report.get('uid'),report.get('gid'))!=(
            'EVENT_REGISTRATION_EMPTY_STATS_CAPTURE',NODE,1004,1008):
        raise RuntimeError('new observation identity differs')
    for key in ('inertia_body_reread','interface_existence_requeried','source_modified','compiled',
            'matrix_constructed','solver_executed','long_call_interruption_flush_verified',
            'independent_inertia_timing_bound'):
        if report.get(key) is not False:raise RuntimeError('new observation scope differs: '+key)
    if set(report['registrations'])!=set(SOURCE_FILES):raise RuntimeError('registration source scope differs')
    child=report['child_result']
    if child['returncode'] or child['stderr'] or child['handshake_error'] or child['stats_received_while_child_waited'] is not True:
        raise RuntimeError('empty-event child did not complete its live flush handshake')
    rows=[json.loads(line) for line in child['stdout'].splitlines()]
    if [row.get('state') for row in rows]!=['EMPTY_EVENT_BEFORE','EMPTY_EVENT_STATS_READY','EMPTY_EVENT_CHILD_COMPLETE']:
        raise RuntimeError('empty-event record sequence differs')
    before,after,complete=rows
    if (after.get('event_name')!=EMPTY_EVENT or after.get('begin_end_pairs')!=1
            or not isinstance(after.get('wall_seconds'),(int,float))
            or not math.isfinite(after['wall_seconds']) or after['wall_seconds']<0
            or complete.get('acknowledgement_received') is not True):
        raise RuntimeError('empty-event paired observation differs')
    for row in (after,complete):
        if row.get('matrix_constructed') is not False or row.get('solver_executed') is not False:
            raise RuntimeError('empty-event child exceeded software scope')
    # Preserve actual return shape/fields, rather than prescribing unobserved PETSc keys.
    for row in (before,after):
        if 'perf_info' not in row or not isinstance(row.get('perf_type'),str):
            raise RuntimeError('actual event statistics return absent')
    if (complete.get('original_petsc_mapped')!='/cm/shared/apps/petsc-3.14.0/test/lib/libpetsc.so.3.14.0'
            or complete.get('python')!='/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python3.10'):
        raise RuntimeError('empty-event original runtime binding differs')
    return dict(state='MISSING_EVENT_FACTS_CAPTURED_SOFTWARE_ONLY',before=before,after=after,
        completed=complete,source_registration_observations=report['registrations'],
        acknowledged_pre_exit_flush=True,long_call_interruption_flush_verified=False,
        independent_inertia_timing_bound=False,reference_computation='NOT_RUN')


def main():
    try:
        if Path.cwd().resolve()!=route.LOCAL.resolve():raise RuntimeError('canonical repository required')
        config=json.loads((route.LOCAL/CONFIG).read_text(encoding='utf-8'))
        if config!=binding_definition():raise RuntimeError('fixed software observation config differs')
        review=json.loads((route.LOCAL/REVIEW).read_text(encoding='utf-8'))
        if (review.get('independent'),review.get('reviewed_script'),review.get('reviewed_config'))!=('PASS',SCRIPT,CONFIG):
            raise RuntimeError('new independent observation review required')
        save('intent',dict(node=NODE,scope=config,state='CONSUMED_BEFORE_SINGLE_REQUEST'))
        with route.access.KeyObservationSession(route.keys()) as session:
            command=route.access.transport.python_command(SOURCE,PROBE,json.dumps(list(SOURCE_FILES)))
            result=session.node(NODE,command,timeout=300)
            save('result',dict(gateway=session.selected_gateway,returncode=result.returncode,
                stdout=result.stdout,stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode())>65536:
            raise RuntimeError('new selected observation incomplete; no further request or replay')
        report=json.loads(result.stdout)
        observed=qualify(report)
        save('observed',observed)
        print(json.dumps(observed,sort_keys=True,allow_nan=False));return 0
    finally:
        for key in route.access.PASSWORD_ENVIRONMENTS:os.environ.pop(key,None)


if __name__=='__main__':raise SystemExit(main())
