"""First RAM contract for the eight fixed diagnostic dispatch descriptions."""
import importlib.util
from pathlib import Path
import sys
import unittest

SOURCE = Path(__file__).resolve().parents[1] / "scripts/revision/prepare_submit_stage1b_epa_source_semantics_once_20261022_r1.py"
spec = importlib.util.spec_from_file_location("epa_semantics_dispatch_new", SOURCE)
controller = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = controller
spec.loader.exec_module(controller)


class NewDescriptionContract(unittest.TestCase):
    def test_actual_training_header_binding_and_eight_unstaged_cpu_shards(self):
        inputs = controller.bound_inputs()
        self.assertEqual(len(inputs), 8)
        self.assertEqual({key.rsplit("_", 1)[1] for key in controller.worker.SPECS}, {"2018", "2019", "2020", "2021"})
        self.assertEqual(inputs[3]["csv_member"], "hourly_88101_2021/hourly_88101_2021.csv")
        descriptions = [controller.description(key, ["node002", "node006"]) for key in controller.worker.SPECS]
        self.assertEqual(len({row["signature"] for row in descriptions}), 8)
        for row in descriptions:
            self.assertEqual((row["cpu"], row["ram_mib"], row["result_sync"]), (1, 4096, False))
            self.assertEqual(row["argv"][row["argv"].index("--max-auto-retry") + 1], "0")
            self.assertEqual(row["argv"][row["argv"].index("--env-spec") + 1], "none")
            self.assertNotIn("node001", row["allowed_nodes"])
            self.assertIn("OPENBLAS_NUM_THREADS=1", row["command"])
            self.assertNotIn("2022.zip", row["command"])


if __name__ == "__main__":
    unittest.main()
