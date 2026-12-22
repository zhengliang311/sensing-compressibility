"""FIRST new saved-fit/prefix contracts: synthetic inputs, no actual predictions."""
import unittest

import numpy as np

from scripts.revision import stage2_epa_88101_sample_lmmse_prefix_binding_20261105_r1 as adapter
from scripts.revision import stage2_train_only_sample_lmmse_validation as core


def synthetic_binding(case):
    item = adapter.CASES[case]; n = item["N"]
    ids = np.asarray(["01-001-%04d" % i for i in range(n)], dtype="U11")
    rows = np.arange(n, dtype="<i8"); ranking = rows[::-1].copy()
    complete = dict(schema=adapter.FIT_NAME, scheduler_task_id=item["fit_task"], case=case,
        state="TRAIN_ONLY_SHRINKAGE_COVARIANCE_PUBLISHED_NOT_SERVICE_ACCEPTANCE",
        source_task="t24652", training_rows=35064, target=dict(N=n, boundary_task=item["boundary_task"]),
        shrinkage_policy=core.SHRINKAGE_POLICY, validation_or_future_read=False,
        budget_or_ranking_or_basis_inputs_used=False, graph_basis_K_ranking_or_preprocessing_refit=False,
        fit_scalars=dict(shrinkage_alpha=.1, spherical_variance=1., dimensionless_delta=10.,
                        dimensionless_beta=1., covariance_rcond_lower_bound=.001))
    arguments = dict(mean_z=np.linspace(-1., 1., n, dtype=np.float64), covariance=np.eye(n, dtype=np.float64),
        physical_node_ids=ids, row_indices=rows, guidance_physical_ids=ids.copy(), complete_ranking_rows=ranking)
    return complete, arguments


class FirstEPAPrefixBinding(unittest.TestCase):
    def test_first_both_real_case_identities_build_original_fit_not_refit(self):
        for case in adapter.CASES:
            complete, args = synthetic_binding(case)
            fit, axes = adapter.bind_saved_fit(case, complete, **args)
            self.assertIs(type(fit), core.ShrinkageCovarianceFit)
            np.testing.assert_array_equal(fit.mean_z, args["mean_z"])
            np.testing.assert_array_equal(fit.covariance, args["covariance"])
            np.testing.assert_array_equal(axes["physical_node_ids"], args["physical_node_ids"])
            self.assertEqual(axes["physical_node_ids"].dtype, np.dtype("U11"))
            self.assertEqual(axes["row_indices"].dtype, np.dtype("int64"))
            self.assertFalse(fit.mean_z.flags.writeable); self.assertFalse(fit.covariance.flags.writeable)
            self.assertTrue(all(not array.flags.writeable for array in axes.values()))
            self.assertTrue(all("\\" not in value for value in adapter.saved_fit_locations(case).values()))
            for name in adapter.FIT_SCALARS: self.assertEqual(getattr(fit, name), complete["fit_scalars"][name])

    def test_first_slice_before_value_access_preserves_mask_zero_and_physical_ids(self):
        case = "L1__full_training"; complete, args = synthetic_binding(case)
        _, axes = adapter.bind_saved_fit(case, complete, **args)
        n = adapter.CASES[case]["N"]; prefix = axes["complete_ranking_rows"][:3]
        full = np.full((4, n), np.nan, dtype=np.float64)
        expected = np.asarray([[0., -1., 2.], [5., 999., -0.], [3., 6., 9.], [8., 2., 1.]], dtype=np.float64)
        full[:, prefix] = expected
        mask = np.zeros((4, n), dtype=bool); mask[:, prefix] = True; mask[1, prefix[1]] = False
        budget, ids = adapter.retained_prefix_input(axes, model_input_z=full, raw_observation_mask=mask,
            input_physical_ids=args["physical_node_ids"], sensor_budget=3)
        self.assertIs(type(budget), core.ValidationBudgetInput)
        np.testing.assert_array_equal(budget.selected_model_input_z, expected)
        np.testing.assert_array_equal(budget.selected_observation_mask, mask[:, prefix])
        np.testing.assert_array_equal(ids, args["physical_node_ids"][prefix])
        self.assertFalse(budget.selected_observation_mask[1, 1])
        self.assertEqual(budget.selected_model_input_z[1, 1], 999.)
        self.assertTrue(np.signbit(budget.selected_model_input_z[1, 2]))
        full[:, :n - 3] = -123456789.
        repeated, _ = adapter.retained_prefix_input(axes, model_input_z=full, raw_observation_mask=mask,
            input_physical_ids=args["physical_node_ids"], sensor_budget=3)
        np.testing.assert_array_equal(repeated.selected_model_input_z, budget.selected_model_input_z)
        self.assertFalse(budget.selected_model_input_z.flags.writeable)
        self.assertFalse(budget.selected_observation_mask.flags.writeable)

    def test_first_wrong_case_or_physical_positional_axis_not_silently_converted(self):
        case = "L1__full_training"; complete, args = synthetic_binding(case)
        for override in (
            dict(guidance_physical_ids=args["guidance_physical_ids"][::-1].copy()),
            dict(row_indices=args["row_indices"] + 1),
            dict(complete_ranking_rows=np.zeros_like(args["row_indices"])),
            dict(physical_node_ids=args["row_indices"]),
        ):
            with self.assertRaises(ValueError): adapter.bind_saved_fit(case, complete, **dict(args, **override))
        wrong = dict(complete, scheduler_task_id="t28713")
        with self.assertRaises(ValueError): adapter.bind_saved_fit(case, wrong, **args)
        _, axes = adapter.bind_saved_fit(case, complete, **args)
        full = np.zeros((2, len(args["row_indices"])), dtype=np.float64)
        with self.assertRaises(ValueError):
            adapter.retained_prefix_input(axes, model_input_z=full, raw_observation_mask=np.ones_like(full, dtype=bool),
                input_physical_ids=args["physical_node_ids"][::-1].copy(), sensor_budget=3)


if __name__ == "__main__": unittest.main(verbosity=2)
