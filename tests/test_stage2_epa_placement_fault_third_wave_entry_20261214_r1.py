"""Only the five new score coordinates; no scheduler action or real files."""
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_placement_fault_wave_once_20261213_r1 as ctl
from scripts.revision.test_stage2_epa_placement_fault_third_wave_20261214_r1 import measured, wave


def review(path):
    target = "scripts/revision/" + ("submit_stage2_epa_placement_fault_wave_once_20261213_r1.py"
             if "_entry_" in path else "stage2_epa_placement_fault_third_wave_20261214_r1.py")
    if "third_wave" not in path:
        raise ValueError("wrong review record")
    if path.endswith("_tests.json"):
        return dict(main="PASS", python_exit=0, files=[target])
    return dict(independent="PASS", module=target)


class ThirdEntry(TestCase):
    @patch.object(ctl, "read", side_effect=review)
    def test_first_slot_and_next_unoccupied(self, _):
        with measured() as (records, intents, claim, _bound):
            first = records[53, 0, 24][0]
            first["map_report"]["owner_counts"] = dict(placement_pilot=24)
            intents[53][0].update(ctl.edge.descriptor(first, wave.CASE, "node005"))
            req, plan = ctl.score_request(wave.CASE, 53, 168, 283, 120, 1)
            d = ctl.binding.score_descriptor(req, "node002")
            self.assertEqual((d["shard"], d["cpu_cores"], d["ram_mb"]), ("k0053_0168_0283", 1, 4096))
            self.assertEqual(len(plan["measured"]), 11)
            self.assertNotIn("requests", plan)
            with self.assertRaises(ValueError):
                ctl.score_request(wave.CASE, 47, 144, 355, 120, 1)
            claim(53, 168, 283)
            self.assertEqual(ctl.score_request(wave.CASE, 47, 144, 355, 120, 1)[0]["stop"], 355)
            for end, secs in ((283, 120), (284, 120), (283, 180)):
                with self.assertRaises(ValueError):
                    ctl.score_request(wave.CASE, 53, 168, end, secs, 5)

    def test_new_review_both_components_needed(self):
        for missing in ("_entry_", "wave_2026"):
            def pending(path):
                value = review(path)
                if missing in path and "independent" in value:
                    value["independent"] = "PENDING"
                return value
            with patch.object(ctl, "read", side_effect=pending), self.assertRaisesRegex(RuntimeError, "review"):
                ctl.score_request(wave.CASE, 8, 0, 124, 120, 5)
