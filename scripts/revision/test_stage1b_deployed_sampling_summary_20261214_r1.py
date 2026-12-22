"""Synthetic mask and saved scalar points only."""
import json
import unittest

import numpy as np
import stage1b_deployed_sampling_summary_20261214_r1 as audit


def fixture():
    mask = np.array([[1, 0, 1, 1], [0, 1, 1, 1], [1, 0, 1, 0],
                     [1, 1, 0, 1], [0, 0, 1, 1], [1, 1, 1, 0]], dtype=bool)
    deployed = np.array([2, 0, 1, 3], dtype=np.int64)

    def pattern(rows, origin, sigma, times):
        return dict(physical_row_positions=rows, origin=origin, times_by_budget=times,
                    exact_metrics=dict(sensor_count=len(rows), K=2, sigma_min_column_rank=sigma,
                                       sigma_max=1., strict_numerical_gate_passed=sigma > 0))

    details = [pattern([0, 2], "static", .5, {"2": [0, 2, 5], "3": [0, 2]}),
               pattern([1, 2], "pattern", .5, {"3": [1]}),
               pattern([0, 1], "new", 0., {"3": [3]}),
               pattern([0, 1, 2], "new", .5, {"3": [5]})]
    fields = ("budget", "below_K", "passed", "numerical_hold", "reused", "new",
              "min_sigma_among_count_sufficient", "valid_retained")
    summaries = [dict(zip(fields, values)) for values in
                 [(1, 6, 0, 0, 0, 0, None, 5), (2, 3, 3, 0, 3, 0, .5, 9),
                  (3, 1, 4, 1, 3, 2, 0., 12)]]
    return summaries, details, mask, deployed, 2


class SamplingSummary(unittest.TestCase):
    def test_occurrences_vs_unique_decompositions(self):
        args = fixture()
        report = audit.summarize(*args, np=np)
        self.assertEqual(json.loads(json.dumps(report, allow_nan=False)),
                         dict(by_budget=args[0], unique_patterns=4, new_svd_count=2))

    def test_equal_cardinality_does_not_authorize_swapping_times(self):
        args = fixture()
        args[1][1]["times_by_budget"]["3"] = [3]
        args[1][2]["times_by_budget"]["3"] = [1]
        with self.assertRaises(ValueError):
            audit.summarize(*args, np=np)

    def test_duplicate_time_hiding_omission_and_split_pattern(self):
        args = fixture()
        args[1][0]["times_by_budget"]["2"] = [0, 0, 5]
        with self.assertRaises(ValueError):
            audit.summarize(*args, np=np)
        args = fixture()
        first = args[1][0]
        args[1].append(dict(first, times_by_budget={"3": first["times_by_budget"].pop("3")}))
        with self.assertRaises(ValueError):
            audit.summarize(*args, np=np)

    def test_rejects_discrepant_totals_and_gate(self):
        for field, value in (("valid_retained", 10), ("min_sigma_among_count_sufficient", .6),
                             ("reused", 1), ("below_K", 4)):
            with self.subTest(field=field):
                args = fixture()
                args[0][1][field] = value
                with self.assertRaises(ValueError):
                    audit.summarize(*args, np=np)
        args = fixture()
        args[1][1]["exact_metrics"]["sigma_min_column_rank"] = 5e-11
        with self.assertRaises(ValueError):
            audit.summarize(*args, np=np)
