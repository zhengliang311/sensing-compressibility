"""FIRST focused tests of new descriptor arithmetic and fixed five-case binding."""
import ast
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import numpy as np

REVISION = Path(__file__).resolve().parents[1] / "scripts/revision"
sys.path.insert(0, str(REVISION))
import stage1b_five_saved_training_descriptors_20261030_r1 as worker
import prepare_submit_stage1b_five_saved_training_descriptors_once_20261030_r1 as dispatch


class NewSavedTrainingDescriptorTests(unittest.TestCase):
    def test_saved_original_K_tail_gap_and_coherence(self):
        eigenvalues = np.array([0., 1., 2.])
        basis = np.eye(3)
        tail = np.array([3., 1., 0.])
        result = worker.descriptors(eigenvalues, basis, tail, 10., 2, [1, 2, 3], np=np)
        self.assertEqual(result["original_K_tail_energy"], 1.)
        self.assertEqual(result["original_K_tail_fraction"], .1)
        self.assertEqual(result["original_K_external_eigengap"], 1.)
        self.assertEqual(result["original_K_coherence"], 1.5)
        self.assertTrue(result["original_K_certified_block_end"])
        repeated = worker.descriptors(np.array([0., 1., 1.]), basis, tail, 10., 2, [1, 3], np=np)
        self.assertEqual(repeated["block_status"], "NOT_IDENTIFIED_AT_ORIGINAL_K")
        self.assertIsNone(repeated["original_K_coherence"])
        full = worker.descriptors(eigenvalues, basis, tail, 10., 3, [1, 2, 3], np=np)
        self.assertEqual(full["original_K_coherence"], 1.)
        self.assertIsNone(full["original_K_external_eigengap"])

    def test_exact_five_training_sources_and_short_task_contract(self):
        dispatch.definition()
        self.assertEqual(tuple(dispatch.bindings.CASES), worker.CASES)
        self.assertEqual(dispatch.NODES, ("node002", "node003", "node006"))
        self.assertTrue(dispatch.ROOT.startswith("/home/"))
        for case in worker.CASES:
            paths = worker.input_paths(case, dispatch.bindings)
            self.assertEqual(len(paths), 5)
            self.assertTrue(all("full_training" in path for path in paths))
            self.assertFalse(any("observed" in path or "held" in path or "future" in path for path in paths))
            task = dispatch.task(case, ["node003"])
            self.assertEqual(task["argv"][task["argv"].index("--cpu") + 1], "1")
            self.assertEqual(task["argv"][task["argv"].index("--ram-mb") + 1], "4096")
            self.assertEqual(task["max_auto_retry"], 0)
            self.assertFalse(task["result_sync"])
            self.assertIn("timeout 300s", task["command"])

    def test_source_310_and_result_retention_before_failure(self):
        for path in (Path(worker.__file__), Path(dispatch.__file__)):
            ast.parse(path.read_bytes(), feature_version=(3, 10))
        ast.parse(dispatch.INSTALL, feature_version=(3, 10))
        ast.parse(dispatch.VISIBILITY, feature_version=(3, 10))
        reply = SimpleNamespace(returncode=2, stdout="incomplete Result", stderr="")
        with patch.object(dispatch, "save") as save, patch.object(dispatch.json, "loads", wraps=json.loads) as loads:
            with self.assertRaisesRegex(RuntimeError, "no later remote/queue/replay"):
                dispatch.retain("one_result", reply, "GPU2")
            self.assertEqual(save.call_args.args[1]["stdout"], reply.stdout)
            loads.assert_not_called()


if __name__ == "__main__":
    unittest.main()
