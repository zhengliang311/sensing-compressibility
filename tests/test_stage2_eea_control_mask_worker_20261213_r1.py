"""Synthetic calibration join, service axes and calendar. No files opened."""
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_control_mask_worker_20261213_r1 as w
from scripts.revision import stage2_eea_train_only_tikhonov_calibration_20261125_r1 as cal
from scripts.revision import stage2_eea_webtris_matched_placement_scoring_20261117_r1 as daily
from scripts.revision import stage2_three_mature_retained_service_20261112_r1 as service
from tests.test_stage2_eea_control_validation_panel_20261213_r1 import fixture


class Role(str):
    def stat(self):
        return SimpleNamespace(st_size=12345)


def inputs():
    loaded,joined,orders,ids,lap = fixture()
    joined.update(schema=w.JOIN,shard="parameter_join",scheduler_task_id="t99123",node="node004",
                  output=str(w.ROOT/"data"/w.JOIN/w.CASE),parameter_count=36,
                  seven_lambda_factorization_coordinates=812434)
    s,b = service.CASES[w.CASE],loaded.binding
    part = dict(case=w.CASE,N=146,K_op=103,candidate_capacity=131,ranking_task="t11468",fixed_sentinel_count=15,
                fixed_sentinel_row_positions=b.sentinel_rows.tolist(),fixed_sentinel_physical_ids=ids[b.sentinel_rows].tolist(),
                original_budgets=list(w.panel.BUDGETS),baseline_extra_mandatory_physical_ids=[],artifacts={})
    qr = dict(state="FIXED_K_PHYSICAL_ORDER_CREATED")
    base = dict(schema=daily.PLACEMENT_NAME,case=w.CASE,budgets=list(w.panel.BUDGETS),physical_only_QR=qr,
                validation_or_future_read=False)
    records = dict(join=joined,input_complete=dict(schema=s["input_name"],case=w.CASE,state=s["input_state"],
        scheduler_task_id="t28704",training_task="t7160",future_numeric_values_read=False,raw_mask_is_scoring_truth=True,
        artifacts={}),boundary_manifest=dict(schema=s["boundary"],artifacts={}),
        sentinel_complete=dict(schema=cal.IDS_NAME,scheduler_task_id="t30932",
            state="ADOPTED_RANDOM_SENTINEL_TRAINING_IDS_PUBLISHED_ONLY",results=[part]),
        graph=dict(schema="stage1b_eea_air_training_graph_20261017_r1",scheduler_task_id="t7273",
            state="TRAINING_GRAPH_AND_NODE_STRUCTURE_PUBLISHED_ONLY",view="full_training",scale_id="eea_hourly_pm25_germany_L0",
            source_view=str(cal.BOUNDARY/"full_training"),validation_or_future_read=False,held_block_read=False,
            summary=dict(physical_node_count=146,K_op=103,fitting_rows=35064),
            artifacts={"normalized_node_operator.npz":dict(format="scipy_csr_npz",shape=[146,146],dtype="float64",nnz=lap.nnz)}),
        placement=dict(base,state="TRAINING_GEOGRAPHIC_PLACEMENT_IDS_CREATED_ONLY",scheduler_task_id="t30979",
            node="node005",uid=1004,gid=1008,N=146,K=103,candidate_count=131,sentinel_count=15,
            graph_task="t7273",partition_task="t30932",order_count=103,random_replicates=99,
            primary_order_reused=True,five_arm_family_complete=True,score_or_fit_read=False),
        orders=dict(base,physical_node_ids=ids.tolist(),candidate_rows=b.complete_ranking[:131].tolist(),
            fixed_sentinel_rows=b.sentinel_rows.tolist(),primary_order_recomputed=False,
            orders={a:orders.get(a,np.roll(np.arange(131),i).tolist()) for i,a in enumerate(daily.ALL_ORDERS)}),
        sample=dict(schema=daily.NAME,state=daily.STATE,scheduler_task_id="t30981",node="node003",case=w.CASE,
            shard="deterministic",order_names=list(daily.DETERMINISTIC),budgets=list(w.panel.BUDGETS),
            views=list(daily.VIEWS),common_day_view_raw_mask_counts=True))
    counts = np.column_stack([x.reshape(365,-1).sum(axis=1,dtype=np.int64)
                              for x in (loaded.mask,loaded.mask[:,b.sentinel_rows])])
    arrays = dict(validation_ids=ids,boundary_ids=ids,graph_ids=ids,mask=loaded.mask,timestamps=loaded.timestamps,
                  ranking=b.complete_ranking,sentinel_rows=b.sentinel_rows,center=b.training_center_transformed,
                  scale=b.training_scale_transformed,days=loaded.timestamps[::24],counts=np.tile(counts,(1,48)))
    modules = SimpleNamespace(calibration=cal,
        service=SimpleNamespace(source_inputs=service.source_inputs,CASES=service.CASES,
            _path=lambda src,key:Role(key),_array=lambda src,key,artifacts:arrays[key]),
        daily=SimpleNamespace(NAME=daily.NAME,STATE=daily.STATE,DETERMINISTIC=daily.DETERMINISTIC,
            VIEWS=daily.VIEWS,bind_orders=daily.bind_orders,read_json=lambda key,n:records[key]))
    return modules,w.binding(joined,12345),arrays,lap


class AnnualMasks(unittest.TestCase):
    def test_metadata_and_inputs_only(self):
        refs = w.source_inputs(service)
        self.assertEqual(len({v["path"] for v in refs.values()}),23)
        self.assertFalse(set(refs)&{"model","truth","mean_model","covariance","fit_complete"})
        self.assertFalse(any("sse" in r["path"] for r in refs.values()))
        modules,request,arrays,lap = inputs()
        with patch.object(w.np,"load",side_effect=lambda path,**kw:arrays[path]), \
                patch.object(w.sp,"load_npz",return_value=lap):
            result = w.compute("t99124","node004",request,modules)
        self.assertEqual(result["within_limit"]+result["blocked"],36)
        self.assertLess(len(json.dumps(result,allow_nan=False).encode()),32768)
        self.assertTrue(result["controls"][5]["eligible"])
        self.assertEqual(result["controls"][6]["unavailable_reason"],"annual_availability_pattern_limit")
        result["controls"][6]["eligible"] = True
        with self.assertRaisesRegex(ValueError,"coverage"):
            w.check_counts(result,request)

    def test_reject_wrong_training_parameter_before_mask_or_graph(self):
        modules,request,_,_ = inputs()
        request["parameters"][0][1] = 10.
        with self.assertRaisesRegex(ValueError,"parameter join"):
            w.compute("t99124","node004",request,modules)

    def test_preserved_annual_sum_cannot_mask_one_changed_daily_column(self):
        _,request,arrays,_ = inputs()
        counts = arrays["counts"]
        counts[0,95] -= 1
        counts[1,95] += 1
        cells = {w.GRID[0]:SimpleNamespace(daily_valid_count=counts[:,:2])}
        with self.assertRaisesRegex(ValueError,"denominators"):
            w.summarize("t99124","node004",request,cells,arrays["timestamps"],arrays["days"],counts)
