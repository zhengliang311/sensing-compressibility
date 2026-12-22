"""First small cases for the actual-source full-training ranking publisher."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage1b_full_training_complete_ranking_20261020_r1 as worker
from scripts.revision import stage2_stage1_guided_complete_ranking as core


def synthetic_identities(basis):
    # Only new synthetic inputs are hashed to exercise the unchanged public
    # reference. The production publisher never constructs this audit object.
    return core.TrainingBasisIdentities(scale_id="new_synthetic_example",
        basis_content_sha256=core.basis_content_sha256(basis),
        training_partition_sha256=core.canonical_sha256({"synthetic_training_rows": [0, 1]}),
        node_order_sha256=core.canonical_sha256({"synthetic_rows": list(range(len(basis)))}),
        graph_sha256=core.canonical_sha256({"synthetic_graph": "unit_example"}),
        actionable_bandwidth_sha256=core.canonical_sha256({"synthetic_K": basis.shape[1]}))


class NewFullTrainingRankingTests(unittest.TestCase):
    def test_exact_same_order_as_the_unchanged_public_builder(self):
        basis = np.linalg.qr(np.random.default_rng(27).normal(size=(13, 5)), mode="reduced")[0]
        expected = core.build_stage1_guided_complete_ranking(basis, identities=synthetic_identities(basis))
        actual, ids, summary = worker.complete_order(basis, np.arange(13, dtype=np.int64) + 1000, np=np, core=core)
        np.testing.assert_array_equal(actual, expected.ranking)
        np.testing.assert_array_equal(ids, actual + 1000)
        self.assertEqual(summary["minimum_singular_value_at_K_op"], expected.manifest["coverage"]["minimum_singular_value_at_K_op"])

    def test_original_machine_precision_tie_order_and_one_full_permutation(self):
        basis = np.array([[1., 0.], [1., 0.], [0., 1.], [0., 1.]]) / np.sqrt(2.)
        ranking, _, _ = worker.complete_order(basis, np.array([9, 8, 7, 6], dtype=np.int64), np=np, core=core)
        np.testing.assert_array_equal(ranking, [0, 2, 1, 3])
        np.testing.assert_array_equal(np.sort(ranking), np.arange(4))

    def test_unicode_ids_round_trip_without_integer_conversion_or_axis_sort(self):
        basis = np.linalg.qr(np.random.default_rng(3).normal(size=(6, 2)), mode="reduced")[0]
        ids = np.array(["DE007", "DE002", "DE025", "DE003", "DE001", "DE010"], dtype="<U7")
        ranking, ranked, summary = worker.complete_order(basis, ids, np=np, core=core)
        self.assertEqual(ranked.dtype, ids.dtype)
        np.testing.assert_array_equal(ranked, ids[ranking])
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory)
            worker.publish(output, ranking, ranked, dict(summary=summary), np)
            np.testing.assert_array_equal(np.load(output / "ranked_node_ids.npy", allow_pickle=False), ranked)
            self.assertEqual(json.loads((output / "complete.json").read_text())["artifacts"]["ranked_node_ids.npy"]["dtype"], "<U7")

    def test_all_budgets_share_nested_prefix_and_identifiable_K_prefix(self):
        basis = np.linalg.qr(np.random.default_rng(42).normal(size=(10, 4)), mode="reduced")[0]
        ranking, _, summary = worker.complete_order(basis, np.arange(10, dtype=np.int64), np=np, core=core)
        for lower, upper in ((1, 3), (3, 4), (4, 7), (7, 10)):
            np.testing.assert_array_equal(ranking[:upper][:lower], ranking[:lower])
        self.assertEqual(np.linalg.matrix_rank(basis[ranking[:4]]), 4)
        self.assertTrue(summary["all_budgets_use_prefix_of_this_one_ranking"])

    def test_production_math_never_calls_digest_or_ranking_reconstruction(self):
        basis = np.eye(5, dtype=float)[:, :3]
        with contextlib.ExitStack() as stack:
            for name in ("basis_content_sha256", "canonical_sha256", "ranking_sha256", "ordered_prefix_sha256",
                         "build_stage1_guided_complete_ranking", "verify_complete_ranking_result"):
                stack.enter_context(patch.object(core, name, side_effect=AssertionError("production hash/rebuild")))
            ranking, _, _ = worker.complete_order(basis, np.arange(5, dtype=np.int64), np=np, core=core)
        np.testing.assert_array_equal(np.sort(ranking), np.arange(5))

    def test_fixed_cases_match_the_real_full_view_config_and_default_reads_nothing(self):
        config = json.loads((Path(__file__).resolve().parents[1] / "configs" / (worker.NAME + ".json")).read_text())
        self.assertEqual(set(config["release_cases"]), set(worker.CASES))
        for case, item in worker.CASES.items():
            saved = config["cases"][case]
            self.assertEqual((saved["accepted_graph_task"], saved["N"], saved["K"], saved["axis_dtype"]),
                             (item["task"], item["N"], item["K"], item["dtype"]))
            graph, boundary, _ = worker.paths_for(case)
            self.assertEqual(str(graph), str(worker.ROOT / saved["graph_relative_directory"]))
            self.assertEqual(str(boundary), str(worker.ROOT / saved["boundary_relative_directory"]))
        with patch.object(worker, "read_inputs", side_effect=AssertionError("input read")), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(worker.run(["--case", "pems_l0"]), 0)


if __name__ == "__main__":
    unittest.main()
