import importlib.util
from pathlib import Path
import unittest

import numpy as np

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/stage2_epa_88101_paired_inference_math_20261110_r1.py"
SPEC = importlib.util.spec_from_file_location("new_epa_inference_math", SOURCE)
math = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(math)


class CommonInferenceTests(unittest.TestCase):
    def test_common_draw_calendar_and_seed(self):
        first = math.day_indices(7)
        np.testing.assert_array_equal(first, math.day_indices(7))
        self.assertFalse(np.array_equal(first, math.day_indices(8)))
        offset = 0
        for n, block in zip(math.QUARTER_DAYS, math.BLOCK_DAYS):
            quarter = first[offset:offset+n] - offset
            self.assertTrue(np.all((quarter >= 0) & (quarter < n)))
            for start in range(0, n, block):
                chunk = quarter[start:start+block]
                np.testing.assert_array_equal(chunk, (chunk[0] + np.arange(len(chunk))) % n)
            offset += n
        self.assertEqual(offset, 365)

    def test_pooled_counts_and_common_columns(self):
        count = (np.arange(365) % 5 + 1.0)[:, None]
        model = (np.arange(365) + 1.0)[:, None]
        reference = model * 3
        ids, gains = math.paired_estimates(np.repeat(model, 2, axis=1), np.repeat(reference, 2, axis=1), np.repeat(count, 2, axis=1), [7, 2])
        for row, replicate_id in enumerate(ids):
            draw = math.day_indices(int(replicate_id))
            expected = (reference[draw].sum() - model[draw].sum()) / count[draw].sum()
            np.testing.assert_allclose(gains[row], [expected, expected], rtol=1e-14)

    def test_joint_order_statistic_and_undefined_preservation(self):
        model = np.zeros((365, 4)); reference = np.full((365, 4), 10.0); count = np.ones((365, 4))
        z = np.linspace(-1, 1, math.REPLICATES)
        estimates = np.column_stack((10+z, 10-2*z, np.full_like(z, 10), 10+z))
        estimates[123, 3] = np.nan
        ids = np.arange(math.REPLICATES)
        report = math.summarize(model, reference, count, [(ids[4000:], estimates[4000:]), (ids[:4000], estimates[:4000])])
        sd = estimates[:, :2].std(axis=0, ddof=1)
        maximum = ((estimates[:, :2]-10)/sd).max(axis=1)
        c = max(0, sorted(maximum)[9499])
        self.assertAlmostEqual(report['critical_value'], c)
        self.assertEqual(report['eligible_defined_coordinates'], 2)
        self.assertAlmostEqual(report['coordinates'][0]['simultaneous_lower'], 10-c*sd[0])
        self.assertEqual(report['coordinates'][2]['undefined_reason'], 'zero_or_nonfinite_bootstrap_sd')
        self.assertEqual(report['coordinates'][3]['undefined_reason'], 'nonfinite_gain_or_undefined_replicate')
        self.assertFalse(report['coordinates'][3]['positive_gain'])
        duplicate = ids.copy(); duplicate[-1] = 0
        with self.assertRaises(ValueError): math.summarize(model, reference, count, [(duplicate, estimates)])

    def test_nonmonotonic_and_unavailable_larger_budgets(self):
        view = lambda v: dict.fromkeys(math.VIEWS, v)
        self.assertEqual(math.minimum_sustained_budget([2, 4, 8], {2: view(1), 4: view(-1), 8: view(2)})['budget'], 8)
        self.assertEqual(math.minimum_sustained_budget([2, 4, 8], {2: view(1), 4: view(1), 8: view(None)})['status'], 'not_identified')
        self.assertEqual(math.minimum_sustained_budget([2, 4, 8], {2: view(1), 4: view(1), 8: view(2)})['budget'], 2)


if __name__ == '__main__': unittest.main()
