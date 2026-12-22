"""Synthetic checker summaries on the original axes; no real decisions or artifacts."""
from pathlib import PurePosixPath
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tests.test_sensing_v3_sensitivity_join_20261213_r1 import inputs
import sensing_v3_sensitivity_summary_20261213_r1 as w


def records():
    plan,rows = inputs()
    records = {}
    for r in rows:
        family = r["report"]["holdout_family"]
        source = r["report"]["originals"]
        for phase in ("predict","evaluate"):
            source[phase].update(node="node001",summary_bytes=7097,artifact_bytes=18031,elapsed_seconds=.00123,
                max_rss_kib=45123,original_exit_code=0,original_exit_token_matches=True,first_copy_bytes_compared=True)
        source.update(main="PASS_FORECAST_ONLY",independent="PASS_FORECAST_ONLY",
                      evaluation_state="SCHEDULEURM_SUBMITTED_NOT_ACCEPTED",prediction_task=source["predict"]["task_id"])
        path = f"logs/{w.CHECKER}_originals/{family}/complete.json"
        for v in (r["first_copy"],r["main"]["checker"],r["independent"]):
            v.update(original=path,original_bytes=len(w.encode(r["report"])))
        records[family] = r
    return plan,records


def checked(plan,rows,req):
    files = {str(w.FOLD/w.PLAN):w.encode(plan)}
    for key,r in rows.items():
        files[str(w.ROOT/"data"/w.CHECKER/key/"complete.json")] = w.encode(r["report"])
    class MemoryPath(PurePosixPath):
        def stat(self):
            return SimpleNamespace(st_size=len(files[str(self)]))
        def read_bytes(self):
            return files[str(self)]
    with patch.object(w,"Path",MemoryPath):
        return w.check_saved(req)


def primary(result,stratum):
    values = result["strata"][stratum]
    row, = [r for r in values["paired"] if r[:4]==["all_network","common","predictions","B"]]
    return row[4:]


class Summary(unittest.TestCase):
    def test_single_read_scope_coverage_and_omissions(self):
        plan,rows = records()
        req = w.original_request(dict(reversed(list(rows.items()))))
        self.assertEqual(set(w.required_inputs(req)),{"plan","runtime",*rows})
        self.assertEqual(set(w.modules(production=True)),set(w.source_bindings_expected()))
        result = checked(plan,rows,req)
        self.assertIsNone(result["primary_screen"])
        self.assertEqual([result[k] for k in ("common_coordinates","full_coordinates","checked_metric_sets")],
                         [96,154,192])
        self.assertEqual(result["strata"]["operational"]["families"],["EPA","EEA","WebTRIS"])
        self.assertEqual(primary(result,"operational"),[3.5/3,[1.5,1.,1.],[1.,1.25,1.25]])
        self.assertEqual(result["strata"]["synthetic"]["families"],["TAMU","SimBench"])
        self.assertEqual(primary(result,"synthetic"),[1.,[1.,1.],[1.,1.]])
        for data in result["strata"].values():
            self.assertEqual(data["paired"][0][:3],["all_network","common","predictions"])
            self.assertEqual((len(data["errors"]),len(data["paired"])),(32,24))
            for v,g,s,m,mean,by,omit in data["paired"]:
                original = [rows[f]["report"]["table"]["family_reference_minus_S"][v][g][s][m]
                            for f in data["families"]]
                self.assertEqual(by,original)
                self.assertEqual(len(omit),len(by))
        fixed = w.specification(req)["expected_complete"]
        report = dict(fixed,**result,scheduler_task_id="t99905",node="node006",uid=1004,gid=1008,runtime=w.RUNTIME,
                      elapsed_seconds=.1,max_rss_kib=53231)
        self.assertTrue(all(report[k]==v for k,v in fixed.items()))
        self.assertNotIn(b'"actual_rmse"',w.encode(report))
        print("synthetic request / summary bytes:",len(w.encode(req)),len(w.encode(report)))
        self.assertLessEqual(len(w.encode(report)),32768)

    def test_signed_pair_before_averaging_without_refit(self):
        plan,rows = records()
        # A small nonzero improvement would disappear in a difference of two rounded means.
        for f,delta in (("EPA",.5),("EEA",2.**-58),("WebTRIS",-.5),("TAMU",-.25),("SimBench",.5)):
            table = rows[f]["report"]["table"]
            refs = table["family_reference_minus_S"]["all_network"]["common"]["predictions"]
            for row in table["rows"]:
                if row[1:4]!=["all_network","common","predictions"]:
                    continue
                if row[4]=="S":
                    row[5] = max(0.,-delta)
                else:
                    refs[row[4]] = row[-1] = delta if row[4]=="B" else 0.
                    row[5] = max(0.,-delta)+row[-1]
        result = w.summarize(plan,rows)
        self.assertEqual(primary(result,"operational")[0],(2.**-58)/3)
        self.assertEqual(primary(result,"operational")[2][1],0.)
        self.assertEqual(primary(result,"synthetic"),[.125,[-.25,.5],[.5,-.25]])

    def test_partial_or_unaccepted_records_block_join(self):
        for bad in ("missing","independent","duplicate","operational","path"):
            _,rows = records()
            r = rows["TAMU"]
            if bad=="missing": del rows["EPA"]
            if bad=="independent": r["independent"]["independent"] = "HOLD"
            if bad=="duplicate":
                t = rows["EPA"]["independent"]["evaluation_task"]
                r["main"]["original_inputs"]["evaluate"]["task_id"] = t
                r["independent"]["evaluation_task"] = t
            if bad=="operational": r["main"]["panel"] = "operational"
            if bad=="path": r["first_copy"]["original"] = rows["SimBench"]["first_copy"]["original"]
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                w.original_request(rows)

    def test_stored_identity_and_metric_disagreement(self):
        for bad in ("changed_task","changed_metric","size"):
            plan,rows = records()
            req = w.original_request(rows)
            report = rows["EEA"]["report"]
            if bad=="changed_task": report["scheduler_task_id"] = "t99900"
            if bad=="changed_metric":
                report["table"]["family_reference_minus_S"]["fixed_sentinel"]["full"]["predictions"]["B"] = 2.
            if bad=="size": report["other"] = 1
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                checked(plan,rows,req)
