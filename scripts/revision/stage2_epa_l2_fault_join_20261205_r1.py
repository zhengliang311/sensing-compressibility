"""Join accepted L2 daily sufficient statistics under the original99 weights.

No fitting, prediction, old stored-verifier execution or future-data access.
The controller must bind all245 original accepted batches before this worker.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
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

NAME = 'stage2_epa_l2_fault_join_20261205_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent / 'conda_envs/scomp-py310/bin/python'
SNAPSHOT = ROOT / 'code_snapshots' / NAME
CASE = 'L2__full_training'
OUTPUT = ROOT / 'data' / NAME / CASE
PLAN_NAME = 'stage2_epa_l2_fault_plan_20261126_r1'
PLAN = ROOT / 'data' / PLAN_NAME / CASE / 'owner_plan'
BATCH_ROOT = PLAN.parent / 'batches'
PILOT = ROOT / 'data/stage2_epa_persistent_fault_panel_20261125_r2' / CASE / 'pilot_k0272'
NORMAL = ROOT / 'data/stage2_epa_88101_validation_daily_statistics_20261110_r2/two_cases'
HELPER_NAME = 'stage2_epa_l1_fault_join_20261126_r1'
HELPER_SOURCE = ROOT / 'code_snapshots' / HELPER_NAME / (HELPER_NAME + '.py')
ACCEPTANCE = SNAPSHOT / 'accepted_batches.json'
BUDGETS = (6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272)
METHODS, VIEWS = ('sample_lmmse', 'tikhonov'), ('all_network', 'fixed_sentinel')
FAMILIES, PERCENTS = ('random', 'leverage'), (5, 10, 20, 30)
OWNER_TOTALS = (42, 570, 786, 800, 800, 800, 800, 800, 800, 800, 784)
BATCH_ROWS = [('k%04d_p%03d' % (k, start // 32), k, min(32, total - start))
    for k, total in zip(BUDGETS, OWNER_TOTALS) for start in range(0, total, 32)]
LAMBDAS = {6: 1., 16: 10., 31: 10., **{k: 1e-4 for k in BUDGETS[3:]}}
FIRST_BATCHES = {'k0006_p000', 'k0031_p000', 'k0272_p000'}
DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
COUNTS = dict(zip(VIEWS, (2561885, 328882)))
NODES = tuple('node%03d' % n for n in range(1, 7))
MEMORY_BYTES = 4294967296
STATE = 'L2_NOMINAL_FAULT_PANEL_DESCRIPTIVE_JOIN_PUBLISHED_NOT_INFERRED'
ACCEPTED_STATE = 'ALL_245_ORIGINAL_L2_BATCHES_ACCEPTED_FOR_JOIN'


def require(value, message):
    if not value:
        raise ValueError(message)


def specification():
    return dict(case=CASE, output=str(OUTPUT), complete=str(OUTPUT / 'complete.json'),
        resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=900),
        expected_complete=dict(schema=NAME, state=STATE, case=CASE, owner_plan_task='t39085',
            accepted_batch_count=245, new_direct_owners=7782, accepted_pilot_owners_reused=16,
            unique_owner_coordinates=7798, logical_alias_coordinates=1002, nominal_fault_coordinates=8800,
            random_replicates=99, fault_summary_coordinates=352, normal_reference_coordinates=44,
            combined_condition_coordinates=396, future_read=False, formal_inference_or_selection=False,
            prediction_or_training_recomputed=False))


def definition():
    return dict(schema=NAME, specification=specification(), acceptance=str(ACCEPTANCE), acceptance_limit=65536,
        acceptance_state=ACCEPTED_STATE, plan=str(PLAN), pilot=str(PILOT), normal=str(NORMAL),
        original_budgets=list(BUDGETS), methods=list(METHODS), views=list(VIEWS), percentages=list(PERCENTS),
        reuse=dict(helper=str(HELPER_SOURCE), functions=['read_json', 'write_json', 'load_arrays'],
            old_run_or_stored_verifier_called=False),
        weights='Every nominal random reference has1/99 weight; leverage is separate with weight1.',
        normal_rule='44 original t30919 columns are referenced once and not republished.',
        execution=dict(allowed_nodes=list(NODES), blas_threads=1, virtual_limit_bytes=MEMORY_BYTES,
            max_auto_retry=0, result_sync=False), joint_L1_L2_792_inference=False, future_read=False)


def modules(*, production=False):
    path = Path(str(HELPER_SOURCE)) if production else Path(__file__).with_name(HELPER_NAME + '.py')
    spec = importlib.util.spec_from_file_location(HELPER_NAME, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return dict(io=module)


def source_bindings_expected():
    return dict(io=str(HELPER_SOURCE))


def source_inputs():
    # Batch directories are fixed by the original owner plan, never caller paths.
    result = dict(acceptance=dict(path=str(ACCEPTANCE), kind='json', max_bytes=65536),
        owner_plan=dict(path=str(PLAN / 'owner_plan.json'), kind='json', max_bytes=16777216),
        owner_plan_complete=dict(path=str(PLAN / 'complete.json'), kind='json', max_bytes=32768))
    for key, path in (('normal', NORMAL), ('pilot', PILOT)):
        result[key + '_complete'] = dict(path=str(path / 'complete.json'), kind='json', max_bytes=32768)
    return result


def bind_acceptance(acceptance):
    require((acceptance.get('state'), acceptance.get('case'), acceptance.get('owner_plan_task'),
        acceptance.get('pilot_task')) == (ACCEPTED_STATE, CASE, 't39085', 't38232'),
        'complete original245 acceptance binding required')
    rows, groups = acceptance.get('items', []), acceptance.get('groups', [])
    require(len(rows) == 245 and groups, 'all245 accepted batches and evidence groups required')
    for group in groups:
        require(all(isinstance(group.get(k), str) and group[k] for k in
            ('main_record', 'independent_record', 'stored_record_prefix')), 'accepted evidence group missing')
    expected = {b: n for b, _, n in BATCH_ROWS}
    bound, tasks = {}, set()
    for row in rows:
        b, task = row['batch'], row['task_id']
        require(b in expected and b not in bound and row['owners'] == expected[b], 'accepted batch owner scope differs')
        require(re.fullmatch(r't\d+', task) and task not in tasks and row['node'] in NODES, 'original task/node duplicated or invalid')
        require(type(row['group']) is int and 0 <= row['group'] < len(groups)
            and isinstance(row.get('stored_record'), str) and row['stored_record'], 'stored acceptance reference absent')
        bound[b] = row; tasks.add(task)
    require(set(bound) == set(expected) and sum(r['owners'] for r in rows) == 7782, 'incomplete original245 coverage')
    return bound


def bind_plan(plan, complete):
    require((plan.get('schema'), plan.get('case'), plan.get('all_random_replicates_retained'), plan.get('future_read'))
        == (PLAN_NAME, CASE, 99, False), 'original L2 plan identity differs')
    require((complete.get('scheduler_task_id'), complete.get('batch_count'), complete.get('new_owner_coordinates'),
        complete.get('unique_owner_coordinates'), complete.get('logical_alias_coordinates'))
        == ('t39085', 245, 7782, 7798, 1002), 'original L2 plan counts differ')
    require(complete['batch_rows'] == [list(r) for r in BATCH_ROWS], 'original245 batch ordering differs')
    calibration = [dict(budget=k, selected_lambda=LAMBDAS[k]) for k in BUDGETS]
    require(plan['original_lambda_by_budget'] == complete['original_lambda_by_budget'] == calibration,
        'original per-budget L2 lambda binding differs')
    owners, ledger, batches = plan['owners'], plan['ledger'], plan['batches']
    require(len(owners) == 7798 and len(ledger) == 8800 and len(batches) == 245, 'owner/nominal/batch coverage differs')
    assigned = set()
    for batch, budget, n in BATCH_ROWS:
        part = batches[batch]; keys = part['owner_keys']; output = str(BATCH_ROOT / batch)
        require((part['original_budget'], part['new_owner_coordinates'], part['output']) == (budget, n, output)
            and len(keys) == len(set(keys)) == n, 'original batch membership differs')
        for key in keys:
            require(key not in assigned, 'direct owner assigned twice'); assigned.add(key)
            owner = owners[key]
            require((owner['owner_key'], owner['case'], owner['original_budget'], owner['owner_batch'], owner['source_directory'])
                == (key, CASE, budget, batch, output) and owner['daily_columns'] is None, 'direct owner source differs')
    pilot_keys = [key for key, o in owners.items() if o['owner_batch'] == 'accepted_l2_pilot']
    require(len(pilot_keys) == 16 and assigned.union(pilot_keys) == set(owners), 'pilot/new owner coverage differs')
    for key in pilot_keys:
        o = owners[key]
        require((o['owner_key'], o['case'], o['original_budget'], o['source_directory'], o['original_task'])
            == (key, CASE, 272, str(PILOT), 't38232'), 'accepted pilot source differs')
    expected = {(k, m, f, rep, p) for k in BUDGETS for m in METHODS for p in PERCENTS
        for f, reps in (('random', range(99)), ('leverage', (None,))) for rep in reps}
    seen, coordinate_keys, identities = set(), set(), set()
    references = defaultdict(list)
    for key, o in owners.items():
        ident = (o['case'], o['original_budget'], o['method'], tuple(o['failed_physical_ids']))
        require(o['method'] in METHODS and ident not in identities, 'duplicate physical owner'); identities.add(ident)
    for row in ledger:
        ident = (row['original_budget'], row['method'], row['family'], row['replicate'], row['nominal_percent'])
        require(ident in expected and ident not in seen and row['coordinate_key'] not in coordinate_keys,
            'missing or duplicate nominal coordinate')
        seen.add(ident); coordinate_keys.add(row['coordinate_key'])
        o = owners[row['owner_key']]
        require((row['case'], row['original_budget'], row['method'], row['owner_batch'])
            == (CASE, o['original_budget'], o['method'], o['owner_batch']), 'cross-owner nominal alias')
        require((row['weight_numerator'], row['weight_denominator'])
            == (1, 99 if row['family'] == 'random' else 1), 'original99 nominal weight differs')
        failed = (row['original_budget'] * row['nominal_percent'] + 99) // 100
        require(row['failed_count'] == len(o['failed_physical_ids']) == failed
            and row['realized_fraction'] == failed / row['original_budget'], 'realized failure count differs')
        references[row['owner_key']].append(row)
    require(seen == expected and set(references) == set(owners), 'nominal/pilot/direct completeness differs')
    return references, pilot_keys


def normal_mapping(complete):
    require((complete['scheduler_task_id'], complete['state'], complete['future_read'])
        == ('t30919', 'DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE', False), 'original normal identity differs')
    rows = [r for r in complete['ledger_rows'] if r[0] == CASE and r[1] in METHODS and r[2] in BUDGETS and r[3] in VIEWS]
    keys = [(r[2], r[1], r[3]) for r in rows]
    require(len(rows) == len(set(keys)) == len({r[5] for r in rows}) == 44
        and all(r[4] == 'available' and type(r[5]) is int for r in rows), 'original44 normal references differ')
    return dict(zip(keys, (r[5] for r in rows)))


def condition_columns(normal_columns):
    return [dict(column=i, case=CASE, original_budget=k, method=m, family=f, nominal_percent=p,
        failed_count=(k*p+99)//100, realized_fraction=((k*p+99)//100)/k,
        nominal_replicates=99 if f == 'random' else 1, view=v, normal_daily_column=normal_columns[(k,m,v)])
        for i, (k,m,f,p,v) in enumerate((k,m,f,p,v) for k in BUDGETS for m in METHODS
            for f in FAMILIES for p in PERCENTS for v in VIEWS)]


def add_owner(totals, column_map, owner, references, source_columns, arrays, indices, normal, normal_columns):
    """Add original nominal multiplicities, dividing by99 only after summation."""
    require(len(indices) == 2 and indices[1] == indices[0]+1, 'two-view owner columns differ')
    for j, view in enumerate(VIEWS):
        col = indices[j]; row = source_columns[col]
        normal_col = normal_columns[(owner['original_budget'], owner['method'], view)]
        require((row['column'], row['case'], row['original_budget'], row['method'], row['view'], row['normal_daily_column'])
            == (col, CASE, owner['original_budget'], owner['method'], view, normal_col), 'joined source column identity differs')
        require(np.array_equal(arrays['valid_count'][:, col], normal['valid_count'][:, normal_col]), 'joined daily truth counts differ')
        multiplicities = Counter((r['original_budget'], r['method'], r['family'], r['nominal_percent'], view) for r in references)
        for condition, multiplicity in multiplicities.items():
            target = column_map[condition]
            for name in totals:
                totals[name][:, target] += multiplicity * arrays[name][:, col]


def finalize(totals, columns, normal):
    counts = np.empty((365, len(columns)), dtype=np.int64); delta = np.empty_like(totals['model_sse'])
    detailed, compact = [], []
    for row in columns:
        c, normal_col = row['column'], row['normal_daily_column']
        for name in totals:
            totals[name][:, c] /= row['nominal_replicates']
        counts[:, c] = normal['valid_count'][:, normal_col]
        n = int(counts[:, c].sum()); require(n == COUNTS[row['view']], 'original annual truth count differs')
        delta[:, c] = totals['model_sse'][:, c] - normal['model_sse'][:, normal_col]
        model, ref = (float(totals[name][:, c].sum()) for name in ('model_sse', 'matched_reference_sse'))
        metrics = dict(valid_count=n, rmse_original=math.sqrt(model/n), matched_gain_MSE=(ref-model)/n,
            fault_minus_normal_MSE=float(delta[:, c].sum())/n, matched_reference_rmse=math.sqrt(ref/n))
        detailed.append(dict(row, **metrics))
    for first, second in zip(detailed[::2], detailed[1::2]):
        compact.append([first['original_budget'], METHODS.index(first['method']), FAMILIES.index(first['family']),
            first['nominal_percent'], first['failed_count'],
            *[r[name] for r in (first, second) for name in ('rmse_original','matched_gain_MSE','fault_minus_normal_MSE')]])
    arrays = dict(totals, valid_count=counts, fault_minus_normal_sse=delta, day_start_us=DAY.copy())
    require(all(np.isfinite(a).all() for a in arrays.values()), 'nonfinite joined statistics')
    return arrays, detailed, compact


def run(*, task, node, runtime, directory, acceptance, math_modules):
    import resource
    started = time.monotonic(); io = math_modules['io']
    accepted = bind_acceptance(acceptance)
    plan, plan_complete = io.read_json(PLAN / 'owner_plan.json'), io.read_json(PLAN / 'complete.json', 32768)
    references, pilot_keys = bind_plan(plan, plan_complete)
    normal_complete = io.read_json(NORMAL / 'complete.json', 32768); normal_columns = normal_mapping(normal_complete)
    normal = io.load_arrays(NORMAL, normal_complete, ('model_sse', 'matched_reference_sse', 'valid_count', 'day_start_us'))
    require(normal['model_sse'].shape == (365,88) and np.array_equal(normal['day_start_us'], DAY), 'normal calendar/layout differs')
    columns = condition_columns(normal_columns)
    column_map = {(r['original_budget'],r['method'],r['family'],r['nominal_percent'],r['view']): r['column'] for r in columns}
    totals = {name: np.zeros((365,352), dtype=np.float64) for name in ('model_sse','matched_reference_sse')}
    nominal_map, source_records = [], []
    sources = [(b, list(plan['batches'][b]['owner_keys']), BATCH_ROOT/b) for b,_,_ in BATCH_ROWS]
    sources.append(('accepted_l2_pilot', pilot_keys, PILOT))
    for batch, keys, source in sources:
        complete = io.read_json(source / 'complete.json', 32768)
        if batch == 'accepted_l2_pilot':
            require((complete['scheduler_task_id'],complete['state'],complete['case'],complete['original_budget'],complete['coordinates'],complete['daily_columns'],complete['future_read'])
                == ('t38232','L2_PERSISTENT_FAULT_PILOT_PUBLISHED_NOT_ACCEPTED_OR_INFERRED',CASE,272,16,32,False), 'accepted pilot publication differs')
        else:
            a = accepted[batch]; budget = plan['batches'][batch]['original_budget']
            schema = 'stage2_epa_l2_fault_' + ('blocks' if batch in FIRST_BATCHES else 'remaining') + '_20261127_r1'
            require((complete['schema'],complete['state'],complete['scheduler_task_id'],complete['node'],complete['batch'],complete['case'],
                complete['owner_plan_task'],complete['computed_owner_coordinates'],complete['daily_columns'],complete['original_budget'],
                complete['selected_lambda'],complete['future_read'])
                == (schema,'L2_FAULT_BATCH_DIRECT_OWNERS_PUBLISHED_PENDING_STORED_ACCEPTANCE',a['task_id'],a['node'],batch,CASE,'t39085',len(keys),2*len(keys),budget,LAMBDAS[budget],False),
                'accepted original batch publication binding differs')
        source_columns = io.read_json(source / 'columns.json', 65536)
        require(len(source_columns) == 2*len(keys), 'source column coverage differs')
        arrays = io.load_arrays(source, complete, ('model_sse','matched_reference_sse','valid_count','day_start_us'))
        require(all(arrays[n].shape == (365,2*len(keys)) for n in totals)
            and arrays['valid_count'].shape == (365,2*len(keys)) and np.array_equal(arrays['day_start_us'],DAY), 'source calendar/layout differs')
        used = set()
        for i, key in enumerate(keys):
            owner = plan['owners'][key]
            indices = owner['daily_columns'] if batch == 'accepted_l2_pilot' else [2*i,2*i+1]
            if batch != 'accepted_l2_pilot':
                require(all(source_columns[c]['owner_key'] == key for c in indices), 'original direct owner column differs')
            require(not used.intersection(indices), 'source column assigned twice'); used.update(indices)
            add_owner(totals,column_map,owner,references[key],source_columns,arrays,indices,normal,normal_columns)
            nominal_map.extend(dict(r,source_directory=str(source),source_daily_columns=list(indices)) for r in references[key])
        require(used == set(range(2*len(keys))), 'unbound original source columns')
        source_records.append(dict(batch=batch,task_id=complete['scheduler_task_id'],source_directory=str(source),owners=len(keys)))
        del arrays  # Read one batch at a time; do not retain hundreds of memory maps.
    arrays, detailed, compact = finalize(totals,columns,normal)
    artifacts = {}
    for name, value in arrays.items():
        with (directory/(name+'.npy')).open('xb') as stream:
            np.save(stream,value,allow_pickle=False)
        artifacts[name+'.npy'] = dict(shape=list(value.shape),dtype=str(value.dtype))
    normal_refs = [dict(case=CASE,original_budget=k,method=m,view=v,source_task='t30919',source_directory=str(NORMAL),
        source_column=normal_columns[(k,m,v)]) for k in BUDGETS for m in METHODS for v in VIEWS]
    io.write_json(directory/'nominal_owner_join.json',dict(nominal_coordinates=nominal_map,normal_references=normal_refs,future_read=False))
    io.write_json(directory/'source_bindings.json',dict(accepted_batches=acceptance,original_sources=source_records))
    io.write_json(directory/'columns.json',columns); io.write_json(directory/'descriptive.json',detailed)
    report = dict(specification()['expected_complete'],scheduler_task_id=task,node=node,uid=1004,gid=1008,runtime=runtime,
        original_random_weights_preserved=True,stored_daily_counts_exact=True,normal_references_reused_once=True,
        normal_arrays_republished=False,accepted_science_revalidated=False,raw_truth_or_predictions_read=False,
        full_L2_panel_assembled=True,joint_L1_L2_inference=False,artifacts=artifacts,
        descriptive_columns=['budget','method_code','family_code','nominal_percent','failed_count',
            'all_network_RMSE','all_network_matched_gain_MSE','all_network_fault_minus_normal_MSE',
            'fixed_sentinel_RMSE','fixed_sentinel_matched_gain_MSE','fixed_sentinel_fault_minus_normal_MSE'],
        method_codes=list(METHODS),family_codes=list(FAMILIES),view_codes=list(VIEWS),descriptive_rows=compact,
        worker_elapsed_seconds=time.monotonic()-started,worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    io.write_json(directory/'complete.json',report,limit=32768)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write',action='store_true'); args = parser.parse_args(argv)
    if not args.write:
        print(json.dumps(definition(),sort_keys=True)); return 0
    import resource
    import scipy
    node = socket.gethostname().split('.',1)[0]; task = os.environ.get('SCHEDULEURM_TASK_ID','')
    require(node in NODES and (os.getuid(),os.getgid()) == (1004,1008) and re.fullmatch(r't\d+',task)
        and Path.cwd() == Path(str(ROOT)) and Path(sys.executable).resolve() == Path(str(PYTHON)).resolve()
        and Path(__file__).resolve() == Path(str(SNAPSHOT/(NAME+'.py'))).resolve()
        and (sys.version.split()[0],np.__version__,scipy.__version__) == ('3.10.14','2.1.3','1.13.1')
        and all(os.environ.get(k) == '1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')), 'new L2 join runtime/source differs')
    helpers = modules(production=True); io = helpers['io']
    require(io.read_json(SNAPSHOT/(NAME+'.json'),65536) == definition(), 'installed join definition differs')
    acceptance = io.read_json(ACCEPTANCE,65536); bind_acceptance(acceptance)
    _,hard = resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS,(MEMORY_BYTES,hard))
    directory = Path(str(OUTPUT)); directory.mkdir(parents=True,exist_ok=False)
    runtime = dict(python=sys.version.split()[0],numpy=np.__version__,scipy=scipy.__version__,virtual_limit_bytes=MEMORY_BYTES,
        imported_sources={k:m.__file__ for k,m in helpers.items()})
    report = run(task=task,node=node,runtime=runtime,directory=directory,acceptance=acceptance,math_modules=helpers)
    print(json.dumps(dict(state=report['state'],complete=str(directory/'complete.json')))); return 0


if __name__ == '__main__':
    raise SystemExit(main())
