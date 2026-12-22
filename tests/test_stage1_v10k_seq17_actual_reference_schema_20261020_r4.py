import copy
import importlib
import json
from pathlib import Path
import sys
import unittest

LOCAL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(LOCAL / "scripts/revision"))
worker = importlib.import_module("stage1_v10k_seq17_replacement_tree_scalar_20261020_r4")
original = importlib.import_module("stage1_v10k_postpilot_parent_comparison_20261007")
tree = importlib.import_module("stage1_v10k_seq17_replacement_tree_scalar_20261020_r3")
dispatch = importlib.import_module("prepare_submit_stage1_v10k_seq17_replacement_tree_once_20261020_r4")
readback = importlib.import_module("readback_stage1_v10k_seq17_replacement_tree_once_20261020_r4")


class ActualReferenceSchemaDelta(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        capture = json.loads((LOCAL / "logs/stage1_t7322_terminal_small_text_observation_20261018_r1.disposition.json").read_text())
        cls.record = capture["observation"]["staging_summary_json"]
        cls.summary = json.loads(cls.record["text"])
        cls.binding = dispatch.definition()

    def test_complete_real6748byte_reference_without_matrix_digest_is_bound(self):
        self.assertTrue(self.record["complete_text"])
        self.assertEqual(len(self.record["text"].encode("utf-8")), 6748)
        self.assertNotIn("matrix_sha256", self.summary)
        worker.validate_binding(self.binding, original, tree)
        facts = worker.validate_reference_summary(self.summary, self.binding, original)
        self.assertFalse(facts["matrix_digest_from_reference_summary_claimed"])
        self.assertTrue(facts["failed_reference_diagnostic_only"])

    def test_real_source_operator_axes_and_raw_scalar_roles_are_required(self):
        for key, value in (("source_solver", "/another/solver.py"), ("matrix_shape", [10000, 10000]),
                           ("cache_path", "another.pkl"), ("reference_scalar_archive_fields", ["eigenvalues", "modal_energy"])):
            with self.subTest(key=key):
                changed = copy.deepcopy(self.summary); changed[key] = value
                with self.assertRaises((ValueError, KeyError)):
                    worker.validate_reference_summary(changed, self.binding, original)

    def test_new_identity_visibility_and_small_readback_bind_unchanged_math(self):
        inputs = dispatch.source_inputs(self.binding)
        self.assertEqual(len(inputs), 11)
        self.assertEqual(inputs["unchanged_tree_math"]["existing_observed_size"], 18217)
        item = dispatch.task(["node001", "node006"])
        self.assertIn("20261020_r4.py", item["command"])
        self.assertEqual((item["cpu_cores"], item["ram_mib"], item["max_auto_retry"]), (1, 1024, 0))
        self.assertNotEqual(item["signature"], dispatch.protocol.SIGNATURE)
        expected = readback.expected_complete(dict(id="t20000", node="node006"), self.binding)
        self.assertEqual(expected["schema"], worker.NAME)
        self.assertEqual(expected["original_tree_math"], str(worker.TREE_MATH))
        self.assertFalse(expected["diagnostic_reference_binding"]["matrix_digest_from_reference_summary_claimed"])
        self.assertFalse(expected["failed_reference_or_historical_parent_accepted"])


if __name__ == "__main__":
    unittest.main()
