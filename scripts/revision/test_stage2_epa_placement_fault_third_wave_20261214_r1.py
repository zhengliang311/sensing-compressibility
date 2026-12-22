"""Synthetic records only: third wave does not roll or replace an occupied range."""
from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_third_wave_20261214_r1 as wave
from tests.test_stage2_epa_placement_fault_scaleout_20261214_r1 import coordinates, setup


@contextmanager
def measured():
    with setup() as (records, intents, claim, bound):
        report = records[53, 0, 24][0]["map_report"]
        sizes = {8: 247, 11: 655, 15: 805, 23: 1123, 32: 1174, 38: 1179, 47: 1199, 53: 1199}
        for b in report["by_budget"]:
            b["new_owners"] = sizes.get(b["budget"], b["new_owners"])
        # The leading descriptor embeds the synthetic map, including its counts.
        intents[53].clear()
        claim(53, 0, 24)
        claim(53, 24, 48)
        for i, (k, lo, hi, task) in enumerate(wave.SECOND):
            part = claim(k, lo, hi)
            score = dict(records[47, 0, 24][1], **wave.prior.coverage.edge.w.coordinate(wave.CASE, part))
            score.update(scheduler_task_id=task, computed_owner_coordinates=hi-lo,
                         elapsed_seconds=60., cpu_seconds=120. if k == 53 else 55.)
            check = dict(scheduler_task_id=f"t{47000+i}", elapsed_seconds=.3, worker_peak_rss_KiB=81000)
            records[k, lo, hi] = part, score, check
        yield records, intents, claim, bound


class ThirdWave(TestCase):
    def test_balanced_suffix_cpu_limit_and_slots(self):
        with measured() as (_, _, _, bound):
            plan = wave.third_wave(wave.CASE, parallel_slots=9)
            self.assertEqual(bound.call_count, 10)
            self.assertEqual(len(plan["measured"]), 11)
            self.assertEqual(coordinates(plan), [(53, 168, 283), (47, 144, 355),
                                                 (15, 0, 202), (11, 0, 219), (8, 0, 124)])
            self.assertFalse(plan["capacity_reserved"] or plan["dispatch_authorized"])
            self.assertFalse(wave.third_wave(wave.CASE, parallel_slots=0)["requests"])

    def test_partial_or_uncertain_intent_never_resizes_or_advances(self):
        with measured() as (_, _, claim, _):
            claim(53, 168, 170)
            claim(47, 300, 350)
            self.assertEqual(coordinates(wave.third_wave(wave.CASE, parallel_slots=1)), [(15, 0, 202)])
            for k, lo, hi in coordinates(wave.third_wave(wave.CASE, parallel_slots=8)):
                claim(k, lo, hi)
            self.assertFalse(wave.third_wave(wave.CASE, parallel_slots=100)["requests"])
            claim(23, 260, 300)
            with self.assertRaisesRegex(ValueError, "overlapping"):
                wave.third_wave(wave.CASE, parallel_slots=0)

    def test_full_second_wave_and_unique_identities_required(self):
        with measured() as (records, intents, _, bound):
            with self.assertRaises(ValueError):
                wave.third_wave("L2__full_training", parallel_slots=1)
            with patch.dict(records[38, 0, 120][2], scheduler_task_id="t46148"), self.assertRaisesRegex(
                    ValueError, "shared"):
                wave.third_wave(wave.CASE, parallel_slots=1)
            original = bound.side_effect
            def pending(part):
                if part["budget"] == 32:
                    raise ValueError("missing independent acceptance")
                return original(part)
            bound.side_effect = pending
            with self.assertRaisesRegex(ValueError, "independent"):
                wave.third_wave(wave.CASE, parallel_slots=1)
            bound.side_effect = original
            intents[32].clear()
            with self.assertRaisesRegex(ValueError, "missing intent"):
                wave.third_wave(wave.CASE, parallel_slots=2)

    def test_slowest_neighbour_limits_new_low_budgets(self):
        with measured() as (records, _, _, _):
            records[4, 0, 24][1]["elapsed_seconds"] = 24.
            plan = wave.third_wave(wave.CASE, parallel_slots=5)
            self.assertEqual(coordinates(plan)[2:], [(15, 0, 115), (11, 0, 110), (8, 0, 83)])
