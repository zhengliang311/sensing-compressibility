"""Locally validate and unpack one original bounded EPA inference publication."""
from __future__ import annotations

import json
import math
from pathlib import Path

SCHEMA = 'stage2_epa_matched_placement_full_inference_20261116_r1'
STATE = 'EPA_MATCHED_PLACEMENT_FULL_PAIRED_INFERENCE_PUBLISHED_NOT_SELECTION'
CASES = ('L1__full_training', 'L2__full_training')
BUDGETS = {CASES[0]: [2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63],
           CASES[1]: [6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272]}
CONTROLS = ('physical_degree', 'spatial_coverage', 'physical_only_QR', 'uniform_random_mean')
VIEWS = ('all_network', 'fixed_sentinel')
COLUMNS = ('case_index', 'budget_index', 'control_index', 'view_index', 'status',
           'mse_advantage', 'simultaneous_lower', 'bootstrap_sd', 'positive', 'undefined_reason')
SUMMARY_COLUMNS = ('status', 'mse_advantage', 'simultaneous_lower', 'bootstrap_sd', 'positive', 'undefined_reason')
SHARDS = ('deterministic',) + tuple('random_%02d_%02d' % (i, i + 10) for i in range(0, 99, 11))


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


def require_fields(value, expected, label):
    if any(type(value.get(k)) is not type(v) or value[k] != v for k, v in expected.items()):
        raise ValueError(label)


def validate_report(report, *, expected_task, expected_node):
    """Check publication consistency, not re-run inference or independently read arrays."""
    require_fields(report, dict(schema=SCHEMA, state=STATE, scheduler_task_id=expected_task,
        node=expected_node, uid=1004, gid=1008, primary_daily_task='t30919', contrasts=176,
        candidate_inferential_coordinates=140, structural_zero_contrasts=14, unavailable_contrasts=22,
        replicates=9999, replicate_ids_complete_unique=True, seed=20261109,
        quarter_day_counts=[90, 91, 92, 92], block_days=[28, 21, 21, 35], critical_order_one_based=9500,
        one_common_draw_per_replicate=True, estimand='control_minus_primary_hourly_MSE_in_(ug/m3)^2',
        raw_truth_read=False, prediction_recomputed=False, replicate_arrays_written=False,
        daily_statistics_recomputed=False, future_read=False, budget_or_deployment_selected=False),
        'publication identity, frozen settings or data scope differs')
    require_fields(report['axes'], dict(cases=list(CASES), budgets=BUDGETS,
        controls=list(CONTROLS), views=list(VIEWS)), 'fixed axes differ')
    if report.get('interval_columns') != list(COLUMNS):
        raise ValueError('interval columns differ')
    closure = report['closure']
    require_fields(closure, dict(ledger_coordinates=2266, available_coordinates=2255,
        maximum_budget_aliases=203, random_realizations_per_case=99, scoring_blocks=20,
        primary_columns_reused=44, available_view_columns=4510, counts_match_accepted_primary=True,
        direct_alias_owners_closed=True, point_totals_close=True), 'full panel closure differs')
    statuses = ('computed', 'primary_reuse', 'exact_set_alias', 'unavailable')
    counts = closure['status_counts']
    if (set(counts) != set(statuses) or any(type(v) is not int or v < 0 for v in counts.values())
            or sum(counts.values()) != 2266 or counts['primary_reuse'] != 22 or counts['unavailable'] != 11
            or counts['computed'] > 2030 or counts['exact_set_alias'] < 203):
        raise ValueError('full panel status counts differ')
    group_counts = closure['group_status_counts']
    if set(group_counts) != {case + '/' + shard for case in CASES for shard in SHARDS}:
        raise ValueError('original 20 scoring blocks are not complete')
    for key, own in group_counts.items():
        if (set(own) != set(statuses) or any(type(v) is not int or v < 0 for v in own.values())
                or sum(own.values()) != (44 if key.endswith('/deterministic') else 121)):
            raise ValueError('original group counts differ')
    if any(sum(own[s] for own in group_counts.values()) != counts[s] for s in statuses):
        raise ValueError('group counts do not close full panel')

    rows = report['interval_rows']
    if type(rows) is not list or len(rows) != 176:
        raise ValueError('all 176 contrasts required')
    expected = {(ci, bi, co, vi) for ci in range(2) for bi in range(11) for co in range(4) for vi in range(2)}
    critical = report['joint_critical_value']
    if critical is not None and (not finite(critical) or critical < 0):
        raise ValueError('joint critical value must be nonnegative or undefined')
    decoded = {}; status_counts = dict(paired=0, identical_retained_set=0, unavailable=0)
    defined = positive = 0
    for row in rows:
        if type(row) is not list or len(row) != len(COLUMNS) or any(type(v) is not int for v in row[:4]):
            raise ValueError('compact row schema differs')
        key = tuple(row[:4])
        if key not in expected or key in decoded:
            raise ValueError('contrast coordinate missing, duplicated or outside frozen axes')
        ci, bi, co, vi = key
        status, advantage, lower, sd, is_positive, reason = row[4:]
        wanted = 'unavailable' if ci == 1 and co == 2 else ('identical_retained_set' if bi == 10 else 'paired')
        if status != wanted or type(is_positive) is not bool:
            raise ValueError('contrast structural role or positive flag differs')
        status_counts[status] += 1
        if status == 'unavailable':
            if any(v is not None for v in (advantage, lower, sd, reason)) or is_positive:
                raise ValueError('unavailable control has a numerical estimate')
        elif status == 'identical_retained_set':
            if (not finite(advantage) or not finite(lower) or advantage != 0 or lower != 0
                    or sd is not None or reason is not None or is_positive):
                raise ValueError('identical-set structural zero is not preserved')
        elif reason is None:
            if not all(finite(v) for v in (advantage, lower, sd)) or sd <= 0 or critical is None:
                raise ValueError('defined paired interval has invalid estimate or scale')
            reconstructed = advantage - critical * sd
            tolerance = 4 * max(math.ulp(advantage), math.ulp(critical * sd), math.ulp(reconstructed))
            if abs(lower - reconstructed) > tolerance:
                raise ValueError('lower bound is not advantage minus critical times SD')
            if is_positive != (lower > 0):
                raise ValueError('published positive flag differs from its frozen zero test')
            defined += 1
        else:
            if (reason != 'undefined_draw_or_nonpositive_sd' or lower is not None or sd is not None
                    or is_positive or (advantage is not None and not finite(advantage))):
                raise ValueError('undefined paired interval is not preserved')
        positive += int(is_positive)
        decoded[key] = row[4:]
    if set(decoded) != expected or status_counts != dict(paired=140, identical_retained_set=14, unavailable=22):
        raise ValueError('176-row inferential family does not close')
    if (type(report['inferential_coordinates']) is not int or report['inferential_coordinates'] != defined
            or type(report['positive_simultaneous_bounds']) is not int or report['positive_simultaneous_bounds'] != positive
            or (critical is None) != (defined == 0)):
        raise ValueError('published inferential totals do not match rows')
    groups = {}
    for ci, case in enumerate(CASES):
        for vi, view in enumerate(VIEWS):
            for co, control in enumerate(CONTROLS):
                groups[case + '/' + view + '/' + control] = dict(budgets=BUDGETS[case],
                    rows=[decoded[(ci, bi, co, vi)] for bi in range(11)])
    return dict(state='EPA_FULL_INFERENCE_PUBLICATION_LOCALLY_VALIDATED', task_id=expected_task,
        node=expected_node, contrasts=176, status_counts=status_counts, inferential_coordinates=defined,
        joint_critical_value=critical, summary_columns=list(SUMMARY_COLUMNS), groups=groups,
        future_read=False, budget_or_deployment_selected=False, inference_recomputed=False,
        original_arrays_read=False, independent_replicate_or_input_revalidation=False)


def read_report(path, *, expected_task, expected_node):
    path = Path(path)
    if not 0 < path.stat().st_size <= 32768:
        raise ValueError('original publication absent or exceeds 32KiB bound')
    return validate_report(json.loads(path.read_text(encoding='utf-8')),
        expected_task=expected_task, expected_node=expected_node)
