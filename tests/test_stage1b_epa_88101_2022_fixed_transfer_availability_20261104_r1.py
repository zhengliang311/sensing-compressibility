"""FIRST3 new transfer/availability contracts, synthetic inputs only."""
import ast
import base64
import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage1b_epa_88101_2022_fixed_transfer_availability_20261104_r1 as worker


def pure_module(name, filename):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/revision" / filename)
    module = importlib.util.module_from_spec(spec); sys.modules[name] = module; spec.loader.exec_module(module)
    return module


class FirstTransferAvailability(unittest.TestCase):
    def test_first_new_two_case_binding_source_paths_resources_and_wire(self):
        path = ROOT / "configs" / (worker.NAME + ".json")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), worker.binding_definition())
        self.assertEqual(tuple(worker.CASES), ("L1__full_training", "L2__full_training"))
        self.assertEqual(worker.binding_definition()["execution"], dict(cpu_cores=1, ram_mib=4096,
            timeout_seconds=3600, blas_threads=1, allowed_nodes=list(worker.NODES), max_auto_retry=0, result_sync=False))
        for case, expected in zip(worker.CASES, ((76, 63, "t26934", "t26964"), (312, 272, "t26960", "t28489"))):
            item = worker.specification(case)
            self.assertEqual((item["N"], item["K_op"], item["graph_task"], item["ranking_task"]), expected)
            self.assertEqual(item["input_task"], "t28622")
            inputs = worker.source_inputs(case)
            self.assertEqual(len(inputs), 15)
            self.assertTrue(all(row["path"].startswith("/home/") and "\\" not in row["path"] for row in inputs.values()))
            self.assertFalse(any("validation_pm25.npy" in row["path"] or ".zip" in row["path"] for row in inputs.values()))
            self.assertEqual(item["output"], (worker.OUTPUT / case).as_posix())
        bodies = [(ROOT / "scripts/revision" / (worker.NAME + ".py")).read_bytes(), path.read_bytes()]
        self.assertLess(len(json.dumps([base64.b64encode(body).decode() for body in bodies]).encode()), 65536)
        tree = ast.parse(bodies[0], feature_version=(3, 10))
        called = {node.func.attr for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)}
        self.assertFalse({"svd", "eigsh", "eigh", "matrix_rank", "sha256"}.intersection(called))

    def test_first_full_energy_saved_center_rawmask_counts_and_physical_grid(self):
        scoring = pure_module("_first_new_epa2022_score_consumer", "stage1b_epa_fixed_basis_held_operational_20261017.py")
        z = np.asarray([[5., 2., 0.], [5., 2., 0.]])
        mask = np.asarray([[True, False, False], [False, False, False]])
        result = scoring.score_fixed_subspace(z, np.eye(3), np.asarray([4., 0., 0.]), mask, rank=1)
        self.assertEqual(result["held_operational_input_energy"], 10.)
        self.assertEqual(result["captured_operational_input_energy"], 2.)
        self.assertEqual(result["captured_fraction_at_fixed_K"], .2)
        empty = scoring.score_fixed_subspace(z, np.eye(3), np.asarray([4., 0., 0.]), np.zeros_like(mask), rank=1)
        self.assertEqual(empty["captured_fraction_at_fixed_K"], .2)
        available = np.asarray([[True, True, True, False], [True, False, True, True],
            [False, False, False, False], [True, True, True, True]])
        rows = worker.availability_summary(available, np.arange(4, dtype=np.int64), 3, [1, 2, 3], np=np)
        self.assertEqual(rows[0]["count_below_K_necessary_condition_failed_hours"], 4)
        self.assertEqual(rows[-1]["accepted_K_prefix_fully_available_witness_hours"], 2)
        self.assertEqual(rows[-1]["count_below_K_necessary_condition_failed_hours"], 2)
        self.assertEqual(rows[-1]["count_pass_but_pattern_rank_not_measured_hours"], 0)
        self.assertTrue(all(not row["pattern_SVD_or_rcond_computed"] for row in rows))
        grid = pure_module("_first_new_epa2022_grid_consumer", "stage1b_four_saved_sampling_stability_20261103_r1.py")
        for n, k in ((76, 63), (312, 272)):
            budgets, requests = worker.physical_requests(grid, n, k)
            self.assertEqual(len(budgets), 11)
            self.assertEqual([m for m in budgets if m >= k], [k])
            self.assertTrue(any(row["unavailable_reason"] == "above_physical_ranking_capacity" for row in requests))
            self.assertTrue(all(not row["final_service_or_sentinel_approval"] for row in requests))

    def test_first_exact_input_graph_guidance_and_common_physical_calendar_join(self):
        case = "L1__full_training"; target = worker.specification(case); n, k = target["N"], target["K_op"]
        own = dict(case=case, N=n, K_op=k, validation_rows=8760, raw_observed_count=target["observed_count"])
        source = dict(schema=worker.INPUT_NAME, scheduler_task_id="t28622", state="FIXED_PRIMARY88101_2022_INPUTS_PUBLISHED_ONLY",
            cases=[own, dict(case="L2__full_training")], same_key_hour_overwrites=0, future_archives_opened=False,
            selection_or_parameters_refitted=False)
        manifest = dict(schema=worker.INPUT_NAME, summary=own, raw_mask_is_scoring_truth=True,
            fitting_parameters_reused=True, validation_station_or_POC_screening=False)
        graph = dict(schema=target["graph_name"], scheduler_task_id=target["graph_task"], case=case,
            scale_id=target["scale_id"], view="full_training", state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",
            boundary_task_id=target["boundary_task"], summary=dict(physical_node_count=n, K_op=k))
        seed = dict(N=n, K_op=k, full_column_rank_at_K_op=True, complete_permutation=True,
            all_budgets_use_prefix_of_this_one_ranking=True, mandatory_nodes=[], reserved_nodes=[],
            minimum_singular_value_at_K_op=.3, maximum_singular_value_at_K_op=1., condition_number_at_K_op=3.)
        guidance = dict(schema=target["guidance_name"], scheduler_task_id=target["ranking_task"], case=case,
            scale_id=target["scale_id"], ranking_summary=seed, source_definition=dict(N=n, K_op=k,
                graph_task=target["graph_task"], boundary_task=target["boundary_task"]))
        self.assertEqual(worker.validate_records(case, source, manifest, graph, guidance), (own, seed))
        wrong = dict(source, scheduler_task_id="t26964")
        with self.assertRaises(RuntimeError): worker.validate_records(case, wrong, manifest, graph, guidance)
        wrong = copy.deepcopy(guidance); wrong["source_definition"]["K_op"] = 62
        with self.assertRaises(RuntimeError): worker.validate_records(case, source, manifest, graph, wrong)
        ids = np.asarray(["06-001-%04d" % i for i in range(n)], dtype="U11")
        ranking = np.arange(n - 1, -1, -1, dtype=np.int64)
        ticks = np.arange(np.datetime64("2022-01-01T00", "us"), np.datetime64("2023-01-01T00", "us"), np.timedelta64(1, "h")).astype(np.int64)
        worker.validate_axes(case, ids, ids, ranking, ids[ranking], ticks, np=np)
        with self.assertRaises(RuntimeError): worker.validate_axes(case, ids[::-1], ids, ranking, ids[ranking], ticks, np=np)
        with self.assertRaises(RuntimeError): worker.validate_axes(case, ids, ids, ranking, ids[ranking], ticks + 1, np=np)


if __name__ == "__main__": unittest.main()
