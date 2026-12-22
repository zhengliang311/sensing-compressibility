"""Synthetic maps only; no pilot decisions, compute-node inputs or filesystem writes."""
import json
import unittest
from unittest.mock import MagicMock, call

from scripts.revision import stage2_epa_placement_fault_map_worker_20261213_r1 as worker
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic


def fixture(case):
    rows = synthetic(case)
    return worker.expansion.build_expansion(**rows), rows["pilot"]


class MapWorker(unittest.TestCase):
    def test_both_cases_close_priorities_and_distinguish_alias_types(self):
        for case, arms in zip(worker.CASES, (3, 2)):
            mapping, pilot = fixture(case)
            s = worker.summarize(mapping, pilot)
            self.assertEqual(s["nominal_conditions"], arms*11*400)
            self.assertEqual(s["groups_per_priority_family"], arms*11*4)
            self.assertEqual(s["new_owners"], sum(map(len, mapping["new_by_budget"].values())))
            self.assertEqual(s["new_owners"]+s["control_rows_reusing_work"], arms*11*400)
            for r in s["by_budget"]:
                self.assertEqual(r["new_owners"]+r["new_alias_rows"]+r["pilot_reference_rows"]
                                 +r["full_set_reference_rows"], 400*arms)
            middle, last = s["by_budget"][5], s["by_budget"][-1]
            self.assertEqual(middle["pilot_owners_reused"], pilot["computed_owner_coordinates"])
            self.assertGreater(middle["pilot_reference_rows"], middle["pilot_owners_reused"])
            self.assertEqual((last["new_owners"],last["full_set_reference_rows"]), (0, 400*arms))
            self.assertEqual("physical_only_QR" in s["unavailable"], arms == 2)

    def test_missing_draw_wrong_weight_and_repeated_owner_rejected(self):
        m, p = fixture("L1__full_training")
        a, b = m["ledger"][:2]
        b["arm"] = a["arm"]
        with self.assertRaisesRegex(ValueError, "nominal condition"):
            worker.summarize(m, p)
        b["arm"] = "spatial_coverage"
        a["weight_denominator"] = 1
        with self.assertRaisesRegex(ValueError, "weight"):
            worker.summarize(m, p)
        a["weight_denominator"] = 99
        work = m["new_by_budget"]["2"]
        work.append(work[0])
        with self.assertRaisesRegex(ValueError, "owner"):
            worker.summarize(m, p)

    def test_server_map_preserves_order_and_summary_is_last(self):
        m, p = fixture("L2__full_training")
        report = worker.summarize(m, p)
        body = worker.encode(m, worker.MAP_LIMIT)
        target = MagicMock()
        size = worker.publish(target, body, report)
        self.assertEqual(target.__truediv__.call_args_list, [call("map.json"), call("complete.json")])
        stream = target.__truediv__.return_value.open.return_value.__enter__.return_value
        saved, small = [c.args[0] for c in stream.write.call_args_list]
        self.assertEqual(json.loads(saved), m)
        self.assertEqual(json.loads(small), dict(report,map_bytes=len(saved)))
        self.assertEqual(size, len(small))
        self.assertLessEqual(size,32768)
        self.assertNotIn("ledger",report)
        with self.assertRaisesRegex(ValueError,"too large"):
            worker.encode({"value":"x"*32768},32768)
