"""New joint EPA normal/fault inference from accepted daily sufficient statistics."""
from __future__ import annotations

import argparse
import csv
import importlib.util
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import socket
import sys
import time

import numpy as np

NAME = 'stage2_epa_joint792_inference_20261205_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
PYTHON = ROOT.parent / 'conda_envs/scomp-py310/bin/python'
SNAPSHOT, OUTPUT = ROOT / 'code_snapshots' / NAME, ROOT / 'data' / NAME / 'two_cases'
MATH_NAME = 'stage2_epa_88101_paired_inference_math_20261110_r1'
MATH_PATH = ROOT / 'code_snapshots/stage2_epa_88101_paired_inference_20261110_r1' / (MATH_NAME + '.py')
NORMAL_NAME = 'stage2_epa_88101_validation_daily_statistics_20261110_r2'
NORMAL = ROOT / 'data' / NORMAL_NAME / 'two_cases'
CASES = ('L1__full_training', 'L2__full_training')
BUDGETS = {CASES[0]: (2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63),
           CASES[1]: (6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272)}
TOTALS = {CASES[0]: (628980, 110248), CASES[1]: (2561885, 328882)}
METHODS, VIEWS = ('sample_lmmse', 'tikhonov'), ('all_network', 'fixed_sentinel')
PERCENTS = (5, 10, 20, 30)
CONDITIONS = (('normal', 0),) + tuple((f, p) for f in ('random', 'leverage') for p in PERCENTS)
FAULT_NAMES = ('stage2_epa_l1_fault_join_20261126_r1', 'stage2_epa_l2_fault_join_20261205_r1')
NODES = tuple('node%03d' % n for n in range(1, 7))
MEMORY_BYTES = 4294967296
ARRAY_NAMES = ('model_sse', 'matched_reference_sse', 'valid_count', 'day_start_us')
DAY = np.arange(1640995200000000, 1672531200000000, 86400000000, dtype=np.int64)
STATE = 'JOINT792_RESEARCH_FAULT_GAIN_INFERENCE_PUBLISHED_NOT_DEPLOYMENT'


def definition():
    return dict(schema=NAME, root=str(ROOT), python=str(PYTHON), snapshot=str(SNAPSHOT), output=str(OUTPUT),
        accepted_inputs=str(SNAPSHOT / 'accepted_inputs.json'), mathematical_core=str(MATH_PATH),
        inputs=dict(normal=str(NORMAL), **{'l%d_fault' % (i + 1): str(ROOT / 'data' / n / CASES[i]) for i, n in enumerate(FAULT_NAMES)}),
        cases=list(CASES), budgets={k: list(v) for k, v in BUDGETS.items()}, methods=list(METHODS), views=list(VIEWS),
        conditions=[dict(family=f, nominal_percent=p) for f, p in CONDITIONS],
        calendar_days=365, joint_coordinates=792, normal_coordinates=88, fault_coordinates=704,
        replicates=9999, global_replicate_ids=[0, 9998], seed=20261109, quarter_days=[90, 91, 92, 92],
        block_days=[28, 21, 21, 35], critical_order_one_based=9500, one_sided_family_probability=0.95,
        estimand='same_information_reference_minus_model_hourly_MSE',
        resources=dict(cpu_cores=1, ram_mib=4096, virtual_limit_bytes=MEMORY_BYTES, timeout_seconds=3600,
            blas_threads=1, allowed_nodes=list(NODES), max_auto_retry=0, result_sync=False),
        output_limits=dict(complete_json=32768, each_case_csv=65536),
        production_prerequisite='Separate accepted_inputs.json must bind all three actual accepted task IDs and acceptance records; it is not created with placeholders.',
        prediction_or_training=False, future_read=False, minimum_resilient_budget_selection=False)


def specification():
    return dict(output=str(OUTPUT), complete=str(OUTPUT / 'complete.json'),
        resources=dict(cpu_cores=1, ram_mib=4096, timeout_seconds=3600),
        expected_complete=dict(schema=NAME, state=STATE, calendar_days=365, joint_coordinates=792,
            normal_coordinates=88, fault_coordinates=704, replicates=9999, replicate_ids_complete_unique=True,
            seed=20261109, quarter_days=[90,91,92,92], block_days=[28,21,21,35],
            future_read=False, prediction_or_training=False, daily_statistics_recomputed=False,
            minimum_resilient_budget_selected=False, final_deployment_selected=False))


def source_inputs():
    sources = {}
    for role, directory in definition()['inputs'].items():
        width = 88 if role == 'normal' else 352
        sources[role + '_complete'] = dict(path=str(PurePosixPath(directory) / 'complete.json'), kind='json', max_bytes=32768)
        if role != 'normal':
            sources[role + '_columns'] = dict(path=str(PurePosixPath(directory) / 'columns.json'), kind='json', max_bytes=262144)
        for name in ARRAY_NAMES:
            size = 365 if name == 'day_start_us' else 365 * width
            sources[role + '_' + name] = dict(path=str(PurePosixPath(directory) / (name + '.npy')), kind='array', max_bytes=size * 8 + 65536)
    return sources


def source_bindings_expected():
    return dict(mathematical_core=str(MATH_PATH))


def modules(*, production=False):
    path = Path(str(MATH_PATH)) if production else Path(__file__).with_name(MATH_NAME + '.py')
    spec = importlib.util.spec_from_file_location(MATH_NAME, str(path))
    core = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(core)
    return dict(mathematical_core=core)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_json(path, limit=32768):
    path = Path(path)
    require(0 < path.stat().st_size <= limit, 'input JSON size differs: ' + path.name)
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, value, limit=None):
    body = (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()
    require(limit is None or len(body) <= limit, 'new output exceeds size limit')
    with Path(path).open('xb') as stream:
        stream.write(body)


def accepted_binding(record):
    require(record.get('schema') == NAME + '_inputs' and set(record.get('inputs', {})) == {'normal', 'l1_fault', 'l2_fault'},
        'complete accepted input binding required')
    for role, expected_path in definition()['inputs'].items():
        row = record['inputs'][role]
        require(row.get('source_directory') == expected_path and isinstance(row.get('task_id'), str)
            and re.fullmatch(r't\d+', row['task_id']) and isinstance(row.get('acceptance_record'), str)
            and row['acceptance_record'].startswith('logs/') and row['acceptance_record'].endswith('.json'),
            'actual accepted source task/directory/record missing: ' + role)
    require(record['inputs']['normal']['task_id'] == 't30919' and record['inputs']['l1_fault']['task_id'] == 't39084',
        'accepted original normal or L1 task differs')
    require(len({r['task_id'] for r in record['inputs'].values()}) == 3, 'distinct accepted source tasks required')
    return record['inputs']


def load_arrays(directory, complete, width):
    arrays = {}
    for name in ARRAY_NAMES:
        value = np.load(Path(directory) / (name + '.npy'), allow_pickle=False)
        declaration = complete['artifacts'][name + '.npy']
        shape = (365,) if name == 'day_start_us' else (365, width)
        require(value.shape == shape and list(value.shape) == declaration['shape'] and str(value.dtype) == declaration['dtype'],
            'published input array declaration differs: ' + name)
        arrays[name] = value
    return arrays


def read_inputs(binding):
    inputs = accepted_binding(binding)
    normal_complete = read_json(Path(inputs['normal']['source_directory']) / 'complete.json')
    require((normal_complete.get('schema'), normal_complete.get('scheduler_task_id'), normal_complete.get('future_read'),
        normal_complete.get('calendar_days'), normal_complete.get('available_primary_coordinates'), normal_complete.get('primary_coordinates'))
        == (NORMAL_NAME, 't30919', False, 365, 88, 132), 'accepted normal publication differs')
    normal = load_arrays(inputs['normal']['source_directory'], normal_complete, 88)
    faults = {}
    for i, case in enumerate(CASES):
        role = 'l%d_fault' % (i + 1); source = inputs[role]; directory = Path(source['source_directory'])
        complete = read_json(directory / 'complete.json')
        require((complete.get('schema'), complete.get('state'), complete.get('case'), complete.get('scheduler_task_id'),
            complete.get('future_read'), complete.get('fault_summary_coordinates'), complete.get('normal_reference_coordinates'),
            complete.get('combined_condition_coordinates'), complete.get('random_replicates')) ==
            (FAULT_NAMES[i], 'L%d_NOMINAL_FAULT_PANEL_DESCRIPTIVE_JOIN_PUBLISHED_NOT_INFERRED' % (i + 1), case,
             source['task_id'], False, 352, 44, 396, 99), 'accepted fault publication differs: ' + role)
        require(complete.get('normal_arrays_republished') is False and complete.get('normal_references_reused_once') is True
            and complete.get('stored_daily_counts_exact') is True and complete.get('original_random_weights_preserved') is True,
            'accepted join normal/count/weight semantics differ')
        require((complete.get('nominal_fault_coordinates'), complete.get('unique_owner_coordinates'),
            complete.get('logical_alias_coordinates'), complete.get('owner_plan_task')) ==
            ((8800, 5888, 2912, 't38233') if i == 0 else (8800, 7798, 1002, 't39085')),
            'accepted nominal/owner/alias coverage differs')
        faults[case] = dict(columns=read_json(directory / 'columns.json', 262144), arrays=load_arrays(directory, complete, 352))
    return normal_complete['ledger_rows'], normal, faults


def assemble(ledger, normal, faults):
    """Bind the new family without refitting, rescoring or rejoining owners."""
    require(set(faults) == set(CASES), 'both accepted case joins required')
    normal_index = {}
    for row in ledger:
        if row[0] not in CASES or row[1] not in METHODS:
            continue
        case, method, budget, view, status, col = row[:6]
        key = (case, budget, method, view)
        require(key not in normal_index and budget in BUDGETS[case] and view in VIEWS and status == 'available'
            and type(col) is int and 0 <= col < 88, 'normal coordinate mapping differs')
        normal_index[key] = col
    require(len(normal_index) == 88 and set(normal_index.values()) == set(range(88)), 'normal88 complete unique columns required')
    for values, width in [(normal, 88)] + [(faults[c]['arrays'], 352) for c in CASES]:
        require(np.array_equal(values['day_start_us'], DAY), 'original2022 day calendar differs')
        for name in ARRAY_NAMES[:3]:
            a = values[name]
            require(a.shape == (365, width) and np.isfinite(a).all() and (a >= 0).all(), 'nonfinite/negative daily input')
        require(np.array_equal(values['valid_count'], np.floor(values['valid_count'])), 'raw-valid counts must be integers')
    columns, pieces, aliases = [], {name: [] for name in ARRAY_NAMES[:3]}, {}
    for ci, case in enumerate(CASES):
        lookup = {}
        for row in faults[case]['columns']:
            key = (row['original_budget'], row['method'], row['view'], row['family'], row['nominal_percent'])
            require(key not in lookup and row.get('case', case) == case and type(row['column']) is int
                and 0 <= row['column'] < 352, 'fault coordinate mapping differs')
            lookup[key] = row
        expected = {(k, m, v, f, p) for k in BUDGETS[case] for m in METHODS for v in VIEWS for f, p in CONDITIONS[1:]}
        require(set(lookup) == expected and {r['column'] for r in lookup.values()} == set(range(352)), 'fault352 coordinate coverage differs')
        for budget in BUDGETS[case]:
            for method in METHODS:
                for vi, view in enumerate(VIEWS):
                    nc = normal_index[(case, budget, method, view)]; count = normal['valid_count'][:, nc]
                    require(int(count.sum()) == TOTALS[case][vi], 'original annual truth count differs')
                    for family, percent in CONDITIONS:
                        failed = (budget * percent + 99) // 100
                        role, col, values, reps = 'normal', nc, normal, 1
                        if family != 'normal':
                            row = lookup[(budget, method, view, family, percent)]
                            reps = 99 if family == 'random' else 1
                            require((row['normal_daily_column'], row['failed_count'], row['realized_fraction'], row['nominal_replicates'])
                                == (nc, failed, failed / budget, reps), 'fault/normal/realized-count identity differs')
                            role, col, values = 'l%d_fault' % (ci + 1), row['column'], faults[case]['arrays']
                            require(np.array_equal(values['valid_count'][:, col], count), 'fault and original normal daily counts differ')
                        index = len(columns); alias_key = (case, budget, method, view, family, failed)
                        alias_of = aliases.get(alias_key); aliases.setdefault(alias_key, index)
                        columns.append(dict(coordinate=index, case=case, original_budget=budget, method=method, view=view,
                            family=family, nominal_percent=percent, failed_count=failed, realized_fraction=failed / budget,
                            nominal_replicates=reps, source_role=role, source_daily_column=col, normal_daily_column=nc,
                            same_count_condition_alias_of=alias_of))
                        for name in pieces:
                            pieces[name].append(values[name][:, col])
    arrays = {name: np.column_stack(values) for name, values in pieces.items()}
    require(len(columns) == 792 and all(a.shape == (365, 792) for a in arrays.values()), 'joint792 family differs')
    return columns, arrays


def infer(columns, arrays, core):
    require((core.REPLICATES, core.SEED, tuple(core.QUARTER_DAYS), tuple(core.BLOCK_DAYS)) ==
        (9999, 20261109, (90, 91, 92, 92), (28, 21, 21, 35)), 'frozen inference constants differ')
    ids, estimates = core.paired_estimates(arrays['model_sse'], arrays['matched_reference_sse'], arrays['valid_count'], range(9999))
    summary = core.summarize(arrays['model_sse'], arrays['matched_reference_sse'], arrays['valid_count'], [(ids, estimates)])
    require(len(summary['coordinates']) == len(columns) == 792, 'joint inference output mapping differs')
    return ids, estimates, summary, [dict(column, **result) for column, result in zip(columns, summary['coordinates'])]


def csv_bytes(rows, case):
    buffer = io.StringIO(newline=''); writer = csv.writer(buffer, lineterminator='\n')
    writer.writerow(('coordinate', 'budget', 'method_code', 'view_code', 'condition_code', 'failed_count',
        'realized_fraction', 'alias_of', 'observed_gain', 'bootstrap_sd', 'simultaneous_lower', 'positive_gain', 'undefined_reason'))
    for r in rows:
        if r['case'] == case:
            writer.writerow((r['coordinate'], r['original_budget'], METHODS.index(r['method']), VIEWS.index(r['view']),
                CONDITIONS.index((r['family'], r['nominal_percent'])), r['failed_count'], r['realized_fraction'],
                r['same_count_condition_alias_of'], r['observed_gain'], r['bootstrap_sd'], r['simultaneous_lower'],
                int(r['positive_gain']), r['undefined_reason']))
    body = buffer.getvalue().encode('utf-8')
    require(len(body) <= 65536, 'case interval CSV exceeds64KiB')
    return body


def run(binding, *, task, node, core, directory):
    import resource
    started = time.monotonic()
    columns, arrays = assemble(*read_inputs(binding))
    ids, estimates, summary, rows = infer(columns, arrays, core)
    directory.mkdir(parents=True, exist_ok=False)
    artifacts = {}
    for name, value in (('global_replicate_ids', ids), ('paired_gain_estimates', estimates)):
        with (directory / (name + '.npy')).open('xb') as stream:
            np.save(stream, value, allow_pickle=False)
        artifacts[name + '.npy'] = dict(shape=list(value.shape), dtype=str(value.dtype))
    write_json(directory / 'intervals.json', dict(coordinates=rows, critical_value=summary['critical_value'], future_read=False))
    for case in CASES:
        body = csv_bytes(rows, case)
        with (directory / (case + '_intervals.csv')).open('xb') as stream:
            stream.write(body)
        artifacts[case + '_intervals.csv'] = dict(bytes=len(body), rows=396)
    groups = []
    for ci, case in enumerate(CASES):
        for mi, method in enumerate(METHODS):
            for vi, view in enumerate(VIEWS):
                for fi, (family, percent) in enumerate(CONDITIONS):
                    group = [r for r in rows if (r['case'], r['method'], r['view'], r['family'], r['nominal_percent']) ==
                        (case, method, view, family, percent)]
                    groups.append([ci, mi, vi, fi, sum(r['undefined_reason'] is None for r in group),
                        [r['original_budget'] for r in group if r['positive_gain']]])
    report = dict(schema=NAME, state=STATE, scheduler_task_id=task, node=node, uid=1004, gid=1008,
        accepted_inputs=binding, calendar_days=365, joint_coordinates=792, normal_coordinates=88, fault_coordinates=704,
        replicates=9999, replicate_ids_complete_unique=True, seed=20261109, quarter_days=[90,91,92,92], block_days=[28,21,21,35],
        one_sided_joint_lower_probability=0.95, eligible_defined_coordinates=summary['eligible_defined_coordinates'],
        critical_value=summary['critical_value'], interval_estimand=summary['interval_estimand'],
        positive_lower_coordinates=sum(r['positive_gain'] for r in rows),
        nonpositive_point_coordinates=sum(r['observed_gain'] is not None and r['observed_gain'] <= 0 for r in rows),
        nominal_condition_aliases=sum(r['same_count_condition_alias_of'] is not None for r in rows),
        accepted_input_owner_alias_counts=dict(L1=2912, L2=1002),
        codes=dict(cases=list(CASES), methods=list(METHODS), views=list(VIEWS), conditions=[list(c) for c in CONDITIONS]),
        positive_budget_rows_columns=['case_code','method_code','view_code','condition_code','defined_count','positive_lower_budgets'],
        positive_budget_rows=groups, artifacts=artifacts,
        runtime=dict(python=sys.version.split()[0], numpy=np.__version__, mathematical_core=core.__file__, virtual_limit_bytes=MEMORY_BYTES),
        worker_elapsed_seconds=time.monotonic()-started, worker_peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        future_read=False, prediction_or_training=False, daily_statistics_recomputed=False,
        minimum_resilient_budget_selected=False, final_deployment_selected=False,
        limitations=['Conditional2022 time uncertainty for the fixed99 random scenarios, not all outages or a worst-case guarantee.',
            'Quarter-local blocks retain the recorded Q4 cap; nominal95percent coverage is approximate, not empirically guaranteed.',
            'Positive matched-reference gain is not a placement advantage, business sufficiency or a final withdrawal decision.'])
    write_json(directory / 'complete.json', report, 32768)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--write', action='store_true')
    if not parser.parse_args(argv).write:
        print(json.dumps(definition(), sort_keys=True)); return 0
    import resource
    node, task = socket.gethostname().split('.', 1)[0], os.environ.get('SCHEDULEURM_TASK_ID', '')
    require(node in NODES and (os.getuid(), os.getgid()) == (1004, 1008) and re.fullmatch(r't\d+', task)
        and Path.cwd() == Path(str(ROOT)) and Path(sys.executable).resolve() == Path(str(PYTHON)).resolve()
        and Path(__file__).resolve() == Path(str(SNAPSHOT / (NAME + '.py'))).resolve()
        and (sys.version.split()[0], np.__version__) == ('3.10.14', '2.1.3')
        and all(os.environ.get(k) == '1' for k in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS')), 'new inference runtime differs')
    require(read_json(SNAPSHOT / (NAME + '.json')) == definition(), 'fixed new inference configuration differs')
    binding = read_json(SNAPSHOT / 'accepted_inputs.json'); accepted_binding(binding)
    _, hard = resource.getrlimit(resource.RLIMIT_AS); resource.setrlimit(resource.RLIMIT_AS, (MEMORY_BYTES, hard))
    core = modules(production=True)['mathematical_core']
    report = run(binding, task=task, node=node, core=core, directory=Path(str(OUTPUT)))
    print(json.dumps(dict(state=report['state'], complete=str(OUTPUT / 'complete.json')))); return 0


if __name__ == '__main__':
    raise SystemExit(main())
