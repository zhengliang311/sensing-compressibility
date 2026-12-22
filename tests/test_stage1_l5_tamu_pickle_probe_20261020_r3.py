"""First synthetic contracts for the new non-converting pickle probe."""
import importlib.util
import io
import pickle
from pathlib import Path
import unittest

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/stage1_l5_tamu_pickle_probe_20261020_r3.py"
SPEC = importlib.util.spec_from_file_location("tamu_pickle_probe", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ProbeContracts(unittest.TestCase):
    def test_extra_nan_argument_is_observed_not_discarded(self):
        raw = b"cpandas.core.arrays.string_\nStringDtype\n(Vpython\nFnan\ntR."
        result = MODULE.probe_stream(io.BytesIO(raw))
        self.assertEqual(result["state"], "ORIGINAL_STRING_DTYPE_REDUCER_OBSERVED_ONLY")
        self.assertEqual([value["value"] for value in result["arguments"]], ["python", "NaN"])
        self.assertFalse(result["original_string_dtype_constructed"])
        self.assertFalse(result["cache_load_completed"])

    def test_old_single_argument_is_distinct(self):
        raw = b"cpandas.core.arrays.string_\nStringDtype\n(Vpython\ntR."
        result = MODULE.probe_stream(io.BytesIO(raw))
        self.assertEqual(len(result["arguments"]), 1)
        self.assertEqual(result["keyword_arguments"], {})

    def test_unrelated_original_pickle_is_not_modified(self):
        original = dict(marker=[1, 2, 3])
        result = MODULE.probe_stream(io.BytesIO(pickle.dumps(original)))
        self.assertEqual(result["state"], "STRING_DTYPE_REDUCER_NOT_ENCOUNTERED_HOLD")
        self.assertTrue(result["cache_load_completed"])


if __name__ == "__main__":
    unittest.main()
