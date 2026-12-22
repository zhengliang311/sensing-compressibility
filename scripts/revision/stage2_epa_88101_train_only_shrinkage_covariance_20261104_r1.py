"""Budget-independent EPA full-training shrinkage fits; no validation prediction."""
from __future__ import annotations
import argparse
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage2_epa_88101_train_only_shrinkage_covariance_20261104_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
SHARED = ROOT / 'data/stage1b_epa_88101_shared_training_source_20261031_r1'
NODES = tuple('node%03d' % i for i in range(1, 7))
CASES = {'L1__full_training': dict(N=76, scale='L1', scale_id='epa_hourly_pm25_west_us_L1', boundary_task='t26116'),
    'L2__full_training': dict(N=312, scale='L2', scale_id='epa_hourly_pm25_us_L2', boundary_task='t26120')}
MEMORY_BYTES = 4 * 1024**3
POLICY = 'analytic_ledoit_wolf_spherical_tau_normalized_v1'
RCOND_MIN = 1.0e-10
SCALARS = ('shrinkage_alpha', 'spherical_variance', 'dimensionless_delta', 'dimensionless_beta', 'covariance_rcond_lower_bound')


def specification(case):
    return dict(case=case, **CASES[case], training_rows=35064,
        boundary=(ROOT / 'data' / ('stage1b_epa_88101_boundaries_20261101_r2__' + case)).as_posix(),
        selection=(SHARED / case / 'selection.json').as_posix(), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, scope='Stage2_budget_independent_training_covariance_only',
        cases={case: specification(case) for case in CASES}, source_task='t24652', training_gmt=['2018-01-01T00:00:00', '2022-01-01T00:00:00'],
        original_math='scripts/revision/stage2_train_only_sample_lmmse_validation.py:1626-1705',
        shrinkage_policy=POLICY, precision='float64', covariance_rcond_lower_bound_min=RCOND_MIN,
        physical_id_dtype='<U11', row_coordinate='int64 zero-based position in unchanged own physical node axis; never physical ID conversion',
        fit_mean_role='sample-LMMSE mean of original full-training filled z; not a new raw preprocessing center or graph analysis center',
        execution=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600, blas_threads=1,
            allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        graph_basis_K_ranking_or_preprocessing_refit=False, validation_future_or_budget_inputs=False,
        legacy_PeMS_fitted_state_claimed=False, prediction_service_or_deployment_selection=False)


def source_inputs(case):
    target = specification(case); directory = PurePosixPath(target['boundary']); n = target['N']
    result = dict(boundary_manifest=dict(path=(directory / 'manifest.json').as_posix(), max_bytes=65536),
        boundary_complete=dict(path=(directory / 'complete.json').as_posix(), max_bytes=65536),
        own_selection=dict(path=target['selection'], max_bytes=2 * 1024**2))
    for role, filename, size in (
        ('training_z', 'train_model_input_z.npy', 35064 * n * 8),
        ('timestamps', 'train_timestamps_us.npy', 35064 * 8),
        ('physical_ids', 'node_ids.npy', n * 44), ('source_columns', 'source_column_indices.npy', n * 8),
        ('training_center', 'train_center_pm25.npy', n * 8), ('training_scale', 'train_scale_pm25.npy', n * 8)):
        result[role] = dict(path=(directory / filename).as_posix(), max_bytes=size + 512)
    return result


def validate_metadata(case, manifest, complete, selection):
    target = specification(case); summary, cohort = manifest.get('summary', {}), manifest.get('training_cohort_definition', {})
    if ((manifest.get('schema'), manifest.get('scale_id'), manifest.get('source_task_id')) !=
            ('stage1b_epa_88101_boundaries_20261101_r2', target['scale_id'], 't24652')
            or (summary.get('case'), summary.get('retained_stations'), summary.get('train_rows'), summary.get('view')) !=
                (case, target['N'], 35064, 'full_training')
            or (cohort.get('primary_parameter'), cohort.get('source_task_id'), cohort.get('fitting_view')) != ('88101', 't24652', 'full_training')
            or manifest.get('source_unit') != 'Micrograms/cubic meter (LC)' or manifest.get('validation_or_future_read') is not False
            or manifest.get('fitting_center_or_scale_recomputed') is not False or manifest.get('POC_selection_or_eligibility_recomputed') is not False
            or (complete.get('schema'), complete.get('scheduler_task_id'), complete.get('case'), complete.get('state')) !=
                ('stage1b_epa_88101_boundaries_20261101_r2', target['boundary_task'], case, 'OWN_FIT_PRIMARY88101_BOUNDARY_PUBLISHED_ONLY')
            or complete.get('summary') != summary or complete.get('validation_or_future_read') is not False
            or (selection.get('scale'), selection.get('view'), selection.get('fitting_rows'), selection.get('held_stop_rows')) !=
                (target['scale'], 'full_training', 35064, None)):
        raise RuntimeError('own accepted full-training source metadata differs')
    n = target['N']
    expected = {'train_model_input_z.npy': ([35064, n], 'float64'), 'train_timestamps_us.npy': ([35064], 'int64'),
        'node_ids.npy': ([n], '<U11'), 'source_column_indices.npy': ([n], 'int64'),
        'train_center_pm25.npy': ([n], 'float64'), 'train_scale_pm25.npy': ([n], 'float64')}
    if any(manifest.get('artifacts', {}).get(filename) != dict(shape=shape, dtype=dtype) for filename, (shape, dtype) in expected.items()):
        raise RuntimeError('own original training array declarations differ')
    return summary


def validate_axes(case, selection, ids, columns, ticks, center, scale, *, np):
    n = CASES[case]['N']; selected = selection.get('selection', {}).get('selected', [])
    if (ids.dtype != np.dtype('U11') or ids.shape != (n,) or len(np.unique(ids)) != n
            or columns.dtype != np.int64 or columns.shape != (n,) or len(np.unique(columns)) != n
            or (columns < 0).any() or (columns >= 1267).any()
            or [row.get('site') for row in selected] != ids.tolist()
            or [row.get('source_column') for row in selected] != columns.tolist()
            or ticks.dtype != np.int64 or ticks.shape != (35064,)
            or ticks[0] != int(np.datetime64('2018-01-01T00', 'us').astype(np.int64))
            or ticks[-1] != int(np.datetime64('2021-12-31T23', 'us').astype(np.int64)) or not np.all(np.diff(ticks) == 3600000000)
            or any(value.dtype != np.float64 or value.shape != (n,) or not np.isfinite(value).all() for value in (center, scale))
            or (scale < 1e-6).any()):
        raise RuntimeError('original physical U11/source-column/training-calendar/normalization axis differs')
    keys = [row.get('stream_key', []) for row in selected]
    if any(len(key) != 6 or '-'.join(key[:3]) != site or key[3] != '88101'
            or key[5] != 'Micrograms/cubic meter (LC)' for key, site in zip(keys, ids)):
        raise RuntimeError('original fixed primary stream-to-physical-ID mapping differs')


def read_inputs(case, *, np):
    paths = source_inputs(case)
    records = {role: json.loads(Path(paths[role]['path']).read_text(encoding='utf-8'))
        for role in ('boundary_manifest', 'boundary_complete', 'own_selection')}
    summary = validate_metadata(case, records['boundary_manifest'], records['boundary_complete'], records['own_selection'])
    arrays = {role: np.load(paths[role]['path'], mmap_mode='r', allow_pickle=False)
        for role in ('training_z', 'timestamps', 'physical_ids', 'source_columns', 'training_center', 'training_scale')}
    validate_axes(case, records['own_selection'], *(arrays[role] for role in
        ('physical_ids', 'source_columns', 'timestamps', 'training_center', 'training_scale')), np=np)
    train = np.asarray(arrays['training_z'])
    if train.dtype != np.float64 or train.shape != (35064, CASES[case]['N']) or not np.isfinite(train).all():
        raise RuntimeError('original own full-training filled z is not finite float64 on its fixed axes')
    return train, arrays['physical_ids'], summary


def fit_training_covariance(train, *, np):
    """Original numerical segment1626-1705; direct training arrays, no old ABI bypass."""
    if train.dtype != np.float64 or train.ndim != 2 or min(train.shape) < 2 or not np.isfinite(train).all():
        raise RuntimeError('finite float64 training matrix required')
    observation_count, n_nodes = train.shape
    mean = np.mean(train, axis=0, dtype=np.float64)
    centered = train - mean
    sample = (centered.T @ centered) / float(observation_count)
    sample = (sample + sample.T) * 0.5
    if not np.all(np.isfinite(sample)): raise RuntimeError('training sample covariance is non-finite')
    trace_sample = float(np.trace(sample)); tau = trace_sample / n_nodes
    if not math.isfinite(tau) or tau <= 0.0: raise RuntimeError('training covariance has no positive spherical variance')
    identity = np.eye(n_nodes, dtype=np.float64)
    normalized_centered = centered / math.sqrt(tau)
    if not np.all(np.isfinite(normalized_centered)): raise RuntimeError('tau-normalized training deviations are non-finite')
    normalized_sample = (normalized_centered.T @ normalized_centered) / float(observation_count)
    normalized_sample = (normalized_sample + normalized_sample.T) * 0.5
    if not np.all(np.isfinite(normalized_sample)): raise RuntimeError('tau-normalized training covariance is non-finite')
    delta = float(np.sum((normalized_sample - identity) ** 2, dtype=np.float64))
    frobenius_squared = float(np.sum(normalized_sample * normalized_sample, dtype=np.float64))
    row_squared_norm = np.einsum('ij,ij->i', normalized_centered, normalized_centered, dtype=np.float64)
    fourth_norm_sum = math.fsum(float(value * value) for value in row_squared_norm)
    correction = float(observation_count) * frobenius_squared
    beta_numerator = fourth_norm_sum - correction
    roundoff_allowance = 256.0 * np.finfo(np.float64).eps * max(abs(fourth_norm_sum), abs(correction), np.finfo(np.float64).tiny)
    if beta_numerator < -roundoff_allowance: raise RuntimeError('analytic shrinkage variance estimate is materially negative')
    beta = max(0.0, beta_numerator) / float(observation_count * observation_count)
    delta_tolerance = 256.0 * np.finfo(np.float64).eps * max(frobenius_squared, float(n_nodes), np.finfo(np.float64).tiny)
    alpha = 1.0 if delta <= delta_tolerance else min(1.0, max(0.0, beta / delta))
    covariance = (1.0 - alpha) * sample + alpha * tau * identity
    covariance = (covariance + covariance.T) * 0.5
    if not np.all(np.isfinite(covariance)): raise RuntimeError('shrinkage covariance is non-finite')
    lower_eigenvalue_bound = alpha * tau
    upper_eigenvalue_bound = (1.0 - alpha) * trace_sample + alpha * tau
    rcond_lower_bound = lower_eigenvalue_bound / upper_eigenvalue_bound if upper_eigenvalue_bound > 0.0 else 0.0
    if not math.isfinite(rcond_lower_bound) or rcond_lower_bound < RCOND_MIN:
        raise RuntimeError('training-only covariance cannot certify the frozen reciprocal-condition bound')
    mean = np.array(mean, dtype=np.float64, order='C', copy=True)
    covariance = np.array(covariance, dtype=np.float64, order='C', copy=True)
    mean.setflags(write=False); covariance.setflags(write=False)
    return dict(mean_z=mean, covariance=covariance, shrinkage_alpha=float(alpha), spherical_variance=float(tau),
        dimensionless_delta=float(delta), dimensionless_beta=float(beta), covariance_rcond_lower_bound=float(rcond_lower_bound))


def write_json(path, value):
    body = json.dumps(value, sort_keys=True, allow_nan=False).encode('utf-8') + b'\n'
    if len(body) > 32768: raise RuntimeError('small EPA covariance result exceeds32KiB')
    with path.open('xb') as stream: stream.write(body)


def publish(case, *, np, task, node, resources):
    target = specification(case); train, ids, summary = read_inputs(case, np=np)
    fit = fit_training_covariance(train, np=np)
    values = dict(mean_z=fit['mean_z'], covariance=fit['covariance'], physical_node_ids=np.asarray(ids),
        row_indices=np.arange(target['N'], dtype=np.int64))
    directory = Path(target['output']); directory.mkdir(parents=True)
    for name, array in values.items():
        with (directory / (name + '.npy')).open('xb') as stream: np.save(stream, array, allow_pickle=False)
    result = dict(schema=NAME, state='TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE',
        case=case, scheduler_task_id=task, node=node, uid=1004, gid=1008, target=target, source_task='t24652',
        training_rows=summary['train_rows'], shrinkage_policy=POLICY, precision='float64',
        fit_scalars={key: fit[key] for key in SCALARS},
        arrays={name + '.npy': dict(shape=list(array.shape), dtype=str(array.dtype)) for name, array in values.items()},
        covariance_trace=float(np.trace(fit['covariance'])), covariance_diagonal_min=float(np.diag(fit['covariance']).min()),
        covariance_symmetry_max_abs=float(np.max(np.abs(fit['covariance'] - fit['covariance'].T))),
        source_preprocessing='unchanged own full-training fixed primary88101 causal filled z with saved observed-value center/scale',
        fit_mean_role=binding_definition()['fit_mean_role'], physical_ID_to_row_order='preserved U11 IDs with explicit int64 positional row_indices',
        legacy_PeMS_fitted_state_claimed=False, budget_or_ranking_or_basis_inputs_used=False,
        raw_archive_read=False, validation_or_future_read=False, source_arrays_modified=False,
        graph_basis_K_ranking_or_preprocessing_refit=False, prediction_service_or_deployment_selection=False,
        start_resources=resources, runtime=dict(python=sys.version.split()[0], numpy=np.__version__), scientific_acceptance=False)
    write_json(directory / 'complete.json', result)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=tuple(CASES), required=True); parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(dict(state='PREPARED_NOT_EXECUTED', target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + '.json')).read_text(encoding='utf-8')) != binding_definition():
        raise RuntimeError('fixed EPA covariance binding differs')
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve()
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != '1' for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('fixed Scheduleurm CPU/source/runtime/BLAS1 context required')
    memory = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError('EPA covariance needs1CPU and4GiB actual memory')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3'): raise RuntimeError('original numerical runtime differs')
    result = publish(args.case, np=np, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
