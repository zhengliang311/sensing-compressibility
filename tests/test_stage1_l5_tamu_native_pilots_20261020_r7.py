"""Only the new native-cache metadata and fixed two-pilot scope contracts."""
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas
import scipy.sparse as sparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import stage1_l5_tamu_native_reader_20261020_r7 as worker
import prepare_submit_stage1_l5_tamu_native_pilots_once_20261020_r7 as dispatch


class NativePilotContracts(unittest.TestCase):
    def cache(self):
        coords = pandas.DataFrame({"zone": pandas.array(["a", None], dtype=pandas.StringDtype(storage="python", na_value=float("nan")))}, index=[1001, 1002])
        weight = sparse.csr_matrix([[0., 2.], [2., 0.]])
        value = dict(X=np.arange(6, dtype=np.float64).reshape(3, 2), coords=coords, dates=pandas.date_range("2016-01-01", periods=3, freq="h"), W_layer5=[weight])
        value.update({key: weight for key in ("W_road", "W_dist", "W_corr", "W_mi", "W_gran")})
        return value

    def test_native_nan_metadata_and_values_remain(self):
        cache = self.cache(); before = cache["X"].copy(); weights = cache["W_corr"].data.copy()
        observed = worker.native_cache_metadata(cache, dict(N=2, T=3), np=np, pandas=pandas, sparse=sparse)
        self.assertTrue(observed["native_full_cache_load_completed"])
        self.assertEqual(observed["original_coords_string_columns"][0]["na_value"], "NaN")
        np.testing.assert_array_equal(cache["X"], before)
        np.testing.assert_array_equal(cache["W_corr"].data, weights)
        self.assertFalse(observed["cache_metadata_coerced"])

    def test_original_float64_is_not_silently_coerced(self):
        cache = self.cache(); cache["X"] = cache["X"].astype(np.float32)
        with self.assertRaisesRegex(ValueError, "float64"):
            worker.native_cache_metadata(cache, dict(N=2, T=3), np=np, pandas=pandas, sparse=sparse)

    def test_only_two_pilots_are_released(self):
        config, pilots = dispatch.definition()
        self.assertEqual(tuple(row["target"]["key"] for row in pilots), worker.PILOTS)
        self.assertEqual(len(config["targets"]) - len(pilots), 21)
        self.assertEqual({row["target"]["case"]: sum(item["target"]["case"]==row["target"]["case"] and item["phase"]!="pilot" for item in config["targets"]) for row in pilots}, {"tamu_load": 9, "tamu_v2k": 12})
        self.assertTrue(all(row["original_failed_task_id"] and row["original_output"] != row["target"]["output"] for row in config["targets"]))


if __name__ == "__main__":
    unittest.main()
