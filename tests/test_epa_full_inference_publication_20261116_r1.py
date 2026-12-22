"""Synthetic original compact-publication contracts; no scientific inputs."""
import copy
import unittest

from scripts.revision import stage2_epa_matched_placement_full_inference_20261116_r1 as producer
from scripts.revision import validate_epa_matched_placement_full_inference_publication_20261116_r1 as validate


def fixture():
    estimates = []
    for ci, case in enumerate(producer.CASES):
        for bi, budget in enumerate(producer.BUDGETS[case]):
            for co, control in enumerate(producer.CONTROLS):
                for vi, view in enumerate(producer.VIEWS):
                    row = dict(case=case, budget=budget, control=control, view=view)
                    if ci == 1 and co == 2:
                        row.update(status='unavailable', mse_advantage=None, simultaneous_lower=None, positive=False)
                    elif bi == 10:
                        row.update(status='identical_retained_set', mse_advantage=0., simultaneous_lower=0., positive=False)
                    else:
                        advantage = (bi - co + vi + 1) * .25
                        sd = .1 + .01 * bi
                        lower = advantage - 2.5 * sd
                        row.update(status='paired', mse_advantage=advantage, simultaneous_lower=lower,
                            bootstrap_sd=sd, positive=lower > 0, undefined_reason=None)
                    estimates.append(row)
    groups = {}
    for ci, case in enumerate(producer.CASES):
        for shard in producer.SHARDS:
            values = (30, 11, 3, 0) if ci == 0 else (20, 11, 2, 11)
            if shard != 'deterministic':
                values = (110, 0, 11, 0)
            groups[case + '/' + shard] = dict(zip(('computed', 'primary_reuse', 'exact_set_alias', 'unavailable'), values))
    closure = dict(ledger_coordinates=2266, available_coordinates=2255,
        status_counts={k:sum(g[k] for g in groups.values()) for k in next(iter(groups.values()))},
        maximum_budget_aliases=203, random_realizations_per_case=99, scoring_blocks=20,
        primary_columns_reused=44, available_view_columns=4510, counts_match_accepted_primary=True,
        direct_alias_owners_closed=True, point_totals_close=True, group_status_counts=groups)
    return producer.compact_report('t40001', 'node003',
        dict(estimates=estimates, inferential_coordinates=140, joint_critical_value=2.5), closure)


class FullPublicationContracts(unittest.TestCase):
    def call(self, report):
        return validate.validate_report(report, expected_task='t40001', expected_node='node003')

    def test_actual_compact_producer_176_rows_and_grouped_full_budget_summary(self):
        report = fixture()
        result = self.call(report)
        self.assertEqual(result['status_counts'], dict(paired=140, identical_retained_set=14, unavailable=22))
        self.assertEqual(result['inferential_coordinates'], 140)
        self.assertEqual(len(result['groups']), 16)
        self.assertEqual(sum(len(g['rows']) for g in result['groups'].values()), 176)
        self.assertNotIn('positive_simultaneous_bounds', result)
        self.assertFalse(result['budget_or_deployment_selected'])
        self.assertFalse(result['original_arrays_read'])
        self.assertEqual(result['groups']['L2__full_training/fixed_sentinel/physical_only_QR']['rows'],
            [['unavailable', None, None, None, False, None]] * 11)

    def test_missing_duplicate_and_wrong_structural_roles_are_rejected(self):
        report = fixture(); report['interval_rows'].pop()
        with self.assertRaisesRegex(ValueError, '176'): self.call(report)
        report = fixture(); report['interval_rows'][-1] = copy.deepcopy(report['interval_rows'][0])
        with self.assertRaisesRegex(ValueError, 'duplicated'): self.call(report)
        report = fixture(); row = next(r for r in report['interval_rows'] if r[4] == 'identical_retained_set')
        row[5] = .001
        with self.assertRaisesRegex(ValueError, 'structural zero'): self.call(report)
        report = fixture(); row = next(r for r in report['interval_rows'] if r[4] == 'unavailable'); row[6] = 0.
        with self.assertRaisesRegex(ValueError, 'unavailable control'): self.call(report)

    def test_lower_bound_sign_scale_and_published_positive_flag(self):
        report = fixture(); row = report['interval_rows'][0]
        row[6] = row[5] + report['joint_critical_value'] * row[7]
        with self.assertRaisesRegex(ValueError, 'minus critical'): self.call(report)
        report = fixture(); report['interval_rows'][0][7] = 0.
        with self.assertRaisesRegex(ValueError, 'invalid estimate or scale'): self.call(report)
        report = fixture(); report['interval_rows'][0][8] = not report['interval_rows'][0][8]
        with self.assertRaisesRegex(ValueError, 'positive flag'): self.call(report)
        report = fixture(); report['joint_critical_value'] = -2.5
        with self.assertRaisesRegex(ValueError, 'nonnegative'): self.call(report)

    def test_defined_and_undefined_candidate_counts_remain_distinct(self):
        report = fixture(); row = next(r for r in report['interval_rows'] if r[4] == 'paired' and r[8])
        row[6:] = [None, None, False, 'undefined_draw_or_nonpositive_sd']
        report['inferential_coordinates'] = 139; report['positive_simultaneous_bounds'] -= 1
        self.assertEqual(self.call(report)['inferential_coordinates'], 139)
        row[7] = 0.
        with self.assertRaisesRegex(ValueError, 'undefined paired'): self.call(report)

    def test_frozen_settings_scope_identity_and_panel_totals_are_required(self):
        for field, value in (('seed', 20261110), ('replicates', 9998), ('future_read', True),
                ('budget_or_deployment_selected', True), ('scheduler_task_id', 't40002')):
            report = fixture(); report[field] = value
            with self.assertRaisesRegex(ValueError, 'frozen settings or data scope'): self.call(report)
        report = fixture(); report['closure']['group_status_counts']['L1__full_training/random_88_98']['computed'] -= 1
        with self.assertRaisesRegex(ValueError, 'group counts differ'): self.call(report)
        report = fixture(); report['positive_simultaneous_bounds'] += 1
        with self.assertRaisesRegex(ValueError, 'totals'): self.call(report)


if __name__ == '__main__': unittest.main()
