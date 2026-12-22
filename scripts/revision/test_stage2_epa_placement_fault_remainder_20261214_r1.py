"""Synthetic fixed batches, no real measurement or submission."""
from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_remainder_20261214_r1 as plan
from scripts.revision.test_stage2_epa_placement_fault_third_wave_20261214_r1 import measured, coordinates


@contextmanager
def history():
    with measured() as (records, _, claim, bound):
        # Synthetic measured() has the real map widths, not real timing data.
        def accept(part, task=None):
            k, lo, hi = part
            req = claim(k, lo, hi)
            i = len(records)
            score = dict(records[47, 0, 24][1], **plan.coverage.edge.w.coordinate(plan.CASE, req))
            score.update(scheduler_task_id=task or f"t{49000+i}", computed_owner_coordinates=hi-lo,
                         elapsed_seconds=60., cpu_seconds=55.)
            check = dict(scheduler_task_id=f"t{48000+i}", elapsed_seconds=.3, worker_peak_rss_KiB=79000)
            records[k, lo, hi] = req, score, check

        for k, lo, hi, task in plan.THIRD:
            accept((k, lo, hi), task)
        yield records, claim, accept, bound


class Remainder(TestCase):
    def test_complete_balanced_suffix_and_slowest_same_budget(self):
        with history() as (records, _, _, _):
            result = plan.remainder(plan.CASE, parallel_slots=50)
            self.assertEqual((result["batch_number"], len(result["measured"])), (1, 16))
            self.assertEqual(len(result["requests"]), 5)
            self.assertEqual(result["max_owners"][53], 120)  # earlier CPU, not latest wall
            self.assertEqual(result["max_owners"][8], 240)
            ends = {4: 30, 8: 247, 11: 655, 15: 805, 23: 1123, 32: 1174, 38: 1179, 47: 1199, 53: 1199}
            cursor = dict(plan.STARTS)
            widths = {k: [] for k in ends}
            for batch in result["batches"]:
                self.assertTrue(1 <= len(batch) <= 5)
                self.assertEqual(len({p[0] for p in batch}), len(batch))
                for k, lo, hi in batch:
                    self.assertEqual(lo, cursor[k])
                    self.assertTrue(0 < hi-lo <= result["max_owners"][k] <= 240)
                    widths[k].append(hi-lo)
                    cursor[k] = hi
            self.assertEqual(cursor, ends)
            self.assertEqual(sum(map(sum, widths.values())), 5843)
            self.assertTrue(all(max(w)-min(w) <= 1 for w in widths.values()))
            self.assertFalse(result["capacity_reserved"] or result["dispatch_authorized"])
            records[11, 0, 219][1]["elapsed_seconds"] = 219.
            self.assertEqual(plan.remainder(plan.CASE, parallel_slots=1)["max_owners"][11], 120)

    def test_partial_batch_does_not_roll_or_replace_a_claim(self):
        with history() as (_, claim, _, _):
            batches = plan.remainder(plan.CASE, parallel_slots=5)["batches"]
            for part in batches[0][:-1]:
                claim(*part)
            next_plan = plan.remainder(plan.CASE, parallel_slots=5)
            self.assertEqual(next_plan["batches"], batches)
            self.assertEqual(coordinates(next_plan), [tuple(batches[0][-1])])
            self.assertFalse(plan.remainder(plan.CASE, parallel_slots=0)["requests"])
            claim(*batches[1][0])
            with self.assertRaisesRegex(ValueError, "active batch"):
                plan.remainder(plan.CASE, parallel_slots=5)

    def test_no_release_before_all_checks_or_after_last_batch(self):
        with history() as (records, _, accept, bound):
            batches = plan.remainder(plan.CASE, parallel_slots=5)["batches"]
            original = bound.side_effect
            for missing in ((11, 0, 219), tuple(batches[0][0])):
                if missing != (11, 0, 219):
                    for part in batches[0]:
                        accept(part)

                def pending(req):
                    if (req["budget"], req["start"], req["stop"]) == missing:
                        raise ValueError("unaccepted verification")
                    return original(req)

                with patch.object(plan.binding, "accepted", side_effect=pending), self.assertRaisesRegex(ValueError, "unaccepted"):
                    plan.remainder(plan.CASE, parallel_slots=1)
            self.assertEqual(plan.remainder(plan.CASE, parallel_slots=1)["batch_number"], 2)
            with patch.dict(records[tuple(batches[0][0])][2], scheduler_task_id="t46148"):
                with self.assertRaisesRegex(ValueError, "shared"):
                    plan.remainder(plan.CASE, parallel_slots=1)
            for batch in batches[1:]:
                for part in batch:
                    accept(part)
            done = plan.remainder(plan.CASE, parallel_slots=5)
            self.assertIsNone(done["batch_number"])
            self.assertEqual(done["requests"], [])

    def test_unplanned_partial_intent_and_wrong_case_rejected(self):
        with history() as (_, claim, _, _):
            claim(53, 340, 341)
            with self.assertRaises(ValueError):
                plan.remainder(plan.CASE, parallel_slots=1)
            with self.assertRaises(ValueError):
                plan.remainder("L2__full_training", parallel_slots=1)
