"""First narrow tests of new L5 coordinate/one-decomposition diagnostics."""
import importlib.util
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

import numpy as np
import scipy.sparse as sp

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL))
from scripts.revision import stage1_l5_ablation as l5

SOURCE = LOCAL / "scripts/revision/stage1_l5_missing_three_scales_20261020_r2.py"
SPEC = importlib.util.spec_from_file_location(SOURCE.stem, SOURCE)
worker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(worker)


class NewL5ShardTests(unittest.TestCase):
    def test_exact33_l5_only_coordinates_and_epsilon_not_duplicated(self):
        config = json.loads((LOCAL / ("configs/" + worker.NAME + ".json")).read_text(encoding="utf-8"))
        targets = worker.coordinates(config, l5=l5, local_root=LOCAL)
        self.assertEqual(len(targets), 33)
        self.assertEqual(len({(row["scale_id"], row["subset"], row["omega"]) for row in targets}), 33)
        self.assertEqual([sum(row["case"] == case for row in targets) for case in config["cases"]], [10, 13, 10])
        self.assertTrue(all("L5" in row["subset"].split("+") and "epsilon" not in row for row in targets))

    def test_original_solver_branch_called_once_not_second_validator(self):
        matrix = sp.eye(6, format="csr")
        s1 = Mock()
        s1.low_spectrum.return_value = (np.ones(3), np.eye(6, 3), False)
        _, _, _, complete, call = worker.decomposition([matrix], cap=3, omega=1.0, s1=s1)
        s1.low_spectrum.assert_called_once_with(matrix, 3)
        self.assertFalse(complete)
        self.assertIn("tol_1e-5", call)
        s1.decompose_super_laplacian.assert_not_called()
        s1.super_laplacian.return_value = matrix
        s1.decompose_super_laplacian.return_value = (np.ones(3), np.eye(6, 3))
        worker.decomposition([matrix, matrix], cap=3, omega=5.0, s1=s1)
        s1.decompose_super_laplacian.assert_called_once_with(matrix, n_modes=3, solver="eigsh-sm")

    def test_actual_same_decomposition_residual_and_gram_not_solver_zero(self):
        basis = np.eye(2)
        values = np.asarray([0.0, 1.0])
        good = worker.same_decomposition_quality(sp.diags(values, format="csr"), values, basis, np=np)
        self.assertTrue(good["numerical_candidate"])
        bad_residual = worker.same_decomposition_quality(sp.diags([0.0, 2.0], format="csr"), values, basis, np=np)
        self.assertFalse(bad_residual["numerical_candidate"])
        self.assertEqual(bad_residual["maximum_relative_residual"], 1.0)
        bad_gram = worker.same_decomposition_quality(sp.diags(values, format="csr"), values, np.diag([1.0, 2.0]), np=np)
        self.assertFalse(bad_gram["numerical_candidate"])
        self.assertEqual(bad_gram["gram_max_abs_error"], 3.0)


if __name__ == "__main__":
    unittest.main()
