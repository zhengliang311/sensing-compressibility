"""One optional, fixed small C-source query; no runtime/build/science replay."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

NAME = 'stage1_v10k_seq8_inner_convergence_source_windows_20261110_r1'
LOCAL = Path(__file__).resolve().parents[2]
BASE = LOCAL / ('logs/' + NAME)
OBSERVER = 'scripts/revision/observe_stage1_v10k_seq8_inner_convergence_source_windows_once_20261110_r1.py'
REVIEW = LOCAL / ('logs/' + NAME + '_source_independent_review.json')
NODE = 'node002'
SOURCE = r'''
import json,os,pathlib,re,socket
name='stage1_v10k_seq8_inner_convergence_source_windows_20261110_r1'
root=pathlib.Path('/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src')
report=dict(schema=name,node=socket.gethostname().split('.',1)[0],uid=os.getuid(),gid=os.getgid(),
    capture_complete=False,software_source_only=True,EPS_matrix_or_factorization=False,
    buildfacts_or_old_outputs_read=False,source_modified=False,scientific_execution=False)
def read(relative):
    path=root/relative
    with path.open('rb') as stream:body=stream.read(131073)
    if not 0<len(body)<=131072:raise RuntimeError('fixed source file absent or oversized')
    return path,body.decode('utf-8')
try:
    if (report['node'],report['uid'],report['gid'])!=('node002',1004,1008):raise RuntimeError('fixed node/account differs')
    path,text=read('src/eps/impls/krylov/epskrylov.c')
    matches=list(re.finditer(r'(?m)^PetscErrorCode\s+EPSKrylovConvergence\s*\(',text))
    if len(matches)!=1:raise RuntimeError('exact convergence function definition unavailable')
    start=matches[0].start();following=re.search(r'(?m)^(?:static\s+)?PetscErrorCode\s+\w+\s*\(',text[matches[0].end():])
    end=matches[0].end()+following.start() if following else len(text)
    excerpt=text[start:end]
    if len(excerpt.encode('utf-8'))>16384:raise RuntimeError('convergence function exceeds16KiB; no broader fallback')
    report['convergence_function']=dict(path=str(path),start_line=text[:start].count('\n')+1,
        bytes=len(excerpt.encode('utf-8')),text=excerpt)
    path,text=read('src/eps/impls/krylov/krylovschur/ks-slice.c');lines=text.splitlines()
    patterns={'convergence_call':r'\bEPSKrylovConvergence\s*\(',
        'inner_tolerance':r'\bEPSSetTolerances\s*\(|->tol\b',
        'inner_monitor':r'\bEPSMonitor\w*\s*\('}
    hits={key:[i for i,line in enumerate(lines) if re.search(pattern,line)] for key,pattern in patterns.items()}
    selected=sorted({j for indices in hits.values() for i in indices for j in range(max(0,i-3),min(len(lines),i+4))})
    ranges=[]
    for index in selected:
        if ranges and index==ranges[-1][-1]+1:ranges[-1].append(index)
        else:ranges.append([index])
    windows=[dict(start_line=group[0]+1,end_line=group[-1]+1,text='\n'.join(lines[i] for i in group)+'\n') for group in ranges]
    total=sum(len(row['text'].encode('utf-8')) for row in windows)
    if total>8192:raise RuntimeError('slice windows exceed8KiB; no broader fallback')
    report['slice_windows']=dict(path=str(path),matched_lines={key:[i+1 for i in indices] for key,indices in hits.items()},
        bytes=total,windows=windows)
    report['capture_complete']=True
except Exception as exc:report.update(error_type=type(exc).__name__,error=str(exc))
encoded=json.dumps(report,sort_keys=True,allow_nan=False)
if len(encoded.encode('utf-8'))>65536:raise RuntimeError('small source response exceeds64KiB')
print(encoded)
raise SystemExit(0 if report['capture_complete'] else 2)
'''


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def execute():
    if Path.cwd().resolve() != LOCAL.resolve(): raise RuntimeError('canonical cwd required')
    if any(Path(str(BASE) + '.' + name + '.json').exists() for name in ('intent','result','observation','disposition')):
        raise RuntimeError('new source query identity already consumed; no replay')
    review = json.loads(REVIEW.read_text(encoding='utf-8'))
    if review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER:
        raise RuntimeError('this fixed optional source query requires independent review before Session')
    save('intent', dict(state='CONSUMED_BEFORE_ONE_NEW_FIXED_SOURCE_QUERY', node=NODE,
        convergence_max_bytes=16384, slice_windows_max_bytes=8192, response_max_bytes=65536,
        remote_requests_max=1, scientific_execution=False, optional_not_bisection_admission=True))
    keys = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    for name in access.PASSWORD_ENVIRONMENTS: os.environ.pop(name,None)
    with access.KeyObservationSession(keys) as session:
        command = access.transport.python_command(SOURCE,environment={'PYTHONDONTWRITEBYTECODE':'1'})
        reply = session.node(NODE,command,timeout=45)
        save('result',dict(selected_gateway=session.selected_gateway,returncode=reply.returncode,
            stdout=reply.stdout,stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode('utf-8'))>65536:
        raise RuntimeError('selected source request incomplete; no later remote/CLI/replay')
    value=json.loads(reply.stdout)
    if (value.get('schema'),value.get('node'),value.get('uid'),value.get('gid'),value.get('capture_complete'))!=(NAME,NODE,1004,1008,True):
        raise RuntimeError('fixed source identity/completeness differs; no later remote/CLI/replay')
    save('observation',value)
    return dict(state='NEW_SMALL_SOURCE_FACTS_ONLY_NOT_BUILD_OR_COMPUTE_AUTHORITY',remote_requests=1,
        scientific_acceptance=False,optional_not_bisection_admission=True)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true')
    if not parser.parse_args(argv).execute:
        print(json.dumps(dict(state='PREPARED_OPTIONAL_SOURCE_QUERY_NOT_EXECUTED',remote_requests=0)));return 0
    code=2
    try:report=execute();code=0
    except Exception as exc:
        report=dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY',error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    if not Path(str(BASE)+'.disposition.json').exists():save('disposition',report)
    print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
