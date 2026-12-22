"""New WebTRIS aggregate contracts, synthetic daily statistics only."""
import copy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts/revision'))
import stage2_webtris_matched_placement_window_analysis_20261125_r1 as w


def fixture():
    """103 artificial fixed placements; the exact real arrays are never opened."""
    common=np.tile(np.asarray(w.COUNTS,dtype=np.int64)//21,(21,1))
    for vi,total in enumerate(w.COUNTS):common[:total%21,vi]+=1
    order_axis=(w.PRIMARY,*w.CONTROLS[:3],*w.RANDOM)
    scores={}
    for oi,order in enumerate(order_axis):
        for bi,budget in enumerate(w.BUDGETS):
            multiplier=(oi+2.123456789013)*(bi+1.678901234567)
            scores[order,budget]=common*(np.arange(42).reshape(21,2)/17.987654321+multiplier)
    blocks=[]
    for group in w.GROUPS:
        shard,kind,task,node,orders=group;n=len(orders)*16;ncols=2*n
        path=(w.ROOT/'data'/w.SOURCE_NAMES[kind]/w.CASE/shard).as_posix()
        counts=np.tile(common,(1,n));loss=np.concatenate([scores[o,b] for o in orders for b in w.BUDGETS],axis=1)
        arrays=dict(day_start_us=np.datetime64('2024-02-12','us').astype(np.int64)+np.arange(21,dtype=np.int64)*86400000000,
            model_sse=loss,valid_count=counts)
        statuses=dict(computed=n-(16 if not kind else 0),exact_set_alias=0)
        if not kind:statuses['primary_saved_prediction']=16
        report=dict(schema=w.SOURCE_NAMES[kind],state=w.SOURCE_STATES[kind],case=w.CASE,shard=shard,
            scheduler_task_id=task,node=node,uid=1004,gid=1008,output=path,order_names=list(orders),budgets=list(w.BUDGETS),
            views=list(w.VIEWS),status_counts=statuses,ledger_rows=n,daily_columns=ncols,calendar_days=21,native_rows=2016,
            native_step_minutes=15,time_basis='original_report_calendar_no_timezone_conversion',unit='vehicles_per_15_minute_reporting_interval',
            placement_task='t30980',primary_task='t30945',fit_task='t30921',partition_task='t30932',common_day_view_raw_mask_counts=True,
            exact_set_alias_owners_resolved=True,future_read=False,retraining=False,primary_prediction_recomputed=False,
            inference_or_count_selection=False,scientific_acceptance=False,
            artifacts={key+'.npy':dict(shape=list(value.shape),dtype=str(value.dtype)) for key,value in arrays.items()})
        if kind:
            start=w.RANDOM.index(orders[0]);report.update(random_range=[start,start+11],external_owner_sources=[])
            if kind==2:report['owner_publication_facts']=[]
        else:report['primary_original_totals_checked']=True
        ledger=[];columns=[];points=[]
        for i,(order,budget) in enumerate((o,b) for o in orders for b in w.BUDGETS):
            key=f'{w.CASE}/{order}/k{budget}'
            row=dict(coordinate_key=key,case=w.CASE,order_name=order,budget=budget,owner_key=key,
                status='primary_saved_prediction' if order==w.PRIMARY else 'computed',daily_columns=dict(zip(w.VIEWS,(2*i,2*i+1))),
                selected_rows=((np.arange(budget)+order_axis.index(order))%743).tolist())
            if kind:row.update(owner_shard=shard,daily_source=path)
            ledger.append(row)
            for j,view in enumerate(w.VIEWS):
                identity=dict(coordinate_key=key,view=view);columns.append(identity)
                points.append(dict(identity,valid_count=w.COUNTS[j],model_sse=float(loss[:,2*i+j].sum())))
        blocks.append((group,report,ledger,columns,points,arrays))
    return blocks,scores,common


class WebTRISWindowAnalysisContracts(unittest.TestCase):
    def test_all99_merge_and_direct_ownership_are_complete(self):
        blocks,scores,common=fixture();merged,counts=w.merge_blocks(blocks)
        self.assertEqual(len(merged),1648)
        np.testing.assert_array_equal(counts,common)
        np.testing.assert_array_equal(merged[w.RANDOM[-1],520],scores[w.RANDOM[-1],520])
        with self.assertRaisesRegex(ValueError,'incomplete'):w.merge_blocks(blocks[:-1])
        with self.assertRaisesRegex(ValueError,'duplicate'):w.merge_blocks([blocks[0],blocks[0]])
        wrong=copy.deepcopy(blocks[1]);wrong[2][0]['owner_shard']='random11_21'
        with self.assertRaisesRegex(ValueError,'original direct owner'):w.check_block(*wrong)

    def test_original_axes_counts_and_point_totals_cannot_silently_change(self):
        blocks,_,_=fixture();block=blocks[1]
        wrong=copy.deepcopy(block);wrong[3][0],wrong[3][1]=wrong[3][1],wrong[3][0]
        with self.assertRaisesRegex(ValueError,'column attribution'):w.check_block(*wrong)
        wrong=copy.deepcopy(block);wrong[5]['valid_count'][0,4]+=1
        with self.assertRaisesRegex(ValueError,'shared valid counts'):w.check_block(*wrong)
        wrong=copy.deepcopy(block);wrong[4][0]['model_sse']+=1
        with self.assertRaisesRegex(ValueError,'column attribution'):w.check_block(*wrong)
        wrong=copy.deepcopy(block);wrong[1]['future_read']=True
        with self.assertRaisesRegex(ValueError,'block identity'):w.check_block(*wrong)

    def test_pooled_pairing_equal_random_weight_weekly_and_adverse_day(self):
        common=np.ones((21,2),dtype=np.int64);common[0]=[100,10]
        scores={(order,492):np.ones((21,2),dtype=np.float64)*common for order in (w.PRIMARY,*w.CONTROLS[:3],*w.RANDOM)}
        scores[w.PRIMARY,492][0,0]=10000.0
        for i,order in enumerate(w.RANDOM):scores[order,492]=common*(i+1.0)
        result=w.analyze(scores,common,budgets=(492,))
        row=result['paired_rows'][0];expected=(120-10020)/120
        self.assertAlmostEqual(row[5],expected)
        self.assertLess(row[5],0)
        self.assertNotAlmostEqual(row[5],float(((scores[w.CONTROLS[0],492]-scores[w.PRIMARY,492])/common)[:,0].mean()))
        self.assertEqual(result['dominant_day_rows'][0][3],0)
        self.assertAlmostEqual(sum(result['daily_contribution_rows'][0]),expected)
        self.assertAlmostEqual(result['weekly_delta_rows'][0][0],-9900/106)
        self.assertEqual(result['weekly_delta_rows'][0][1:],[0.0,0.0])
        self.assertEqual(result['random_distribution_rows'][0][2:8],[1.,25.,50.,75.,99.,50.])
        self.assertEqual(result['random_distribution_rows'][0][8:],[83,0,16])
        self.assertAlmostEqual(result['paired_rows'][6][4],50.)
        self.assertAlmostEqual(result['paired_rows'][6][6],np.sqrt(50.))

    def test_fixed_window_report_stays_small_and_no_extra_source_is_read(self):
        _,scores,common=fixture()
        with patch.object(w,'merge_blocks',return_value=(scores,common)):
            report,details=w.run('t99999','node003')
        report.update(elapsed_seconds=123.123456789123,peak_rss_kib=123456)
        body=json.dumps(report,separators=(',',':'),allow_nan=False).encode()
        detail=json.dumps(details,separators=(',',':'),allow_nan=False).encode()
        self.assertLessEqual(len(body)+1,32768)
        self.assertLessEqual(len(detail)+1,262144)
        self.assertEqual((len(report['paired_rows']),len(report['weekly_delta_same_paired_row_order'])),(128,128))
        self.assertEqual((len(report['random_distribution_rows']),len(report['high_budget_full_network_dominant_days'])),(32,8))
        self.assertFalse(report['confidence_intervals']);self.assertEqual(report['bootstrap_replicates'],0)
        self.assertEqual(report['MAE'],'UNAVAILABLE_FROM_STORED_SSE')
        self.assertFalse(report['future_read']);self.assertTrue(report['original_adverse_results_preserved'])
        source=w.source_inputs();self.assertEqual(len(source),70)
        self.assertEqual({Path(value['path']).name for value in source.values()},
            {'complete.json','ledger.json','columns.json','point_totals.json','day_start_us.npy','model_sse.npy','valid_count.npy'})


if __name__=='__main__':unittest.main()
