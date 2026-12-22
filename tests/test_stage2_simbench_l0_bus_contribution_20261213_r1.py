"""Simulated per-bus JSON interfaces and paired omission arithmetic only."""
import io
import json
from math import fsum, sqrt
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.revision import stage2_simbench_l0_bus_contribution_worker_20261213_r1 as w

m = w.analysis
EPS = 1.0234567890123456e-6


def fixture():
    ids = list(range(10000,10000+m.N))
    candidates = list(range(m.N-m.FIXED))
    fixed = list(range(len(candidates),m.N))
    data = {role:dict(schema=name,scheduler_task_id=task,node=node,case=w.CASE)
            for role,(name,task,node,_) in w.ORIGINALS.items()}
    data["partition"]["summary"] = dict(fixed_sentinel_row_positions=fixed,
                                        fixed_sentinel_physical_ids=[ids[i] for i in fixed])
    orders = dict(zip(m.ARMS,(candidates,candidates[1:]+[0])))
    data["placement"].update(physical_node_ids=ids,candidate_rows=candidates,fixed_sentinel_rows=fixed,
                             partition_task="t30949",orders=orders,budgets=m.BUDGETS)
    for name in ("primary","degree"):
        data[name].update(method="sample_lmmse",fit_task="t30930",partition_task="t30949",unit="voltage_pu",
                          expected_budgets=m.BUDGETS,validation_rows=3514,sampling_seconds=900,
                          validation_first_timestamp_us=1470580200000000,validation_last_timestamp_us=1473741900000000,
                          time_basis="original_simulated_calendar_no_timezone_conversion",
                          same_information_reference=True,future_read=False,results=[])
    data["degree"].update(aliases=[],new_predictions=16,primary_task="t30954",placement_task="t46059")
    data["points"].update(primary_task="t30954",degree_task="t46071",placement_task="t46059",
                          metric=m.METRIC,primary_views=[])
    for k in m.BUDGETS:
        for j,name in enumerate(("primary","degree")):
            selected = orders[m.ARMS[j]][:k]
            values = [(2+j)*EPS]*m.N
            for i in selected:
                values[i] = 0.
            values[fixed[0]] = (1 if j else 200)*EPS
            views = {view:dict(target_observation_count=len(rows)*m.ROWS,sum_squared_error=fsum(values[i] for i in rows))
                     for view,rows in zip(m.VIEWS,(range(m.N),fixed))}
            data[f"{name}_{k}_score"] = dict(case=w.CASE,budget=k,unit="voltage_pu",views=views,
                selected_physical_ids=[ids[i] for i in selected],fixed_sentinel_physical_ids=[ids[i] for i in fixed],
                sites=[dict(physical_id=p,observed_count=m.ROWS,sum_squared_error=x) for p,x in zip(ids,values)])
            data[name]["results"].append(dict(budget=k,owner=m.ARMS[j],status="new_degree",views=views))
        for view,width in zip(m.VIEWS,(m.N,m.FIXED)):
            n = m.ROWS*width
            a,b = (data[name]["results"][-1]["views"][view]["sum_squared_error"] for name in ("primary","degree"))
            data["points"]["primary_views"].append(dict(budget=k,view=view,n=n,common_retained=k-1,exact_set_alias=False,
                                                   primary_rmse=sqrt(a/n),degree_rmse=sqrt(b/n),position_gain_mse=(b-a)/n))
    return data


class BusContributions(unittest.TestCase):
    def test_all_score_owners_direct_and_common_terms_and_paired_omissions(self):
        data = fixture()
        files = w.source_inputs()
        self.assertEqual(len(files),37)
        self.assertTrue(all(x["path"].endswith(".json") for x in files.values()))
        self.assertEqual(sum(x["path"].endswith("/score.json") for x in files.values()),32)
        def opened(path,mode):
            self.assertEqual(mode,"rb")
            key, = [k for k,info in files.items() if Path(info["path"])==path]
            raw = json.dumps(data.pop(key),separators=(",",":")).encode()
            return io.BytesIO(raw.ljust(files[key].get("existing_observed_size",0)))
        with patch.object(Path,"open",opened):
            report = dict(w.expected("t99888","node003"),**w.compute())
        self.assertFalse(data)
        w.check_counts(report)
        self.assertLess(len(json.dumps(report,allow_nan=False,separators=(",",":")).encode()),32768-128)
        r = report["contrasts"][14]
        self.assertEqual((r["budget"],r["group_buses"]),(971,[970,1,1,775,195]))
        self.assertAlmostEqual(r["direct_retention_mse"]*m.N*m.ROWS/EPS,1.)
        self.assertAlmostEqual(r["shared_unretained_mse"]*m.N*m.ROWS/EPS,770.)
        a,b = (r["views"][v] for v in m.VIEWS)
        self.assertAlmostEqual(a["position_gain_mse"]*m.N*m.ROWS/EPS,771.)
        self.assertAlmostEqual(b["position_gain_mse"]*m.FIXED*m.ROWS/EPS,-5.)
        self.assertAlmostEqual(b["omit_max_mse"]*194*m.ROWS/EPS,194.)
        self.assertEqual((a["strict_reversals"],b["strict_reversals"],b["largest_ties"]),(0,1,1))
        self.assertEqual((b["multilayer_lower"],b["degree_lower"],b["equal"]),(194,1,0))
        b["omit_n"] = b["n"]
        with self.assertRaisesRegex(ValueError,"denominator"):
            w.check_counts(report)

    def test_ties_and_transition_to_zero_are_not_strict_reversals(self):
        ties = m._influence([3.,-3.,0.])
        self.assertEqual((ties["largest_ties"],ties["omit_sign_changes"],ties["strict_reversals"]),(2,2,0))
        one = m._influence([0.,1.,0.])
        self.assertEqual((one["omit_sign_changes"],one["strict_reversals"]),(1,0))

    def test_reject_misaligned_ids_nonzero_retained_and_changed_aggregates(self):
        data = fixture()
        k = 39
        placement = data["placement"]
        args = data["primary"]["results"][0],k,placement["physical_node_ids"],placement["fixed_sentinel_rows"],list(range(k))
        score = data["primary_39_score"]
        score["sites"][0]["physical_id"] += 1
        with self.assertRaisesRegex(ValueError,"physical"):
            m._sse(score,*args)
        score["sites"][0]["physical_id"] -= 1
        score["sites"][0]["sum_squared_error"] = EPS
        with self.assertRaisesRegex(ValueError,"retained"):
            m._sse(score,*args)
        score["sites"][0]["sum_squared_error"] = 0.
        score["sites"][-1]["sum_squared_error"] += EPS
        with self.assertRaisesRegex(ValueError,"sums"):
            m._sse(score,*args)
