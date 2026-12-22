"""FIRST focused synthetic tests for the reachable EPA L2 grouping limitation."""
import ast
import inspect
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

import numpy as np
import scipy.sparse as sp

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts/revision"))
import stage2_train_only_graph_signal_validation as original
import stage2_epa_l2_lazy_tikhonov_core_20261108_r1 as bounded


def context_fixture():
    n, rows = 6, 20
    rank = np.asarray([4, 1, 5, 0, 3, 2], dtype=np.int64)
    z = np.arange(rows * n, dtype=np.float64).reshape(rows, n) / 13
    mask = np.ones((rows, n), dtype=bool)
    mask[::3, 4] = False
    mask[1::4, 1] = False
    mask[2::5, 5] = False
    mask[0, rank[:3]] = False
    mask[::2, 2] = False
    z[~mask] = 987.0
    edges = np.diag(np.ones(n - 1), 1) + np.diag(np.ones(n - 1), -1)
    laplacian = sp.csr_matrix(np.diag(edges.sum(axis=1)) - edges)
    return SimpleNamespace(
        node_ids=np.arange(n), complete_ranking=rank,
        training_model_input_z=z, training_observation_mask=mask,
        training_scale_transformed=np.asarray([2., 3., 5., 7., 11., 13.]),
        laplacian=laplacian,
        training_tuning_folds=tuple(
            original.TrainingTuningFold("training" + str(2018 + i), np.arange(5 * i, 5 * (i + 1)))
            for i in range(4)
        ),
        lambda_grid=original.DEFAULT_LAMBDA_GRID,
    )


class FirstBoundedTikhonovGrouping(unittest.TestCase):
    def test_first_original_pattern_and_row_order_preserved(self):
        rng = np.random.default_rng(1108)
        mask = rng.random((700, 11)) > .35
        mask[:5] = False
        mask[5:10] = True
        mask[10:20] = mask[20:30]
        expected = original._availability_groups(mask)
        iterator = bounded._tikhonov_availability_groups(mask)
        self.assertTrue(inspect.isgenerator(iterator))
        rows_seen = []
        for (rows, available), (old_rows, old_available) in zip(iterator, expected, strict=True):
            np.testing.assert_array_equal(rows, old_rows)
            np.testing.assert_array_equal(available, old_available)
            rows_seen.extend(rows.tolist())
        self.assertEqual(sorted(rows_seen), list(range(len(mask))))

    def test_first_more_than_4096_groups_are_complete_and_lazy(self):
        bits = np.arange(4097, dtype=np.uint16)[:, None]
        mask = ((bits >> np.arange(13, dtype=np.uint16)) & 1).astype(bool)
        mask = np.concatenate([mask, mask[:13]], axis=0)
        iterator = bounded._tikhonov_availability_groups(mask)
        first_rows, first_available = next(iterator)
        state = iterator.gi_frame.f_locals
        self.assertNotIn("packed", state)
        self.assertNotIn("unique", state)
        self.assertNotIn("inverse", state)
        self.assertTrue(np.shares_memory(first_rows, state["order"]))
        # The retained grouping index has one row order and two pattern vectors.
        index_bytes = sum(state[key].nbytes for key in ("order", "first", "offsets"))
        self.assertLessEqual(index_bytes, (3 * len(mask) + 1) * np.dtype(np.intp).itemsize)
        seen = np.zeros(len(mask), dtype=np.int64)
        seen[first_rows] += 1
        self.assertEqual(len(first_available), 0)
        count = 1
        for rows, available in iterator:
            seen[rows] += 1
            np.testing.assert_array_equal(mask[rows], np.broadcast_to(mask[rows[0]], (len(rows), mask.shape[1])))
            np.testing.assert_array_equal(available, np.flatnonzero(mask[rows[0]]))
            count += 1
        self.assertEqual(count, 4097)
        np.testing.assert_array_equal(seen, np.ones(len(mask), dtype=np.int64))

    def test_first_numerical_predictions_pooling_and_selected_lambda_unchanged(self):
        context = context_fixture()
        prefix = context.complete_ranking[:3]
        inputs = context.training_model_input_z[:, prefix].copy()
        mask = context.training_observation_mask[:, prefix].copy()
        for lam in original.DEFAULT_LAMBDA_GRID:
            old_prediction, old_diagnostics = original._tikhonov_z(context, inputs, mask, lam=lam)
            prediction, diagnostics = bounded._tikhonov_z(context, inputs, mask, lam=lam)
            np.testing.assert_array_equal(prediction, old_prediction)
            self.assertEqual(diagnostics, old_diagnostics)
        old_choice, old_curve = original._select_tikhonov_lambda(context, k=3)
        choice, curve = bounded._select_tikhonov_lambda(context, k=3)
        self.assertEqual((choice, curve), (old_choice, old_curve))
        self.assertEqual(len(curve), 7)
        for row in curve:
            self.assertEqual(len(row["folds"]), 4)
            self.assertEqual(row["pooled_scored_observation_count"], sum(f["scored_observation_count"] for f in row["folds"]))
            self.assertEqual(row["pooled_sum_squared_error_centered_transformed"], sum(f["sum_squared_error_centered_transformed"] for f in row["folds"]))

    def test_first_solver_reaches_all_4097_patterns_without_clipping(self):
        n = 13
        bits = np.arange(4097, dtype=np.uint16)[:, None]
        mask = ((bits >> np.arange(n, dtype=np.uint16)) & 1).astype(bool)
        rank = np.arange(n - 1, -1, -1, dtype=np.int64)
        selected = np.arange(mask.size, dtype=np.float64).reshape(mask.shape) / 97
        selected[~mask] = 12345.
        scale = np.arange(1, n + 1, dtype=np.float64)
        context = SimpleNamespace(node_ids=np.arange(n), complete_ranking=rank,
            training_scale_transformed=scale, laplacian=sp.csr_matrix((n, n), dtype=np.float64))
        prediction, diagnostics = bounded._tikhonov_z(context, selected, mask, lam=1.)
        expected = np.zeros_like(prediction)
        expected[:, rank] = np.where(mask, selected * scale[rank] / (1 + original.TIKHONOV_RIDGE), 0.)
        np.testing.assert_allclose(prediction, expected, rtol=2e-15, atol=1e-12)
        self.assertEqual(diagnostics["availability_pattern_count"], 4097)
        self.assertEqual(diagnostics["empty_availability_observation_count"], 1)
        self.assertLessEqual(diagnostics["maximum_solve_backward_error"], original.TIKHONOV_SOLVE_BACKWARD_ERROR_MAX)

    def test_first_source_delta_only_tikhonov_grouping_not_strict_or_selector(self):
        old_tree = ast.parse((ROOT / "scripts/revision/stage2_train_only_graph_signal_validation.py").read_text(encoding="utf-8"))
        new_tree = ast.parse((ROOT / "scripts/revision/stage2_epa_l2_lazy_tikhonov_core_20261108_r1.py").read_text(encoding="utf-8"))
        old_defs = {n.name: ast.dump(n, include_attributes=False) for n in old_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        new_defs = {n.name: ast.dump(n, include_attributes=False) for n in new_tree.body if isinstance(n, (ast.FunctionDef, ast.ClassDef))}
        self.assertEqual(set(new_defs) - set(old_defs), {"_tikhonov_availability_groups"})
        for name in old_defs:
            if name != "_tikhonov_z":
                self.assertEqual(new_defs[name], old_defs[name], name)
        for key in ("MAX_UNIQUE_AVAILABILITY_PATTERNS", "TIKHONOV_RIDGE", "TIKHONOV_SOLVE_BACKWARD_ERROR_MAX", "SOLVE_CHUNK_SIZE", "DEFAULT_LAMBDA_GRID"):
            self.assertEqual(getattr(bounded, key), getattr(original, key))


if __name__ == "__main__":
    unittest.main()
