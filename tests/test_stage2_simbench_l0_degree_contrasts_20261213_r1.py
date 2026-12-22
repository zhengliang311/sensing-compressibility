"""Synthetic 16-budget fixed-set and alias examples, no server or real score reads."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"/"revision"))
import stage2_simbench_l0_degree_contrasts_20261213_r1 as contrast
import stage2_simbench_l0_degree_worker_20261213_r1 as worker

d = worker.degree


def totals(k,loss):
    return {view:dict(target_observation_count=n*d.ROWS,prediction_coverage_given_observed_truth=1.,
                      zero_observation_node_count=0,sum_squared_error=float(n*d.ROWS*loss),
                      matched_reference_sum_squared_error=float(n*d.ROWS))
            for view,n in (("all_network",d.N),("fixed_sentinel",d.TEST),("dynamic_unretained",d.N-k))}


def inputs():
    primary=dict(schema=d.SERVICE,state="SIMBENCH_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION",
                 case=d.CASE,scheduler_task_id="t30954",node="node002",fit_task="t30930",partition_task="t30949",
                 method="sample_lmmse",placement="accepted_stage1_ranking_excluding_fixed_sentinels",
                 expected_budgets=d.BUDGETS,candidate_capacity=d.CANDIDATES,sentinel_count=d.TEST,
                 N=d.N,validation_rows=d.ROWS,unit="voltage_pu",sampling_seconds=900,
                 validation_first_timestamp_us=1470580200000000,validation_last_timestamp_us=1473741900000000,
                 time_basis="original_simulated_calendar_no_timezone_conversion",raw_valid_truth_only=True,
                 all_finite_mask_from_original_boundary_semantics=True,same_information_reference=True,
                 training_or_ID_redraw=False,future_read=False,output=str(d.ROOT/"data"/d.SERVICE/d.CASE),
                 results=[dict(budget=k,views=totals(k,4)) for k in d.BUDGETS])
    ids=[10000+i for i in range(d.N)]
    candidate=list(range(d.CANDIDATES))
    order=candidate.copy()
    order[0],order[1]=order[1],order[0]
    order[39],order[-1]=order[-1],order[39]
    source=dict(schema=d.PLACEMENT,case=d.CASE,scheduler_task_id="t46059",node="node001",partition_task="t30949",
                budgets=d.BUDGETS,primary_order_recomputed=False,validation_or_future_read=False,
                physical_node_ids=ids,candidate_rows=candidate,fixed_sentinel_rows=list(range(d.CANDIDATES,d.N)),
                orders={d.PRIMARY:candidate,d.DEGREE:order})
    control=dict(worker.expected("t46071","node005"),results=[],aliases=[39],new_predictions=15)
    ledger=[]
    for k in d.BUDGETS:
        alias=k==39
        data=dict(budget=k,owner=d.PRIMARY if alias else d.DEGREE,status="exact_set_alias" if alias else "new_degree")
        diag=None if alias else {worker.BACK:1e-15,worker.FORWARD:1e-8}
        ledger.append(dict(data,selected_rows=order[:k],selected_physical_ids=[ids[i] for i in order[:k]]))
        control["results"].append(dict(data,numerical_diagnostics=diag,views=totals(k,4 if alias else (1 if k==41 else 9))))
    return primary,control,source,ledger


class SimBenchContrast(unittest.TestCase):
    def test_set_alias_signed_mse_and_fixed_views(self):
        r=contrast.compare(worker,*inputs())
        rows=r["primary_views"]
        self.assertEqual(len(rows),32)
        self.assertEqual([x["position_gain_mse"] for x in rows[:6]],[0,0,-3,-3,5,5])
        self.assertEqual([x["n"] for x in rows[:2]],[6824188,685230])
        self.assertEqual([rows[i]["common_retained"] for i in (0,2)],[39,40])
        self.assertEqual(rows[4]["degree_rmse"],3)
        self.assertFalse(any("position_gain_mse" in x for x in r["dynamic_unretained_descriptive_only"]))

    def test_no_alias_replacement_or_count_drift(self):
        for k in (0,1):
            values=inputs()
            cell=values[1]["results"][k]["views"]["fixed_sentinel"]
            cell["sum_squared_error" if not k else "target_observation_count"]+=1
            with self.assertRaisesRegex(ValueError,"incomplete original-unit" if k else "alias does not carry"):
                contrast.compare(worker,*values)

    def test_wrong_bus_or_test_prefix(self):
        values=inputs()
        values[3][1]["selected_physical_ids"][0]+=1
        with self.assertRaisesRegex(ValueError,"wrong physical set"):
            contrast.compare(worker,*values)
        values=inputs()
        values[2]["orders"][d.DEGREE][0]=d.CANDIDATES
        with self.assertRaisesRegex(ValueError,"wrong network"):
            contrast.compare(worker,*values)
