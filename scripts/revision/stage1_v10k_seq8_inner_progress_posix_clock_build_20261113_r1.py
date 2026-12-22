"""Build one separate bounded-progress SLEPc copy; never create an EPS or matrix."""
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

NAME = 'stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1'
ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
ORIGINAL = Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src')
BUILD = Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1')
SOURCE = BUILD / 'src'
PETSC, ARCH = Path('/cm/shared/apps/petsc-3.14.0'), 'test'
LIBRARY_DIRECTORY = SOURCE / ARCH / 'lib'
PETSC_LIBRARY = PETSC / ARCH / 'lib/libpetsc.so.3.14.0'
NODES = tuple('node%03d' % n for n in range(1, 7))
CPU, RAM_MIB, TIMEOUT = 4, 8192, 7200
ORIGINAL_PATCH_BYTES = 61673  # Prior60991B source + accepted682B true-residual insertion.
PREVIOUS_MARKER = 'SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1'
MARKER = 'SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1'
ANCHOR = '    ierr = EPSKrylovConvergence(eps,PETSC_TRUE,eps->nconv,nv-eps->nconv,beta,0.0,1.0,&k);CHKERRQ(ierr);'

# Declare POSIX clock interfaces before every header in this new translation unit.
# Standard C helpers still use no PETSc type.
# The only numerical statement in the inserted block is the original call.
PRELUDE = r'''/* SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1: bounded scalar observation only. */
#if !defined(_POSIX_C_SOURCE) || _POSIX_C_SOURCE < 200809L
#undef _POSIX_C_SOURCE
#define _POSIX_C_SOURCE 200809L
#endif
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#include <math.h>
static unsigned long scomp_ip_calls=0,scomp_ip_completed=0,scomp_ip_samples=0;
static unsigned long scomp_ip_clock_errors=0;
static double scomp_ip_first=0.0,scomp_ip_last_emit=0.0,scomp_ip_last_end=0.0;
static double scomp_ip_total=0.0,scomp_ip_max=0.0;
static double scomp_ip_clock(void)
{
  struct timespec stamp;
  if (clock_gettime(CLOCK_MONOTONIC,&stamp)) { scomp_ip_clock_errors++; return -1.0; }
  return (double)stamp.tv_sec+1e-9*(double)stamp.tv_nsec;
}
static void scomp_ip_exit_summary(void)
{
  fprintf(stdout,"SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1 event=process_exit_summary calls=%lu completed_calls=%lu sampled_pairs=%lu completed_call_seconds=%.17g maximum_call_seconds=%.17g first_monotonic=%.17g last_return_monotonic=%.17g clock_errors=%lu solver_success_not_inferred=1\n",
    scomp_ip_calls,scomp_ip_completed,scomp_ip_samples,scomp_ip_total,scomp_ip_max,scomp_ip_first,scomp_ip_last_end,scomp_ip_clock_errors);
  fflush(stdout);
}
'''

PATCH = r'''    {
      PetscInt scomp_ip_begin=eps->nconv,scomp_ip_stop=nv,scomp_ip_j;
      unsigned long scomp_ip_ordinal;
      int scomp_ip_emit;
      double scomp_ip_enter=scomp_ip_clock(),scomp_ip_start,scomp_ip_end,scomp_ip_duration;
      if (!scomp_ip_calls) { scomp_ip_first=scomp_ip_enter; atexit(scomp_ip_exit_summary); }
      scomp_ip_ordinal=++scomp_ip_calls;
      scomp_ip_emit=scomp_ip_enter>=0.0 && scomp_ip_samples<280 && (!scomp_ip_samples || scomp_ip_enter-scomp_ip_last_emit>=300.0);
      if (scomp_ip_emit) {
        scomp_ip_samples++; scomp_ip_last_emit=scomp_ip_enter;
        fprintf(stdout,"SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1 event=enter call=%lu sample=%lu unix_seconds=%lld monotonic=%.17g seconds_since_first_hook=%.17g nconv_snapshot=%lld nv=%lld candidate_start=%lld candidate_count=%lld tolerance=%.17g\n",
          scomp_ip_ordinal,scomp_ip_samples,(long long)time(NULL),scomp_ip_enter,scomp_ip_enter-scomp_ip_first,
          (long long)eps->nconv,(long long)nv,(long long)scomp_ip_begin,(long long)(scomp_ip_stop-scomp_ip_begin),(double)eps->tol);
        fflush(stdout);
      }
      scomp_ip_start=scomp_ip_clock();
    ierr = EPSKrylovConvergence(eps,PETSC_TRUE,eps->nconv,nv-eps->nconv,beta,0.0,1.0,&k);CHKERRQ(ierr);
      scomp_ip_end=scomp_ip_clock(); scomp_ip_completed++;
      scomp_ip_duration=(scomp_ip_start>=0.0 && scomp_ip_end>=scomp_ip_start)?scomp_ip_end-scomp_ip_start:0.0;
      scomp_ip_total+=scomp_ip_duration;
      if (scomp_ip_duration>scomp_ip_max) scomp_ip_max=scomp_ip_duration;
      scomp_ip_last_end=scomp_ip_end;
      if (scomp_ip_emit) {
        long long scomp_ip_finite=0,scomp_ip_nonfinite=0,scomp_ip_below=0;
        double scomp_ip_value,scomp_ip_min=0.0,scomp_ip_high=0.0;
        char scomp_ip_min_text[32]="null",scomp_ip_max_text[32]="null";
        for (scomp_ip_j=scomp_ip_begin;scomp_ip_j<scomp_ip_stop;scomp_ip_j++) {
          scomp_ip_value=(double)eps->errest[scomp_ip_j];
          if (isfinite(scomp_ip_value)) {
            if (!scomp_ip_finite || scomp_ip_value<scomp_ip_min) scomp_ip_min=scomp_ip_value;
            if (!scomp_ip_finite || scomp_ip_value>scomp_ip_high) scomp_ip_high=scomp_ip_value;
            scomp_ip_finite++;
            if (scomp_ip_value<(double)eps->tol) scomp_ip_below++;
          } else scomp_ip_nonfinite++;
        }
        if (scomp_ip_finite) {
          snprintf(scomp_ip_min_text,sizeof(scomp_ip_min_text),"%.17g",scomp_ip_min);
          snprintf(scomp_ip_max_text,sizeof(scomp_ip_max_text),"%.17g",scomp_ip_high);
        }
        fprintf(stdout,"SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1 event=return call=%lu sample=%lu unix_seconds=%lld monotonic=%.17g call_seconds=%.17g cumulative_call_seconds=%.17g maximum_call_seconds=%.17g completed_calls=%lu nconv_snapshot=%lld returned_k=%lld candidate_start=%lld candidate_count=%lld finite_count=%lld nonfinite_count=%lld error_min=%s error_max=%s errors_below_tol=%lld\n",
          scomp_ip_ordinal,scomp_ip_samples,(long long)time(NULL),scomp_ip_end,scomp_ip_duration,scomp_ip_total,scomp_ip_max,scomp_ip_completed,
          (long long)eps->nconv,(long long)k,(long long)scomp_ip_begin,(long long)(scomp_ip_stop-scomp_ip_begin),
          scomp_ip_finite,scomp_ip_nonfinite,scomp_ip_min_text,scomp_ip_max_text,scomp_ip_below);
        fflush(stdout);
      }
    }'''

BINDING_PROBE = r'''
import json,pathlib,re,sys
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
if len(libs)!=1 or pathlib.Path(libs[0]).parent!=new or petsc!=[str(old)]:raise RuntimeError('actual new SLEPc/original PETSc mapping differs')
if list(SLEPc.Sys.getVersion())!=[3,14,2] or list(PETSc.Sys.getVersion())!=[3,14,0]:raise RuntimeError('same numerical versions required')
methods={key:callable(getattr(SLEPc.EPS,key,None)) for key in ('setTrueResidual','getTrueResidual')}
if not all(methods.values()):raise RuntimeError('original Python true-residual interfaces unavailable')
print(json.dumps(dict(new_slepc_mapped=libs[0],original_petsc_mapped=petsc[0],python=str(pathlib.Path(sys.executable).resolve()),
 numpy=numpy.__version__,petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()),interfaces=methods,
 numpy_imported_first=True,EPS_PC_matrix_constructed=False,inner_runtime_observed=False,
 progress_runtime_observed=False,scientific_arrays_read=False),sort_keys=True))
'''


def binding_definition():
    return dict(schema=NAME,case='build',original_source=ORIGINAL.as_posix(),exclusive_base=BUILD.as_posix(),
        source=SOURCE.as_posix(),library_directory=LIBRARY_DIRECTORY.as_posix(),PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,
        original_petsc_library=PETSC_LIBRARY.as_posix(),patch_source='src/eps/impls/krylov/krylovschur/ks-slice.c',
        original_patch_source_bytes=ORIGINAL_PATCH_BYTES,previous_marker=PREVIOUS_MARKER,unique_anchor=ANCHOR,marker=MARKER,
        source_copy_excludes=['test','.git','.hg','__pycache__','*.o','*.a','*.so','*.so.*','*.pyc','configure.log','make.log'],
        build_commands=[['./configure'],['/usr/bin/make','-j4']],
        execution=dict(cpu_cores=CPU,ram_mib=RAM_MIB,timeout_seconds=TIMEOUT,BLAS_threads=1,
            timeout_kill_after_seconds=30,configure_timeout_seconds=600,make_timeout_seconds=6300,
            max_auto_retry=0,result_sync=False,build_is_software_only=True),
        progress=dict(first_call=True,minimum_sample_spacing_seconds=300,maximum_sampled_pairs=280,
            maximum_scalar_lines=561,each_line_bytes_upper_bound=1024,error_range='entry_nconv <= j < entry_nv',
            returned_k='actual EPSKrylovConvergence output, not independent full-spectrum count',
            time_origin='first inner convergence hook, not outer solve start',
            exit_summary='process atexit only, not solver success; absent on default SIGTERM',
            no_extra_residual_evaluation=True,no_vector_output=True,numerical_call_unchanged=True),
        interface_scope='Compile and actual new-library import mapping only; no EPS/matrix and no demonstrated C-hook runtime.',
        scientific_solve_released=False)


def source_inputs():
    return dict(configure=dict(path=(ORIGINAL/'configure').as_posix(),max_bytes=1048576,executable=True),
        makefile=dict(path=(ORIGINAL/'makefile').as_posix(),max_bytes=1048576),
        patch_source=dict(path=(ORIGINAL/'src/eps/impls/krylov/krylovschur/ks-slice.c').as_posix(),
                          max_bytes=262144,expected_derived_size=ORIGINAL_PATCH_BYTES),
        petsc_variables=dict(path=(PETSC/ARCH/'lib/petsc/conf/petscvariables').as_posix(),max_bytes=262144,existing_observed_size=6780),
        **{name:dict(path=(PETSC/ARCH/'bin'/name).as_posix(),max_bytes=1048576,executable=True) for name in ('mpicc','mpicxx','mpif90')},
        **{name:dict(path='/usr/bin/'+name,max_bytes=4194304,executable=True) for name in ('make','timeout','ar','ranlib')})


def patch_source(text):
    if text.count(ANCHOR)!=1 or text.count(PREVIOUS_MARKER)!=1 or MARKER in text:
        raise RuntimeError('preserved true-residual source or unique convergence anchor differs; no patch replay')
    return PRELUDE + '\n' + text.replace(ANCHOR,PATCH,1)


def ignored_source_entries(directory,names):
    return {name for name in names if name in ('.git','.hg','__pycache__','configure.log','make.log')
            or name.endswith(('.o','.a','.so','.pyc')) or '.so.' in name or (Path(directory)==ORIGINAL and name==ARCH)}


def build_environment(inherited):
    result=dict(inherited,PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,SLEPC_DIR=SOURCE.as_posix())
    result['PATH']=(PETSC/ARCH/'bin').as_posix()+':'+result.get('PATH','')
    result['LD_LIBRARY_PATH']=LIBRARY_DIRECTORY.as_posix()+':'+(PETSC/ARCH/'lib').as_posix()+':'+result.get('LD_LIBRARY_PATH','')
    return result


def run_logged(argv,*,cwd,environment,output,label,timeout):
    path=output/(label+'.log'); bounded=['/usr/bin/timeout','--kill-after=30s',str(timeout)+'s',*argv]
    print(json.dumps(dict(event='build_phase_started',phase=label,argv=bounded)),flush=True)
    with path.open('xb') as stream:
        result=subprocess.run(bounded,cwd=cwd,env=environment,stdin=subprocess.DEVNULL,stdout=stream,stderr=subprocess.STDOUT,check=False)
    if result.returncode:
        with path.open('rb') as stream:
            stream.seek(max(0,path.stat().st_size-8192)); tail=stream.read().decode('utf-8',errors='replace')
        print(json.dumps(dict(event='build_phase_failed',phase=label,returncode=result.returncode,tail=tail)),flush=True)
        raise RuntimeError('exclusive progress build phase failed: '+label)
    print(json.dumps(dict(event='build_phase_complete',phase=label,returncode=0)),flush=True)
    return dict(phase=label,argv=bounded,returncode=0,log=path.as_posix(),bytes=path.stat().st_size)


def run_build(task,node):
    deadline=time.monotonic()+TIMEOUT
    output=OUTPUT/'build'; output.mkdir(parents=True,exist_ok=False); BUILD.mkdir(exist_ok=False)
    shutil.copytree(ORIGINAL,SOURCE,ignore=ignored_source_entries)
    target=SOURCE/'src/eps/impls/krylov/krylovschur/ks-slice.c'; text=target.read_text(encoding='utf-8')
    if len(text.encode('utf-8'))!=ORIGINAL_PATCH_BYTES: raise RuntimeError('preserved true-residual source size differs')
    target.write_text(patch_source(text),encoding='utf-8')
    environment=build_environment(os.environ); phases=[]
    for label,argv,maximum in [('configure',['./configure'],600),('make',['/usr/bin/make','-j4'],6300)]:
        remaining=int(deadline-time.monotonic())-60
        if remaining<=0: raise RuntimeError('new progress build time budget exhausted before '+label)
        phases.append(run_logged(argv,cwd=SOURCE,environment=environment,output=output,label=label,timeout=min(maximum,remaining)))
    if not (LIBRARY_DIRECTORY/'libslepc.so').is_file(): raise RuntimeError('exclusive progress library absent')
    result=subprocess.run([PYTHON.as_posix(),'-B','-c',BINDING_PROBE,LIBRARY_DIRECTORY.as_posix(),PETSC_LIBRARY.as_posix()],
        cwd=ROOT,env=environment,stdin=subprocess.DEVNULL,capture_output=True,text=True,encoding='utf-8',timeout=45,check=False)
    with (output/'binding_result.json').open('x',encoding='utf-8') as stream:
        json.dump(dict(returncode=result.returncode,stdout=result.stdout,stderr=result.stderr),stream,sort_keys=True)
    if result.returncode or result.stderr or len(result.stdout.encode())>32768:
        print(json.dumps(dict(event='binding_probe_failed',returncode=result.returncode,stdout=result.stdout[:8192],stderr=result.stderr[:8192])),flush=True)
        raise RuntimeError('progress library binding failed; no alternate environment or retry')
    report=dict(schema=NAME,state='EXCLUSIVE_PROGRESS_BUILD_AND_IMPORT_COMPLETE_HOOK_RUNTIME_UNOBSERVED',
        scheduler_task_id=task,case='build',node=node,uid=1004,gid=1008,definition=binding_definition(),phases=phases,
        binding=json.loads(result.stdout),patch_marker=MARKER,previous_true_residual_marker_preserved=True,unique_anchor_replaced=1,
        original_environment_modified=False,PETSc_rebuilt=False,source_downloaded=False,EPS_PC_matrix_constructed=False,
        inner_runtime_observed=False,progress_runtime_observed=False,numerical_solve_executed=False,
        scientific_arrays_read=False,scientific_solve_released=False,scientific_acceptance=False)
    body=json.dumps(report,sort_keys=True,allow_nan=False)+'\n'
    if len(body.encode())>32768: raise RuntimeError('new progress build summary exceeds32KiB')
    with (output/'complete.json').open('x',encoding='utf-8') as stream: stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument('--case',choices=['build'],required=True)
    parser.add_argument('--write',action='store_true'); args=parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',definition=binding_definition()))); return 0
    import resource
    node=socket.gethostname().split('.',1)[0]; task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or Path.cwd()!=ROOT or Path(sys.executable).resolve()!=PYTHON.resolve()
            or Path(__file__).resolve()!=(SNAPSHOT/(NAME+'.py')).resolve() or sys.version.split()[0]!='3.10.14'
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('new exclusive progress-build task/runtime scope differs')
    if json.loads((SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition():
        raise RuntimeError('new progress-build configuration differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS,(RAM_MIB*1024**2,hard))
    report=run_build(task,node)
    print(json.dumps(dict(state=report['state'],case='build',progress_runtime_observed=False,scientific_solve_released=False)),flush=True)
    return 0


if __name__=='__main__': raise SystemExit(main())
