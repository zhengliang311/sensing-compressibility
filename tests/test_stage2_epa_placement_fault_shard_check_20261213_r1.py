"""In-memory stored files only. No real map, pilot, shell or scheduler."""
from io import BytesIO
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_epa_placement_fault_shard_check_20261213_r1 as w
from scripts.revision import stage2_epa_placement_fault_shard_worker_20261213_r1 as worker
from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as mapper
from tests.test_verify_stage2_epa_placement_fault_shard_20261213_r1 import toy


def prepared():
    data = toy()
    m, owners = data["request"]["map_report"], data["mapping"]
    report = data["report"]
    case, shard = report["case"], report["shard"]
    pilot = w.ROOT/"data"/w.PILOT/case
    owners["owners"]["old"].update(task=m["pilot_task_id"], source_directory=str(pilot),
                                     daily_columns=dict(zip(w.verify.VIEWS, (0, 1))))
    m["map_bytes"] = len(json.dumps(owners).encode())
    counts = np.zeros((365, 2), dtype=np.int64)
    report["valid_counts"] = worker.COUNTS[case]
    for j, total in enumerate(report["valid_counts"]):
        q, r = divmod(total, 365)
        counts[:, j] = q
        counts[:r, j] += 1
        for row in data["tables"]["owner_records"]:
            row["totals"][w.verify.VIEWS[j]]["valid_count"] = total
    data["arrays"]["valid_count"] = np.tile(counts, (1, 2))
    copy = dict(state="SHARD_FIRST_COPY_PENDING_STORED_CHECK", task_id=report["scheduler_task_id"],
                node=report["node"], case=case, shard=shard, map_task_id=report["map_task_id"],
                pilot_task_id=report["pilot_task_id"], verification_task_id=report["verification_task_id"],
                original=f"logs/{w.SHARD}_originals/{case}/{shard}/complete.json",
                original_bytes=len(json.dumps(report).encode()), original_exit_code=0,
                original_exit_token_matches=True, first_copy_bytes_compared=True, scientific_acceptance=False)
    request = w.original_request(case, copy["task_id"], copy["node"], copy, report, data["request"], worker)
    base = Path(report["output"])
    small = {base/"complete.json":report, Path(m["output"])/"map.json":owners,
             Path(m["output"])/"complete.json":m,
             **{base/(k+".json"):v for k,v in data["tables"].items()}}
    arrays = {Path(pilot)/"day_start_us.npy":w.verify.DAY.copy(), Path(pilot)/"valid_count.npy":counts,
              **{base/(k+".npy"):v for k,v in data["arrays"].items()}}
    return request, small, arrays, Path(pilot)


def check(request, small, arrays):
    def read(path, mmap_mode, allow_pickle):
        if mmap_mode != "r" or allow_pickle is not False:
            raise AssertionError("expected read-only numeric mmap")
        return arrays[path]
    with patch.object(Path, "open", lambda p, mode:BytesIO(json.dumps(small[p]).encode())), \
         patch.object(Path, "stat", lambda p:SimpleNamespace(st_size=arrays[p].nbytes+128)), \
         patch.object(np, "load", side_effect=read) as loaded:
        result = w.check_saved(request, "node001", "t99975", worker)
    if loaded.call_count != 6:
        raise AssertionError("expected four new arrays and only the two pilot count/calendar arrays")
    return result


class CheckStored(TestCase):
    def test_compact_original_and_six_read_only_arrays(self):
        req, small, arrays, _ = prepared()
        delivered = mapper.decode_request(w.encode_request(req))
        self.assertEqual(delivered, req)
        out = check(delivered, small, arrays)
        self.assertEqual((out["task_id"], out["scheduler_task_id"]), ("t99974", "t99975"))
        self.assertEqual((out["computed_owner_coordinates"], out["nominal_reference_rows"],
                          out["alias_rows"]), (2,3,1))
        self.assertFalse(out["prediction_recomputed"] or out["scientific_acceptance"])

    def test_different_node_or_reused_task_or_incomplete_copy_no_reads(self):
        req, _, _, _ = prepared()
        with patch.object(w, "_json") as read:
            for node, task in (("node002", "t99975"), ("node001","t99974")):
                with self.assertRaisesRegex(ValueError, "original node"):
                    w.check_saved(req, node, task, worker)
            req["first_copy"]["original_exit_token_matches"] = False
            with self.assertRaisesRegex(ValueError, "original exit"):
                w.check_saved(req, "node001", "t99975", worker)
            read.assert_not_called()

    def test_match_original_length_and_independent_daily_counts(self):
        req, small, arrays, pilot = prepared()
        req["first_copy"]["original_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "JSON size"):
            check(req, small, arrays)
        req["first_copy"]["original_bytes"] += 1
        arrays[pilot/"valid_count.npy"][:2, 0] += [1, -1]
        with self.assertRaisesRegex(ValueError, "daily or annual count"):
            check(req, small, arrays)
        arrays[pilot/"day_start_us.npy"][0] += 1
        with self.assertRaisesRegex(ValueError, "GMT days"):
            check(req, small, arrays)
