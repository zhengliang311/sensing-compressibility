"""Prepared read-only source/precision query; import does not make a request."""
NAME = 'stage1_v10k_seq8_solver_capability_query_20261106_r1'
SOURCE_PATHS = (
    '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur/ks-slice.c',
    '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur/krylovschur.c',
)
SOURCE = r'''
import json,os,pathlib,re,socket,sys
import numpy as np
import slepc4py
slepc4py.init([])
from petsc4py import PETSc
from slepc4py import SLEPc
node=sys.argv[1]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):raise RuntimeError('exact compute node/account required')
paths=(
 '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur/ks-slice.c',
 '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur/krylovschur.c')
pattern=re.compile(r'trueres|TrueResidual|EPSCreate\([^\n]*ctx->eps|EPSSet(?:FromOptions|Tolerances|ConvergenceTest(?:Function)?)\(ctx->eps')
files=[]
for name in paths:
 with pathlib.Path(name).open('rb') as stream:body=stream.read(262145)
 if not 0<len(body)<=262144:raise RuntimeError('fixed C source exceeds256KiB')
 lines=body.decode('utf-8').splitlines();hits=[i for i,line in enumerate(lines) if pattern.search(line)]
 wanted=sorted({j for i in hits for j in range(max(0,i-7),min(len(lines),i+9))})
 if len(wanted)>240:raise RuntimeError('relevant source windows exceed240lines')
 files.append(dict(path=name,bytes=len(body),all_matching_lines=[i+1 for i in hits],
  source_lines=[dict(line=j+1,text=lines[j]) for j in wanted],source_windows_complete=True))
factor_methods={name:sorted(key for key in dir(cls) if 'factor' in key.lower()) for name,cls in (('PC',PETSc.PC),('Mat',PETSc.Mat))}
factor_docs={name:getattr(PETSc.PC,name).__doc__ for name in ('setFactorSolverType','getFactorSolverType','setFactorSolverPackage','getFactorSolverPackage','getFactorMatrix') if hasattr(PETSc.PC,name)}
report=dict(schema='stage1_v10k_seq8_solver_capability_query_20261106_r1',node=node,uid=os.getuid(),gid=os.getgid(),
 runtime=dict(python=sys.version.split()[0],numpy=np.__version__,petsc=list(PETSc.Sys.getVersion()),slepc=list(SLEPc.Sys.getVersion())),
 scalar_type=dict(dtype=np.dtype(PETSc.ScalarType).name,itemsize=np.dtype(PETSc.ScalarType).itemsize),
 real_type=dict(dtype=np.dtype(PETSc.RealType).name,itemsize=np.dtype(PETSc.RealType).itemsize),
 EPS_true_residual_methods={name:getattr(SLEPc.EPS,name).__doc__ for name in ('setTrueResidual','getTrueResidual') if hasattr(SLEPc.EPS,name)},
 factor_class_methods=factor_methods,factor_method_docstrings=factor_docs,source=files,
 effective_factor_backend=None,effective_factor_backend_observed=False,
 EPS_or_PC_or_matrix_constructed=False,setup_solve_or_factorization=False,scientific_arrays_read=False,
 prior_count_semantics_rechecked=False,solver_or_runtime_changed=False,scientific_acceptance=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode())>32768:raise RuntimeError('new source/precision response exceeds32KiB')
print(encoded)
'''
