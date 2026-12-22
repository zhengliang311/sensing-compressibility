"""Synthetic publication and owner ranges; no scheduler or stored science."""
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_shard_plan_20261213_r1 as p
from tests.test_stage2_epa_placement_fault_map_admission_20261213_r1 import fixture
from tests.test_stage2_epa_placement_fault_expansion_20261213_r1 import synthetic
from tests.test_stage2_epa_placement_fault_shard_worker_20261213_r1 import sample, CASE


class Plan(TestCase):
    def test_real_interfaces_require_both_decisions_on_the_same_map(self):
        m = p.maps
        req, _ = fixture(CASE)
        data = synthetic(CASE)
        original = data["pilot"]
        req["spec"] = data["spec"]
        n = original["computed_owner_coordinates"]
        for field in ("original", "checked"):
            req[field].update(computed_owner_coordinates=n, aliases=original["nominal_conditions"]-n)
        req["original"]["daily_columns"] = 2*n
        wanted = m.w.expected(CASE, req, "t99991", "node002")
        report = dict(wanted, **m.w.summarize(m.w.expansion.build_expansion(**data), original),
                      elapsed_seconds=0.8, peak_rss_kib=54000, map_bytes=8000)
        path = f"{m.BASE}_originals/{CASE}/complete.json"
        keys = dict(case=CASE, task_id="t99991", node="node002", original=path,
                    pilot_task_id=wanted["pilot_task_id"], verification_task_id=wanted["verification_task_id"])
        copied = dict(keys, state="MAP_FIRST_COPY_PENDING_ACCEPTANCE", original_bytes=3000,
                      original_exit_code=0, original_exit_token_matches=True,
                      first_copy_bytes_compared=True, scientific_acceptance=False)
        decision = dict(keys, nominal_conditions=report["nominal_conditions"], new_owners=report["new_owners"])
        receipt = dict(m.descriptor(req, CASE, "node002"), task_id="t99991", state=m.c.original.SUBMITTED,
                       result_sync=False, scientific_acceptance=False)
        files = {path:report, m.path(CASE,"receipt"):receipt, m.path(CASE,"first_copy"):copied,
                 m.path(CASE,"collect.disposition"):copied, m.path(CASE,"main_acceptance"):dict(decision,main=p.PASS),
                 m.path(CASE,"independent_acceptance"):dict(decision,independent=p.PASS)}
        with patch.object(m.binding,"request",return_value=req), patch.object(m,"read",side_effect=files.__getitem__):
            self.assertIs(p.accepted_map(CASE), report)
            files[m.path(CASE,"independent_acceptance")]["task_id"] = "t99992"
            with self.assertRaisesRegex(ValueError,"independent"):
                p.accepted_map(CASE)
            copied["original_exit_code"] = 1
            with self.assertRaisesRegex(ValueError,"exit"):
                p.accepted_map(CASE)

    def test_repartition_only_the_holes(self):
        req, *_ = sample()
        r = req["map_report"]
        r["by_budget"][0]["new_owners"] = 13
        def consumed(i,j):
            return dict(p.worker.coordinate(CASE,dict(req,start=i,stop=j)),map_task_id=r["scheduler_task_id"])
        occupied = [consumed(7,9),consumed(2,4)]
        rest = p.remaining(r,2,3,prior_intents=occupied)
        self.assertEqual([(v["start"],v["stop"]) for v in rest], [(0,2),(4,7),(9,12),(12,13)])
        self.assertEqual(p.remaining(r,3,3,prior_intents=[]), [])
        self.assertEqual(p.remaining(r,2,3,prior_intents=[consumed(0,13)]), [])
        with self.assertRaisesRegex(ValueError,"overlapping"):
            p.remaining(r,2,3,prior_intents=occupied+[consumed(3,7)])
        with self.assertRaisesRegex(ValueError,"different map"):
            p.remaining(r,2,3,prior_intents=[dict(occupied[0],map_task_id="t99992")])
