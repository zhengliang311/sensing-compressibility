"""New production joins only; no real arrays, bootstrap repeats or remote calls."""
import copy
import json
import unittest
from unittest.mock import patch

from scripts.revision import stage2_epa_88101_paired_inference_20261110_r1 as paired
from scripts.revision import stage2_epa_88101_paired_inference_math_20261110_r1 as core
from scripts.revision import prepare_submit_stage2_epa_paired_inference_once_20261110_r1 as control


def synthetic_daily():
    ledger = []; column = 0
    for case in paired.CASES:
        for method in paired.METHODS:
            for k in paired.BUDGETS[case]:
                for view in paired.VIEWS:
                    unavailable = method == "strict_bandlimited"
                    ledger.append([case,method,k,view,"unavailable" if unavailable else "available",
                        None if unavailable else column,"t2",["available_sensor_count_below_K_op"] if unavailable else None,8760 if unavailable else None])
                    if not unavailable: column += 1
    return dict(schema=paired.DAILY_NAME,state="DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE",
        scheduler_task_id="t1",node="node003",uid=1004,gid=1008,
        binding=dict(schema=paired.DAILY_NAME,output=paired.DAILY_OUTPUT.as_posix(),budgets=paired.BUDGETS,
            methods=list(paired.METHODS),views=list(paired.VIEWS),accepted_quarter_block_days=[28,21,21,35],
            validation_GMT=["2022-01-01T00:00:00","2023-01-01T00:00:00"]),
        prediction_or_training=False,bootstrap_or_count_selection=False,future_read=False,
        calendar_days=365,primary_coordinates=132,available_primary_coordinates=88,unavailable_primary_coordinates=44,
        totals_closure=dict(coordinates=88,exact_valid_counts=True),ledger_columns=list(paired.DAILY_COLUMNS),ledger_rows=ledger)


class ProductionBinding(unittest.TestCase):
    def test_task_bound_calendar_ledger_and_columns(self):
        report=synthetic_daily()
        with patch.object(paired,"DAILY_TASK",None):
            with self.assertRaisesRegex(RuntimeError,"not bound"): paired.validate_daily_record(report)
        with patch.object(paired,"DAILY_TASK","t1"):
            self.assertEqual(len(paired.validate_daily_record(report)),132)
            for kind in ("source_task","reordered","column","missing"):
                bad=copy.deepcopy(report)
                if kind=="source_task": bad["scheduler_task_id"]="t3"
                elif kind=="reordered": bad["ledger_rows"][0],bad["ledger_rows"][1]=bad["ledger_rows"][1],bad["ledger_rows"][0]
                elif kind=="column": bad["ledger_rows"][1][5]=0
                else: bad["ledger_rows"].pop()
                with self.assertRaises(ValueError): paired.validate_daily_record(bad)

    def test_complete132_rejoin_and_all_larger_feasible_budgets(self):
        ledger=synthetic_daily()["ledger_rows"]
        points=[dict(observed_gain=2.,skill=.1,bootstrap_sd=.1,simultaneous_lower=1.,positive_gain=True,undefined_reason=None) for _ in range(88)]
        # A bad largest feasible L1 sample-LMMSE sentinel blocks every smaller k.
        index=next(r[5] for r in ledger if r[:4]==[paired.CASES[0],"sample_lmmse",63,"fixed_sentinel"])
        points[index]=dict(points[index],simultaneous_lower=None,positive_gain=False,undefined_reason="zero_or_nonfinite_bootstrap_sd")
        rows,selections=paired.join_intervals(ledger,dict(coordinates=points),core)
        self.assertEqual(len(rows),132); self.assertEqual(sum(r[4]=="unavailable" for r in rows),44)
        self.assertEqual(sum(r[4]=="inferentially_undefined" for r in rows),1)
        self.assertEqual(len(selections),6)
        selected={(r["case"],r["method"]):r for r in selections}
        self.assertEqual(selected[paired.CASES[0],"sample_lmmse"]["status"],"not_identified")
        self.assertEqual(selected[paired.CASES[0],"tikhonov"]["budget"],2)
        for case in paired.CASES: self.assertEqual(selected[case,"strict_bandlimited"]["status"],"not_identified")

    def test_source_bundle_and_hold_before_any_session(self):
        self.assertEqual(control.read("configs/"+paired.NAME+".json"),paired.binding_definition())
        sources=control.inputs(paired)
        self.assertEqual(len(sources),7)
        self.assertEqual(len(paired.source_inputs()),5)
        self.assertTrue(all(paired.DAILY_OUTPUT.as_posix() in r["path"] for r in paired.source_inputs().values()))
        wire,members=control.members()
        self.assertEqual([r["name"] for r in members],[paired.NAME+".py",paired.NAME+".json",paired.MATH_NAME+".py"])
        self.assertEqual(len(json.loads(wire)),3)
        with patch.object(control,"worker",return_value=paired), patch.object(paired,"DAILY_TASK",None), patch.object(control.access,"KeyObservationSession") as session:
            with self.assertRaisesRegex(RuntimeError,"unbound"): control.require_reviews()
            session.assert_not_called()
        item=control.descriptor("node003")
        self.assertEqual((item["cpu_cores"],item["ram_mib"],item["max_auto_retry"]),(1,4096,0))
        self.assertNotIn("\\",item["command"])


if __name__=="__main__": unittest.main()
