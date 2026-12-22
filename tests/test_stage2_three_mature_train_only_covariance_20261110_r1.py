"""First narrow binding tests; no remote requests or scientific data arrays."""
import copy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock

import numpy as np

from scripts.revision import stage2_three_mature_train_only_covariance_20261110_r1 as fit

ROOT = Path(__file__).resolve().parents[1]
ORIGINALS = {
    "eea_l0": ("logs/stage1b_eea_boundary_originals_20261017_r1", "full_training__manifest.json", "t12114"),
    "webtris_l0": ("logs/stage1b_webtris_boundary_originals_20261017_r1", "full_training__manifest.json", "t12115"),
    "tamu_load_l0": ("logs/stage1b_tamu_load_t8507_boundary_originals_20261018_r1", "full_training/manifest.json", "t12116")}


def metadata(case):
    directory, manifest, task = ORIGINALS[case]
    paths = [ROOT/directory/manifest, ROOT/directory/"complete.json",
        ROOT/"logs/sensing_seq6_and_five_guidance_originals_20261020_r3"/task/"complete.json"]
    return [json.loads(path.read_text(encoding="utf-8")) for path in paths]


def synthetic_training():
    s = dict(fit.specification("eea_l0"), N=2, rows=3, count=5,
        first="2018-01-01T00:00:00.000000", last="2018-01-01T02:00:00.000000")
    ids = np.array(["DE00001","DE00002"], dtype="U7")
    arrays = dict(model=np.array([[1.,2.],[3.,2.],[5.,6.]]),
        mask=np.array([[True,True],[True,False],[True,True]]), ids=ids, guidance_physical_ids=ids.copy(),
        timestamps=np.arange(np.datetime64("2018-01-01T00","h"),np.datetime64("2018-01-01T03","h"))
            .astype("datetime64[us]").astype(np.int64), center=np.array([10.,20.]), scale=np.array([2.,3.]))
    return s, arrays


class OwnTrainingBindings(unittest.TestCase):
    def test_original_small_metadata_join_for_each_case(self):
        for case in fit.CASES:
            with self.subTest(case=case):
                records = metadata(case)
                self.assertEqual(fit.validate_metadata(case, *records), records[0]["summary"])
                self.assertEqual(records[0]["summary"][fit.CASES[case]["count_field"]], fit.CASES[case]["count"])

    def test_wrong_training_view_axis_and_coordinate_do_not_join(self):
        for case in fit.CASES:
            records = metadata(case)
            wrong = copy.deepcopy(records); wrong[0]["summary"]["name"] = "held"
            with self.assertRaises(ValueError): fit.validate_metadata(case, *wrong)
            wrong = copy.deepcopy(records); wrong[0]["artifacts"][fit.CASES[case]["model"]]["shape"][1] += 1
            with self.assertRaises(ValueError): fit.validate_metadata(case, *wrong)
            wrong = copy.deepcopy(records); wrong[2]["source_definition"]["preprocessing"]["boundary_coordinate"] = "EPA_z"
            with self.assertRaises(ValueError): fit.validate_metadata(case, *wrong)

    def test_synthetic_model_mask_calendar_physical_id_and_inverse_parameter_binding(self):
        s, arrays = synthetic_training()
        self.assertIs(fit.validate_training_arrays(s, arrays), arrays["model"])
        for role, value in (("guidance_physical_ids", arrays["ids"][::-1]),
                ("mask", np.ones((3,2),dtype=bool)), ("timestamps", arrays["timestamps"]+1),
                ("scale", np.array([0.,1.])), ("model", np.full((3,2),np.nan))):
            with self.subTest(role=role), self.assertRaises(ValueError):
                fit.validate_training_arrays(s, dict(arrays, **{role:value}))
        # A causal fill at a missing cell is part of the accepted model coordinate,
        # but the False observation mask is neither removed nor made true.
        self.assertFalse(arrays["mask"][1,1]); self.assertEqual(arrays["model"][1,1],2.)

    def test_existing_direct_training_math_receives_unchanged_matrix_only(self):
        _, arrays = synthetic_training(); expected = object()
        numerical = Mock()
        numerical.fit_training_covariance.return_value = expected
        numerical.read_inputs.side_effect = AssertionError("old case-specific input reader must not run")
        numerical.publish.side_effect = AssertionError("old publisher must not run")
        self.assertIs(fit.fit_bound_training(arrays["model"], numerical), expected)
        numerical.fit_training_covariance.assert_called_once_with(arrays["model"], np=np)
        numerical.read_inputs.assert_not_called(); numerical.publish.assert_not_called()

    def test_fixed_configuration_and_minimal_training_only_path_sets(self):
        config = json.loads((ROOT/"configs"/(fit.NAME+".json")).read_text(encoding="utf-8"))
        self.assertEqual(config, fit.binding_definition())
        self.assertEqual([fit.CASES[c]["N"] for c in fit.CASES], [146,743,1125])
        for case in fit.CASES:
            paths = fit.source_inputs(case)
            self.assertEqual(len(paths),11 if case=="eea_l0" else 10)
            self.assertEqual(len(paths),len({r["path"] for r in paths.values()}))
            self.assertEqual(paths["math_source"]["path"],fit.MATH_PATH.as_posix())
            for item in paths.values():
                self.assertNotIn("\\",item["path"])
                self.assertFalse(any(term in item["path"] for term in
                    ("validation_", "held_", "future_", "ranking.npy", "node_basis.npy", "/data/stage2_epa_")))
        self.assertEqual(fit.CASES["eea_l0"]["inverse"],"identity")
        self.assertEqual(fit.CASES["webtris_l0"]["inverse"],"expm1")
        self.assertIsNone(fit.CASES["tamu_load_l0"]["scale"])


if __name__ == "__main__": unittest.main()
