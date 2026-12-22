"""First new RAM-only routing, publication and dispatch contracts."""
import importlib.util
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts/revision"
sys.path.insert(0, str(SCRIPTS))
import run_stage1b_observed_slot_time_null_20261022_r1 as worker
import prepare_submit_stage1b_observed_slot_time_null_once_20261022_r1 as dispatch


class TimeNullIntegrationTests(unittest.TestCase):
    def base_item(self, family):
        return dict(family=family, case="RAM_ONLY", view="train1w_hold1w", boundary="unused",
            graph_prefix="unused", primary_prefix="unused", center="analysis_center.npy", held="held.npy", K=1)

    def test_air_and_tamu_loaders_are_read_only_and_centered_once(self):
        held = np.array([[4., 7.], [8., 10.]])
        center, mask, basis = np.array([1., 2.]), np.ones((2, 2), dtype=bool), np.eye(2)
        air_calls = []
        def air_read(*args):
            air_calls.append(args)
            return held, basis, center, mask, {}, (1, 2)
        loader = SimpleNamespace(read_inputs=air_read)
        y, _, _, _, _ = worker.original_loaded_inputs(self.base_item("epa"), loader, np)
        np.testing.assert_array_equal(y, held - center)
        self.assertEqual(len(air_calls[0]), 4)
        tamu_calls = []
        def tamu_read(view, np_argument):
            tamu_calls.append((view, np_argument))
            return {"held.npy": held, "held_training_observed.npy": mask}, {"node_basis.npy": basis, "analysis_center.npy": center}, (1, 2)
        y, _, _, _, _ = worker.original_loaded_inputs(self.base_item("tamu_load"), SimpleNamespace(read_inputs=tamu_read), np)
        np.testing.assert_array_equal(y, held - center)
        self.assertEqual(len(tamu_calls), 1)

    def test_pems_uses_original_fill_then_analysis_center_not_boundary_z(self):
        target = np.array([[8., np.nan], [3., 15.]])
        mask = np.isfinite(target)
        impute, center = np.array([.2, .7]), np.array([.1, .4])
        original_path = SCRIPTS / "run_stage1b_pems_l0_fixed_basis_held_20261018.py"
        spec = importlib.util.spec_from_file_location("ram_original_pems_reader", original_path)
        original = importlib.util.module_from_spec(spec); spec.loader.exec_module(original)
        calls = []
        def read(np_argument):
            calls.append(np_argument)
            return {"held.npy": target, "held_training_observed.npy": mask}, {
                "node_basis.npy": np.eye(2), "analysis_center.npy": center, "fitting_impute_log1p.npy": impute}, (1, 2)
        fake = SimpleNamespace(read_inputs=read, fill_held_log1p=original.fill_held_log1p)
        y, actual_mask, _, _, _ = worker.original_loaded_inputs(self.base_item("pems_l0"), fake, np)
        expected = np.array([[np.log1p(8.), .7], [np.log1p(3.), np.log1p(15.)]]) - center
        np.testing.assert_array_equal(y, expected)
        np.testing.assert_array_equal(actual_mask, mask)
        self.assertEqual(len(calls), 1)

    def test_only_scalar_summary_is_published_and_all_eleven_tasks_are_unique(self):
        scalar, detail = worker.scalar_publication(dict(held_rows=3, physical_nodes=2,
            observed_counts=[1, 2], observed_population_sums=[0., 3.], fixed_K=1))
        self.assertNotIn("observed_counts", scalar)
        self.assertNotIn("observed_population_sums", scalar)
        self.assertEqual(detail["observed_counts"], [1, 2])
        self.assertEqual(scalar["observed_coverage"], .5)
        base, _, bindings = dispatch.definitions()
        tasks = [dispatch.task(case, ["node003"]) for case in worker.CASES]
        self.assertEqual(len({row["signature"] for row in tasks}), 11)
        self.assertEqual(len({row["output"] for row in tasks}), 11)
        self.assertEqual(list(bindings), list(worker.CASES))
        for row in tasks:
            self.assertEqual((row["cpu"], row["ram_mib"], row["max_auto_retry"], row["result_sync"]), (1, 4096, 0, False))
            self.assertIn("OPENBLAS_NUM_THREADS=1", row["command"])
            self.assertIn("--case " + row["case"], row["command"])
            self.assertFalse(any("W_dist" in path or "eigenvalues" in path or "control" in path for path in bindings[row["case"]]["inputs"]))
        parsed = json.loads(json.dumps(dict(cases={case: {} for case in worker.CASES}), sort_keys=True))
        self.assertEqual(set(parsed["cases"]), set(worker.CASES))


if __name__ == "__main__":
    unittest.main()
