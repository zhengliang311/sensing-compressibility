"""PeMS L0 Apr20-26 filled-log1p energy at the accepted early-week K33 basis."""
import argparse
import json
import os
from pathlib import Path
import socket
import sys

ROOT = Path('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
VIEW = 'train1w_hold1w'
BOUNDARY = ROOT / 'data/stage1b_pems_d4_us101_training_boundary_20261018_r1' / VIEW
GRAPH = ROOT / ('data/stage1b_pems_l0_training_graph_20261018_r1__' + VIEW)
OUTPUT = ROOT / 'data/stage1b_pems_l0_fixed_basis_held_20261018_r1'
PYTHON = Path('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SCORING_SOURCE = ROOT / 'code_snapshots/stage1b_epa_fixed_basis_held_operational_20261017_r1/stage1b_epa_fixed_basis_held_operational_20261017.py'
SCHEMA = 'stage1b_pems_l0_fixed_basis_held_20261018_r1'
ENERGY_SIGNAL = 'fitting_observed_median_filled_log1p_minus_fitting_analysis_mean_scale_ones'
UNIT = 'vehicles_per_5_minute_reporting_interval'
MODEL_UNIT = 'log1p_of_vehicles_per_5_minute_reporting_interval'
MEMORY_BYTES = 4 * 1024**3
NODES, HELD_ROWS, FIXED_K = 320, 2016, 33
HELD_INPUTS = ('held_training_target_flow.npy', 'held_training_observed.npy',
               'held_training_timestamps_us.npy', 'detector_ids.npy')
GRAPH_INPUTS = ('node_basis.npy', 'analysis_center_log1p.npy', 'fitting_impute_log1p.npy', 'detector_ids.npy')
PROTOCOL = dict(endpoint='filled_operational_log1p_input_energy_at_accepted_fixed_K',
    fitted_graph_task='t8514', fixed_K=33, physical_nodes=320,
    held_period=['2026-04-20T00:00', '2026-04-27T00:00'], held_stop_exclusive=True,
    fill='existing_fitting_observed_log1p_median', centering='existing_fitted_analysis_log1p_center_only',
    normalization='none_scale_ones', denominator='full_held_operational_log1p_input_energy',
    frozen_before_first_PeMS_L0_held_score=True, prior_other_family_diagnostics_already_observed=True,
    untouched_external_confirmation_claimed=False, controls_or_CI_added=False)


def fill_held_log1p(target, mask, fitting_impute, np):
    if (target.dtype != np.float64 or target.ndim != 2 or mask.dtype != np.bool_
            or mask.shape != target.shape or fitting_impute.dtype != np.float64
            or fitting_impute.shape != (target.shape[1],) or not np.isfinite(fitting_impute).all()
            or not np.isfinite(target[mask]).all() or np.any(target[mask] < 0)):
        raise ValueError('new PeMS held raw flow/mask/fitting log1p median axes differ')
    filled = np.broadcast_to(fitting_impute, target.shape).copy()
    filled[mask] = np.log1p(target[mask])
    return filled


def score_inputs(target, mask, fitting_impute, basis, fitted_center, scoring, np):
    held = fill_held_log1p(target, mask, fitting_impute, np)
    report = scoring.score_fixed_subspace(held, basis, fitted_center, mask, rank=FIXED_K)
    report.update(schema=SCHEMA, scale_id='pems_d4_us101_L0', source_unit=UNIT, model_input_unit=MODEL_UNIT,
        energy_signal=ENERGY_SIGNAL, centering='subtract_existing_fitted_analysis_center_log1p_only',
        held_filling='existing_fitting_observed_log1p_median', normalization='none_scale_ones',
        boundary_z_used=False, cohort_refiltered_on_held=False, protocol=PROTOCOL,
        shared_scoring_math_source=str(Path(scoring.__file__).resolve()))
    return report


def read_inputs(np):
    complete = json.loads((GRAPH / 'complete.json').read_text(encoding='utf-8'))
    manifest = json.loads((BOUNDARY / 'manifest.json').read_text(encoding='utf-8'))
    if (complete.get('schema') != 'stage1b_pems_l0_training_graph_20261018_r1'
            or complete.get('scheduler_task_id') != 't8514' or complete.get('view') != VIEW
            or complete.get('state') != 'TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY'
            or complete.get('scale_id') != 'pems_d4_us101_L0' or complete.get('source_unit') != UNIT
            or complete.get('source_view') != str(BOUNDARY)
            or complete.get('source_target_flow') != str(BOUNDARY / 'train_target_flow.npy')
            or complete['summary'].get('physical_node_count') != NODES or complete['summary'].get('K_op') != FIXED_K
            or complete['summary'].get('resolved') is not True or complete['summary'].get('energy_signal') != ENERGY_SIGNAL
            or complete.get('held_block_read') is not False or complete.get('validation_or_future_read') is not False
            or manifest.get('schema') != 'stage1b_pems_d4_us101_training_boundary_20261018_r1'
            or manifest.get('scale_id') != 'pems_d4_us101_L0' or manifest.get('source_unit') != UNIT
            or manifest['summary'].get('name') != VIEW or manifest['summary'].get('fitting_rows') != 2016
            or manifest['summary'].get('held_training_rows') != HELD_ROWS
            or manifest['summary'].get('retained_stations') != NODES):
        raise RuntimeError('accepted PeMS early fitting graph/boundary/rank/domain binding differs')
    inputs = {name: np.load(BOUNDARY / name, mmap_mode='r', allow_pickle=False) for name in HELD_INPUTS}
    fitted = {name: np.load(GRAPH / name, mmap_mode='r', allow_pickle=False) for name in GRAPH_INPUTS}
    for arrays, recorded in ((inputs, manifest['artifacts']), (fitted, complete['artifacts'])):
        for name, value in arrays.items():
            if list(value.shape) != recorded[name]['shape'] or str(value.dtype) != recorded[name]['dtype']:
                raise RuntimeError('PeMS new held input or fitted asset shape/dtype differs')
    target, mask, ticks = (inputs[name] for name in HELD_INPUTS[:3])
    start, stop = (np.datetime64(day, 'us').astype(np.int64) for day in ('2026-04-20', '2026-04-27'))
    if (target.shape != (HELD_ROWS, NODES) or mask.shape != target.shape or mask.dtype != np.bool_
            or ticks.shape != (HELD_ROWS,) or ticks.dtype != np.int64 or ticks[0] != start
            or ticks[-1] != stop - 300000000 or not np.all(np.diff(ticks) == 300000000)
            or fitted['node_basis.npy'].shape != (NODES, NODES)
            or not np.array_equal(inputs['detector_ids.npy'], fitted['detector_ids.npy'])):
        raise RuntimeError('PeMS held five-minute calendar or fixed320 physical axis differs')
    return inputs, fitted, (int(ticks[0]), int(ticks[-1]))


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--fixed-k', type=int, default=FIXED_K)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if args.fixed_k != FIXED_K:
        raise RuntimeError('only accepted fixed K33 is allowed')
    if not args.write:
        print(json.dumps(dict(state='PREPARED_NOT_EXECUTED', output=str(OUTPUT), protocol=PROTOCOL)))
        return
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple(f'node{i:03d}' for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or not (task.startswith('t') and task[1:].isdigit()) or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path(sys.executable).resolve() != PYTHON.resolve()):
        raise RuntimeError('actual Scheduleurm CPU-node/original-runtime context required')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import stage1b_epa_fixed_basis_held_operational_20261017 as scoring
    if (sys.version.split()[0], np.__version__) != ('3.10.14', '2.1.3') or Path(scoring.__file__).resolve() != SCORING_SOURCE.resolve():
        raise RuntimeError('existing Python/NumPy or explicit scoring source differs')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if affinity < 1 or available < MEMORY_BYTES // 1024:
        raise RuntimeError('PeMS fixed projection requires one affinity CPU and4GiB available memory')
    OUTPUT.mkdir()
    inputs, fitted, times = read_inputs(np)
    report = score_inputs(inputs[HELD_INPUTS[0]], inputs[HELD_INPUTS[1]], fitted['fitting_impute_log1p.npy'],
        fitted['node_basis.npy'], fitted['analysis_center_log1p.npy'], scoring, np)
    report.update(state='FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY', view=VIEW,
        original_fitting_graph_task='t8514', original_graph_complete=str(GRAPH / 'complete.json'),
        input_paths=dict(held_target_flow=str(BOUNDARY / HELD_INPUTS[0]), original_observation_mask=str(BOUNDARY / HELD_INPUTS[1]),
            held_timestamps=str(BOUNDARY / HELD_INPUTS[2]), source_detector_ids=str(BOUNDARY / 'detector_ids.npy'),
            fitted_detector_ids=str(GRAPH / 'detector_ids.npy'), basis=str(GRAPH / 'node_basis.npy'),
            fitted_log1p_impute=str(GRAPH / 'fitting_impute_log1p.npy'), fitted_analysis_center_log1p=str(GRAPH / 'analysis_center_log1p.npy')),
        sampling_minutes=5, held_first_timestamp_us=times[0], held_last_timestamp_us=times[1],
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__),
        start_resources=dict(mem_available_kib=available, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES),
        old_graph_scientific_acceptance_repeated=False, validation_or_future_read=False, scientific_acceptance=False)
    with (OUTPUT / 'complete.json').open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps(report, sort_keys=True, allow_nan=False), flush=True)


if __name__ == '__main__':
    run()
