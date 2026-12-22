"""First tests of the new placement binding; synthetic arrays only."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import scipy.sparse as sp

REPO=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(REPO/'scripts/revision'))
import stage2_epa_training_placement_ids_20261114_r1 as worker
import stage2_stage1_guided_complete_ranking as ranking


class NewPlacementContracts(unittest.TestCase):
    def test_actual_config_and_training_only_source_roles(self):
        value=json.loads((REPO/'configs'/f'{worker.NAME}.json').read_text(encoding='utf-8'))
        self.assertEqual(value,worker.definition())
        for case in worker.CASES:
            sources=worker.source_inputs(case)
            self.assertEqual(set(sources),{'ids','graph_complete','node_ids','coordinates','adjacency','rank_core'})
            self.assertTrue(all('validation' not in v['path'] and 'observed' not in v['path'] for v in sources.values()))
        self.assertEqual(value['random']['replicate_ids'],list(range(99)))

    def test_exact_tie_coverage_and_seed_family(self):
        coords=np.array([[0.,0.],[0.,1.],[0.,2.],[40.,40.]])
        candidates=np.array([2,0,1],dtype=np.int64)
        np.testing.assert_array_equal(worker.coverage_order(coords,candidates,np),[1,0,2])
        weights=np.ones((4,4))-np.eye(4)
        with patch.object(worker,'physical_order',return_value=(None,{'state':'HOLD'},np.zeros(4),np.eye(4))):
            orders,_,_,_=worker.make_orders('L1__full_training',candidates,coords,weights,ranking,np)
        self.assertEqual(orders['multilayer_informed_primary'],[2,0,1])
        self.assertEqual(orders['physical_degree'],[0,1,2])
        self.assertEqual(len(orders),102)
        for i in range(99):
            rng=np.random.Generator(np.random.PCG64(np.random.SeedSequence([20261111,1,i])))
            self.assertEqual(orders[f'uniform_random_{i:02d}'],rng.permutation([0,1,2]).tolist())

    def test_physical_complete_block_and_candidate_rank_hold(self):
        graph=np.ones((5,5))-np.eye(5)
        order,status,_,_=worker.physical_order(graph,np.array([0,1,2]),3,ranking,np)
        self.assertIsNone(order); self.assertEqual(status['state'],'HOLD_K_CUTS_COMPLETE_EIGENSPACE')
        graph=np.diag(np.ones(4),1)+np.diag(np.ones(4),-1)
        order,status,_,_=worker.physical_order(graph,np.arange(4),4,ranking,np)
        self.assertEqual(status['state'],'FIXED_K_PHYSICAL_ORDER_CREATED')
        self.assertEqual(sorted(order),[0,1,2,3])
        with patch.object(ranking,'_rank_revealing_seed',side_effect=ranking.RankingContractError('dependent rows')):
            order,status,_,_=worker.physical_order(graph,np.arange(4),4,ranking,np)
        self.assertIsNone(order); self.assertEqual(status['state'],'HOLD_CANDIDATE_BASIS_RANK')

    def fixture(self):
        ids=json.loads((REPO/'logs/stage2_epa_88101_baseline_sentinel_ids_20261107_r1_originals/ids/two_cases/complete.json').read_text(encoding='utf-8'))
        graph=json.loads((REPO/'logs/stage1b_epa_88101_l1_graph_t26934_originals_20261102_r1/complete.json').read_text(encoding='utf-8'))
        row=next(x for x in ids['results'] if x['case']=='L1__full_training')
        axis=np.empty(76,dtype='U11'); axis[row['ranking_row_positions']]=row['ranked_physical_ids']
        coords=np.column_stack([np.linspace(30.,45.,76),np.linspace(-120.,-100.,76)])
        weights=np.zeros((76,76)); pairs=np.triu_indices(76,1)
        weights[pairs[0][:389],pairs[1][:389]]=1.; weights+=weights.T
        return ids,graph,axis,coords,weights

    def test_final_seed_singular_value_matches_original_criterion(self):
        graph=np.diag(np.ones(4),1)+np.diag(np.ones(4),-1)
        with patch.object(ranking,'_rank_revealing_seed',return_value=np.arange(4)), \
             patch.object(np.linalg,'svd',return_value=np.array([1.,1.,1.,ranking.INDEPENDENCE_TOL])):
            order,status,_,_=worker.physical_order(graph,np.arange(4),4,ranking,np)
        self.assertIsNone(order); self.assertEqual(status['state'],'HOLD_CANDIDATE_BASIS_RANK')
        self.assertEqual(status['candidate_seed_minimum_singular_value'],ranking.INDEPENDENCE_TOL)
        with patch.object(ranking,'_rank_revealing_seed',return_value=np.arange(4)), \
             patch.object(np.linalg,'svd',return_value=np.array([1.,1.,1.,2*ranking.INDEPENDENCE_TOL])):
            order,status,_,_=worker.physical_order(graph,np.arange(4),4,ranking,np)
        self.assertEqual(status['state'],'FIXED_K_PHYSICAL_ORDER_CREATED')
        self.assertEqual(sorted(order),[0,1,2,3])

    def test_real_metadata_shape_binding_and_mismatch(self):
        ids,graph,axis,coords,weights=self.fixture()
        c,s=worker.bind('L1__full_training',ids,graph,axis,coords,weights,np)
        self.assertEqual((len(c),len(s)),(63,13))
        wrong=copy.deepcopy(graph); wrong['scheduler_task_id']='t00000'
        with self.assertRaisesRegex(ValueError,'origin'):
            worker.bind('L1__full_training',ids,wrong,axis,coords,weights,np)
        with self.assertRaisesRegex(ValueError,'partition'):
            worker.bind('L1__full_training',ids,graph,axis[::-1],coords,weights,np)

    def test_actual_loader_run_serialization_and_exclusive_output(self):
        ids,graph,axis,coords,weights=self.fixture(); sources=worker.source_inputs('L1__full_training')
        metadata={sources['ids']['path']:ids,sources['graph_complete']['path']:graph}
        arrays={sources['node_ids']['path']:axis,sources['coordinates']['path']:coords}
        with tempfile.TemporaryDirectory(dir=REPO/'logs',prefix='epa_placement_first_') as temp:
            output=Path(temp)/'new'
            with patch.object(worker,'small_json',side_effect=lambda p,b:metadata[str(p)]), \
                 patch.object(np,'load',side_effect=lambda p,**kw:arrays[str(p)]), \
                 patch.object(sp,'load_npz',return_value=sp.csr_matrix(weights)):
                result=worker.run('L1__full_training',output,'tfixture','node003',np,sp,ranking)
            saved=json.loads((output/'placement_orders.json').read_text())
            self.assertEqual(saved['orders']['multilayer_informed_primary'],saved['candidate_rows'])
            self.assertEqual(len(saved['orders']),result['order_count'])
            self.assertEqual(result['five_arm_family_complete'],'physical_only_QR' in saved['orders'])
            self.assertLess((output/'complete.json').stat().st_size,32768)
            self.assertFalse(result['scientific_acceptance']); self.assertFalse(result['validation_or_future_read'])
            with patch.object(worker,'small_json',side_effect=lambda p,b:metadata[str(p)]), \
                 patch.object(np,'load',side_effect=lambda p,**kw:arrays[str(p)]), \
                 patch.object(sp,'load_npz',return_value=sp.csr_matrix(weights)):
                with self.assertRaises(FileExistsError): worker.run('L1__full_training',output,'tfixture','node003',np,sp,ranking)


if __name__=='__main__': unittest.main()
