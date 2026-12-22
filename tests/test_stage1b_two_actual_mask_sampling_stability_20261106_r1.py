"""FIRST3 only for new actual-pattern routing, unique scatter and PSD gate bounds."""
import base64
import json
from pathlib import Path
import sys
import unittest
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_two_actual_mask_sampling_stability_20261106_r1 as worker
import stage1b_four_saved_sampling_stability_20261103_r1 as sampling


def point(m, k, minimum, maximum):
    return sampling.point_from_singular_values(m, k, minimum, maximum, "synthetic_accepted_static_prefix")


class FirstActualPatternContracts(unittest.TestCase):
    def test_first_fixed_two_sources_original_grid_and_no_signal_value_input(self):
        config = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(config.read_text()), worker.binding_definition())
        self.assertEqual([(x["N"], x["K"], x["input_task"], x["sampling_task"]) for x in worker.CASES.values()],
            [(146, 103, "t28704", "t28570"), (743, 123, "t28705", "t28571")])
        for case, item in worker.CASES.items():
            budgets, requests = sampling.original_grid(item["N"], item["K"], item["N"])
            self.assertEqual(len(requests), 16); self.assertEqual(len(budgets), 12 if case == "eea_l0" else 16)
            self.assertEqual([m for m in budgets if m > item["K"]], sampling.CASES[case]["candidates"])
            inputs = worker.source_inputs(case)
            self.assertEqual(len(inputs), 13)
            self.assertTrue(all(x["path"].startswith("/home/") and "\\" not in x["path"] for x in inputs.values()))
            self.assertNotIn("validation_model", inputs); self.assertNotIn("analysis_center", inputs)
            record = dict(schema=worker.SAMPLING_NAME, state="SAVED_TRAINING_PREFIX_SAMPLING_DIAGNOSTICS_PUBLISHED_ONLY",
                scheduler_task_id=item["sampling_task"], target=sampling.specification(case), original_budget_requests=requests,
                available_integer_budgets=budgets, original_K_point_reused_not_recomputed=True, below_K_numeric_SVD_count=0,
                newly_calculated_prefixes=sampling.CASES[case]["candidates"], graph_refit=False, eigensolve_run=False,
                ranking_rebuilt=False, original_K_reselected=False, observations_held_validation_future_arrays_read=False,
                scientific_acceptance=False, sampling_points=[dict(sensor_count=m, K=item["K"]) for m in budgets])
            self.assertEqual(set(worker.accepted_points(case, record, sampling)), {m for m in budgets if m >= item["K"]})
            with self.assertRaises(RuntimeError): worker.accepted_points(case, {**record, "scheduler_task_id": "t1"}, sampling)
        paths = [ROOT / "scripts/revision" / (worker.NAME + ".py"), config]
        wire = json.dumps([dict(name=p.name, bytes=p.stat().st_size, body_b64=base64.b64encode(p.read_bytes()).decode()) for p in paths])
        self.assertLessEqual(len(wire.encode("ascii")), 65536)

    def test_first_unique_patterns_reuse_exact_and_bounds_and_scatter_once_across_time_budget(self):
        basis = np.array([[1., 0.], [0., 1.], [1., 0.], [0., 1.], [1., 1.], [1., -1.]]) / 2
        ranking = np.arange(6, dtype=np.int64)
        mask = np.array([[1,1,1,1,1,1], [1,0,1,1,0,0], [1,0,1,1,0,0],
                         [0,0,1,1,0,0], [1,1,0,0,0,0]], dtype=bool)
        budgets = [1,2,3,4,5]
        points = {2: point(2, 2, .5, .5), 4: point(4, 2, np.sqrt(.5), np.sqrt(.5))}
        with mock.patch.object(np.linalg, "svd", wraps=np.linalg.svd) as svd, mock.patch.object(np.linalg, "norm", wraps=np.linalg.norm) as norm:
            report, counts, mapping, patterns = worker.profile("synthetic", basis, ranking, mask, budgets, points, sampling, np=np)
        self.assertEqual(svd.call_count, 3); self.assertEqual(norm.call_count, 1)
        self.assertEqual(report["new_unique_pattern_SVD_count"], 3)
        self.assertEqual(report["total_time_budget_coordinates"], 25)
        self.assertEqual(report["basis_frobenius_sigma_max_upper_bound"], np.sqrt(2))
        self.assertEqual(mapping[1,3], mapping[1,4]); self.assertEqual(mapping[1,3], mapping[2,3])
        self.assertEqual(mapping[3,3], mapping[3,4]); self.assertTrue(np.all(mapping[:,0] == -1))
        self.assertEqual(patterns[mapping[0,1]]["method"], "accepted_complete_prefix_exact")
        self.assertEqual(patterns[mapping[0,2]]["method"], "accepted_prefix_bounds_pass")
        self.assertNotIn("exact_metrics", patterns[mapping[0,2]])
        self.assertEqual(patterns[mapping[1,2]]["method"], "new_unique_pattern_SVD_numerical_hold")
        self.assertEqual(patterns[mapping[1,3]]["method"], "new_unique_pattern_SVD_pass")
        self.assertEqual(counts[1,3], 3)
        self.assertTrue(all(sum(row["method_interval_counts"].values()) == 5 for row in report["by_budget"]))
        self.assertEqual(report["unconfirmed_count_sufficient_patterns_after_processing"], 0)

    def test_first_weak_prefix_bound_is_unconfirmed_then_SVD_not_false_failure_and_thresholds_unchanged(self):
        s = 1e-11; c = np.sqrt(1-s*s)
        basis = np.array([[s,0.],[0.,s],[0.,0.],[c,0.],[0.,c],[0.,0.]])
        ranking = np.arange(6, dtype=np.int64); mask = np.array([[1,1,0,1,1,0]], dtype=bool)
        points = {2: point(2,2,s,s), 5: point(5,2,1.,1.)}
        with mock.patch.object(np.linalg, "svd", wraps=np.linalg.svd) as svd:
            report, _, mapping, patterns = worker.profile("weak_witness", basis, ranking, mask, [2,5], points, sampling, np=np)
        self.assertEqual(svd.call_count, 1)
        actual = patterns[mapping[0,1]]
        self.assertFalse(actual["prior_prefix_bound"]["original_numerical_gate_proved"])
        self.assertTrue(actual["prior_bound_insufficient_is_not_failure"])
        self.assertTrue(actual["algebraic_rank_witness_available"])
        self.assertEqual(actual["method"], "new_unique_pattern_SVD_pass")
        self.assertAlmostEqual(actual["exact_metrics"]["sampled_basis_rcond"], 1.)
        self.assertEqual(report["prior_rank_witness_but_rcond_unconfirmed_patterns"], 1)
        b = worker.prefix_bounds(dict(sensor_count=2,sigma_min_column_rank=1e-12), 1e-3, minimum=1e-12, rcond=1e-10)
        self.assertFalse(b["original_numerical_gate_proved"])
        self.assertTrue(worker.prefix_bounds(dict(sensor_count=2,sigma_min_column_rank=1e-10), 1., minimum=1e-12, rcond=1e-10)["original_numerical_gate_proved"])


if __name__ == "__main__": unittest.main()
