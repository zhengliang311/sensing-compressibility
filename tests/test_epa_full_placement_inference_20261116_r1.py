"""Synthetic complete-family integration; no original science arrays or remote IO."""
from copy import deepcopy
import io
import json
from pathlib import Path
from types import SimpleNamespace
import sys
import unittest
from unittest.mock import patch

import numpy as np

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import stage2_epa_matched_placement_full_inference_20261116_r1 as new
import stage2_epa_matched_placement_scoring_20261115_r1 as scoring
import stage2_epa_88101_matched_placement_merge_20261115_r1 as merge
import stage2_epa_88101_paired_inference_math_20261110_r1 as days
import stage2_epa_88101_paired_inference_20261110_r1 as reader
import stage2_epa_88101_train_only_tikhonov_calibration_20261108_r1 as identity

MODULES=dict(scoring=scoring,merge=merge,day_sampler=days,primary_reader=reader,training_identity=identity)


def fixture():
    ledger=[];cursor=0
    for case in new.CASES:
        for method in reader.METHODS:
            for budget in new.BUDGETS[case]:
                for view in new.VIEWS:
                    available=method!='strict_bandlimited'
                    ledger.append([case,method,budget,view,'available' if available else 'unavailable',
                        cursor if available else None,'synthetic_source',None if available else ['synthetic_unavailable'],None])
                    cursor+=int(available)
    artifacts={name+'.npy':dict(shape=[365] if name=='day_start_us' else [365,88],
        dtype='int64' if name in ('day_start_us','valid_count') else 'float64') for name in new.ARRAYS}
    report=dict(schema=reader.DAILY_NAME,state='DAILY_VALIDATION_SUFFICIENT_STATISTICS_PUBLISHED_NOT_INFERENCE',
        scheduler_task_id='t30919',uid=1004,gid=1008,node='node006',binding=dict(schema=reader.DAILY_NAME,
            output=reader.DAILY_OUTPUT.as_posix(),budgets=new.BUDGETS,methods=list(reader.METHODS),views=list(new.VIEWS),
            validation_GMT=['2022-01-01T00:00:00','2023-01-01T00:00:00'],accepted_quarter_block_days=[28,21,21,35]),
        prediction_or_training=False,bootstrap_or_count_selection=False,future_read=False,
        calendar_days=365,primary_coordinates=132,available_primary_coordinates=88,unavailable_primary_coordinates=44,
        totals_closure=dict(coordinates=88,exact_valid_counts=True),ledger_columns=list(reader.DAILY_COLUMNS),
        ledger_rows=ledger,artifacts=artifacts)
    baseline=100+np.arange(365)/10
    primary=dict(day_start_us=merge.DAYS.copy(),model_sse=np.tile(baseline[:,None],(1,88)),
        matched_reference_sse=np.tile((baseline+10)[:,None],(1,88)),valid_count=np.full((365,88),20,dtype=np.int64))
    ids=dict(schema=identity.ID_NAME,state='ADOPTED_BASELINE_AND_FIXED_SENTINEL_TRAINING_IDS_BOUND_ONLY',
        scheduler_task_id='t30664',case='two_cases',results=[])
    payloads={}
    for case in new.CASES:
        item=scoring.CASES[case];n,k=item['N'],item['K'];physical=np.array(['%011d'%i for i in range(n)])
        rank=list(range(n));train=identity.CASES[case]
        ids['results'].append(dict(case=case,ranking_row_positions=rank,original_training_N=n,original_K=k,
            guidance_task=train['guidance_task'],fit_task=train['fit_task'],baseline_candidate_capacity=k,
            fixed_sentinel_count=n-k,ranked_physical_ids=physical.tolist(),candidate_row_positions=rank[:k],
            candidate_physical_ids=physical[:k].tolist(),fixed_sentinel_row_positions=rank[k:],
            fixed_sentinel_physical_ids=physical[k:].tolist(),baseline_extra_mandatory_physical_ids=[],
            original_ranking_rebuilt_or_changed=False,actual_IDs_bound=True))
        orders={name:np.roll(np.arange(k),1).tolist() for name in scoring.ORDER_NAMES}
        orders[scoring.PRIMARY]=rank[:k];orders['spatial_coverage']=np.roll(np.arange(k),2).tolist()
        orders['physical_only_QR']=np.roll(np.arange(k),3).tolist()
        if case==new.CASES[1]:del orders['physical_only_QR']
        physical_state=dict(state=item['physical_state'])
        placement=dict(schema=scoring.PLACEMENT_NAME,state='TRAINING_PLACEMENT_IDS_CREATED_ONLY',
            scheduler_task_id=item['placement_task'],node=item['placement_node'],case=case,uid=1004,gid=1008,
            N=n,candidate_count=k,sentinel_count=n-k,budgets=item['budgets'],order_count=len(orders),random_replicates=99,
            five_arm_family_complete=case==new.CASES[0],physical_only_QR=physical_state)
        record=dict(schema=scoring.PLACEMENT_NAME,case=case,budgets=item['budgets'],physical_node_ids=physical.tolist(),
            candidate_rows=rank[:k],fixed_sentinel_rows=rank[k:],primary_order_recomputed=False,
            validation_or_future_read=False,orders=orders,physical_only_QR=physical_state)
        all_rows=scoring.build_ledger(case,orders);groups={}
        for shard in new.SHARDS:
            wanted=scoring.orders_in_shard(shard);rows=[deepcopy(r) for r in all_rows if r['order_name'] in wanted]
            counts={s:sum(r['status']==s for r in rows) for s in ('computed','primary_reuse','exact_set_alias','unavailable')}
            ncol=2*counts['computed'];column_rows=[];point_rows=[]
            arrays=dict(day_start_us=merge.DAYS.copy(),model_sse=np.empty((365,ncol)),
                matched_reference_sse=np.empty((365,ncol)),valid_count=np.full((365,ncol),20,dtype=np.int64))
            j=0
            for row in rows:
                if row['status']!='computed':continue
                row['daily_columns']=dict(zip(new.VIEWS,(j,j+1)))
                sign=-1 if row['order_name']=='spatial_coverage' else 1
                model=baseline+sign*(4+2*np.sin(np.arange(365)/21))
                for view in new.VIEWS:
                    arrays['model_sse'][:,j]=model;arrays['matched_reference_sse'][:,j]=baseline+10
                    column_rows.append(dict(coordinate_key=row['coordinate_key'],view=view))
                    point_rows.append(dict(coordinate_key=row['coordinate_key'],view=view,model_sse=float(model.sum()),
                        matched_reference_sse=float((baseline+10).sum()),valid_count=365*20));j+=1
            task,node=new.TASKS[case][shard]
            complete=dict(schema=new.SCORING,state=scoring.STATE,case=case,shard=shard,scheduler_task_id=task,node=node,
                uid=1004,gid=1008,output=(new.ROOT/'data'/new.SCORING/case/shard).as_posix(),
                placement_task=item['placement_task'],order_names=list(wanted),budgets=item['budgets'],
                ledger_rows=len(rows),status_counts=counts,daily_columns=ncol,views=list(new.VIEWS),
                primary_daily_task='t30919',primary_metadata_unchanged=True,fitted_again=False,future_read=False,
                predictions_archived=False,inference_or_selection=False,scientific_acceptance=False,
                json_outputs=['ledger.json','columns.json','point_totals.json'],
                artifacts={name+'.npy':dict(shape=list(value.shape),dtype=str(value.dtype)) for name,value in arrays.items()})
            groups[shard]=dict(complete=complete,ledger=rows,columns=column_rows,point_totals=point_rows,arrays=arrays)
        payloads[case]=dict(placement_complete=placement,placement_orders=record,groups=groups)
    return report,primary,ids,payloads


class TestFullInference(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.original=fixture()

    def test_real_frozen_scope_and_full_synthetic_owner_merge(self):
        self.assertEqual(json.loads((REPO/'configs'/f'{new.NAME}.json').read_text()),new.definition())
        inputs=new.source_inputs();self.assertEqual(len(inputs),170)
        self.assertEqual(len({v[0] for groups in new.TASKS.values() for v in groups.values()}),20)
        self.assertFalse(any('validation_pm25' in x['path'] or 'prediction' in x['path'] for x in inputs.values()))
        family,difference,count,closure=new.merge_payloads(MODULES,*self.original)
        self.assertEqual((len(family),difference.shape,count.shape),(176,(365,140),(365,140)))
        self.assertEqual((closure['ledger_coordinates'],closure['available_view_columns']),(2266,4510))
        self.assertEqual((closure['maximum_budget_aliases'],closure['primary_columns_reused']),(203,44))
        self.assertEqual(closure['status_counts']['unavailable'],11)
        self.assertTrue(np.any(difference<0));self.assertTrue(np.any(difference>0))

    def test_missing_duplicate_wrong_original_identity_and_changed_owner_hold(self):
        for kind in ('missing','duplicate','identity','owner','primary'):
            with self.subTest(kind=kind):
                report,primary,ids,payloads=deepcopy(self.original)
                own=payloads[new.CASES[0]];group=own['groups']['random_88_98']
                if kind=='missing':del own['groups']['random_88_98']
                elif kind=='duplicate':group['ledger'][1]=deepcopy(group['ledger'][0])
                elif kind=='identity':group['complete']['scheduler_task_id']='t999999'
                elif kind=='owner':group['ledger'][0]['owner_key']='missing_owner'
                else:report['scheduler_task_id']='t30920'
                with self.assertRaises(ValueError):new.merge_payloads(MODULES,report,primary,ids,payloads)

    def test_actual_read_join_frozen_sampler_inference_exclusive_summary_path(self):
        report,primary,ids,payloads=self.original;sources=new.source_inputs();values={}
        values['training_ids']=ids;values['primary_complete']=report
        values.update({'primary_'+k:v for k,v in primary.items()})
        for case,own in payloads.items():
            for role in ('placement_complete','placement_orders'):values[case+'/'+role]=own[role]
            for shard,block in own['groups'].items():
                for role in ('complete','ledger','columns','point_totals'):values[case+'/'+shard+'/'+role]=block[role]
                for role,value in block['arrays'].items():values[case+'/'+shard+'/'+role]=value
        self.assertEqual(set(values),set(sources));by_path={sources[k]['path']:v for k,v in values.items()}
        observed=[];published={};directories=set()
        class FakePath:
            def __init__(self,path):self.path=str(path)
            def __truediv__(self,name):return FakePath(self.path+'/'+name)
            def stat(self):
                value=by_path[self.path]
                return SimpleNamespace(st_size=value.nbytes+128 if isinstance(value,np.ndarray) else len(json.dumps(value).encode()))
            def read_text(self,encoding):observed.append(self.path);return json.dumps(by_path[self.path])
            def mkdir(self,parents,exist_ok):
                if self.path in directories:raise FileExistsError(self.path)
                self_outer.assertTrue(parents);self_outer.assertFalse(exist_ok);directories.add(self.path)
            def open(self,mode):
                self_outer.assertEqual(mode,'xb')
                if self.path in published:raise FileExistsError(self.path)
                key=self.path
                class Sink(io.BytesIO):
                    def close(self):
                        if not self.closed:published[key]=self.getvalue()
                        super().close()
                return Sink()
        def load(path,mmap_mode,allow_pickle):
            self.assertEqual((mmap_mode,allow_pickle),('r',False));observed.append(path.path);return by_path[path.path]
        self_outer=self
        with patch.object(new,'load_modules',return_value=MODULES),patch.object(new,'Path',FakePath),patch.object(new.np,'load',side_effect=load):
            final=new.run(task='t999999',node='node001')
        self.assertEqual(set(observed),set(by_path));self.assertEqual(len(observed),170)
        self.assertEqual(list(published),[new.specification()['complete']])
        body=next(iter(published.values()));self.assertLessEqual(len(body),32768)
        self.assertEqual(json.loads(body)['state'],new.STATE)
        self.assertEqual(len(final['interval_rows']),176);self.assertEqual(final['inferential_coordinates'],140)
        self.assertGreater(final['positive_simultaneous_bounds'],0)
        self.assertTrue(any(r[5] is not None and r[5]<0 for r in final['interval_rows']))
        self.assertEqual(sum(r[4]=='identical_retained_set' for r in final['interval_rows']),14)
        self.assertEqual(sum(r[4]=='unavailable' for r in final['interval_rows']),22)
        self.assertFalse(final['replicate_arrays_written']);self.assertFalse(final['budget_or_deployment_selected'])
        print('new synthetic complete bytes='+str(len(body)))


if __name__=='__main__':unittest.main()
