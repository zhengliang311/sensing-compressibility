"""Static source declarations and synthetic conflicts only; no scientific inputs."""
from copy import deepcopy
import unittest

from scripts.revision import stage2_epa_placement_fault_inventory_20261213_r1 as binding


class TestInventory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = binding.read_metadata()

    def test_case_maps_preserve_roles_and_original_limits(self):
        l1, l2 = [binding.inventory(c, *self.records) for c in binding.pilot.CASES]
        for inv, budget, direct, group, width in (
                (l1, 23, "t38238", "blocks/base", 272),
                (l2, 94, "t42273", "batches/k0094_p000", 64)):
            self.assertEqual(inv["budget"], budget)
            self.assertEqual(inv["source_tasks"]["primary_fault"], direct)
            self.assertEqual(len(inv["source_tasks"]), 11)
            self.assertEqual(len(inv["data"]), 44)
            self.assertEqual(len({item["path"] for item in inv["data"].values()}), 44)
            source = inv["data"]["primary_fault.model_sse"]
            self.assertTrue(source["path"].endswith(group + "/model_sse.npy"))
            self.assertEqual(source["max_bytes"], 365 * 8 * width + 512)
            self.assertEqual(inv["data"]["raw_truth"]["read_phase"], "downstream_scoring")
            self.assertEqual(len(inv["installed_code_bytes"]), 15)
            self.assertEqual(sum(n == 0 for n in inv["installed_code_bytes"].values()), 2)
        self.assertEqual(l1["data"]["normal_primary.complete"], l2["data"]["normal_primary.complete"])
        self.assertNotEqual(l1["output"], l2["output"])
        self.assertFalse(self.records[0]["production_ready"])

    def test_reject_other_scale_and_random_mean(self):
        spec, mapping, receipts = deepcopy(self.records)
        case = binding.pilot.CASES[1]
        mapping["pairing_sources"]["primary_fault"]["cases"][case]["task"] = "t44730"
        with self.assertRaisesRegex(ValueError, "primary_fault"):
            binding.inventory(case, spec, mapping, receipts)
        spec["cases"][case]["training"]["fit"] = "t28712"
        with self.assertRaisesRegex(ValueError, "training"):
            binding.inventory(case, spec, self.records[1], receipts)

    def test_reject_wrong_axis_or_missing_input(self):
        spec, mapping, receipts = deepcopy(self.records)
        validation = mapping["training_and_validation"]["fixed_validation"]["files"]
        validation["raw_truth"] = validation["validation_z"]
        with self.assertRaisesRegex(ValueError, "input paths"):
            binding.inventory(binding.pilot.CASES[0], spec, mapping, receipts)

    def test_reject_incomplete_service_snapshot(self):
        spec, mapping, receipts = deepcopy(self.records)
        receipts["service"]["members"] = [m for m in receipts["service"]["members"]
                                           if not m["name"].endswith("sample_lmmse_validation.py")]
        with self.assertRaisesRegex(ValueError, "service package"):
            binding.inventory(binding.pilot.CASES[0], spec, mapping, receipts)
