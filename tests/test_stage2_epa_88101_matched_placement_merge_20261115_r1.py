import sys
import unittest
from copy import deepcopy
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
import stage2_epa_88101_paired_inference_math_20261110_r1 as old_days


def synthetic_ledger():
    rows, computed, primary = [], {}, {}
    kf = merge.coordinate_key
    for case, budgets in merge.CASES.items():
        for budget in budgets:
            p, d = (kf(case, name, budget) for name in merge.DETERMINISTIC[:2])
            for order in merge.DETERMINISTIC + merge.RANDOM:
                key = kf(case, order, budget)
                selected = list(range(budget))
                owner, status = p, "exact_set_alias"
                if order == merge.PRIMARY:
                    status = "primary_reuse"
                elif order == "physical_only_QR" and case.startswith("L2"):
                    selected, owner, status = None, None, "unavailable"
                elif budget != budgets[-1] and order in merge.DETERMINISTIC[1:] + (merge.RANDOM[0],):
                    selected[-1], owner = budget, d
                    status = "computed" if order == "physical_degree" else status
                rows.append(dict(coordinate_key=key, case=case, order_name=order, budget=budget,
                                 replicate_id=merge.RANDOM.index(order) if order in merge.RANDOM else None,
                                 selected_rows=selected, owner_key=owner, status=status))
                for view in merge.VIEWS:
                    if status in ("computed", "primary_reuse"):
                        target, sse = (computed, 101.0) if status == "computed" else (primary, 2.0)
                        target[(key, view)] = (np.full(365, sse), np.full(365, 102.0), np.full(365, 2))
    return rows, computed, primary, {r["coordinate_key"]: deepcopy(r) for r in rows}


class TestMatchedPlacementMerge(unittest.TestCase):
    def test_owned_aliases_random_loss_multiplicity_and_frozen_outputs(self):
        rows, computed, primary, expected = synthetic_ledger()
        ledger, scores = merge.join_ledger(rows[::-1], [computed], primary, expected)
        family, diff, count = merge.daily_contrasts(ledger, scores)
        self.assertEqual(len(ledger), 2266)
        self.assertEqual(len(family), 176)
        self.assertEqual(diff.shape, (365, 140))
        self.assertEqual(sum(r["status"] == "identical_retained_set" for r in family), 14)
        self.assertEqual(sum(r["status"] == "unavailable" for r in family), 22)
        j = next(r["column"] for r in family if r["control"] == "uniform_random_mean")
        np.testing.assert_array_equal(diff[:, j], 1.0)
        np.testing.assert_array_equal(count[:, j], 2)

    def test_wrong_alias_duplicate_block_and_raw_count_mismatch_hold(self):
        rows, computed, primary, expected = synthetic_ledger()
        row = next(r for r in rows if r["order_name"] == merge.RANDOM[0] and r["budget"] == 2)
        row["selected_rows"][0] = 3
        with self.assertRaisesRegex(ValueError, "training ledger"):
            merge.join_ledger(rows, [computed], primary, expected)
        row["selected_rows"][0] = 0
        with self.assertRaisesRegex(ValueError, "multiple shards"):
            merge.join_ledger(rows, [computed, computed], primary, expected)
        key = next(iter(computed))
        model, ref, count = computed[key]
        computed[key] = model, ref, count + 1
        with self.assertRaisesRegex(ValueError, "raw-valid day counts"):
            merge.join_ledger(rows, [computed], primary, expected)

    def test_point_total_and_gmt_closure(self):
        key = ("owned", merge.VIEWS[0])
        arrays = (np.full((365, 1), 3.0), np.full((365, 1), 4.0), np.full((365, 1), 2, dtype=np.int64))
        total = {key: (365 * 3, 365 * 4, 365 * 2)}
        self.assertEqual(set(merge.score_columns(merge.DAYS, arrays, [key], total)), {key})
        with self.assertRaisesRegex(ValueError, "point score disagree"):
            merge.score_columns(merge.DAYS, arrays, [key], {key: (365, 365 * 4, 365 * 2)})
        with self.assertRaisesRegex(ValueError, "GMT calendar"):
            merge.score_columns(merge.DAYS[::-1], arrays, [key], total)

    def test_shared_draw_pooled_daily_errors_and_joint_summary(self):
        signed = np.stack((np.arange(365), -np.arange(365)), axis=1)
        count = 1 + abs(signed) % 3
        ids, estimates = merge.paired_estimates(signed, count, [17, 3], old_days.day_indices)
        draw = old_days.day_indices(17)
        np.testing.assert_allclose(estimates[0], signed[draw].sum(axis=0) / count[draw].sum(axis=0))
        np.testing.assert_array_equal(ids, [17, 3])
        family = [dict(column=0, status="paired"), dict(column=1, status="paired"),
                  dict(column=None, status="identical_retained_set"), dict(column=None, status="unavailable")]
        with self.assertRaisesRegex(ValueError, "complete unique"):
            merge.summarize(family, signed, count, [(ids, estimates)])
        observed = signed.sum(axis=0) / count.sum(axis=0)
        variation = np.arange(9999) / 9998 - .5
        synthetic = observed + np.column_stack((variation, -variation))
        result = merge.summarize(family, signed, count, [(np.arange(9999), synthetic)])
        self.assertEqual(result["inferential_coordinates"], 2)
        expected_radius = sorted(abs(variation))[9499]
        self.assertAlmostEqual(result["estimates"][0]["simultaneous_lower"], observed[0] - expected_radius)
        self.assertEqual(result["estimates"][2]["mse_advantage"], 0.0)
        self.assertIsNone(result["estimates"][3]["simultaneous_lower"])

    def test_zero_sd_or_undefined_draw_cannot_be_a_positive_or_structural_result(self):
        count = np.full((365, 2), 3)
        difference = 2.0 * count
        family = [dict(column=j, status="paired") for j in range(2)]
        estimates = np.full((9999, 2), 2.0)
        estimates[17, 0] = np.nan
        result = merge.summarize(family, difference, count, [(np.arange(9999), estimates)])
        self.assertEqual(result["inferential_coordinates"], 0)
        for row in result["estimates"]:
            self.assertEqual(row["mse_advantage"], 2.0)
            self.assertFalse(row["positive"])
            self.assertIsNone(row["simultaneous_lower"])
            self.assertIsNotNone(row["undefined_reason"])


if __name__ == "__main__":
    unittest.main()
