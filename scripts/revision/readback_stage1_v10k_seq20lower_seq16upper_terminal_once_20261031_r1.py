"""First seven small originals for sole t23150/t23168, then main child-only review."""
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
import observe_stage1_v10k_seq20_lower1_first_runtime_once_20261030_r1 as lower
import observe_stage1_v10k_seq16_upper1_first_runtime_once_20261030_r1 as upper
from readback_stage1_three_v10k_terminal_once_20261029_r1 import SOURCE, SUCCESS_NAMES as NAMES
from readback_stage1_v10k_seq18_lower1_t18549_once_20261023_r1 import terminal_summary

LOCAL, ROOT = lower.dispatch.LOCAL, lower.dispatch.ROOT
BASE = LOCAL / 'logs/stage1_v10k_seq20lower_seq16upper_terminal_20261031_r1'
DESTINATION = LOCAL / 'logs/stage1_v10k_seq20lower_seq16upper_terminal_originals_20261031_r1'
TASKS = (
    dict(key='seq20_lower1', task='t23150', node='node002',
        run='seq20_lower1_verifiedfirst_10062500_10093750_r3_scheduleurm_20261030T122828Z'),
    dict(key='seq16_upper1', task='t23168', node='node003',
        run='seq16_upper1_verifiedfirst_08187500_08250000_r3_scheduleurm_20261030T124935Z'),
)
WAIT = 'FIXED_TWO_NOT_ALL_CACHED_SUCCESS_TERMINAL_NO_SESSION'


def binding_context(item):
    if item == TASKS[0]:
        return lower, lower.dispatch.context('seq20_lower1')
    if item == TASKS[1]:
        return upper, upper.dispatch.context()
    raise RuntimeError('only the two confirmed new terminal identities are supported')


def save(label, value):
    with Path(str(BASE) + '.' + label + '.json').open('x', encoding='utf-8') as stream:
        json.dump(value, stream, sort_keys=True, allow_nan=False); stream.write('\n')


def require(value, wanted, label):
    if any(type(value.get(key)) is not type(expected) or value[key] != expected for key, expected in wanted.items()):
        raise ValueError(label + ' differs')


def bind_candidate(item, receipt, task, manifest):
    binding, _context = binding_context(item)
    if binding.candidate(receipt, task) != 'STARTED_CANDIDATE':
        return None
    if task.get('status') != 'done' or type(task.get('exit_code')) is not int or task['exit_code'] != 0:
        return None
    return binding.expected_metadata(manifest)


def paths(item, manifest):
    run = PurePosixPath(ROOT) / '.scheduleurm_runs/stage1_v10k' / item['run']
    canonical = PurePosixPath(ROOT) / 'figures/revision/stage1_parseval_v2/tamu_resolution_20260714/v10k_slepc_slices_r2' / manifest['prefix']
    return dict(zip(NAMES, map(str, (run / 'exit.json', run / 'published.json',
        PurePosixPath(ROOT) / '.scheduleurm_claims/stage1_v10k' / manifest['prefix'] / 'complete.json',
        canonical.with_suffix('.json'), PurePosixPath(str(canonical) + '.time.txt'),
        run / 'solver.stdout.log', run / 'solver.stderr.log'))))


def decode_files(item, task, manifest, observed):
    require(observed, dict(state='V10K_TERMINAL_SMALL_ORIGINALS_CAPTURED_PENDING_DISPOSITION', capture_complete=True,
        task_id=item['task'], node=item['node'], run_id=item['run'], prefix=manifest['prefix'], interval=manifest['interval'],
        uid=1004, gid=1008, original_exit_code=0, original_exit_token_matches=True, arrays_read=False,
        source_audit=False, initial_chain_read=False, new_hashes=False, scientific_execution=False,
        scientific_acceptance=False), 'original terminal capture')
    fields = observed.get('original_scheduler_exit', '').strip().split('\t')
    if (len(fields) != 3 or int(fields[0]) != 0 or fields[2] != task['exit_status_token']
            or not math.isfinite(float(fields[1])) or float(fields[1]) <= 0):
        raise ValueError('original scheduler exit/token/time differs')
    rows = observed['originals']; expected_paths = paths(item, manifest)
    if [row['name'] for row in rows] != list(NAMES):
        raise ValueError('exact seven original files required')
    files = {}
    for row in rows:
        body = base64.b64decode(row['data_base64'], validate=True); name = row['name']
        if (row['remote_path'] != expected_paths[name] or len(body) != row['bytes'] or len(body) > 65536
                or (not body and name not in ('solver.stdout.log', 'solver.stderr.log'))):
            raise ValueError('original small-file path/size differs')
        files[name] = body
    if sum(map(len, files.values())) != observed['original_bytes'] or sum(map(len, files.values())) > 360448:
        raise ValueError('original small-file aggregate differs')
    return files


def collect(item, task, manifest, wanted, session):
    command = lower.dispatch.access.transport.python_command(SOURCE, item['node'], item['task'], task['exit_status_path'],
        task['exit_status_token'], ROOT, item['run'], manifest['prefix'], str(task['exit_code']), json.dumps(wanted),
        environment={'PYTHONDONTWRITEBYTECODE': '1'})
    reply = session.node(item['node'], command, timeout=45)
    save(item['task'] + '_result', dict(selected_gateway=session.selected_gateway, returncode=reply.returncode,
        stdout=reply.stdout, stderr=reply.stderr))
    if reply.returncode or reply.stderr or len(reply.stdout.encode()) > 524288:
        raise RuntimeError('terminal request incomplete; no later request/reconnect/replay')
    observed = json.loads(reply.stdout); files = decode_files(item, task, manifest, observed)
    destination = DESTINATION / item['task']; destination.mkdir()
    for name, body in files.items():
        target = destination / name
        with target.open('xb') as stream:
            stream.write(body)
        if target.read_bytes() != body:
            raise ValueError('first copied original bytes differ; no recovery replay')
    expected_paths = paths(item, manifest); total = sum(map(len, files.values()))
    save(item['task'] + '_copy', dict(task_id=item['task'], target_key=item['key'], node=item['node'], run_id=item['run'],
        prefix=manifest['prefix'], interval=manifest['interval'], original_scheduler_exit=observed['original_scheduler_exit'],
        original_exit_token_matches=True, files=[dict(name=name, remote_path=expected_paths[name], bytes=len(body),
            first_copy_bytes_compared=True) for name, body in files.items()], original_bytes=total,
        destination=str(destination.relative_to(LOCAL)).replace('\\', '/'), scientific_acceptance=False))
    return files, total


def qualify(item, manifest, wanted, files):
    worker, published, claim, canonical = [json.loads(files[name]) for name in NAMES[:4]]
    for value in (worker, published, claim):
        require(value, wanted, 'original worker/publication identity')
        require(value, dict(dependency_sha256=manifest['scientific_dependencies']), 'original scientific binding')
    require(worker, dict(exit_code=0, solver_returncode=0, status='complete', reason='scientific_result_published',
        cleanup_error=None), 'original worker exit')
    expected_paths = paths(item, manifest)
    require(published, dict(state='COMPLETED', json_published_last=True, canonical=dict(json=expected_paths['canonical.json'],
        npz=expected_paths['canonical.json'][:-5] + '.npz', time=expected_paths['canonical.time.txt'])), 'original publication')
    if published != claim:
        raise ValueError('original publication and claim differ')
    solver = terminal_summary(files['solver.stdout.log'].decode('utf-8'))
    require(solver, dict(status='complete', scale_id='tamu_voltage_N10000', subset='L1+L2+L3+L4', system='power', layer_count=4,
        spectral_contract='parseval_full_lifted_projector_v2', backend='slepc-3.14.2-krylovschur-spectrum-slicing',
        matrix_sha256='ce40e2cc6a0d160bc7f79b32b43a1d9abeedb91327c813589c4d7cbbfc7a28c1',
        cache_path='data/path_b_cache_fullscale/tamu_voltage_full2016_N10000.pkl', matrix_shape=[40000, 40000],
        matrix_nnz=67942238, omega=10.0, tol=1e-9, max_relative_residual_allowed=1e-7, interval=manifest['interval'],
        validation=dict(performed=False, reason='not requested')), 'original solver settings')
    if canonical != solver:
        raise ValueError('canonical and final solver stdout differ')
    for key in ('n_eigenpairs', 'eps_converged_reason', 'eps_iteration_count'):
        if type(solver.get(key)) is not int or solver[key] <= 0:
            raise ValueError('normal convergence/count absent')
    keys = ('eigenvalue_min', 'eigenvalue_max', 'relative_residual_max', 'captured_energy_fraction', 'parseval_total_energy', 'modal_energy_sum')
    if any(type(solver.get(key)) not in (int, float) or not math.isfinite(solver[key]) for key in keys):
        raise ValueError('nonfinite scientific scalar')
    lo, hi, residual, fraction, total, modal = [solver[key] for key in keys]
    gaps = [lo - manifest['interval'][0], manifest['interval'][1] - hi]
    if (lo > hi or not 0 <= residual <= 1e-7 or min(gaps) <= 1e-8 or not 0 <= fraction <= 1 or modal < 0
            or not math.isclose(total, 15915.344416774478, rel_tol=1e-12, abs_tol=1e-9)
            or not math.isclose(fraction, modal / total, rel_tol=1e-12, abs_tol=1e-15)):
        raise ValueError('original residual/boundary/Parseval relation failed')
    require(published, dict(validation={key:solver[key] for key in
        ('n_eigenpairs', 'eigenvalue_min', 'eigenvalue_max', 'relative_residual_max', 'captured_energy_fraction')}),
        'original compute-node outer all-record validation')
    time_text = files['canonical.time.txt'].decode('utf-8')
    timed = [line.strip() for line in time_text.splitlines() if line.strip().startswith('Command being timed: ')]
    if len(timed) != 1 or re.search(r'(?m)^\s*Exit status: 0\s*$', time_text) is None or files['solver.stderr.log']:
        raise ValueError('original GNU time/exit/stderr differs')
    command = shlex.split(timed[0].split(': ', 1)[1][1:-1])
    def option(name):
        for index, value in enumerate(command):
            if value == name:
                return command[index + 1]
            if value.startswith(name + '='):
                return value.split('=', 1)[1]
        raise ValueError('original timed solver option absent: ' + name)
    solver_path = ROOT + '/code_snapshots/stage1_v10k_seq17_half1_direct_20261015/scripts/revision/stage1_slepc_spectrum_slice.py'
    if (command[:3] != [lower.dispatch.PYTHON, '-u', solver_path] or option('--registry') != 'configs/fullscale_systems_registry.csv'
            or option('--scale-id') != solver['scale_id'] or option('--subset') != solver['subset']
            or float(option('--omega')) != 10.0 or float(option('--tol')) != 1e-9 or float(option('--max-relative-residual')) != 1e-7
            or [float(option('--lower')), float(option('--upper'))] != manifest['interval']
            or option('--out-prefix') != '.scheduleurm_runs/stage1_v10k/' + item['run'] + '/staging/' + manifest['prefix']):
        raise ValueError('original GNU timed command differs')
    return dict(state='MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT_ACCEPTANCE', task_id=item['task'], target_key=item['key'],
        node=item['node'], run_id=item['run'], prefix=manifest['prefix'], interval=manifest['interval'], expected_count=None,
        n_eigenpairs=solver['n_eigenpairs'], max_relative_residual=residual, eigenvalue_min=lo, eigenvalue_max=hi,
        boundary_distances=gaps, original_outer_all_record_validation_relied_on=True,
        canonical_stdout_publication_claim_worker_time_agree=True, scientific_acceptance=False,
        parent_full_spectrum_or_energy_promoted=False)


def execute():
    if (Path.cwd().resolve() != LOCAL.resolve() or upper.dispatch.LOCAL != LOCAL or upper.dispatch.ROOT != ROOT
            or DESTINATION.exists() or Path(str(BASE) + '.intent.json').exists()):
        raise RuntimeError('canonical cwd and unused new fixed-two terminal identity/destination required')
    records = lower.dispatch.records.exact_queue_records([item['task'] for item in TASKS]); fixed = []
    for item in TASKS:
        binding, c = binding_context(item); manifest = binding.dispatch.load(c, 'manifest'); task = records[item['task']]
        wanted = bind_candidate(item, binding.dispatch.load(c, 'receipt'), task, manifest)
        if wanted is None:
            return dict(state=WAIT, task_id=item['task'], remote_requests=0, scientific_acceptance=False)
        fixed.append((item, task, manifest, wanted))
    save('intent', dict(state='CONSUMED_BEFORE_NEW_FIXED_TWO_TERMINAL_REQUESTS', tasks=[item['task'] for item in TASKS],
        files=list(NAMES), per_file_max_bytes=65536, aggregate_max_bytes_per_task=360448,
        arrays_read=False, source_audit=False, initial_chain_read=False, new_hashes=False, scientific_execution=False))
    DESTINATION.mkdir(); results = []
    keys = {name:Path(r'C:\Users\Liang\.ssh\id_ed25519') for name in ('GPU2', 'GPU1', '311linux', 'HPC')}
    with lower.dispatch.access.KeyObservationSession(keys) as session:
        for item, task, manifest, wanted in fixed:
            files, total = collect(item, task, manifest, wanted, session)
            report = qualify(item, manifest, wanted, files); report['original_bytes'] = total
            save(item['task'] + '_main', report); results.append(report)
    return dict(state='FIXED_TWO_MAIN_PASS_CHILD_ONLY_PENDING_INDEPENDENT', results=results, remote_requests=2,
        original_bytes=sum(row['original_bytes'] for row in results), arrays_read=False, new_scientific_execution=False,
        scientific_acceptance=False, global_count_promotion=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--execute', action='store_true'); args = parser.parse_args(argv)
    if not args.execute:
        print(json.dumps(dict(state='NEW_FIXED_TWO_TERMINAL_PREPARATION_ONLY', remote_requests=0))); return 0
    code = 2
    try:
        report = execute(); code = 0
    except Exception as exc:
        report = dict(state='HOLD_FIXED_TWO_TERMINAL_NO_LATER_REMOTE_OR_REPLAY', error_type=type(exc).__name__,
            error=str(exc), scientific_acceptance=False)
    finally:
        for name in lower.dispatch.access.PASSWORD_ENVIRONMENTS:
            os.environ.pop(name, None)
    if report.get('state') != WAIT:
        save('disposition', report)
    print(json.dumps(report, sort_keys=True)); return code


if __name__ == '__main__':
    raise SystemExit(main())
