import copy
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts/revision"))
import merge_stage1b_all_single_layer_samek_scalars_once_20261020_r3 as merge


class NewScalarMergeContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = merge.readback.dispatch.definition()
        cls.records = [json.loads((merge.readback.DESTINATION / case / "complete.json").read_text())
                       for case in cls.config["cases"]]

    def test_missing_or_repeated_actual_coordinate_rejected(self):
        records = copy.deepcopy(self.records)
        records[-1] = records[0]
        with self.assertRaises(ValueError):
            merge.converge(records, self.config)

    def test_paired_delta_from_another_main_rejected(self):
        records = copy.deepcopy(self.records)
        records[0]["single_layers"]["W_mi"]["result"]["delta_multilayer_minus_single_bounds"] = [0.0, 0.0]
        with self.assertRaises(ValueError):
            merge.converge(records, self.config)

    def test_reported_residual_above_original_limit_rejected(self):
        records = copy.deepcopy(self.records)
        records[0]["single_layers"]["W_mi"]["result"]["maximum_relative_residual"] = 2e-7
        with self.assertRaises(ValueError):
            merge.converge(records, self.config)


if __name__ == "__main__":
    unittest.main()
