"""Synthetic ownership boundaries and controller records. No scheduler or science."""
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from scripts.revision import stage2_epa_placement_fault_coverage_20261213_r1 as c
from tests.test_stage2_epa_placement_fault_edge_check_20261213_r1_controller import edge_records, L1, L2, NODE
from tests.test_stage2_epa_placement_fault_shard_worker_20261213_r1 import sample


def leading(case):
    a = c.check
    part,pilot,files = edge_records(case)
    key = a.edge.key_for(case,part)
    copy = files[a.edge.path(key,"first_copy")]
    request = a.w.original_request(case,copy["task_id"],NODE,copy,files[copy["original"]],part,c.edge.w)
    scored = request["expected"]
    task = "t99999"
    item = a.descriptor(request)
    files[a.path(key,"receipt")] = dict(item,state=a.c.original.SUBMITTED,task_id=task,
                                         result_sync=False,scientific_acceptance=False)
    expected = a.w.specification(request,c.edge.w)["expected_complete"]
    origin = f"{a.BASE}_originals/{case}/{item['shard']}/complete.json"
    files[origin] = dict(expected,scheduler_task_id=task,elapsed_seconds=0.1,worker_peak_rss_KiB=12345)
    ids = {k:scored[k] for k in ("node","case","shard","pilot_task_id","verification_task_id","map_task_id")}
    checked = dict(ids,state="SHARD_CHECK_FIRST_COPY_PENDING_ACCEPTANCE",task_id=task,
                   shard_task_id=scored["scheduler_task_id"],original=origin,original_bytes=1292,original_exit_code=0,
                   original_exit_token_matches=True,first_copy_bytes_compared=True,scientific_acceptance=False)
    files[a.path(key,"first_copy")] = checked
    files[a.path(case+".edge_check","collect.disposition")] = checked.copy()
    for role in ("main","independent"):
        files[a.path(key,role+"_acceptance")] = dict(ids,shard_task_id=copy["task_id"],check_task_id=task,
            original=copy["original"],check_original=origin,valid_counts=scored["valid_counts"],
            computed_owner_coordinates=scored["computed_owner_coordinates"],alias_rows=scored["alias_rows"],
            nominal_reference_rows=scored["nominal_reference_rows"],**{role:c.PASS})
    return part,pilot,files


class Coverage(TestCase):
    def test_first_real_handoff_and_prior_intents_have_different_roles(self):
        for case,limit,start in ((L1,19,24),(L2,31,16)):
            req,pilot,data = leading(case)
            key = c.edge.key_for(case,req)
            k = req["budget"]
            claimed = [req,dict(req,start=start+10,stop=start+21)]
            intents = {}
            for r in claimed:
                name = c.edge.path(c.edge.key_for(case,r),"submission_intent")
                intents[name] = dict(c.edge.w.coordinate(case,r), map_task_id=r["map_report"]["scheduler_task_id"])
            intents[c.edge.path(key,"submission_intent")] = dict(c.edge.descriptor(req,case,NODE),
                                                                  state="CONSUMED_BEFORE_SHARD_ADMISSION")
            with patch.object(c.edge,"first",return_value=req),patch.object(c.edge,"pilot_report",return_value=pilot), \
                    patch.object(c.check,"read",side_effect=data.__getitem__), \
                    patch.object(c.edge,"read",side_effect=intents.__getitem__),patch.object(Path,"glob",return_value=list(intents)):
                score,verified,jobs = c.after_edge(case,{k:limit})
                self.assertEqual((score["scheduler_task_id"],verified["task_id"],verified["scheduler_task_id"]),
                                 ("t99998","t99998","t99999"))
                self.assertEqual([(job["start"],job["stop"]) for job in jobs[:2]],
                                 [(start,start+10),(start+21,start+21+limit)])
                self.assertEqual(jobs[-1]["stop"],400)
                self.assertEqual(sum(r["stop"]-r["start"] for r in jobs),400-start-11)
                decision = data[c.check.path(key,"independent_acceptance")]
                decision["check_task_id"] = decision["verification_task_id"]
                with self.assertRaisesRegex(ValueError,"independent"):
                    c.accepted_edge(case)
                decision["check_task_id"] = "t99999"
                data[c.check.path(case+".edge_check","collect.disposition")]["original_exit_code"] = 1
                with self.assertRaisesRegex(ValueError,"disposition"):
                    c.accepted_edge(case)

    def test_join_needs_each_verified_range_with_original_alias_counts(self):
        req,_,_,_ = sample()
        m = req["map_report"]
        case = m["case"]
        m["by_budget"][0].update(new_alias_rows=1,nominal_controls=4,pilot_reference_rows=1,full_set_reference_rows=0)
        m["by_budget"][1].update(new_alias_rows=0,nominal_controls=4,pilot_reference_rows=0,full_set_reference_rows=4)
        intents, accepted = {2:[],3:[]}, []
        for i in (1,0):
            r = dict(req,start=i,stop=i+1)
            score = c.edge.w.expected(case,r,f"t8000{i}",NODE)
            score.update(nominal_reference_rows=2-i,random_reference_rows=2-2*i,leverage_reference_rows=i,alias_rows=1-i)
            checked = dict(score,task_id=score["scheduler_task_id"],scheduler_task_id=f"t8001{i}",state=c.check.w.STATE)
            accepted.append((r,score,checked))
            intents[2].append(dict(c.edge.w.coordinate(case,r),map_task_id=m["scheduler_task_id"]))
        out = c.for_join(m,intents,accepted)
        self.assertEqual([(v["start"],v["shard_task_id"]) for v in out],[(0,"t80000"),(1,"t80001")])
        with self.assertRaisesRegex(ValueError,"unaccepted"):
            c.for_join(m,intents,accepted[:1])
        with self.assertRaisesRegex(ValueError,"unclaimed"):
            c.for_join(m,{2:intents[2][:1],3:[]},accepted[:1])
        with self.assertRaisesRegex(ValueError,"overlapping"):
            c.for_join(m,{2:intents[2]*2,3:[]},accepted)
        m["by_budget"][0]["new_alias_rows"] = 0
        with self.assertRaisesRegex(ValueError,"alias"):
            c.for_join(m,intents,accepted)
        checked["scheduler_task_id"] = accepted[0][1]["scheduler_task_id"]
        with self.assertRaisesRegex(ValueError,"reused"):
            c.for_join(m,intents,accepted)
