"""One bounded source-only request for new V10k short-reference call sites."""
import argparse
import json
import os
from pathlib import Path

import prepare_submit_stage1ab_three_ready_routes_once_20261103_r1 as route

NAME = 'stage1_v10k_seq8_phase_call_sites_20261213_r1'
SCRIPT = 'scripts/revision/observe_stage1_v10k_seq8_phase_call_sites_once_20261213_r1.py'
BASE = route.LOCAL / ('logs/' + NAME)
REVIEW = 'logs/' + NAME + '_independent_review.json'
BUILD = 'stage1_v10k_seq8_inner_progress_posix_clock_build_20261113_r1'
NODE = 'node003'
SLEPC = '/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-progress-posix-clock-20261113-r1/src'
PETSC = '/cm/shared/apps/petsc-3.14.0'
SLICE = 'src/eps/impls/krylov/krylovschur/ks-slice.c'
MARKER = 'SCOMP_SEQ8_INNER_PROGRESS_POSIX_CLOCK_20261113_R1'
PREVIOUS = 'SCOMP_SEQ8_INNER_TRUE_RESIDUAL_20261108_R1'
# Only SLICE is a required observed location. Other names are bounded candidates,
# not evidence that a function is present, was called, or used a specific backend.
FILES = {
    SLEPC + '/' + SLICE: 64,
    SLEPC + '/src/eps/impls/krylov/krylovschur/krylovschur.c': 18,
    SLEPC + '/src/sys/classes/bv/interface/bvorthog.c': 12,
    SLEPC + '/src/sys/classes/bv/interface/bvops.c': 12,
    SLEPC + '/src/sys/classes/st/interface/stfunc.c': 20,
    SLEPC + '/src/sys/classes/st/interface/stset.c': 20,
    SLEPC + '/src/sys/classes/st/interface/stsolve.c': 20,
    SLEPC + '/src/sys/classes/st/impls/sinvert/sinvert.c': 24,
    PETSC + '/src/ksp/ksp/impls/preonly/preonly.c': 12,
    PETSC + '/src/ksp/pc/impls/factor/cholesky/cholesky.c': 18,
}
SOURCE = r'''
import json,os,pathlib,re,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('node003',1004,1008):
 raise RuntimeError('original compute-node/account identity differs')
spec=json.loads(sys.argv[1])
decl=re.compile(r'^\s*(?:\w+\s+)*PetscErrorCode\s+(\w+)\s*\(')
site=re.compile(
 r'\b(?:\w*[Ii]nertia\w*|\w*(?:Lanczos|Arnoldi)\w*|EPS\w*(?:Shift|_Slice|_SR)\w*|EPSSetUp|EPSSolve|'
 r'ST(?:SetShift|SetUp|GetOperator|Apply|GetKSP|ComputeOperator|MatSolve|MatSetUp)\w*|'
 r'KSP(?:SetUp|GetPC|Solve)\w*|PC(?:Apply|SetUp|FactorGetMatrix)\w*|'
 r'Mat(?:CholeskyFactor\w*|Solve|Mult)|DSSolve)\s*\('
 r'|(?:\+\+\s*eps->its|eps->its\s*\+\+|while\s*\([^;]*eps->reason)'
 r'|->ops->(?:apply|solve|setup|setshift|matsetup)\b')
items={}
for path,limit in spec['files'].items():
 p=pathlib.Path(path)
 if not p.is_file():
  items[path]=dict(state='not_present');continue
 with p.open('rb') as stream:data=stream.read(262145)
 if len(data)>262144:
  items[path]=dict(state='over_bound');continue
 body=data.decode('utf-8')
 if path==spec['slice'] and not all(marker in body for marker in spec['markers']):
  raise RuntimeError('installed t30952 patch identity differs')
 rows=[];owner=None;matched=0
 for number,line in enumerate(body.splitlines(),1):
  text=line.strip()
  if text.startswith(('/*','*','//','#')):continue
  declaration=decl.match(line)
  if declaration:owner=declaration.group(1)[:64]
  if text=='}' and line.startswith('}'):owner=None
  hit=site.search(text)
  if not hit:continue
  matched+=1
  if len(rows)<limit:
   start=max(0,hit.start()-24)
   rows.append([number,owner,text[start:start+144]])
 items[path]=dict(state='observed',matched=matched,rows=rows)
if items[spec['slice']]['state']!='observed':
 raise RuntimeError('required t30952 slice source unavailable')
report=dict(state='STATIC_CALL_SITES_ONLY',node='node003',uid=1004,gid=1008,items=items,
 matrix_constructed=False,compiled=False,solver_executed=False,source_modified=False)
text=json.dumps(report,sort_keys=True,separators=(',',':'))
if len(text.encode())>65536:raise RuntimeError('source-only reply exceeds bound')
print(text,flush=True)
'''


def scope():
    return dict(slice=SLEPC + '/' + SLICE, files=FILES, markers=[MARKER, PREVIOUS])


def prerequisite():
    def read(path):
        return json.loads((route.LOCAL / path).read_text(encoding='utf-8'))
    review = read(REVIEW)
    if (review.get('independent'), review.get('reviewed_script')) != ('PASS', SCRIPT):
        raise RuntimeError('new source-only independent review required')
    cfg = read('configs/' + BUILD + '.json')
    if [cfg[k] for k in ('source', 'patch_source', 'PETSC_DIR', 'marker', 'previous_marker')] != [
            SLEPC, SLICE, PETSC, MARKER, PREVIOUS]:
        raise RuntimeError('source roots differ from original software binding')
    primary = read('logs/' + BUILD + '_software_acceptance.json')
    other = read('logs/' + BUILD + '_software_independent_acceptance.json')
    if (primary['task_id'], primary['state'], primary['import']['slepc'], primary['import']['petsc'],
            other['independent'], other['original_identity']['task_id']) != (
            't30952', 'PASS_T30952_COMPILE_LINK_IMPORT_SOFTWARE_ONLY', '3.14.2', '3.14.0', 'PASS', 't30952'):
        raise RuntimeError('t30952 original software acceptance required')


def qualify(report):
    if (report['state'], report['node'], report['uid'], report['gid']) != (
            'STATIC_CALL_SITES_ONLY', NODE, 1004, 1008) or set(report['items']) != set(FILES):
        raise RuntimeError('call-site identity or source list differs')
    if any(report[k] is not False for k in ('matrix_constructed', 'compiled', 'solver_executed', 'source_modified')):
        raise RuntimeError('call-site scope differs')
    incomplete = []
    for path, item in report['items'].items():
        if item['state'] in ('not_present', 'over_bound') and path != scope()['slice']:
            incomplete.append(path)
            continue
        if item['state'] != 'observed' or len(item['rows']) != min(item['matched'], FILES[path]):
            raise RuntimeError('call-site record incomplete')
        previous = 0
        for number, owner, line in item['rows']:
            if number <= previous or (owner is not None and len(owner) > 64) or not 0 < len(line) <= 144:
                raise RuntimeError('call-site hit order or length differs')
            previous = number
        if item['matched'] > FILES[path]:
            incomplete.append(path)
    return dict(report, missing_or_truncated_sources=incomplete, build_task='t30952',
                row_fields=['line', 'nearest_function_declaration', 'short_match'],
                effective_backend=None, dynamic_nesting_verified=False, inertia_timed=False,
                blocking_call_progress_verified=False, reference_executed=False)


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def main(argv=None):
    try:
        parser = argparse.ArgumentParser(allow_abbrev=False)
        parser.add_argument('--observe', action='store_true', required=True)
        parser.parse_args(argv)
        if Path.cwd().resolve() != route.LOCAL.resolve():
            raise RuntimeError('canonical repository required')
        prerequisite()
        command = route.access.transport.python_command(SOURCE, json.dumps(scope(), sort_keys=True))
        save('intent', dict(state='CONSUMED_BEFORE_SINGLE_REQUEST', node=NODE, scope=scope()))
        with route.access.KeyObservationSession(route.keys()) as session:
            result = session.node(NODE, command, timeout=45)
            save('result', dict(gateway=session.selected_gateway, returncode=result.returncode,
                                stdout=result.stdout, stderr=result.stderr))
        if result.returncode or result.stderr or len(result.stdout.encode()) > 65536:
            raise RuntimeError('selected request incomplete; no further request or replay')
        observed = qualify(json.loads(result.stdout))
        save('observed', observed)
        print(json.dumps(observed, sort_keys=True, allow_nan=False))
        return 0
    finally:
        for key in route.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(key, None)


if __name__ == '__main__':
    raise SystemExit(main())
