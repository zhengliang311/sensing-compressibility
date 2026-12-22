"""FIRST4: new L2 shard mapping, original binding, and mechanical scalar joining only."""
import copy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts/revision"))
import stage2_epa_88101_l2_lazy_tikhonov_calibration_20261108_r1 as w
import stage1b_four_saved_sampling_stability_20261103_r1 as grid
import prepare_submit_stage2_epa_88101_l2_lazy_tikhonov_calibration_once_20261108_r1 as caller


def fixtures():
    budgets, requests = grid.original_grid(312,272,272)
    reports, evidence = [], {}
    columns = ["budget","lambda","pooled_count","pooled_SSE","pooled_MSE",
        *[x for i,_,_ in w.BLOCKS for x in (i+"_count",i+"_SSE")],"max_solve_backward_error"]
    for index,(shard,values) in enumerate(w.SHARDS.items()):
        rows = [[k,lam,10,30.,3.,1,3.,2,6.,3,9.,4,12.,1e-15] for k in values for lam in w.LAMBDAS]
        result = dict(original_requests=requests,unique_feasible_budgets=budgets,shard_budgets=list(values),
            selected_lambda_by_budget=[dict(budget=k,selected_lambda=min(w.LAMBDAS)) for k in values],
            curve_columns=columns,curve_rows=rows,lambda_coordinate_count=len(rows),block_coordinate_count=4*len(rows))
        task,node = "t"+str(99990+index),"node%03d"%(index+1)
        reports.append(w.report_for("L2__full_training",shard=shard,task=task,node=node,
            runtime=dict(python="3.10.14",numpy="2.1.3",scipy="1.13.1"),
            binding=dict(training_raw_observed_count=100,physical_ID_count=312,
                fixed_center_scale_and_physical_axis_bound=True,original_fit_metadata_task="t28713"),result=result))
        evidence[shard]=dict(task_id=task,node=node,original_exit_code=0,original_exit_token_matches=True,
            first_copy_bytes_compared=True,original="synthetic/"+shard+"/complete.json")
    return reports,evidence


class FirstL2ShardEntry(unittest.TestCase):
    def test_new_fixed_config_and_original_15_inputs(self):
        self.assertEqual(json.loads((ROOT/"configs"/(w.NAME+".json")).read_text(encoding="utf-8")),w.binding_definition())
        self.assertEqual(tuple(w.CASES),("L2__full_training",))
        self.assertEqual(w.ALL_BUDGETS,(6,16,31,47,62,94,136,156,204,218,272))
        inputs=w.source_inputs("L2__full_training")
        self.assertEqual(len(inputs),15)
        self.assertEqual(inputs["original_math_core"]["path"],w.CORE.as_posix())
        self.assertTrue(all("2022_fixed" not in v["path"] and "covariance.npy" not in v["path"] for v in inputs.values()))
        outputs,signatures=[],[]
        for shard in w.SHARDS:
            item=caller.descriptor("calibration","L2__full_training",shard,"node002")
            self.assertEqual((item["cpu_cores"],item["ram_mib"],item["max_auto_retry"],item["result_sync"]),(1,4096,0,False))
            self.assertIn("--shard "+shard,item["command"])
            self.assertIn("--case L2__full_training",item["command"])
            self.assertEqual(item["output"],w.specification("L2__full_training",shard)["output"])
            outputs.append(item["output"]);signatures.append(item["signature"])
        self.assertEqual(len(set(outputs)),6);self.assertEqual(len(set(signatures)),6)
        for case,shard in (("L1__full_training","low6"),("L2__full_training","bad")):
            with self.assertRaises(ValueError):caller.descriptor("calibration",case,shard,"node002")
        wire,inventory=caller.members("calibration")
        self.assertEqual([v["name"] for v in inventory],[w.NAME+".py",w.NAME+".json",w.CORE_NAME+".py"])
        self.assertLessEqual(len(wire),2097152)

    def test_new_shard_whole_budget_four_year_lambda_calls(self):
        called=[]
        def choose(context,*,k):
            called.append(k)
            curve=[]
            for lam in w.LAMBDAS:
                folds=[dict(fold_id=i,scored_observation_count=j+1,sum_squared_error_centered_transformed=3.*(j+1),
                    maximum_solve_backward_error=1e-15) for j,(i,_,_) in enumerate(w.BLOCKS)]
                curve.append(dict(lambda_=lam))
                curve[-1]={"lambda":lam,"folds":folds,"pooled_scored_observation_count":10,
                    "pooled_sum_squared_error_centered_transformed":30.,"pooled_mean_squared_error_centered_transformed":3.}
            return min(w.LAMBDAS),curve
        context=SimpleNamespace(node_ids=tuple(range(312)))
        result=w.calibrate(context,core=SimpleNamespace(_select_tikhonov_lambda=choose),grid=grid,capacity=272,k_op=272,shard="low6")
        self.assertEqual(called,list(w.SHARDS["low6"]))
        self.assertEqual((len(result["curve_rows"]),result["block_coordinate_count"]),(42,168))
        self.assertEqual(len(result["original_requests"]),16)
        self.assertEqual(sum(r["status"]=="unavailable" for r in result["original_requests"]),5)
        with self.assertRaisesRegex(ValueError,"shard"):w.calibrate(context,core=None,grid=grid,capacity=272,k_op=272,shard="bad")

    def test_new_complete_join_and_reject_missing_duplicate_wrong_or_unqualified(self):
        reports,evidence=fixtures()
        joined=w.join_reports(list(reversed(reports)),evidence,grid=grid)
        self.assertEqual((len(joined["curve_rows"]),joined["lambda_coordinate_count"],joined["block_coordinate_count"]),(77,77,308))
        self.assertEqual(joined["unique_feasible_budgets"],list(w.ALL_BUDGETS))
        self.assertEqual(len(joined["original_requests"]),16)
        self.assertFalse(joined["old_partial_progress_rows_accepted"])
        self.assertFalse(joined["scientific_recomputation"])
        for record in reports:
            self.assertLessEqual(len(json.dumps(record,separators=(",",":"),allow_nan=False).encode()),32768)
        for mutation in ("missing","duplicate_shard","wrong_shard","duplicate_coord","bad_count","bad_choice","different_requests","excess_backward_error","wrong_runtime","wrong_core","duplicate_task"):
            wrong=copy.deepcopy(reports)
            if mutation=="missing":wrong.pop()
            elif mutation=="duplicate_shard":wrong[-1]=copy.deepcopy(wrong[0])
            elif mutation=="wrong_shard":wrong[-1]["shard"]="not_a_shard"
            elif mutation=="duplicate_coord":wrong[0]["curve_rows"][1]=copy.deepcopy(wrong[0]["curve_rows"][0])
            elif mutation=="bad_count":wrong[0]["curve_rows"][0][2]+=1
            elif mutation=="bad_choice":wrong[0]["selected_lambda_by_budget"][0]["selected_lambda"]=100.
            elif mutation=="different_requests":wrong[0]["original_requests"][0]["rounded_budget"]=999
            elif mutation=="excess_backward_error":wrong[0]["curve_rows"][0][13]=1e-8
            elif mutation=="wrong_runtime":wrong[0]["runtime"]["numpy"]="0"
            elif mutation=="wrong_core":wrong[0]["mathematical_core"]="wrong.py"
            else:wrong[-1]["scheduler_task_id"]=wrong[0]["scheduler_task_id"]
            with self.subTest(mutation=mutation),self.assertRaises(ValueError):w.join_reports(wrong,evidence,grid=grid)
        for field,value in (("original_exit_code",1),("original_exit_token_matches",False),("first_copy_bytes_compared",False),("task_id","t30697")):
            bad=copy.deepcopy(evidence);bad["low6"][field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):w.join_reports(reports,bad,grid=grid)

    def test_new_adoption_and_original_failure_required_before_session(self):
        paths=[*w.ID_ACCEPTANCES,w.STATION_RULE,w.CALIBRATION,caller.AUTHORITY,caller.FAILURE,caller.ROUND]
        records={p:json.loads((ROOT/p).read_text(encoding="utf-8")) for p in paths}
        caller.require_predecessors(w,read_record=lambda p:records[p])
        for key,field,value in ((caller.AUTHORITY,"failed_predecessor","t0"),(caller.AUTHORITY,"fixed_shards",{}),
                (caller.FAILURE,"original_exit_code",0),(caller.FAILURE,"scientific_acceptance",True)):
            bad=copy.deepcopy(records);bad[key][field]=value
            with self.subTest(field=field),self.assertRaises(RuntimeError):
                caller.require_predecessors(w,read_record=lambda p:bad[p])


if __name__=="__main__":unittest.main()
