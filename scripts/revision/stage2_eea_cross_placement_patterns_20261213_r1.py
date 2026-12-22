"""EEA L0 control placements: training-mask costs only, not Tikhonov calibration."""
from pathlib import Path, PurePosixPath
from types import SimpleNamespace
import importlib.util

import numpy as np


NAME = 'stage2_eea_cross_placement_patterns_20261213_r1'
ROOT = PurePosixPath('/home/zhengliang01/scheduleurm_work/sensing-compressibility-stage2-formal-20260912-r2')
AVAIL = 'stage2_eea_remaining_availability_20261125_r1'
BINDER = 'stage2_eea_webtris_matched_placement_scoring_20261117_r1'
PLACEMENT = 'stage2_eea_webtris_training_placement_ids_20261115_r1'
CASE = 'eea_l0'
N, CAPACITY = 146, 131
BUDGETS = (3, 7, 15, 22, 29, 44, 52, 73, 77, 102, 103, 129)
BLOCKS = (('training2018', 0, 8760), ('training2019', 8760, 17520),
          ('training2020', 17520, 26304), ('training2021', 26304, 35064))
# Accepted training-mask marginals from t38231; each exceeds even 129 * year length.
YEAR_COUNTS = (1202899, 1214592, 1268903, 1263458)
PRIMARY = 'multilayer_informed_primary'
CONTROLS = ('physical_degree', 'spatial_coverage', 'physical_only_QR') + tuple(
    'uniform_random_%02d' % i for i in range(99))


def _source(name):
    return ROOT/'code_snapshots'/name/(name+'.py')


def source_inputs(availability):
    # Only the training-mask worker's declaration, never the scoring worker's inputs.
    sources = availability.source_inputs()
    base = ROOT/'data'/PLACEMENT/CASE
    sources.update(availability_source=dict(path=str(_source(AVAIL)), max_bytes=65536),
                   order_binder_source=dict(path=str(_source(BINDER)), max_bytes=65536),
                   placement_complete=dict(path=str(base/'complete.json'), max_bytes=32768),
                   placement_orders=dict(path=str(base/'placement_orders.json'), max_bytes=512*1024))
    return sources


def modules():
    spec = importlib.util.spec_from_file_location('eea_control_availability', str(_source(AVAIL)))
    availability = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(availability)
    binder = availability.import_file('eea_control_order_binding', _source(BINDER))
    if (availability.CASE != CASE or availability.BLOCKS != BLOCKS or availability.PATTERN_LIMIT != 4096
            or (3, *availability.BUDGETS) != BUDGETS or binder.ALL_ORDERS != (PRIMARY, *CONTROLS)
            or tuple(binder.CASES[CASE]['budgets']) != BUDGETS):
        raise ValueError('original EEA mask or placement definition differs')
    return availability, binder


def bind_rankings(binder, original, ids, sentinels, complete, record):
    """Keep candidate permutations and the original ranking tail (not sorted sentinel IDs)."""
    if (not np.array_equal(np.sort(original), np.arange(N)) or original.dtype != np.int64
            or not np.array_equal(np.sort(original[CAPACITY:]), sentinels)):
        raise ValueError('original full ranking and sentinel set differ')
    binding = SimpleNamespace(physical_ids=ids, sentinel_rows=sentinels, complete_ranking=original)
    orders = binder.bind_orders(CASE, complete, record, binding)
    # The accepted t30979 ledger has no duplicate physical sets across any of the 103 orders.
    owners = set()
    rankings = {}
    for name in (PRIMARY, *CONTROLS):
        for k in BUDGETS:
            key = tuple(sorted(orders[name][:k]))
            if key in owners:
                raise ValueError('unexpected exact-set reuse in original EEA placements')
            owners.add(key)
        if name != PRIMARY:
            rankings[name] = np.concatenate((np.asarray(orders[name], dtype=np.int64), original[CAPACITY:]))
    return rankings


def read_inputs(availability, binder):
    original, training, _ = availability.load_modules()
    mask, ranking = availability.read_mask_axes(original, training, np=np)
    sources = source_inputs(availability)
    # Re-open just the two tiny axes that read_mask_axes validates but does not return.
    def axis(role):
        return np.load(Path(sources[role]['path']), allow_pickle=False, mmap_mode='r')
    def metadata(role):
        item = sources[role]
        return binder.read_json(item['path'], item['max_bytes'])
    rankings = bind_rankings(binder, ranking, axis('ids'), axis('sentinels'),
                             metadata('placement_complete'), metadata('placement_orders'))
    return mask, rankings


def _profile(availability, mask, rankings, names, blocks, counts):
    if not names or len(set(names)) != len(names) or not set(names).issubset(CONTROLS):
        raise ValueError('only distinct unfinished EEA controls are eligible for profiling')
    if tuple(int(mask[a:b].sum()) for _, a, b in blocks) != counts:
        raise ValueError('training year counts differ from t38231')
    by_year = dict(zip((label for label, _, _ in blocks), counts))
    details, costs = [], []
    for name in names:
        rows, budget_rows = availability.profile(mask, rankings[name], BUDGETS, blocks, np=np)
        if ([(r['budget'], r['year']) for r in rows] != [(k, y) for k in BUDGETS for y in by_year]
                or [r['budget'] for r in budget_rows] != list(BUDGETS)):
            raise ValueError('training placement/year coverage differs')
        for row in rows:
            if (row['selected_observed_count'] + row['unretained_scored_count'] != by_year[row['year']]
                    or row['unretained_scored_count'] <= 0 or row['pattern_limit'] != 4096
                    or row['within_pattern_limit'] != (row['availability_patterns'] <= 4096)):
                raise ValueError('observed counts or original feasibility criterion differ')
            details.append(dict(row, order_name=name))
        for item in budget_rows:
            own = [r for r in rows if r['budget'] == item['budget']]
            blocked = [r['year'] for r in own if not r['within_pattern_limit']]
            nfact = 7 * sum(r['availability_patterns'] - int(r['empty_input_rows'] > 0) for r in own)
            if (item['within_all_year_limits'] != (not blocked)
                    or item['pooled_unretained_scored_count'] != sum(r['unretained_scored_count'] for r in own)
                    or item['seven_lambda_factorization_coordinates'] != nfact):
                raise ValueError('four-year counts, pattern limits or seven-lambda cost differ')
            costs.append(dict(item, order_name=name, blocked_years=blocked))
    allowed = [c for c in costs if c['within_all_year_limits']]
    # Detailed rows stay server-side. Costs are coordinates, not runtimes or scientific results.
    summary = dict(orders=list(names), placement_budgets=len(costs), training_year_cells=len(details),
                   within_mask_limits=len(allowed), blocked=len(costs)-len(allowed),
                   eligible_seven_lambda_factorizations=sum(r['seven_lambda_factorization_coordinates'] for r in allowed),
                   primary_profiled=False, calibration_performed=False, validation_or_future_read=False)
    return details, costs, summary


def profile_controls(availability, mask, rankings, names=CONTROLS):
    """Profile all controls or a named disjoint subfamily of the bound full orders."""
    if (mask.shape != (35064, N) or mask.dtype != np.bool_ or set(rankings) != set(CONTROLS)):
        raise ValueError('complete EEA training mask and 102 bound controls required')
    return _profile(availability, mask, rankings, tuple(names), BLOCKS, YEAR_COUNTS)
