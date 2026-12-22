"""One new publication-only delta; no old worker contracts or real inputs."""
import json
import unittest
from unittest.mock import patch

from scripts.revision import stage2_three_mature_retained_service_20261112_r1 as worker
from tests import test_stage2_three_mature_retained_service_20261112_r1 as service_fixtures


class CompactSummary(unittest.TestCase):
    def test_keep_scientific_statistics_and_apply_compaction_in_actual_publisher(self):
        full = dict(all_network=dict(target_observation_count=1326638,
            prediction_on_observed_count=1326638, prediction_coverage_given_observed_truth=1.,
            requested_target_count=1497888, sum_squared_error=123456789.01234567,
            matched_reference_sum_squared_error=234567890.12345678,
            matched_reference_rmse_original=13.297296936253632,
            rmse_original=9.646093622230366, mae_original=7.123456789012345,
            skill=.4736842105263158, skill_undefined_reason=None))
        before = json.dumps(full, sort_keys=True)
        compact = worker.summary_views(full)
        self.assertEqual(json.dumps(full, sort_keys=True), before)
        self.assertEqual(set(full['all_network']) - set(compact['all_network']),
            {'requested_target_count', 'prediction_on_observed_count', 'matched_reference_rmse_original'})
        self.assertTrue(all(compact['all_network'][k] == v for k, v in full['all_network'].items() if k in compact['all_network']))
        self.assertLess(len(json.dumps(compact)), len(json.dumps(full)))
        original = worker.summary_views
        with patch.object(worker, 'summary_views', wraps=original) as summarize:
            # Exercise the existing synthetic full path only as this changed publisher's delta.
            fixture = service_fixtures.NewServiceContracts('test_full_metadata_loader_to_shared_kernel_and_publication')
            fixture.test_full_metadata_loader_to_shared_kernel_and_publication()
            self.assertGreater(summarize.call_count, 0)


if __name__ == '__main__':
    unittest.main()
