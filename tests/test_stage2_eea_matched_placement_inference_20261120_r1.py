"""New synthetic EEA-only contracts. No accepted outcome arrays are read."""
import itertools
import json
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_matched_placement_inference_20261120_r1 as w


class EEAInference(unittest.TestCase):
    def test_block_samples_keep_each_quarter_and_use_exact_circular_weights(self):
        actual=w.common_draw_weights((5,6),3,8,17)
        rng=np.random.Generator(np.random.PCG64(17));expected=[]
        for n in (5,6):
            starts=rng.integers(0,n,size=(8,2))
            expected.append([np.bincount([(s+j)%n for s in starts[i] for j in range(3)][:n],minlength=n) for i in range(8)])
        np.testing.assert_array_equal(actual,np.column_stack(expected))
        np.testing.assert_array_equal(actual[:,:5].sum(axis=1),5)
        np.testing.assert_array_equal(actual[:,5:].sum(axis=1),6)

    def test_common_pooled_resampled_denominator_and_joint_absolute_rank(self):
        count=np.array([[2,2,2],[8,8,8]])
        left=np.zeros((2,3));right=np.array([[4.,0.,2.],[0.,16.,8.]])
        weights=np.array([[2,0],[0,2],[1,1],[1,1]],dtype=float)
        point,sd,variable,critical=w.simultaneous(left,right,count,weights,3)
        samples=np.array([[2.,0.,1.],[0.,2.,1.],[.4,1.6,1.],[.4,1.6,1.]])
        np.testing.assert_allclose(point,[.4,1.6,1.]);np.testing.assert_allclose(sd,samples.std(axis=0,ddof=1))
        np.testing.assert_array_equal(variable,[True,True,False])
        ref=np.max(np.abs((samples[:,:2]-point[:2])/sd[:2]),axis=1)
        self.assertAlmostEqual(critical,sorted(ref)[2])
        with self.assertRaisesRegex(ValueError,'empty.*denominator'):
            w.simultaneous(left,right,np.array([[0,2,2],[8,8,8]]),weights,3)

    def test_fixed_99_equal_losses_and_all_96_bounded_result_rows(self):
        left=np.column_stack([np.arange(1,366,dtype=float),np.arange(366,731,dtype=float)])
        scores={(name,b):left.copy() for name,b in itertools.product((w.PRIMARY,*w.CONTROLS[:3],*w.RANDOM),w.BUDGETS)}
        for b in w.BUDGETS:
            scores[w.RANDOM[-1],b]=left*100  # equals twice the primary only if all 99 weights stay equal
            scores[w.CONTROLS[0],b]=left*.5
        with patch.object(w,'REPLICATES',30),patch.object(w,'RANK',29),patch.object(w,'common_draw_weights',lambda: original(replicates=30)):
            rows,critical=w.analyze(scores,np.ones_like(left,dtype=np.int64))
        self.assertEqual(len(rows),96)
        self.assertGreater(critical,0)
        np.testing.assert_allclose(rows[-1][4:7],[548.,1096.,548.])
        self.assertTrue(all(r[10]=='unavailable' for r in rows if r[0] in (1,2)))
        self.assertTrue(all(r[8]<r[6]<r[9] for r in rows if r[0] in (0,3)))
        self.assertLess(len(json.dumps(dict(interval_rows=rows),separators=(',',':'),allow_nan=False).encode()),30000)

    def test_original_direct_ownership_and_pooled_closure(self):
        g=w.GROUPS[1];shard,kind,task,node,orders=g
        n=len(orders)*len(w.BUDGETS);nc=2*n
        base=np.array(w.COUNTS,dtype=np.int64)//365
        counts=np.tile(base,(365,1));counts[-1]+=np.array(w.COUNTS)-counts.sum(axis=0)
        count=np.tile(counts,(1,n));sse=count.astype(np.float64)*.75
        arrays=dict(day_start_us=np.datetime64('2022-01-01','us').astype(np.int64)+np.arange(365,dtype=np.int64)*86400000000,
                    model_sse=sse,valid_count=count)
        path=(w.ROOT/'data'/w.SOURCE_NAMES[kind]/w.CASE/shard).as_posix();ledger=[];columns=[];points=[]
        for i,(order,b) in enumerate(itertools.product(orders,w.BUDGETS)):
            key=f'{w.CASE}/{order}/k{b}'
            ledger.append(dict(coordinate_key=key,case=w.CASE,order_name=order,budget=b,status='computed',owner_key=key,
                               owner_shard=shard,daily_source=path,daily_columns=dict(zip(w.VIEWS,(2*i,2*i+1))),
                               selected_rows=[(j+orders.index(order))%146 for j in range(b)]))
            for v,c in zip(w.VIEWS,(2*i,2*i+1)):
                ident=dict(coordinate_key=key,view=v);columns.append(ident)
                points.append(dict(ident,valid_count=int(count[:,c].sum()),model_sse=float(sse[:,c].sum())))
        report=dict(schema=w.SOURCE_NAMES[kind],state=w.SOURCE_STATES[kind],case=w.CASE,shard=shard,scheduler_task_id=task,
            node=node,uid=1004,gid=1008,output=path,order_names=list(orders),budgets=list(w.BUDGETS),views=list(w.VIEWS),
            status_counts=dict(computed=n,exact_set_alias=0),ledger_rows=n,daily_columns=nc,calendar_days=365,native_rows=8760,
            native_step_minutes=60,time_basis='UTC',unit='ug/m3',placement_task='t30979',primary_task='t30944',fit_task='t30920',
            partition_task='t30932',common_day_view_raw_mask_counts=True,exact_set_alias_owners_resolved=True,future_read=False,
            retraining=False,primary_prediction_recomputed=False,inference_or_count_selection=False,scientific_acceptance=False,
            random_range=[0,11],external_owner_sources=[],artifacts={k+'.npy':dict(shape=list(a.shape),dtype=str(a.dtype)) for k,a in arrays.items()})
        got,common,sets=w.check_block(g,report,ledger,columns,points,arrays)
        self.assertEqual((len(got),len(sets)),(132,132));np.testing.assert_array_equal(common,counts)
        ledger[0]['owner_key']='wrong'
        with self.assertRaisesRegex(ValueError,'direct owner'):
            w.check_block(g,report,ledger,columns,points,arrays)
        ledger[0]['owner_key']=ledger[0]['coordinate_key'];points[0]['model_sse']+=1
        with self.assertRaisesRegex(ValueError,'pooled model SSE'):
            w.check_block(g,report,ledger,columns,points,arrays)


original=w.common_draw_weights

if __name__=='__main__':unittest.main()
