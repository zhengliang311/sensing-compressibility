"""Only the new two-case daily-loss integration, using synthetic arrays."""
import copy
import contextlib
import io
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from scripts.revision import stage2_eea_webtris_matched_placement_scoring_20261117_r1 as w
from scripts.revision import stage2_epa_matched_placement_scoring_20261115_r1 as helper
from scripts.revision import stage2_train_only_sample_lmmse_validation as kernel
from scripts.revision import stage2_epa_guideline_scoring_20261109_r1 as scoring

REPO=Path(__file__).resolve().parents[1]


def records(case,binding,primary_views):
    s=w.CASES[case];candidate=binding.complete_ranking[:s['candidate_count']].tolist()
    orders={name:candidate.copy() for name in w.ALL_ORDERS}
    orders['physical_degree']=candidate[::-1]
    orders['spatial_coverage']=[candidate[0]]+candidate[2:]+candidate[1:2]
    orders['physical_only_QR']=candidate[1:]+candidate[:1]
    physical=dict(state='FIXED_K_PHYSICAL_ORDER_CREATED')
    complete=dict(schema=w.PLACEMENT_NAME,state='TRAINING_GEOGRAPHIC_PLACEMENT_IDS_CREATED_ONLY',case=case,
        scheduler_task_id=s['placement_task'],node=s['placement_node'],uid=1004,gid=1008,N=s['N'],K=s['K'],
        candidate_count=s['candidate_count'],sentinel_count=s['sentinel_count'],budgets=s['budgets'],
        graph_task=s['graph_task'],partition_task='t30932',order_count=103,random_replicates=99,
        primary_order_reused=True,five_arm_family_complete=True,validation_or_future_read=False,score_or_fit_read=False,
        physical_only_QR=physical)
    order_record=dict(schema=w.PLACEMENT_NAME,case=case,budgets=s['budgets'],physical_node_ids=binding.physical_ids.tolist(),
        candidate_rows=candidate,fixed_sentinel_rows=binding.sentinel_rows.tolist(),physical_only_QR=physical,
        primary_order_recomputed=False,validation_or_future_read=False,orders=orders)
    primary=dict(schema=w.SERVICE_NAME,state='THREE_MATURE_FIXED_RANKING_VALIDATION_SERVICE_PUBLISHED_NOT_SELECTION',
        case=case,scheduler_task_id=s['primary_task'],node=s['primary_node'],uid=1004,gid=1008,N=s['N'],
        fit_task=s['fit_task'],partition_task='t30932',expected_budgets=s['budgets'],validation_rows=s['rows'],
        unit=s['unit'],time_basis=s['time_basis'],validation_interval=[s['start'],s['stop']],
        candidate_capacity=s['candidate_count'],sentinel_count=s['sentinel_count'],raw_valid_truth_only=True,
        same_information_reference=True,training_or_ID_redraw=False,future_read=False,
        results=[dict(budget=k,views=primary_views[k]) for k in s['budgets']])
    return complete,order_record,primary


@contextlib.contextmanager
def synthetic(case):
    s=dict(w.CASES[case],N=4,K=2,candidate_count=3,sentinel_count=1,budgets=[1,2],days=2,
        start='2024-01-01T00:00:00',stop='2024-01-03T00:00:00')
    s['rows']=2*1440//s['step_minutes'];t=s['rows']
    covariance=np.array([[2.,.2,.3,.1],[.2,2.,.5,.1],[.3,.5,2.,.4],[.1,.1,.4,2.]])
    fitted=kernel.ShrinkageCovarianceFit(np.array([.1,-.2,.3,.4]),covariance,.2,2.,1.,.2,.1)
    inverse='expm1' if case=='webtris_l0' else 'identity'
    b=SimpleNamespace(physical_ids=np.array(['a','b','c','d']),complete_ranking=np.arange(4),
        sentinel_rows=np.array([3]),fit=fitted,training_center_transformed=np.array([1.,2.,3.,4.]),
        training_scale_transformed=np.ones(4),inverse_transform=inverse,training_mean_original=np.array([2.,3.,4.,5.]))
    model=np.tile(np.array([.1,.2,.3,.4]),(t,1));model[:,0]+=np.arange(t)*.001
    mask=np.ones((t,4),dtype=bool);mask[0]=False;mask[2:7,1]=False
    truth=model+b.training_center_transformed
    if inverse=='expm1':truth=np.expm1(truth)
    truth[~mask]=np.nan
    stamps=np.arange(np.datetime64(s['start'],'us'),np.datetime64(s['stop'],'us'),np.timedelta64(s['step_minutes'],'m')).astype(np.int64)
    loaded=SimpleNamespace(binding=b,model=model,mask=mask,timestamps=stamps)
    predictions={};views={};scores={}
    for k in s['budgets']:
        prediction,_=helper.predict_selected(b,b.complete_ranking[:k],model,mask,kernel);predictions[k]=prediction
        fitted_model,reference=scoring.matched_information_arrays(truth,prediction,mask,b.training_mean_original,b.complete_ranking[:k])
        views[k]={view:scoring.hourly_matched_score(truth,fitted_model,reference,mask,nodes)
            for view,nodes in zip(w.VIEWS,(np.arange(4),b.sentinel_rows))}
        scores[k]=dict(case=case,budget=k,unit=s['unit'],selected_physical_ids=b.physical_ids[:k].tolist(),
            fixed_sentinel_physical_ids=['d'],views=views[k])
    with patch.dict(w.CASES,{case:s}):
        complete,order_record,primary=records(case,b,views)
        yield SimpleNamespace(s=s,loaded=loaded,truth=truth,predictions=predictions,scores=scores,
            complete=complete,orders=order_record,primary=primary)


@contextlib.contextmanager
def memory_output():
    storage={};directories=set()
    def mkdir(path,parents,exist_ok):
        if exist_ok or str(path) in directories:raise FileExistsError(str(path))
        directories.add(str(path))
    class Sink(io.BytesIO):
        def __init__(self,path):super().__init__();self.path=path.as_posix()
        def close(self):
            if not self.closed:storage[self.path]=self.getvalue()
            super().close()
    def open_file(path,mode):
        if mode!='xb' or str(path) in storage:raise AssertionError('exclusive output required')
        return Sink(path)
    with patch.object(Path,'mkdir',mkdir),patch.object(Path,'open',open_file):yield storage


class NewTwoCaseLossContracts(unittest.TestCase):
    def test_real_config_primary_publications_and_declared_dependencies(self):
        self.assertEqual(json.loads((REPO/'configs'/(w.NAME+'.json')).read_text(encoding='utf-8')),w.definition())
        for case,s in w.CASES.items():
            original=json.loads((REPO/'logs'/('stage2_three_mature_retained_service_20261112_r1_originals')/case/'complete.json').read_text(encoding='utf-8'))
            self.assertEqual(list(w.bind_primary(case,original)),s['budgets'])
            sources=w.source_inputs(case)
            self.assertEqual(sum(k.startswith('primary_prediction_') for k in sources),len(s['budgets']))
            self.assertEqual(sum(k.startswith('primary_score_') for k in sources),len(s['budgets']))
            self.assertEqual(sources['truth']['dtype'],'float64')
            self.assertEqual(w.SHARDS,('deterministic',))
            self.assertLess(max(s['budgets']),s['candidate_count'])

    def test_snapshot_default_loads_bound_modules_not_remote_root_package(self):
        service=SimpleNamespace(load_math=lambda:None);seen=[]
        def load(name,path):seen.append(str(path));return service
        with patch.object(w,'__file__',(w.SNAPSHOT/(w.NAME+'.py')).as_posix()),patch.object(w,'_module',side_effect=load),\
                patch.object(w.importlib,'import_module',side_effect=AssertionError('unbound root package import')):
            w.modules()
        self.assertEqual(seen,[w.SERVICE_WORKER.as_posix(),w.PLACEMENT_SCORING_WORKER.as_posix()])

    def test_fixed_ids_same_set_aliases_and_raw_mask_mismatch(self):
        with synthetic('webtris_l0') as f:
            orders=w.bind_orders('webtris_l0',f.complete,f.orders,f.loaded.binding)
            ledger=w.build_ledger('webtris_l0',orders);by_key={r['coordinate_key']:r for r in ledger}
            self.assertEqual(len(ledger),8);self.assertEqual(len(by_key),8)
            self.assertEqual(sum(r['status']=='exact_set_alias' for r in ledger),2)
            for row in ledger:
                owner=by_key[row['owner_key']]
                self.assertEqual(sorted(row['selected_rows']),sorted(owner['selected_rows']))
                self.assertNotEqual(owner['status'],'exact_set_alias')
            # The maximum remains below candidate capacity; it is not forced to alias.
            self.assertEqual(by_key['webtris_l0/physical_degree/k2']['status'],'computed')
            bad=copy.deepcopy(f.orders);bad['orders']['physical_degree'][0]=3
            with self.assertRaisesRegex(ValueError,'candidate permutation'):w.bind_orders('webtris_l0',f.complete,bad,f.loaded.binding)
            old=w.bind_primary('webtris_l0',f.primary)
            w.bind_primary_score('webtris_l0',1,f.scores[1],f.loaded.binding,old[1])
            bad=copy.deepcopy(f.scores[1]);bad['selected_physical_ids']=['c']
            with self.assertRaisesRegex(ValueError,'physical IDs'):w.bind_primary_score('webtris_l0',1,bad,f.loaded.binding,old[1])
            bad_mask=f.loaded.mask.copy();bad_mask[1,0]=False
            with self.assertRaisesRegex(ValueError,'truth mask'):w.daily_statistics('webtris_l0',f.truth,f.predictions[1],bad_mask,
                f.loaded.binding.training_mean_original,[0],[3],f.loaded.timestamps,scoring)

    def test_two_native_calendars_full_saved_primary_and_genuine_selected_kernel(self):
        for case in w.CASES:
            with self.subTest(case=case),synthetic(case) as f,memory_output() as store:
                trace=[];calls=[]
                def saved(k):
                    w.bind_primary_score(case,k,f.scores[k],f.loaded.binding,w.bind_primary(case,f.primary)[k])
                    trace.append(('saved',k));return f.predictions[k]
                def truth():self.assertEqual(trace[0],('saved',1));trace.append(('truth',));return f.truth
                def predict(*args):calls.append(tuple(args[1]));return helper.predict_selected(*args)
                with contextlib.redirect_stdout(io.StringIO()):
                    report=w.run(case,task='t999',node='node003',output='memory/'+case,loaded=f.loaded,
                        placement_complete=f.complete,placement_orders=f.orders,primary_complete=f.primary,
                        kernel=kernel,scoring=scoring,helper=SimpleNamespace(predict_selected=predict),truth_loader=truth,primary_loader=saved)
                self.assertEqual(report['ledger_rows'],8)
                self.assertEqual(report['status_counts'],dict(primary_saved_prediction=2,computed=4,exact_set_alias=2))
                self.assertEqual(len(calls),4);self.assertNotIn((0,),calls);self.assertNotIn((0,1),calls)
                self.assertEqual(trace,[('saved',1),('truth',),('saved',2)])
                self.assertTrue(report['common_day_view_raw_mask_counts']);self.assertFalse(report['primary_prediction_recomputed'])
                self.assertTrue(report['exact_set_alias_owners_resolved']);self.assertFalse(report['inference_or_count_selection'])
                counts=np.load(io.BytesIO(store['memory/'+case+'/valid_count.npy']),allow_pickle=False)
                self.assertTrue(np.array_equal(counts[:,::2],np.repeat(counts[:,0:1],6,axis=1)))
                self.assertEqual(list(store)[-1],'memory/'+case+'/complete.json')
                self.assertLess(len(store[list(store)[-1]]),32768)
                self.assertFalse(any('prediction' in key for key in store))

    def test_mismatched_primary_total_stops_before_complete(self):
        with synthetic('eea_l0') as f,memory_output() as store:
            f.primary['results'][0]['views']['all_network']['sum_squared_error']+=1.
            with self.assertRaisesRegex(ValueError,'accepted pooled totals'),contextlib.redirect_stdout(io.StringIO()):
                w.run('eea_l0',task='t999',node='node003',output='bad',loaded=f.loaded,
                    placement_complete=f.complete,placement_orders=f.orders,primary_complete=f.primary,kernel=kernel,
                    scoring=scoring,helper=helper,truth_loader=lambda:f.truth,primary_loader=lambda k:f.predictions[k])
            self.assertNotIn('bad/complete.json',store)


if __name__=='__main__':unittest.main()
