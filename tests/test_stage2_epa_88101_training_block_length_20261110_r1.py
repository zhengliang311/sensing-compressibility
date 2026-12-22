"""New in-memory diagnostic contracts; no server, predictions or science reruns."""
import math
import unittest

import numpy as np

from scripts.revision import stage2_epa_88101_training_block_length_20261110_r1 as worker


class TrainingBlockLengthContracts(unittest.TestCase):
    def test_author_common_trim_circular_formula_and_lag_origin(self):
        # Direct scalar covariance arithmetic is independent of the production
        # matrix formulation and catches full-series/n or mhat=0 substitutions.
        x = np.array([math.sin(i * 1.7) + .31 * math.cos(i * .2) + .003 * i for i in range(91)])
        n, mmax, kn = len(x), 15, 5
        critical = 2 * math.sqrt(math.log10(n) / n)
        def scalar_cov(a, b):
            ma, mb = sum(a) / len(a), sum(b) / len(b)
            return sum((u - ma) * (v - mb) for u, v in zip(a, b)) / (len(a) - 1)
        ac = []
        for lag in range(1, mmax + 1):
            a, b = x[mmax:], x[mmax - lag:n - lag]
            ac.append(scalar_cov(a, b) / math.sqrt(scalar_cov(a, a) * scalar_cov(b, b)))
        windows = [i + 1 for i in range(mmax - kn + 1) if all(abs(v) < critical for v in ac[i:i + kn])]
        mhat = windows[0] if windows else max(i + 1 for i, v in enumerate(ac) if abs(v) > critical)
        bandwidth = min(2 * mhat, mmax)
        cov = [scalar_cov(x[bandwidth:], x[bandwidth - lag:n - lag]) for lag in range(bandwidth + 1)]
        weights = [1. if lag / bandwidth < .5 else 2 * (1 - lag / bandwidth) for lag in range(bandwidth + 1)]
        g = 2 * sum(weights[k] * k * cov[k] for k in range(1, bandwidth + 1))
        lr = cov[0] + 2 * sum(weights[k] * cov[k] for k in range(1, bandwidth + 1))
        expected = (2 * g**2 / ((4 / 3) * lr**2))**(1 / 3) * n**(1 / 3)
        result = worker.circular_block_length(x)
        self.assertEqual((result["status"], result["mhat"], result["M"]), ("ok", mhat, bandwidth))
        self.assertAlmostEqual(result["unclipped_cb_days"], expected, places=11)
        self.assertAlmostEqual(result["cb_days"], min(expected, 29), places=11)
        isolated = np.zeros(90); isolated[45] = 1.
        first_window = worker.circular_block_length(isolated)
        self.assertEqual((first_window["status"], first_window["mhat"], first_window["M"]), ("ok", 1, 2))

    def test_original_unit_mean_zero_day_and_leap_calendar_are_preserved(self):
        ticks = np.arange(np.datetime64("2020-02-28T00", "h"), np.datetime64("2020-03-02T00", "h"),
            np.timedelta64(1, "h")).astype("datetime64[us]").astype(np.int64)
        raw = np.tile(np.array([-2., 10.]), (72, 1))
        raw[24:48] = np.nan
        mask = np.isfinite(raw)
        days, sse, count = worker.daily_raw_statistics(raw, mask, np.array([1., 8.]), ticks, [0, 1])
        self.assertEqual(days.astype(str).tolist(), ["2020-02-28", "2020-02-29", "2020-03-01"])
        np.testing.assert_array_equal(count, [48, 0, 48])
        np.testing.assert_array_equal(sse, [312., 0., 312.])
        sentinel_days, sentinel_sse, sentinel_count = worker.daily_raw_statistics(raw, mask, np.array([1., 8.]), ticks, [1])
        np.testing.assert_array_equal(sentinel_days, days)
        np.testing.assert_array_equal(sentinel_sse, [96., 0., 96.])
        np.testing.assert_array_equal(sentinel_count, [24, 0, 24])

    def test_constant_and_nonconstant_but_trimmed_undefined_are_not_fabricated(self):
        self.assertEqual(worker.circular_block_length(np.ones(90))["status"], "constant")
        x = np.zeros(90); x[0] = 1.
        result = worker.circular_block_length(x)
        self.assertEqual(result["status"], "undefined_trimmed_correlation")
        self.assertIsNone(result["cb_days"])

    def test_exact_joint_maximum_and_loss_requirement(self):
        records = []
        for c in worker.CASES:
            for v in worker.VIEWS:
                for y in worker.YEARS:
                    for q in worker.QUARTERS:
                        for p in ("loss", "count"):
                            records.append(dict(case=c, view=v, year=y, quarter=q, proxy=p,
                                status="ok", projected_2022_days=7.01 if q == 1 else 1., author_Bmax_applied=False))
        output = worker.select_quarter_lengths(records)
        self.assertEqual([r["block_days"] for r in output], [14, 7, 7, 7])
        for r in records:
            if r["quarter"] == 2 and r["proxy"] == "loss":
                r.update(status="constant", projected_2022_days=None)
        self.assertEqual(worker.select_quarter_lengths(records)[1]["reason"], "no_nonconstant_loss_proxy")
        with self.assertRaisesRegex(ValueError, "128 unique"):
            worker.select_quarter_lengths(records[:-1])

    def test_full_training_only_case_and_no_future_calendar(self):
        ticks = np.arange(np.datetime64("2018-01-01T00", "h"), np.datetime64("2022-01-01T00", "h"),
            np.timedelta64(1, "h")).astype("datetime64[us]").astype(np.int64)
        hourly = np.arange(len(ticks), dtype=np.float64)
        raw = np.column_stack((1. + np.sin(hourly / 24), 3. + np.cos(hourly / 30)))
        raw[24:48] = np.nan
        records = worker.diagnose_case(worker.CASES[0], raw, np.isfinite(raw), np.array([1., 3.]), ticks, [1])
        self.assertEqual(len(records), 64)
        q1 = [r for r in records if r["view"] == "all_network" and r["quarter"] == 1 and r["proxy"] == "loss"]
        self.assertEqual([r["n_days"] for r in q1], [90, 90, 91, 90])
        self.assertEqual(q1[0]["zero_count_days"], 1)
        with self.assertRaisesRegex(ValueError, "exactly2018-2021"):
            worker.diagnose_case(worker.CASES[0], raw, np.isfinite(raw), np.array([1., 3.]), ticks + 86400000000, [1])


if __name__ == "__main__":
    unittest.main()
