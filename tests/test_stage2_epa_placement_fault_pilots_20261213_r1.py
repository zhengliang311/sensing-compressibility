"""Synthetic contracts for control outages and matched four-cell daily losses."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from scripts.revision import stage2_epa_placement_fault_pilots_20261213_r1 as worker
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as placement
from scripts.revision import stage2_epa_persistent_fault_inputs_20261125_r1 as fault
from scripts.revision import stage2_train_only_sample_lmmse_validation as kernel
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as scoring


def example():
    # Row 0 fails; row 1 survives except at t=0; row 2 is the sentinel and missing once.
    mask = np.ones((8760, 3), dtype=bool)
    mask[0, 1] = mask[1, 2] = False
    truth = np.tile([2., 4., 1.], (8760, 1))
    truth[~mask] = np.nan
    z = truth.copy()
    z[:, 0] = 1e6   # a leak from the failed input would dominate the SSE
    fit = SimpleNamespace(mean_z=np.zeros(3), covariance=np.eye(3), covariance_rcond_lower_bound=1.)
    binding = SimpleNamespace(physical_ids=np.arange(3), sentinel_rows=np.array([2]), fit=fit,
                              training_center_transformed=np.zeros(3), training_scale_transformed=np.ones(3),
                              inverse_transform="identity")
    loaded = SimpleNamespace(binding=binding, raw_mask=mask, model_input_z=z,
                             timestamps_us=placement.START_US + np.arange(8760, dtype=np.int64) * 3600_000_000)
    direct = [dict(owner_key="A", selected_rows=[1, 0], failed_rows=[0], survivors=[1])]
    columns = dict(all_network=0, fixed_sentinel=1)
    pairs = [dict(control_key=key, control_fault_owner="A", primary_normal=columns, primary_fault=columns,
                  control_normal=columns) for key in ("A", "B")]
    counts = np.tile([72, 24], (365, 1))
    counts[0] = [70, 23]
    references = {role: dict(valid_count=counts.copy(), model_sse=np.tile(loss, (365, 1)))
                  for role, loss in (("normal_primary", [20., 10.]), ("normal_controls", [60., 20.]),
                                     ("primary_fault", [90., 30.]))}
    cfg = dict(budget=2, nominal_new_view_columns=4, valid_counts=[26278, 8759])
    return dict(cfg=cfg, direct=direct, pairs=pairs, references=references, loaded=loaded,
                fault=fault, placement=placement, kernel=kernel, scoring=scoring, truth_loader=Mock(return_value=truth))


class PilotTests(unittest.TestCase):
    def test_planning_input_not_a_release_and_no_alternate_budget_or_source(self):
        path = Path(__file__).resolve().parents[1] / "configs" / (worker.NAME + ".json")
        spec = json.loads(path.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ValueError, "reviewed"):
            worker.validate_spec(spec)
        # In-memory only: test both fixed allowed paths and coordinates.
        spec.update(state="REVIEWED_TWO_PILOT_INPUTS", production_ready=True)
        worker.validate_spec(spec)
        for case in worker.CASES:
            files = SimpleNamespace(source_inputs=lambda case: {})
            inputs = worker.source_inputs(case, spec, files)
            self.assertEqual(len(inputs), 19)
            self.assertTrue(all(v["path"].startswith(spec["data_root"] + "/") for v in inputs.values()))
            self.assertEqual(inputs["primary_fault.model_sse"]["path"], spec["data_root"] + "/" +
                             spec["cases"][case]["primary_fault"]["directory"] + "/model_sse.npy")
        spec["cases"][worker.CASES[1]]["budget"] = 62
        with self.assertRaisesRegex(ValueError, "coordinates"):
            worker.validate_spec(spec)
        spec["cases"][worker.CASES[1]]["budget"] = 94
        spec["cases"][worker.CASES[0]]["primary_fault"]["directory"] = "other"
        with self.assertRaisesRegex(ValueError, "source roles"):
            worker.validate_spec(spec)

    def test_real_kernel_on_synthetic_data_counts_signs_and_nominal_reuse(self):
        data = example()
        original = data["loaded"].raw_mask.copy()
        with patch.object(placement, "predict_selected", wraps=placement.predict_selected) as predict:
            arrays, records = worker.evaluate(**data)
        self.assertEqual(predict.call_count, 1)
        data["truth_loader"].assert_called_once()
        np.testing.assert_array_equal(data["loaded"].raw_mask, original)
        self.assertFalse(predict.call_args.args[3][:, 0].any())
        np.testing.assert_array_equal(arrays["valid_count"][0], [70, 23])
        np.testing.assert_array_equal(arrays["model_sse"][0], [119., 23.])
        np.testing.assert_array_equal(arrays["position_delta_sse"][0], [29., -7., 29., -7.])
        np.testing.assert_array_equal(arrays["degradation_delta_sse"][0], [-11., -17., -11., -17.])
        point = records["contrasts"][0]
        self.assertAlmostEqual(point["position_gain"], (30 * 365 - 1) / 26278)
        self.assertAlmostEqual(point["degradation_difference"], (-10 * 365 - 1) / 26278)
        self.assertEqual([c["control_fault_column"] for c in records["contrasts"]], [0, 1, 0, 1])
        json.dumps(records, allow_nan=False)

    def test_equal_annual_counts_but_wrong_days_rejected_before_prediction(self):
        for role in worker.REFS:
            with self.subTest(role=role):
                data = example()
                counts = data["references"][role]["valid_count"]
                counts[[0, 1]] = counts[[1, 0]]
                with self.assertRaisesRegex(ValueError, "daily truth"):
                    worker.evaluate(**data)
                data["truth_loader"].assert_not_called()

    def test_failed_observation_substitution_or_wrong_owner_rejected(self):
        data = example()
        data["direct"][0]["survivors"] = [1, 0]
        with self.assertRaisesRegex(ValueError, "failed station"):
            worker.evaluate(**data)
        data = example()
        data["pairs"][1]["control_fault_owner"] = "B"
        with self.assertRaisesRegex(ValueError, "missing or repeated"):
            worker.evaluate(**data)

    def test_numerical_failure_before_truth_loading(self):
        data = example()
        bad = dict(maximum_normalized_backward_error=1e-8, maximum_conservative_forward_error_bound=1e-6)
        with patch.object(placement, "predict_selected", return_value=(None, bad)):
            with self.assertRaisesRegex(ValueError, "numerical"):
                worker.evaluate(**data)
        data["truth_loader"].assert_not_called()
