"""Synthetic complete bus grids only, without signals or a service run."""
import json
import unittest
from unittest import mock

import numpy as np
import stage1b_four_saved_sampling_stability_20261103_r1 as sampling
import stage1b_power_deployed_sampling_20261214_r1 as power


def fixture(case):
    spec = power.CASES[case]
    n, k, s, t = (spec[key] for key in ("N", "K", "sentinel_count", "validation_rows"))
    service = dict(spec, case=case, candidate_capacity=n-s, method="sample_lmmse",
                   placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                   raw_valid_truth_only=True, future_read=False, results=[])
    del service["K"]
    for b in service["expected_budgets"]:
        sizes = dict(all_network=n, fixed_sentinel=s, dynamic_unretained=n-b)
        service["results"].append(dict(budget=b, views={
            v: dict(target_observation_count=w*t) for v, w in sizes.items()}))
    order = np.arange(n, dtype=np.int64)
    ids = order + 1000
    sentinels = order[-s:].copy()
    basis = np.eye(n, k)
    if case == "simbench_l0":
        sentinels[0] = 0  # replace the first physical row in every deployed prefix
        basis[0, 0] = basis[97, 0] = 1/np.sqrt(2.)
    mask = np.isin(order, sentinels)
    points = {b: sampling.point_from_singular_values(b, k, float(basis[0, 0]) if b <= 97 else 1., 1., "original")
              for b in service["expected_budgets"] if b >= k}
    return dict(case=case, basis=basis, ids=ids, service_ids=ids.copy(),
                original=order, deployed=np.concatenate((order[~mask], order[mask])),
                sentinels=sentinels, sentinel_ids=ids[sentinels], service=service,
                points=points, sampling=sampling, np=np)


class PowerSampling(unittest.TestCase):
    def test_matching_texas_prefix_reuses_exact_point(self):
        with mock.patch.object(np.linalg, "svd", side_effect=AssertionError("unexpected SVD")):
            result = power.profile(**fixture("tamu_load_l0"))
        self.assertEqual(result["new_svd_count"], 0)
        self.assertEqual(sum(r["below_K"] for r in result["by_budget"]), 10*2208)
        last = result["by_budget"][-1]
        self.assertEqual((last["budget"], last["passed"], last["origin"]), (951, 2208, "static"))

    def test_changed_set_hold_then_one_witness_for_larger_prefixes(self):
        args = fixture("simbench_l0")
        with mock.patch.object(np.linalg, "svd", wraps=np.linalg.svd) as svd:
            result = power.profile(**args)
        self.assertEqual((svd.call_count, result["new_svd_count"]), (2, 2))
        by = result["by_budget"]
        self.assertEqual([r["budget"] for r in by if r["below_K"]], [39, 41, 61])
        self.assertEqual(by[3]["numerical_hold"], 3514)
        self.assertEqual((by[4]["origin"], by[4]["passed"]), ("new", 3514))
        for row in by[5:]:
            self.assertEqual((row["witness_budget"], row["passed"]), (97, 3514))
            self.assertIsNone(row["exact_metrics"])
        json.dumps(result, allow_nan=False)

    def test_weak_relative_bound_requires_exact_next_point(self):
        args = fixture("simbench_l0")
        args["basis"][81, 0] = 5e-10
        result = power.profile(**args)
        self.assertEqual(result["new_svd_count"], 2)
        self.assertEqual([r["origin"] for r in result["by_budget"][3:6]], ["new", "new", "nested_bound"])
        self.assertTrue(all(r["passed"] == 3514 for r in result["by_budget"][3:]))

    def test_reject_before_svd(self):
        for error in ("missing", "order", "axis", "service_id"):
            args = fixture("simbench_l0")
            if error == "missing":
                args["service"]["results"][-1]["views"]["dynamic_unretained"]["target_observation_count"] -= 1
            elif error == "order":
                args["deployed"][[0, 1]] = args["deployed"][[1, 0]]
            elif error == "axis":
                args["service_ids"] = args["ids"][::-1]
            else:
                args["service"]["scheduler_task_id"] = "t30946"
            with self.subTest(error=error), self.assertRaises(ValueError), mock.patch.object(
                    np.linalg, "svd", side_effect=AssertionError("late validation")):
                power.profile(**args)
