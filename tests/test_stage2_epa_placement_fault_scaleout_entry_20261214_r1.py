"""New score selection only. No scheduler, credential handling or scientific input."""
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import submit_stage2_epa_placement_fault_wave_once_20261213_r1 as ctl
from tests.test_stage2_epa_placement_fault_scaleout_20261214_r1 import CASE, setup


def review(path):
    name = ("scripts/revision/submit_stage2_epa_placement_fault_wave_once_20261213_r1.py"
            if "_entry_" in path else "scripts/revision/stage2_epa_placement_fault_scaleout_20261214_r1.py")
    if path.endswith("_tests.json"):
        return dict(main="PASS", python_exit=0, files=[name])
    return dict(independent="PASS", module=name)


class ScaleoutEntry(TestCase):
    @patch.object(ctl, "read", side_effect=review)
    def test_proposed_slices_use_original_descriptor_and_occupied_start_cannot_advance(self, _):
        with setup() as (data, intents, claim, _):
            leading = data[53, 0, 24][0]
            leading["map_report"]["owner_counts"] = dict(placement_pilot=24)
            # The original intent also contains the encoded synthetic map.
            intents[53][0].update(ctl.edge.descriptor(leading, CASE, "node005"))
            req, info = ctl.score_request(CASE, 53, 48, 168, 120, 1)
            item = ctl.binding.score_descriptor(req, "node002")
            self.assertEqual((item["shard"], item["cpu_cores"], item["ram_mb"]),
                             ("k0053_0048_0168", 1, 4096))
            self.assertEqual(len(info["measured"]), 6)
            self.assertNotIn("requests", info)
            with self.assertRaises(ValueError):
                ctl.score_request(CASE, 47, 24, 144, 120, 1)
            claim(53, 48, 168)
            with self.assertRaises(ValueError):
                ctl.score_request(CASE, 53, 48, 168, 120, 5)
            self.assertEqual(ctl.score_request(CASE, 47, 24, 144, 120, 1)[0]["stop"], 144)

    @patch.object(ctl, "read", side_effect=review)
    def test_missing_approval_wrong_width_or_time_do_not_open_a_session(self, _):
        with setup() as (_, _, _, accepted), patch.object(ctl.access, "KeyObservationSession") as conn:
            for end, seconds in [(169, 120), (168, 180)]:
                with self.assertRaises(ValueError):
                    ctl.submit(CASE, 53, 48, end, node="node002", target_seconds=seconds, parallel_slots=2)
            accepted.side_effect = ValueError("missing approval")
            with self.assertRaisesRegex(ValueError, "missing approval"):
                ctl.submit(CASE, 53, 48, 168, node="node002", target_seconds=120, parallel_slots=2)
            conn.assert_not_called()

    def test_delta_review_cannot_be_satisfied_by_old_controller_marker(self):
        def incomplete(path):
            r = review(path)
            if "_entry_" in path and "independent" in r:
                r["independent"] = "PENDING"
            return r

        with patch.object(ctl, "read", side_effect=incomplete), self.assertRaisesRegex(RuntimeError, "review"):
            ctl.score_request(CASE, 23, 24, 264, 120, 3)

    def test_previous_start_is_not_a_second_wave_target(self):
        r = dict(budget=53, start=24, stop=48)
        with patch.object(ctl.sizing, "first_wave", return_value=dict(requests=[r])) as first:
            self.assertEqual(ctl.score_request(CASE, 53, 24, 48, 45, 1)[0], r)
            first.assert_called_once_with(CASE, target_seconds=45, parallel_slots=1)
