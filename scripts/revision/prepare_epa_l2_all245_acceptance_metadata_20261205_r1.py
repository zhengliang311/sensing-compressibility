"""Assemble existing acceptance metadata only; no scientific result reread."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stage2_epa_l2_fault_join_20261205_r1 as join

LOCAL = Path(__file__).resolve().parents[2]
PREFIX = 'logs/stage2_epa_l2_'
STANDARD = PREFIX + 'fault_remaining_stored_verification_20261127_r1.'
FIRST = PREFIX + 'fault_batches_stored_verification_20261127_r1.'
SPECIAL = PREFIX + 't44360_stored_continuation_20261205_r1.dispatch.'
CONFIG = 'configs/' + join.NAME + '.accepted_batches.json'
COVERAGE_MAIN = PREFIX + 'all245_metadata_coverage_20261205_r1.json'
COVERAGE_INDEPENDENT = PREFIX + 'all245_metadata_coverage_independent_20261205_r1.json'
# Each row is one actual historical acceptance group, not a new acceptance.
# main rows, independent rows: @ means the single record; ref means its explicit
# acceptance of the corresponding main record; first/range45 are two real shapes.
GROUPS = (
 ('three_first_batches_acceptance_20261127_r1', 'k31_k272_independent_acceptance_20261127_r1', 'first_batches', 'first', FIRST),
 ('remaining_wave1_results_acceptance_20261128_r1', 'remaining_wave1_results_independent_acceptance_20261128_r1', 'tasks', 'accepted_batches', STANDARD),
 ('remaining_wave2_results_acceptance_20261129_r1', 'remaining_wave2_results_independent_acceptance_20261129_r1', 'tasks', 'accepted_batches', STANDARD),
 ('remaining_wave3_results_acceptance_20261129_r1', 'remaining_wave3_results_independent_acceptance_20261129_r1', 'tasks', 'ref', STANDARD),
 ('k0094_p007_t43212_results_acceptance_20261130_r1', 'k0094_p007_t43212_results_independent_acceptance_20261130_r1', '@', '@', STANDARD),
 ('remaining_wave4_results_acceptance_20261130_r1', 'remaining_wave4_results_independent_acceptance_20261130_r1', 'tasks', 'ref', STANDARD),
 ('wave5_first_four_results_acceptance_20261205_r1', 'wave5_first_four_results_independent_acceptance_20261205_r1', 'tasks', 'ref', STANDARD),
 ('k0272_p011_t44345_results_acceptance_20261205_r1', 'k0272_p011_t44345_results_independent_acceptance_20261205_r1', '@', '@', STANDARD),
 ('wave6_first14_results_acceptance_20261205_r1', 'wave6_first14_results_independent_acceptance_20261205_r1', 'accepted_batch_rows', 'batches', STANDARD),
 ('t44360_stored_continuation_result_acceptance_20261205_r1', 't44360_stored_continuation_result_independent_acceptance_20261205_r1', '@', '@', SPECIAL),
 ('wave6_remaining45_results_acceptance_20261205_r1', 'wave6_remaining45_results_independent_acceptance_20261205_r1', 'range45', 'range45', STANDARD),
 ('wave7_first7_results_acceptance_20261205_r1', 'wave7_first7_results_independent_acceptance_20261205_r1', 'items', 'rows', STANDARD),
 ('wave7_next11_results_acceptance_20261205_r1', 'wave7_next11_results_independent_acceptance_20261205_r1', 'items', 'rows', STANDARD),
 ('wave7_last6_results_acceptance_20261205_r1', 'wave7_last6_results_independent_acceptance_20261205_r1', 'items', 'rows', STANDARD),
 ('k0062_p018_t44493_scientific_acceptance_20261205_r1', 'k0062_p018_t44493_scientific_independent_acceptance_20261205_r1', '@', 'identity', STANDARD),
 ('final54_first11_results_acceptance_20261205_r1', 'final54_first11_results_independent_acceptance_20261205_r1', 'items', 'per_task', STANDARD),
 ('final54_peer42_results_acceptance_20261205_r1', 'final54_peer42_results_independent_acceptance_20261205_r1', 'items', 'per_task', STANDARD),
 ('final_two_results_acceptance_20261205_r1', 'final_two_results_independent_acceptance_20261205_r1', 'items', 'per_task', STANDARD),
)


def read(name):
    return json.loads((LOCAL / name).read_text(encoding='utf-8'))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def rows(value, key):
    return [value] if key == '@' else [value['identity']] if key == 'identity' else value[key]


def task_id(row):
    return row.get('task_id', row.get('task'))


def match_known(row, item):
    require(task_id(row) == item['task_id'], 'accepted task ID differs')
    for key in ('batch', 'node'):
        if key in row:
            require(row[key] == item[key], 'accepted ' + key + ' differs')
    for key in ('owners', 'direct_owners', 'computed_owners', 'checked_direct_owners'):
        if key in row:
            require(row[key] == item['owners'], 'accepted owner count differs')


def build():
    expected = {b: (k, n) for b, k, n in join.BATCH_ROWS}
    groups, items, coverage = [], [], []
    for group_index, (main_name, ind_name, main_key, ind_key, stored_prefix) in enumerate(GROUPS):
        main_path, ind_path = PREFIX + main_name + '.json', PREFIX + ind_name + '.json'
        main, independent = read(main_path), read(ind_path)
        require(str(main.get('main')).startswith('PASS') and independent.get('independent') == 'PASS',
            'existing main/independent acceptance missing: ' + main_name)
        if main_key == 'range45':
            require(main['task_range'] == ['t44361', 't44405'] and main['count'] == 45
                and main['owners'] == 1440, 'main45 accepted range/count differs')
            require(independent['reviewed_tuple_columns'] == ['task_id', 'batch', 'node'], 'independent45 tuple columns differ')
            main_rows = [dict(zip(independent['reviewed_tuple_columns'], row)) for row in independent['reviewed_tuples']]
            require([task_id(r) for r in main_rows] == ['t' + str(i) for i in range(44361, 44406)], 'independent45 exact range differs')
            ind_rows = main_rows
        else:
            main_rows = rows(main, main_key)
            if ind_key == 'ref':
                require(independent['main_acceptance'] == main_path and independent['main_summary_agrees'] is True,
                    'independent acceptance does not affirm this main record')
                ind_rows = main_rows
            elif ind_key == 'first':
                require(main['accepted_task_ids'] == independent['accepted_task_ids'] == ['t42184','t42185','t42186'],
                    'three accepted original first batches differ')
                prior = read(PREFIX + 'k6_t42184_acceptance_20261127_r1.json')
                prior_ind = read(PREFIX + 'k6_t42184_independent_acceptance_20261127_r1.json')
                require(str(prior['main']).startswith('PASS')
                    and prior_ind['independent'] == 'PASS_ORIGINAL_L2_K6_BATCH_AND_STORED_STATISTICS', 'first k6 prior acceptance absent')
                ind_rows = [prior] + [dict(row, task_id=t) for t, row in independent['new_tasks'].items()]
            else:
                ind_rows = rows(independent, ind_key)
        ind_by_task = {task_id(r): r for r in ind_rows}
        require(len(ind_by_task) == len(ind_rows) == len(main_rows)
            and set(ind_by_task) == {task_id(r) for r in main_rows}, 'main/independent task membership differs')
        group = dict(main_record=main_path, independent_record=ind_path, stored_record_prefix=stored_prefix)
        groups.append(group)
        for row in main_rows:
            batch = row['batch']; budget, owners = expected[batch]
            suffix = 'verified.json' if stored_prefix == SPECIAL else batch + '.verified.json'
            stored_path = stored_prefix + suffix
            v = read(stored_path)
            item = dict(batch=batch, task_id=task_id(row), node=v['node'], owners=owners,
                group=group_index, stored_record=suffix)
            require((v.get('state'), v.get('task_id'), v.get('batch'), v.get('original_budget'),
                v.get('checked_direct_owners'), v.get('checked_daily_columns'), v.get('calendar_days'),
                v.get('owner_plan_task'), v.get('original_random_weight_denominator')) ==
                ('PASS_ORIGINAL_L2_BATCH_STORED_STATISTICS_ONLY', item['task_id'], batch, budget, owners, 2*owners, 365, 't39085', 99),
                'existing stored metadata identity/count differs: ' + batch)
            require(all(v.get(k) is True for k in ('stored_daily_counts_exact', 'stored_fault_minus_normal_exact',
                'original_column_ownership_equal', 'leverage_kept_separate')) and v.get('future_read') is False,
                'existing stored completion flags differ')
            require(v['original_total_valid_counts'] == join.COUNTS and v['selected_lambda'] == join.LAMBDAS[budget],
                'existing original count/lambda metadata differs')
            match_known(row, item); match_known(ind_by_task[item['task_id']], item)
            items.append(item)
            coverage.append(dict(item, main_record=main_path, independent_record=ind_path))
    order = {b: n for n, (b, _, _) in enumerate(join.BATCH_ROWS)}
    items.sort(key=lambda r: order[r['batch']]); coverage.sort(key=lambda r: order[r['batch']])
    binding = dict(state=join.ACCEPTED_STATE, case=join.CASE, owner_plan_task='t39085', pilot_task='t38232',
        coverage_main_record=COVERAGE_MAIN, coverage_independent_record=COVERAGE_INDEPENDENT,
        groups=groups, items=items)
    join.bind_acceptance(binding)
    size = len((json.dumps(binding, sort_keys=True, separators=(',', ':')) + '\n').encode())
    require(size <= 65536, 'actual accepted-batch binding exceeds frozen64KiB bound')
    candidate = dict(state='ALL245_EXISTING_ACCEPTANCE_METADATA_COVERAGE_CANDIDATE', main='PENDING_ROOT_METADATA_REVIEW',
        count=len(items), owners=sum(r['owners'] for r in items), groups=groups, items=coverage,
        scope='Existing main/independent/stored acceptance metadata only; no new scientific acceptance or rerun.',
        acceptance_binding=CONFIG, binding_bytes=size, scientific_summaries_read=False, arrays_read=False,
        validators_run=False, remote_requests=0, scheduler_calls=0, future_read=False)
    return dict(binding=binding, coverage_candidate=candidate)


if __name__ == '__main__':
    print(json.dumps(build(), sort_keys=True, separators=(',', ':'), allow_nan=False))
