"""Build one separate SLEPc library; never construct an EPS or scientific matrix."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time

NAME = 'stage1_v10k_seq8_inner_true_residual_exclusive_build_20261108_r1'
ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT = ROOT / 'code_snapshots' / NAME
OUTPUT = ROOT / 'data' / NAME
ORIGINAL = Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2')
BUILD = Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1')
SOURCE = BUILD / 'src'
PETSC = Path('/cm/shared/apps/petsc-3.14.0')
ARCH = 'test'
LIBRARY_DIRECTORY = SOURCE / ARCH / 'lib'
PETSC_LIBRARY = PETSC / ARCH / 'lib/libpetsc.so.3.14.0'
NODES = tuple('node%03d' % n for n in range(1, 7))
CPU, RAM_MIB, TIMEOUT = 4, 8192, 7200
ANCHOR = '  ierr = EPSSetConvergenceTest(ctx->eps,eps->conv);CHKERRQ(ierr);'
MARKER = 'SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1'
# A local block needs no guessed private field or edit to the function prologue.
# It runs in the actual original auxiliary-EPS setup path, before its later setup.
PATCH = '''
  {
    PetscBool scomp_outer_true_residual, scomp_inner_true_residual;
    ierr = EPSGetTrueResidual(eps,&scomp_outer_true_residual);CHKERRQ(ierr);
    ierr = EPSSetTrueResidual(ctx->eps,scomp_outer_true_residual);CHKERRQ(ierr);
    ierr = EPSGetTrueResidual(ctx->eps,&scomp_inner_true_residual);CHKERRQ(ierr);
    ierr = PetscPrintf(PetscObjectComm((PetscObject)eps),"SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1 outer=%d inner=%d\\n",(int)scomp_outer_true_residual,(int)scomp_inner_true_residual);CHKERRQ(ierr);
    if (scomp_inner_true_residual != scomp_outer_true_residual) SETERRQ(PetscObjectComm((PetscObject)eps),PETSC_ERR_PLIB,"inner true-residual propagation differs");
  }
'''

BINDING_PROBE = r'''
import json,os,pathlib,re,sys
import numpy
import slepc4py
slepc4py.init([])
from petsc4py import PETSc
from slepc4py import SLEPc
new=pathlib.Path(sys.argv[1]).resolve();old=pathlib.Path(sys.argv[2]).resolve()
with open('/proc/self/maps') as stream:lines=stream.read(262145)
if len(lines.encode())>262144:raise RuntimeError('mapped-library report exceeds fixed bound')
paths={line.split(None,5)[5].strip() for line in lines.splitlines() if len(line.split(None,5))==6}
libs=sorted(str(pathlib.Path(p).resolve()) for p in paths if re.search(r'/libslepc[^/ ]*\.so',p))
petsc=sorted(str(pathlib.Path(p).resolve()) for p in paths if re.search(r'/libpetsc[^/ ]*\.so',p))
if len(libs)!=1 or pathlib.Path(libs[0]).parent!=new or petsc!=[str(old)]:
 raise RuntimeError('actual new SLEPc/original PETSc mapping differs')
if list(SLEPc.Sys.getVersion())!=[3,14,2] or list(PETSc.Sys.getVersion())!=[3,14,0]:
 raise RuntimeError('same numerical versions required')
methods={key:callable(getattr(SLEPc.EPS,key,None)) for key in ('setTrueResidual','getTrueResidual')}
if not all(methods.values()):raise RuntimeError('original Python true-residual interfaces unavailable')
print(json.dumps(dict(new_slepc_mapped=libs[0],original_petsc_mapped=petsc[0],
 python=str(pathlib.Path(sys.executable).resolve()),numpy=numpy.__version__,
 petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()),interfaces=methods,
 numpy_imported_first=True,EPS_PC_matrix_constructed=False,inner_runtime_observed=False,
 scientific_arrays_read=False),sort_keys=True))
'''


def binding_definition():
    return dict(schema=NAME,case='build',original_source=ORIGINAL.as_posix(),exclusive_base=BUILD.as_posix(),
        source=SOURCE.as_posix(),library_directory=LIBRARY_DIRECTORY.as_posix(),PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,
        original_petsc_library=PETSC_LIBRARY.as_posix(),patch_source='src/eps/impls/krylov/krylovschur/ks-slice.c',
        original_patch_source_bytes=60991,unique_anchor=ANCHOR,marker=MARKER,
        source_copy_excludes=['test','.git','.hg','__pycache__','*.o','*.a','*.so','*.so.*','*.pyc','configure.log','make.log'],
        build_commands=[['./configure'],['/usr/bin/make','-j4']],
        execution=dict(cpu_cores=CPU,ram_mib=RAM_MIB,timeout_seconds=TIMEOUT,BLAS_threads=1,
            timeout_kill_after_seconds=30,configure_timeout_seconds=600,make_timeout_seconds=6300,
            max_auto_retry=0,result_sync=False,build_is_software_only=True),
        interface_scope='Import and actual new-library mapping only; no EPS or matrix. Inner runtime getter remains unobserved.',
        scientific_solve_released=False)


def source_inputs():
    return {
        'configure':dict(path=(ORIGINAL/'configure').as_posix(),max_bytes=1048576,executable=True),
        'makefile':dict(path=(ORIGINAL/'makefile').as_posix(),max_bytes=1048576),
        'patch_source':dict(path=(ORIGINAL/'src/eps/impls/krylov/krylovschur/ks-slice.c').as_posix(),max_bytes=262144,existing_observed_size=60991),
        'petsc_variables':dict(path=(PETSC/ARCH/'lib/petsc/conf/petscvariables').as_posix(),max_bytes=262144,existing_observed_size=6780),
        'mpicc':dict(path=(PETSC/ARCH/'bin/mpicc').as_posix(),max_bytes=1048576,executable=True),
        'mpicxx':dict(path=(PETSC/ARCH/'bin/mpicxx').as_posix(),max_bytes=1048576,executable=True),
        'mpif90':dict(path=(PETSC/ARCH/'bin/mpif90').as_posix(),max_bytes=1048576,executable=True),
        'make':dict(path='/usr/bin/make',max_bytes=4194304,executable=True),
        'timeout':dict(path='/usr/bin/timeout',max_bytes=4194304,executable=True),
        'ar':dict(path='/usr/bin/ar',max_bytes=4194304,executable=True),
        'ranlib':dict(path='/usr/bin/ranlib',max_bytes=4194304,executable=True)}


def patch_source(text):
    if text.count(ANCHOR)!=1 or MARKER in text:
        raise RuntimeError('the recorded unique auxiliary-EPS anchor differs or new patch already exists')
    return text.replace(ANCHOR, ANCHOR + PATCH, 1)


def ignored_source_entries(directory, names):
    excluded=set()
    for name in names:
        if name in ('.git','.hg','__pycache__','configure.log','make.log') or name.endswith(('.o','.a','.so','.pyc')) or '.so.' in name:
            excluded.add(name)
        if Path(directory)==ORIGINAL and name==ARCH:
            excluded.add(name)
    return excluded


def run_logged(argv, *, cwd, environment, output, label, timeout):
    path=output/(label+'.log')
    bounded=['/usr/bin/timeout','--kill-after=30s',str(timeout)+'s',*argv]
    print(json.dumps(dict(event='build_phase_started',phase=label,argv=bounded)),flush=True)
    with path.open('xb') as stream:
        result=subprocess.run(bounded,cwd=cwd,env=environment,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,check=False)
    if result.returncode:
        with path.open('rb') as stream:
            stream.seek(max(0,path.stat().st_size-8192)); tail=stream.read().decode('utf-8',errors='replace')
        print(json.dumps(dict(event='build_phase_failed',phase=label,returncode=result.returncode,tail=tail)),flush=True)
        raise RuntimeError('exclusive build phase failed: '+label)
    print(json.dumps(dict(event='build_phase_complete',phase=label,returncode=0)),flush=True)
    return dict(phase=label,argv=bounded,returncode=0,log=path.as_posix(),bytes=path.stat().st_size)


def build_environment(inherited):
    result=dict(inherited,PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,SLEPC_DIR=SOURCE.as_posix())
    result['PATH']=(PETSC/ARCH/'bin').as_posix()+':'+result.get('PATH','')
    result['LD_LIBRARY_PATH']=LIBRARY_DIRECTORY.as_posix()+':'+(PETSC/ARCH/'lib').as_posix()+':'+result.get('LD_LIBRARY_PATH','')
    return result


def run_build(task,node):
    deadline=time.monotonic()+TIMEOUT
    output=OUTPUT/'build';output.mkdir(parents=True,exist_ok=False)
    BUILD.mkdir(exist_ok=False)
    shutil.copytree(ORIGINAL,SOURCE,ignore=ignored_source_entries)
    target=SOURCE/'src/eps/impls/krylov/krylovschur/ks-slice.c'
    text=target.read_text(encoding='utf-8')
    if len(text.encode('utf-8'))!=60991:
        raise RuntimeError('copied original auxiliary source size differs from observed source')
    target.write_text(patch_source(text),encoding='utf-8')
    environment=build_environment(os.environ)
    phases=[]
    for label,argv,maximum in [('configure',['./configure'],600),('make',['/usr/bin/make','-j4'],6300)]:
        # Leave time for the phase's whole-process-group kill and the outer watchdog.
        remaining=int(deadline-time.monotonic())-60
        if remaining<=0:raise RuntimeError('software build time budget exhausted before '+label)
        phases.append(run_logged(argv,cwd=SOURCE,environment=environment,output=output,label=label,timeout=min(maximum,remaining)))
    if not (LIBRARY_DIRECTORY/'libslepc.so').is_file():raise RuntimeError('exclusive built library absent')
    result=subprocess.run([PYTHON.as_posix(),'-B','-c',BINDING_PROBE,LIBRARY_DIRECTORY.as_posix(),PETSC_LIBRARY.as_posix()],
        cwd=ROOT,env=environment,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=45,check=False)
    with (output/'binding_result.json').open('x',encoding='utf-8') as stream:
        json.dump(dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr),stream,sort_keys=True)
    if result.returncode or result.stderr or len(result.stdout.encode())>32768:
        print(json.dumps(dict(event='binding_probe_failed',returncode=result.returncode,stdout=result.stdout[:8192],stderr=result.stderr[:8192])),flush=True)
        raise RuntimeError('new build binding probe failed; no alternate environment or binding retry')
    binding=json.loads(result.stdout)
    report=dict(schema=NAME,state='EXCLUSIVE_SLEPC_BUILD_AND_IMPORT_BINDING_COMPLETE_INNER_RUNTIME_STILL_UNOBSERVED',
        scheduler_task_id=task,case='build',node=node,uid=1004,gid=1008,definition=binding_definition(),phases=phases,binding=binding,
        patch_marker=MARKER,unique_anchor_replaced=1,original_environment_modified=False,PETSc_rebuilt=False,
        source_downloaded=False,EPS_PC_matrix_constructed=False,inner_runtime_observed=False,
        numerical_solve_executed=False,scientific_arrays_read=False,scientific_solve_released=False,scientific_acceptance=False)
    body=json.dumps(report,sort_keys=True,allow_nan=False)+'\n'
    if len(body.encode())>32768:raise RuntimeError('software build summary exceeds32KiB')
    with (output/'complete.json').open('x',encoding='utf-8') as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--case',choices=['build'],required=True);parser.add_argument('--write',action='store_true')
    args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',definition=binding_definition())));return 0
    import resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or Path.cwd()!=ROOT or Path(sys.executable).resolve()!=PYTHON.resolve()
            or Path(__file__).resolve()!=(SNAPSHOT/(NAME+'.py')).resolve()
            or sys.version.split()[0]!='3.10.14' or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('exclusive software build task/runtime scope differs')
    if json.loads((SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition():
        raise RuntimeError('exclusive build config differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(RAM_MIB*1024**2,hard))
    report=run_build(task,node)
    print(json.dumps(dict(state=report['state'],case='build',inner_runtime_observed=False,scientific_solve_released=False)),flush=True);return 0


if __name__=='__main__':raise SystemExit(main())
