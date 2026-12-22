"""The three training-inner-selected layer families on their fixed outer windows."""
from __future__ import annotations
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys

NAME = 'stage1b_three_selected_layer_fixed_outer_20261107_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = PurePosixPath('/home/zhengliang01/scheduleurm_work/conda_envs/scomp-py310/bin/python')
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
NODES = tuple('node%03d' % i for i in range(1, 7))
MEMORY_BYTES = 4 * 1024**3
SELECTION_NAME = 'stage1b_three_case_train_inner_layer_selection_20261106_r1'
SELECTION_TASK = 't30638'
SELECTED = {'eea_l0': 'W_layer5', 'webtris_l0': 'W_corr', 'tamu_load_l0': 'W_mi'}
SELECTION = ROOT / 'data' / SELECTION_NAME / 'three_cases/complete.json'
TRANSFER_NAME = 'stage1b_three_saved_cohort_fixed_validation_transfer_20261104_r1'
TRANSFER = ROOT / 'code_snapshots' / TRANSFER_NAME / (TRANSFER_NAME + '.py')
BASE_NAME = 'stage1b_three_fixed_validation_matched_controls_20261105_r1'
BASE = ROOT / 'code_snapshots' / BASE_NAME / (BASE_NAME + '.py')
CONTROL = ROOT / 'code_snapshots/stage1b_fixed_basis_paired_controls_20261018_r1/stage1b_fixed_basis_paired_controls_20261018.py'
SINGLE = ROOT / 'code_snapshots/stage1b_all_single_layer_samek_20261020_r2/stage1b_all_single_layer_samek_20261020_r2.py'
NODE_MATH = ROOT / 'code_snapshots/stage1b_epa_air_graph_20261017_r1/scripts/revision/stage2_actionable_node_bandwidth.py'
CASES = {
 'eea_l0': dict(N=146, K=103, rows=8760, axis_dtype='<U7', graph_task='t7273', primary_task='t28709', input_task='t28704',
  input_name='stage1b_eea_l0_fixed_validation_inputs_20261104_r1', input_suffix='', graph_name='stage1b_eea_air_graph_20261017_r1',
  graph_schema='stage1b_eea_air_training_graph_20261017_r1', boundary='stage1b_eea_germany_calendar_boundary_20261017_r1',
  model='validation_model_input_z.npy', center='analysis_center_z.npy', source_unit='ug/m3',
  numerator=842198.3917898218, denominator=898360.3593763725, fraction=0.9374839205666449),
 'webtris_l0': dict(N=743, K=123, rows=2016, axis_dtype='<U5', graph_task='t8397', primary_task='t28710', input_task='t28705',
  input_name='stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1', input_suffix='webtris_l0', graph_name='stage1b_webtris_traffic_graph_20261018_r1',
  graph_schema='stage1b_webtris_traffic_training_graph_20261018_r1', boundary='stage1b_webtris_m25_training_boundary_20261017_r1',
  model='validation_model_input_centered_log1p.npy', center='analysis_center_model_input.npy', source_unit='vehicles_per_15_minute_reporting_interval',
  numerator=1846491.9009079323, denominator=1981943.4441374398, fraction=0.9316572106887453),
 'tamu_load_l0': dict(N=1125, K=951, rows=2208, axis_dtype='int64', graph_task='t10578', primary_task='t28711', input_task='t28706',
  input_name='stage1b_webtris_tamu_fixed_validation_inputs_20261104_r1', input_suffix='tamu_load_l0', graph_name='stage1b_tamu_load_training_graph_20261018_r1',
  graph_schema='stage1b_tamu_load_training_graph_20261018_r1', boundary='stage1b_tamu_load_calendar_boundary_20261018_r1',
  model='validation_model_input_centered_mw.npy', center='analysis_center_mw.npy', source_unit='MW',
  numerator=877716657.6432528, denominator=921822602.6590402, fraction=0.9521535435467066)}


def adjacency_files(case):
    if case not in CASES: raise ValueError('three actual selected-layer cases only')
    return [f'W_layer5__{year:04d}-{month:02d}.npz' for year in range(2018, 2022) for month in range(1, 13)] if case == 'eea_l0' else [SELECTED[case] + '.npz']


def specification(case):
    item = CASES[case]
    return dict(case=case, **item, selected_layer=SELECTED[case], view='full_training', selection_task=SELECTION_TASK,
        input=(ROOT / 'data' / item['input_name'] / item['input_suffix']).as_posix(),
        graph=(ROOT / 'data' / (item['graph_name'] + '__full_training')).as_posix(),
        boundary_path=(ROOT / 'data' / item['boundary'] / 'full_training').as_posix(),
        primary=(ROOT / 'data' / TRANSFER_NAME / case / 'complete.json').as_posix(),
        selected_adjacency_files=adjacency_files(case), output=(OUTPUT / case).as_posix())


def binding_definition():
    return dict(schema=NAME, cases={case: specification(case) for case in CASES},
        actual_selection=dict(task_id=SELECTION_TASK, selected_layers=SELECTED, original=SELECTION.as_posix()),
        reused_math=dict(primary_identity=BASE.as_posix() + '::validate_primary', validation_identity=TRANSFER.as_posix(),
            selected_layer=CONTROL.as_posix() + '::physical_control', generic_result=SINGLE.as_posix() + '::single_layer_record',
            eea_temporal_only=SINGLE.as_posix() + '::stable_adjacency', original_node_math=NODE_MATH.as_posix()),
        comparison='One training-inner-selected family on each own original outer window at unchanged full-training K and full denominator',
        execution=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=7200,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        main_graph_basis_K_ranking_or_primary_score_refit=False, all_five_layers_or_random_controls_repeated=False,
        outer_validation_used_to_choose_layer=False, raw_archive_future_or_decoder_service_result=False)


def source_inputs(case):
    item = specification(case); own, graph = PurePosixPath(item['input']), PurePosixPath(item['graph']); n, rows = item['N'], item['rows']
    result = dict(selection_complete=dict(path=SELECTION.as_posix(), max_bytes=32768),
        input_complete=dict(path=(own / 'complete.json').as_posix(), max_bytes=32768),
        primary_complete=dict(path=item['primary'], max_bytes=32768), graph_complete=dict(path=(graph / 'complete.json').as_posix(), max_bytes=65536),
        validation_model=dict(path=(own / item['model']).as_posix(), max_bytes=rows * n * 8 + 512),
        timestamps=dict(path=(own / 'validation_timestamps_us.npy').as_posix(), max_bytes=rows * 8 + 512),
        validation_ids=dict(path=(own / 'node_ids.npy').as_posix(), max_bytes=n * 28 + 512),
        graph_ids=dict(path=(graph / 'node_ids.npy').as_posix(), max_bytes=n * 28 + 512),
        analysis_center=dict(path=(graph / item['center']).as_posix(), max_bytes=n * 8 + 512))
    for role, path in (('transfer_math', TRANSFER), ('primary_binding_math', BASE), ('selected_control_math', CONTROL),
                       ('single_layer_math', SINGLE), ('node_math', NODE_MATH)):
        result[role] = dict(path=path.as_posix(), max_bytes=524288 if role == 'node_math' else 65536)
    for index, filename in enumerate(adjacency_files(case)):
        result['selected_adjacency_%02d' % index] = dict(path=(graph / filename).as_posix(), max_bytes=n * n * 20 + 65536)
    return result


def load_math(case=None):
    if case is not None: specification(case)
    modules = []
    for name, path in (('_selected_transfer', TRANSFER), ('_selected_primary', BASE), ('_selected_control', CONTROL),
                       ('_selected_single', SINGLE), ('_selected_node', NODE_MATH)):
        spec = importlib.util.spec_from_file_location(name, Path(path)); module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module; spec.loader.exec_module(module); modules.append(module)
    return modules


def validate_selection(value):
    rows = value.get('results', [])
    if ((value.get('schema'), value.get('state'), value.get('scheduler_task_id'), value.get('case')) !=
            (SELECTION_NAME, 'THREE_TRAIN_INNER_LAYER_FAMILY_SELECTIONS_PUBLISHED_ONLY', SELECTION_TASK, 'three_cases')
            or len(rows) != 3 or {row.get('case'): row.get('selected_layer') for row in rows} != SELECTED
            or any(row.get('state') != 'TRAIN_INNER_LAYER_FAMILY_SELECTED_ONLY' or row.get('outer_validation_used') is not False
                   or (row.get('outer_full_training_N'), row.get('outer_full_training_K')) != (CASES[row['case']]['N'], CASES[row['case']]['K']) for row in rows)
            or value.get('accepted_scalar_coordinates') != 35 or value.get('outer_validation_or_future_read') is not False
            or value.get('main_K_or_ranking_changed') is not False or value.get('arrays_read') is not False):
        raise RuntimeError('actual accepted train-inner selection task/families differ')


def validate_graph(case, graph):
    item = specification(case); summary = graph.get('summary', {})
    if ((graph.get('schema'), graph.get('state'), graph.get('scheduler_task_id'), graph.get('view')) !=
            (item['graph_schema'], 'TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY', item['graph_task'], 'full_training')
            or graph.get('source_view') != item['boundary_path'] or graph.get('source_unit') != item['source_unit']
            or (summary.get('physical_node_count'), summary.get('K_op'), summary.get('complete_spectrum'), summary.get('resolved')) != (item['N'], item['K'], True, True)
            or graph.get('held_block_read') is not False or graph.get('validation_or_future_read') is not False):
        raise RuntimeError('own full-training graph publication/axis/K/schema differs')


def selected_adjacency(case, saved, *, single, node_math, sp):
    if len(saved) != len(adjacency_files(case)): raise RuntimeError('selected saved layer coordinate count differs')
    return single.stable_adjacency(saved, node_math=node_math, sp=sp) if case == 'eea_l0' else saved[0]


def read_inputs(case, *, modules, np, sp):
    transfer, base, _controls, single, node_math = modules
    item, inputs = specification(case), source_inputs(case)
    read = lambda role: json.loads(Path(inputs[role]['path']).read_text(encoding='utf-8'))
    validate_selection(read('selection_complete'))
    record, graph, primary = read('input_complete'), read('graph_complete'), read('primary_complete')
    transfer.validate_input_record(case, record); energy = base.validate_primary(case, primary, transfer); validate_graph(case, graph)
    arrays = {role: np.load(inputs[role]['path'], mmap_mode='r', allow_pickle=False) for role in
        ('validation_model', 'timestamps', 'validation_ids', 'graph_ids', 'analysis_center')}
    transfer.validate_time_axis(case, arrays['timestamps'], np=np)
    n, rows = item['N'], item['rows']
    for role, filename in (('graph_ids', 'node_ids.npy'), ('analysis_center', item['center'])):
        value = arrays[role]; dtype = item['axis_dtype'] if role == 'graph_ids' else 'float64'
        if graph.get('artifacts', {}).get(filename) != dict(shape=[n], dtype=dtype) or value.shape != (n,) or str(value.dtype) != dtype:
            raise RuntimeError('own saved physical axis/analysis center declaration differs')
    if (arrays['validation_model'].dtype != np.float64 or arrays['validation_model'].shape != (rows, n)
            or arrays['validation_ids'].dtype != arrays['graph_ids'].dtype or not np.array_equal(arrays['validation_ids'], arrays['graph_ids'])
            or not np.isfinite(arrays['analysis_center']).all()): raise RuntimeError('own fixed outer input/physical axes differ')
    if case == 'eea_l0' and sorted(name for name in graph['artifacts'] if name.startswith('W_layer5__') and name.endswith('.npz')) != adjacency_files(case):
        raise RuntimeError('original full-training temporal slice calendar differs')
    saved = []
    for index, filename in enumerate(adjacency_files(case)):
        value = sp.load_npz(inputs['selected_adjacency_%02d' % index]['path']); declared = graph.get('artifacts', {}).get(filename, {})
        if (declared.get('format') != 'scipy_csr_npz' or declared.get('shape') != [n, n] or declared.get('dtype') != 'float64'
                or not sp.isspmatrix_csr(value) or value.shape != (n, n) or value.dtype != np.float64 or declared.get('nnz') != value.nnz):
            raise RuntimeError('selected original saved adjacency declaration differs: ' + filename)
        saved.append(value)
    return arrays, energy, selected_adjacency(case, saved, single=single, node_math=node_math, sp=sp)


def score_selected(arrays, energy, adjacency, *, controls, single, np):
    signal = np.asarray(arrays['validation_model']) - arrays['analysis_center'][None, :]
    total = float(np.einsum('ij,ij->', signal, signal)); denominator = energy['held_operational_input_energy']; main = energy['captured_fraction_at_fixed_K']
    if (not np.isfinite(signal).all() or not math.isfinite(total) or total <= 0
            or not np.isclose(total, denominator, rtol=controls.ENERGY_TOLERANCE, atol=controls.ENERGY_TOLERANCE)):
        raise RuntimeError('selected-layer comparison must use the original complete outer denominator')
    value = controls.physical_control(signal, adjacency.toarray(), energy['fixed_K'], denominator, main)
    return dict(physical_nodes=signal.shape[1], held_rows=signal.shape[0], fixed_K=energy['fixed_K'],
        accepted_main_numerator=energy['captured_operational_input_energy'], accepted_main_fraction=main,
        accepted_full_held_denominator=denominator, computed_full_held_energy=total,
        selected_layer_result=single.single_layer_record(value), new_selected_layer_eigensolves=1)


def publish(case, *, modules, np, sp, task, node, resources):
    item = specification(case); arrays, energy, adjacency = read_inputs(case, modules=modules, np=np, sp=sp)
    result = score_selected(arrays, energy, adjacency, controls=modules[2], single=modules[3], np=np)
    result.update(schema=NAME, state='TRAIN_INNER_SELECTED_LAYER_FIXED_OUTER_COMPARISON_ONLY', case=case, target=item,
        scheduler_task_id=task, node=node, uid=1004, gid=1008, runtime=dict(python=sys.version.split()[0], numpy=np.__version__), start_resources=resources,
        selection_task=SELECTION_TASK, selected_layer=SELECTED[case], selection_was_training_inner_only=True,
        selected_adjacency_files=adjacency_files(case), full_training_layer_refitted=False, main_basis_refit=False,
        main_K_reselected=False, ranking_recomputed=False, main_method_rescored=False, held_mean_reestimated=False,
        all_five_layers_or_random_controls_repeated=False, outer_validation_used_to_select_or_reselect_layer=False,
        operational_filled_signal_is_raw_truth=False, mask_role='coverage_only_not_filled_values_as_truth',
        raw_archives_or_future_read=False, decoder_service_or_sensor_count_result=False,
        independent_network_replicates_or_formal_p_values=False, scientific_acceptance=False)
    body = json.dumps(result, sort_keys=True, allow_nan=False).encode() + b'\n'
    if len(body) > 32768: raise RuntimeError('selected-layer outer summary exceeds32KiB')
    output = Path(item['output']); output.mkdir(parents=True, exist_ok=False)
    with (output / 'complete.json').open('xb') as stream: stream.write(body)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--case', choices=tuple(CASES), required=True); parser.add_argument('--write', action='store_true'); args = parser.parse_args(argv)
    if not args.write: print(json.dumps(dict(state='PREPARED_NOT_EXECUTED', target=specification(args.case)))); return 0
    if json.loads(Path(SNAPSHOT / (NAME + '.json')).read_text(encoding='utf-8')) != binding_definition(): raise RuntimeError('new selected-layer binding differs')
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    if (node not in NODES or (os.getuid(), os.getgid()) != (1004, 1008) or re.fullmatch(r't\d+', task) is None
            or not os.environ.get('SCHEDULEURM_LAUNCH_TOKEN') or Path.cwd().resolve() != Path(ROOT).resolve()
            or Path(__file__).resolve() != Path(SNAPSHOT / (NAME + '.py')).resolve() or Path(sys.executable).resolve() != Path(PYTHON).resolve()
            or any(os.environ.get(key) != '1' for key in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'))): raise RuntimeError('fixed Scheduleurm selected-layer compute context required')
    memory = next(int(line.split()[1]) for line in Path('/proc/meminfo').read_text().splitlines() if line.startswith('MemAvailable:')); affinity = len(os.sched_getaffinity(0))
    if memory < MEMORY_BYTES // 1024 or affinity < 1: raise RuntimeError('selected-layer comparison needs1CPU and4GiB actual memory')
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, MEMORY_BYTES))
    import numpy as np
    import scipy
    import scipy.sparse as sp
    if (sys.version.split()[0], np.__version__, scipy.__version__) != ('3.10.14', '2.1.3', '1.13.1'): raise RuntimeError('original selected-layer numerical runtime differs')
    result = publish(args.case, modules=load_math(args.case), np=np, sp=sp, task=task, node=node,
        resources=dict(mem_available_kib=memory, affinity_cpu_count=affinity, virtual_limit_bytes=MEMORY_BYTES))
    print(json.dumps(result, sort_keys=True, allow_nan=False), flush=True); return 0


if __name__ == '__main__': raise SystemExit(main())
