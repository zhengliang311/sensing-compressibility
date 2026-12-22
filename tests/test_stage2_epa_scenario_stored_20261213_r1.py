"""Synthetic storage checks: nominal order and reuse, not just extrema or moments."""
from math import sqrt
from unittest import TestCase

from scripts.revision import stage2_epa_scenario_distribution_20261213_r1 as dist
from scripts.revision import stage2_epa_scenario_records_20261213_r1 as records
from scripts.revision import stage2_epa_scenario_stored_20261213_r1 as stored
from tests.test_stage2_epa_scenario_distribution_20261213_r1 import fixture


def panel(case):
    nominal, descriptive, sources = fixture(case)
    # Add a distinct interior loss at full-budget draw 01, below pilot draw 00.
    k = dist.BUDGETS[case][-1]
    key = f"{case}/k{k:04d}/random01/p5/sample_lmmse"
    owner = next(r for r in sources[0][2] if r["owner_key"] == key)
    total = owner["totals"]["all_network"]
    total.update(model_sse=4.*total["valid_count"], rmse_original=2.)
    rows = []
    for left, right in zip(descriptive[::2], descriptive[1::2], strict=True):
        budget, method = left["original_budget"], dist.METHODS.index(left["method"])
        family, p = ("random", "leverage").index(left["family"]), left["nominal_percent"]
        if (budget, method, family, p) == (k, 0, 0, 5):
            left["rmse_original"] = sqrt(110/99)
        rows.append([budget, method, family, p, left["failed_count"],
                     left["rmse_original"], 0., 0., right["rmse_original"], 0., 0.])
    joined = dict(case=case, scheduler_task_id=records.JOINS[case], method_codes=list(dist.METHODS),
                  family_codes=["random", "leverage"], descriptive_rows=rows)
    detail = dist.restore(case, nominal, descriptive, iter(sources))
    report = records.compact(case, detail, distribution=dist)
    return report, detail, nominal, joined, sources


class StoredScenarios(TestCase):
    def test_both_pilot_formats_and_tied_draws(self):
        for case, owners in ((dist.L1, 5888), (dist.L2, 7798)):
            with self.subTest(case=case):
                report, detail, nominal, joined, sources = panel(case)
                result = stored.verify(case, report, detail, nominal, joined, iter(sources))
                self.assertEqual((result["groups"], result["nominal_view_values"],
                                  result["checked_owners"], result["tied_groups"]),
                                 (176, 17424, owners, 160))

    def test_interior_swap_preserves_summary_and_all_worst_ids(self):
        report, detail, nominal, joined, sources = panel(dist.L2)
        row = next(r for r in detail if 2. in r["rmse_by_replicate"])
        values = row["rmse_by_replicate"]
        self.assertEqual(values[:3], [3., 2., 1.])
        values[1], values[2] = values[2], values[1]
        self.assertEqual(report, records.compact(dist.L2, detail, distribution=dist))
        with self.assertRaises(ValueError):
            stored.verify(dist.L2, report, detail, nominal, joined, iter(sources))

    def test_self_consistent_summary_cannot_hide_lost_tie_or_extra_owner(self):
        for field, bad in (("worst_replicates", list(range(98))), ("unique_owners", 2)):
            with self.subTest(field=field):
                _, detail, nominal, joined, sources = panel(dist.L1)
                self.assertEqual(detail[0]["unique_owners"], 1)
                detail[0][field] = bad
                report = records.compact(dist.L1, detail, distribution=dist)
                with self.assertRaises(ValueError):
                    stored.verify(dist.L1, report, detail, nominal, joined, iter(sources))

    def test_reject_mean_rmse_in_original_sentinel_column(self):
        report, detail, nominal, joined, sources = panel(dist.L1)
        ref = next(r for r in joined["descriptive_rows"] if r[:4] == [63, 1, 0, 30])
        self.assertAlmostEqual(ref[8], sqrt(107/99))
        ref[8] = (3.+98)/99
        with self.assertRaises(ValueError):
            stored.verify(dist.L1, report, detail, nominal, joined, iter(sources))
