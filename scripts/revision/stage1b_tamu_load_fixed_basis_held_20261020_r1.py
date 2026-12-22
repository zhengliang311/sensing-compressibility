"""Two fixed TAMU MW training-internal held projections; no refitting."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import socket
import sys

ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SCHEMA = 'stage1b_tamu_load_fixed_basis_held_20261020_r1'
BOUNDARY = ROOT / 'data/stage1b_tamu_load_calendar_boundary_20261018_r1'
GRAPH_PREFIX = 'stage1b_tamu_load_training_graph_20261018_r1__'
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SCORING_SOURCE = ROOT / 'code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py'
MEMORY_BYTES, PHYSICAL_N, HELD_ROWS = 4 * 1024**3, 1125, 1464
MODEL_SIGNAL = 'causally_filled_MW_minus_this_view_fitting_complete_observation_mean_MW'
HELD_NAMES = ('held_training_model_input_centered_mw.npy', 'held_training_observed.npy',
              'held_training_timestamps_us.npy', 'node_ids.npy')
FITTED_NAMES = ('node_basis.npy', 'analysis_center_mw.npy', 'node_ids.npy')
FOLDS = {
    'train_janfeb_hold_marapr': dict(fitting_rows=1440, rank=956, graph_task='t10576',
        held_start='2016-03-01T00:00', held_stop='2016-05-01T00:00'),
    'train_janapr_hold_mayjun': dict(fitting_rows=2904, rank=954, graph_task='t10577',
        held_start='2016-05-01T00:00', held_stop='2016-07-01T00:00'),
}


def paths_for(view):
    if view not in FOLDS:
        raise ValueError('only the two prescribed TAMU training-internal folds are allowed')
    return (BOUNDARY / view, ROOT / 'data' / (GRAPH_PREFIX + view),
            ROOT / 'data' / (SCHEMA + '__' + view))


def validate_publications(view, boundary, graph):
    """Bind existing accepted publications without repeating their science."""
    fold = FOLDS[view]
    source, graph_path, _ = paths_for(view)
    summary = boundary.get('summary', {})
    exact_summary = dict(name=view, source_unit='MW', model_signal=MODEL_SIGNAL,
        train_rows=fold['fitting_rows'], retained_buses=PHYSICAL_N, held_rows=HELD_ROWS,
        held_role='training_internal_roll_forward_only', standard_deviation_scaling=False,
        log1p_applied=False,
        held_fill='last_filled_training_MW_then_current_or_earlier_held_complete_observations_only')
    exact_graph = dict(schema='stage1b_tamu_load_training_graph_20261018_r1',
        state='TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY', view=view,
        scheduler_task_id=fold['graph_task'], scale_id='tamu_load_N1125', source_unit='MW',
        source_view=str(source), source_model=str(source / 'train_model_input_centered_mw.npy'),
        held_block_read=False, validation_or_future_read=False)
    if (boundary.get('schema') != 'stage1b_tamu_load_calendar_boundary_20261018_r1'
            or boundary.get('scale_id') != 'tamu_load_N1125' or boundary.get('source_unit') != 'MW'
            or boundary.get('validation_or_future_numeric_cells_parsed') is not False
            or any(summary.get(key) != value for key, value in exact_summary.items())
            or any(graph.get(key) != value for key, value in exact_graph.items())):
        raise RuntimeError('accepted TAMU own-view MW boundary/graph publication binding differs')
    structure = graph.get('summary', {})
    if (structure.get('physical_node_count') != PHYSICAL_N or structure.get('fitting_rows') != fold['fitting_rows']
            or structure.get('K_op') != fold['rank'] or structure.get('complete_spectrum') is not True
            or structure.get('resolved') is not True
            or fold['rank'] not in structure.get('certified_eigenspace_block_ends', [])):
        raise RuntimeError('accepted TAMU own-view fixed rank or complete physical-node basis differs')
    return source, graph_path


def score_inputs(held_centered_mw, basis, fitted_analysis_center_mw, mask, scoring, *, rank):
    # The supplied held array already subtracts the boundary fitting mean.
    # The existing pure projection subtracts only the graph analysis center.
    result = scoring.score_fixed_subspace(held_centered_mw, basis, fitted_analysis_center_mw, mask, rank=rank)
    result.update(schema=SCHEMA, source_unit='MW', model_input_unit='MW',
        energy_signal='causally_filled_MW_minus_boundary_fitting_mean_minus_graph_fitted_analysis_mean',
        centering='subtract_existing_fitted_analysis_center_mw_from_boundary_centered_mw_only',
        boundary_training_center_subtracted_again=False, held_filling='existing_causal_MW_boundary_input',
        normalization='none_no_log1p_no_standard_deviation_scaling',
        cohort_refiltered_on_held=False, boundary_z_used=False,
        shared_scoring_math_source=str(PurePosixPath(scoring.__file__)))
    return result


def read_inputs(view, np):
    source, graph_path, _ = paths_for(view)
    boundary = json.loads(Path(source / 'manifest.json').read_text())
    graph = json.loads(Path(graph_path / 'complete.json').read_text())
    validate_publications(view, boundary, graph)
    inputs = {name: np.load(Path(source / name), mmap_mode='r', allow_pickle=False) for name in HELD_NAMES}
    fitted = {name: np.load(Path(graph_path / name), mmap_mode='r', allow_pickle=False) for name in FITTED_NAMES}
    for arrays, declarations in ((inputs, boundary['artifacts']), (fitted, graph['artifacts'])):
        for name, value in arrays.items():
            if declarations.get(name) != dict(shape=list(value.shape), dtype=str(value.dtype)):
                raise RuntimeError('TAMU new held or accepted fitted asset shape/dtype differs')
    held, mask, ticks, ids = (inputs[name] for name in HELD_NAMES)
    fold = FOLDS[view]
    first, stop = (np.datetime64(fold[key], 'us').astype(np.int64) for key in ('held_start', 'held_stop'))
    if (held.dtype != np.float64 or held.shape != (HELD_ROWS, PHYSICAL_N)
            or mask.dtype != np.bool_ or mask.shape != held.shape
            or ticks.dtype != np.int64 or ticks.shape != (HELD_ROWS,)
            or ticks[0] != first or ticks[-1] != stop - 3600000000
            or not np.all(np.diff(ticks) == 3600000000)
            or ids.dtype != np.int64 or ids.shape != (PHYSICAL_N,) or not np.all(np.diff(ids) > 0)
            or not np.array_equal(ids, fitted['node_ids.npy'])
            or fitted['node_basis.npy'].shape != (PHYSICAL_N, PHYSICAL_N)
            or fitted['analysis_center_mw.npy'].shape != (PHYSICAL_N,)):
        raise RuntimeError('TAMU fixed1125 physical axis, complete basis or1464-hour held calendar differs')
    return inputs, fitted, (int(ticks[0]), int(ticks[-1]))


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--view', choices=tuple(FOLDS), required=True)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    source, graph, output = paths_for(args.view)
    fold = FOLDS[args.view]
    if not args.write:
        print(json.dumps(dict(state='LOCAL_FIXED_TAMU_HELD_SCOPE_ONLY', view=args.view,
            source=str(source), graph=str(graph), output=str(output), fixed_K=fold['rank'],
            fitting_graph_task=fold['graph_task'], held_rows=HELD_ROWS, scientific_execution=False)))
        return
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple(f'node{i:03d}' for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith('t') and task[1:].isdigit()) or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(name) != '1' for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('actual Scheduleurm CPU-node/original runtime/one-CPU BLAS context required')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError('TAMU fixed projection requires one affinity CPU and4GiB available')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_epa_fixed_basis_held_operational_20261017 as scoring
    if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3') or Path(scoring.__file__).resolve() != Path(SCORING_SOURCE).resolve():
        raise RuntimeError('original shared Python/NumPy or existing pure projection source differs')
    Path(output).mkdir()
    inputs, fitted, times = read_inputs(args.view, np)
    result = score_inputs(inputs[HELD_NAMES[0]], fitted['node_basis.npy'], fitted['analysis_center_mw.npy'],
        inputs['held_training_observed.npy'], scoring, rank=fold['rank'])
    result.update(state='FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY',
        scale_id='tamu_load_N1125', view=args.view, original_fitting_graph_task=fold['graph_task'],
        original_graph_complete=str(graph / 'complete.json'), source_boundary_manifest=str(source / 'manifest.json'),
        fitting_rows=fold['fitting_rows'], held_first_timestamp_us=times[0], held_last_timestamp_us=times[1],
        sampling_minutes=60, held_role='training_internal_roll_forward_only',
        inputs=dict(held_centered_mw=str(source / HELD_NAMES[0]), original_observation_mask=str(source / HELD_NAMES[1]),
            held_timestamps=str(source / HELD_NAMES[2]), source_node_ids=str(source / 'node_ids.npy'),
            fitted_node_ids=str(graph / 'node_ids.npy'), basis=str(graph / 'node_basis.npy'),
            fitted_analysis_center_mw=str(graph / 'analysis_center_mw.npy'),
            boundary_fitting_center_already_applied=str(source / 'train_center_mw.npy')),
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity,
            mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES),
        old_graph_scientific_acceptance_repeated=False, validation_or_future_read=False,
        new_controls_or_CI_added=False, scientific_acceptance=False)
    with Path(output / 'complete.json').open('x') as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)


if __name__ == '__main__':
    run()
