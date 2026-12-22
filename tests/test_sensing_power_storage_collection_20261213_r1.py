"""Collection-only deltas: in-memory rows and retained non-scientific launch metadata."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import submit_sensing_epa1496_continuation_and_v3_training_once_20261213_r1 as c
import sensing_v3_training_scalars_20261213_r1 as training
import prepare_submit_stage2_epa_service_storage_once_20261213_r1 as storage


class NewCollection(unittest.TestCase):
    def test_power_estimates(self):
        for entry in c.read("logs/sensing_t46045_t46047_submission_observed_20261213_1149_r1.json")["items"][:2]:
            item = c.descriptor(entry["case"], training, entry["node"])
            task = entry["id"]
            row = dict(item, id=task, ram_mb=entry["queue_ram"], ram_mb_explicit=True,
                       remote_pids=entry["pids"], started_at=entry["started"],
                       last_resource_estimate_update=entry["estimate_update"],
                       submitted_at=entry["estimate_update"]["ts"]-10,
                       dispatch_attempt_count=entry["placement_attempts"],
                       est_vram_mb=0, protect_from_auto_eviction=True, skip_launch_staging=True)
            c.check_row(row, item, task, collection=True)
            with self.assertRaises(RuntimeError):
                c.check_row(row, item, task)
            for change in (dict(started_at=row["started_at"]+1), dict(node="node006"),
                           dict(remote_pids=[9]), dict(dispatch_attempt_count=10),
                           dict(no_auto_requeue=False),dict(last_resource_estimate_update=None)):
                with self.assertRaises(RuntimeError):
                    c.check_row(dict(row,**change),item,task,collection=True)

    def test_storage_placement_then_launch(self):
        row = c.read("logs/sensing_t46047_launch_observed_20261213_1149_r1.json")["launch"]
        storage.check_storage_launch(dict(row, status="done", exit_code=0), row["id"])
        for change in (dict(dispatch_attempt_count=3), dict(remote_pids=[]),
                       dict(node="node004"), dict(started_at=row["started_at"]+5)):
            with self.assertRaises(RuntimeError):
                storage.check_storage_launch(dict(row,**change), row["id"])
