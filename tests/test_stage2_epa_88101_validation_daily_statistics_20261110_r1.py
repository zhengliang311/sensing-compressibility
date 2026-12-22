"""First new synthetic daily-stat tests; no accepted data or remote execution."""
import copy
import json
import shlex
import unittest

import numpy as np

from scripts.revision import stage2_epa_88101_validation_daily_statistics_20261110_r1 as daily
from scripts.revision import prepare_submit_stage2_epa_validation_daily_statistics_once_20261110_r1 as control


class DailyStatistics(unittest.TestCase):
    def test_matched_retained_truth_counts_and_empty_day(self):
        truth = np.full((48, 3), np.nan)
        truth[:24] = [5., 2., -3.]; truth[0, 0] = np.nan
        mask = np.isfinite(truth); prediction = np.tile([999., 3., -1.], (48, 1))
        stats = daily.daily_statistics(truth, prediction, mask, np.zeros(3), np.array([0]), np.arange(3))
        np.testing.assert_array_equal(stats[0], [120., 0.])
        np.testing.assert_array_equal(stats[1], [312., 0.])
        np.testing.assert_array_equal(stats[2], [71, 0])
        sentinel = daily.daily_statistics(truth, prediction, mask, np.zeros(3), np.array([0]), np.array([2]))
        np.testing.assert_array_equal(sentinel[0], [96., 0.])
        np.testing.assert_array_equal(sentinel[1], [216., 0.])
        np.testing.assert_array_equal(sentinel[2], [24, 0])

    def test_hourly_losses_not_daily_mean_and_no18hour_filter(self):
        truth = np.zeros((24,2)); mask = np.zeros_like(truth, dtype=bool); mask[:2,1] = True
        prediction = np.zeros_like(truth); prediction[:2,1] = [1., -1.]
        sse, reference, count = daily.daily_statistics(truth, prediction, mask, np.ones(2), np.array([0]), np.array([1]))
        self.assertEqual(float(sse[0]), 2.)
        self.assertEqual(float(reference[0]), 2.)
        self.assertEqual(int(count[0]), 2)

    def test_missing_prediction_fails_even_at_a_retained_observation(self):
        truth = np.zeros((24,2)); prediction = truth.copy(); prediction[0,0] = np.nan
        with self.assertRaisesRegex(ValueError, "coverage"):
            daily.daily_statistics(truth, prediction, np.ones_like(truth, dtype=bool), np.zeros(2), np.array([0]), np.arange(2))

    def test_closure_uses_pooled_sse_and_exact_count(self):
        values = (np.array([1.,9.]), np.array([4.,16.]), np.array([1,3], dtype=np.int64))
        accepted = dict(sum_squared_error=10., matched_reference_sum_squared_error=20., target_observation_count=4)
        self.assertEqual(daily.close_totals(values, accepted), [0.,0.])
        for field, value in (("sum_squared_error", 11.), ("matched_reference_sum_squared_error", 21.), ("target_observation_count", 5)):
            with self.assertRaises(ValueError): daily.close_totals(values, dict(accepted, **{field:value}))

    def test_exact132_ledger_and365_by88_column_pack(self):
        ledger, series = [], []
        for case in daily.CASES:
            for method in daily.METHODS:
                for k in daily.BUDGETS[case]:
                    for view in daily.VIEWS:
                        missing = method == "strict_bandlimited"; index = None if missing else len(series)
                        ledger.append([case,method,k,view,"unavailable" if missing else "available",index,"t1",["not_identifiable"] if missing else None,None])
                        if not missing: series.append((np.full(365,float(index)), np.ones(365), np.ones(365,dtype=np.int64)))
        daily.validate_ledger(ledger)
        packed = daily.pack_arrays(series)
        self.assertEqual(packed["model_sse"].shape, (365,88))
        np.testing.assert_array_equal(packed["model_sse"][0], np.arange(88))
        self.assertEqual(packed["valid_count"].dtype, np.int64)
        self.assertEqual(packed["day_start_us"][-1], np.datetime64("2022-12-31","us").astype(np.int64))
        for bad in (ledger[:-1], ledger + [ledger[0]], [ledger[1], *ledger[1:]]):
            with self.assertRaises(ValueError): daily.validate_ledger(bad)
        with self.assertRaises(ValueError): daily.pack_arrays(series[:-1])


class DailyDispatch(unittest.TestCase):
    def test_minimal_fixed_sources_configuration_and_bundle(self):
        sources = control.inputs(daily)
        self.assertEqual(len(sources), 78)
        self.assertEqual(len({r["path"] for r in sources.values()}), 78)
        self.assertEqual(sum(r["path"].endswith("prediction_original.npy") for r in sources.values()), 44)
        self.assertTrue(all(not any(x in r["path"] for x in ("covariance.npy", "validation_model_coordinate_z", "train_pm25", "2023", "2024")) for r in sources.values()))
        self.assertEqual(control.read("configs/" + daily.NAME + ".json"), daily.binding_definition())
        wire, inventory = control.members()
        self.assertEqual([r["name"] for r in inventory], [daily.NAME + ".py", daily.NAME + ".json"])
        self.assertEqual(len(json.loads(wire)), 2)

    def test_one_new_small_job_without_bootstrap_or_reprediction(self):
        item = control.descriptor("node003"); argv = shlex.split(item["command"])
        self.assertEqual(argv[:3], ["timeout", "3600s", "env"])
        self.assertEqual(argv[-4:], [daily.PYTHON.as_posix(), "-B", (daily.SNAPSHOT / (daily.NAME + ".py")).as_posix(), "--write"])
        self.assertEqual((item["cpu_cores"],item["ram_mib"],item["max_auto_retry"],item["result_sync"]), (1,4096,0,False))
        self.assertEqual(control.task_binding(item)["allowed_nodes"], ["node003"])
        self.assertNotIn("\\", item["command"])
        with self.assertRaises(ValueError): control.descriptor("cpu1")


if __name__ == "__main__": unittest.main()
