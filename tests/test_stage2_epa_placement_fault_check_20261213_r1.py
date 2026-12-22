"""Only the new Scheduleurm handoff; no files, real pilots or scheduler."""
import json
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_check_20261213_r1 as w


def pilot(case):
    budget, n, counts = (23,24,[628980,110248]) if case == w.CASES[0] else (94,16,[2561885,328882])
    summary = dict(schema=w.verify.NAME, state="PLACEMENT_FAULT_PILOT_DAILY_PUBLISHED_PENDING_STORED_ACCEPTANCE",
                   case=case, node="node002", scheduler_task_id="t99910", uid=1004, gid=1008,
                   output=str(w.ROOT/"data"/w.verify.NAME/case), original_budget=budget, method="sample_lmmse",
                   views=list(w.verify.VIEWS), valid_counts=counts, nominal_conditions=n, paired_columns=2*n,
                   calendar_days=365, computed_owner_coordinates=n-1, aliases=1, daily_columns=2*(n-1),
                   runtime=w.RUNTIME, elapsed_seconds=123., worker_peak_rss_KiB=42100,
                   future_read=False, inference_or_selection=False, scientific_acceptance=False)
    copied = dict(task_id="t99910", node="node002", original_exit_code=0, original_exit_token_matches=True,
                  first_copy_bytes_compared=True, original_bytes=len(json.dumps(summary,sort_keys=True).encode()))
    return w.original_request(case,"t99910","node002",copied,summary)


class PilotCheck(unittest.TestCase):
    def test_only_original_node_directory_and_one_verified_summary(self):
        for case in w.CASES:
            req = pilot(case)
            summary = req["expected"]
            keys = ("case","node","uid","gid","computed_owner_coordinates","nominal_conditions","aliases",
                    "calendar_days","paired_columns","valid_counts","future_read","scientific_acceptance")
            result = dict({k:summary[k] for k in keys},state=w.STATE,task_id="t99910",budget=summary["original_budget"],
                          prediction_recomputed=False,diagnostic_maxima={},nominal_point_directions={})
            actual = PurePosixPath(summary["output"])/"complete.json"
            with patch.object(w,"Path") as path, patch.object(w.verify,"verify_stored",return_value=result) as check:
                path.return_value.stat.return_value = SimpleNamespace(st_size=req["original_bytes"])
                report = w.check_saved(req,"node002","t99911")
                check.assert_called_once_with(req)
                path.assert_called_once_with(actual)
            self.assertEqual((report["task_id"],report["scheduler_task_id"]),("t99910","t99911"))
            self.assertEqual(report["output"],str(w.OUTPUT/case))
            self.assertNotEqual(report["output"],summary["output"])
            self.assertFalse(report["scientific_acceptance"])
            self.assertLess(len(json.dumps(report).encode()),32768)

    def test_exit_wrong_node_widened_scope_and_duplicate_identity_held(self):
        req = pilot(w.CASES[0])
        with patch.object(w.verify,"verify_stored") as check:
            for changes,node,task in ((dict(original_exit_code=1),"node002","t99911"),
                                     (dict(first_copy_bytes_compared=False),"node002","t99911"),
                                     (dict(case=w.CASES[1]),"node002","t99911"),
                                     (dict(expected=dict(req["expected"],paired_columns=32)),"node002","t99911"),
                                     ({},"node003","t99911"),({},"node002","t99910")):
                with self.assertRaises(ValueError):
                    w.check_saved(dict(req,**changes),node,task)
            check.assert_not_called()

    def test_changed_summary_and_failed_daily_check_stop(self):
        req = pilot(w.CASES[1])
        with patch.object(w,"Path") as path, patch.object(w.verify,"verify_stored",side_effect=ValueError("daily")) as check:
            path.return_value.stat.return_value = SimpleNamespace(st_size=1)
            with self.assertRaisesRegex(ValueError,"size"):
                w.check_saved(req,"node002","t99911")
            check.assert_not_called()
            path.return_value.stat.return_value = SimpleNamespace(st_size=req["original_bytes"])
            with self.assertRaisesRegex(ValueError,"daily"):
                w.check_saved(req,"node002","t99911")
            check.assert_called_once_with(req)
