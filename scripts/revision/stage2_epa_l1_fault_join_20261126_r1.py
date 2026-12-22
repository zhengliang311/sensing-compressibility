"""Verify seven new EPA L1 owner blocks and join the frozen nominal fault panel.

Only already-published daily sufficient statistics are read. The three accepted
blocks and the accepted pilot are reused, not revalidated or recomputed.
"""
from __future__ import annotations

import argparse
from collections import Counter
import importlib.util
import json
import math
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = 'stage2_epa_l1_fault_join_20261126_r1'
HELPER = NAME + '_stored'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent / 'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME
CASE = 'L1__full_training'
PANEL = ROOT / 'data/stage2_epa_persistent_fault_panel_20261125_r2' / CASE
PLAN, NORMAL = PANEL / 'owner_plan', ROOT / 'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases'
PILOT = ROOT / 'data/stage2_epa_persistent_fault_pilot_20261125_r1/L1__full_training/k0063'
BUDGETS = (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63)
METHODS, VIEWS = ('sample_lmmse', 'tikhonov'), ('all_network', 'fixed_sentinel')
PERCENTS, FAMILIES = (5, 10, 20, 30), ('random', 'leverage')
BLOCKS = ('base',) + tuple('random%02d_%02d' % (n, min(n + 10, 98)) for n in range(1, 99, 11))
TASKS = ('t38238', 't38239', 't38240', 't38305', 't38306', 't38307', 't38308', 't38309', 't38310', 't38354')
BLOCK_NODES = ('node003', 'node002', 'node001', 'node004', 'node002', 'node005', 'node006', 'node004', 'node002', 'node005')
OWNERS = (136, 746, 672, 652, 658, 630, 610, 586, 628, 554)
NEW_BLOCKS = BLOCKS[3:]
EXPECTED = dict(nominal=8800, unique=5888, aliases=2912, pilot=16, new=5872)
NODES = tuple('node%03d' % n for n in range(1, 7))
MEMORY_BYTES = 4294967296
STATE = 'L1_NOMINAL_FAULT_PANEL_DESCRIPTIVE_JOIN_PUBLISHED_NOT_INFERRED'
ARRAY_NAMES = ('model_sse', 'matched_reference_sse', 'valid_count', 'fault_minus_normal_sse', 'day_start_us')
DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)


def specification():
    output = OUTPUT / CASE
    return dict(case=CASE, output=output.as_posix(), complete=(output / 'complete.json').as_posix(),
        resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=900),
        expected_complete=dict(schema=NAME, state=STATE, case=CASE, owner_plan_task='t38233',
            nominal_fault_coordinates=8800, unique_owner_coordinates=5888, logical_alias_coordinates=2912,
            accepted_pilot_owners_reused=16, random_replicates=99, fault_summary_coordinates=352,
            normal_reference_coordinates=44, combined_condition_coordinates=396,
            future_read=False, formal_inference_or_selection=False, prediction_or_training_recomputed=False))


def definition():
    return dict(schema=NAME, specification=specification(), new_stored_verification_blocks=list(NEW_BLOCKS),
        accepted_blocks_reused=list(BLOCKS[:3]), accepted_pilot='t38209', normal_reference='t30919',
        original_budgets=list(BUDGETS), methods=list(METHODS), views=list(VIEWS), percentages=list(PERCENTS),
        random_rule='Restore all99 nominal replicates with1/99 weights before summing daily SSE; never average RMSE or unique owners.',
        leverage_rule='Training-leverage stress is a separate deterministic scenario at each nominal rate.',
        normal_rule='Reuse44 original L1 normal coordinates once; no new normal columns or prediction.',
        retained_verifier='Unchanged verify_stored function from verify_stage2_epa_l1_first_three_stored_once_20261125_r2.py; only7 new targets, original30s bound.',
        aggregation=dict(relative_tolerance=1e-12, absolute_tolerance=1e-8),
        resource_scope=dict(allowed_nodes=list(NODES), blas_threads=1, virtual_limit_bytes=MEMORY_BYTES, max_auto_retry=0, result_sync=False),
        evidence_required_locally=['accepted t38233 ownership plan', 'accepted t38209 pilot', 'accepted first3 stored checks', 'seven original exit0 and small-summary reviews'],
        summary_byte_limit=32768, joint_L1_L2_792_inference=False, future_read=False)


def modules(*, production=False):
    path = Path((SNAPSHOT / (HELPER + '.py')).as_posix()) if production else Path(__file__).with_name(HELPER + '.py')
    spec = importlib.util.spec_from_file_location(HELPER, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return dict(stored=module)


def source_bindings_expected():
    return dict(stored=(SNAPSHOT / (HELPER + '.py')).as_posix())


def input_layout():
    targets = []
    for block, task, node, count in zip(BLOCKS, TASKS, BLOCK_NODES, OWNERS):
        expected = dict(schema='stage2_epa_l1_fault_blocks_20261125_r1',
            state='L1_FAULT_BLOCK_DIRECT_OWNERS_PUBLISHED_PENDING_PANEL_JOIN', scheduler_task_id=task,
            node=node, case=CASE, block=block, owner_plan_task='t38233', computed_owner_coordinates=count,
            daily_columns=2 * count, nominal_fault_coordinates=176 if block == 'base' else 880 if block == 'random89_98' else 968,
            future_read=False, full_panel_assembled=False, formal_inference_or_selection=False)
        targets.append(dict(block=block, task_id=task, output=(PANEL / 'blocks' / block).as_posix(), expected=expected))
    return dict(plan=PLAN.as_posix(), normal=NORMAL.as_posix(), pilot=PILOT.as_posix(), targets=targets)


def source_inputs():
    spec = input_layout()
    sources = dict(owner_plan=dict(path=str(PLAN / 'owner_plan.json'), kind='json', max_bytes=16777216),
        owner_plan_complete=dict(path=str(PLAN / 'complete.json'), kind='json', max_bytes=32768))
    groups = [('normal', spec['normal'], ('complete.json', 'model_sse.npy', 'matched_reference_sse.npy', 'valid_count.npy', 'day_start_us.npy')),
              ('pilot', spec['pilot'], ('complete.json', 'columns.json') + tuple(n + '.npy' for n in ARRAY_NAMES))]
    for target in spec['targets']:
        names = ('complete.json', 'columns.json') + tuple(n + '.npy' for n in ARRAY_NAMES)
        if target['block'] in NEW_BLOCKS:
            names += ('block_manifest.json', 'owner_records.json')
        groups.append((target['block'], target['output'], names))
    for role, directory, names in groups:
        for name in names:
            if name.endswith('.npy'):
                width = 88 if role == 'normal' else 32 if role == 'pilot' else 2 * OWNERS[BLOCKS.index(role)]
                maximum = (365 if name == 'day_start_us.npy' else 365 * width) * 8 + 65536
            else:
                maximum = 32768 if name == 'complete.json' else 4194304 if name == 'columns.json' else 8388608
            sources[role + '_' + name.replace('.', '_')] = dict(path=str(PurePosixPath(directory) / name),
                kind='array' if name.endswith('.npy') else 'json', max_bytes=maximum)
    return sources


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read_json(path, limit=16777216):
    path = Path(path)
    require(0 < path.stat().st_size <= limit, 'published JSON size differs: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value, *, limit=None):
    body = (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()
    require(limit is None or len(body) <= limit, 'small join summary exceeds original32KiB bound')
    with Path(path).open('xb') as stream:
        stream.write(body)


def load_arrays(directory, complete, names):
    arrays = {}
    for name in names:
        value = np.load(Path(directory) / (name + '.npy'), mmap_mode='r', allow_pickle=False)
        decl = complete['artifacts'][name + '.npy']
        require(list(value.shape) == decl['shape'] and str(value.dtype) == decl['dtype'], 'join input declaration differs')
        arrays[name] = value
    return arrays


def normal_mapping(complete):
    rows = [r for r in complete['ledger_rows'] if r[0] == CASE and r[1] in METHODS and r[2] in BUDGETS and r[3] in VIEWS]
    keys = [(r[2], r[1], r[3]) for r in rows]
    require(len(rows) == 44 and len(set(keys)) == 44 and len({r[5] for r in rows}) == 44
        and all(r[4] == 'available' for r in rows), 'normal44 coordinate references differ')
    return dict(zip(keys, (r[5] for r in rows)))


def bind_nominal_owners(plan, sources):
    """Deterministic join identities, not another validation of accepted science."""
    ledger, owners = plan['ledger'], plan['owners']
    require(len(ledger) == EXPECTED['nominal'] and len(owners) == EXPECTED['unique'], 'full nominal/owner cardinality differs')
    require(len({r['coordinate_key'] for r in ledger}) == len(ledger), 'duplicate nominal coordinate')
    owner_counts = Counter(owner['owner_block'] for owner in owners.values())
    require(owner_counts['accepted_l1_pilot'] == EXPECTED['pilot']
        and sum(n for block, n in owner_counts.items() if block != 'accepted_l1_pilot') == EXPECTED['new'],
        'accepted pilot/new owner split differs')
    identities, owner_columns, nominal_keys, all_source_columns = set(), {}, set(), set()
    for key, owner in owners.items():
        ident = (owner['case'], owner['original_budget'], owner['method'], tuple(sorted(owner['failed_physical_ids'])))
        require(ident not in identities and owner['owner_key'] == key and owner['case'] == CASE, 'exact owner identity duplicated')
        identities.add(ident)
        source = sources[owner['owner_block']]
        require(owner['source_directory'] == source['directory'], 'owner source directory differs')
        if owner['owner_block'] == 'accepted_l1_pilot':
            indices = owner['daily_columns']
            require(owner['original_task'] == 't38209', 'original pilot task differs')
        else:
            indices = source['owner_columns'][key]
        require(len(indices) == 2 and indices[1] == indices[0] + 1, 'owner two-view layout differs')
        for j, col in enumerate(indices):
            row = source['columns'][col]
            require((row['column'], row['case'], row['original_budget'], row['method'], row['view']) ==
                (col, CASE, owner['original_budget'], owner['method'], VIEWS[j]), 'owner two-view join differs')
            source_key = (owner['owner_block'], col)
            require(source_key not in all_source_columns, 'one direct result column assigned twice')
            all_source_columns.add(source_key)
        owner_columns[key] = (owner['owner_block'], tuple(indices))
    expected = {(k, m, family, rep, p) for k in BUDGETS for m in METHODS for p in PERCENTS
        for family, reps in (('random', range(99)), ('leverage', (None,))) for rep in reps}
    for row in ledger:
        key = (row['original_budget'], row['method'], row['family'], row['replicate'], row['nominal_percent'])
        require(key not in nominal_keys and key in expected, 'nominal fault coordinate missing or duplicated')
        nominal_keys.add(key)
        owner = owners[row['owner_key']]
        require((row['case'], row['original_budget'], row['method']) == (owner['case'], owner['original_budget'], owner['method']), 'cross-budget or method alias')
        require(row['weight_numerator'] == 1 and row['weight_denominator'] == (99 if row['family'] == 'random' else 1), 'nominal random weight differs')
        count = (row['original_budget'] * row['nominal_percent'] + 99) // 100
        require(row['failed_count'] == len(owner['failed_physical_ids']) == count
            and row['realized_fraction'] == count / row['original_budget'], 'nominal failure count differs')
    require(nominal_keys == expected and len(ledger) - len(owners) == EXPECTED['aliases'], 'full nominal coverage or alias total differs')
    return owner_columns


def aggregate(plan, sources, normal, normal_columns):
    """Average nominal daily SSE over99 replicates, retaining duplicate weights."""
    owner_columns = bind_nominal_owners(plan, sources)
    columns, daily, detailed, compact, nominal_map = [], [], [], [], []
    for row in plan['ledger']:
        block, cols = owner_columns[row['owner_key']]
        nominal_map.append(dict(row, source_directory=sources[block]['directory'], source_daily_columns=list(cols)))
    for budget in BUDGETS:
        for mi, method in enumerate(METHODS):
            for fi, family in enumerate(FAMILIES):
                for percent in PERCENTS:
                    rows = [r for r in plan['ledger'] if (r['original_budget'], r['method'], r['family'], r['nominal_percent']) == (budget, method, family, percent)]
                    count = 99 if family == 'random' else 1
                    require(len(rows) == count, 'fault-condition replicate count differs')
                    pair = []
                    for j, view in enumerate(VIEWS):
                        normal_column = normal_columns[(budget, method, view)]
                        counts = np.asarray(normal['valid_count'][:, normal_column])
                        totals = {name: np.zeros(365, dtype=np.float64) for name in ('model_sse', 'matched_reference_sse')}
                        for row in rows:
                            block, indices = owner_columns[row['owner_key']]
                            values = sources[block]['arrays']
                            col = indices[j]
                            require(np.array_equal(values['valid_count'][:, col], counts), 'joined owner daily counts differ')
                            for name in totals:
                                totals[name] += values[name][:, col]
                        for name in totals:
                            totals[name] /= count
                        n = int(counts.sum())
                        require(n == (628980 if view == 'all_network' else 110248), 'original annual truth count changed')
                        normal_sse = np.asarray(normal['model_sse'][:, normal_column])
                        delta = totals['model_sse'] - normal_sse
                        values = dict(totals, valid_count=counts.copy(), fault_minus_normal_sse=delta)
                        require(all(np.isfinite(v).all() for v in values.values()), 'nonfinite joined statistics')
                        sums = {name: float(value.sum()) for name, value in totals.items()}
                        metrics = dict(valid_count=n, rmse_original=math.sqrt(sums['model_sse'] / n),
                            matched_gain_MSE=(sums['matched_reference_sse'] - sums['model_sse']) / n,
                            fault_minus_normal_MSE=float(delta.sum()) / n,
                            matched_reference_rmse=math.sqrt(sums['matched_reference_sse'] / n))
                        column = len(columns)
                        declaration = dict(column=column, original_budget=budget, method=method, family=family,
                            nominal_percent=percent, failed_count=rows[0]['failed_count'], realized_fraction=rows[0]['realized_fraction'],
                            nominal_replicates=count, view=view, normal_daily_column=normal_column)
                        columns.append(declaration); daily.append(values); detailed.append(dict(declaration, **metrics))
                        pair += [metrics['rmse_original'], metrics['matched_gain_MSE'], metrics['fault_minus_normal_MSE']]
                    compact.append([budget, mi, fi, percent, rows[0]['failed_count'], *pair])
    arrays = {name: np.column_stack([r[name] for r in daily]) for name in
        ('model_sse', 'matched_reference_sse', 'valid_count', 'fault_minus_normal_sse')}
    arrays['day_start_us'] = DAY.copy()
    return arrays, columns, detailed, compact, nominal_map


def run(*, task, node, math_modules, runtime, directory, layout=None):
    import resource
    started = time.monotonic(); spec = input_layout() if layout is None else layout
    new_targets = [t for t in spec['targets'] if t['block'] in NEW_BLOCKS]
    require(len(new_targets) == 7, 'only seven new stored targets are released')
    # The exact original pure function retains its30-second bound. Its historic
    # result-state label is not reused as the name or scope of this new check.
    checked = math_modules['stored'].verify_stored(dict(plan=spec['plan'], normal=spec['normal'], targets=new_targets))
    checked['state'] = 'PASS_SEVEN_NEW_L1_BLOCK_STORED_ARTIFACTS_ONLY'
    require([r['block'] for r in checked['blocks']] == list(NEW_BLOCKS), 'new stored verification scope differs')
    plan = read_json(Path(spec['plan']) / 'owner_plan.json')
    require(plan['future_read'] is False and plan['all_random_replicates_retained'] == 99, 'original plan scope differs')
    normal_complete = read_json(Path(spec['normal']) / 'complete.json', 32768)
    normal_columns = normal_mapping(normal_complete)
    normal = load_arrays(spec['normal'], normal_complete, ('model_sse', 'matched_reference_sse', 'valid_count', 'day_start_us'))
    require(np.array_equal(normal['day_start_us'], DAY), 'normal calendar differs')
    sources = {}
    for target in spec['targets']:
        directory_in = target['output']; complete = read_json(Path(directory_in) / 'complete.json', 32768)
        if target['block'] in NEW_BLOCKS:
            for row in complete['by_budget_method']:
                limits = {'maximum_normalized_backward_error': 1e-10, 'maximum_conservative_forward_error_bound': 1e-4} if row['method'] == 'sample_lmmse' else {'maximum_solve_backward_error': 1e-9}
                require(all(math.isfinite(row['numerical_maxima'][key]) and 0 <= row['numerical_maxima'][key] <= gate
                    for key, gate in limits.items()), 'new stored numerical quality differs')
        columns = read_json(Path(directory_in) / 'columns.json')
        lookup = {}
        for row in columns:
            lookup.setdefault(row['owner_key'], []).append(row['column'])
        sources[target['block']] = dict(directory=directory_in, columns=columns, owner_columns=lookup,
            arrays=load_arrays(directory_in, complete, ('model_sse', 'matched_reference_sse', 'valid_count')))
    pilot_complete = read_json(Path(spec['pilot']) / 'complete.json', 32768)
    require(pilot_complete['scheduler_task_id'] == 't38209' and pilot_complete['future_read'] is False, 'accepted pilot source differs')
    sources['accepted_l1_pilot'] = dict(directory=spec['pilot'],
        columns=read_json(Path(spec['pilot']) / 'columns.json', 32768),
        arrays=load_arrays(spec['pilot'], pilot_complete, ('model_sse', 'matched_reference_sse', 'valid_count')))
    arrays, columns, detailed, compact, nominal_map = aggregate(plan, sources, normal, normal_columns)
    artifacts = {}
    for name, array in arrays.items():
        with (directory / (name + '.npy')).open('xb') as stream:
            np.save(stream, array, allow_pickle=False)
        artifacts[name + '.npy'] = dict(shape=list(array.shape), dtype=str(array.dtype))
    normal_refs = [dict(original_budget=k, method=m, view=v, source_task='t30919',
        source_directory=spec['normal'], source_column=normal_columns[(k, m, v)]) for k in BUDGETS for m in METHODS for v in VIEWS]
    write_json(directory / 'nominal_owner_join.json', dict(nominal_coordinates=nominal_map, normal_references=normal_refs, future_read=False))
    write_json(directory / 'descriptive.json', detailed)
    write_json(directory / 'columns.json', columns)
    write_json(directory / 'new_seven_stored_verification.json', checked, limit=32768)
    report = dict(specification()['expected_complete'], scheduler_task_id=task, node=node, uid=1004, gid=1008,
        runtime=runtime, normal_references_reused_once=True, normal_arrays_republished=False,
        accepted_three_blocks_reused=list(BLOCKS[:3]), accepted_three_blocks_revalidated=False,
        newly_stored_verified_blocks=list(NEW_BLOCKS), newly_stored_verified_owners=checked['checked_direct_owners'],
        stored_daily_counts_exact=True, original_random_weights_preserved=True, full_L1_panel_assembled=True,
        joint_L1_L2_inference=False, raw_truth_or_predictions_read=False, artifacts=artifacts,
        descriptive_columns=['budget','method_code','family_code','nominal_percent','failed_count',
            'all_network_RMSE','all_network_matched_gain_MSE','all_network_fault_minus_normal_MSE',
            'fixed_sentinel_RMSE','fixed_sentinel_matched_gain_MSE','fixed_sentinel_fault_minus_normal_MSE'],
        method_codes=list(METHODS), family_codes=list(FAMILIES), descriptive_rows=compact,
        metric_units=dict(RMSE='ug/m3', MSE='(ug/m3)^2'),
        worker_elapsed_seconds=time.monotonic()-started, worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    write_json(directory / 'complete.json', report, limit=32768)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(definition(), sort_keys=True)); return 0
    import resource
    node = socket.gethostname().split('.', 1)[0]; task = os.environ.get('SCHEDULEURM_TASK_ID', '')
    require(node in NODES and (os.getuid(), os.getgid()) == (1004, 1008) and re.fullmatch(r't\d+', task)
        and Path.cwd() == Path(ROOT.as_posix()) and Path(sys.executable).resolve() == Path(PYTHON.as_posix()).resolve()
        and Path(__file__).resolve() == Path((SNAPSHOT / (NAME + '.py')).as_posix()).resolve()
        and all(os.environ.get(k) == '1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')), 'new join runtime/placement differs')
    require(read_json(SNAPSHOT / (NAME + '.json')) == definition(), 'installed join definition differs')
    _, hard = resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    import scipy
    require((sys.version.split()[0], np.__version__, scipy.__version__) == ('3.10.14','2.1.3','1.13.1'), 'original numerical runtime differs')
    helpers = modules(production=True)
    runtime = dict(python=sys.version.split()[0], numpy=np.__version__, scipy=scipy.__version__, virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k: m.__file__ for k, m in helpers.items()})
    directory = Path(specification()['output']); directory.mkdir(parents=True, exist_ok=False)
    report = run(task=task, node=node, math_modules=helpers, runtime=runtime, directory=directory)
    print(json.dumps(dict(state=report['state'], complete=str(directory / 'complete.json')))); return 0


if __name__ == '__main__':
    raise SystemExit(main())
