"""New NumPy-first PETSc-config-only data-free software facts; importing this file makes no request."""

NAME = 'stage1_v10k_seq8_inner_true_residual_numpyfirst_petscconfig_build_facts_20261108_r1'
PYTHON = '/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python'
ORIGINAL_SOURCE = '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2'

SOURCE = r'''
import json,os,pathlib,re,shutil,socket,subprocess,sys
node=sys.argv[1]
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=(node,1004,1008):
 raise RuntimeError('one exact compute-node/account build-facts scope required')
if node not in tuple('node%03d'%i for i in range(1,7)):
 raise RuntimeError('approved compute-node scope required')
if pathlib.Path(sys.executable).resolve()!=pathlib.Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python').resolve():
 raise RuntimeError('original retained Python required for original loader facts')
import numpy as np
import petsc4py,slepc4py
slepc4py.init([])
from petsc4py import PETSc
from slepc4py import SLEPc

def runtime_library_maps(text):
 paths={line.split(None,5)[5].strip() for line in text.splitlines() if len(line.split(None,5))==6}
 return dict(petsc_slepc=sorted(path for path in paths if re.search(r'/lib(?:slepc|petsc)[^/ ]*\.so',path)),
  cxx=sorted(path for path in paths if re.search(r'/libstdc\+\+\.so(?:\.|$)',path)),
  icu=sorted(path for path in paths if re.search(r'/libicu(?:uc|i18n|data)\.so(?:\.|$)',path)))

source=pathlib.Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2')
header=source/'include/slepceps.h'
def small_text(path,limit):
 with path.open('rb') as stream: body=stream.read(limit+1)
 if len(body)>limit:raise RuntimeError('fixed software metadata exceeds scope')
 return body.decode('utf-8'),len(body)
body,nbytes=small_text(header,262144)
symbols=('EPSGetTrueResidual','EPSSetTrueResidual')
declarations={name:[dict(line=i+1,text=line.strip()) for i,line in enumerate(body.splitlines())
 if re.search(r'\b'+name+r'\s*\(',line)] for name in symbols}
configs=dict(petsc4py=petsc4py.get_config())
cfg=configs['petsc4py']
if not isinstance(cfg.get('PETSC_DIR'),str) or not cfg['PETSC_DIR']:
 raise RuntimeError('actual petsc4py configured PETSC_DIR is required')
arch=cfg.get('PETSC_ARCH') or ''
if not isinstance(arch,str):raise RuntimeError('PETSC_ARCH must be the actual string configuration')
petsc_prefix=pathlib.Path(cfg['PETSC_DIR'])/arch
variables=petsc_prefix/'lib/petsc/conf/petscvariables'
vartext,varbytes=small_text(variables,262144)
keys=('PCC','PCC_FLAGS','CC','CC_FLAGS','CLINKER','CXX','CXX_FLAGS','FC','FC_FLAGS',
 'PETSC_ARCH','PETSC_LANGUAGE','PETSC_WITH_EXTERNAL_LIB',
 'PETSC_LIB_BASIC','PETSC_EXTERNAL_LIB_BASIC','BUILDSHAREDLIB','SL_LINKER','SL_LINKER_FLAGS')
selected={}
for line in vartext.splitlines():
 match=re.match(r'^\s*([A-Za-z0-9_]+)\s*[:?+]?=\s*(.*?)\s*$',line)
 if match and match.group(1) in keys:selected[match.group(1)]=match.group(2)
maps,mapbytes=small_text(pathlib.Path('/proc/self/maps'),262144)
mapped=runtime_library_maps(maps)
modules=dict(PETSc=str(pathlib.Path(PETSc.__file__).resolve()),SLEPc=str(pathlib.Path(SLEPc.__file__).resolve()))
readelf=shutil.which('readelf')
loader={}
for name,path in modules.items():
 if readelf is None:
  loader[name]=dict(observed=False,reason='readelf not available')
  continue
 result=subprocess.run([readelf,'-d',path],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,
  stderr=subprocess.PIPE,timeout=15,check=False)
 if len(result.stdout)>65536 or len(result.stderr)>4096:raise RuntimeError('fixed ELF metadata exceeds scope')
 if result.returncode:raise RuntimeError('fixed imported-extension ELF query failed')
 loader[name]=dict(observed=True,path=path,needed_rpath_runpath=[line.strip()
  for line in result.stdout.decode('utf-8').splitlines() if re.search(r'\((?:NEEDED|RPATH|RUNPATH)\)',line)])
report=dict(schema='stage1_v10k_seq8_inner_true_residual_numpyfirst_petscconfig_build_facts_20261108_r1',
 node=node,uid=os.getuid(),gid=os.getgid(),original_python=str(pathlib.Path(sys.executable).resolve()),
 original_python_binding_matches=True,numpy_imported_before_slepc_init=True,
 public_header=dict(path=str(header),bytes=nbytes,declarations=declarations),
 original_binding_configuration=configs,imported_extension_realpaths=modules,
 original_mapped_petsc_slepc_libraries=mapped['petsc_slepc'],
 original_mapped_cxx_icu_libraries=dict(cxx=mapped['cxx'],icu=mapped['icu']),
 extension_loader_metadata=loader,
 petsc_build_variables=dict(path=str(variables),bytes=varbytes,selected=selected),
 build_commands_available={name:shutil.which(name) for name in ('make','gcc','g++','ar','ranlib')},
 original_slepc_configure=dict(path=str(source/'configure'),is_file=(source/'configure').is_file()),
 original_slepc_makefile=dict(path=str(source/'makefile'),is_file=(source/'makefile').is_file()),
 explicit_ENV_or_LD_PRELOAD_change=False,
 original_C_bodies_reread=False,precision_or_count_semantics_requeried=False,
 EPS_PC_matrix_constructed=False,setup_solve_factorization=False,scientific_arrays_read=False,
 compiler_or_configure_invoked=False,source_copied_or_modified=False,new_path_probed_or_created=False,
 new_library_installed_or_bound=False,effective_factor_backend_observed=False)
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode('utf-8'))>32768:raise RuntimeError('new software-facts response exceeds32KiB')
print(encoded)
'''
