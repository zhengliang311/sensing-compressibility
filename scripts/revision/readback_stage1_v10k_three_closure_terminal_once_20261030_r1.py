"""First small terminal originals of t23092/3/4, followed by child-only disposition."""
import argparse
import base64
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import observe_stage1_v10k_four_closure_initial_once_20261030_r1 as binding
import readback_stage1_three_v10k_terminal_once_20261029_r1 as retained
from readback_stage1_v10k_seq18_lower1_t18549_once_20261023_r1 import terminal_summary

dispatch = binding.dispatch
LOCAL = dispatch.LOCAL
BASE = LOCAL / 'logs/stage1_v10k_three_closure_terminal_20261030_r1'
DESTINATION = LOCAL / 'logs/stage1_v10k_three_closure_terminal_originals_20261030_r1'
TARGETS = binding.TARGETS
NAMES = retained.SUCCESS_NAMES
SOURCE = retained.SOURCE


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def paths(item, manifest):
    root = PurePosixPath(dispatch.ROOT)
    run = root / '.scheduleurm_runs/stage1_v10k' / item['run']
    canonical = root / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2' / manifest['prefix']
    return dict(zip(NAMES, map(str, (run/'exit.json', run/'published.json',
        root/'.scheduleurm_claims/stage1_v10k'/manifest['prefix']/'complete.json',
        canonical.with_suffix('.json'), PurePosixPath(str(canonical)+'.time.txt'),
        run/'solver.stdout.log', run/'solver.stderr.log'))))


def require(value, wanted, label):
    if any(type(value.get(k)) is not type(v) or value[k] != v for k, v in wanted.items()):
        raise ValueError(label + ' differs')


def collect(item, task, manifest, session):
    wanted = binding.expected_metadata(item, manifest)
    command = dispatch.access.transport.python_command(SOURCE, item['node'], item['task'],
        task['exit_status_path'], task['exit_status_token'], dispatch.ROOT, item['run'],
        manifest['prefix'], str(task['exit_code']), json.dumps(wanted), environment={'PYTHONDONTWRITEBYTECODE':'1'})
    reply = session.node(item['node'], command, timeout=45)
    save(item['task']+'_result', dict(selected_gateway=session.selected_gateway,
        returncode=reply.returncode, stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError('terminal request incomplete; no later request, reconnection or replay')
    observed = json.loads(reply.stdout)
    require(observed, dict(state='V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION',
        capture_complete=True, task_id=item['task'], node=item['node'], run_id=item['run'],
        prefix=manifest['prefix'], interval=manifest['interval'], uid=1004, gid=1008,
        original_exit_code=0, original_exit_token_matches=True, arrays_read=False,
        source_audit=False, initial_chain_read=False, new_hashes=False, scientific_execution=False,
        scientific_acceptance=False), 'original terminal capture')
    fields = observed['original_scheduler_exit'].strip().split('\t')
    if (len(fields) != 3 or int(fields[0]) != 0 or fields[2] != task['exit_status_token']
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0):
        raise ValueError('original scheduler exit/token/time differs')
    rows = observed['originals']; expected_paths = paths(item, manifest)
    if [row['name'] for row in rows] != list(NAMES): raise ValueError('exact seven original files required')
    files = {}
    for row in rows:
        body = base64.b64decode(row['data_base64'], validate=True); name = row['name']
        if (row['remote_path'] != expected_paths[name] or len(body) != row['bytes'] or len(body) > 65536
                or (not body and name not in ('solver.stdout.log','solver.stderr.log'))):
            raise ValueError('original file path/size differs')
        files[name] = body
    total = sum(map(len, files.values()))
    if total != observed['original_bytes'] or total > 360448: raise ValueError('original aggregate differs')
    destination = DESTINATION/item['task']; destination.mkdir()
    for name, body in files.items():
        path = destination/name
        with path.open('xb') as stream: stream.write(body)
        if path.read_bytes() != body: raise ValueError('first copied bytes differ; no recovery replay')
    save(item['task']+'_copy', dict(task_id=item['task'], target_key=item['key'], node=item['node'],
        run_id=item['run'], prefix=manifest['prefix'], interval=manifest['interval'],
        original_scheduler_exit=observed['original_scheduler_exit'], original_exit_token_matches=True,
        files=[dict(name=name, remote_path=expected_paths[name], bytes=len(body), first_copy_bytes_compared=True)
            for name, body in files.items()], original_bytes=total,
        destination=str(destination.relative_to(LOCAL)).replace('\\','/'), scientific_acceptance=False))
    return files, total


def qualify(item, manifest, files):
    worker, published, claim, canonical = [json.loads(files[name]) for name in NAMES[:4]]
    wanted = binding.expected_metadata(item, manifest)
    for value in (worker, published, claim):
        require(value, wanted, 'original worker/publication identity')
        require(value, dict(dependency_sha256=manifest['scientific_dependencies']), 'original scientific binding')
    require(worker, dict(exit_code=0, solver_returncode=0, status='complete',
        reason='scientific_result_published', cleanup_error=None), 'original worker exit')
    expected_paths = paths(item, manifest)
    require(published, dict(state='COMPLETED', json_published_last=True,
        canonical=dict(json=expected_paths['canonical.json'], npz=expected_paths['canonical.json'][:-5]+'.npz',
            time=expected_paths['canonical.time.txt'])), 'original publication')
    if published != claim: raise ValueError('original publication and claim differ')
    solver = terminal_summary(files['solver.stdout.log'].decode('utf-8'))
    require(solver, dict(status='complete', scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4',
        system='power', layer_count=4, spectral_contract='parseval_full_lifted_projector_v2',
        backend='slepc-3.14.2-krylovschur-spectrum-slicing',
        matrix_sha256='ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1',
        cache_path='data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl',
        matrix_shape=[40000,40000], matrix_nnz=67942238, omega=10.0, tol=1e-9,
        max_relative_residual_allowed=1e-7, interval=manifest['interval'],
        validation=dict(performed=False, reason='not requested')), 'original solver settings')
    if canonical != solver: raise ValueError('canonical and final solver stdout differ')
    for key in ('n_eigenpairs','eps_converged_reason','eps_iteration_count'):
        if type(solver.get(key)) is not int or solver[key] <= 0: raise ValueError('normal convergence/count absent')
    keys = ('eigenvalue_min','eigenvalue_max','relative_residual_max','captured_energy_fraction','parseval_total_energy','modal_energy_sum')
    if any(type(solver.get(k)) not in (int,float) or not math.isfinite(solver[k]) for k in keys):
        raise ValueError('nonfinite scientific scalar')
    lower, upper, residual, fraction, total, modal = [solver[k] for k in keys]
    gaps = [lower-manifest['interval'][0], manifest['interval'][1]-upper]
    if (lower > upper or not 0 <= residual <= 1e-7 or min(gaps) <= 1e-8 or not 0 <= fraction <= 1 or modal < 0
            or not math.isclose(total,15915.344416774478,rel_tol=1e-12,abs_tol=1e-9)
            or not math.isclose(fraction,modal/total,rel_tol=1e-12,abs_tol=1e-15)):
        raise ValueError('residual/boundary/original Parseval relation failed')
    require(published, dict(validation={k:solver[k] for k in
        ('n_eigenpairs','eigenvalue_min','eigenvalue_max','relative_residual_max','captured_energy_fraction')}),
        'original outer all-record validation')
    time_text = files['canonical.time.txt'].decode('utf-8')
    timed = [line.strip() for line in time_text.splitlines() if line.strip().startswith('Command being timed: ')]
    if len(timed) != 1 or re.search(r'(?m)^\s*Exit status: 0\s*$',time_text) is None or files['solver.stderr.log']:
        raise ValueError('original GNU time/exit/stderr differs')
    command = shlex.split(timed[0].split(': ',1)[1][1:-1])
    def option(name):
        for index, value in enumerate(command):
            if value == name: return command[index+1]
            if value.startswith(name+'='): return value.split('=',1)[1]
        raise ValueError('solver option absent: '+name)
    solver_path = dispatch.ROOT+'/code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py'
    if (command[:3] != [dispatch.PYTHON,'-u',solver_path] or option('--registry') != 'configs/fullscale_systems_registry.csv'
            or option('--scale-id') != solver['scale_id'] or option('--subset') != solver['subset']
            or float(option('--omega')) != 10.0 or float(option('--tol')) != 1e-9
            or float(option('--max-relative-residual')) != 1e-7
            or [float(option('--lower')),float(option('--upper'))] != manifest['interval']
            or option('--out-prefix') != '.scheduleurm_runs/stage1_v10k/'+item['run']+'/staging/'+manifest['prefix']):
        raise ValueError('original timed command differs')
    return dict(task_id=item['task'],target_key=item['key'],node=item['node'],interval=manifest['interval'],
        state='MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE',n_eigenpairs=solver['n_eigenpairs'],expected_count=None,
        max_relative_residual=residual,eigenvalue_min=lower,eigenvalue_max=upper,boundary_distances=gaps,
        original_outer_all_record_validation_relied_on=True,canonical_stdout_publication_claim_worker_time_agree=True,
        scientific_acceptance=False,parent_full_spectrum_or_energy_promoted=False)


def execute():
    if Path.cwd().resolve() != LOCAL.resolve() or DESTINATION.exists() or Path(str(BASE)+'.intent.json').exists():
        raise RuntimeError('canonical cwd and unused new terminal identity required')
    tasks = dispatch.records.exact_queue_records([item['task'] for item in TARGETS]); fixed = []
    for item in TARGETS:
        context = dispatch.context(item['key']); task = tasks[item['task']]
        if binding.candidate(item,dispatch.load(context,'receipt'),task) != 'STARTED_CANDIDATE':
            raise RuntimeError('new fixed terminal identity differs')
        if task.get('status') != 'done' or type(task.get('exit_code')) is not int or task['exit_code'] != 0:
            raise RuntimeError('all three exact cached success candidates required before Session')
        manifest = dispatch.load(context,'manifest'); binding.expected_metadata(item,manifest)
        fixed.append((item,task,manifest))
    save('intent',dict(state='CONSUMED_BEFORE_NEW_THREE_TERMINAL_READS',tasks=[i['task'] for i in TARGETS],
        files=list(NAMES),arrays_read=False,initial_chain_read=False,new_hashes=False,scientific_execution=False))
    DESTINATION.mkdir(); results = []
    keys = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2','GPU1','311linux','HPC')}
    with dispatch.access.KeyObservationSession(keys) as session:
        for item,task,manifest in fixed:
            files,total = collect(item,task,manifest,session)
            report = qualify(item,manifest,files); report['original_bytes'] = total
            save(item['task']+'_main',report); results.append(report)
    return dict(state='THREE_CLOSURE_MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT',results=results,
        remote_requests=3,original_bytes=sum(r['original_bytes'] for r in results),
        arrays_read=False,new_scientific_execution=False,scientific_acceptance=False,global_count_promotion=False)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--execute',action='store_true');args=parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='NEW_THREE_CLOSURE_TERMINAL_PREPARATION_ONLY',remote_requests=0)));return 0
    code=2
    try: report=execute();code=0
    except Exception as exc:
        report=dict(state='HOLD_NEW_THREE_TERMINAL_NO_LATER_REQUEST_OR_REPLAY',error_type=type(exc).__name__,error=str(exc),scientific_acceptance=False)
    finally:
        for name in dispatch.access.PASSWORD_ENVIRONMENTS:os.environ.pop(name,None)
    save('disposition',report);print(json.dumps(report,sort_keys=True));return code


if __name__=='__main__':raise SystemExit(main())
