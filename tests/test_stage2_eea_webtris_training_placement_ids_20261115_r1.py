"""New two-cohort contracts, using only synthetic arrays and original small metadata."""
import copy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import numpy as np
import scipy.sparse as sp

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import stage2_eea_webtris_training_placement_ids_20261115_r1 as worker
import stage2_epa_training_placement_ids_20261114_r1 as epa
import stage2_stage1_guided_complete_ranking as core


class MemoryPath:
    def __init__(self,name,files,dirs):self.name=str(name);self.files=files;self.dirs=dirs
    def __truediv__(self,name):return MemoryPath(self.name+'/'+name,self.files,self.dirs)
    def mkdir(self,parents=False,exist_ok=False):
        if self.name in self.dirs and not exist_ok:raise FileExistsError(self.name)
        self.dirs.add(self.name)
    def open(self,mode,encoding=None):
        if 'x' not in mode or self.name in self.files:raise FileExistsError(self.name)
        outer=self; base=io.BytesIO if 'b' in mode else io.StringIO
        class Stream(base):
            def close(self):
                if not self.closed:outer.files[outer.name]=self.getvalue()
                super().close()
        return Stream()


class NewTwoCaseContracts(unittest.TestCase):
    def fixture(self,case):
        partition=json.loads((REPO/'logs/stage2_three_mature_random_sentinel_ids_20261111_r1_originals/complete.json').read_text())
        filename=('stage1b_eea_four_graph_originals_20261017_r1/full_training__complete.json'
            if case=='eea_l0' else 'stage1b_webtris_t8397_graph_original_20261018_r1/complete.json')
        graph=json.loads((REPO/'logs'/filename).read_text())
        p=next(x for x in partition['results'] if x['case']==case);s=worker.CASES[case];n=s['N']
        sentinel=np.array(p['fixed_sentinel_row_positions'],dtype=np.int64)
        candidates=np.setdiff1d(np.arange(n),sentinel)[::-1].copy()
        ids=np.array(['x%04d'%i for i in range(n)],dtype=s['dtype']);ids[sentinel]=p['fixed_sentinel_physical_ids']
        arrays=dict(node_ids=ids,coordinates=np.column_stack((np.linspace(30.,45.,n),np.linspace(-120.,-100.,n))),
            ranking=np.concatenate((candidates,sentinel[::-1])),candidate_rows=candidates,candidate_ids=ids[candidates],
            sentinel_rows=sentinel,sentinel_ids=ids[sentinel])
        weights=np.zeros((n,n));i,j=np.triu_indices(n,1);m=graph['artifacts']['W_dist.npz']['nnz']//2
        weights[i[:m],j[:m]]=1.;weights+=weights.T
        return partition,graph,arrays,weights

    def test_config_source_roles_and_original_storage_schema_distinction(self):
        self.assertEqual(json.loads((REPO/'configs'/f'{worker.NAME}.json').read_text()),worker.definition())
        self.assertEqual(worker.definition()['random']['replicate_ids'],list(range(99)))
        for case in worker.CASES:
            sources=worker.source_inputs(case)
            self.assertEqual(len(sources),12)
            self.assertFalse(any(any(x in row['path'] for x in ('validation','covariance','W_road')) for row in sources.values()))
            partition,graph,arrays,weights=self.fixture(case)
            candidates,sentinels=worker.bind(case,partition,graph,arrays,weights,np)
            self.assertEqual((len(candidates),len(sentinels)),(worker.CASES[case]['candidates'],worker.CASES[case]['sentinels']))
            wrong=copy.deepcopy(graph);wrong['schema']=worker.CASES[case]['graph'].split('__')[0]
            with self.assertRaisesRegex(ValueError,'graph differs'):worker.bind(case,partition,wrong,arrays,weights,np)
            changed=dict(arrays,node_ids=arrays['node_ids'][::-1])
            with self.assertRaisesRegex(ValueError,'partition'):worker.bind(case,partition,graph,changed,weights,np)

    def test_new_case_random_indices_primary_and_all_candidate_orders(self):
        candidates=np.array([4,0,2,1],dtype=np.int64);coordinates=np.array([[0.,0.],[0.,1.],[0.,2.],[40.,40.],[0.,4.]])
        weights=np.ones((5,5))-np.eye(5)
        for case in worker.CASES:
            with patch.object(worker,'complete_physical_order',return_value=(None,dict(state='HOLD_K_CUTS_COMPLETE_EIGENSPACE'),np.zeros(5),np.eye(5))):
                orders,state,_,_=worker.make_orders(case,candidates,coordinates,weights,epa,core,np)
            self.assertEqual(len(orders),102);self.assertNotIn('physical_only_QR',orders)
            self.assertEqual(orders['multilayer_informed_primary'],candidates.tolist())
            self.assertEqual(orders['physical_degree'],[0,1,2,4])
            expected=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261114,worker.CASES[case]['index'],98]))).permutation([0,1,2,4])
            self.assertEqual(orders['uniform_random_98'],expected.tolist())
            self.assertTrue(all(sorted(x)==[0,1,2,4] for x in orders.values()))

    def test_physical_seed_to_complete_candidate_tail_and_unresolved_hold(self):
        basis=np.array([[1.,0.],[0.,1.],[.2,0.],[0.,.8],[.4,0.]])
        candidates=np.array([4,3,2,1,0]);seed=np.array([0,1]);weights=np.zeros((5,5))
        status=dict(state='FIXED_K_PHYSICAL_ORDER_CREATED',fixed_K=2,complete_block_ends=[2,5],candidate_seed_minimum_singular_value=1.)
        with patch.object(epa,'physical_order',return_value=(seed,status,np.arange(5.),basis)):
            order,report,_,_=worker.complete_physical_order(weights,candidates,2,epa,core,np)
        self.assertEqual(order.tolist(),[0,1,3,4,2]);self.assertEqual(report['candidate_complete_order_length'],5)
        hold=dict(state='HOLD_K_CUTS_COMPLETE_EIGENSPACE',fixed_K=2)
        with patch.object(epa,'physical_order',return_value=(None,hold,np.zeros(5),basis)),patch.object(np.linalg,'cholesky',side_effect=AssertionError('must not extend unavailable seed')):
            order,report,_,_=worker.complete_physical_order(weights,candidates,2,epa,core,np)
        self.assertIsNone(order);self.assertEqual(report,hold)
        with patch.object(epa,'physical_order',return_value=(seed,status,np.arange(5.),basis)),patch.object(np.linalg,'cholesky',side_effect=np.linalg.LinAlgError('not positive definite')):
            order,report,_,_=worker.complete_physical_order(weights,candidates,2,epa,core,np)
        self.assertIsNone(order);self.assertEqual(report['state'],'HOLD_CANDIDATE_BASIS_RANK')

    def test_actual_run_loader_bind_and_exclusive_publication_without_observations(self):
        case='eea_l0';partition,graph,arrays,weights=self.fixture(case);inputs=worker.source_inputs(case)
        by_path={inputs[k]['path']:v for k,v in arrays.items()}
        meta={inputs['partition']['path']:partition,inputs['graph_complete']['path']:graph}
        files={};dirs=set();path=MemoryPath('new',files,dirs)
        hold=(None,dict(state='HOLD_K_CUTS_COMPLETE_EIGENSPACE',fixed_K=103),np.zeros(146),np.eye(146))
        with patch.object(worker,'read_json',side_effect=lambda p,b:meta[str(p)]),patch.object(np,'load',side_effect=lambda p,**kw:by_path[str(p)]),\
             patch.object(sp,'load_npz',return_value=sp.csr_matrix(weights)),patch.object(worker,'complete_physical_order',return_value=hold),\
             patch.object(worker,'Path',side_effect=lambda p:p):
            result=worker.run(case,path,'tfixture','node003',np,sp,epa,core)
            with self.assertRaises(FileExistsError):worker.run(case,path,'tfixture','node003',np,sp,epa,core)
        self.assertEqual(list(files)[-1],'new/complete.json')
        self.assertEqual(json.loads(files['new/complete.json']),result)
        saved=json.loads(files['new/placement_orders.json'])
        self.assertEqual(saved['orders']['multilayer_informed_primary'],arrays['candidate_rows'].tolist())
        self.assertEqual(result['order_count'],102);self.assertFalse(result['five_arm_family_complete'])
        self.assertFalse(result['maximum_original_budget_equals_candidate_capacity'])
        self.assertFalse(result['validation_or_future_read']);self.assertLess(len(files['new/complete.json']),32768)


if __name__=='__main__':unittest.main()
