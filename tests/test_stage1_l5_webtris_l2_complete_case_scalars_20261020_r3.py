"""First ten-coordinate synthetic tests; no cache, original CSV or remote read."""
import copy
import json
from pathlib import Path
import unittest

from scripts.revision import merge_stage1_l5_webtris_l2_complete_case_scalars_once_20261020_r3 as merge

PREPARED = json.loads(Path(str(merge.dispatch.BASE) + '.prepared.json').read_text(encoding='utf-8'))


def fixture():
    config = copy.deepcopy(PREPARED['config'])
    targets = copy.deepcopy([target for target in PREPARED['targets'] if target['case'] == merge.CASE])
    item = config['cases'][merge.CASE]
    baseline = [dict(epsilon=str(eps), best_rho='0.99', best_subset='L1+L2+L3+L4',
                     scale_id=item['scale_id'], N=str(item['N']), T=str(item['T']),
                     spectral_contract=config['spectral_contract'], resolved='True', best_certified='True')
                for eps in config['epsilons']]
    records = []
    for index, target in enumerate(targets):
        count = len(target['subset'].split('+'))
        record = dict(schema=merge.dispatch.NAME, state='STATIC_L5_NATURAL_SHARD_CANDIDATE_PUBLISHED', target=target,
            scheduler_task_id='mock_l5_' + str(index), source_cache=item['cache'], N=item['N'], T=item['T'],
            n_modes_max=item['n_modes_max'], subset_size=count,
            baseline_reference=str(merge.dispatch.worker.SNAPSHOT / item['snapshot_baseline']),
            baseline_rows_reused_without_recomputation=baseline, spectral_contract=config['spectral_contract'],
            decomposition_count=1, epsilon_decompositions_shared=True, modes_returned=3200,
            total_full_lifted_energy=100000.0 * count,
            quality=dict(finite=True, ascending=True, maximum_relative_residual=1e-9,
                         gram_max_abs_error=1e-10, numerical_candidate=True),
            results=[dict(epsilon=eps, r_super=rank, k_star=rank / count,
                          rho=1 - rank / (item['N'] * count), resolved=True, cap_hit=False)
                     for eps, rank in zip(config['epsilons'], (2800, 2400, 2000, 1600))])
        for key in ('static_baseline_recomputed', 'new_hashes_computed', 'arrays_published',
                    'stage1b_or_stage2_science', 'scientific_acceptance', 'global_count_promotion'):
            record[key] = False
        records.append(record)
    return config, targets, records, baseline


class WebtrisL2ScalarMergeTests(unittest.TestCase):
    def test_complete_ten_coordinates_four_eps_preserve_negative_baseline_difference(self):
        config, targets, records, baseline = fixture()
        report = merge.converge_case(config, targets, records, baseline)
        self.assertEqual(report['coordinates'], 10)
        self.assertEqual(len(report['summaries']), 4)
        self.assertEqual(report['node_signal_full_energy'], 100000.0)
        self.assertFalse(report['scientific_acceptance'])
        self.assertFalse(report['global_count_promotion'])
        self.assertFalse(report['other_cases_merged'])
        self.assertFalse(report['all_33_scope_claimed'])
        for summary in report['summaries']:
            self.assertEqual(summary['natural_coordinates'], 10)
            self.assertEqual(summary['quality_pass_coordinates'], 10)
            self.assertEqual(summary['resolved_quality_pass_coordinates'], 10)
            self.assertTrue(summary['all_L5_coordinates_numerically_resolved'])
            self.assertLess(summary['L5_delta_rho_vs_accepted_static'], 0)
            self.assertEqual(summary['best_including_accepted_static_rho'], .99)

    def test_all_unresolved_caps_are_upper_bounds_and_static_incumbent_controls_certification(self):
        config, targets, records, baseline = fixture()
        item = config['cases'][merge.CASE]
        for record in records:
            count = record['subset_size']
            for point in record['results']:
                point.update(r_super=3200, k_star=3200 / count, rho=1 - 3200 / (item['N'] * count),
                             resolved=False, cap_hit=True)
        report = merge.converge_case(config, targets, records, baseline)
        upper = 1 - 3200 / (item['N'] * 5)
        for summary in report['summaries']:
            self.assertIsNone(summary['best_resolved_L5'])
            self.assertIsNone(summary['L5_delta_rho_vs_accepted_static'])
            self.assertEqual(len(summary['unresolved_quality_pass_keys']), 10)
            self.assertAlmostEqual(summary['maximum_valid_unresolved_rho_upper_bound'], upper)
            self.assertTrue(summary['best_including_accepted_static_certified_by_original_upper_bound_rule'])
            self.assertFalse(summary['all_L5_coordinates_numerically_resolved'])
        for row in baseline:
            row['best_rho'] = '0.0'
        adverse = merge.converge_case(config, targets, records, baseline)
        self.assertTrue(all(not row['best_including_accepted_static_certified_by_original_upper_bound_rule']
                            for row in adverse['summaries']))

    def test_quality_failure_is_retained_and_prevents_certification(self):
        config, targets, records, baseline = fixture()
        records[0]['quality'].update(maximum_relative_residual=2e-7, numerical_candidate=False)
        report = merge.converge_case(config, targets, records, baseline)
        self.assertEqual(report['numerical_quality_failed_keys'], [targets[0]['key']])
        for summary in report['summaries']:
            self.assertEqual(summary['failed_quality_keys'], [targets[0]['key']])
            self.assertEqual(summary['quality_pass_coordinates'], 9)
            self.assertFalse(summary['best_including_accepted_static_certified_by_original_upper_bound_rule'])
            self.assertFalse(summary['all_L5_coordinates_numerically_resolved'])

    def test_missing_or_duplicate_coordinate_rank_scalar_and_denominator_mismatch_stop(self):
        config, targets, records, baseline = fixture()
        with self.assertRaisesRegex(ValueError, 'ten WebTRIS L2 coordinates'):
            merge.converge_case(config, targets[:-1], records[:-1], baseline)
        duplicate = copy.deepcopy(targets)
        duplicate[-1] = duplicate[0]
        with self.assertRaisesRegex(ValueError, 'ten WebTRIS L2 coordinates'):
            merge.converge_case(config, duplicate, records, baseline)
        records[0]['results'][0]['rho'] += .01
        with self.assertRaisesRegex(ValueError, 'dimension/resolution scalars'):
            merge.converge_case(config, targets, records, baseline)
        records[0]['results'][0]['rho'] -= .01
        records[-1]['total_full_lifted_energy'] *= 2
        with self.assertRaisesRegex(ValueError, 'same full node-signal denominator'):
            merge.converge_case(config, targets, records, baseline)


if __name__ == '__main__':
    unittest.main()
