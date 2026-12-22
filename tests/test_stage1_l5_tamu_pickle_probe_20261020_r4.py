"""First real pandas pickle-opcode contracts for the linked reducer probe."""
import importlib.util
import io
from pathlib import Path
import pickle
import unittest

import pandas as pd

PATH = Path(__file__).resolve().parents[1] / "scripts/revision/stage1_l5_tamu_pickle_probe_20261020_r4.py"
SPEC = importlib.util.spec_from_file_location("linked_tamu_pickle_probe", PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class ActualPandasReducerContracts(unittest.TestCase):
    def test_actual_public_global_and_nan_are_captured(self):
        original = pd.StringDtype(storage="python", na_value=float("nan"))
        result = MODULE.probe_stream(io.BytesIO(pickle.dumps(original, protocol=4)))
        self.assertEqual(result["resolved_constructor_global"], {"module": "pandas", "name": "StringDtype"})
        self.assertEqual([item["value"] for item in result["arguments"]], ["python", "NaN"])
        self.assertFalse(result["cache_load_completed"])
        self.assertFalse(result["original_string_dtype_constructed"])

    def test_actual_pd_na_is_not_changed_to_nan(self):
        original = pd.StringDtype(storage="python", na_value=pd.NA)
        result = MODULE.probe_stream(io.BytesIO(pickle.dumps(original, protocol=4)))
        self.assertEqual(result["arguments"][1]["value"], "pd.NA")
        self.assertEqual(result["arguments"][1]["type_name"], "NAType")

    def test_private_alias_resolves_by_actual_type_too(self):
        raw = b"cpandas.core.arrays.string_\nStringDtype\n(Vpython\nFnan\ntR."
        result = MODULE.probe_stream(io.BytesIO(raw))
        self.assertEqual(result["resolved_constructor_global"]["module"], "pandas.core.arrays.string_")
        self.assertEqual(result["arguments"][1]["value"], "NaN")


if __name__ == "__main__":
    unittest.main()
