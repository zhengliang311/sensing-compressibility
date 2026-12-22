"""Two new bounded read-only scopes; neither runs a solver or reads science arrays."""
import argparse
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prepare_stage1_v10k_seq17_direct_half1_20261015 as access

LOCAL = Path(__file__).resolve().parents[2]
NAME = 'sensing_missing_seq8_simbench_metadata_20261111_r1'
AUTHORITY = 'logs/sensing_stage1ab_parallel_continuation_20261111_r1.json'
REVIEW = 'logs/' + NAME + '_independent_review.json'
OBSERVER = 'scripts/revision/observe_missing_seq8_simbench_metadata_once_20261111_r1.py'
SOURCE = r'''
import json,os,pathlib,re,socket,sys
if (socket.gethostname().split('.',1)[0],os.getuid(),os.getgid())!=('zndx',1004,1008):
    raise RuntimeError('fixed login host/account differs')
mode=sys.argv[1];out=[]
def small(path,limit):
    p=pathlib.Path(path)
    if not p.is_file() or p.stat().st_size>limit:raise RuntimeError('fixed file absent or above bound: '+path)
    with p.open('r',encoding='utf-8') as f:s=f.read(limit+1)
    if len(s.encode())>limit:raise RuntimeError('fixed file body above bound')
    return s
if mode=='seq8':
    base='/home/zhengliang01/scheduleurm_work/third_party/slepc-3.14.2-seq8-inner-true-residual-20261108-r1/src/src/eps/impls/krylov/'
    path=base+'epskrylov.c';s=small(path,262144)
    found=re.search(r'^PetscErrorCode EPSKrylovConvergence\(',s,re.M)
    if found is None:raise RuntimeError('installed convergence function not identified')
    end=re.search(r'^}',s[found.start():],re.M)
    if end is None:raise RuntimeError('installed convergence function end absent')
    body=s[found.start():found.start()+end.end()]
    if len(body.encode())>16384:raise RuntimeError('convergence window exceeds16KiB')
    out.append(dict(path=path,first_line=s[:found.start()].count('\n')+1,body=body))
    path=base+'krylovschur/ks-slice.c';s=small(path,262144);lines=s.splitlines();indices=set()
    anchors=[]
    for i,line in enumerate(lines):
        if re.search(r'EPSKrylovConvergence\(|EPSMonitor\(|EPSSetTolerances\(|\btol\s*=',line):
            anchors.append(i+1);indices.update(range(max(0,i-2),min(len(lines),i+3)))
    if not anchors:raise RuntimeError('installed slice convergence/monitor anchors absent')
    body='\n'.join(str(i+1)+': '+lines[i] for i in sorted(indices))
    if len(body.encode())>8192:raise RuntimeError('slice windows exceed8KiB')
    out.append(dict(path=path,anchor_lines=anchors,body=body))
elif mode=='simbench':
    base='/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2/data/stage2_simbench_power_l0_boundary_v1/'
    for suffix in ('training_graph_input/manifest.json','complete.json'):
        path=base+suffix;body=small(path,32768)
        value=json.loads(body)
        out.append(dict(path=path,byte_count=len(body.encode()),value=value))
else:raise RuntimeError('fixed mode required')
print(json.dumps(dict(mode=mode,host='zndx',uid=1004,gid=1008,capture_complete=True,files=out,
    scientific_arrays_read=False,scientific_execution=False,remote_files_changed=False),sort_keys=True))
'''


def save(mode, label, value):
    path = LOCAL / ('logs/' + NAME + '.' + mode + '.' + label + '.json')
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=('seq8', 'simbench'))
    mode = parser.parse_args().mode
    code = 2
    try:
        if Path.cwd().resolve() != LOCAL.resolve():
            raise RuntimeError('canonical cwd required')
        authority = json.loads((LOCAL / AUTHORITY).read_text(encoding='utf-8'))
        review = json.loads((LOCAL / REVIEW).read_text(encoding='utf-8'))
        if (authority.get('state') != 'HUMAN_ADOPTED_PARALLEL_ROUTE_IMPLEMENTATION_IN_PROGRESS'
                or review.get('independent') != 'PASS' or review.get('reviewed_observer') != OBSERVER):
            raise RuntimeError('new scope authority/independent review required before Session')
        save(mode, 'intent', dict(state='CONSUMED_BEFORE_NEW_FIXED_READ_ONLY_SESSION', mode=mode,
            scope='new installed convergence windows' if mode=='seq8' else 'own training manifest and boundary complete metadata',
            max_response_bytes=131072, source_or_metadata_only=True, arrays_or_science=False))
        keys = {name: Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
        with access.KeyObservationSession(keys) as session:
            command = access.transport.python_command(SOURCE, mode, environment={'PYTHONDONTWRITEBYTECODE':'1'})
            reply = session.login(command, timeout=45)
            save(mode, 'result', dict(selected_gateway=session.selected_gateway,
                returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
        if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 131072:
            raise RuntimeError('selected request failed/incomplete; no later remote/CLI/replay')
        value = json.loads(reply.stdout)
        if (value.get('mode'), value.get('host'), value.get('uid'), value.get('gid'),
                value.get('capture_complete'), value.get('scientific_arrays_read'),
                value.get('scientific_execution'), value.get('remote_files_changed')) != (
                mode,'zndx',1004,1008,True,False,False,False):
            raise RuntimeError('new capture identity/completeness differs')
        save(mode, 'capture', value)
        report = dict(state='NEW_FIXED_METADATA_CAPTURED_PENDING_DISPOSITION', mode=mode,
            files=len(value['files']), scientific_acceptance=False)
        code = 0
    except Exception as error:
        report = dict(state='HOLD_NO_LATER_REMOTE_OR_CLI_NO_REPLAY', mode=mode,
            error_type=type(error).__name__, error=str(error), scientific_acceptance=False)
    finally:
        for name in access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    save(mode, 'disposition', report)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
