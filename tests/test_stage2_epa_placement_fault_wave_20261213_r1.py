"""Synthetic decisions, costs and occupied ranges; no queue or data access."""
from contextlib import contextmanager
import json
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_wave_20261213_r1 as wave
from tests.test_stage2_epa_placement_fault_coverage_20261213_r1 import leading, L1, L2, NODE


@contextmanager
def local(case, **cost):
    c = wave.coverage
    req, pilot, files = leading(case)
    key = c.edge.key_for(case, req)
    copy = files[c.edge.path(key, "first_copy")]
    if cost:
        # The original score body and its byte count also enter the check command.
        body = files[copy["original"]]
        body.update(cost)
        copy["original_bytes"] = len(json.dumps(body).encode())
        files[c.edge.path(case+".edge", "collect.disposition")] = copy.copy()
        request = c.check.w.original_request(case, copy["task_id"], NODE, copy, body, req, c.edge.w)
        files[c.check.path(key, "receipt")].update(c.check.descriptor(request))
        check_copy = files[c.check.path(key, "first_copy")]
        files[check_copy["original"]]["original_bytes"] = copy["original_bytes"]
    intents = {c.edge.path(key, "submission_intent"):
               dict(c.edge.descriptor(req, case, NODE), state="CONSUMED_BEFORE_SHARD_ADMISSION")}
    with patch.object(c.edge, "first", return_value=req), patch.object(c.edge, "pilot_report", return_value=pilot), \
            patch.object(c.check, "read", side_effect=files.__getitem__), \
            patch.object(c.edge, "read", side_effect=intents.__getitem__), \
            patch.object(Path, "glob", side_effect=lambda _: list(intents)):
        yield req, intents, files[c.check.path(key, "independent_acceptance")]


class Wave(TestCase):
    def test_measured_cpu_and_wall_clock_slot_and_range_caps(self):
        with local(L1, elapsed_seconds=20., cpu_seconds=24.):
            p = wave.first_wave(L1, target_seconds=12, parallel_slots=3)
            self.assertEqual([(r["budget"], r["start"], r["stop"]) for r in p["requests"]],
                             [(53, 24, 36), (2, 0, 3), (23, 0, 3)])
            self.assertEqual(p["measured"]["input_blocks"], 0)
            self.assertEqual(p["measured"]["output_blocks"], 500)
            self.assertEqual(p["measured"]["worker_peak_rss_KiB"], 291030)
            self.assertFalse(p["capacity_reserved"] or p["dispatch_authorized"])
        with local(L2, elapsed_seconds=32., cpu_seconds=30.):
            p = wave.first_wave(L2, target_seconds=16, parallel_slots=1)
            self.assertEqual(p["max_owners"], 8)
            p = wave.first_wave(L2, target_seconds=3600, parallel_slots=10)
            self.assertEqual(p["max_owners"], 16)
            self.assertEqual([r["budget"] for r in p["requests"]], [218, 6, 94, 204, 16])
            self.assertEqual(p["requests"][0]["stop"], 32)

    def test_uncertain_holes_are_not_released_or_replaced(self):
        c = wave.coverage
        with local(L1) as (req, intents, decision):
            for k, start, stop in ((53, 28, 42), (2, 0, 1)):
                r = dict(req, budget=k, start=start, stop=stop)
                intents[c.edge.path(c.edge.key_for(L1, r), "submission_intent")] = dict(
                    c.edge.w.coordinate(L1, r), map_task_id=r["map_report"]["scheduler_task_id"])
            p = wave.first_wave(L1, target_seconds=90, parallel_slots=5)
            self.assertEqual([(r["budget"], r["stop"]) for r in p["requests"]],
                             [(53, 28), (23, 3), (47, 3), (4, 3)])
            decision["independent"] = "HOLD"
            with self.assertRaisesRegex(ValueError, "independent"):
                wave.first_wave(L1, target_seconds=90, parallel_slots=5)

    def test_no_capacity_missing_intent_and_impossible_targets(self):
        with local(L1) as (_, intents, __):
            self.assertFalse(wave.first_wave(L1, target_seconds=90, parallel_slots=0)["requests"])
            for t in (0.1, 3601):
                with self.assertRaises(ValueError):
                    wave.first_wave(L1, target_seconds=t, parallel_slots=1)
            intents.clear()
            with self.assertRaisesRegex(ValueError, "missing original"):
                wave.first_wave(L1, target_seconds=90, parallel_slots=1)
