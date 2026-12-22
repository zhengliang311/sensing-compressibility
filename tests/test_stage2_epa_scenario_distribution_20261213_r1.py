"""Synthetic annual scalars only; no daily arrays, files or scheduler."""
from math import sqrt
from unittest import TestCase

from scripts.revision import stage2_epa_scenario_distribution_20261213_r1 as dist


VIEWS = ("all_network", "fixed_sentinel")
METHODS = ("sample_lmmse", "tikhonov")
CASES = {
    "L1__full_training": ((2, 4, 8, 11, 15, 23, 32, 38, 47, 53, 63),
                          (628980, 110248), "t38209",
                          [(2,), (4, 6), (8, 27, 45), (11, 40, 90, 90), (15, 80, 99, 99),
                           (80, 90, 95, 100), (85, 90, 95, 100), (95, 99, 99, 100)]),
    "L2__full_training": ((6, 16, 31, 47, 62, 94, 136, 156, 204, 218, 272),
                          (2561885, 328882), "t38232",
                          [(6, 15), (16, 80, 99, 99), (84, 100, 100, 100)]),
}


def fixture(case):
    budgets, counts, pilot_task, sizes = CASES[case]
    # Synthetic direct-owner counts per distinct failed count, including leverage.
    # The last budgets have 100 distinct owners per failure count per method.
    sizes = sizes + [(100,)*4] * (len(budgets)-len(sizes))
    normal, rows, descriptive, pilot, regular = [], [], [], [], []
    locations = {}
    for k, widths in zip(budgets, sizes, strict=True):
        for method in METHODS:
            base = len(normal)
            for view in VIEWS:
                normal.append(dict(original_budget=k, method=method, view=view, source_task="t30919",
                                   source_directory="normal", source_column=len(normal)))
            for family in ("random", "leverage"):
                ranks = {}
                random = family == "random"
                for p in (5, 10, 20, 30):
                    failed = (k*p+99)//100
                    rank = ranks.setdefault(failed, len(ranks))
                    width = widths[rank]-1
                    common = dict(original_budget=k, method=method, family=family,
                                  nominal_percent=p, failed_count=failed, realized_fraction=failed/k)
                    for rep in range(99) if random else (None,):
                        priority = f"random{rep:02d}" if random else "leverage"
                        key = f"{case}/k{k:04d}/{priority}/p{p}/{method}"
                        identity = (k, method, failed, rep % width if random else None)
                        if identity not in locations:
                            legacy = k == budgets[-1] and rep in (0, None)
                            records = pilot if legacy else regular
                            cols = [2*len(records), 2*len(records)+1]
                            locations[identity] = (key, "pilot" if legacy else "regular", cols)
                            # Distinct known worst draw: priority 00 at the full budget.
                            rmse = 3.0 if legacy and random else 1.0
                            totals = {v: dict(valid_count=n, model_sse=rmse**2*n,
                                              rmse_original=rmse, prediction_coverage=1.)
                                      for v,n in zip(VIEWS, counts, strict=True)}
                            record = dict(method=method, failed_count=failed, daily_columns=cols, totals=totals)
                            if legacy:
                                old = priority
                                if pilot_task == "t38209":
                                    old = "uniform_random_fixed_count" if random else "highest_training_leverage"
                                scenario = f"{old}/p{p}"
                                name = scenario+"/"+method
                                record.update(coordinate_key=name, owner_key=name, scenario=scenario, status="computed")
                            else:
                                record.update(owner_key=key, original_budget=k)
                            records.append(record)
                        owner, directory, columns = locations[identity]
                        rows.append(dict(common, case=case, coordinate_key=key, replicate=rep,
                                         owner_key=owner, source_directory=directory, source_daily_columns=columns,
                                         weight_numerator=1, weight_denominator=99 if random else 1))
                    for j, view in enumerate(VIEWS):
                        descriptive.append(dict(common, column=len(descriptive), view=view, normal_daily_column=base+j,
                                                nominal_replicates=99 if random else 1, valid_count=counts[j],
                                                rmse_original=sqrt(107/99) if random and k == budgets[-1] else 1.))
    rows.reverse()  # Source order is not replicate order.
    return (dict(nominal_coordinates=rows, normal_references=normal, future_read=False),
            descriptive, [("regular", "t99991", regular), ("pilot", pilot_task, pilot)])


class ScenarioDistribution(TestCase):
    def test_nominal_multiplicities_and_all_worst_ties(self):
        mses, keys = [1.]*99, ["a"]*99
        for i in (2, 17, 98):
            mses[i], keys[i] = 9., "b"
        row = dist.summarize(mses, keys, sqrt(123/99))
        self.assertEqual(row["unique_owners"], 2)
        self.assertEqual(row["worst_replicates"], [2, 17, 98])
        self.assertAlmostEqual(row["rmse_original"], sqrt(123/99))
        with self.assertRaises(ValueError):
            dist.summarize(mses, keys, (96+3*3)/99)  # Mean RMSE, not sqrt(mean MSE).

    def test_restore_both_legacy_pilots_and_unsorted_replicates(self):
        for case, (budgets, _, _, _) in CASES.items():
            with self.subTest(case=case):
                joined, descriptive, sources = fixture(case)
                rows = dist.restore(case, joined, descriptive, iter(sources))
                self.assertEqual(len(rows), 176)
                index = {(r["original_budget"], r["method"], r["nominal_percent"], r["view"]): r for r in rows}
                self.assertEqual(len(index), 176)
                for method in METHODS:
                    full = index[budgets[-1], method, 30, "fixed_sentinel"]
                    self.assertEqual(list(full["rmse_by_replicate"]), [3.]+[1.]*98)
                    self.assertEqual(full["worst_replicates"], [0])
                    self.assertAlmostEqual(full["rmse_original"], sqrt(107/99))
                    self.assertEqual(index[budgets[0], method, 5, "all_network"]["unique_owners"],
                                     CASES[case][3][0][0]-1)

    def test_reject_wrong_count_source_weight_or_published_mean(self):
        case = "L1__full_training"
        joined, descriptive, sources = fixture(case)
        first = next(r for r in joined["nominal_coordinates"] if r["family"] == "random")
        total = sources[0][2][0]["totals"]["fixed_sentinel"]
        for row, name, value in ((total, "valid_count", 110247), (first, "source_directory", "other"),
                                 (first, "weight_denominator", 98), (descriptive[0], "rmse_original", 1.25)):
            with self.subTest(name=name):
                original = row[name]
                row[name] = value
                with self.assertRaises(ValueError):
                    dist.restore(case, joined, descriptive, iter(sources))
                row[name] = original
