"""New read-only supported-count semantics query; no EPS or scientific inputs."""

REMOTE_SOURCE = r'''
import json,os,pathlib,socket,sys
node=socket.gethostname().split('.',1)[0]
if (node,os.getuid(),os.getgid())!=('node004',1004,1008):
    raise RuntimeError('count-semantics query compute host/account differs')
# Preserve the successful original numerical import order. No EPS is created.
import numpy
import slepc4py
slepc4py.init([])
from slepc4py import SLEPc
method=SLEPc.EPS.getKrylovSchurSubcommInfo
doc=method.__doc__ or ''
if len(doc)>4096:raise RuntimeError('supported method documentation exceeds scope')
source=pathlib.Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2/src/eps/impls/krylov/krylovschur/krylovschur.c')
names=('EPSKrylovSchurGetSubcommInfo_KrylovSchur(', 'PetscErrorCode EPSKrylovSchurGetSubcommInfo(')
snippets=[];remaining=0;current=None
with source.open('r') as stream:
    for number,line in enumerate(stream,1):
        if any(name in line for name in names):
            if len(snippets)>=2:raise RuntimeError('supported count definition is not unique')
            current=dict(start_line=number,lines=[]);snippets.append(current);remaining=42
        if remaining:
            current['lines'].append(line.rstrip('\n'));remaining-=1
if len(snippets)!=2:raise RuntimeError('required implementation/public count definitions absent')
report=dict(scope='SUPPORTED_COUNT_SOURCE_AND_DOCSTRING_ONLY',node=node,uid=1004,gid=1008,
 python=sys.version.split()[0],numpy=numpy.__version__,method='getKrylovSchurSubcommInfo',
 docstring=doc,source=str(source),snippets=snippets,eps_constructed=False,
 matrix_created=False,scientific_data_read=False)
encoded=json.dumps(report,sort_keys=True)
if len(encoded.encode())>32768:raise RuntimeError('count semantics result exceeds scope')
print(encoded)
'''
