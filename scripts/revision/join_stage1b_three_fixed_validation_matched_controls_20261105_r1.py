"""Unique three-case join of accepted scalar records, never original arrays."""
import json
from pathlib import Path

LOCAL = Path(__file__).resolve().parents[2]
OLD = 'stage1b_three_fixed_validation_matched_controls_20261105_r1'
WEB = 'stage1b_webtris_fixed_validation_matched_controls_20261105_r2'
NAME = 'stage1b_three_fixed_validation_matched_controls_join_20261105_r1'
BINDINGS = (
    ('eea_l0', 't28741', 146, 103, OLD + '_eea_l0_main_acceptance.json'),
    ('webtris_l0', 't28793', 743, 123, WEB + '_main_acceptance.json'),
    ('tamu_load_l0', 't28743', 1125, 951, OLD + '_tamu_load_l0_main_acceptance.json'),
)


def read(name):
    return json.loads((LOCAL / 'logs' / name).read_text(encoding='utf-8'))


def main():
    if Path.cwd().resolve() != LOCAL.resolve():
        raise RuntimeError('canonical project cwd required')
    old_ref = OLD + '_two_successes_independent_scientific_acceptance.json'
    web_ref = WEB + '_independent_scientific_acceptance.json'
    old, web = read(old_ref), read(web_ref)
    if (old.get('independent'), web.get('independent')) != (
            'PASS_TWO_SUCCESSFUL_FIXED_VALIDATION_CONTROLS_ONLY',
            'PASS_WEBTRIS_R2_FIXED_VALIDATION_CONTROLS_ONLY'):
        raise ValueError('each original independent limited acceptance is required')
    aliases = dict(physical_fraction='geographic_fraction', physical_delta='delta_geographic',
                   random_delta='delta_random')
    independent = {}
    for source, rows in ((old_ref, old['rows']), (web_ref, web['rows'])):
        for row in rows:
            case = row['case']
            if case in independent:
                raise ValueError('duplicate accepted case')
            independent[case] = (source, row)
    if set(independent) != {row[0] for row in BINDINGS}:
        raise ValueError('accepted case set is not the fixed three')
    rows = []
    for case, task, n, k, main_ref in BINDINGS:
        accepted = read(main_ref)
        expected = ('PASS_WEBTRIS_R2_FIXED_VALIDATION_CONTROLS_ONLY' if case == 'webtris_l0'
                    else 'PASS_FIXED_VALIDATION_CONTROLS_WITHIN_SELECTED_CASES_ONLY')
        if accepted.get('main') != expected or len(accepted['rows']) != 1:
            raise ValueError('one original main acceptance per case required')
        row = accepted['rows'][0]
        source, other = independent[case]
        if tuple(row[key] for key in ('case', 'task_id', 'N', 'K')) != (case, task, n, k):
            raise ValueError('accepted task/cohort/bandwidth differs')
        if tuple(other[key] for key in ('case', 'task_id', 'N', 'K')) != (case, task, n, k):
            raise ValueError('independent task/cohort/bandwidth differs')
        for key in ('main_fraction', 'physical_fraction', 'physical_delta', 'random_mean', 'random_delta'):
            other_key = aliases.get(key, key) if source == old_ref else key
            if row[key] != other[other_key]:
                raise ValueError('main and independent accepted scalar differ: ' + key)
        rows.append(dict(row, main_acceptance='logs/' + main_ref,
                         independent_acceptance='logs/' + source,
                         original95pct_point_condition_met=row['main_fraction'] >= .95))
    if len({row['task_id'] for row in rows}) != 3:
        raise ValueError('task consumed more than once')
    report = dict(state='THREE_UNIQUE_FIXED_VALIDATION_CONTROLS_ACCEPTED_ONLY', rows=rows,
        case_count=3, random_coordinates_per_case=99, failed_t28742_excluded_from_success_join=True,
        existing_accepted_originals_or_scientific_calculations_repeated=False,
        own_energy_denominators_pooled=False, network_replication_or_formal_p_value_claimed=False,
        reconstruction_service_or_sensor_number_selected=False, formal_stage2_count_changed=False)
    with (LOCAL / 'logs' / (NAME + '.json')).open('x', encoding='utf-8') as stream:
        json.dump(report, stream, sort_keys=True, allow_nan=False); stream.write('\n')
    print(json.dumps(report, sort_keys=True)); return 0


if __name__ == '__main__':
    raise SystemExit(main())
