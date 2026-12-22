"""One fixed synthetic slicing-interface test using the accepted separate SLEPc library."""
import argparse
import json
import math
import os
from pathlib import Path
import re
import socket
import subprocess
import sys

NAME = 'stage1_v10k_seq8_inner_true_residual_synthetic_interface_20261108_r1'
ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT = ROOT / 'code_snapshots' / NAME
OUTPUT = ROOT / 'data' / NAME
SOURCE = Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src')
PETSC = Path('/cm/shared/apps/petsc-3.14.0')
ARCH = 'test'
LIBRARY_DIRECTORY = SOURCE / ARCH / 'lib'
SLEPC_LIBRARY = LIBRARY_DIRECTORY / 'libslepc.so.3.14.2'
PETSC_LIBRARY = PETSC / ARCH / 'lib/libpetsc.so.3.14.0'
NODES = tuple('node%03d' % n for n in range(1, 7))
CPU, RAM_MIB, TIMEOUT = 1, 4096, 300
MARKER = 'SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1'
EXPECTED_EIGENVALUES = [21.0, 22.0, 23.0, 24.0]

# This child never prints the C marker. Only the accepted library can emit it.
PROBE = r'''
import json,os,pathlib,re,sys
import numpy as np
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
if libs!=[str(new)] or petsc!=[str(old)]:raise RuntimeError('actual accepted new SLEPc/original PETSc mapping differs')
if list(SLEPc.Sys.getVersion())!=[3,14,2] or list(PETSc.Sys.getVersion())!=[3,14,0] or np.__version__!='2.1.3':
 raise RuntimeError('accepted numerical runtime versions differ')
if PETSc.COMM_WORLD.getSize()!=1:raise RuntimeError('synthetic interface requires the original single MPI process')
binding=dict(new_slepc_mapped=libs[0],original_petsc_mapped=petsc[0],
 python=str(pathlib.Path(sys.executable).resolve()),numpy=np.__version__,
 petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion()),numpy_imported_first=True,
 actual_maps_checked_before_matrix=True)
indptr=np.arange(65,dtype=PETSc.IntType);indices=np.arange(64,dtype=PETSc.IntType)
diagonal=np.arange(1,65,dtype=np.float64)
matrix=PETSc.Mat().createAIJ(size=(64,64),csr=(indptr,indices,diagonal),comm=PETSc.COMM_SELF)
matrix.assemble()
eps=SLEPc.EPS().create(comm=PETSc.COMM_SELF)
try:
 eps.setOperators(matrix)
 eps.setFromOptions()
 eps.setProblemType(SLEPc.EPS.ProblemType.HEP)
 eps.setType(SLEPc.EPS.Type.KRYLOVSCHUR)
 eps.setWhichEigenpairs(SLEPc.EPS.Which.ALL)
 eps.setInterval(20.5,24.5)
 eps.setTolerances(tol=1e-9,max_it=100000)
 transform=eps.getST();transform.setType(SLEPc.ST.Type.SINVERT)
 ksp=transform.getKSP();ksp.setType(PETSc.KSP.Type.PREONLY)
 ksp.getPC().setType(PETSc.PC.Type.CHOLESKY)
 eps.setTrueResidual(True)
 outer=bool(eps.getTrueResidual())
 if not outer:raise RuntimeError('outer true residual was not effective after options')
 print(json.dumps(dict(synthetic_phase='setup_started')),flush=True)
 eps.setUp()
 print(json.dumps(dict(synthetic_phase='setup_complete')),flush=True)
 # Both calls are prescribed before execution; solve is never a fallback.
 print(json.dumps(dict(synthetic_phase='solve_started')),flush=True)
 eps.solve()
 print(json.dumps(dict(synthetic_phase='solve_complete')),flush=True)
 count=int(eps.getConverged());reason=int(eps.getConvergedReason())
 if reason<=0 or count!=4:raise RuntimeError('fixed synthetic interval did not converge to exactly four modes')
 vector=matrix.createVecRight();eigenvalues=[];errors=[]
 try:
  for i in range(count):
   value=eps.getEigenpair(i,vector)
   if abs(float(np.imag(value)))>1e-8:raise RuntimeError('synthetic HEP eigenvalue is not real')
   eigenvalues.append(float(np.real(value)))
   errors.append(float(eps.computeError(i,SLEPc.EPS.ErrorType.RELATIVE)))
 finally:vector.destroy()
 order=np.argsort(eigenvalues,kind='stable')
 eigenvalues=[eigenvalues[i] for i in order];errors=[errors[i] for i in order]
 if not np.all(np.isfinite(eigenvalues)) or not np.all(np.isfinite(errors)):
  raise RuntimeError('synthetic known outputs are nonfinite')
 if not np.allclose(eigenvalues,[21.,22.,23.,24.],rtol=0.,atol=1e-8) or min(errors)<0 or max(errors)>1e-7:
  raise RuntimeError('synthetic known outputs or software residual check failed')
 result=dict(kind='synthetic_interface_result',binding=binding,outer_getter=outer,
  matrix_shape=[64,64],diagonal_definition='1..64',interval=[20.5,24.5],
  converged_reason=reason,eigenpair_count=count,eigenvalues=eigenvalues,relative_residuals=errors,
  EPS_PC_matrix_constructed=True,synthetic_only=True,synthetic_solve_executed=True,
  scientific_arrays_read=False,scientific_solve_executed=False)
 print(json.dumps(result,sort_keys=True,allow_nan=False),flush=True)
finally:
 eps.destroy();matrix.destroy()
'''


def binding_definition():
    return dict(schema=NAME,case='interface',accepted_build_task='t30790',
        new_slepc_library=SLEPC_LIBRARY.as_posix(),original_petsc_library=PETSC_LIBRARY.as_posix(),
        PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,SLEPC_DIR=SOURCE.as_posix(),
        synthetic=dict(matrix_type='AIJ',matrix_shape=[64,64],diagonal='1..64',interval=[20.5,24.5],
            expected_eigenvalues=EXPECTED_EIGENVALUES,eigenvalue_atol=1e-8,residual_gate=1e-7,
            fixed_call_sequence=['setUp','solve'],comm='COMM_SELF',problem='HEP',solver='KRYLOVSCHUR',
            which='ALL',transform='SINVERT',ksp='PREONLY',pc='CHOLESKY',tol=1e-9,max_it=100000,
            true_residual_after_options=True,factor_solver_override=None),
        marker=MARKER,execution=dict(cpu_cores=CPU,ram_mib=RAM_MIB,address_space_bytes=RAM_MIB*1024**2,
            timeout_seconds=TIMEOUT,probe_timeout_seconds=240,timeout_kill_after_seconds=30,
            BLAS_threads=1,max_auto_retry=0,result_sync=False),
        scientific_arrays_read=False,scientific_solve_released=False,
        scope='One fixed synthetic interface unit test only; its inner marker cannot replace the marker in a later scientific solve.')


def source_inputs():
    return {
        'new_slepc_library':dict(path=SLEPC_LIBRARY.as_posix(),max_bytes=268435456),
        'original_petsc_library':dict(path=PETSC_LIBRARY.as_posix(),max_bytes=268435456),
        'python':dict(path=PYTHON.as_posix(),max_bytes=67108864,executable=True),
        'timeout':dict(path='/usr/bin/timeout',max_bytes=4194304,executable=True)}


def probe_environment(inherited):
    result=dict(inherited,PETSC_DIR=PETSC.as_posix(),PETSC_ARCH=ARCH,SLEPC_DIR=SOURCE.as_posix())
    result['LD_LIBRARY_PATH']=LIBRARY_DIRECTORY.as_posix()+':'+(PETSC/ARCH/'lib').as_posix()+':'+result.get('LD_LIBRARY_PATH','')
    return result


def qualify_probe(result):
    """Interpret this new child capture, never infer inner state from an outer getter."""
    if result['returncode'] or result['stderr'] or len(result['stdout'].encode())>32768:
        raise RuntimeError('synthetic child failed, emitted stderr or exceeded the small-result bound')
    lines=result['stdout'].splitlines();events=[];marker_rows=[]
    for index,line in enumerate(lines):
        if MARKER in line:
            if line.strip()!=MARKER+' outer=1 inner=1':raise RuntimeError('actual inner getter marker differs')
            marker_rows.append(index)
        try:parsed=json.loads(line)
        except json.JSONDecodeError:continue
        if isinstance(parsed,dict):events.append((index,parsed))
    phases=[(i,x['synthetic_phase']) for i,x in events if 'synthetic_phase' in x]
    if [x for _,x in phases]!=['setup_started','setup_complete','solve_started','solve_complete']:
        raise RuntimeError('fixed synthetic call sequence did not complete')
    if not marker_rows or any(not phases[0][0]<i<phases[-1][0] for i in marker_rows):
        raise RuntimeError('actual inner marker absent from the synthetic setup/solve call path')
    reports=[x for _,x in events if x.get('kind')=='synthetic_interface_result']
    if len(reports)!=1:raise RuntimeError('unique synthetic interface result absent')
    report=reports[0];binding=report['binding']
    if (binding['new_slepc_mapped']!=SLEPC_LIBRARY.as_posix() or binding['original_petsc_mapped']!=PETSC_LIBRARY.as_posix()
            or binding['numpy']!='2.1.3' or binding['petsc']!=[3,14,0] or binding['slepc']!=[3,14,2]
            or binding['numpy_imported_first'] is not True or binding['actual_maps_checked_before_matrix'] is not True):
        raise RuntimeError('synthetic process runtime binding differs')
    if (report['outer_getter'] is not True or report['matrix_shape']!=[64,64] or report['diagonal_definition']!='1..64'
            or report['interval']!=[20.5,24.5] or report['eigenpair_count']!=4 or report['converged_reason']<=0):
        raise RuntimeError('synthetic operator/settings/result identity differs')
    values=report['eigenvalues'];residuals=report['relative_residuals']
    if (len(values)!=4 or len(residuals)!=4 or not all(math.isfinite(x) for x in values+residuals)
            or any(abs(x-y)>1e-8 for x,y in zip(values,EXPECTED_EIGENVALUES)) or min(residuals)<0 or max(residuals)>1e-7):
        raise RuntimeError('fixed synthetic known outputs failed')
    for key,value in dict(EPS_PC_matrix_constructed=True,synthetic_only=True,synthetic_solve_executed=True,
                          scientific_arrays_read=False,scientific_solve_executed=False).items():
        if report[key] is not value:raise RuntimeError('synthetic evidence scope differs: '+key)
    return report,dict(marker=MARKER,outer=1,inner=1,occurrences=len(marker_rows),
        observed_in_original_child_stdout=True,phase_scope='synthetic setup/solve only',
        scientific_process_inner_state_observed=False)


def run_interface(task,node):
    output=OUTPUT/'interface';output.mkdir(parents=True,exist_ok=False)
    argv=['/usr/bin/timeout','--kill-after=30s','240s',PYTHON.as_posix(),'-B','-c',PROBE,SLEPC_LIBRARY.as_posix(),PETSC_LIBRARY.as_posix()]
    process=subprocess.run(argv,cwd=ROOT,env=probe_environment(os.environ),stdin=subprocess.DEVNULL,
        capture_output=True,text=True,encoding='utf-8',check=False)
    result=dict(returncode=process.returncode,stdout=process.stdout,stderr=process.stderr)
    with (output/'probe_result.json').open('x',encoding='utf-8') as stream:json.dump(result,stream,sort_keys=True)
    # Retain exact stdout/stderr/returncode before deciding whether to publish.
    probe,marker=qualify_probe(result)
    report=dict(schema=NAME,state='FIXED_SYNTHETIC_INNER_INTERFACE_COMPLETE_SOFTWARE_ONLY',
        scheduler_task_id=task,case='interface',node=node,uid=1004,gid=1008,definition=binding_definition(),
        binding=probe['binding'],probe=probe,marker_observation=marker,
        inner_runtime_observed=True,synthetic_only=True,EPS_PC_matrix_constructed=True,
        synthetic_solve_executed=True,scientific_arrays_read=False,scientific_solve_executed=False,
        scientific_solve_released=False,scientific_acceptance=False,
        accepted_library_rebuilt=False,original_environment_modified=False,
        scope='Actual inner setting is observed only for the fixed synthetic operator, not for a scientific leaf.')
    body=json.dumps(report,sort_keys=True,allow_nan=False)+'\n'
    if len(body.encode())>32768:raise RuntimeError('synthetic software summary exceeds32KiB')
    with (output/'complete.json').open('x',encoding='utf-8') as stream:stream.write(body)
    return report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',choices=['interface'],required=True);parser.add_argument('--write',action='store_true')
    args=parser.parse_args(argv)
    if not args.write:print(json.dumps(dict(state='PREPARED_NOT_EXECUTED',definition=binding_definition())));return 0
    import resource
    node=socket.gethostname().split('.',1)[0];task=os.environ.get('SCHEDULEURM_TASK_ID','')
    if (node not in NODES or (os.getuid(),os.getgid())!=(1004,1008) or not re.fullmatch(r't\d+',task)
            or Path.cwd()!=ROOT or Path(sys.executable).resolve()!=PYTHON.resolve()
            or Path(__file__).resolve()!=(SNAPSHOT/(NAME+'.py')).resolve()
            or sys.version.split()[0]!='3.10.14'
            or any(os.environ.get(k)!='1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'))):
        raise RuntimeError('new synthetic software task/runtime scope differs')
    if json.loads((SNAPSHOT/(NAME+'.json')).read_text(encoding='utf-8'))!=binding_definition():
        raise RuntimeError('fixed synthetic interface config differs')
    _,hard=resource.getrlimit(resource.RLIMIT_AS);resource.setrlimit(resource.RLIMIT_AS,(RAM_MIB*1024**2,hard))
    report=run_interface(task,node)
    print(json.dumps(dict(state=report['state'],case='interface',inner_runtime_observed=True,
        synthetic_only=True,scientific_solve_released=False)),flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
