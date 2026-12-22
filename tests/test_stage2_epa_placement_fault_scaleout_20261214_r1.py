"""L1 second-wave planning with synthetic acceptance and occupied ranges."""
from contextlib import contextmanager
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_scaleout_20261214_r1 as wave
from tests.test_stage2_epa_placement_fault_shard_admission_20261213_r1 import fixture


CASE, coverage = wave.CASE, wave.coverage


@contextmanager
def setup():
    req, _, _ = fixture(CASE)
    report = req["map_report"]
    report["scheduler_task_id"] = "t46136"
    for row in report["by_budget"]:
        row["new_owners"] = {2: 6, 4: 30, 63: 0}.get(row["budget"], 400)
    intents = {k: [] for k in report["budgets"]}
    records = {}

    def claim(k, lo, hi):
        part = dict(map_report=report, budget=k, start=lo, stop=hi)
        item = coverage.edge.descriptor(part, CASE, "node005") if (k, lo) == (53, 0) else dict(
            coverage.edge.w.coordinate(CASE, part), map_task_id=report["scheduler_task_id"])
        intents[k].append(dict(item, state="CONSUMED_BEFORE_SHARD_ADMISSION"))
        return part

    originals = [(53, 0, 24, "t46142"), (53, 24, 48, "t46149"), (2, 0, 6, "t46150"),
                 (23, 0, 24, "t46151"), (47, 0, 24, "t46152"), (4, 0, 24, "t46153")]
    for i, (k, lo, hi, task) in enumerate(originals):
        part = claim(k, lo, hi)
        score = dict(coverage.edge.w.coordinate(CASE, part), node="node005", scheduler_task_id=task,
                     computed_owner_coordinates=hi-lo, elapsed_seconds=6., cpu_seconds=5.,
                     worker_peak_rss_KiB=133000, input_blocks=0, output_blocks=500)
        check = dict(scheduler_task_id=f"t{46148+i*10}", elapsed_seconds=.2, worker_peak_rss_KiB=79000)
        records[k, lo, hi] = (part, score, check)

    def accepted(part):
        return records[part["budget"], part["start"], part["stop"]]

    with patch.object(coverage, "occupied", return_value=intents), \
            patch.object(coverage, "accepted_edge", return_value=records[53, 0, 24]), \
            patch.object(wave.binding, "accepted", side_effect=accepted) as bound:
        yield records, intents, claim, bound


def coordinates(plan):
    return [(r["budget"], r["start"], r["stop"]) for r in plan["requests"]]


class ScaleOut(TestCase):
    def test_five_fixed_targets_even_with_more_slots(self):
        with setup() as (_, _, claim, bound):
            plan = wave.second_wave(CASE, parallel_slots=20)
            self.assertEqual(bound.call_count, 5)
            self.assertEqual(coordinates(plan), [(53, 48, 168), (47, 24, 144), (23, 24, 264),
                                                 (38, 0, 120), (32, 0, 120)])
            self.assertFalse(plan["dispatch_authorized"] or plan["capacity_reserved"])
            for k, lo, hi in coordinates(plan):
                claim(k, lo, hi)
            self.assertFalse(wave.second_wave(CASE, parallel_slots=80)["requests"])

    def test_slower_edge_cpu_and_neighbour_wall_time(self):
        with setup() as (data, _, _, _):
            data[53, 0, 24][1]["cpu_seconds"] = 48.
            data[47, 0, 24][1]["elapsed_seconds"] = 36.
            plan = wave.second_wave(CASE, parallel_slots=4)
            self.assertEqual(coordinates(plan), [(53, 48, 108), (47, 24, 104), (23, 24, 264), (38, 0, 80)])
            self.assertEqual(plan["measured"][0]["input_blocks"], 0)
            self.assertFalse(wave.second_wave(CASE, parallel_slots=0)["requests"])

    def test_unknown_intents_cannot_be_skipped_or_overlapped(self):
        with setup() as (_, _, claim, _):
            claim(53, 48, 49)
            claim(47, 55, 77)
            self.assertEqual(coordinates(wave.second_wave(CASE, parallel_slots=2)), [(47, 24, 55), (23, 24, 264)])
            claim(47, 65, 90)
            with self.assertRaisesRegex(ValueError, "overlapping"):
                wave.second_wave(CASE, parallel_slots=2)

    def test_no_foreign_or_partial_approval_or_reused_ids(self):
        with setup() as (data, intents, _, bound):
            with self.assertRaises(ValueError):
                wave.second_wave("L2__full_training", parallel_slots=1)
            with patch.dict(data[4, 0, 24][2], scheduler_task_id="t46148"), self.assertRaisesRegex(ValueError, "shared"):
                wave.second_wave(CASE, parallel_slots=1)
            intents[2].clear()
            with self.assertRaisesRegex(ValueError, "missing intent"):
                wave.second_wave(CASE, parallel_slots=1)
            bound.side_effect = ValueError("missing independent acceptance")
            with self.assertRaisesRegex(ValueError, "independent"):
                wave.second_wave(CASE, parallel_slots=1)
