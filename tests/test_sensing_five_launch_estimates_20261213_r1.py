"""Collection-only contracts: original local evidence plus synthetic queue fields, no live access."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "revision"))
import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as route
import sensing_v3_training_scalars_20261213_r1 as training


def launched():
    entries = route.read("logs/sensing_t46039_t46043_launch_observation_20261213_1119_r1.json")["tasks"]
    for obs in entries:
        case = route.EPA if obs["case"] == "two_cases" else obs["case"]
        worker = route.original.worker if case == route.EPA else training
        item = route.descriptor(case, worker, obs["node"])
        receipt = route.read(str(route.base(case)) + ".receipt.json")
        task = receipt["task_id"]
        if task != obs["id"] or any(receipt[k] != v for k, v in item.items()):
            raise AssertionError("stored original receipt does not match")
        update = obs["estimate_update"]
        row = dict(item, id=task, protect_from_auto_eviction=True, skip_launch_staging=True,
                   est_vram_mb=0, ram_mb_explicit=True, ram_mb=obs["queue_ram_mb"],
                   submitted_at=update["ts"]-5, started_at=update["ts"]+30, status="running",
                   dispatch_attempt_count=1, last_resource_estimate_update=update)
        yield case, task, item, row


class FiveLaunchEstimates(unittest.TestCase):
    def test_five_exact_transitions_only_at_collection(self):
        cases = list(launched())
        self.assertEqual(len(cases), 5)
        for case, task, item, row in cases:
            with self.subTest(task=task):
                route.check_row(row, item, task, collection=True)
                with self.assertRaises(RuntimeError):
                    route.check_row(row, item, task)
                self.assertEqual((row["ram_mb"], item["ram_mb"]), (512, 4096))

    def test_unexplained_changes_block(self):
        _, task, item, row = next(launched())
        update = row["last_resource_estimate_update"]
        for change in [dict(ram_mb=513), dict(ram_mb_explicit=False), dict(dispatch_attempt_count=2),
                       dict(cmd="other"), dict(node="node006"), dict(last_resource_estimate_update=None),
                       dict(last_resource_estimate_update=dict(update, old_ram_mb=2048)),
                       dict(last_resource_estimate_update=dict(update, kind="manual")),
                       dict(started_at=update["ts"]-1)]:
            with self.subTest(keys=list(change)), self.assertRaises(RuntimeError):
                route.check_row(dict(row, **change), item, task, collection=True)
        with self.assertRaises(RuntimeError):
            route.check_row(dict(row, id="t99999"), item, "t99999", collection=True)

    def test_running_does_not_begin_readback(self):
        case, task, item, row = next(launched())
        receipt = dict(item, state=route.SUBMITTED, task_id=task, result_sync=False, scientific_acceptance=False)
        read = route.read
        with patch.object(route, "require_reviews", return_value=route.original.worker), \
             patch.object(route, "read", side_effect=lambda p: receipt if str(p).endswith(".receipt.json") else read(p)), \
             patch.object(route.records, "exact_queue_records", return_value={task: row}), \
             patch.object(route.access, "KeyObservationSession") as session, \
             patch.object(route, "save") as save, patch.object(Path, "exists", return_value=False):
            self.assertEqual(route.collect(case), dict(state=route.NOT_TERMINAL, task_id=task, status="running"))
            session.assert_not_called()
            save.assert_not_called()
