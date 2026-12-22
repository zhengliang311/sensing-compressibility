"""Small synthetic checks of storage verification, not a bootstrap or a remote read."""
from itertools import product
import unittest

import numpy as np

from scripts.revision import stage2_epa_service_bounds_20261213_r1 as producer
from scripts.revision import verify_stage2_epa_service_bounds_20261213_r1 as v
from tests.test_stage2_epa_service_bounds_20261213_r1 import synthetic_panel


def panel():
    cols, sse = synthetic_panel()
    # The generic fixture interleaves methods. Use the actual normal producer order here.
    original = [(case, m, b, view) for case in v.BUDGETS for m, b, view in
                product(v.METHODS, v.BUDGETS[case], v.VIEWS)]
    for col in cols:
        key = (col["case"], col["method"], col["original_budget"], col["view"])
        col["normal_daily_column"] = original.index(key)
        if col["family"] == "normal":
            col["source_daily_column"] = original.index(key)
    rows, f, n = producer.endpoint_layout(cols, sse)
    base = np.array([10 + .01 * r["normal_coordinate"] + r["failed_count"] *
                     (-.05 if r["family"] == "random" else .1) for r in rows[:792]])
    # Deliberately nonmonotone: a later budget can dominate an earlier one.
    base[9*8:9*9] += 8.
    levels = base * np.linspace(.94, 1.05, 7)[:, None]
    points = np.r_[base, base[f] - base[n]]
    draws = np.column_stack((levels, levels[:, f] - levels[:, n]))
    critical, estimates = producer.upper_family(points, draws, 6)
    for row, estimate in zip(rows, estimates):
        row.update(estimate)
    return rows, draws, critical


class StoredServiceTest(unittest.TestCase):
    def test_original_required_before_io_and_ids_not_just_length(self):
        req = dict(task_id="t46039", node="node003", original_exit_code=0,
                   original_exit_token_matches=True, first_copy_bytes_compared=False, expected={})
        with self.assertRaisesRegex(ValueError, "first copy"):
            v.verify_stored(req)
        ids = np.arange(9999, dtype=np.int64)
        ids[4] = ids[5]
        with self.assertRaisesRegex(ValueError, "replicate axis"):
            v.verify_values({}, {}, ids, None)

    def test_all_nominal_aliases_and_paired_degradation(self):
        rows, draws, critical = panel()
        directions = v.verify_geometry(rows, draws)
        self.assertEqual((directions["positive"], directions["negative"]), (352, 352))
        self.assertAlmostEqual(v.verify_bounds(rows, draws, 6)[0], critical)
        for key in ("normal_coordinate", "normal_daily_column", "service_alias_of"):
            row = rows[793]
            old = row[key]
            row[key] = -1
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "ownership"):
                v.verify_geometry(rows, draws)
            row[key] = old
        broken = draws.copy()
        broken[0, 792] *= -1
        with self.assertRaisesRegex(ValueError, "paired stored"):
            v.verify_geometry(rows, broken)
        broken = draws.copy()
        broken[0, 2] += 1
        broken[0, 793] = broken[0, 2] - broken[0, 0]
        with self.assertRaisesRegex(ValueError, "aliased draws"):
            v.verify_geometry(rows, broken)

    def test_adverse_suffix_missing_bound_and_compact_copy(self):
        rows, _, _ = panel()
        rows[1]["simultaneous_upper"] = None
        frontier = producer.frontier(rows, v.BUDGETS, v.METHODS)
        names = list(frontier[0])
        report = dict(frontier_columns=names, frontier=[[r[k] for k in names] for r in frontier])
        v.verify_frontier(rows, report, frontier)
        self.assertIsNone(frontier[0]["rmse_suffix_upper"])
        self.assertGreater(frontier[1]["rmse_suffix_upper"], frontier[1]["rmse_upper"])
        report["frontier"][1][names.index("rmse_suffix_upper")] = frontier[1]["rmse_upper"]
        with self.assertRaisesRegex(ValueError, "suffix"):
            v.verify_frontier(rows, report, frontier)

    def test_order_direction_and_undefined_are_joint(self):
        points = np.array([2., 4., .5, 1.])
        estimates = np.tile(points, (9999, 1))
        estimates[:500, 0] -= 1.
        estimates[500:1000, 1] -= 3.
        estimates[0, 3] = np.nan
        _, rows = producer.upper_family(points, estimates, 9500)
        critical, count, reasons = v.verify_bounds(rows, estimates, 9500)
        self.assertAlmostEqual(critical, 1 / estimates[:, 0].std(ddof=1))
        self.assertEqual(count, 2)
        self.assertEqual(reasons, {"undefined_point_or_replicate": 1, "zero_or_nonfinite_bootstrap_sd": 1})
        rows[0]["simultaneous_upper"] = 1.
        with self.assertRaisesRegex(ValueError, "one-sided"):
            v.verify_bounds(rows, estimates, 9500)


if __name__ == "__main__":
    unittest.main()
