"""New three-fold matched controls; old eight-fold publications stay retired."""
import argparse
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

SCHEMA = 'stage1b_pems_tamu_matched_controls_20261020_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
SNAPSHOT = ROOT / 'code_snapshots' / SCHEMA
OLD_CORE = ROOT / 'code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py'
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
MEMORY_BYTES, ROOT_SEED = 4 * 1024**3, 20261020
REPLICATES = tuple(range(99))
CASES = {
    'pems_l0': dict(family='pems_l0', family_index=3, fold_index=0,
        view='train1w_hold1w', scale_id='pems_d4_us101_L0', nodes=320, rank=33, rows=2016,
        fit_rows=2016, graph_task='t8514', primary_task='t9762', source_unit='vehicles_per_5_minute_reporting_interval',
        model_unit='log1p_of_vehicles_per_5_minute_reporting_interval', step_minutes=5,
        held_start='2026-04-20T00:00', held_stop='2026-04-27T00:00',
        boundary='stage1b_pems_d4_us101_training_boundary_20261018_r1',
        graph_prefix='stage1b_pems_l0_training_graph_20261018_r1__',
        primary='stage1b_pems_l0_fixed_basis_held_20261018_r1',
        axis='detector_ids.npy', physical='W_road.npz', center='analysis_center_log1p.npy',
        held='held_training_target_flow.npy', algorithm='direct_projected_gaussian_thin_qr'),
    'tamu_janfeb': dict(family='tamu_load', family_index=4, fold_index=0,
        view='train_janfeb_hold_marapr', scale_id='tamu_load_N1125', nodes=1125, rank=956, rows=1464,
        fit_rows=1440, graph_task='t10576', primary_task=None, source_unit='MW', model_unit='MW', step_minutes=60,
        held_start='2016-03-01T00:00', held_stop='2016-05-01T00:00',
        boundary='stage1b_tamu_load_calendar_boundary_20261018_r1',
        graph_prefix='stage1b_tamu_load_training_graph_20261018_r1__',
        primary='stage1b_tamu_load_fixed_basis_held_20261020_r1__train_janfeb_hold_marapr',
        axis='node_ids.npy', physical='W_dist.npz', center='analysis_center_mw.npy',
        held='held_training_model_input_centered_mw.npy', algorithm='projected_gaussian_Haar_tail'),
    'tamu_janapr': dict(family='tamu_load', family_index=4, fold_index=1,
        view='train_janapr_hold_mayjun', scale_id='tamu_load_N1125', nodes=1125, rank=954, rows=1464,
        fit_rows=2904, graph_task='t10577', primary_task=None, source_unit='MW', model_unit='MW', step_minutes=60,
        held_start='2016-05-01T00:00', held_stop='2016-07-01T00:00',
        boundary='stage1b_tamu_load_calendar_boundary_20261018_r1',
        graph_prefix='stage1b_tamu_load_training_graph_20261018_r1__',
        primary='stage1b_tamu_load_fixed_basis_held_20261020_r1__train_janapr_hold_mayjun',
        axis='node_ids.npy', physical='W_dist.npz', center='analysis_center_mw.npy',
        held='held_training_model_input_centered_mw.npy', algorithm='projected_gaussian_Haar_tail'),
}


def paths_for(case):
    item = CASES[case]
    return (ROOT / 'data' / item['boundary'] / item['view'],
        ROOT / 'data' / (item['graph_prefix'] + item['view']),
        ROOT / 'data' / item['primary'] / 'complete.json',
        ROOT / 'data' / (SCHEMA + '__' + case))


def selected_primary_task(case, task):
    if re.fullmatch(r't\d+', task or '') is None:
        raise ValueError('a sole real primary task receipt tN is required')
    fixed = CASES[case]['primary_task']
    if fixed is not None and task != fixed:
        raise ValueError('PeMS primary remains the accepted t9762')
    return task


def pems_held_log1p(target, mask, impute, np):
    if (target.dtype != np.float64 or target.ndim != 2 or mask.dtype != np.bool_
            or mask.shape != target.shape or impute.dtype != np.float64 or impute.shape != (target.shape[1],)
            or not np.isfinite(impute).all() or not np.isfinite(target[mask]).all() or np.any(target[mask] < 0)):
        raise ValueError('PeMS original median/log1p input axes differ')
    filled = np.broadcast_to(impute, target.shape).copy()
    filled[mask] = np.log1p(target[mask])
    return filled


def random_matrix(zeros, rank, family_index, fold_index, replicate, algorithm, np, controls):
    """Generate the newly frozen direct basis or Haar tail, never an old draw."""
    n, q = zeros.shape
    if not 0 <= q < rank < n or replicate not in REPLICATES:
        raise ValueError('nondegenerate new random-control coordinates differ')
    columns = rank - q if algorithm == 'direct_projected_gaussian_thin_qr' else n - rank
    if algorithm not in ('direct_projected_gaussian_thin_qr', 'projected_gaussian_Haar_tail'):
        raise ValueError('random algorithm is not one of the two frozen mappings')
    rng = np.random.default_rng(np.random.SeedSequence([ROOT_SEED, family_index, fold_index, replicate]))
    gaussian = rng.standard_normal((n, columns))
    projected = gaussian - zeros @ (zeros.T @ gaussian) if q else gaussian
    orthogonal, _ = np.linalg.qr(projected, mode='reduced')
    result = np.column_stack((zeros, orthogonal)) if algorithm == 'direct_projected_gaussian_thin_qr' else orthogonal
    if (not np.allclose(result.T @ result, np.eye(result.shape[1]),
            rtol=controls.ORTHOGONALITY_TOLERANCE, atol=controls.ORTHOGONALITY_TOLERANCE)
            or (algorithm == 'projected_gaussian_Haar_tail' and q
                and not np.allclose(zeros.T @ result, 0.0,
                    rtol=controls.ORTHOGONALITY_TOLERANCE, atol=controls.ORTHOGONALITY_TOLERANCE))):
        raise ValueError('new conditional random basis/tail fails the original Gram tolerance')
    return result


def random_controls(signal, zeros, *, rank, denominator, primary_fraction, item, np, controls):
    q = zeros.shape[1]
    if q == rank:
        fraction = controls.projection_fraction(signal, zeros, denominator)
        return dict(zero_block_dimension=q, degenerate_fixed_subspace=True, replicate_count=0,
            replicate_indices=[], replicates=[], fixed_subspace_fraction=fraction,
            delta_random=primary_fraction - fraction, descriptive_rank=None)
    records = []
    for replicate in REPLICATES:
        matrix = random_matrix(zeros, rank, item['family_index'], item['fold_index'], replicate,
            item['algorithm'], np, controls)
        if item['algorithm'] == 'projected_gaussian_Haar_tail':
            tail_coefficients = signal @ matrix
            tail_energy = float(np.einsum('ij,ij->', tail_coefficients, tail_coefficients))
            fraction = (denominator - tail_energy) / denominator
            if not np.isfinite(fraction) or not -controls.ENERGY_TOLERANCE <= fraction <= 1 + controls.ENERGY_TOLERANCE:
                raise ValueError('new Haar complement energy exceeds original numerical tolerance')
        else:
            fraction = controls.projection_fraction(signal, matrix, denominator)
        records.append(dict(replicate=replicate, fraction=fraction, delta=primary_fraction - fraction))
    fractions = np.asarray([record['fraction'] for record in records])
    lower, equal = int(np.count_nonzero(fractions < primary_fraction)), int(np.count_nonzero(fractions == primary_fraction))
    return dict(zero_block_dimension=q, degenerate_fixed_subspace=False, root_seed=ROOT_SEED,
        seed_sequence_fields=['root_seed', 'family_index', 'fold_index', 'replicate_index'],
        bit_generator='PCG64', family_index=item['family_index'], fold_index=item['fold_index'],
        algorithm=item['algorithm'], tail_dimension=signal.shape[1] - rank if item['family'] == 'tamu_load' else None,
        old_instances_reproduced_or_relabelled=False, replicate_count=99,
        replicate_indices=list(REPLICATES), replicates=records, mean_fraction=float(fractions.mean()),
        delta_random=primary_fraction - float(fractions.mean()),
        descriptive_quantiles={str(value): float(np.quantile(fractions, value, method='linear'))
            for value in (.05, .25, .5, .75, .95)},
        descriptive_rank=dict(comparison_items=100, main_ascending_rank_bounds=[lower + 1, lower + equal + 1],
            resolution=.01, formal_p_value=False, confidence_interval=False))


def score_controls(held, center, adjacency, main_values, main_basis, block_ends, *, item, primary, np, controls):
    """Only the two new controls are scored; primary numerator is never rebuilt."""
    signal = np.asarray(held) - np.asarray(center)[None, :]
    denominator = float(primary['held_operational_input_energy'])
    primary_fraction = float(primary['captured_fraction_at_fixed_K'])
    total = float(np.einsum('ij,ij->', signal, signal))
    if (not np.isfinite(signal).all() or not np.isfinite(denominator) or denominator <= 0
            or not np.isfinite(primary_fraction) or not 0 <= primary_fraction <= 1
            or not np.isclose(total, denominator, rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE)):
        raise ValueError('new controls differ from the accepted full held input denominator')
    zeros = controls.original_zero_block(main_values, main_basis, item['rank'], block_ends)
    physical = controls.physical_control(signal, adjacency, item['rank'], denominator, primary_fraction)
    physical['normalization'] = 'D^-1/2(D-W)D^-1/2_isolated_diagonal_zero'
    physical['physical_adjacency_filename'] = item['physical']
    return dict(physical_nodes=signal.shape[1], held_rows=signal.shape[0], fixed_K=item['rank'],
        accepted_main_fraction=primary_fraction, accepted_full_held_denominator=denominator,
        control_full_held_denominator=denominator, control_computed_full_held_energy=total,
        physical=physical,
        random=random_controls(signal, zeros, rank=item['rank'], denominator=denominator,
            primary_fraction=primary_fraction, item=item, np=np, controls=controls),
        main_method_rescored=False, main_basis_refit=False, main_K_reselected=False,
        held_mean_reestimated=False, mask_role='coverage_only_not_filled_values_as_truth',
        formal_p_value_or_confidence_interval=False, complete_stage1b_mechanism=False,
        detector_quantity_or_service_performance=False)


def _json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _array(directory, name, declaration, np):
    array = np.load(Path(directory / name), mmap_mode='r', allow_pickle=False)
    if declaration.get(name) != dict(shape=list(array.shape), dtype=str(array.dtype)):
        raise RuntimeError('new control input array axes differ: ' + name)
    return array


def read_inputs(case, primary_task, np, sp):
    item = CASES[case]
    source, graph_path, primary_path, _ = paths_for(case)
    graph, boundary, primary = _json(graph_path / 'complete.json'), _json(source / 'manifest.json'), _json(primary_path)
    if (graph.get('scheduler_task_id') != item['graph_task'] or graph.get('view') != item['view']
            or graph.get('scale_id') != item['scale_id'] or graph.get('source_view') != str(source)
            or graph.get('state') != 'TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY'
            or graph.get('source_unit') != item['source_unit'] or graph.get('validation_or_future_read') is not False
            or graph['summary'].get('physical_node_count') != item['nodes'] or graph['summary'].get('K_op') != item['rank']
            or graph['summary'].get('complete_spectrum') is not True or graph['summary'].get('resolved') is not True
            or primary.get('scheduler_task_id') != primary_task or primary.get('view') != item['view']
            or primary.get('original_fitting_graph_task') != item['graph_task']
            or primary.get('original_graph_complete') != str(graph_path / 'complete.json')
            or primary.get('physical_nodes') != item['nodes'] or primary.get('fixed_K') != item['rank']
            or primary.get('held_rows') != item['rows'] or primary.get('source_unit') != item['source_unit']
            or primary.get('model_input_unit') != item['model_unit'] or primary.get('validation_or_future_read') is not False
            or primary.get('basis_refit') is not False or primary.get('K_reselected') is not False
            or primary.get('held_mean_reestimated') is not False
            or primary.get('state') != 'FIXED_BASIS_HELD_OPERATIONAL_INPUT_DIAGNOSTIC_PUBLISHED_ONLY'):
        raise RuntimeError('new three-fold control original graph/primary identity or domain differs')
    if (boundary.get('scale_id') != item['scale_id'] or boundary.get('source_unit') != item['source_unit']
            or boundary['summary'].get('name') != item['view']):
        raise RuntimeError('new control own-view boundary differs')
    source_ids = _array(source, item['axis'], boundary['artifacts'], np)
    graph_ids = _array(graph_path, item['axis'], graph['artifacts'], np)
    held = _array(source, item['held'], boundary['artifacts'], np)
    mask = _array(source, 'held_training_observed.npy', boundary['artifacts'], np)
    ticks = _array(source, 'held_training_timestamps_us.npy', boundary['artifacts'], np)
    center = _array(graph_path, item['center'], graph['artifacts'], np)
    basis = _array(graph_path, 'node_basis.npy', graph['artifacts'], np)
    values = _array(graph_path, 'eigenvalues.npy', graph['artifacts'], np)
    first, stop = (np.datetime64(item[name], 'us').astype(np.int64) for name in ('held_start', 'held_stop'))
    step = item['step_minutes'] * 60000000
    if (source_ids.dtype != np.int64 or source_ids.shape != (item['nodes'],)
            or not np.array_equal(source_ids, graph_ids) or np.any(np.diff(source_ids) <= 0)
            or held.dtype != np.float64 or held.shape != (item['rows'], item['nodes'])
            or mask.dtype != np.bool_ or mask.shape != held.shape
            or ticks.dtype != np.int64 or ticks.shape != (item['rows'],)
            or ticks[0] != first or ticks[-1] != stop - step or not np.all(np.diff(ticks) == step)
            or center.dtype != np.float64 or center.shape != (item['nodes'],)
            or not np.isfinite(center).all() or basis.shape != (item['nodes'], item['nodes'])):
        raise RuntimeError('new control original physical axis, held calendar or fitted center differs')
    if case == 'pems_l0':
        impute = _array(graph_path, 'fitting_impute_log1p.npy', graph['artifacts'], np)
        if (primary.get('boundary_z_used') is not False
                or primary.get('held_filling') != 'existing_fitting_observed_log1p_median'):
            raise RuntimeError('PeMS original median/log1p input definition differs')
        held = pems_held_log1p(held, mask, impute, np)
    elif (primary.get('boundary_training_center_subtracted_again') is not False
            or primary.get('normalization') != 'none_no_log1p_no_standard_deviation_scaling'):
        raise RuntimeError('TAMU control would alter the original centered-MW input domain')
    declaration = graph['artifacts'].get(item['physical'], {})
    physical = sp.load_npz(Path(graph_path / item['physical']))
    if (declaration.get('format') != 'scipy_csr_npz' or list(physical.shape) != declaration.get('shape')
            or str(physical.dtype) != declaration.get('dtype') or physical.nnz != declaration.get('nnz')
            or physical.shape != (item['nodes'], item['nodes'])):
        raise RuntimeError('new physical control adjacency differs from its original own-view declaration')
    return held, center, physical.toarray(), values, basis, graph, primary


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', choices=tuple(CASES), required=True)
    parser.add_argument('--primary-task')
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    item = CASES[args.case]
    source, graph_path, primary_path, output = paths_for(args.case)
    if not args.write:
        print(json.dumps(dict(state='FROZEN_NEW_THREE_FOLD_CONTROLS_NOT_EXECUTED', case=args.case,
            source=str(source), graph=str(graph_path), primary=str(primary_path), output=str(output),
            primary_task=args.primary_task, original_graph_task=item['graph_task'], root_seed=ROOT_SEED,
            family_index=item['family_index'], fold_index=item['fold_index'], random_algorithm=item['algorithm'],
            resources=dict(cpu=1, memory_mib=4096), validation_or_future_read=False)))
        return 0
    primary_task = selected_primary_task(args.case, args.primary_task)
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in tuple(f'node{i:03d}' for i in range(1, 7)) or (os.getuid(), os.getgid()) != (1004, 1008)
            or re.fullmatch(r't\d+', task) is None or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN')
            or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(name) != '1' for name in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))):
        raise RuntimeError('actual Scheduleurm CPU-node/original runtime/BLAS1 context required')
    available = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines()
                     if line.startswith('MemAvailable:'))
    affinity = len(os.sched_getaffinity(0))
    if available < MEMORY_BYTES // 1024 or affinity < 1:
        raise RuntimeError('three-fold controls require one affinity CPU and4GiB available')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    import stage1b_fixed_basis_paired_controls_20261018 as controls
    if ((sys.version.split()[0], np.__version__, scipy.__version__) != ('3.10.14', '2.1.3', '1.13.1')
            or Path(controls.__file__).resolve() != Path(OLD_CORE).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (SCHEMA + '.py')).resolve()):
        raise RuntimeError('original installed control core/runtime or sole new snapshot differs')
    Path(output).mkdir()
    held, center, physical, values, basis, graph, primary = read_inputs(args.case, primary_task, np, sp)
    result = score_controls(held, center, physical, values, basis,
        graph['summary']['certified_eigenspace_block_ends'], item=item, primary=primary, np=np, controls=controls)
    result.update(schema=SCHEMA, state='PAIRED_TRAINING_INTERNAL_CONTROLS_PUBLISHED_ONLY', case=args.case,
        family=item['family'], view=item['view'], source_unit=item['source_unit'], model_input_unit=item['model_unit'],
        cohort_id='pems_l0_tamu_load_three_folds_20261020_r1', old_eight_fold_panel_appended=False,
        original_graph_task=item['graph_task'], original_primary_task=primary_task,
        original_graph_complete=str(graph_path / 'complete.json'), original_primary_complete=str(primary_path),
        source_boundary_manifest=str(source / 'manifest.json'), original_main_summary_referenced_not_modified=True,
        inputs=dict(held=str(source / item['held']), mask=str(source / 'held_training_observed.npy'),
            node_ids=str(source / item['axis']), fitted_center=str(graph_path / item['center']),
            physical=str(graph_path / item['physical']), main_values=str(graph_path / 'eigenvalues.npy'),
            main_basis=str(graph_path / 'node_basis.npy')),
        original_zero_rule='exact_zero_prefix_already_saved_by_original_PSD_rule_and_complete_block_ends',
        numerical_tolerances=dict(symmetry=controls.SYMMETRY_TOLERANCE, original_PSD=controls.PSD_TOLERANCE,
            complete_block_relative=controls.EIGENSPACE_TOLERANCE, Gram=controls.ORTHOGONALITY_TOLERANCE,
            relative_residual=controls.RESIDUAL_LIMIT, energy=controls.ENERGY_TOLERANCE),
        scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__),
        start_resources=dict(allocated_cpu_count=1, affinity_cpu_count=affinity,
            mem_available_kib=available, virtual_limit_bytes=MEMORY_BYTES),
        original_control_core=str(OLD_CORE), new_control_source=str(SNAPSHOT / (SCHEMA + '.py')),
        validation_or_future_read=False, scientific_acceptance=False)
    with Path(output / 'complete.json').open('x', encoding='utf-8') as stream:
        json.dump(result, stream, sort_keys=True, allow_nan=False)
        stream.write('\n')
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(run())
