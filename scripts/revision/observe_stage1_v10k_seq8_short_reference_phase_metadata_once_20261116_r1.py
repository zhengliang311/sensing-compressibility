"""Bounded installed PETSc phase-metadata read; no solver, compile or arrays."""
import json
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route

BASE=route.LOCAL/'logs/stage1_v10k_seq8_short_reference_phase_metadata_20261116_r1'
NODE='node003'
SOURCE=r'''
import collections,json,os,pathlib,re,socket
node=socket.gethostname().split('.',1)[0]
if (node,os.getuid(),os.getgid())!=('node003',1004,1008):raise RuntimeError('unexpected approved node/account')
root=pathlib.Path('/cm/shared/apps/petsc-3.14.0')
files={
 'include/petsclog.h':r'PetscLogEventGetPerfInfo|PetscLogEventGetId|PetscLogStageGetId|PetscLogDefaultBegin|PetscEventPerfInfo',
 'test/include/petscconf.h':r'PETSC_USE_LOG|PETSC_HAVE_MUMPS|PETSC_HAVE_SUPERLU',
 'src/mat/interface/matrix.c':r'PetscLogEvent(?:Begin|End)\(MAT_(?:CholeskyFactor(?:Sym|Num)?|Solve|GetInertia)\b|MatGetInertia\(',
 'src/ksp/ksp/interface/itfunc.c':r'PetscLogEvent(?:Begin|End)\(KSP_(?:SetUp|Solve)\b',
 'src/ksp/pc/interface/precon.c':r'PetscLogEvent(?:Begin|End)\(PC_(?:SetUp|Apply)\b'}
items={}
for rel,pattern in files.items():
 p=root/rel
 if not p.is_file():
  items[rel]={'state':'not_present'};continue
 with p.open('rb') as f: data=f.read(2*1024*1024+1)
 if len(data)>2*1024*1024:
  items[rel]={'state':'over_bound'};continue
 rows=[(i,l.strip()[:230]) for i,l in enumerate(data.decode('utf-8',errors='replace').splitlines(),1) if re.search(pattern,l)]
 items[rel]={'state':'observed','matches':len(rows),'selected':rows[:18]}
print(json.dumps(dict(state='INSTALLED_PHASE_METADATA_ONLY',node=node,items=items,solver_constructed=False,compiled=False)))
'''


def save(label, value):
    with Path(str(BASE)+'.'+label+'.json').open('x',encoding='utf-8') as f:
        json.dump(value,f,sort_keys=True,allow_nan=False);f.write('\n')


def main():
    if Path.cwd().resolve()!=route.LOCAL.resolve(): raise RuntimeError('canonical repository required')
    save('intent',dict(node=NODE,scope='existing installed phase metadata only'))
    try:
        with route.access.KeyObservationSession(route.keys()) as s:
            cmd=route.access.transport.python_command(SOURCE)
            r=s.node(NODE,cmd,timeout=30)
            save('result',dict(gateway=s.selected_gateway,returncode=r.returncode,stdout=r.stdout,stderr=r.stderr))
        if r.returncode or r.stderr or len(r.stdout.encode())>32768: raise RuntimeError('selected metadata request incomplete; no replay')
        d=json.loads(r.stdout)
        if (d.get('node'),d.get('state'),d.get('solver_constructed'),d.get('compiled'))!=(NODE,'INSTALLED_PHASE_METADATA_ONLY',False,False):
            raise RuntimeError('installed metadata result differs')
        save('observed',d);print(json.dumps(d));return 0
    finally:
        for k in route.access.PASSWORD_ENVIRONMENTS: os.environ.pop(k,None)


if __name__=='__main__': raise SystemExit(main())
